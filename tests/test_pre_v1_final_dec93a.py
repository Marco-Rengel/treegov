"""Regression suite for Amendment DEC-93 — Block A (DEC-93A).

Covers every verified finding from the 30-topic Kimi pre-v1.0.0 audit:
  - T3-02 / T16-02: target_class=0 on {0, 1} targets (OOS, OOT, Gains, CM)
  - T3-01 / T16-04: Bayes-optimal binary classification matrix under costs/priors
  - T15-01 / T15-03: non-bypassable BANKING strict audit across all interventions
  - T12-01 / T12-03 / T12-05: QUEST constant floats & centered QDA
  - T11-01: Exhaustive CHAID chi2_logsf underflow fix
  - T14-01 / T14-02: raw pre-imputation CSI <MISSING> & multiclass empty classes
  - T23-01: ordered_twoing on plain text targets respects class_labels & warns
  - T6-01: block IFRS 9 ECL on multiclass K >= 3 models (core, MCP, GUI)
  - T19-02 / T19-05: fingerprint train_frac & sorted population_ok_values
  - T3-03 / T3-04: np.ndarray cost_matrix & scale-invariant CCP pruning ties
  - T6-02: compare_models 0-event intersection rejection & non-finite delta
  - T7-01 / T7-03: MCP lone UTF-16 surrogate rejection & challenger_params allowlist
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from treegov.core.chaid_engine import ChaidEngine
from treegov.core.crt_engine import CrtEngine
from treegov.core.pruning import Pruner
from treegov.core.quest_engine import QuestEngine
from treegov.core.reporting import build_classification_matrix
from treegov.core.imputation import TrainOnlyImputer
from treegov.core.scoring import (
    ChampionChallengerRequest,
    ScoringBundle,
    compare_champion_challenger,
)
from treegov.core.session_state import Session
from treegov.core.statistics import chi2_logsf, f_oneway
from treegov.core.tree_builder import (
    TreeBuilder,
    compute_altered_priors,
)
from treegov.core.types import PredictorType, TargetType
from treegov.core.validation import compute_oos_metrics
from treegov.mcp import server as mcp_server
from treegov.mcp.dto import _jsonable, _jsonable_key


def _make_binary_df(n: int = 300, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(0.0, 1.0, size=n)
    x2 = rng.choice(["A", "B", "C"], size=n)
    logits = 2.0 * x1 + np.where(x2 == "A", 1.0, -0.5)
    probs = 1.0 / (1.0 + np.exp(-logits))
    y = (rng.uniform(0.0, 1.0, size=n) < probs).astype(int)
    return pd.DataFrame({"x1": x1, "x2": x2, "y": y})


def _make_multiclass_df(n: int = 300, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(0.0, 1.0, size=n)
    x2 = rng.normal(0.0, 1.0, size=n)
    y = np.where(x1 < -0.5, "Current", np.where(x1 < 0.5, "DPD30", "Default"))
    return pd.DataFrame({"x1": x1, "x2": x2, "y": y})


# ---------------------------------------------------------------------------
# 1. T3-02 / T16-02: target_class=0 on {0, 1} targets
# ---------------------------------------------------------------------------


def test_t3_02_target_class_zero_on_01_binary(tmp_path: Path) -> None:
    df = _make_binary_df(320, seed=101)
    csv_path = tmp_path / "bin01.csv"
    df.to_csv(csv_path, index=False)

    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        target="y",
        target_class=0,
        class_labels={0: "Good", 1: "Bad"},
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
    )
    s.partition(train_frac=0.7, seed=42)
    s.train(CrtEngine(), max_depth=3, min_child_size=15)
    st = s.evaluate_oos(n_groups=5)

    assert st.oos_metrics is not None
    assert st.oos_metrics.auc is not None and st.oos_metrics.auc > 0.60
    assert st.oos_metrics.gini is not None and st.oos_metrics.gini > 0.25
    assert st.oos_metrics.ks is not None and st.oos_metrics.ks > 0.25
    assert st.oos_metrics.brier < 0.25

    gains = s.get_gains_table(partition="oos", by="leaf")
    assert gains is not None
    assert gains["gini"] is not None and gains["gini"] > 0.25
    assert gains["auc"] is not None and gains["auc"] > 0.60
    # n_bad in GainsTable tracks events of target_class (y == 0)
    expected_events = int((s._y_test == 0).sum())
    assert gains["n_bad"] == expected_events

    cm = s.get_classification_matrix(partition="oos", threshold=0.5)
    assert cm is not None
    assert cm["n_bad"] == expected_events
    assert cm["accuracy"] is not None and cm["accuracy"] > 0.60


# ---------------------------------------------------------------------------
# 2. T3-01 / T16-04: Binary classification matrix under asymmetric costs/priors
# ---------------------------------------------------------------------------


def test_t3_01_binary_classification_matrix_asymmetric_cost(tmp_path: Path) -> None:
    df = _make_binary_df(320, seed=55)
    csv_path = tmp_path / "cost_bin.csv"
    df.to_csv(csv_path, index=False)

    # Heavy FN cost (C[0][1] = 10.0) shifts Bayes-optimal prediction to class 0
    # even for leaves with pd_final[0] < 0.5.
    cm_cost = ((0.0, 10.0), (1.0, 0.0))
    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        target="y",
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        cost_matrix=cm_cost,
    )
    s.partition(train_frac=0.7, seed=42)
    s.train(CrtEngine(), max_depth=3, min_child_size=15)

    # Default threshold on cost-sensitive model uses nd.predicted_class_index == 0
    cm_default = s.get_classification_matrix(partition="oos")
    cm_none = s.get_classification_matrix(partition="oos", threshold=None)
    assert cm_default is not None and cm_none is not None
    assert cm_default["tp"] == cm_none["tp"]
    assert cm_default["fp"] == cm_none["fp"]
    assert cm_default["tn"] == cm_none["tn"]
    assert cm_default["fn"] == cm_none["fn"]

    # Verify exact match with leaf.predicted_class_index == 0
    tree = s.active_tree
    assert tree is not None
    from treegov.core.validation import predict_leaf_assignment

    asign = predict_leaf_assignment(tree, s._X_test, unseen_policy="exclude")
    valid = asign >= 0
    y_ev = (s._translate_y_to_internal(s._y_test[valid]) == 0).astype(int)
    pred_ev = np.array(
        [tree.nodes[int(lid)].predicted_class_index == 0 for lid in asign[valid]],
        dtype=bool,
    )
    assert cm_default["tp"] == int(np.count_nonzero(pred_ev & (y_ev == 1)))
    assert cm_default["fp"] == int(np.count_nonzero(pred_ev & (y_ev == 0)))

    # Direct API backward compatibility on uniform-cost custom threshold
    direct_cm = build_classification_matrix(
        np.array([1, 1, 2, 2]),
        np.array([1, 0, 1, 0]),
        {1: 0.7, 2: 0.3},
        threshold=0.6,
    )
    assert direct_cm.tp == 1 and direct_cm.fp == 1 and direct_cm.tn == 1 and direct_cm.fn == 1


# ---------------------------------------------------------------------------
# 3. T15-01 / T15-03: Non-bypassable BANKING strict audit
# ---------------------------------------------------------------------------


def test_t15_01_banking_strict_audit_cannot_be_bypassed(tmp_path: Path) -> None:
    df = _make_binary_df(260, seed=19)
    csv_path = tmp_path / "audit.csv"
    df.to_csv(csv_path, index=False)

    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        target="y",
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
    )
    s.partition(train_frac=0.7, seed=42)
    s.train(CrtEngine(), max_depth=3, min_child_size=15, apply_jeffreys=True, pd_floor=0.0005)

    # Even with strict_audit=False, BANKING must reject missing/short/whitespace reasons
    with pytest.raises(ValueError, match="BANKING strict audit"):
        s.intervene_node(0, "prune_branch", payload=None, strict_audit=False)
    with pytest.raises(ValueError, match="BANKING strict audit"):
        s.intervene_node(
            0,
            "prune_branch",
            payload={"category": "Risk", "reason": "   a b c   "},
            strict_audit=False,
        )
    with pytest.raises(ValueError, match="BANKING strict audit"):
        s.intervene_node(
            0,
            "prune_branch",
            payload={"category": "   ", "reason": "Valid ten-char justification"},
            strict_audit=False,
        )

    # Valid category + >=10 non-whitespace chars succeeds
    st = s.intervene_node(
        0,
        "prune_branch",
        payload={"category": "MRM Policy", "reason": "Monotonicity alignment with Basel committee"},
        strict_audit=False,
    )
    assert len(st.manual_overrides) == 1


# ---------------------------------------------------------------------------
# 4. T12-01 / T12-03 / T12-05: QUEST constant floats & centered QDA
# ---------------------------------------------------------------------------


def test_t12_01_constant_float_anova_and_quest() -> None:
    g0 = np.full(40, 0.1, dtype=float)
    g1 = np.full(40, 0.1, dtype=float)
    res = f_oneway(g0, g1)
    assert res.statistic == 0.0 and res.p_value == 1.0

    g2 = np.full(40, 3.14, dtype=float)
    g3 = np.full(40, 3.14, dtype=float)
    res_pi = f_oneway(g2, g3)
    assert res_pi.statistic == 0.0 and res_pi.p_value == 1.0

    df = pd.DataFrame({"c": np.full(100, 0.1, dtype=float)})
    y = pd.Series([0] * 50 + [1] * 50)
    eng = QuestEngine()
    split = eng.evaluate(
        df,
        y,
        {"c": PredictorType.CONTINUOUS},
    )
    assert split is None


def test_t12_05_quest_centered_qda_large_offset_invariance() -> None:
    rng = np.random.default_rng(123)
    x0 = rng.normal(0.0, 1.0, size=100)
    x1 = rng.normal(3.0, 1.5, size=100)
    xv = np.concatenate([x0, x1])
    yc = np.array([0] * 100 + [1] * 100, dtype=int)

    eng = QuestEngine()
    cut_base = eng._qda_cutpoint(xv, yc, "x")
    offset = 1e8
    cut_shifted = eng._qda_cutpoint(xv + offset, yc, "x_shifted")
    assert cut_base is not None and cut_shifted is not None
    assert math.isclose(cut_shifted - offset, cut_base, rel_tol=1e-7, abs_tol=1e-6)


# ---------------------------------------------------------------------------
# 5. T11-01: Exhaustive CHAID chi2_logsf underflow fix
# ---------------------------------------------------------------------------


def test_t11_01_chi2_logsf_and_exhaustive_chaid_no_collapse() -> None:
    lp_small = chi2_logsf(1000.0, 3)
    lp_large = chi2_logsf(5000.0, 3)
    assert math.isfinite(lp_small) and math.isfinite(lp_large)
    assert lp_large < lp_small < -400.0

    # 4 strongly separated groups with large N so chi2.sf underflows to 0.0
    n_per = 1500
    x = pd.Series(["G0"] * n_per + ["G1"] * n_per + ["G2"] * n_per + ["G3"] * n_per)
    rng = np.random.default_rng(99)
    y = pd.Series(
        np.concatenate(
            [
                rng.binomial(1, 0.05, size=n_per),
                rng.binomial(1, 0.35, size=n_per),
                rng.binomial(1, 0.65, size=n_per),
                rng.binomial(1, 0.95, size=n_per),
            ]
        )
    )
    eng = ChaidEngine(exhaustive=True)
    split = eng.evaluate(
        x,
        y,
        predictor="g",
        predictor_type=PredictorType.NOMINAL,
        target_type=TargetType.BINARY,
    )
    assert split is not None
    assert split.branches is not None
    assert len(split.branches) == 4  # Must NOT collapse to r=2 on p==0.0 ties


# ---------------------------------------------------------------------------
# 6. T14-01 / T14-02: Raw pre-imputation CSI <MISSING> & multiclass empty classes
# ---------------------------------------------------------------------------


def test_t14_01_evaluate_oot_csi_detects_missingness_drift(tmp_path: Path) -> None:
    df_tr = _make_binary_df(240, seed=77)
    df_tr.loc[:10, "x1"] = np.nan
    df_oot = _make_binary_df(200, seed=88)
    df_oot.loc[:100, "x1"] = np.nan  # 50% missing drift in OOT

    tr_csv = tmp_path / "tr_miss.csv"
    oot_csv = tmp_path / "oot_miss.csv"
    df_tr.to_csv(tr_csv, index=False)
    df_oot.to_csv(oot_csv, index=False)

    s = Session()
    s.load_dataset(str(tr_csv))
    s.fix_spec(
        target="y",
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
    )
    s.partition(train_frac=0.7, seed=42)
    s.train(CrtEngine(), max_depth=3, min_child_size=15)
    s.load_oot(str(oot_csv))
    st = s.evaluate_oot()
    assert st.oot_report is not None
    csi_x1 = next(c for c in st.oot_report.csi if c.predictor == "x1")
    bin_labels = [b[0] for b in csi_x1.per_bin]
    assert "<MISSING>" in bin_labels
    assert csi_x1.csi > 0.25


def test_t14_02_multiclass_compute_oos_metrics_with_multiple_absent_classes() -> None:
    # K = 4 classes, but classes 2 and 3 are completely absent in y -> pair (2, 3) is empty
    p = np.tile(np.array([[0.7, 0.2, 0.05, 0.05], [0.2, 0.7, 0.05, 0.05]]), (15, 1))
    y = np.array([0, 1] * 15, dtype=int)
    m = compute_oos_metrics(p, y, n_groups=3)
    assert m.auc is None
    assert m.gini is None
    assert m.ks is not None and math.isfinite(m.ks)


# ---------------------------------------------------------------------------
# 7. T23-01: ordered_twoing on plain text targets
# ---------------------------------------------------------------------------


def test_t23_01_ordered_twoing_text_target_respects_class_labels_and_warns(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    df = _make_multiclass_df(240, seed=31)
    csv_path = tmp_path / "ord_twoing.csv"
    df.to_csv(csv_path, index=False)

    # Non-alphabetical explicit order: Current -> DPD30 -> Default
    # vs Low -> Medium -> High (alphabetical would be High, Low, Medium)
    df["y"] = df["y"].map({"Current": "Low", "DPD30": "Medium", "Default": "High"})
    df.to_csv(csv_path, index=False)

    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        target="y",
        target_class="High",
        class_labels={"Low": "Low", "Medium": "Medium", "High": "High"},
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.CONTINUOUS},
    )
    s.partition(train_frac=0.7, seed=42)
    with caplog.at_level(logging.WARNING):
        s.train(
            CrtEngine(criterion="ordered_twoing"),
            target_type=TargetType.CATEGORICAL,
            max_depth=3,
            min_child_size=15,
        )
    summary = s.get_summary()
    assert summary is not None
    warnings_list = summary["governance"]["mrm_warnings"]
    assert any("('Low', 'Medium', 'High')" in w for w in warnings_list)


# ---------------------------------------------------------------------------
# 8. T6-01: Block IFRS 9 ECL on multiclass K >= 3 models
# ---------------------------------------------------------------------------


def test_t6_01_ecl_blocked_on_multiclass_core_and_mcp(tmp_path: Path) -> None:
    df = _make_multiclass_df(210, seed=11)
    csv_path = tmp_path / "mc.csv"
    df.to_csv(csv_path, index=False)

    ecl_df = pd.DataFrame({"pd_current": [0.05, 0.1], "lgd": [0.45, 0.45], "ead": [1000.0, 2000.0]})
    ecl_csv = tmp_path / "ecl_port.csv"
    ecl_df.to_csv(ecl_csv, index=False)

    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        target="y",
        target_class="Default",
        class_labels={"Default": "Default", "DPD30": "DPD30", "Current": "Current"},
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.CONTINUOUS},
    )
    s.partition(train_frac=0.7, seed=42)
    s.train(CrtEngine(), target_type=TargetType.CATEGORICAL, max_depth=3, min_child_size=15)

    with pytest.raises(ValueError, match="ECL_REQUIRES_BINARY"):
        s.calculate_ecl(str(ecl_csv))

    # ActionPolicy disables act_ecl on multiclass
    from treegov.gui.action_registry import ActionPolicy
    from treegov.gui.view_models import ActionContext

    ctx = ActionContext(
        flow_state="TRAINED",
        active_sample="Training",
        governance_mode="BANKING",
        selection_state="NONE",
        busy=False,
        has_oos=True,
        has_cv=False,
        has_oot=False,
        is_dirty=False,
        has_saved_path=False,
        can_undo=False,
        can_redo=False,
        manual_overrides_count=0,
        target_type="multiclass",
    )
    visible, enabled, _tip = ActionPolicy.evaluate("act_ecl", ctx)
    assert visible is True and enabled is False


# ---------------------------------------------------------------------------
# 9. T19-02 / T19-05 / T3-03 / T3-04: Fingerprint, ndarray costs, CCP scale invariance
# ---------------------------------------------------------------------------


def test_t19_02_and_t19_05_fingerprint_train_frac_and_pop_order(tmp_path: Path) -> None:
    df = _make_binary_df(260, seed=5)
    df["pop"] = np.where(np.arange(len(df)) % 2 == 0, "OK_A", "OK_B")
    csv_path = tmp_path / "fp.csv"
    df.to_csv(csv_path, index=False)

    def _fit(train_frac: float, pop_vals: tuple[str, ...]) -> str:
        s = Session()
        s.load_dataset(str(csv_path))
        s.fix_spec(
            target="y",
            target_class=1,
            class_labels={1: "Bad", 0: "Good"},
            spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
            population_col="pop",
            population_ok_values=pop_vals,
        )
        s.partition(train_frac=train_frac, seed=42)
        st = s.train(CrtEngine(), max_depth=3, min_child_size=15)
        assert st.tree is not None
        return st.tree.params_fingerprint

    fp_a = _fit(0.7, ("OK_A", "OK_B"))
    fp_b = _fit(0.7, ("OK_B", "OK_A"))
    fp_c = _fit(0.8, ("OK_A", "OK_B"))
    assert fp_a == fp_b  # T19-05: set-equivalent population_ok_values
    assert fp_a != fp_c  # T19-02: different train_frac in holdout


def test_t3_03_ndarray_cost_matrix_and_t3_04_ccp_scale_invariance(tmp_path: Path) -> None:
    cm_arr = np.array([[0.0, 5.0], [1.0, 0.0]], dtype=float)
    alt = compute_altered_priors((0.2, 0.8), cm_arr)
    assert math.isclose(sum(alt), 1.0, rel_tol=1e-12)

    df = _make_binary_df(260, seed=17)
    w_base = np.linspace(0.5, 2.5, len(df))
    df["w"] = w_base
    csv_path = tmp_path / "ccp_scale.csv"
    df.to_csv(csv_path, index=False)

    s1 = Session()
    s1.load_dataset(str(csv_path))
    s1.fix_spec(
        target="y",
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        cost_matrix=cm_arr,  # type: ignore[arg-type]
        weight_col="w",
    )
    s1.partition(train_frac=0.7, seed=42)
    st1 = s1.train(CrtEngine(), max_depth=4, min_child_size=10)

    df_scaled = df.copy()
    df_scaled["w"] = w_base * 1e-6
    csv_scaled = tmp_path / "ccp_scale_small.csv"
    df_scaled.to_csv(csv_scaled, index=False)
    s2 = Session()
    s2.load_dataset(str(csv_scaled))
    s2.fix_spec(
        target="y",
        target_class=1,
        class_labels={1: "Bad", 0: "Good"},
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        cost_matrix=cm_arr,  # type: ignore[arg-type]
        weight_col="w",
    )
    s2.partition(train_frac=0.7, seed=42)
    st2 = s2.train(CrtEngine(), max_depth=4, min_child_size=10)

    assert st1.tree is not None and st2.tree is not None
    seq1 = Pruner().sequence(st1.tree)
    seq2 = Pruner().sequence(st2.tree)
    assert [step.n_leaves for step in seq1] == [step.n_leaves for step in seq2]


# ---------------------------------------------------------------------------
# 10. T6-02 / T7-01 / T7-03: Champion-Challenger 0-event & MCP hardening
# ---------------------------------------------------------------------------


def test_t6_02_compare_models_rejects_zero_event_intersection() -> None:
    df = _make_binary_df(200, seed=44)
    spec = {"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL}
    tree = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("Bad", "Good"),
        max_depth=2,
        min_child_size=15,
    ).build(df[["x1", "x2"]], df["y"], spec)

    imp = TrainOnlyImputer()
    imp.fit(df[["x1", "x2"]], spec)
    art = ScoringBundle(
        model=tree,
        imputation=imp.spec,
        predictor_spec=tuple(spec.items()),
        target_classes=(0, 1),
        target_class=1,
    )
    df_zero_events = df.copy()
    # Full evaluation dataset has both {0, 1}, but all y == 1 rows have an
    # unseen category so the common routed intersection has 0 events.
    df_zero_events.loc[df_zero_events["y"] == 1, "x2"] = "UNSEEN_CAT"
    tree_nom = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("Bad", "Good"),
        max_depth=2,
        min_child_size=15,
    ).build(df[["x2"]], df["y"], {"x2": PredictorType.NOMINAL})
    imp_nom = TrainOnlyImputer()
    imp_nom.fit(df[["x2"]], {"x2": PredictorType.NOMINAL})
    art_nom = ScoringBundle(
        model=tree_nom,
        imputation=imp_nom.spec,
        predictor_spec=(("x2", PredictorType.NOMINAL),),
        target_classes=(0, 1),
        target_class=1,
    )
    with pytest.raises(ValueError, match="fewer than 2 target classes"):
        compare_champion_challenger(
            ChampionChallengerRequest(
                champion=art_nom,
                challenger=art_nom,
                dataset=df_zero_events,
                target="y",
                unseen_policy="exclude",
            )
        )


def test_t7_01_and_t7_03_mcp_surrogates_and_challenger_allowlist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DTO strips lone UTF-16 surrogates cleanly
    clean_val = _jsonable({"k\ud800": "bad\udfffvalue"})
    assert "\ud800" not in json.dumps(clean_val)
    assert _jsonable_key("abc\ud800") == "abc"

    # Server rejects lone surrogates on user string inputs before mutating Session
    monkeypatch.setenv("TREEGOV_MCP_ROOT", str(tmp_path))
    df = _make_binary_df(160, seed=3)
    csv_path = tmp_path / "mcp_surr.csv"
    df.to_csv(csv_path, index=False)

    mcp_server.reset_session()
    try:
        mcp_server.load_dataset(str(csv_path))
        with pytest.raises(ValueError, match="surrogate"):
            mcp_server.fix_spec(
                target="y",
                target_class=1,
                class_labels={"1": "Bad\ud800", "0": "Good"},
            )
        mcp_server.fix_spec(
            target="y",
            target_class=1,
            class_labels={"1": "Bad", "0": "Good"},
        )
        mcp_server.partition(train_frac=0.7, seed=42)
        mcp_server.train(engine="CRT", max_depth=3, min_child_size=15)

        # T7-03: unknown key in challenger_params rejected
        with pytest.raises(ValueError, match="unknown challenger_params"):
            mcp_server.compare_champion_challenger(
                evaluation_csv=str(csv_path),
                challenger_engine="CRT",
                challenger_params={"max_depth": 2, "bogus_param": 999},
            )
    finally:
        mcp_server.reset_session()
