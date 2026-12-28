"""Phase 9.1A treegov.core & treegov.mcp unit tests (DEC-52, DEC-53, DEC-54, DEC-55)."""

from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from treegov.core.chaid_engine import ChaidEngine
from treegov.core.crt_engine import CrtEngine
from treegov.core.exporters import (
    export_to_decision,
    export_to_markdown,
    export_to_python,
    export_to_sql,
    export_to_sql_assign,
    export_to_sql_select,
)
from treegov.core.imputation import ImputationSpec
from treegov.core.project_io import load_project, save_project
from treegov.core.pruning import Pruner
from treegov.core.quest_engine import QuestEngine
from treegov.core.reporting import build_gains_table
from treegov.core.session_state import FlowState, Session
from treegov.core.tree_builder import TreeBuilder, TreeModel, TreeNode
from treegov.core.types import PredictorType, SplitConfig, SurrogateRule, TargetType
from treegov.core.validation import predict_leaf_assignment, predict_pd

mcp = pytest.importorskip("mcp")
from treegov.mcp import server  # noqa: E402
from treegov.mcp.tools import TOOLS, validate_registry_sync  # noqa: E402


# ---------------------------------------------------------------------------
# Shared fixtures & helpers
# ---------------------------------------------------------------------------


def _make_correlated_dataset(n: int = 240, seed: int = 42) -> pd.DataFrame:
    """Create a deterministic dataset where x_primary and x_surr correlate strongly."""
    rng = np.random.default_rng(seed)
    x_primary = rng.normal(loc=50.0, scale=15.0, size=n)
    # Strongly correlated surrogate (same direction) and inverse surrogate (inverted)
    x_surr_pos = x_primary * 2.0 + rng.normal(0.0, 1.5, size=n)
    x_surr_neg = -x_primary + rng.normal(0.0, 1.5, size=n)
    score_int = rng.integers(1, 6, size=n)
    segment = np.where(x_primary > 50.0, "HIGH", "LOW")
    # Inject a few cross-segment values so segment is realistic categorical
    segment[::17] = "MID"
    prob = 1.0 / (1.0 + np.exp(-(x_primary - 50.0) / 8.0))
    y = (rng.random(n) < prob).astype(int)
    return pd.DataFrame(
        {
            "x_primary": np.round(x_primary, 4),
            "x_surr_pos": np.round(x_surr_pos, 4),
            "x_surr_neg": np.round(x_surr_neg, 4),
            "score_int": score_int,
            "segment": segment,
            "ignored_note": [f"rec_{i}" for i in range(n)],
            "y": y,
        }
    )


def _write_csv(df: pd.DataFrame, path: Path) -> str:
    df.to_csv(path, index=False)
    return str(path)


def _exec_python_export(source: str):
    ns: dict = {}
    exec(compile(source, "<exported>", "exec"), ns)
    return ns["predict"]


@pytest.fixture()
def mcp_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("TREEGOV_MCP_ROOT", str(tmp_path))
    server._session = None
    yield tmp_path
    server._session = None


# ---------------------------------------------------------------------------
# DEC-52: Session.describe_all_variables + MCP describe_all_variables
# ---------------------------------------------------------------------------


def test_dec52_describe_all_variables_profiles_and_promote_target(
    tmp_path: Path,
) -> None:
    df = _make_correlated_dataset(n=120, seed=7)
    df.loc[[0, 1, 2], "x_primary"] = np.nan
    df.loc[[3, 4], "segment"] = np.nan
    csv_path = _write_csv(df, tmp_path / "profile.csv")

    s = Session()
    with pytest.raises(RuntimeError, match="without a loaded dataset"):
        s.describe_all_variables()

    s.load_dataset(csv_path)
    state_before = s.state

    profiles_raw = s.describe_all_variables(max_categories=10)
    assert s.state == state_before  # zero state mutation
    assert [p["name"] for p in profiles_raw] == list(df.columns)
    json.dumps(profiles_raw, allow_nan=False)

    by_name = {p["name"]: p for p in profiles_raw}
    p_cont = by_name["x_primary"]
    assert p_cont["inferred_type"] == "CONTINUOUS"
    assert p_cont["current_level"] == "CONTINUOUS"
    assert p_cont["n_total"] == 120
    assert p_cont["n_missing"] == 3
    assert p_cont["n_valid"] == 117
    assert p_cont["n_unique"] > 10
    assert p_cont["values_truncated"] is True
    assert p_cont["valid_values"] == []
    assert p_cont["observed_min"] == p_cont["min_val"]
    assert p_cont["observed_max"] == p_cont["max_val"]
    assert p_cont["is_integer"] is False
    assert p_cont["is_target"] is False

    p_ord = by_name["score_int"]
    assert p_ord["inferred_type"] == "ORDINAL"
    assert p_ord["is_integer"] is True
    assert p_ord["n_unique"] == 5
    assert p_ord["values_truncated"] is False
    assert len(p_ord["valid_values"]) == 5

    p_nom = by_name["segment"]
    assert p_nom["inferred_type"] == "NOMINAL"
    assert p_nom["n_missing"] == 2
    assert p_nom["observed_min"] is None
    assert p_nom["observed_max"] is None
    assert len(p_nom["valid_values"]) == 3

    # After fix_spec: current_level reflects SPEC / IGNORE and promote_target moves target to index 0.
    s.fix_spec(
        target="y",
        target_class=1,
        class_labels={0: "Good", 1: "Bad"},
        predictors=["x_primary", "score_int", "segment"],
    )
    promoted = s.describe_all_variables(promote_target=True)
    assert promoted[0]["name"] == "y"
    assert promoted[0]["is_target"] is True
    assert promoted[0]["role"] == "target"
    promoted_by_name = {p["name"]: p for p in promoted}
    assert promoted_by_name["ignored_note"]["current_level"] == "IGNORE"
    assert promoted_by_name["ignored_note"]["role"] == "ignored"
    assert promoted_by_name["x_primary"]["current_level"] == "CONTINUOUS"
    json.dumps(promoted, allow_nan=False)

    # Original CSV order preserved when promote_target=False.
    unpromoted = s.describe_all_variables(promote_target=False)
    assert [p["name"] for p in unpromoted] == list(df.columns)

    with pytest.raises(ValueError, match="max_categories"):
        s.describe_all_variables(max_categories=0)
    with pytest.raises(ValueError, match="max_categories"):
        s.describe_all_variables(max_categories=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="promote_target"):
        s.describe_all_variables(promote_target="yes")  # type: ignore[arg-type]


def test_dec52_mcp_describe_all_variables_and_registry_sync(mcp_dir: Path) -> None:
    df = _make_correlated_dataset(n=80, seed=11)
    csv_path = _write_csv(df, mcp_dir / "mcp_vars.csv")

    registered = set(server.app._tool_manager._tools.keys())
    validate_registry_sync(registered)
    assert "describe_all_variables" in registered
    assert "export_univariate_features" in registered
    assert "run_univariate_study" in registered
    assert "get_univariate_bins_table" in registered
    assert "get_univariate_rules_bundle" in registered
    assert "list_engines" in registered
    assert "grow_and_prune" in registered
    assert len(TOOLS) == 45

    server.load_dataset(csv_path)
    server.fix_spec(
        target="y",
        target_class=1,
        class_labels={"0": "Good", "1": "Bad"},
        predictors=["x_primary", "segment"],
    )
    res = server.describe_all_variables(max_categories=50, promote_target=True)
    assert res[0]["name"] == "y"
    assert res[0]["is_target"] is True
    assert json.dumps(res, allow_nan=False)

    with pytest.raises(ValueError):
        server.describe_all_variables(max_categories=0)
    with pytest.raises(ValueError):
        server.describe_all_variables(promote_target="true")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# DEC-53: Surrogate persistence + 6 rules formats + SQLite/Python parity
# ---------------------------------------------------------------------------


def test_dec53_crt_persists_surrogates_without_changing_fingerprint(
    tmp_path: Path,
) -> None:
    df = _make_correlated_dataset(n=200, seed=19)
    X = df[["x_primary", "x_surr_pos", "x_surr_neg", "segment"]]
    y = df["y"]
    spec = {
        "x_primary": PredictorType.CONTINUOUS,
        "x_surr_pos": PredictorType.CONTINUOUS,
        "x_surr_neg": PredictorType.CONTINUOUS,
        "segment": PredictorType.NOMINAL,
    }

    builder_crt = TreeBuilder(
        CrtEngine(max_surrogates=3),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("Bad", "Good"),
        max_depth=2,
        min_child_size=15,
        seed=42,
    )
    model_crt = builder_crt.build(X, y, spec)
    model_crt_repeat = builder_crt.build(X, y, spec)
    assert model_crt == model_crt_repeat
    assert model_crt.params_fingerprint == model_crt_repeat.params_fingerprint
    assert model_crt.has_surrogates is True
    root = model_crt.nodes[0]
    assert not root.is_leaf
    assert len(root.surrogates) >= 1
    assert all(isinstance(sr, SurrogateRule) for sr in root.surrogates)
    assert all(not nd.surrogates for nd in model_crt.nodes if nd.is_leaf)

    # C&RT with max_surrogates=0, CHAID, and QUEST have has_surrogates == False.
    model_crt0 = TreeBuilder(
        CrtEngine(max_surrogates=0),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("Bad", "Good"),
        max_depth=2,
        min_child_size=15,
        seed=42,
    ).build(X, y, spec)
    assert model_crt0.has_surrogates is False

    model_chaid = TreeBuilder(
        ChaidEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("Bad", "Good"),
        max_depth=2,
        min_child_size=15,
        seed=42,
    ).build(X, y, spec)
    assert model_chaid.has_surrogates is False

    model_quest = TreeBuilder(
        QuestEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("Bad", "Good"),
        max_depth=2,
        min_child_size=15,
        seed=42,
    ).build(X, y, spec)
    assert model_quest.has_surrogates is False

    # Pruner preserves TreeModel invariants (leaves must have empty surrogates).
    pruned = Pruner().prune(model_crt, alpha=1e9)
    assert len(pruned.nodes) == 1
    assert pruned.nodes[0].is_leaf is True
    assert pruned.nodes[0].surrogates == ()
    assert pruned.has_surrogates is False


def _build_handcrafted_surrogate_model() -> tuple[TreeModel, ImputationSpec]:
    """Build a deterministic 3-node model with two explicit surrogates (normal + inverted)."""
    primary_split = SplitConfig(
        predictor="x1",
        method="CRT",
        statistic=0.12,
        statistic_name="gini_gain",
        df=(),
        parent_n=100,
        child_ns=(50, 50),
        threshold=50.0,
        impurity_gain=0.12,
    )
    surr_normal = SurrogateRule(
        split=SplitConfig(
            predictor="s_pos",
            method="CRT",
            statistic=0.10,
            statistic_name="gini_gain",
            df=(),
            parent_n=100,
            child_ns=(50, 50),
            threshold=100.0,
            impurity_gain=0.10,
        ),
        agreement=0.95,
        majority_agreement=0.50,
        n_used=100,
        invert=False,
    )
    surr_inverted = SurrogateRule(
        split=SplitConfig(
            predictor="s_inv",
            method="CRT",
            statistic=0.09,
            statistic_name="gini_gain",
            df=(),
            parent_n=100,
            child_ns=(50, 50),
            threshold=-50.0,
            impurity_gain=0.09,
        ),
        agreement=0.90,
        majority_agreement=0.50,
        n_used=100,
        invert=True,
    )
    root = TreeNode(
        node_id=0,
        depth=0,
        parent_id=None,
        n=100,
        n_events=(40, 60),
        pd_jeffreys=(0.40, 0.60),
        pd_final=(0.40, 0.60),
        class_labels=("Default", "Non-Default"),
        is_leaf=False,
        split=primary_split,
        child_ids=(1, 2),
        leaf_reason=None,
        surrogates=(surr_normal, surr_inverted),
    )
    left = TreeNode(
        node_id=1,
        depth=1,
        parent_id=0,
        n=50,
        n_events=(5, 45),
        pd_jeffreys=(0.10, 0.90),
        pd_final=(0.10, 0.90),
        class_labels=("Default", "Non-Default"),
        is_leaf=True,
        split=None,
        child_ids=(),
        leaf_reason="max_depth",
    )
    right = TreeNode(
        node_id=2,
        depth=1,
        parent_id=0,
        n=50,
        n_events=(35, 15),
        pd_jeffreys=(0.70, 0.30),
        pd_final=(0.70, 0.30),
        class_labels=("Default", "Non-Default"),
        is_leaf=True,
        split=None,
        child_ids=(),
        leaf_reason="max_depth",
    )
    model = TreeModel(
        root_id=0,
        nodes=(root, left, right),
        method="CRT",
        params_fingerprint="fp-dec53-surr",
        class_labels=("Default", "Non-Default"),
        target_class=1,
        target_class_index=0,
    )
    # Imputed mean of x1 = 30.0 (<= 50.0 -> left leaf 0.10)
    imputer = ImputationSpec(
        means={"x1": 30.0, "s_pos": 80.0, "s_inv": -30.0},
        modes={},
        fitted_n=100,
    )
    return model, imputer


def test_dec53_sqlite_and_python_surrogate_cascade_parity() -> None:
    model, imputer = _build_handcrafted_surrogate_model()

    # Rows exercise:
    # 1: primary <= 50 -> left (node 1, pd=0.10)
    # 2: primary > 50 -> right (node 2, pd=0.70)
    # 3: primary NULL, s_pos > 100 (normal surr) -> right (node 2, pd=0.70)
    # 4: primary NULL, s_pos NULL, s_inv <= -50 (inverted surr -> right!) -> right (node 2, pd=0.70)
    # 5: primary NULL, s_pos NULL, s_inv > -50 (inverted surr -> left!) -> left (node 1, pd=0.10)
    # 6: primary NULL, all surrogates NULL -> COALESCE(x1, 30.0) <= 50 -> left (node 1, pd=0.10)
    rows = [
        (1, 20.0, 200.0, -100.0),
        (2, 80.0, 10.0, 10.0),
        (3, None, 150.0, 10.0),
        (4, None, None, -80.0),
        (5, None, None, -10.0),
        (6, None, None, None),
    ]
    expected_node = {1: 1, 2: 2, 3: 2, 4: 2, 5: 1, 6: 1}
    expected_pd = {1: 0.10, 2: 0.70, 3: 0.70, 4: 0.70, 5: 0.10, 6: 0.10}

    sql_case = export_to_sql(model, imputer, include_surrogates=True)
    sql_assign = export_to_sql_assign(
        model,
        imputer,
        table_name="loan_book",
        include_surrogates=True,
        governance_context={"governance_mode": "BANKING"},
    )
    sql_select_right = export_to_sql_select(
        model,
        imputer,
        table_name="loan_book",
        node_id=2,
        include_surrogates=True,
    )
    py_src = export_to_python(model, imputer, include_surrogates=True)
    predict_fn = _exec_python_export(py_src)

    assert "-- Governance governance_mode: BANKING" in sql_assign

    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    cur.execute(
        'CREATE TABLE "loan_book" '
        '(id INTEGER, "x1" REAL, "s_pos" REAL, "s_inv" REAL, '
        '"prediction_score" REAL, "predicted_node_id" INTEGER)'
    )
    cur.executemany(
        'INSERT INTO "loan_book" (id, "x1", "s_pos", "s_inv") VALUES (?, ?, ?, ?)',
        rows,
    )

    # Verify SQL CASE WHEN parity
    case_body = sql_case.split("SELECT ", 1)[1].rstrip(";")
    for rid, score in cur.execute(f'SELECT id, {case_body} FROM "loan_book"'):
        assert math.isclose(score, expected_pd[rid], rel_tol=0.0, abs_tol=1e-12)

    # Verify SQL UPDATE (sql_assign) parity
    cur.executescript(sql_assign)
    for rid, score, nid in cur.execute(
        'SELECT id, "prediction_score", "predicted_node_id" FROM "loan_book"'
    ):
        assert nid == expected_node[rid]
        assert math.isclose(score, expected_pd[rid], rel_tol=0.0, abs_tol=1e-12)

    # Verify SQL SELECT (sql_select) parity for node 2
    selected_ids = {
        row[0] for row in cur.execute(sql_select_right).fetchall()
    }
    assert selected_ids == {2, 3, 4}
    conn.close()

    # Verify Python parity
    for rid, x1, s_pos, s_inv in rows:
        pred = predict_fn({"x1": x1, "s_pos": s_pos, "s_inv": s_inv})
        assert math.isclose(pred, expected_pd[rid], rel_tol=0.0, abs_tol=1e-12)


def test_dec53_decision_format_labels_codes_and_clean_omit_without_surrogates(
    tmp_path: Path,
) -> None:
    model, imputer = _build_handcrafted_surrogate_model()

    dec_labels = export_to_decision(
        model, imputer, use_labels=True, include_surrogates=True
    )
    assert "TreeGov Decision Rulebook" in dec_labels
    assert "Fingerprint: fp-dec53-surr" in dec_labels
    assert "Rule 1 (Node 1):" in dec_labels
    assert "Rule 2 (Node 2):" in dec_labels
    assert "Predicted = Non-Default" in dec_labels
    assert "Predicted = Default" in dec_labels
    assert "Surrogate fallback #1:" in dec_labels

    dec_codes = export_to_decision(
        model, imputer, use_labels=False, include_surrogates=False
    )
    assert "Display mode: codes" in dec_codes
    assert "Predicted = 0" in dec_codes
    assert "Predicted = 1" in dec_codes
    assert "[x1]" in dec_codes
    assert "Surrogate fallback" not in dec_codes

    md_surr = export_to_markdown(model, include_surrogates=True)
    assert "Surrogate fallback #1:" in md_surr
    assert "Surrogate fallback #2:" in md_surr

    # Model without surrogates (CHAID): include_surrogates=True omits cleanly without simulating.
    df = _make_correlated_dataset(n=160, seed=5)
    csv_path = _write_csv(df, tmp_path / "chaid.csv")
    s = Session()
    s.load_dataset(csv_path)
    s.fix_spec(
        target="y",
        target_class=1,
        class_labels={0: "Good", 1: "Bad"},
        predictors=["x_primary", "segment"],
    )
    s.partition(train_frac=0.7, seed=42)
    s.train("CHAID", max_depth=2, min_child_size=15)
    assert s.active_tree is not None
    assert s.active_tree.has_surrogates is False

    for fmt in ("sql", "sql_select", "sql_assign", "python", "decision", "markdown"):
        out_false = s.get_rules(fmt, include_surrogates=False)
        out_true = s.get_rules(fmt, include_surrogates=True)
        assert out_false is not None and out_true is not None
        assert out_true == out_false
        assert "Surrogate" not in out_true


def test_dec53_categorical_sql_select_and_assign_unseen_policies() -> None:
    split = SplitConfig(
        predictor="seg",
        method="CHAID",
        statistic=15.0,
        statistic_name="chi2",
        df=(1,),
        parent_n=100,
        child_ns=(70, 30),
        p_value=0.0001,
        p_value_adjusted=0.0002,
        bonferroni_multiplier=2,
        n_merges=0,
        branches=(("A",), ("B",)),
    )
    root = TreeNode(
        0, 0, None, 100, (30, 70), (0.3, 0.7), (0.3, 0.7), ("Bad", "Good"),
        False, split, (1, 2), None,
    )
    leaf_maj = TreeNode(
        1, 1, 0, 70, (7, 63), (0.1, 0.9), (0.1, 0.9), ("Bad", "Good"),
        True, None, (), "max_depth",
    )
    leaf_min = TreeNode(
        2, 1, 0, 30, (23, 7), (0.75, 0.25), (0.75, 0.25), ("Bad", "Good"),
        True, None, (), "max_depth",
    )
    model = TreeModel(
        0, (root, leaf_maj, leaf_min), "CHAID", "fp-cat", ("Bad", "Good"), 1, 0
    )
    imputer = ImputationSpec(means={}, modes={"seg": "A"}, fitted_n=100)

    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    cur.execute(
        'CREATE TABLE "t" (id INTEGER, "seg" TEXT, '
        '"prediction_score" REAL, "predicted_node_id" INTEGER)'
    )
    cur.executemany(
        'INSERT INTO "t" (id, "seg") VALUES (?, ?)',
        [(1, "A"), (2, "B"), (3, None), (4, "UNSEEN")],
    )

    # unseen_policy="exclude": NULL imputed to 'A' (node 1), UNSEEN -> NULL
    cur.executescript(
        export_to_sql_assign(model, imputer, table_name="t", unseen_policy="exclude")
    )
    res_excl = {
        rid: (score, nid)
        for rid, score, nid in cur.execute(
            'SELECT id, "prediction_score", "predicted_node_id" FROM "t"'
        )
    }
    assert res_excl[1] == (0.1, 1)
    assert res_excl[2] == (0.75, 2)
    assert res_excl[3] == (0.1, 1)
    assert res_excl[4] == (None, None)

    sel_excl = {
        r[0]
        for r in cur.execute(
            export_to_sql_select(
                model, imputer, table_name="t", node_id=1, unseen_policy="exclude"
            )
        ).fetchall()
    }
    assert sel_excl == {1, 3}

    # unseen_policy="majority": UNSEEN routes to majority leaf (node 1, pd=0.1)
    cur.executescript(
        export_to_sql_assign(model, imputer, table_name="t", unseen_policy="majority")
    )
    res_maj = {
        rid: (score, nid)
        for rid, score, nid in cur.execute(
            'SELECT id, "prediction_score", "predicted_node_id" FROM "t"'
        )
    }
    assert res_maj[4] == (0.1, 1)

    sel_maj = {
        r[0]
        for r in cur.execute(
            export_to_sql_select(
                model, imputer, table_name="t", node_id=1, unseen_policy="majority"
            )
        ).fetchall()
    }
    assert sel_maj == {1, 3, 4}

    # unseen_policy="error": documents ELSE 1/0
    sql_err = export_to_sql_assign(
        model, imputer, table_name="t", unseen_policy="error"
    )
    assert "ELSE 1/0" in sql_err
    conn.close()


def test_dec53_mcp_get_rules_all_six_formats(mcp_dir: Path) -> None:
    df = _make_correlated_dataset(n=180, seed=13)
    csv_path = _write_csv(df, mcp_dir / "rules_mcp.csv")
    server.load_dataset(csv_path)
    server.fix_spec(
        target="y",
        target_class=1,
        class_labels={"0": "Good", "1": "Bad"},
        predictors=["x_primary", "x_surr_pos", "segment"],
    )
    server.partition(train_frac=0.7, seed=42)
    server.train(engine="CRT", max_depth=2, min_child_size=15)

    for fmt in ("sql", "sql_select", "sql_assign", "python", "decision", "markdown"):
        out = server.get_rules(
            format=fmt,
            unseen_policy="majority",
            include_surrogates=True,
            table_name="portfolio",
            use_labels=True,
        )
        assert isinstance(out, str) and len(out) > 20
        json.dumps(out, allow_nan=False)

    sql_sel = server.get_rules(
        format="sql_select", table_name="portfolio", node_ids=[1, 2]
    )
    assert 'SELECT * FROM "portfolio"' in sql_sel

    with pytest.raises(ValueError, match="invalid rules format"):
        server.get_rules(format="yaml")
    with pytest.raises(ValueError, match="invalid unseen_policy"):
        server.get_rules(format="sql", unseen_policy="root")
    with pytest.raises(ValueError, match="table_name"):
        server.get_rules(format="sql_select", table_name="bad\nname")


# ---------------------------------------------------------------------------
# DEC-54: hold_training_order in Gains Table + MCP parity
# ---------------------------------------------------------------------------


def test_dec54_build_gains_table_fixed_label_order_and_zero_count_leaf() -> None:
    model, _ = _build_handcrafted_surrogate_model()
    # Model leaves: L1 (pd=0.10), L2 (pd=0.70).
    # Create a sample where L1 has 0 rows (only L2 has observations).
    leaf_assign = np.array([2, 2, 2, 2], dtype=int)
    y = np.array([1, 0, 1, 0], dtype=int)

    res_default = build_gains_table(model, leaf_assign, y, by="leaf")
    assert [r.label for r in res_default.rows] == ["L2"]

    res_fixed = build_gains_table(
        model, leaf_assign, y, by="leaf", fixed_label_order=["L1", "L2"]
    )
    assert [r.label for r in res_fixed.rows] == ["L1", "L2"]
    r0, r1 = res_fixed.rows
    assert r0.n == 0 and r0.n_bad == 0 and r0.n_good == 0
    assert math.isnan(r0.bad_rate)
    assert r0.n_cum == 0 and r0.pop_cum_pct == 0.0 and r0.bad_cum_pct == 0.0
    assert r1.n == 4 and r1.n_cum == 4 and r1.pop_cum_pct == 1.0 and r1.bad_cum_pct == 1.0
    # Header discrimination metrics are invariant to display sorting.
    assert res_fixed.auc == res_default.auc
    assert res_fixed.gini == res_default.gini
    assert res_fixed.ks == res_default.ks

    # Reversed custom order recalculates cumulatives strictly along fixed_label_order.
    leaf_both = np.array([1, 1, 1, 1, 2, 2, 2, 2], dtype=int)
    y_both = np.array([0, 0, 0, 1, 1, 1, 1, 0], dtype=int)
    res_asc = build_gains_table(
        model, leaf_both, y_both, by="leaf", fixed_label_order=["L1", "L2"]
    )
    res_desc = build_gains_table(
        model, leaf_both, y_both, by="leaf", fixed_label_order=["L2", "L1"]
    )
    assert [r.label for r in res_desc.rows] == ["L2", "L1"]
    assert res_desc.rows[0].n_bad_cum == 3
    assert res_asc.rows[0].n_bad_cum == 1
    assert res_desc.gini == res_asc.gini
    assert res_desc.auc == res_asc.auc
    assert res_desc.ks == res_asc.ks

    with pytest.raises(ValueError, match="unknown leaf label"):
        build_gains_table(
            model, leaf_both, y_both, by="leaf", fixed_label_order=["L1", "L99"]
        )
    with pytest.raises(ValueError, match="duplicate label"):
        build_gains_table(
            model, leaf_both, y_both, by="leaf", fixed_label_order=["L1", "L1"]
        )


def test_dec54_session_and_mcp_hold_training_order_oos_and_oot(
    mcp_dir: Path,
) -> None:
    df_dev = _make_correlated_dataset(n=220, seed=21)
    # OOT cohort where all rows fall into high x_primary (so low leaves get 0 rows).
    df_oot = _make_correlated_dataset(n=80, seed=22)
    df_oot["x_primary"] = df_oot["x_primary"].abs() + 80.0
    dev_csv = _write_csv(df_dev, mcp_dir / "dev_gains.csv")
    oot_csv = _write_csv(
        df_oot[["x_primary", "x_surr_pos", "segment", "y"]],
        mcp_dir / "oot_gains.csv",
    )

    server.load_dataset(dev_csv)
    server.fix_spec(
        target="y",
        target_class=1,
        class_labels={"0": "Good", "1": "Bad"},
        predictors=["x_primary", "x_surr_pos", "segment"],
    )
    server.partition(train_frac=0.7, seed=42)
    server.train(engine="CRT", max_depth=2, min_child_size=15)
    server.load_oot(oot_csv)

    gt_train = server.get_gains_table(partition="train", by="leaf")
    train_labels = [r["label"] for r in gt_train["rows"]]
    assert len(train_labels) >= 2

    gt_oos_locked = server.get_gains_table(
        partition="oos", by="leaf", hold_training_order=True
    )
    assert gt_oos_locked["hold_training_order"] is True
    assert gt_oos_locked["training_label_order"] == train_labels
    assert [r["label"] for r in gt_oos_locked["rows"]] == train_labels
    json.dumps(gt_oos_locked, allow_nan=False)

    # OOT with zero-count leaves still preserves all Training leaves and serializes NaN -> None.
    gt_oot_free = server.get_gains_table(
        partition="oot", by="leaf", hold_training_order=False
    )
    gt_oot_locked = server.get_gains_table(
        partition="oot", by="leaf", hold_training_order=True
    )
    assert [r["label"] for r in gt_oot_locked["rows"]] == train_labels
    assert any(r["n"] == 0 and r["bad_rate"] is None for r in gt_oot_locked["rows"])
    assert gt_oot_locked["gini"] == gt_oot_free["gini"]
    assert gt_oot_locked["auc"] == gt_oot_free["auc"]
    assert gt_oot_locked["ks"] == gt_oot_free["ks"]
    json.dumps(gt_oot_locked, allow_nan=False)


# ---------------------------------------------------------------------------
# DEC-55: validation_scheme="none" (100% Training, n_test=0, OOT compatible)
# ---------------------------------------------------------------------------


def test_dec55_backend_scheme_none_lifecycle_and_project_roundtrip(
    tmp_path: Path,
) -> None:
    df_dev = _make_correlated_dataset(n=180, seed=31)
    df_oot = _make_correlated_dataset(n=70, seed=32)
    dev_csv = _write_csv(df_dev, tmp_path / "dev_none.csv")
    oot_csv = _write_csv(df_oot, tmp_path / "oot_none.csv")

    # Train holdout reference for fingerprint comparison
    s_hold = Session()
    s_hold.load_dataset(dev_csv)
    s_hold.fix_spec(
        target="y",
        target_class=1,
        class_labels={0: "Good", 1: "Bad"},
        predictors=["x_primary", "segment"],
    )
    s_hold.partition(train_frac=0.7, seed=42, scheme="holdout")
    s_hold.train("CRT", max_depth=2, min_child_size=15)
    fp_hold = s_hold.active_tree.params_fingerprint  # type: ignore[union-attr]

    # Train scheme="none"
    s = Session()
    s.load_dataset(dev_csv)
    s.fix_spec(
        target="y",
        target_class=1,
        class_labels={0: "Good", 1: "Bad"},
        predictors=["x_primary", "segment"],
    )
    st_part = s.partition(scheme="none", seed=42)
    assert st_part.state == FlowState.PARTITIONED
    assert st_part.validation_scheme == "none"
    assert st_part.train_frac == 1.0
    assert st_part.train_idx is not None and len(st_part.train_idx) == len(df_dev)
    assert st_part.test_idx == ()
    assert st_part.cv_k is None

    st_tr = s.train("CRT", max_depth=2, min_child_size=15)
    assert st_tr.state == FlowState.TRAINED
    assert s.active_tree is not None
    assert s.active_tree.params_fingerprint != fp_hold

    # Summary and validation status explicitly report UNVALIDATED — 100% Training
    summary = s.get_summary()
    assert summary is not None
    assert summary["partition"]["scheme"] == "none"
    assert summary["partition"]["n_train"] == len(df_dev)
    assert summary["partition"]["n_test"] == 0
    assert summary["partition"]["has_oos"] is False
    assert summary["partition"]["has_cv"] is False
    assert summary["partition"]["is_unvalidated"] is True
    assert summary["partition"]["validation_warning"] == "UNVALIDATED — 100% Training"

    val_status = s.get_validation_status()
    assert val_status["scheme"] == "none"
    assert val_status["has_oos"] is False
    assert val_status["has_cv"] is False
    assert val_status["is_unvalidated"] is True
    assert val_status["validation_warning"] == "UNVALIDATED — 100% Training"
    assert val_status["n_test"] == 0
    assert val_status["n_train"] == len(df_dev)

    # evaluate_oos and partition="oos" fail fast; univariate trees succeed with in-sample warning (DEC-56)
    with pytest.raises(ValueError, match="UNVALIDATED — 100% Training"):
        s.evaluate_oos()
    with pytest.raises(RuntimeError, match="validation_scheme='none'"):
        s.get_gains_table(partition="oos")
    uni_none = s.get_univariate_trees()
    assert len(uni_none) == 2
    assert all(r["eval_basis"] == "in_sample" for r in uni_none)
    assert all(r["is_unvalidated"] is True for r in uni_none)
    assert all(r["validation_warning"] == "UNVALIDATED — In-Sample" for r in uni_none)
    oos_cases = s.get_node_cases(0, partition="oos")
    assert oos_cases["n_total"] == 0 and oos_cases["rows"] == []

    # load_oot + evaluate_oot remain 100% operational
    oot_cols = ["x_primary", "segment", "y"]
    oot_slim_csv = _write_csv(df_oot[oot_cols], tmp_path / "oot_slim.csv")
    st_oot_load = s.load_oot(oot_slim_csv)
    assert st_oot_load.state == FlowState.OOT_LOADED
    st_oot_eval = s.evaluate_oot()
    assert st_oot_eval.state == FlowState.OOT_EVALUATED
    assert st_oot_eval.oot_report is not None
    assert st_oot_eval.oot_report.drop.gini_oos is None
    assert st_oot_eval.oot_report.drop.gini_oot is not None
    assert s.get_validation_status()["has_oot"] is True

    # .tgproj round-trip preserves scheme="none"
    manifest = {
        "schema_version": "1.0",
        "dataset_ref": dev_csv,
        "utc_timestamp": "2026-12-07T15:00:00Z",
        "trees": {
            "t1": {
                "name": "Exploratory Full Fit",
                "engine": "CRT",
                "train_params": {"max_depth": 2, "min_child_size": 15},
                "seed": 42,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "params_fingerprint": s.active_tree.params_fingerprint,
                "manual_overrides": [],
                "partition": {"scheme": "none", "train_frac": 1.0, "n_test": 0},
            }
        },
    }
    proj_path = tmp_path / "exploratory.tgproj"
    save_project(manifest, proj_path)
    loaded = load_project(proj_path)
    assert loaded["trees"]["t1"]["partition"]["scheme"] == "none"


def test_dec55_mcp_scheme_none_parity(mcp_dir: Path) -> None:
    df_dev = _make_correlated_dataset(n=150, seed=41)
    df_oot = _make_correlated_dataset(n=60, seed=42)[["x_primary", "segment", "y"]]
    dev_csv = _write_csv(df_dev, mcp_dir / "mcp_none_dev.csv")
    oot_csv = _write_csv(df_oot, mcp_dir / "mcp_none_oot.csv")

    server.load_dataset(dev_csv)
    server.fix_spec(
        target="y",
        target_class=1,
        class_labels={"0": "Good", "1": "Bad"},
        predictors=["x_primary", "segment"],
    )
    st_part = server.partition(scheme="none", seed=42)
    assert st_part["validation_scheme"] == "none"
    assert "train_idx" not in st_part and "test_idx" not in st_part and "cv_folds" not in st_part
    assert st_part["n_train"] == len(df_dev)
    assert st_part["n_test"] == 0
    assert st_part["n_cv_folds"] == 0
    assert st_part["train_frac"] == 1.0
    json.dumps(st_part, allow_nan=False)

    st_tr = server.train(engine="CRT", max_depth=2, min_child_size=15)
    assert st_tr["state"] == "TRAINED"
    json.dumps(st_tr, allow_nan=False)

    summary = server.get_summary()
    assert summary["partition"]["scheme"] == "none"
    assert summary["partition"]["n_test"] == 0
    assert summary["partition"]["is_unvalidated"] is True
    assert summary["partition"]["validation_warning"] == "UNVALIDATED — 100% Training"
    json.dumps(summary, allow_nan=False)

    with pytest.raises(ValueError, match="UNVALIDATED — 100% Training"):
        server.evaluate_oos()

    st_oot_load = server.load_oot(oot_csv)
    assert st_oot_load["state"] == "OOT_LOADED"
    st_oot_eval = server.evaluate_oot()
    assert st_oot_eval["state"] == "OOT_EVALUATED"
    json.dumps(st_oot_eval, allow_nan=False)
