"""Phase 9.4A backend, engine score_split, reversible history, and MCP tests."""

from __future__ import annotations

import asyncio
import json
import math
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from treegov.core.chaid_engine import ChaidEngine
from treegov.core.crt_engine import CrtEngine
from treegov.core.quest_engine import QuestEngine
from treegov.core.session_state import FlowState, Session
from treegov.core.tree_builder import BuildContext, GrowSeed, TreeBuilder, route_rows
from treegov.core.types import PredictorType, SplitConfig, TargetType
from treegov.core.validation import predict_leaf_assignment
from treegov.mcp import server as mcp_server
from treegov.mcp.tools import TOOLS, validate_registry_sync

REASON = "Validated analytical risk adjustment for committee review"
CAT = "RiskPolicy"


def _make_dataset(n: int = 240, seed: int = 42, *, weighted: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x_num = rng.normal(loc=50.0, scale=15.0, size=n).round(3)
    x_num2 = x_num * 0.8 + rng.normal(0.0, 5.0, size=n)
    x_cat = rng.choice(["A", "B", "C", "D"], size=n, p=[0.3, 0.25, 0.25, 0.2])
    x_ord = rng.choice(["1_low", "2_mid", "3_high"], size=n, p=[0.35, 0.35, 0.30])
    x_const = np.full(n, "ONLY")
    logits = (
        -0.06 * (x_num - 50.0)
        + np.where(np.isin(x_cat, ["A", "B"]), 1.1, -0.9)
        + np.where(x_ord == "1_low", 0.8, np.where(x_ord == "3_high", -0.8, 0.0))
    )
    probs = 1.0 / (1.0 + np.exp(-logits))
    y = (rng.uniform(size=n) < probs).astype(int)
    df = pd.DataFrame(
        {
            "x_num": x_num,
            "x_num2": x_num2,
            "x_cat": x_cat,
            "x_ord": x_ord,
            "x_const": x_const,
            "target": y,
        }
    )
    if weighted:
        df["w"] = rng.uniform(0.5, 3.5, size=n).round(4)
    return df


def _trained_session(
    tmp_path: Path,
    engine: str = "CRT",
    *,
    max_depth: int = 2,
    min_child_size: int = 10,
    min_child_weight: float | None = None,
    apply_jeffreys: bool = True,
    pd_floor: float | None = 0.0005,
    df: pd.DataFrame | None = None,
    spec: dict[str, PredictorType] | None = None,
    weighted: bool = False,
    cost_matrix=None,
    priors: str = "training",
    scheme: str = "none",
    engine_params: dict | None = None,
    name: str = "data.csv",
) -> Session:
    if df is None:
        df = _make_dataset(240, seed=42, weighted=weighted)
    csv_path = tmp_path / name
    df.to_csv(csv_path, index=False)
    if spec is None:
        spec = {
            "x_num": PredictorType.CONTINUOUS,
            "x_num2": PredictorType.CONTINUOUS,
            "x_cat": PredictorType.NOMINAL,
            "x_ord": PredictorType.ORDINAL,
            "x_const": PredictorType.NOMINAL,
        }
    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        "target",
        spec,
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
        weight_col="w" if (weighted or "w" in df.columns) else None,
        cost_matrix=cost_matrix,
        priors=priors,
    )
    s.partition(scheme=scheme, seed=42)
    s.train(
        engine,
        max_depth=max_depth,
        min_child_size=min_child_size,
        min_child_weight=min_child_weight,
        apply_jeffreys=apply_jeffreys,
        pd_floor=pd_floor,
        engine_params=engine_params,
    )
    return s


# ---------------------------------------------------------------------------
# 1. TreeBuilder seam & route_rows
# ---------------------------------------------------------------------------


def test_build_context_and_grow_seed_are_frozen() -> None:
    seed = GrowSeed(0, None, 0, np.arange(3))
    with pytest.raises(FrozenInstanceError):
        seed.depth = 1  # type: ignore[misc]
    assert hasattr(BuildContext, "__dataclass_fields__")


def test_builder_seam_bit_identical_to_build() -> None:
    df = _make_dataset(180, seed=7)
    X = df[["x_num", "x_cat", "x_ord"]]
    y = df["target"]
    spec = {
        "x_num": PredictorType.CONTINUOUS,
        "x_cat": PredictorType.NOMINAL,
        "x_ord": PredictorType.ORDINAL,
    }
    for eng in (CrtEngine(), ChaidEngine(alpha_split=0.2), QuestEngine()):
        b = TreeBuilder(
            eng,
            target_type=TargetType.BINARY,
            target_class=1,
            class_labels=("Bad", "Good"),
            max_depth=2,
            min_child_size=10,
        )
        m1 = b.build(X, y, spec)
        ctx = b.prepare(X, y, spec)
        nodes = b.grow_from(
            ctx,
            X,
            spec,
            seeds=(GrowSeed(0, None, 0, np.arange(len(X))),),
            depth_limit=2,
            first_node_id=1,
        )
        assert nodes == m1.nodes
        assert ctx.fingerprint == m1.params_fingerprint


def test_route_rows_exact_partition_and_nan_rejection() -> None:
    X = pd.DataFrame({"x": [1.0, 2.0, 3.0, 4.0], "c": ["a", "b", "a", "c"]})
    cfg = SplitConfig(
        predictor="x",
        method="CRT",
        statistic=0.1,
        statistic_name="gini_gain",
        df=(),
        parent_n=4,
        child_ns=(2, 2),
        threshold=2.0,
        impurity_gain=0.1,
    )
    parts = route_rows(X, np.arange(4), cfg)
    assert [p.tolist() for p in parts] == [[0, 1], [2, 3]]

    X_nan = X.copy()
    X_nan.loc[1, "x"] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        route_rows(X_nan, np.arange(4), cfg)


# ---------------------------------------------------------------------------
# 2. Transaction, audit, rollback, BANKING, scope, cache (I-1..I-9)
# ---------------------------------------------------------------------------


def test_banking_rejects_short_reason_and_research_allows_empty(tmp_path: Path) -> None:
    s_bank = _trained_session(tmp_path, "CRT", max_depth=1, name="b.csv")
    with pytest.raises(ValueError, match="10"):
        s_bank.grow_one_level(None, category=CAT, reason="too short")

    s_res = _trained_session(
        tmp_path, "CRT", max_depth=1, apply_jeffreys=False, pd_floor=None, name="r.csv"
    )
    st = s_res.grow_one_level(None, category=CAT, reason="")
    assert len(st.manual_overrides) == 1
    assert st.manual_overrides[0][2] == "grow_one_level"


def test_invalid_category_reason_and_bool_node_id(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1)
    with pytest.raises(ValueError, match="category"):
        s.grow_one_level(None, category="   ", reason=REASON)
    with pytest.raises(ValueError, match="category"):
        s.grow_one_level(None, category="x" * 65, reason=REASON)
    with pytest.raises(ValueError, match="reason"):
        s.grow_one_level(None, category=CAT, reason="r" * 1001)
    with pytest.raises(ValueError, match="node_id"):
        s.grow_one_level(True, category=CAT, reason=REASON)


def test_failed_operation_leaves_session_byte_identical(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1)
    before_state = s.state
    before_hist = list(s._override_tree_history)
    before_redo = list(s._override_redo_history)
    with pytest.raises(ValueError):
        s.define_split(0, "x_num", {"thresholds": [99999.0]}, category=CAT, reason=REASON)
    assert s.state == before_state
    assert s._override_tree_history == before_hist
    assert s._override_redo_history == before_redo


def test_untrained_missing_cache_and_univariate_scope_rejected(tmp_path: Path) -> None:
    empty = Session()
    with pytest.raises(ValueError, match="trained model"):
        empty.list_node_candidates(0)

    s = _trained_session(tmp_path, "CRT", max_depth=1)
    s._last_train_engine = None
    with pytest.raises(ValueError, match="live training cache"):
        s.list_node_candidates(0)

    s2 = _trained_session(tmp_path, "CRT", max_depth=1, name="u.csv")
    s2._state = replace(s2._state, model_scope="UNIVARIATE")
    with pytest.raises(ValueError, match="MULTIVARIATE"):
        s2.remove_branch(0, category=CAT, reason=REASON)


def test_edit_invalidates_oos_oot_pruned_cv(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=2, scheme="holdout")
    s.evaluate_oos()
    assert s.state.oos_metrics is not None
    s.remove_branch(0, category=CAT, reason=REASON)
    assert s.state.oos_metrics is None
    assert s.state.oot_report is None
    assert s.state.pruned_tree is None
    assert s.state.prune_alpha is None
    assert s._cv_report is None
    assert s._auto_prune_report is None
    assert s.state.state is FlowState.TRAINED


# ---------------------------------------------------------------------------
# 3. Oracle O-1: Growth equivalence across all 4 engines
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("engine", ["CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST"])
def test_oracle_o1_grow_one_level_all_four_engines(tmp_path: Path, engine: str) -> None:
    df = _make_dataset(300, seed=11)
    s1 = _trained_session(
        tmp_path, engine, max_depth=1, min_child_size=12, df=df, name=f"{engine}_1.csv"
    )
    s2 = _trained_session(
        tmp_path, engine, max_depth=2, min_child_size=12, df=df, name=f"{engine}_2.csv"
    )
    if len(s1.active_tree.nodes) == len(s2.active_tree.nodes):  # type: ignore[union-attr]
        pytest.skip(f"{engine} did not expand past depth 1 on synthetic fixture")
    base_fp = s1.active_tree.params_fingerprint  # type: ignore[union-attr]
    s1.grow_one_level(None, category=CAT, reason=REASON)
    assert s1.active_tree.nodes == s2.active_tree.nodes  # type: ignore[union-attr]
    assert s1.active_tree.params_fingerprint == f"{base_fp}-i1"  # type: ignore[union-attr]


def test_grow_one_level_single_leaf_and_non_leaf_rejection(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10)
    with pytest.raises(ValueError, match="not a leaf"):
        s.grow_one_level(0, category=CAT, reason=REASON)
    leaf_id = next(nd.node_id for nd in s.active_tree.nodes if nd.is_leaf)  # type: ignore[union-attr]
    before_n = len(s.active_tree.nodes)  # type: ignore[union-attr]
    s.grow_one_level(leaf_id, category=CAT, reason=REASON)
    assert len(s.active_tree.nodes) > before_n  # type: ignore[union-attr]
    row = s.state.manual_overrides[-1]
    assert row[1] == leaf_id
    assert row[2] == "grow_one_level"


def test_grow_one_level_noop_raises(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=120)
    with pytest.raises(ValueError, match="no structural change"):
        s.grow_one_level(None, category=CAT, reason=REASON)


def test_grow_branch_bounded_unbounded_and_validation(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10)
    leaf_id = next(nd.node_id for nd in s.active_tree.nodes if nd.is_leaf)  # type: ignore[union-attr]
    with pytest.raises(ValueError, match="max_additional_depth"):
        s.grow_branch(leaf_id, max_additional_depth=0, category=CAT, reason=REASON)
    with pytest.raises(ValueError, match="max_additional_depth"):
        s.grow_branch(leaf_id, max_additional_depth=True, category=CAT, reason=REASON)
    s.grow_branch(leaf_id, max_additional_depth=2, category=CAT, reason=REASON)
    assert s.state.manual_overrides[-1][2] == "grow_branch"
    assert "'relaxed_max_depth': True" in s.state.manual_overrides[-1][3]


def test_remove_branch_and_remove_one_level(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=3, min_child_size=10)
    d_before = max(nd.depth for nd in s.active_tree.nodes)  # type: ignore[union-attr]
    assert d_before >= 2
    s.remove_one_level(category=CAT, reason=REASON)
    assert max(nd.depth for nd in s.active_tree.nodes) == d_before - 1  # type: ignore[union-attr]
    assert s.state.manual_overrides[-1][2] == "remove_one_level"

    s_shallow = _trained_session(tmp_path, "CRT", max_depth=1, name="sh.csv")
    with pytest.raises(ValueError, match="depth >= 2"):
        s_shallow.remove_one_level(category=CAT, reason=REASON)
    s_shallow.remove_branch(0, category=CAT, reason=REASON)
    assert s_shallow.state.manual_overrides[-1][2] == "prune_branch"
    assert len(s_shallow.active_tree.nodes) == 1  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# 4. Oracle O-2: Sibling reordering & routing invariance
# ---------------------------------------------------------------------------


def _leaf_rule_signature(tree, leaf_id: int) -> list[tuple]:
    sig = []
    cur = leaf_id
    while tree.nodes[cur].parent_id is not None:
        parent = tree.nodes[tree.nodes[cur].parent_id]
        pos = parent.child_ids.index(cur)
        cfg = parent.split
        if cfg.threshold is not None:
            sig.append((cfg.predictor, "<=" if pos == 0 else ">", cfg.threshold))
        else:
            sig.append((cfg.predictor, frozenset(cfg.branches[pos]), cfg.bin_edges))
        cur = parent.node_id
    sig.reverse()
    return sig


def test_move_node_sibling_nominal_invariance_surrogate_and_exporter(tmp_path: Path) -> None:
    df = _make_dataset(200, seed=19)
    spec = {"x_cat": PredictorType.NOMINAL, "x_ord": PredictorType.ORDINAL}
    s = _trained_session(
        tmp_path, "CRT", max_depth=2, min_child_size=10, df=df, spec=spec,
        engine_params={"max_surrogates": 2},
    )
    t_before = s.active_tree
    assert t_before is not None
    if t_before.nodes[0].is_leaf or t_before.nodes[0].split.threshold is not None:  # type: ignore[union-attr]
        pytest.skip("Root split was not a category-group split")
    inverts_before = [sr.invert for sr in t_before.nodes[0].surrogates]
    assign_before = predict_leaf_assignment(t_before, s._X_train)
    sigs_before = [_leaf_rule_signature(t_before, int(lid)) for lid in assign_before]

    first_child = t_before.nodes[0].child_ids[0]
    s.move_node_sibling(first_child, "right", category=CAT, reason=REASON)
    t_after = s.active_tree
    assert t_after is not None
    assert s.state.manual_overrides[-1][2] == "move_node_right"
    assert [sr.invert for sr in t_after.nodes[0].surrogates] == [not v for v in inverts_before]

    assign_after = predict_leaf_assignment(t_after, s._X_train)
    sigs_after = [_leaf_rule_signature(t_after, int(lid)) for lid in assign_after]
    assert sigs_before == sigs_after
    # Exporters run cleanly on reordered tree.
    assert "CASE" in (s.export_to_sql() or "")
    assert "def " in (s.export_to_python() or "")


def test_move_node_sibling_chaid_continuous_bin_edges_preserved(tmp_path: Path) -> None:
    df = _make_dataset(200, seed=5)
    spec = {"x_num": PredictorType.CONTINUOUS}
    s = _trained_session(tmp_path, "CHAID", max_depth=1, min_child_size=10, df=df, spec=spec)
    s.define_split(0, "x_num", {"thresholds": [40.0, 60.0]}, category=CAT, reason=REASON)
    t_before = s.active_tree
    assert t_before is not None and t_before.nodes[0].split.bin_edges == (40.0, 60.0)  # type: ignore[union-attr]
    assign_before = predict_leaf_assignment(t_before, s._X_train)
    sigs_before = [_leaf_rule_signature(t_before, int(lid)) for lid in assign_before]

    c0 = t_before.nodes[0].child_ids[0]
    s.move_node_sibling(c0, "right", category=CAT, reason=REASON)
    t_after = s.active_tree
    assert t_after is not None and t_after.nodes[0].split.bin_edges == (40.0, 60.0)  # type: ignore[union-attr]
    assign_after = predict_leaf_assignment(t_after, s._X_train)
    sigs_after = [_leaf_rule_signature(t_after, int(lid)) for lid in assign_after]
    assert sigs_before == sigs_after


def test_move_node_sibling_rejects_threshold_root_and_boundary(tmp_path: Path) -> None:
    df = _make_dataset(200, seed=3)
    s = _trained_session(
        tmp_path, "CRT", max_depth=1, min_child_size=10, df=df,
        spec={"x_num": PredictorType.CONTINUOUS},
    )
    with pytest.raises(ValueError, match="root"):
        s.move_node_sibling(0, "left", category=CAT, reason=REASON)
    with pytest.raises(ValueError, match="threshold splits have a fixed"):
        s.move_node_sibling(1, "right", category=CAT, reason=REASON)

    s_cat = _trained_session(
        tmp_path, "CHAID", max_depth=1, min_child_size=10, df=df,
        spec={"x_cat": PredictorType.NOMINAL}, name="c.csv",
    )
    c0 = s_cat.active_tree.nodes[0].child_ids[0]  # type: ignore[union-attr]
    with pytest.raises(ValueError, match="cannot move left"):
        s_cat.move_node_sibling(c0, "left", category=CAT, reason=REASON)


# ---------------------------------------------------------------------------
# 5. Candidates & Surrogates (DEC-74)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("engine", ["CRT", "CHAID", "QUEST"])
def test_list_node_candidates_matches_engine_and_json_safe(tmp_path: Path, engine: str) -> None:
    s = _trained_session(tmp_path, engine, max_depth=1, min_child_size=10, name=f"cand_{engine}.csv")
    res = s.list_node_candidates(0)
    dumped = json.dumps(res, allow_nan=False)
    assert len(dumped) > 50
    assert res["adjustment_family"] == ("single_predictor" if engine == "QUEST" else "spec")
    assert res["supports_surrogates"] == (engine == "CRT")
    by_name = {p["predictor"]: p for p in res["predictors"]}
    assert by_name["x_const"]["eligible"] is False
    assert by_name["x_const"]["skip_reason"] == "constant_at_node"
    assert by_name["x_num"]["observed"]["kind"] == "range"
    assert by_name["x_cat"]["observed"]["kind"] == "categories"
    if engine in ("CRT", "CHAID") and not s.active_tree.nodes[0].is_leaf:  # type: ignore[union-attr]
        rank1 = next(p for p in res["predictors"] if p["rank"] == 1)
        assert rank1["predictor"] == s.active_tree.nodes[0].split.predictor  # type: ignore[union-attr]
    for p in res["predictors"]:
        assert "bin_" not in p["split_preview"]


def test_surrogate_lambda_w_scale_invariance(tmp_path: Path) -> None:
    df1 = _make_dataset(200, seed=21, weighted=True)
    df2 = df1.copy()
    df2["w"] = df2["w"] * 17.5
    s1 = _trained_session(tmp_path, "CRT", max_depth=1, df=df1, weighted=True, name="w1.csv")
    s2 = _trained_session(tmp_path, "CRT", max_depth=1, df=df2, weighted=True, name="w2.csv")
    c1 = s1.list_node_candidates(0)["surrogates"]
    c2 = s2.list_node_candidates(0)["surrogates"]
    assert len(c1) == len(c2) and len(c1) > 0
    for a, b in zip(c1, c2):
        assert a["predictor"] == b["predictor"]
        assert math.isclose(a["lambda_w"], b["lambda_w"], rel_tol=1e-9, abs_tol=1e-9)


def test_select_predictor_and_noop_rejection(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10)
    cur = s.active_tree.nodes[0].split.predictor  # type: ignore[union-attr]
    with pytest.raises(ValueError, match="no structural change"):
        s.select_predictor(0, cur, category=CAT, reason=REASON)
    cands = s.list_node_candidates(0)["predictors"]
    alt = next(p["predictor"] for p in cands if p["eligible"] and p["predictor"] != cur)
    s.select_predictor(0, alt, category=CAT, reason=REASON)
    assert s.active_tree.nodes[0].split.predictor == alt  # type: ignore[union-attr]
    assert s.state.manual_overrides[-1][2] == "select_predictor"


def test_select_surrogate_promotion_and_fail_fast(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=2)
    surrs = s.list_node_candidates(0)["surrogates"]
    assert len(surrs) >= 1
    with pytest.raises(ValueError, match="out of range"):
        s.select_surrogate(0, 99, category=CAT, reason=REASON)
    s.select_surrogate(0, 0, category=CAT, reason=REASON)
    assert s.active_tree.nodes[0].split.predictor == surrs[0]["predictor"]  # type: ignore[union-attr]
    assert s.state.manual_overrides[-1][2] == "select_surrogate"

    for eng in ("CHAID", "QUEST"):
        se = _trained_session(tmp_path, eng, max_depth=1, min_child_size=10, name=f"ns_{eng}.csv")
        with pytest.raises(ValueError, match="no surrogate splits"):
            se.select_surrogate(0, 0, category=CAT, reason=REASON)


# ---------------------------------------------------------------------------
# 6. Manual Split & Preview (DEC-75) + score_split oracles
# ---------------------------------------------------------------------------


def test_define_split_continuous_hand_verified_oracle_crt(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "x": [1.0, 2.0, 3.0, 4.0, 10.0, 20.0, 30.0, 40.0],
            "target": [1, 1, 1, 0, 0, 0, 0, 1],
            "w": [1.0, 1.0, 2.0, 1.0, 1.0, 1.0, 2.0, 1.0],
        }
    )
    # Left (x <= 4): 4 rows, w=[1,1,2,1], w_bad=4, w_good=1, W=5, n_eff=25/7
    # Right (x > 4): 4 rows, w=[1,1,2,1], w_bad=1, w_good=4, W=5, n_eff=25/7
    # Total W=10, w_bad=5, w_good=5 -> I_parent = 0.5
    # I_left = 1 - 0.8^2 - 0.2^2 = 0.32; I_right = 0.32; dI = 0.5 - 0.32 = 0.18
    # Normative DEC-91/AUD-13 Kish n_eff Jeffreys PD:
    #   left:  (25/7 * 4/5 + 0.5) / (25/7 + 1) = 47/64 = 0.734375
    #   right: (25/7 * 1/5 + 0.5) / (25/7 + 1) = 17/64 = 0.265625
    s = _trained_session(
        tmp_path, "CRT", max_depth=1, min_child_size=2, df=df,
        spec={"x": PredictorType.CONTINUOUS}, weighted=True,
        apply_jeffreys=True, pd_floor=0.05,
        cost_matrix=((0.0, 5.0), (1.0, 0.0)),
    )
    prev = s.preview_split(0, "x", {"thresholds": [4.0]})
    assert prev["valid"] is True
    assert prev["child_ns"] == [4, 4]
    assert prev["child_weights"] == [5.0, 5.0]
    assert len(s.state.manual_overrides) == 0

    s.define_split(0, "x", {"thresholds": [5.0]}, category=CAT, reason=REASON)
    t = s.active_tree
    assert t is not None
    # Generalized Gini with C=((0,5),(1,0)): I(p) = (5+1)*p0*p1 = 6*p0*p1
    # I_parent = 6*0.5*0.5 = 1.5; I_left = I_right = 6*0.8*0.2 = 0.96; dI = 0.54
    assert math.isclose(t.nodes[0].split.impurity_gain, 0.54, rel_tol=1e-9)  # type: ignore[union-attr]
    left, right = t.nodes[1], t.nodes[2]
    assert left.n == 4 and right.n == 4
    assert left.w_events == (4.0, 1.0)
    assert right.w_events == (1.0, 4.0)
    assert math.isclose(left.pd_jeffreys[0], 47.0 / 64.0, rel_tol=1e-9)
    assert math.isclose(right.pd_jeffreys[0], 17.0 / 64.0, rel_tol=1e-9)
    assert left.predicted_class_index == 0  # target_class ("Bad")
    assert right.predicted_class_index == 0  # 0.265625*5 > 0.734375*1


def test_define_split_ordinal_and_nominal_valid_and_invalid(tmp_path: Path) -> None:
    df = _make_dataset(160, seed=13)
    s = _trained_session(tmp_path, "CHAID", max_depth=1, min_child_size=5, df=df)
    # Valid ordinal contiguous
    s.define_split(0, "x_ord", {"groups": [["1_low"], ["2_mid", "3_high"]]}, category=CAT, reason=REASON)
    assert s.active_tree.nodes[0].split.branches == (("1_low",), ("2_mid", "3_high"))  # type: ignore[union-attr]
    # Invalid ordinal non-contiguous (REM-08)
    with pytest.raises(ValueError, match="contiguous"):
        s.define_split(0, "x_ord", {"groups": [["1_low", "3_high"], ["2_mid"]]}, category=CAT, reason=REASON)
    # Valid nominal disjoint (REM-09)
    s.define_split(0, "x_cat", {"groups": [["C", "A"], ["B"], ["D"]]}, category=CAT, reason=REASON)
    assert s.active_tree.nodes[0].split.branches == (("A", "C"), ("B",), ("D",))  # type: ignore[union-attr]
    # Invalid nominal overlap / uncovered / unknown
    with pytest.raises(ValueError, match="duplicate"):
        s.define_split(0, "x_cat", {"groups": [["A", "B"], ["B", "C", "D"]]}, category=CAT, reason=REASON)
    with pytest.raises(ValueError, match="uncovered"):
        s.define_split(0, "x_cat", {"groups": [["A", "B"], ["C"]]}, category=CAT, reason=REASON)
    with pytest.raises(ValueError, match="unknown"):
        s.define_split(0, "x_cat", {"groups": [["A", "Z"], ["B", "C", "D"]]}, category=CAT, reason=REASON)


def test_define_split_continuous_invalid_shapes_and_chaid_single_threshold(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10, min_child_weight=5.0, weighted=True)
    for bad in (
        {"groups": [[1], [2]]},
        {"thresholds": [50.0], "extra": 1},
        {"thresholds": []},
        {"thresholds": [40.0, 60.0]},
        {"thresholds": [float("nan")]},
        {"thresholds": [float("inf")]},
        {"thresholds": [True]},
        {"thresholds": [9999.0]},
    ):
        with pytest.raises(ValueError):
            s.define_split(0, "x_num", bad, category=CAT, reason=REASON)

    sc = _trained_session(tmp_path, "CHAID", max_depth=1, min_child_size=10, name="ch.csv")
    with pytest.raises(ValueError, match="strictly increasing"):
        sc.define_split(0, "x_num", {"thresholds": [60.0, 40.0]}, category=CAT, reason=REASON)
    with pytest.raises(ValueError, match="strictly increasing"):
        sc.define_split(0, "x_num", {"thresholds": [50.0, 50.0]}, category=CAT, reason=REASON)
    # Single threshold on CHAID uses bin_edges + bin_0/bin_1 (SplitConfig contract)
    sc.define_split(0, "x_num", {"thresholds": [50.0]}, category=CAT, reason=REASON)
    cfg = sc.active_tree.nodes[0].split  # type: ignore[union-attr]
    assert cfg.threshold is None and cfg.bin_edges == (50.0,) and cfg.branches == (("bin_0",), ("bin_1",))


def test_define_split_quest_and_score_split_engines(tmp_path: Path) -> None:
    sq = _trained_session(tmp_path, "QUEST", max_depth=1, min_child_size=10)
    sq.define_split(0, "x_num", {"thresholds": [50.0]}, category=CAT, reason=REASON)
    cfg = sq.active_tree.nodes[0].split  # type: ignore[union-attr]
    assert cfg.method == "QUEST" and cfg.statistic_name == "f" and cfg.threshold == 50.0

    df = _make_dataset(100, seed=9)
    ch_g2 = ChaidEngine(chi2_method="likelihood_ratio")
    sc = ch_g2.score_split(
        df["x_cat"], df["target"], predictor="x_cat",
        predictor_type=PredictorType.NOMINAL, target_type=TargetType.BINARY,
        branches=(("A", "B"), ("C", "D")),
    )
    assert sc.statistic_name == "g2" and sc.bonferroni_multiplier == 1 and sc.n_merges == 0
    assert sc.p_value == sc.p_value_adjusted

    crt_tw = CrtEngine(criterion="twoing")
    st = crt_tw.score_split(
        df["x_num"], df["target"], predictor="x_num",
        predictor_type=PredictorType.CONTINUOUS, target_type=TargetType.BINARY,
        threshold=50.0,
    )
    assert st.statistic_name == "twoing_gain" and st.statistic == st.impurity_gain


# ---------------------------------------------------------------------------
# 7. Reversible history (§6.1.5)
# ---------------------------------------------------------------------------


def test_edit_undo_redo_round_trip_and_invalidation(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=2, min_child_size=10)
    assert not s.can_undo_intervention and not s.can_redo_intervention
    with pytest.raises(ValueError, match="no manual override available"):
        s.undo_last_intervention()
    with pytest.raises(ValueError, match="no manual override available"):
        s.redo_last_intervention()

    t0 = s.active_tree
    assert t0 is not None
    fp0 = t0.params_fingerprint

    s.remove_branch(0, category=CAT, reason=REASON)
    t1 = s.active_tree
    assert s.can_undo_intervention and not s.can_redo_intervention
    assert t1.params_fingerprint == f"{fp0}-i1"  # type: ignore[union-attr]

    s.undo_last_intervention()
    assert not s.can_undo_intervention and s.can_redo_intervention
    assert s.active_tree.nodes == t0.nodes  # type: ignore[union-attr]
    assert s.state.manual_overrides[-1][2] == "revert_override"

    s.redo_last_intervention()
    assert s.can_undo_intervention and not s.can_redo_intervention
    assert s.active_tree.nodes == t1.nodes  # type: ignore[union-attr]
    assert s.state.manual_overrides[-1][2] == "redo_override"
    assert len(s.state.manual_overrides) == 3

    # Intervene_node compatibility (BANKING strict audit requires category + >=10 non-ws reason)
    audit_payload = {"category": CAT, "reason": REASON}
    s.intervene_node(0, "revert_override", payload=audit_payload)
    assert s.active_tree.nodes == t0.nodes  # type: ignore[union-attr]
    s.intervene_node(0, "redo_override", payload=audit_payload)
    assert s.active_tree.nodes == t1.nodes  # type: ignore[union-attr]

    # New edit clears redo
    s.undo_last_intervention()
    assert s.can_redo_intervention
    s.remove_branch(0, category=CAT, reason=REASON)
    assert not s.can_redo_intervention

    # Reset clears both
    s.reset_to_data_loaded()
    assert not s.can_undo_intervention and not s.can_redo_intervention


# ---------------------------------------------------------------------------
# 8. MCP parity 42 == 42 (DEC-76)
# ---------------------------------------------------------------------------


def test_mcp_registry_45_parity_and_min_state() -> None:
    assert len(TOOLS) == 45
    registered = [t.name for t in asyncio.run(mcp_server.app.list_tools())]
    validate_registry_sync(registered)
    by_name = {t.name: t for t in TOOLS}
    for name in ("list_node_candidates", "grow_node", "edit_node_split", "reorder_node_children"):
        assert by_name[name].min_state is FlowState.TRAINED
        assert hasattr(Session, by_name[name].method_name)
    assert by_name["reorder_node_children"].method_name == "move_node_sibling"
    assert by_name["reset_session"].min_state is FlowState.EMPTY
    assert by_name["export_model_json"].min_state is FlowState.TRAINED
    assert by_name["export_model_xml"].min_state is FlowState.TRAINED


def test_mcp_tools_validation_matrix_and_receipts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10)
    monkeypatch.setattr(mcp_server, "_session", s)

    cands = mcp_server.list_node_candidates(0)
    json.dumps(cands, allow_nan=False)

    # grow_node validation
    with pytest.raises(ValueError, match=r"\[mcp\]"):
        mcp_server.grow_node("bad_action", CAT, REASON)
    with pytest.raises(ValueError, match=r"\[mcp\]"):
        mcp_server.grow_node("grow_branch", CAT, REASON)
    with pytest.raises(ValueError, match=r"\[mcp\]"):
        mcp_server.grow_node("remove_one_level", CAT, REASON, node_id=0)
    with pytest.raises(ValueError, match=r"\[mcp\]"):
        mcp_server.grow_node("grow_one_level", CAT, REASON, max_additional_depth=2)
    with pytest.raises(ValueError, match="10"):
        mcp_server.grow_node("grow_one_level", CAT, "short")

    r1 = mcp_server.grow_node("grow_one_level", CAT, REASON)
    json.dumps(r1, allow_nan=False)
    assert r1["action"] == "grow_one_level"
    assert r1["invalidated_oos_oot"] is True
    assert r1["can_undo"] is True and r1["can_redo"] is False

    # edit_node_split validation
    with pytest.raises(ValueError, match=r"\[mcp\]"):
        mcp_server.edit_node_split("select_predictor", 0, CAT, REASON)
    with pytest.raises(ValueError, match=r"\[mcp\]"):
        mcp_server.edit_node_split("select_surrogate", 0, CAT, REASON, predictor="x_num", surrogate_index=0)
    with pytest.raises(ValueError, match=r"\[mcp\]"):
        mcp_server.edit_node_split(
            "define_split", 0, CAT, REASON, predictor="x_num", split_spec={"thresholds": [float("nan")]}
        )
    r2 = mcp_server.edit_node_split(
        "define_split", 0, CAT, REASON, predictor="x_num", split_spec={"thresholds": [50.0]}
    )
    json.dumps(r2, allow_nan=False)
    assert r2["action"] == "define_split"

    # reorder_node_children validation
    with pytest.raises(ValueError, match=r"\[mcp\]"):
        mcp_server.reorder_node_children(1, "up", CAT, REASON)
    with pytest.raises(ValueError, match="threshold"):
        mcp_server.reorder_node_children(1, "right", CAT, REASON)

    # Undo & redo via intervene_node (BANKING strict audit requires category + >=10 non-ws reason)
    audit_payload = {"category": CAT, "reason": REASON}
    mcp_server.intervene_node(0, "revert_override", payload=audit_payload)
    mcp_server.intervene_node(0, "redo_override", payload=audit_payload)
    assert len(s.state.manual_overrides) == 4


def test_move_node_sibling_ordinal_routing_invariance(tmp_path: Path) -> None:
    df = _make_dataset(180, seed=15)
    s = _trained_session(tmp_path, "CHAID", max_depth=1, min_child_size=5, df=df)
    s.define_split(0, "x_ord", {"groups": [["1_low"], ["2_mid"], ["3_high"]]}, category=CAT, reason=REASON)
    t0 = s.active_tree
    assert t0 is not None
    sig0 = [_leaf_rule_signature(t0, int(i)) for i in predict_leaf_assignment(t0, s._X_train)]
    c2 = t0.nodes[0].child_ids[2]
    s.move_node_sibling(c2, "left", category=CAT, reason=REASON)
    assert s.state.manual_overrides[-1][2] == "move_node_left"
    t1 = s.active_tree
    assert t1 is not None
    sig1 = [_leaf_rule_signature(t1, int(i)) for i in predict_leaf_assignment(t1, s._X_train)]
    assert sig0 == sig1


def test_grow_branch_unbounded_and_errors(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10)
    with pytest.raises(ValueError, match="not a leaf"):
        s.grow_branch(0, category=CAT, reason=REASON)
    leaf_id = next(nd.node_id for nd in s.active_tree.nodes if nd.is_leaf)  # type: ignore[union-attr]
    s.grow_branch(leaf_id, max_additional_depth=None, category=CAT, reason=REASON)
    assert "'max_additional_depth': None" in s.state.manual_overrides[-1][3]

    s_tiny = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=120, name="tiny.csv")
    with pytest.raises(ValueError, match="could not split"):
        s_tiny.grow_branch(0, category=CAT, reason=REASON)


def test_define_split_min_child_weight_and_str_label_matching(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "x": [1.0, 2.0, 3.0, 4.0, 10.0, 20.0, 30.0, 40.0],
            "code": [10, 10, 10, 10, 20, 20, 20, 20],
            "target": [1, 1, 0, 0, 0, 0, 1, 1],
            "w": [0.1, 0.1, 0.1, 0.1, 5.0, 5.0, 5.0, 5.0],
        }
    )
    s = _trained_session(
        tmp_path, "CRT", max_depth=1, min_child_size=2, min_child_weight=1.0,
        df=df, spec={"x": PredictorType.CONTINUOUS, "code": PredictorType.NOMINAL}, weighted=True,
    )
    prev = s.preview_split(0, "x", {"thresholds": [4.0]})
    assert prev["valid"] is False
    assert any("min_child_weight" in v for v in prev["violations"])
    with pytest.raises(ValueError, match="min_child_weight"):
        s.define_split(0, "x", {"thresholds": [4.0]}, category=CAT, reason=REASON)

    s2 = _trained_session(
        tmp_path, "CRT", max_depth=1, min_child_size=2,
        df=df.drop(columns=["w"]), spec={"code": PredictorType.NOMINAL}, name="intcat.csv",
    )
    # String labels match integer-coded categories uniquely.
    s2.define_split(0, "code", {"groups": [["10"], ["20"]]}, category=CAT, reason=REASON)
    assert s2.active_tree.nodes[0].split.branches == ((10,), (20,))  # type: ignore[union-attr]


def test_select_predictor_forced_oracle_and_ineligible(tmp_path: Path) -> None:
    df = _make_dataset(180, seed=29)
    spec = {
        "x_num": PredictorType.CONTINUOUS,
        "x_cat": PredictorType.NOMINAL,
        "x_const": PredictorType.NOMINAL,
    }
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10, df=df, spec=spec)
    with pytest.raises(ValueError, match="not eligible"):
        s.select_predictor(0, "x_const", category=CAT, reason=REASON)
    with pytest.raises(ValueError, match="unknown predictor"):
        s.select_predictor(0, "missing_col", category=CAT, reason=REASON)

    cur = s.active_tree.nodes[0].split.predictor  # type: ignore[union-attr]
    alt = "x_cat" if cur == "x_num" else "x_num"
    s.select_predictor(0, alt, category=CAT, reason=REASON)
    s_ref = _trained_session(
        tmp_path, "CRT", max_depth=1, min_child_size=10, df=df, spec={alt: spec[alt]}, name="ref.csv"
    )
    assert s.active_tree.nodes[0].split == s_ref.active_tree.nodes[0].split  # type: ignore[union-attr]


def test_define_split_priors_equal_and_missing_hook(tmp_path: Path) -> None:
    df = _make_dataset(160, seed=31)
    s = _trained_session(
        tmp_path, "CRT", max_depth=1, min_child_size=10, df=df, priors="equal",
        spec={"x_num": PredictorType.CONTINUOUS},
    )
    s.define_split(0, "x_num", {"thresholds": [50.0]}, category=CAT, reason=REASON)
    assert s.active_tree.nodes[1].predicted_class_index is not None  # type: ignore[union-attr]
    assert s.active_tree.nodes[2].predicted_class_index is not None  # type: ignore[union-attr]

    s._last_train_engine = object()
    with pytest.raises(ValueError, match="cannot score manual splits"):
        s.define_split(0, "x_num", {"thresholds": [45.0]}, category=CAT, reason=REASON)


def test_session_dispatchers_and_list_candidates_leaf_and_rama(tmp_path: Path) -> None:
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10)
    with pytest.raises(ValueError, match="invalid grow_node action"):
        s.grow_node("nope", category=CAT, reason=REASON)
    with pytest.raises(ValueError, match="invalid edit_node_split action"):
        s.edit_node_split("nope", 0, category=CAT, reason=REASON)
    leaf_id = next(nd.node_id for nd in s.active_tree.nodes if nd.is_leaf)  # type: ignore[union-attr]
    cands = s.list_node_candidates(leaf_id)
    assert cands["node"]["is_leaf"] is True
    assert cands["surrogates"] == []

    # Trigger rama_insuficiente in list_node_candidates
    df = pd.DataFrame({"x": [1.0] * 3 + [100.0] * 47, "target": [1] * 3 + [0] * 47})
    sr = _trained_session(
        tmp_path, "CRT", max_depth=1, min_child_size=10, df=df,
        spec={"x": PredictorType.CONTINUOUS}, name="rama.csv",
    )
    entry = sr.list_node_candidates(0)["predictors"][0]
    assert entry["eligible"] is False and entry["skip_reason"] == "rama_insuficiente"


def test_mcp_untrained_gating_and_reorder_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_server, "_session", Session())
    with pytest.raises(ValueError, match="trained model"):
        mcp_server.list_node_candidates(0)

    df = _make_dataset(180, seed=19)
    s = _trained_session(
        tmp_path, "CHAID", max_depth=1, min_child_size=10, df=df,
        spec={"x_cat": PredictorType.NOMINAL},
    )
    monkeypatch.setattr(mcp_server, "_session", s)
    c0 = s.active_tree.nodes[0].child_ids[0]  # type: ignore[union-attr]
    rec = mcp_server.reorder_node_children(c0, "right", CAT, REASON)
    json.dumps(rec, allow_nan=False)
    assert rec["action"] == "move_node_right"
    assert rec["manual_overrides_count"] == 1


# ---------------------------------------------------------------------------
# DEC-78 Pass 1 — Ordinal mode imputation, canonical -iN, CHAID preview, .tgproj v2
# ---------------------------------------------------------------------------


def test_dec78_numeric_ordinal_mode_imputation_and_tiebreak() -> None:
    from treegov.core.imputation import TrainOnlyImputer

    df = pd.DataFrame(
        {
            "DELINQ": [0.0, 0.0, 0.0, 1.0, 2.0, np.nan],
            "RATING": [2.0, 1.0, 2.0, 1.0, np.nan, np.nan],
            "AMOUNT": [10.0, 20.0, 30.0, 40.0, np.nan, 50.0],
        }
    )
    imp = TrainOnlyImputer()
    spec = imp.fit(
        df,
        {
            "DELINQ": PredictorType.ORDINAL,
            "RATING": PredictorType.ORDINAL,
            "AMOUNT": PredictorType.CONTINUOUS,
        },
    )
    assert spec.modes["DELINQ"] == 0.0
    assert spec.modes["RATING"] == 1.0  # deterministic tie-break: smallest orderable value
    assert spec.means == {"AMOUNT": 30.0}
    out = imp.transform(df)
    assert out["DELINQ"].iloc[5] == 0.0
    assert out["RATING"].iloc[4] == 1.0
    assert out["AMOUNT"].iloc[4] == 30.0


def test_dec78_canonical_override_fingerprint_no_chaining(tmp_path: Path) -> None:
    from treegov.core._session_interventions import _base_override_fingerprint

    assert _base_override_fingerprint("abc123") == "abc123"
    assert _base_override_fingerprint("abc123-i1-i2-i9") == "abc123"
    assert _base_override_fingerprint("abc123-p-i1-i2") == "abc123-p"

    df = _make_dataset(220, seed=41)
    s = _trained_session(tmp_path, "CRT", max_depth=1, min_child_size=10, df=df)
    base_fp = s.active_tree.params_fingerprint  # type: ignore[union-attr]

    # 5 consecutive structural edits + undo + redo -> -i1 .. -i7, zero -i1-i2 chaining.
    thresholds = [45.0, 48.0, 52.0, 55.0, 50.0]
    for idx, thr in enumerate(thresholds, start=1):
        s.define_split(0, "x_num", {"thresholds": [thr]}, category=CAT, reason=REASON)
        assert s.active_tree.params_fingerprint == f"{base_fp}-i{idx}"  # type: ignore[union-attr]
        assert "-i1-i2" not in s.active_tree.params_fingerprint  # type: ignore[union-attr]

    s.undo_last_intervention()
    assert s.active_tree.params_fingerprint == f"{base_fp}-i6"  # type: ignore[union-attr]
    s.redo_last_intervention()
    assert s.active_tree.params_fingerprint == f"{base_fp}-i7"  # type: ignore[union-attr]

    # Verify fp_before and fp_after are strictly distinct and monotonic across all 7 rows.
    rows = s.state.manual_overrides
    assert len(rows) == 7
    expected_before = [base_fp] + [f"{base_fp}-i{k}" for k in range(1, 7)]
    expected_after = [f"{base_fp}-i{k}" for k in range(1, 8)]
    assert [r[4] for r in rows] == expected_before
    assert [r[5] for r in rows] == expected_after


def test_dec78_chaid_continuous_preview_merges_contiguous_bins(tmp_path: Path) -> None:
    from treegov.core._session_structure import _preview_str
    from treegov.core.types import SplitConfig

    # Unit oracle: contiguous runs merge cleanly; non-contiguous uses " U ".
    cfg_contig = SplitConfig(
        predictor="income",
        method="CHAID",
        statistic=25.0,
        statistic_name="chi2",
        df=(2,),
        parent_n=300,
        child_ns=(100, 100, 100),
        p_value=0.001,
        p_value_adjusted=0.005,
        bonferroni_multiplier=5,
        n_merges=3,
        bin_edges=(1513.43, 1868.62, 2755.61, 4728.4, 7095.86),
        branches=(
            ("bin_0", "bin_1", "bin_2"),
            ("bin_3",),
            ("bin_4", "bin_5"),
        ),
    )
    assert _preview_str(cfg_contig) == "(-inf, 2755.61] | (2755.61, 4728.4] | (4728.4, +inf)"

    cfg_noncontig = SplitConfig(
        predictor="income",
        method="CHAID",
        statistic=25.0,
        statistic_name="chi2",
        df=(1,),
        parent_n=300,
        child_ns=(150, 150),
        p_value=0.001,
        p_value_adjusted=0.005,
        bonferroni_multiplier=5,
        n_merges=3,
        bin_edges=(10.0, 20.0, 30.0),
        branches=(("bin_0", "bin_2"), ("bin_1", "bin_3")),
    )
    assert _preview_str(cfg_noncontig) == "(-inf, 10] U (20, 30] | (10, 20] U (30, +inf)"

    # End-to-end CHAID list_node_candidates check: zero adjacent U chains.
    df = _make_dataset(300, seed=53)
    s = _trained_session(tmp_path, "CHAID", max_depth=2, min_child_size=15, df=df)
    cands = s.list_node_candidates(0)
    x_num_entry = next(p for p in cands["predictors"] if p["predictor"] == "x_num")
    assert x_num_entry["eligible"] is True
    assert " U " not in x_num_entry["split_preview"]
    assert x_num_entry["split_preview"].startswith("(-inf, ")
    assert x_num_entry["split_preview"].endswith(", +inf)")


def test_dec78_tgproj_v2_roundtrip_and_session_restore(tmp_path: Path) -> None:
    from treegov.core.project_io import (
        PROJECT_SCHEMA_VERSION,
        deserialize_imputation_spec,
        deserialize_tree_model,
        load_project,
        save_project,
        serialize_imputation_spec,
        serialize_tree_model,
    )

    df = _make_dataset(260, seed=67)
    s = _trained_session(tmp_path, "CRT", max_depth=3, min_child_size=12, df=df)
    # Apply one audited edit and one CCP prune to exercise full persistence metadata.
    s.define_split(0, "x_num", {"thresholds": [50.0]}, category=CAT, reason=REASON)
    base_tree = s.state.tree
    assert base_tree is not None
    seq = s.get_prune_sequence()
    assert seq
    s.prune(seq[0]["alpha"])
    pruned_tree = s.state.pruned_tree
    assert pruned_tree is not None
    imp_spec = s._imputer.spec  # type: ignore[union-attr]

    # Also build a univariate child session to test UNIVARIATE scope persistence.
    uni_child = s.create_univariate_child_session("x_num", max_depth=2)
    uni_tree = uni_child.active_tree
    assert uni_tree is not None
    assert uni_child.model_scope == "UNIVARIATE"

    manifest = {
        "schema_version": PROJECT_SCHEMA_VERSION,
        "dataset_ref": "synthetic_credit.csv",
        "dataset_sha256": "b" * 64,
        "utc_timestamp": "2026-12-21T22:00:00Z",
        "trees": {
            "tree-multi": {
                "name": "Champion CRT",
                "engine": "CRT",
                "train_params": {"max_depth": 3, "min_child_size": 12},
                "seed": 42,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "params_fingerprint": pruned_tree.params_fingerprint,
                "manual_overrides": [list(r) for r in s.state.manual_overrides],
                "model_scope": "MULTIVARIATE",
                "univariate_predictor": None,
                "tree_snapshot": serialize_tree_model(
                    base_tree,
                    target="target",
                    target_type="BINARY",
                    predictors=["x_num", "x_ord", "x_cat"],
                ),
                "pruned_tree_snapshot": serialize_tree_model(pruned_tree),
                "prune_alpha": float(s.state.prune_alpha),  # type: ignore[arg-type]
                "imputer_spec": serialize_imputation_spec(imp_spec),
                "summary_metrics": {"n_nodes": len(pruned_tree.nodes)},
            },
            "tree-uni": {
                "name": "Univariate x_num",
                "engine": "CRT",
                "train_params": {"max_depth": 2, "min_child_size": 12},
                "seed": 42,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "params_fingerprint": uni_tree.params_fingerprint,
                "manual_overrides": [],
                "model_scope": "UNIVARIATE",
                "univariate_predictor": "x_num",
                "tree_snapshot": serialize_tree_model(uni_tree),
                "imputer_spec": serialize_imputation_spec(uni_child._imputer.spec),  # type: ignore[union-attr]
            },
        },
    }
    json.dumps(manifest, allow_nan=False)

    proj_path = tmp_path / "phase94_v2.tgproj"
    save_project(manifest, proj_path)
    loaded = load_project(proj_path)
    assert loaded["schema_version"] == "2.0"

    # Exact TreeModel & ImputationSpec equality after round-trip.
    t_multi = loaded["trees"]["tree-multi"]  # type: ignore[index]
    assert deserialize_tree_model(t_multi["tree_snapshot"]) == base_tree
    assert deserialize_tree_model(t_multi["pruned_tree_snapshot"]) == pruned_tree
    assert deserialize_imputation_spec(t_multi["imputer_spec"]) == imp_spec

    # Rehydrate MULTIVARIATE session via Session.restore_persisted_tree.
    restored = Session()
    restored.restore_persisted_tree(
        t_multi["tree_snapshot"],
        pruned_tree=t_multi["pruned_tree_snapshot"],
        prune_alpha=t_multi["prune_alpha"],
        manual_overrides=t_multi["manual_overrides"],
        model_scope=t_multi["model_scope"],
        univariate_predictor=t_multi["univariate_predictor"],
        imputer_spec=t_multi["imputer_spec"],
        spec=s.state.spec,
        target="target",
        train_params=t_multi["train_params"],
        apply_jeffreys=True,
        pd_floor=0.0005,
        seed=42,
    )
    assert restored.state.state.name == "TRAINED"
    assert restored.state.tree == base_tree
    assert restored.state.pruned_tree == pruned_tree
    assert restored.active_tree == pruned_tree
    assert restored.state.manual_overrides == s.state.manual_overrides
    assert restored.model_scope == "MULTIVARIATE"

    # Summary, SQL export, and batch scoring work immediately on the restored session.
    summary = restored.get_summary()
    assert summary is not None
    assert summary["model"]["governance_mode"] == "BANKING"
    assert summary["model"]["fingerprint"] == pruned_tree.params_fingerprint
    sql = restored.export_to_sql()
    assert sql is not None and "CASE" in sql

    score_in = tmp_path / "score_in.csv"
    score_out = tmp_path / "score_out.csv"
    df.head(20).drop(columns=["target"]).to_csv(score_in, index=False)
    batch_res = restored.score_batch(str(score_in), str(score_out))
    assert batch_res["scored_rows"] == 20
    assert score_out.exists()

    # Interactive growth fails fast cleanly without live training cache.
    with pytest.raises(ValueError, match="retrain the model"):
        restored.grow_one_level(category=CAT, reason=REASON)

    # Rehydrate UNIVARIATE session and verify scope provenance.
    t_uni = loaded["trees"]["tree-uni"]  # type: ignore[index]
    restored_uni = Session()
    restored_uni.restore_persisted_tree(
        t_uni["tree_snapshot"],
        model_scope=t_uni["model_scope"],
        univariate_predictor=t_uni["univariate_predictor"],
        imputer_spec=t_uni["imputer_spec"],
        train_params=t_uni["train_params"],
        apply_jeffreys=True,
        pd_floor=0.0005,
    )
    assert restored_uni.model_scope == "UNIVARIATE"
    assert restored_uni.univariate_predictor == "x_num"
    assert restored_uni.active_tree == uni_tree


# ---------------------------------------------------------------------------
# DEC-79 Pass 1 — max_depth=0 root-only mode, .tgproj v2 dataset_n_rows,
#                 per-node Testing/OOT class breakdown & MCP parity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("engine", ["CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST"])
def test_dec79_max_depth_zero_root_only_and_interactive_ops(
    tmp_path: Path, engine: str
) -> None:
    df = _make_dataset(200, seed=79)
    s = _trained_session(
        tmp_path,
        engine,
        max_depth=0,
        min_child_size=10,
        df=df,
        name=f"root0_{engine}.csv",
    )
    t = s.active_tree
    assert t is not None
    assert len(t.nodes) == 1
    root = t.nodes[0]
    assert root.node_id == 0
    assert root.depth == 0
    assert root.is_leaf is True
    assert root.split is None
    assert root.child_ids == ()
    assert root.leaf_reason == "profundidad_maxima"
    assert root.n == len(df)
    assert sum(root.n_events) == root.n
    assert math.isclose(sum(root.pd_final), 1.0, abs_tol=1e-12)
    assert len(t.params_fingerprint) == 16

    # Summary, rules, and all exporters work cleanly on a 1-node root tree.
    summary = s.get_summary()
    assert summary is not None
    assert summary["model"]["n_nodes"] == 1
    assert summary["model"]["n_terminal"] == 1
    assert summary["model"]["max_depth"] == 0
    assert summary["governance"]["max_depth_param"] == 0
    assert s.get_rules(format="markdown") is not None
    assert s.export_to_sql() is not None
    assert s.export_to_python() is not None
    assert s.export_to_markdown() is not None
    assert s.export_model_json() is not None
    assert s.export_model_xml() is not None

    # Interactive select_predictor(0, ...)
    cands = s.list_node_candidates(0)["predictors"]
    first_elig = next(p["predictor"] for p in cands if p["eligible"])
    s.select_predictor(0, first_elig, category=CAT, reason=REASON)
    assert len(s.active_tree.nodes) > 1  # type: ignore[union-attr]
    assert s.active_tree.nodes[0].split.predictor == first_elig  # type: ignore[union-attr]

    # Undo back to root-only, then define_split(0, ...)
    s.undo_last_intervention()
    assert len(s.active_tree.nodes) == 1  # type: ignore[union-attr]
    s.define_split(0, "x_num", {"thresholds": [50.0]}, category=CAT, reason=REASON)
    assert len(s.active_tree.nodes) == 3  # type: ignore[union-attr]

    # Undo back to root-only, then grow_one_level(0, ...)
    s.undo_last_intervention()
    assert len(s.active_tree.nodes) == 1  # type: ignore[union-attr]
    s.grow_one_level(0, category=CAT, reason=REASON)
    assert len(s.active_tree.nodes) > 1  # type: ignore[union-attr]

    # Undo back to root-only, then grow_branch(0, ...)
    s.undo_last_intervention()
    assert len(s.active_tree.nodes) == 1  # type: ignore[union-attr]
    s.grow_branch(0, max_additional_depth=1, category=CAT, reason=REASON)
    assert len(s.active_tree.nodes) > 1  # type: ignore[union-attr]


def test_dec79_max_depth_validation_and_fingerprint_stability(tmp_path: Path) -> None:
    df = _make_dataset(160, seed=81)
    X = df[["x_num", "x_cat"]]
    y = df["target"]
    spec = {"x_num": PredictorType.CONTINUOUS, "x_cat": PredictorType.NOMINAL}

    for bad_md in (-1, -5, True, False):
        with pytest.raises(ValueError, match="max_depth"):
            TreeBuilder(
                CrtEngine(),
                target_type=TargetType.BINARY,
                target_class=1,
                class_labels=("Bad", "Good"),
                max_depth=bad_md,  # type: ignore[arg-type]
            )

    # max_depth >= 1 keeps leaf_reason == "max_depth" and distinct fingerprint from max_depth=0.
    m0 = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("Bad", "Good"),
        max_depth=0,
        min_child_size=10,
    ).build(X, y, spec)
    m1 = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("Bad", "Good"),
        max_depth=1,
        min_child_size=10,
    ).build(X, y, spec)
    assert m0.nodes[0].leaf_reason == "profundidad_maxima"
    assert all(nd.leaf_reason == "max_depth" for nd in m1.nodes[1:])
    assert m0.params_fingerprint != m1.params_fingerprint


def test_dec79_tgproj_v2_dataset_n_rows_roundtrip_and_fallback(tmp_path: Path) -> None:
    from treegov.core.project_io import (
        PROJECT_SCHEMA_VERSION,
        load_project,
        save_project,
        serialize_tree_model,
        validate_project_manifest,
    )

    df = _make_dataset(250, seed=83)
    s = _trained_session(tmp_path, "CRT", max_depth=2, min_child_size=12, df=df, scheme="holdout")
    tree = s.active_tree
    assert tree is not None
    # Holdout train has 70% of 250 = 175 rows; full dataset has 250 rows.
    assert tree.nodes[0].n == 175

    manifest = {
        "schema_version": PROJECT_SCHEMA_VERSION,
        "dataset_ref": "portfolio_250.csv",
        "dataset_sha256": "c" * 64,
        "dataset_n_rows": 250,
        "utc_timestamp": "2026-12-24T20:00:00Z",
        "trees": {
            "t-with-rows": {
                "name": "Tree With Rows",
                "engine": "CRT",
                "train_params": {"max_depth": 2, "min_child_size": 12},
                "seed": 42,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "params_fingerprint": tree.params_fingerprint,
                "manual_overrides": [],
                "dataset_n_rows": 250,
                "tree_snapshot": serialize_tree_model(tree),
            },
            "t-omitted": {
                "name": "Tree Omitted Rows",
                "engine": "CRT",
                "train_params": {"max_depth": 2, "min_child_size": 12},
                "seed": 42,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "params_fingerprint": tree.params_fingerprint,
                "manual_overrides": [],
                "tree_snapshot": serialize_tree_model(tree),
            },
        },
    }
    proj = tmp_path / "dec79_rows.tgproj"
    save_project(manifest, proj)
    loaded = load_project(proj)
    assert loaded["dataset_n_rows"] == 250
    assert loaded["trees"]["t-with-rows"]["dataset_n_rows"] == 250  # type: ignore[index]
    assert "dataset_n_rows" not in loaded["trees"]["t-omitted"]  # type: ignore[index]

    # Rehydrate with persisted dataset_n_rows -> reports exact 250 in get_summary().
    s_restored = Session()
    s_restored.restore_persisted_tree(
        loaded["trees"]["t-with-rows"]["tree_snapshot"],  # type: ignore[index]
        train_params={"max_depth": 2, "min_child_size": 12},
        apply_jeffreys=True,
        pd_floor=0.0005,
        dataset_n_rows=loaded["trees"]["t-with-rows"]["dataset_n_rows"],  # type: ignore[index]
    )
    summary_full = s_restored.get_summary()
    assert summary_full is not None
    assert summary_full["dataset"]["n_rows"] == 250

    # Rehydrate without dataset_n_rows -> falls back cleanly to root.n (175, never 0).
    s_fallback = Session()
    s_fallback.restore_persisted_tree(
        loaded["trees"]["t-omitted"]["tree_snapshot"],  # type: ignore[index]
        train_params={"max_depth": 2, "min_child_size": 12},
        apply_jeffreys=True,
        pd_floor=0.0005,
    )
    summary_fb = s_fallback.get_summary()
    assert summary_fb is not None
    assert summary_fb["dataset"]["n_rows"] == 175

    # Reject invalid dataset_n_rows (bool or negative).
    for bad_val in (True, -1, "250"):
        bad_m = dict(manifest)
        bad_m["dataset_n_rows"] = bad_val
        with pytest.raises(ValueError, match="dataset_n_rows"):
            validate_project_manifest(bad_m)
        with pytest.raises(ValueError, match="dataset_n_rows"):
            Session().restore_persisted_tree(tree, dataset_n_rows=bad_val)  # type: ignore[arg-type]


def test_dec79_node_sample_breakdown_testing_and_oot_conservation(tmp_path: Path) -> None:
    df_dev = _make_dataset(300, seed=89)
    df_oot = _make_dataset(120, seed=97)
    oot_csv = tmp_path / "oot.csv"
    df_oot.to_csv(oot_csv, index=False)

    s = _trained_session(
        tmp_path, "CRT", max_depth=3, min_child_size=12, df=df_dev, scheme="holdout"
    )
    s.evaluate_oos()
    s.load_oot(str(oot_csv))
    s.evaluate_oot()

    tree = s.active_tree
    assert tree is not None
    k_classes = len(tree.class_labels)

    for sample_name, expected_n in (("Testing", len(s._X_test)), ("OOT", len(s._X_oot))):  # type: ignore[arg-type]
        bd = s.get_node_sample_breakdown(sample_name)
        json.dumps(bd, allow_nan=False)
        assert set(bd.keys()) == {nd.node_id for nd in tree.nodes}

        # Root conservation
        root_row = bd[tree.root_id]
        assert root_row["n"] == expected_n
        assert math.isclose(float(root_row["pct_pop"]), 100.0, abs_tol=1e-9)  # type: ignore[arg-type]
        assert sum(root_row["class_counts"]) == expected_n  # type: ignore[arg-type]

        # Per-node invariants and parent == sum(children) conservation
        for nd in tree.nodes:
            row = bd[nd.node_id]
            n_val = int(row["n"])  # type: ignore[arg-type]
            counts = row["class_counts"]
            rates = row["class_rates"]
            assert isinstance(counts, list) and len(counts) == k_classes
            assert isinstance(rates, list) and len(rates) == k_classes
            assert sum(counts) == n_val
            if n_val > 0:
                assert math.isclose(sum(rates), 1.0, abs_tol=1e-12)
                assert math.isclose(
                    float(row["event_rate"]), float(rates[tree.target_class_index]), abs_tol=1e-12  # type: ignore[arg-type]
                )
            else:
                assert all(r == 0.0 for r in rates)
                assert row["event_rate"] == 0.0
            if not nd.is_leaf:
                assert sum(int(bd[cid]["n"]) for cid in nd.child_ids) == n_val  # type: ignore[arg-type]
                for c_idx in range(k_classes):
                    assert (
                        sum(int(bd[cid]["class_counts"][c_idx]) for cid in nd.child_ids)  # type: ignore[index]
                        == counts[c_idx]
                    )

    with pytest.raises(ValueError, match="invalid sample"):
        s.get_node_sample_breakdown("Training")


def test_dec79_mcp_train_max_depth_zero_and_45_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert len(TOOLS) == 45
    registered = [t.name for t in asyncio.run(mcp_server.app.list_tools())]
    validate_registry_sync(registered)

    df = _make_dataset(180, seed=101)
    csv_path = tmp_path / "mcp_md0.csv"
    df.to_csv(csv_path, index=False)

    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        "target",
        {
            "x_num": PredictorType.CONTINUOUS,
            "x_cat": PredictorType.NOMINAL,
            "x_ord": PredictorType.ORDINAL,
        },
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
    )
    s.partition(scheme="holdout", seed=42)
    monkeypatch.setattr(mcp_server, "_session", s)

    with pytest.raises(ValueError, match="max_depth"):
        mcp_server.train(engine="CRT", max_depth=-1, min_child_size=10)

    res = mcp_server.train(engine="CRT", max_depth=0, min_child_size=10)
    json.dumps(res, allow_nan=False)
    assert s.active_tree is not None
    assert len(s.active_tree.nodes) == 1
    assert s.active_tree.nodes[0].leaf_reason == "profundidad_maxima"


# ---------------------------------------------------------------------------
# DEC-80 Pass 1 — Cross-engine univariate isolation & non-destructive
#                 .tgproj v2 live training-cache rehydration
# ---------------------------------------------------------------------------


def test_dec80_cross_engine_univariate_engine_params_isolation(tmp_path: Path) -> None:
    df = _make_dataset(260, seed=180)
    csv_path = tmp_path / "dec80_uni.csv"
    df.to_csv(csv_path, index=False)

    # 1. Source Session trained with CRT + explicit CRT-only engine_params
    s_crt = Session()
    s_crt.load_dataset(str(csv_path))
    s_crt.fix_spec(
        "target",
        {
            "x_num": PredictorType.CONTINUOUS,
            "x_ord": PredictorType.ORDINAL,
            "x_cat": PredictorType.NOMINAL,
        },
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
    )
    s_crt.partition(train_frac=0.7, seed=42, scheme="holdout")
    s_crt.train(
        "CRT",
        max_depth=3,
        min_child_size=12,
        engine_params={"criterion": "gini", "max_surrogates": 3},
    )
    crt_fp_before = s_crt.active_tree.params_fingerprint  # type: ignore[union-attr]

    # Run univariate study with CHAID_EXHAUSTIVE: must NOT inherit CRT params.
    rows_exh = s_crt.run_univariate_study(
        method="CHAID_EXHAUSTIVE",
        max_depth=2,
        min_child_size=12,
    )
    assert len(rows_exh) == 3
    assert all(r.get("error") is None for r in rows_exh)
    assert s_crt.active_tree.params_fingerprint == crt_fp_before  # type: ignore[union-attr]

    # Promoting a univariate child from the cross-engine study must also succeed cleanly.
    child_exh = s_crt.create_univariate_child_session("x_num", max_depth=2)
    assert child_exh.active_tree is not None
    assert child_exh.active_tree.method == "CHAID_EXHAUSTIVE"

    # 2. Reverse direction: source Session trained with CHAID + chi2_method='likelihood_ratio'
    s_chaid = Session()
    s_chaid.load_dataset(str(csv_path))
    s_chaid.fix_spec(
        "target",
        {
            "x_num": PredictorType.CONTINUOUS,
            "x_ord": PredictorType.ORDINAL,
            "x_cat": PredictorType.NOMINAL,
        },
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
    )
    s_chaid.partition(train_frac=0.7, seed=42, scheme="holdout")
    s_chaid.train(
        "CHAID",
        max_depth=3,
        min_child_size=12,
        engine_params={"chi2_method": "likelihood_ratio"},
    )

    for target_engine in ("CRT", "QUEST"):
        rows_other = s_chaid.run_univariate_study(
            method=target_engine,
            max_depth=2,
            min_child_size=12,
        )
        assert len(rows_other) == 3
        assert all(r.get("error") is None for r in rows_other)

    # 3. Same-engine study still inherits valid cached engine_params and drops unknown keys.
    s_chaid._last_train_params["engine_params"] = {  # type: ignore[index]
        "chi2_method": "likelihood_ratio",
        "criterion": "gini",  # foreign CRT key must be dropped
    }
    rows_same = s_chaid.run_univariate_study(
        method="CHAID",
        max_depth=2,
        min_child_size=12,
    )
    assert len(rows_same) == 3
    assert all(r.get("error") is None for r in rows_same)
    assert s_chaid._univariate_meta is not None
    assert s_chaid._univariate_meta["train_params"]["engine_params"] == {
        "chi2_method": "likelihood_ratio"
    }


def test_dec80_tgproj_v2_non_destructive_live_cache_rehydration(tmp_path: Path) -> None:
    from treegov.core.project_io import (
        PROJECT_SCHEMA_VERSION,
        load_project,
        save_project,
        serialize_imputation_spec,
        serialize_tree_model,
    )

    df = _make_dataset(260, seed=182)
    csv_path = tmp_path / "dec80_rehydrate.csv"
    df.to_csv(csv_path, index=False)

    # Train a CRT model with explicit engine_params and apply one manual edit (-i1).
    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        "target",
        {
            "x_num": PredictorType.CONTINUOUS,
            "x_ord": PredictorType.ORDINAL,
            "x_cat": PredictorType.NOMINAL,
        },
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
    )
    s.partition(train_frac=0.7, seed=42, scheme="holdout")
    s.train(
        "CRT",
        max_depth=1,
        min_child_size=12,
        engine_params={"criterion": "gini", "max_surrogates": 3},
    )
    s.define_split(0, "x_num", {"thresholds": [50.0]}, category=CAT, reason=REASON)

    saved_tree = s.state.tree
    assert saved_tree is not None
    assert saved_tree.params_fingerprint.endswith("-i1")
    saved_overrides = s.state.manual_overrides
    assert len(saved_overrides) == 1
    imp_spec = s._imputer.spec  # type: ignore[union-attr]

    manifest = {
        "schema_version": PROJECT_SCHEMA_VERSION,
        "dataset_ref": str(csv_path),
        "dataset_sha256": "d" * 64,
        "dataset_n_rows": len(df),
        "utc_timestamp": "2026-12-25T10:00:00Z",
        "trees": {
            "t-wip": {
                "name": "WIP CRT",
                "engine": "CRT",
                "train_params": {
                    "max_depth": 1,
                    "min_parent_size": None,
                    "min_child_size": 12,
                    "min_child_weight": None,
                    "pd_floor": 0.0005,
                    "apply_jeffreys": True,
                    "target_type": "binary",
                    "engine_params": {"criterion": "gini", "max_surrogates": 3},
                },
                "spec": {
                    "x_num": "CONTINUOUS",
                    "x_ord": "ORDINAL",
                    "x_cat": "NOMINAL",
                },
                "partition": {
                    "scheme": "holdout",
                    "train_frac": 0.7,
                    "seed": 42,
                    "stratify_by": "count",
                },
                "validation_scheme": "holdout",
                "seed": 42,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "params_fingerprint": saved_tree.params_fingerprint,
                "manual_overrides": [list(r) for r in saved_overrides],
                "model_scope": "MULTIVARIATE",
                "univariate_predictor": None,
                "dataset_n_rows": len(df),
                "tree_snapshot": serialize_tree_model(
                    saved_tree,
                    target="target",
                    target_type="binary",
                    predictors=["x_num", "x_ord", "x_cat"],
                ),
                "imputer_spec": serialize_imputation_spec(imp_spec),
            }
        },
    }
    proj_path = tmp_path / "dec80_rehydrate.tgproj"
    save_project(manifest, proj_path)
    loaded = load_project(proj_path)
    entry = loaded["trees"]["t-wip"]  # type: ignore[index]
    assert entry["train_params"]["engine_params"] == {  # type: ignore[index]
        "criterion": "gini",
        "max_surrogates": 3,
    }
    assert entry["validation_scheme"] == "holdout"

    # Reopen WITH matching df -> non-destructive live cache rehydration!
    reopened = Session()
    reopened.restore_persisted_tree(
        entry["tree_snapshot"],
        manual_overrides=entry["manual_overrides"],
        model_scope=entry["model_scope"],
        imputer_spec=entry["imputer_spec"],
        spec=entry["spec"],
        target="target",
        train_params=entry["train_params"],
        apply_jeffreys=entry["apply_jeffreys"],
        pd_floor=entry["pd_floor"],
        seed=entry["seed"],
        validation_scheme=entry["validation_scheme"],
        partition=entry["partition"],
        dataset_n_rows=entry["dataset_n_rows"],
        df=df,
    )

    # CRITICAL INVARIANT: saved TreeModel, fingerprint (-i1), and overrides are bit-identical!
    assert reopened.state.tree == saved_tree
    assert reopened.active_tree == saved_tree
    assert reopened.active_tree.params_fingerprint == saved_tree.params_fingerprint
    assert reopened.state.manual_overrides == saved_overrides
    assert reopened._last_train_engine is not None
    assert getattr(reopened._last_train_engine, "criterion", None) == "gini"
    assert getattr(reopened._last_train_engine, "max_surrogates", None) == 3
    assert reopened._X_train is not None and len(reopened._X_train) == saved_tree.nodes[0].n
    assert reopened._X_test is not None and len(reopened._X_test) == len(df) - saved_tree.nodes[0].n

    # Interactive growth and split editing work immediately on the reopened tree!
    reopened.grow_one_level(category=CAT, reason=REASON)
    assert reopened.active_tree is not None
    assert len(reopened.active_tree.nodes) > len(saved_tree.nodes)
    assert reopened.active_tree.params_fingerprint.endswith("-i2")

    leaf_id = next(nd.node_id for nd in reopened.active_tree.nodes if nd.is_leaf)
    cands = reopened.list_node_candidates(leaf_id)["predictors"]
    elig = next((p["predictor"] for p in cands if p["eligible"]), None)
    if elig is not None:
        reopened.select_predictor(leaf_id, elig, category=CAT, reason=REASON)
        assert reopened.active_tree.params_fingerprint.endswith("-i3")

    reopened.define_split(0, "x_num", {"thresholds": [45.0]}, category=CAT, reason=REASON)
    assert reopened.active_tree.nodes[0].split is not None
    assert math.isclose(float(reopened.active_tree.nodes[0].split.threshold), 45.0)  # type: ignore[arg-type]


def test_dec80_tgproj_v2_rehydration_fallback_to_inspection_mode(tmp_path: Path) -> None:
    from treegov.core.project_io import serialize_imputation_spec, serialize_tree_model

    df = _make_dataset(220, seed=184)
    s = _trained_session(tmp_path, "CRT", max_depth=2, min_child_size=12, df=df, scheme="holdout")
    saved_tree = s.state.tree
    assert saved_tree is not None
    tree_snap = serialize_tree_model(
        saved_tree,
        target="target",
        target_type="binary",
        predictors=["x_num", "x_ord", "x_cat"],
    )
    imp_snap = serialize_imputation_spec(s._imputer.spec)  # type: ignore[union-attr]
    spec_map = {"x_num": "CONTINUOUS", "x_ord": "ORDINAL", "x_cat": "NOMINAL"}

    # 1. df=None -> clean inspection mode
    s_none = Session()
    s_none.restore_persisted_tree(
        tree_snap,
        imputer_spec=imp_snap,
        spec=spec_map,
        target="target",
        train_params={"max_depth": 2, "min_child_size": 12},
        seed=42,
        validation_scheme="holdout",
        dataset_n_rows=len(df),
        df=None,
    )
    assert s_none.active_tree == saved_tree
    assert s_none._last_train_engine is None
    with pytest.raises(ValueError, match="retrain the model"):
        s_none.grow_one_level(category=CAT, reason=REASON)

    # 2. Missing predictor column -> clean fallback (no exception, inspection mode)
    df_missing_col = df.drop(columns=["x_cat"])
    s_miss = Session()
    s_miss.restore_persisted_tree(
        tree_snap,
        imputer_spec=imp_snap,
        spec=spec_map,
        target="target",
        train_params={"max_depth": 2, "min_child_size": 12},
        seed=42,
        validation_scheme="holdout",
        dataset_n_rows=len(df),
        df=df_missing_col,
    )
    assert s_miss.active_tree == saved_tree
    assert s_miss._last_train_engine is None
    with pytest.raises(ValueError, match="retrain the model"):
        s_miss.grow_one_level(category=CAT, reason=REASON)

    # 3. Mismatched row count -> clean fallback (no exception, inspection mode)
    df_short = df.head(100).copy()
    s_short = Session()
    s_short.restore_persisted_tree(
        tree_snap,
        imputer_spec=imp_snap,
        spec=spec_map,
        target="target",
        train_params={"max_depth": 2, "min_child_size": 12},
        seed=42,
        validation_scheme="holdout",
        dataset_n_rows=len(df),
        df=df_short,
    )
    assert s_short.active_tree == saved_tree
    assert s_short._last_train_engine is None
    with pytest.raises(ValueError, match="retrain the model"):
        s_short.grow_one_level(category=CAT, reason=REASON)


# ---------------------------------------------------------------------------
# 11. DEC-82: Post-Audit MCP Hardening, reset_session, export_model_json/xml
# ---------------------------------------------------------------------------


def test_dec82_session_reset_session_all_states_and_reload(tmp_path: Path) -> None:
    """DEC-82: Session.reset_session() is idempotent from EMPTY, DATA_LOADED, and TRAINED."""
    s = Session()

    # 1. From EMPTY (idempotent)
    st0 = s.reset_session()
    assert st0.state is FlowState.EMPTY
    assert st0.event_log[-1] == "reset_session"
    assert s._df is None

    # 2. From DATA_LOADED
    csv1 = tmp_path / "ds1.csv"
    _make_dataset(120, seed=11).to_csv(csv1, index=False)
    s.load_dataset(str(csv1))
    assert s.state.state is FlowState.DATA_LOADED
    st1 = s.reset_session()
    assert st1.state is FlowState.EMPTY
    assert st1.csv_path is None
    assert st1.n_rows is None
    assert s._df is None

    # 3. From TRAINED -> reload distinct CSV immediately
    s.load_dataset(str(csv1))
    s.fix_spec(
        "target",
        {"x_num": PredictorType.CONTINUOUS, "x_cat": PredictorType.NOMINAL},
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
    )
    s.partition(scheme="holdout", seed=42)
    s.train("CRT", max_depth=2, min_child_size=10)
    assert s.state.state is FlowState.TRAINED
    assert s.active_tree is not None

    st2 = s.reset_session()
    assert st2.state is FlowState.EMPTY
    assert s.active_tree is None
    assert s._df is None
    assert s._X_train is None and s._X_test is None
    assert s._imputer is None
    assert s._last_train_params is None and s._last_train_engine is None
    assert not s.can_undo_intervention and not s.can_redo_intervention
    assert len(s.univariate_models) == 0

    csv2 = tmp_path / "ds2.csv"
    _make_dataset(90, seed=29).to_csv(csv2, index=False)
    st_reloaded = s.load_dataset(str(csv2))
    assert st_reloaded.state is FlowState.DATA_LOADED
    assert st_reloaded.n_rows == 90


def test_dec82_mcp_reset_session_and_model_json_xml_exports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-82: MCP reset_session, export_model_json, and export_model_xml (memory & disk)."""
    import xml.etree.ElementTree as ET

    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    monkeypatch.setenv("TREEGOV_MCP_ROOT", str(allowed))
    monkeypatch.setattr(mcp_server, "_session", None)

    csv1 = allowed / "m1.csv"
    csv2 = allowed / "m2.csv"
    _make_dataset(180, seed=71).to_csv(csv1, index=False)
    _make_dataset(140, seed=72).to_csv(csv2, index=False)

    mcp_server.load_dataset(str(csv1))
    mcp_server.fix_spec(
        target="target",
        target_class=1,
        class_labels={"1": "Bad", "0": "Good"},
        predictors=["x_num", "x_ord", "x_cat"],
    )
    mcp_server.partition(scheme="holdout", seed=42)
    mcp_server.train(engine="CRT", max_depth=2, min_child_size=12)

    # In-memory JSON export
    raw_json = mcp_server.export_model_json()
    parsed_json = json.loads(raw_json)
    assert parsed_json["method"] == "CRT"
    assert len(parsed_json["nodes"]) >= 1
    assert parsed_json["params_fingerprint"]
    assert "governance" in parsed_json

    # In-memory XML export
    raw_xml = mcp_server.export_model_xml()
    root = ET.fromstring(raw_xml)
    assert root.tag == "TreeGovModel"
    assert root.attrib["method"] == "CRT"
    assert root.find("Governance") is not None
    nodes_el = root.find("Nodes")
    assert nodes_el is not None and len(nodes_el.findall("Node")) == len(parsed_json["nodes"])

    # Disk write JSON + anti-overwrite + path traversal + extension guard
    json_out = allowed / "model.json"
    receipt_json = json.loads(mcp_server.export_model_json(output_path=str(json_out)))
    assert receipt_json["format"] == "json"
    assert receipt_json["fingerprint"] == parsed_json["params_fingerprint"]
    assert receipt_json["bytes"] > 0
    assert json_out.read_bytes()[:3] != b"\xef\xbb\xbf"
    assert json.loads(json_out.read_text(encoding="utf-8"))["params_fingerprint"] == parsed_json["params_fingerprint"]

    with pytest.raises(ValueError, match="already exists"):
        mcp_server.export_model_json(output_path=str(json_out))
    with pytest.raises(ValueError, match="outside authorized root"):
        mcp_server.export_model_json(output_path=str(outside / "escape.json"))
    with pytest.raises(ValueError, match="unsupported output file extension"):
        mcp_server.export_model_json(output_path=str(allowed / "wrong.txt"))

    # Disk write XML + anti-overwrite + path traversal + extension guard
    xml_out = allowed / "model.xml"
    receipt_xml = json.loads(mcp_server.export_model_xml(output_path=str(xml_out)))
    assert receipt_xml["format"] == "xml"
    assert receipt_xml["fingerprint"] == parsed_json["params_fingerprint"]
    assert receipt_xml["bytes"] > 0
    assert xml_out.read_bytes()[:3] != b"\xef\xbb\xbf"
    parsed_disk_xml = ET.fromstring(xml_out.read_text(encoding="utf-8"))
    assert parsed_disk_xml.tag == "TreeGovModel"
    assert parsed_disk_xml.attrib["params_fingerprint"] == parsed_json["params_fingerprint"]

    with pytest.raises(ValueError, match="already exists"):
        mcp_server.export_model_xml(output_path=str(xml_out))
    with pytest.raises(ValueError, match="outside authorized root"):
        mcp_server.export_model_xml(output_path=str(outside / "escape.xml"))
    with pytest.raises(ValueError, match="unsupported output file extension"):
        mcp_server.export_model_xml(output_path=str(allowed / "wrong.json"))

    # reset_session clears state, strips train_idx/test_idx, and allows loading csv2
    reset_st = mcp_server.reset_session()
    assert reset_st["state"] == "EMPTY"
    assert "train_idx" not in reset_st and "test_idx" not in reset_st
    json.dumps(reset_st, allow_nan=False)

    reloaded = mcp_server.load_dataset(str(csv2))
    assert reloaded["state"] == "DATA_LOADED"
    assert reloaded["n_rows"] == 140
    monkeypatch.setattr(mcp_server, "_session", None)


def test_dec82_mcp_fastmcp_guards_strict_int_and_docstrings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DEC-82: FastMCP call_tool returns clean trained-model errors, rejects bool-to-int, and updates docstrings."""
    monkeypatch.setattr(mcp_server, "_session", None)

    async def _run() -> None:
        # 1. Clean [mcp] requires a trained model errors in EMPTY state (zero Pydantic None crashes)
        for tool_name in (
            "export_sql",
            "export_python",
            "export_markdown",
            "export_model_json",
            "export_model_xml",
            "get_oos_oot_report",
            "get_gains_table",
            "get_classification_matrix",
        ):
            with pytest.raises(Exception) as exc_info:
                await mcp_server.app.call_tool(tool_name, {})
            msg = str(exc_info.value)
            assert f"[mcp] {tool_name} requires a trained model" in msg
            assert "input_value=None" not in msg

        # 2. StrictInt rejects boolean coercion at the FastMCP boundary
        with pytest.raises(Exception) as bool_exc:
            await mcp_server.app.call_tool("train", {"engine": "CRT", "max_depth": True})
        assert "int_type" in str(bool_exc.value) or "valid integer" in str(bool_exc.value)

        with pytest.raises(Exception) as bool_exc2:
            await mcp_server.app.call_tool("get_data_preview", {"n_rows": True})
        assert "int_type" in str(bool_exc2.value) or "valid integer" in str(bool_exc2.value)

    asyncio.run(_run())

    # 3. LLM-facing docstrings
    train_doc = mcp_server.train.__doc__ or ""
    assert "list_engines()" in train_doc
    assert "CHAID" in train_doc and "CRT" in train_doc and "QUEST" in train_doc
    assert "'binary'" in train_doc and "'categorical'" in train_doc
    assert "'banking'" in train_doc and "'research'" in train_doc
    assert "custom" not in train_doc.lower()

    gp_doc = mcp_server.grow_and_prune.__doc__ or ""
    assert "list_engines()" in gp_doc
    assert "'banking'" in gp_doc and "'research'" in gp_doc

    iv_doc = mcp_server.intervene_node.__doc__ or ""
    assert "prune_branch" in iv_doc
    assert "revert_override" in iv_doc
    assert "redo_override" in iv_doc


# ===========================================================================
# Amendment DEC-83 — Large-Scale Production Hardening (OP-1 .. OP-5)
# ===========================================================================


def test_dec83_op1_mcp_sanitizes_all_session_state_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-83 OP-1: Every SessionState-returning MCP tool strips raw index arrays and reports counts."""
    allowed = tmp_path / "op1"
    allowed.mkdir()
    monkeypatch.setenv("TREEGOV_MCP_ROOT", str(allowed))
    monkeypatch.setattr(mcp_server, "_session", None)

    df_dev = _make_dataset(240, seed=101)
    df_oot = _make_dataset(80, seed=102)[["x_num", "x_ord", "x_cat", "target"]]
    dev_csv = allowed / "dev.csv"
    oot_csv = allowed / "oot.csv"
    df_dev.to_csv(dev_csv, index=False)
    df_oot.to_csv(oot_csv, index=False)

    def _assert_sanitized(st: dict, *, exp_train: int | None, exp_test: int | None, exp_cv: int) -> None:
        assert "train_idx" not in st
        assert "test_idx" not in st
        assert "cv_folds" not in st
        assert st["n_train"] == exp_train
        assert st["n_test"] == exp_test
        assert st["n_cv_folds"] == exp_cv
        blob = json.dumps(st, allow_nan=False)
        assert len(blob) < 200_000

    _assert_sanitized(mcp_server.get_session_state(), exp_train=None, exp_test=None, exp_cv=0)
    _assert_sanitized(mcp_server.load_dataset(str(dev_csv)), exp_train=None, exp_test=None, exp_cv=0)
    _assert_sanitized(
        mcp_server.fix_spec(
            target="target",
            target_class=1,
            class_labels={"1": "Bad", "0": "Good"},
            predictors=["x_num", "x_ord", "x_cat"],
        ),
        exp_train=None,
        exp_test=None,
        exp_cv=0,
    )

    st_part = mcp_server.partition(train_frac=0.7, seed=42, scheme="holdout")
    n_tr_expected = st_part["n_train"]
    n_te_expected = st_part["n_test"]
    assert isinstance(n_tr_expected, int) and isinstance(n_te_expected, int)
    assert n_tr_expected + n_te_expected == 240
    _assert_sanitized(st_part, exp_train=n_tr_expected, exp_test=n_te_expected, exp_cv=0)

    _assert_sanitized(
        mcp_server.train(engine="CRT", max_depth=3, min_child_size=12),
        exp_train=n_tr_expected,
        exp_test=n_te_expected,
        exp_cv=0,
    )
    _assert_sanitized(
        mcp_server.evaluate_oos(n_groups=5),
        exp_train=n_tr_expected,
        exp_test=n_te_expected,
        exp_cv=0,
    )
    _assert_sanitized(
        mcp_server.prune(0.0),
        exp_train=n_tr_expected,
        exp_test=n_te_expected,
        exp_cv=0,
    )
    _assert_sanitized(
        mcp_server.intervene_node(
            0,
            "prune_branch",
            {"category": "Business Rule", "reason": "DEC-83 OP-1 test pruning root"},
            strict_audit=True,
        ),
        exp_train=n_tr_expected,
        exp_test=n_te_expected,
        exp_cv=0,
    )
    _assert_sanitized(
        mcp_server.load_oot(str(oot_csv)),
        exp_train=n_tr_expected,
        exp_test=n_te_expected,
        exp_cv=0,
    )
    _assert_sanitized(
        mcp_server.evaluate_oot(n_groups=5),
        exp_train=n_tr_expected,
        exp_test=n_te_expected,
        exp_cv=0,
    )

    # reset_to_data_loaded + grow_and_prune + CV scheme sanitization
    _assert_sanitized(mcp_server.reset_to_data_loaded(), exp_train=None, exp_test=None, exp_cv=0)
    mcp_server.fix_spec(
        target="target",
        target_class=1,
        class_labels={"1": "Bad", "0": "Good"},
        predictors=["x_num", "x_ord", "x_cat"],
    )
    mcp_server.partition(train_frac=0.7, seed=42, scheme="holdout")
    st_gp = mcp_server.grow_and_prune(engine="CRT", max_depth=3, min_child_size=12, se_multiplier=1.0)
    _assert_sanitized(st_gp, exp_train=n_tr_expected, exp_test=n_te_expected, exp_cv=0)
    assert "auto_prune" in st_gp

    _assert_sanitized(mcp_server.reset_to_data_loaded(), exp_train=None, exp_test=None, exp_cv=0)
    mcp_server.fix_spec(
        target="target",
        target_class=1,
        class_labels={"1": "Bad", "0": "Good"},
        predictors=["x_num", "x_ord", "x_cat"],
    )
    st_cv_part = mcp_server.partition(scheme="cv", k=4, seed=42)
    _assert_sanitized(st_cv_part, exp_train=None, exp_test=None, exp_cv=4)
    st_cv_train = mcp_server.train(engine="CRT", max_depth=2, min_child_size=12)
    _assert_sanitized(st_cv_train, exp_train=None, exp_test=None, exp_cv=4)
    cv_rep = mcp_server.evaluate_oos(n_groups=5)
    assert cv_rep["scheme"] == "cv" and cv_rep["k"] == 4
    assert "cv_folds" not in cv_rep

    _assert_sanitized(mcp_server.reset_session(), exp_train=None, exp_test=None, exp_cv=0)
    monkeypatch.setattr(mcp_server, "_session", None)


def test_dec83_op2_mixed_int_str_normalization_and_chunked_scoring(
    tmp_path: Path,
) -> None:
    """DEC-83 OP-2: Mixed int/str nominal/ordinal columns normalize consistently across train & batch scoring."""
    from treegov.core.imputation import TrainOnlyImputer

    # 1. Direct TrainOnlyImputer mixed int/str normalization vs pure numeric ORDINAL preservation
    X_mixed = pd.DataFrame(
        {
            "nom_mix": pd.Series([6, "6", 7, "7", 2, None], dtype=object),
            "ord_mix": pd.Series([1, "1", 2, "2", None, "2"], dtype=object),
            "ord_num": pd.Series([1, 1, 2, 3, 2, 1], dtype=np.int64),
        }
    )
    imp = TrainOnlyImputer()
    spec_fit = imp.fit(
        X_mixed,
        {
            "nom_mix": PredictorType.NOMINAL,
            "ord_mix": PredictorType.ORDINAL,
            "ord_num": PredictorType.ORDINAL,
        },
    )
    assert spec_fit.modes["nom_mix"] == "6"
    assert isinstance(spec_fit.modes["nom_mix"], str)
    assert spec_fit.modes["ord_mix"] == "2"
    assert isinstance(spec_fit.modes["ord_mix"], str)
    # Pure numeric ORDINAL remains numeric untouched
    assert spec_fit.modes["ord_num"] == 1
    assert isinstance(spec_fit.modes["ord_num"], int)

    X_tr_norm = imp.transform(X_mixed)
    assert set(X_tr_norm["nom_mix"].tolist()) == {"2", "6", "7"}
    assert all(isinstance(v, str) for v in X_tr_norm["nom_mix"].tolist())
    assert set(X_tr_norm["ord_mix"].tolist()) == {"1", "2"}
    assert pd.api.types.is_integer_dtype(X_tr_norm["ord_num"])

    # Incoming pure int64 chunk for a string-mode predictor coerces cleanly to str
    X_int_chunk = pd.DataFrame(
        {
            "nom_mix": pd.Series([6, 7, 2], dtype=np.int64),
            "ord_mix": pd.Series([1, 2, 1], dtype=np.int64),
            "ord_num": pd.Series([1, 2, 3], dtype=np.int64),
        }
    )
    X_chunk_norm = imp.transform(X_int_chunk)
    assert X_chunk_norm["nom_mix"].tolist() == ["6", "7", "2"]
    assert X_chunk_norm["ord_mix"].tolist() == ["1", "2", "1"]
    assert X_chunk_norm["ord_num"].tolist() == [1, 2, 3]

    # 2. End-to-end Session + chunked score_batch with numeric-coded string categories
    rng = np.random.default_rng(83)
    n = 240
    # Mix of numeric-like codes ('6', '7', '2', '3') plus one symbolic token ('unk') so CSV is string/object
    cat_vals = rng.choice(["2", "3", "6", "7", "unk"], size=n, p=[0.2, 0.25, 0.25, 0.25, 0.05])
    prob = np.where(np.isin(cat_vals, ["6", "7"]), 0.72, 0.14)
    y = (rng.random(n) < prob).astype(int)
    df = pd.DataFrame({"cat_code": cat_vals, "target": y})
    train_csv = tmp_path / "train_cat.csv"
    df.to_csv(train_csv, index=False)

    s = Session()
    s.load_dataset(str(train_csv))
    s.fix_spec(
        "target",
        {"cat_code": PredictorType.NOMINAL},
        target_class=1,
        class_labels={0: "Good", 1: "Bad"},
    )
    s.partition(train_frac=0.7, seed=42)
    s.train("CRT", max_depth=2, min_child_size=10)
    tree = s.active_tree
    assert tree is not None
    # Verify no mixed int/str branches exist in the tree
    for nd in tree.nodes:
        if nd.split is not None and nd.split.branches is not None:
            for grp in nd.split.branches:
                assert all(isinstance(v, str) for v in grp)

    # Create scoring CSV where chunk 1 has ONLY numeric tokens (2, 3, 6, 7) and chunk 2 has 'unk' + missing
    score_df = pd.DataFrame(
        {"cat_code": ["2", "3", "6", "7", "6", "2", "3", "7", "6", "7", "unk", np.nan, "6", "3"]}
    )
    score_csv = tmp_path / "score_chunks.csv"
    out_csv = tmp_path / "scored_out.csv"
    score_df.to_csv(score_csv, index=False)

    summary = s.score_batch(str(score_csv), str(out_csv), unseen_policy="exclude", chunksize=5)
    assert summary["total_rows"] == len(score_df)
    assert summary["scored_rows"] == len(score_df)
    assert summary["excluded_rows"] == 0


def test_dec83_op3_unseen_policy_holdout_cv_oot_and_mcp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-83 OP-3: Holdout OOS, K-Fold CV, OOT, and MCP support unseen_policy ('exclude' default)."""
    allowed = tmp_path / "op3"
    allowed.mkdir()
    monkeypatch.setenv("TREEGOV_MCP_ROOT", str(allowed))
    monkeypatch.setattr(mcp_server, "_session", None)

    rng = np.random.default_rng(183)
    n = 260
    seg = rng.choice(["A", "B", "C"], size=n, p=[0.4, 0.35, 0.25]).astype(object)
    prob = np.where(seg == "A", 0.75, np.where(seg == "B", 0.35, 0.10))
    y = (rng.random(n) < prob).astype(int)
    df = pd.DataFrame({"seg": seg, "target": y})
    dev_csv = allowed / "dev.csv"
    df.to_csv(dev_csv, index=False)

    # 1. Holdout OOS with injected unseen categories in _X_test
    s = Session()
    s.load_dataset(str(dev_csv))
    s.fix_spec("target", {"seg": PredictorType.NOMINAL}, target_class=1, class_labels={0: "Good", 1: "Bad"})
    s.partition(train_frac=0.7, seed=42)
    s.train("CRT", max_depth=2, min_child_size=10)
    assert s._X_test is not None
    n_test_orig = len(s._X_test)
    s._X_test.iloc[:3, s._X_test.columns.get_loc("seg")] = "RARE_UNSEEN"

    # Default unseen_policy="exclude" succeeds and logs unseen_excluded=3
    st_excl = s.evaluate_oos(n_groups=5)
    assert st_excl.oos_metrics is not None
    assert st_excl.oos_metrics.n_test == n_test_orig - 3
    assert "|unseen_excluded=3" in st_excl.event_log[-1]

    # unseen_policy="majority" scores every row
    st_maj = s.evaluate_oos(n_groups=5, unseen_policy="majority")
    assert st_maj.oos_metrics is not None
    assert st_maj.oos_metrics.n_test == n_test_orig

    # unseen_policy="error" fails with crisp English message
    with pytest.raises(ValueError, match=r"row\(s\) with no assigned leaf"):
        s.evaluate_oos(n_groups=5, unseen_policy="error")

    # Invalid unseen_policy fails fast
    with pytest.raises(ValueError, match="invalid unseen_policy"):
        s.evaluate_oos(n_groups=5, unseen_policy="drop")

    # 2. OOT unseen_policy ("exclude", "majority", "error")
    df_oot = df.iloc[:60].copy()
    df_oot.iloc[:4, df_oot.columns.get_loc("seg")] = "OOT_UNSEEN"
    oot_csv = allowed / "oot.csv"
    df_oot.to_csv(oot_csv, index=False)

    s.load_oot(str(oot_csv))
    st_oot_ex = s.evaluate_oot(n_groups=5)
    assert st_oot_ex.oot_report is not None
    assert st_oot_ex.oot_report.n_excluded == 4

    s2 = Session()
    s2.load_dataset(str(dev_csv))
    s2.fix_spec("target", {"seg": PredictorType.NOMINAL}, target_class=1, class_labels={0: "Good", 1: "Bad"})
    s2.partition(train_frac=0.7, seed=42)
    s2.train("CRT", max_depth=2, min_child_size=10)
    s2.load_oot(str(oot_csv))
    st_oot_maj = s2.evaluate_oot(n_groups=5, unseen_policy="majority")
    assert st_oot_maj.oot_report is not None
    assert st_oot_maj.oot_report.n_excluded == 0

    s3 = Session()
    s3.load_dataset(str(dev_csv))
    s3.fix_spec("target", {"seg": PredictorType.NOMINAL}, target_class=1, class_labels={0: "Good", 1: "Bad"})
    s3.partition(train_frac=0.7, seed=42)
    s3.train("CRT", max_depth=2, min_child_size=10)
    s3.load_oot(str(oot_csv))
    with pytest.raises(ValueError, match=r"row\(s\) with no assigned leaf"):
        s3.evaluate_oot(n_groups=5, unseen_policy="error")

    # 3. K-Fold CV with a singleton rare category appearing in exactly 1 validation fold
    df_cv = df.copy()
    df_cv.iloc[0, df_cv.columns.get_loc("seg")] = "SINGLETON_RARE"
    cv_csv = allowed / "cv.csv"
    df_cv.to_csv(cv_csv, index=False)

    s_cv = Session()
    s_cv.load_dataset(str(cv_csv))
    s_cv.fix_spec("target", {"seg": PredictorType.NOMINAL}, target_class=1, class_labels={0: "Good", 1: "Bad"})
    s_cv.partition(scheme="cv", k=4, seed=42)
    s_cv.train("CRT", max_depth=2, min_child_size=10)
    cv_ex = s_cv.evaluate_oos(n_groups=5)
    assert cv_ex["scheme"] == "cv" and cv_ex["k"] == 4
    assert "|unseen_excluded=1" in s_cv.state.event_log[-1]
    cv_maj = s_cv.evaluate_oos(n_groups=5, unseen_policy="majority")
    assert cv_maj["scheme"] == "cv"
    with pytest.raises(ValueError, match=r"row\(s\) with no assigned leaf"):
        s_cv.evaluate_oos(n_groups=5, unseen_policy="error")

    # 4. MCP evaluate_oos & evaluate_oot unseen_policy validation & execution
    mcp_server.load_dataset(str(cv_csv))
    mcp_server.fix_spec(
        target="target",
        target_class=1,
        class_labels={"0": "Good", "1": "Bad"},
        predictors=["seg"],
    )
    mcp_server.partition(scheme="cv", k=4, seed=42)
    mcp_server.train(engine="CRT", max_depth=2, min_child_size=10)
    mcp_cv = mcp_server.evaluate_oos(n_groups=5, unseen_policy="exclude")
    assert mcp_cv["scheme"] == "cv"
    with pytest.raises(ValueError, match="invalid unseen_policy"):
        mcp_server.evaluate_oos(n_groups=5, unseen_policy="invalid")
    mcp_server.load_oot(str(oot_csv))
    st_mcp_oot = mcp_server.evaluate_oot(n_groups=5, unseen_policy="majority")
    assert st_mcp_oot["state"] == "OOT_EVALUATED"
    with pytest.raises(ValueError, match="invalid unseen_policy"):
        mcp_server.evaluate_oot(n_groups=5, unseen_policy="invalid")
    monkeypatch.setattr(mcp_server, "_session", None)


def test_dec83_op4_non_01_binary_targets_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-83 OP-4: Text ('No'/'Yes') & numeric (1/2) binary targets work E2E with exact 0/1 parity."""
    allowed = tmp_path / "op4"
    allowed.mkdir()
    monkeypatch.setenv("TREEGOV_MCP_ROOT", str(allowed))
    monkeypatch.setattr(mcp_server, "_session", None)

    df_01 = _make_dataset(260, seed=204)
    df_yn = df_01.copy()
    df_yn["target"] = np.where(df_01["target"] == 1, "Yes", "No")
    df_12 = df_01.copy()
    df_12["target"] = np.where(df_01["target"] == 1, 2, 1)
    df_bool = df_01.copy()
    df_bool["target"] = df_01["target"].astype(bool)

    csv_01 = allowed / "d01.csv"
    csv_yn = allowed / "dyn.csv"
    csv_12 = allowed / "d12.csv"
    csv_bool = allowed / "dbool.csv"
    df_01.to_csv(csv_01, index=False)
    df_yn.to_csv(csv_yn, index=False)
    df_12.to_csv(csv_12, index=False)
    df_bool.to_csv(csv_bool, index=False)

    # 1. Native boolean target is still rejected cleanly
    s_bool = Session()
    s_bool.load_dataset(str(csv_bool))
    with pytest.raises(ValueError, match="cannot be boolean"):
        s_bool.fix_spec("target", target_class=True, class_labels={False: "No", True: "Yes"})

    # 2. Exact parity between {0, 1} and {'No', 'Yes'} across CHAID, CRT, QUEST
    for eng_name in ("CHAID", "CRT", "QUEST"):
        s0 = Session()
        s0.load_dataset(str(csv_01))
        s0.fix_spec(
            "target",
            {"x_num": PredictorType.CONTINUOUS, "x_ord": PredictorType.ORDINAL, "x_cat": PredictorType.NOMINAL},
            target_class=1,
            class_labels={0: "No Default", 1: "Default"},
        )
        s0.partition(train_frac=0.7, seed=42)
        s0.train(eng_name, max_depth=3, min_child_size=15)
        st0_oos = s0.evaluate_oos(n_groups=5)

        sy = Session()
        sy.load_dataset(str(csv_yn))
        sy.fix_spec(
            "target",
            {"x_num": PredictorType.CONTINUOUS, "x_ord": PredictorType.ORDINAL, "x_cat": PredictorType.NOMINAL},
            target_class="Yes",
            class_labels={"No": "No Default", "Yes": "Default"},
        )
        assert sy.state.target_classes == ("No", "Yes")
        assert sy.state.target_class == "Yes"
        sy.partition(train_frac=0.7, seed=42)
        sy.train(eng_name, max_depth=3, min_child_size=15)
        sty_oos = sy.evaluate_oos(n_groups=5)

        assert sy.active_tree is not None and s0.active_tree is not None
        assert sy.active_tree.target_class == "Yes"
        assert sy.active_tree.target_class_index == 0
        assert sy.active_tree.class_labels == ("Default", "No Default")
        assert len(sy.active_tree.nodes) == len(s0.active_tree.nodes)
        assert sy.active_tree.nodes[0].pd_final == pytest.approx(s0.active_tree.nodes[0].pd_final, abs=1e-12)
        assert sty_oos.oos_metrics is not None and st0_oos.oos_metrics is not None
        assert sty_oos.oos_metrics.auc == pytest.approx(st0_oos.oos_metrics.auc, abs=1e-12)
        assert sty_oos.oos_metrics.gini == pytest.approx(st0_oos.oos_metrics.gini, abs=1e-12)
        assert sty_oos.oos_metrics.ks == pytest.approx(st0_oos.oos_metrics.ks, abs=1e-12)
        assert sty_oos.oos_metrics.brier == pytest.approx(st0_oos.oos_metrics.brier, abs=1e-12)

    # 3. Full downstream pipeline on 'No'/'Yes' (OOT, CV, gains, matrix, univariate, exporters, C-C)
    sy = Session()
    sy.load_dataset(str(csv_yn))
    sy.fix_spec(
        "target",
        {"x_num": PredictorType.CONTINUOUS, "x_ord": PredictorType.ORDINAL, "x_cat": PredictorType.NOMINAL},
        target_class="Yes",
        class_labels={"No": "No Default", "Yes": "Default"},
    )
    sy.partition(train_frac=0.7, seed=42)
    sy.train("CRT", max_depth=3, min_child_size=15)
    sy.evaluate_oos(n_groups=5)

    gains = sy.get_gains_table(partition="oos")
    assert gains is not None and gains["n_total"] > 0 and gains["gini"] is not None
    cm = sy.get_classification_matrix(partition="oos")
    assert cm is not None and cm["tp"] + cm["tn"] + cm["fp"] + cm["fn"] > 0
    breakdown = sy.get_node_sample_breakdown("Testing")
    assert breakdown[0]["n"] == len(sy._X_test)  # type: ignore[arg-type]
    assert sum(breakdown[0]["class_counts"]) == breakdown[0]["n"]

    # OOT validates raw 'No'/'Yes' and rejects wrong labels atomically
    oot_cols = ["x_num", "x_ord", "x_cat", "target"]
    df_oot_bad = df_01.iloc[:50][oot_cols].copy()
    oot_bad_csv = allowed / "oot_bad.csv"
    df_oot_bad.to_csv(oot_bad_csv, index=False)
    with pytest.raises(ValueError, match="unseen in spec"):
        sy.load_oot(str(oot_bad_csv))

    df_oot_yn = df_yn.iloc[:70][oot_cols].copy()
    oot_yn_csv = allowed / "oot_yn.csv"
    df_oot_yn.to_csv(oot_yn_csv, index=False)
    sy.load_oot(str(oot_yn_csv))
    st_oot = sy.evaluate_oot(n_groups=5)
    assert st_oot.oot_report is not None and st_oot.oot_report.metrics is not None

    # Univariate study on 'No'/'Yes' produces real non-zero discrimination
    uni_rows = sy.run_univariate_study(
        target_col="target",
        target_class="Yes",
        class_labels={"No": "No Default", "Yes": "Default"},
        method="CRT",
        max_depth=2,
        min_child_size=15,
        validation_scheme="holdout",
        seed=42,
    )
    assert len(uni_rows) == 3
    assert any((r.get("gini") or 0.0) > 0.1 for r in uni_rows)

    # Exporters (SQL, Python, JSON, XML)
    sql_txt = sy.export_to_sql()
    py_txt = sy.export_to_python()
    assert sql_txt is not None and "CASE" in sql_txt
    assert py_txt is not None and "def predict" in py_txt

    # Champion-Challenger on raw 'No'/'Yes' evaluation CSV
    cc = sy.compare_champion_challenger(str(oot_yn_csv), challenger_engine="CHAID", n_groups=5)
    assert cc["n_common_routed"] > 0

    # 4. Numeric 1/2 binary target works cleanly
    s12 = Session()
    s12.load_dataset(str(csv_12))
    s12.fix_spec(
        "target",
        {"x_num": PredictorType.CONTINUOUS, "x_cat": PredictorType.NOMINAL},
        target_class=2,
        class_labels={1: "Good", 2: "Bad"},
    )
    s12.partition(train_frac=0.7, seed=42)
    s12.train("CRT", max_depth=2, min_child_size=15)
    st12 = s12.evaluate_oos(n_groups=5)
    assert st12.oos_metrics is not None and st12.oos_metrics.auc is not None
    assert s12.active_tree is not None and s12.active_tree.target_class == 2

    # 5. MCP end-to-end with 'No'/'Yes' binary target
    mcp_server.load_dataset(str(csv_yn))
    st_fix = mcp_server.fix_spec(
        target="target",
        target_class="Yes",
        class_labels={"No": "No Default", "Yes": "Default"},
        predictors=["x_num", "x_ord", "x_cat"],
    )
    assert st_fix["target_class"] == "Yes"
    mcp_server.partition(train_frac=0.7, seed=42)
    st_tr = mcp_server.train(engine="CRT", max_depth=2, min_child_size=15)
    assert st_tr["state"] == "TRAINED"
    st_ev = mcp_server.evaluate_oos(n_groups=5)
    assert st_ev["oos_metrics"]["auc"] is not None
    monkeypatch.setattr(mcp_server, "_session", None)


def test_dec83_op5_engine_session_targets_and_english_hygiene(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-83 OP-5: list_engines exposes session_supported_target_types and logs/errors use English."""
    monkeypatch.setattr(mcp_server, "_session", None)
    engines = mcp_server.list_engines()
    by_id = {e["engine_id"]: e for e in engines}
    assert set(by_id) == {"CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST"}
    for eid in ("CHAID", "CHAID_EXHAUSTIVE", "CRT"):
        assert by_id[eid]["supported_target_types"] == ["BINARY", "CATEGORICAL", "CONTINUOUS"]
        assert by_id[eid]["session_supported_target_types"] == ["BINARY", "CATEGORICAL"]
    assert by_id["QUEST"]["supported_target_types"] == ["BINARY", "CATEGORICAL"]
    assert by_id["QUEST"]["session_supported_target_types"] == ["BINARY", "CATEGORICAL"]
    assert "session_supported_target_types" in (mcp_server.list_engines.__doc__ or "")

    # Verify English event_log tokens (rows=, predictors=, nodes=) with zero residual Spanish tokens
    df = _make_dataset(150, seed=305)
    csv_path = tmp_path / "op5.csv"
    df.to_csv(csv_path, index=False)
    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec("target", target_class=1, class_labels={0: "Good", 1: "Bad"})
    s.partition(train_frac=0.7, seed=42)
    s.train("CRT", max_depth=2, min_child_size=12)
    s.prune(0.0)
    joined = "\n".join(s.state.event_log)
    assert "|rows=150|" in joined
    assert "|predictors=5" in joined
    assert "|nodes=" in joined
    for legacy_es in ("|filas=", "|predictores=", "|nodos="):
        assert legacy_es not in joined




