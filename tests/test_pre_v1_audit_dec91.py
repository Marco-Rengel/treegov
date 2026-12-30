"""Regression and adversarial tests for Block A (DEC-91A, 13 audit findings).

Covers all 13 verified quantitative findings from the Pre-v1.0.0 Audit Report:
  - AUD-13: Scale-invariant Jeffreys smoothing with Kish n_eff
  - AUD-14: Exact multiclass pd_floor simplex projection + pd_floor < 1/K guard
  - AUD-17: Weighted Hosmer-Lemeshow with small group weights (< 1e-6)
  - AUD-21: Scale-invariant nominal chi2 in QUEST Stage 1 via Kish n_eff
  - AUD-09: QUEST Stage 2 QDA cost_matrix + adjust_priors_by_costs & no double weight
  - AUD-10: QUEST Stage 2 integer class range guard
  - AUD-11: ChaidEngine.score_split continuous centering (y + 1e8)
  - AUD-12 (part 2): QUEST Stage 2 _gini_impurity_from_probs consistency
  - AUD-15: Pruner.compute_validation_losses recomputes class on new cost_matrix
  - AUD-16: TrainOnlyImputer numeric CategoricalDtype & TreeBuilder finite min_child_weight
  - AUD-18: predict_leaf_assignment rejects +/-inf
  - AUD-19 (part 1): psi_index rejects NaN / +/-inf / negative values
  - AUD-20: CV auto-pruning evaluates final root candidate (beta_max = +inf) directly
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from treegov.core.chaid_engine import ChaidEngine
from treegov.core.crt_engine import CrtEngine
from treegov.core.imputation import TrainOnlyImputer
from treegov.core.pruning import Pruner
from treegov.core.quest_engine import QuestEngine
from treegov.core.session_state import Session
from treegov.core.stability import psi_index
from treegov.core.tree_builder import (
    TreeBuilder,
    compute_altered_priors,
    predict_node_class,
)
from treegov.core.types import PredictorType, TargetType
from treegov.core.validation import compute_oos_metrics, predict_leaf_assignment


# ---------------------------------------------------------------------------
# AUD-13: Scale-invariant Jeffreys smoothing with Kish n_eff
# ---------------------------------------------------------------------------


def test_aud13_jeffreys_scale_invariance_and_uniform_parity() -> None:
    """Weighted Jeffreys PD is invariant under w -> c * w and matches unweighted when uniform."""
    rng = np.random.default_rng(42)
    n = 120
    X = pd.DataFrame({"x": rng.normal(size=n)})
    y = pd.Series((X["x"] > 0.2).astype(int))
    spec = {"x": PredictorType.CONTINUOUS}

    # Non-uniform base weights
    w_base = rng.uniform(0.5, 5.0, size=n)
    scales = [1e-6, 1.0 / float(w_base.sum()), 1.0, 1e8]

    models = []
    for s in scales:
        b = TreeBuilder(
            CrtEngine(),
            target_type=TargetType.BINARY,
            target_class=1,
            class_labels=("bad", "good"),
            max_depth=1,
            min_child_size=20,
            pd_floor=0.0005,
            apply_jeffreys=True,
            weights=w_base * s,
        )
        models.append(b.build(X, y, spec))

    ref = models[0]
    for m in models[1:]:
        assert len(m.nodes) == len(ref.nodes)
        for n_ref, n_cur in zip(ref.nodes, m.nodes):
            assert np.allclose(n_cur.pd_jeffreys, n_ref.pd_jeffreys, rtol=1e-12, atol=1e-12)
            assert np.allclose(n_cur.pd_final, n_ref.pd_final, rtol=1e-12, atol=1e-12)

    # Exact Kish n_eff formula verification on root node
    w_sum = float(w_base.sum())
    n_eff = (w_sum ** 2) / float(np.sum(w_base ** 2))
    w_bad = float(w_base[y == 1].sum())
    p_bad = w_bad / w_sum
    expected_p0 = (n_eff * p_bad + 0.5) / (n_eff + 1.0)
    assert math.isclose(ref.nodes[0].pd_jeffreys[0], expected_p0, rel_tol=1e-12, abs_tol=1e-12)

    # Uniform weights reduce identically to unweighted (counts + 0.5) / (n + 0.5 * K)
    m_unweighted = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("bad", "good"),
        max_depth=1,
        min_child_size=20,
        pd_floor=0.0005,
        apply_jeffreys=True,
        weights=None,
    ).build(X, y, spec)
    for c in (1e-6, 1.0, 1e6):
        m_unif = TreeBuilder(
            CrtEngine(),
            target_type=TargetType.BINARY,
            target_class=1,
            class_labels=("bad", "good"),
            max_depth=1,
            min_child_size=20,
            pd_floor=0.0005,
            apply_jeffreys=True,
            weights=np.full(n, c, dtype=float),
        ).build(X, y, spec)
        for n_u, n_w in zip(m_unweighted.nodes, m_unif.nodes):
            assert np.allclose(n_w.pd_jeffreys, n_u.pd_jeffreys, rtol=1e-14, atol=1e-14)
            assert np.allclose(n_w.pd_final, n_u.pd_final, rtol=1e-14, atol=1e-14)


# ---------------------------------------------------------------------------
# AUD-14: Exact multiclass pd_floor simplex projection + pd_floor < 1/K guard
# ---------------------------------------------------------------------------


def test_aud14_multiclass_pd_floor_guard_and_exact_simplex_projection() -> None:
    """Reject pd_floor >= 1/K and guarantee exact lower bound & sum=1 for K >= 3."""
    X = pd.DataFrame({"x": np.arange(100, dtype=float)})
    # Class distribution: 0 events of class 'A' in right leaf, 26% 'B', 74% 'C'
    # Build a root-only tree with raw empirical probs [0.0, 0.26, 0.74]
    y_vals = ["B"] * 26 + ["C"] * 74
    # Include at least one 'A' if needed, or test with 100 rows: 0 'A' is K=2,
    # so make 1 'A', 25 'B', 74 'C' -> raw probs [0.01, 0.25, 0.74]
    y = pd.Series(["A"] * 1 + ["B"] * 25 + ["C"] * 74)
    spec = {"x": PredictorType.CONTINUOUS}

    # Guard: pd_floor >= 1/3 must raise ValueError for K=3
    for bad_floor in (1.0 / 3.0, 0.40):
        builder_bad = TreeBuilder(
            CrtEngine(),
            target_type=TargetType.CATEGORICAL,
            target_class="A",
            class_labels=("A", "B", "C"),
            max_depth=0,
            min_child_size=5,
            pd_floor=bad_floor,
            apply_jeffreys=False,
        )
        with pytest.raises(ValueError, match="1/K"):
            builder_bad.build(X, y, spec)

    # Cascading clamp test: raw = [0.01, 0.25, 0.74], floor = 0.25
    # Naive clip-and-renormalize would push class 1 below 0.25; exact water-filling
    # pins both class 0 and class 1 to 0.25 and sets class 2 to 0.50.
    builder_ok = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.CATEGORICAL,
        target_class="A",
        class_labels=("A", "B", "C"),
        max_depth=0,
        min_child_size=5,
        pd_floor=0.25,
        apply_jeffreys=False,
    )
    model = builder_ok.build(X, y, spec)
    pd_f = model.nodes[0].pd_final
    assert min(pd_f) >= 0.25 - 1e-15
    assert abs(sum(pd_f) - 1.0) <= 1e-12
    assert np.allclose(pd_f, (0.25, 0.25, 0.50), atol=1e-12)

    # Also test cascade where second component starts > floor (0.26) but drops < 0.25 after first pin
    y2 = pd.Series(["A"] * 1 + ["B"] * 26 + ["C"] * 73)
    model2 = builder_ok.build(X, y2, spec)
    pd_f2 = model2.nodes[0].pd_final
    assert min(pd_f2) >= 0.25 - 1e-15
    assert abs(sum(pd_f2) - 1.0) <= 1e-12
    assert np.allclose(pd_f2, (0.25, 0.25, 0.50), atol=1e-12)


# ---------------------------------------------------------------------------
# AUD-17: Weighted Hosmer-Lemeshow with small group weights (< 1e-6)
# ---------------------------------------------------------------------------


def test_aud17_weighted_hl_small_group_weights() -> None:
    """Small weights (< 1e-6) must not distort pi_g_raw via _HL_EPS."""
    rng = np.random.default_rng(123)
    n = 100
    p = rng.uniform(0.1, 0.9, size=n)
    y = (rng.uniform(size=n) < p).astype(int)

    w_unit = np.ones(n, dtype=float)
    w_tiny = np.full(n, 1e-8, dtype=float)

    m_unit = compute_oos_metrics(p, y, n_groups=10, weights=w_unit)
    m_tiny = compute_oos_metrics(p, y, n_groups=10, weights=w_tiny)

    assert m_unit.hl_stat is not None and m_tiny.hl_stat is not None
    # H = sum_g (O_g - N_g * pi_g)^2 / (N_g * pi_g * (1 - pi_g)) scales linearly with w
    assert math.isclose(m_tiny.hl_stat, m_unit.hl_stat * 1e-8, rel_tol=1e-9, abs_tol=1e-15)


# ---------------------------------------------------------------------------
# AUD-21: Scale-invariant nominal chi2 in QUEST Stage 1 via Kish n_eff
# ---------------------------------------------------------------------------


def test_aud21_quest_stage1_nominal_chi2_scale_invariant() -> None:
    """QUEST Stage 1 nominal chi2 is invariant under w -> c * w with mixed predictors."""
    rng = np.random.default_rng(7)
    n = 200
    y = pd.Series(rng.integers(0, 2, size=n))
    # Strong nominal predictor and moderate continuous predictor
    x_nom = pd.Series(
        np.where(
            rng.uniform(size=n) < 0.75,
            np.where(y == 1, "H", "L"),
            np.where(y == 1, "L", "H"),
        )
    )
    x_num = pd.Series(y.to_numpy(dtype=float) * 0.4 + rng.normal(size=n))
    X = pd.DataFrame({"x_nom": x_nom, "x_num": x_num})
    spec = {"x_nom": PredictorType.NOMINAL, "x_num": PredictorType.CONTINUOUS}

    w_base = rng.uniform(0.5, 4.0, size=n)
    engine = QuestEngine(alpha=0.05)

    res_list = [
        engine.evaluate(X, y, spec, weights=w_base * scale)
        for scale in (1e-6, 1.0, 1e9)
    ]
    assert all(r is not None for r in res_list)
    ref = res_list[0]
    assert ref is not None
    for r in res_list[1:]:
        assert r is not None
        assert r.predictor == ref.predictor
        assert r.statistic_name == ref.statistic_name
        assert math.isclose(r.statistic, ref.statistic, rel_tol=1e-10, abs_tol=1e-12)
        assert math.isclose(r.p_value, ref.p_value, rel_tol=1e-10, abs_tol=1e-12)

    # Uniform weights match unweighted exactly
    r_unw = engine.evaluate(X, y, spec, weights=None)
    r_unif = engine.evaluate(X, y, spec, weights=np.full(n, 1e5, dtype=float))
    assert r_unw is not None and r_unif is not None
    assert r_unw.predictor == r_unif.predictor
    assert math.isclose(r_unw.statistic, r_unif.statistic, rel_tol=1e-12, abs_tol=1e-12)


# ---------------------------------------------------------------------------
# AUD-09 & AUD-10: QUEST Stage 2 cost_matrix + adjust_priors & class guard
# ---------------------------------------------------------------------------


def test_aud09_and_aud10_quest_stage2_costs_and_class_range_guard() -> None:
    """QUEST Stage 2 honors direct cost_matrix+adjust_priors and guards integer class IDs."""
    rng = np.random.default_rng(19)
    n = 160
    y_bin = pd.Series(np.r_[np.zeros(80, dtype=int), np.ones(80, dtype=int)])
    x_num = pd.Series(
        np.r_[rng.normal(0.0, 1.0, size=80), rng.normal(2.0, 1.5, size=80)]
    )
    X = pd.DataFrame({"x": x_num})
    spec = {"x": PredictorType.CONTINUOUS}
    engine = QuestEngine(alpha=0.05)

    # AUD-10: Out-of-range integer class IDs must raise ValueError
    y_oob_neg = pd.Series(np.r_[np.full(80, -1, dtype=int), np.ones(80, dtype=int)])
    y_oob_hi = pd.Series(np.r_[np.zeros(80, dtype=int), np.full(80, 5, dtype=int)])
    cm = ((0.0, 5.0), (1.0, 0.0))
    with pytest.raises(ValueError, match="out of valid range"):
        engine.evaluate(X, y_oob_neg, spec, cost_matrix=cm)
    with pytest.raises(ValueError, match="out of valid range"):
        engine.evaluate(X, y_oob_hi, spec, cost_matrix=cm)

    # AUD-09: Direct API cost_matrix + adjust_priors_by_costs=True (effective_priors=None)
    # must match passing altered priors explicitly and differ from unadjusted no-cost split.
    r_plain = engine.evaluate(X, y_bin, spec)
    r_direct = engine.evaluate(
        X, y_bin, spec, cost_matrix=cm, adjust_priors_by_costs=True
    )
    alt_priors = compute_altered_priors((0.5, 0.5), cm)
    r_explicit = engine.evaluate(
        X,
        y_bin,
        spec,
        effective_priors=alt_priors,
        cost_matrix=cm,
        adjust_priors_by_costs=True,
    )
    # Passing root_class_weights with effective_priors=None must not double-multiply class mass
    r_direct_rw = engine.evaluate(
        X,
        y_bin,
        spec,
        cost_matrix=cm,
        adjust_priors_by_costs=True,
        root_class_weights=(100.0, 400.0),
    )
    assert r_plain is not None and r_direct is not None and r_explicit is not None
    assert r_direct_rw is not None
    assert r_plain.threshold is not None and r_direct.threshold is not None
    assert r_explicit.threshold is not None and r_direct_rw.threshold is not None
    assert not math.isclose(r_direct.threshold, r_plain.threshold, rel_tol=1e-4)
    assert math.isclose(r_direct.threshold, r_explicit.threshold, rel_tol=1e-12, abs_tol=1e-12)
    assert math.isclose(r_direct_rw.threshold, r_direct.threshold, rel_tol=1e-12, abs_tol=1e-12)


# ---------------------------------------------------------------------------
# AUD-11: ChaidEngine.score_split continuous centering (y + 1e8)
# ---------------------------------------------------------------------------


def test_aud11_chaid_score_split_continuous_shift_invariance() -> None:
    """ChaidEngine.score_split on continuous y + 1e8 avoids catastrophic cancellation."""
    rng = np.random.default_rng(11)
    n = 150
    x = pd.Series(np.repeat(["A", "B", "C"], 50))
    y_base = pd.Series(
        np.r_[
            rng.normal(0.0, 1.0, 50),
            rng.normal(1.5, 1.0, 50),
            rng.normal(3.0, 1.0, 50),
        ]
    )
    y_shifted = y_base + 1e8

    engine = ChaidEngine()
    branches = (("A",), ("B",), ("C",))
    s_base = engine.score_split(
        x,
        y_base,
        predictor="x",
        predictor_type=PredictorType.NOMINAL,
        target_type=TargetType.CONTINUOUS,
        branches=branches,
    )
    s_shift = engine.score_split(
        x,
        y_shifted,
        predictor="x",
        predictor_type=PredictorType.NOMINAL,
        target_type=TargetType.CONTINUOUS,
        branches=branches,
    )
    assert math.isclose(s_shift.statistic, s_base.statistic, rel_tol=1e-7, abs_tol=1e-9)
    assert math.isclose(s_shift.p_value, s_base.p_value, rel_tol=1e-7, abs_tol=1e-12)


# ---------------------------------------------------------------------------
# AUD-12 (part 2): QUEST Stage 2 _gini_impurity_from_probs consistency
# ---------------------------------------------------------------------------


def test_aud12_quest_stage2_multiclass_gini_helper() -> None:
    """Multiclass QUEST Stage 2 numeric and nominal splits run cleanly with Gini helper."""
    rng = np.random.default_rng(12)
    n = 150
    y = pd.Series(np.repeat([0, 1, 2], 50))
    X = pd.DataFrame({
        "num": np.r_[
            rng.normal(0.0, 0.5, 50),
            rng.normal(3.0, 0.5, 50),
            rng.normal(6.0, 0.5, 50),
        ],
        "nom": np.repeat(["c0", "c1", "c2"], 50),
    })
    engine = QuestEngine(alpha=0.05)
    r_num = engine.evaluate(X[["num"]], y, {"num": PredictorType.CONTINUOUS})
    r_nom = engine.evaluate(X[["nom"]], y, {"nom": PredictorType.NOMINAL})
    assert r_num is not None and r_num.threshold is not None
    assert r_nom is not None and r_nom.branches is not None


# ---------------------------------------------------------------------------
# AUD-15: Pruner.compute_validation_losses recomputes class on new cost_matrix
# ---------------------------------------------------------------------------


def test_aud15_pruner_validation_losses_recomputes_class_on_new_cost_matrix() -> None:
    """Passing a different cost_matrix recomputes Bayes-optimal leaf class."""
    X = pd.DataFrame({"x": np.arange(100, dtype=float)})
    # 30% class 1 (index 0), 70% class 0 (index 1)
    y = pd.Series([1] * 30 + [0] * 70)
    spec = {"x": PredictorType.CONTINUOUS}

    # Train root-only model with C1 favoring class 0 (index 1): C(0,1)=1, C(1,0)=10
    # Under C1: expected cost of predicting 0 = 10*0.7=7.0, predicting 1 = 1*0.3=0.3 -> predicts 1
    cm1 = ((0.0, 1.0), (10.0, 0.0))
    model = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("bad", "good"),
        max_depth=0,
        min_child_size=10,
        pd_floor=None,
        apply_jeffreys=False,
        cost_matrix=cm1,
    ).build(X, y, spec)
    assert model.nodes[0].predicted_class_index == 1

    # Now evaluate validation losses under reversed C2: C(0,1)=10, C(1,0)=1
    # Under C2: expected cost of predicting 0 = 1*0.7=0.7, predicting 1 = 10*0.3=3.0 -> predicts 0!
    cm2 = ((0.0, 10.0), (1.0, 0.0))
    y_val_internal = np.array([0] * 3 + [1] * 7, dtype=np.int64)
    X_val = pd.DataFrame({"x": np.arange(10, dtype=float)})

    expected_pred = predict_node_class(model.nodes[0].pd_final, cm2)
    assert expected_pred == 0

    losses, _ = Pruner.compute_validation_losses(
        model, X_val, y_val_internal, cost_matrix=cm2
    )
    # Since predicted class is 0: rows with y_val=0 have loss C2[0,0]=0,
    # rows with y_val=1 have loss C2[1,0]=1.0
    expected_losses = np.array([0.0] * 3 + [1.0] * 7, dtype=float)
    assert np.allclose(losses, expected_losses)


# ---------------------------------------------------------------------------
# AUD-16: TrainOnlyImputer numeric CategoricalDtype & finite min_child_weight
# ---------------------------------------------------------------------------


def test_aud16_imputer_numeric_categorical_and_finite_min_child_weight() -> None:
    """Numeric CategoricalDtype imputes cleanly; non-finite min_child_weight is rejected."""
    X_train = pd.DataFrame({
        "ord_cat": pd.Categorical([1, 1, 2, 3], categories=[1, 2, 3], ordered=True),
        "num_cat": pd.Categorical([10, 20, 30, 40], categories=[10, 20, 30, 40]),
    })
    spec = {
        "ord_cat": PredictorType.ORDINAL,
        "num_cat": PredictorType.CONTINUOUS,
    }
    imp = TrainOnlyImputer()
    imp.fit(X_train, spec)

    # Test DataFrame has NaNs and missing fill values from its category lists
    X_test = pd.DataFrame({
        "ord_cat": pd.Categorical([2, np.nan, 3], categories=[2, 3], ordered=True),
        "num_cat": pd.Categorical([20, np.nan, 40], categories=[20, 40]),
    })
    out = imp.transform(X_test)
    assert int(out["ord_cat"].isna().sum()) == 0
    assert int(out["num_cat"].isna().sum()) == 0
    assert out["ord_cat"].iloc[1] == 1
    assert out["num_cat"].iloc[1] == 10

    # Non-finite min_child_weight must raise ValueError
    for bad_mcw in (float("inf"), float("-inf"), float("nan")):
        with pytest.raises(ValueError, match="min_child_weight"):
            TreeBuilder(
                CrtEngine(),
                target_type=TargetType.BINARY,
                target_class=1,
                class_labels=("bad", "good"),
                min_child_weight=bad_mcw,
            )


# ---------------------------------------------------------------------------
# AUD-18: predict_leaf_assignment rejects +/-inf
# ---------------------------------------------------------------------------


def test_aud18_predict_leaf_assignment_rejects_inf() -> None:
    """predict_leaf_assignment rejects +inf and -inf for threshold and bin_edges splits."""
    rng = np.random.default_rng(18)
    n = 120
    x = rng.normal(size=n)
    y = pd.Series((x > 0.0).astype(int))
    X = pd.DataFrame({"x": x})
    spec = {"x": PredictorType.CONTINUOUS}

    # Threshold split (C&RT)
    m_crt = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("bad", "good"),
        max_depth=1,
        min_child_size=20,
    ).build(X, y, spec)
    assert len(m_crt.nodes) > 1

    # Bin-edges split (CHAID continuous)
    m_chaid = TreeBuilder(
        ChaidEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("bad", "good"),
        max_depth=1,
        min_child_size=20,
    ).build(X, y, spec)
    assert len(m_chaid.nodes) > 1

    for model in (m_crt, m_chaid):
        for bad_val in (float("inf"), float("-inf")):
            X_bad = pd.DataFrame({"x": [0.1, bad_val, -0.2]})
            for policy in ("error", "majority", "exclude"):
                with pytest.raises(ValueError, match="non-finite"):
                    predict_leaf_assignment(model, X_bad, unseen_policy=policy)


# ---------------------------------------------------------------------------
# AUD-19 (part 1): psi_index rejects NaN / +/-inf / negative values
# ---------------------------------------------------------------------------


def test_aud19_psi_index_rejects_negative_and_non_finite() -> None:
    """psi_index raises ValueError on NaN, +/-inf, or negative values."""
    valid = np.array([0.4, 0.6], dtype=float)
    invalid_cases = [
        np.array([-0.1, 1.1], dtype=float),
        np.array([np.nan, 0.5], dtype=float),
        np.array([np.inf, 0.5], dtype=float),
        np.array([-np.inf, 0.5], dtype=float),
    ]
    for bad in invalid_cases:
        with pytest.raises(ValueError):
            psi_index(bad, valid)
        with pytest.raises(ValueError):
            psi_index(valid, bad)


# ---------------------------------------------------------------------------
# AUD-20: CV auto-pruning evaluates final root candidate (beta_max = +inf)
# ---------------------------------------------------------------------------


def test_aud20_cv_auto_prune_root_candidate_uses_collapsed_root(tmp_path) -> None:
    """In CV grow_and_prune, final candidate (n_leaves=1) evaluates each fold's root node."""
    rng = np.random.default_rng(2026)
    n = 180
    # Clear signal on x1 so every fold grows a multi-leaf tree with large g(root)
    x1 = np.r_[rng.normal(-2.0, 0.6, n // 2), rng.normal(2.0, 0.6, n // 2)]
    x2 = rng.normal(0.0, 1.0, n)
    y = np.r_[np.zeros(n // 2, dtype=int), np.ones(n // 2, dtype=int)]
    # Make fold 0 have an even stronger signal than the full sample by adding noise to tail
    flip = rng.uniform(size=n) < 0.08
    y = np.where(flip, 1 - y, y)
    df = pd.DataFrame({"x1": x1, "x2": x2, "y": y})
    csv_path = tmp_path / "aud20_cv.csv"
    df.to_csv(csv_path, index=False)

    sess = Session()
    sess.load_dataset(str(csv_path))
    sess.fix_spec(
        target="y",
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.CONTINUOUS},
        target_class=1,
        class_labels={1: "bad", 0: "good"},
    )
    sess.partition(scheme="cv", k=3, seed=42)
    sess.grow_and_prune(
        CrtEngine(),
        target_type=TargetType.BINARY,
        max_depth=4,
        min_child_size=15,
        se_multiplier=1.0,
    )

    report = sess._auto_prune_report
    assert report is not None
    root_step = report["steps"][-1]
    assert root_step["n_leaves"] == 1

    # On a balanced binary dataset, a collapsed 1-leaf root predicts the majority class
    # on each fold's validation set (error rate ~ 0.45-0.55), whereas an uncollapsed
    # split on x1 has error rate ~ 0.08. Verify root_step.val_risk reflects the
    # collapsed root tree (>> 0.30), not an uncollapsed fold tree!
    assert float(root_step["val_risk"]) > 0.35


# ===========================================================================
# Block B (DEC-91B): Security, Sanitization, Packaging & Dead-Code Cleanup
# ===========================================================================


def test_aud01_csv_formula_sanitization_headers_categorical_and_edge_cases() -> None:
    """AUD-01: sanitize headers, CategoricalDtype columns, leading whitespace, and +123/+inf/-inf."""
    from treegov.core.scoring import _sanitize_csv_chunk, _sanitize_csv_formula_cell

    # Must neutralize non-negative-finite formula triggers and leading whitespace
    for dangerous in ("+123", "+inf", "-inf", "-1e500", " =1+1", "\n+1+1", "\t=SUM(A1)", " @SUM(1,2)"):
        sanitized = _sanitize_csv_formula_cell(dangerous)
        assert sanitized == f"'{dangerous}", f"Expected quote prefix for {dangerous!r}, got {sanitized!r}"

    # Must preserve genuine finite pure negative numbers and benign text
    for safe_val in ("-12.5", "-42", "-1.5e-3", "hello", "  hello", ""):
        assert _sanitize_csv_formula_cell(safe_val) == safe_val

    df = pd.DataFrame(
        {
            "=HACK": pd.Categorical(["=CMD", "+123", "-12.5", "ok", " =1+1"]),
            " +hdr": ["+inf", "-inf", "-0.5", "plain", None],
            "num": [1, 2, 3, 4, 5],
        }
    )
    out = _sanitize_csv_chunk(df)
    assert list(out.columns) == ["'=HACK", "' +hdr", "num"]
    assert list(out["'=HACK"]) == ["'=CMD", "'+123", "-12.5", "ok", "' =1+1"]
    assert list(out["' +hdr"])[:4] == ["'+inf", "'-inf", "-0.5", "plain"]
    assert pd.isna(out["' +hdr"].iloc[4])


def test_aud02_sql_control_chars_and_xml_roundtrip() -> None:
    """AUD-02: SQL rejects NUL and sanitizes control chars; XML strips XML 1.0 illegal chars."""
    import xml.etree.ElementTree as ET

    from treegov.core.exporters import _sql_ident, _sql_string, export_model_xml

    with pytest.raises(ValueError, match="NUL"):
        _sql_ident("bad\x00col")
    with pytest.raises(ValueError, match="NUL"):
        _sql_string("bad\x00val")

    ident = _sql_ident("col\r\nname\t1\x0b")
    assert "\r" not in ident and "\n" not in ident and "\t" not in ident and "\x0b" not in ident
    assert ident == '"col  name 1 "'

    lit = _sql_string("val\r\n'x'\t\x0b")
    assert "\r" not in lit and "\n" not in lit and "\t" not in lit and "\x0b" not in lit
    assert lit == "'val  ''x''  '"

    X = pd.DataFrame({"x\x0b1": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]})
    y = pd.Series([0, 0, 0, 1, 1, 1])
    model = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("bad\x0b", "good\x07"),
        max_depth=1,
        min_child_size=2,
        pd_floor=None,
        apply_jeffreys=False,
    ).build(X, y, {"x\x0b1": PredictorType.CONTINUOUS})

    xml_str = export_model_xml(
        model,
        governance_context={"analyst\x0b": "alice\x00\x0b\x0c"},
    )
    parsed = ET.fromstring(xml_str)
    assert parsed.tag == "TreeGovModel"
    assert "\x0b" not in xml_str and "\x00" not in xml_str and "\x07" not in xml_str


def test_aud03_leading_whitespace_formula_and_tsv_escaping() -> None:
    """AUD-03: leading whitespace before formula neutralized; TSV escapes internal tabs/newlines."""
    from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem

    from treegov.core._session_univariate import _sanitize_csv_text
    from treegov.gui.clipboard_utils import format_table_to_tsv, sanitize_spreadsheet_cell

    for fn in (_sanitize_csv_text, sanitize_spreadsheet_cell):
        assert fn(" =1+1") == "' =1+1"
        assert fn("\n+2+2") == "'\n+2+2"
        assert fn("+inf") == "'+inf"
        assert fn("-inf") == "'-inf"
        assert fn("-12.5") == "-12.5"

    app = QApplication.instance() or QApplication([])
    assert app is not None
    table = QTableWidget(2, 2)
    table.setHorizontalHeaderLabels(["Col\tOne", " =Hdr\nTwo"])
    table.setItem(0, 0, QTableWidgetItem("a\tb\nc"))
    table.setItem(0, 1, QTableWidgetItem(" =1+1\tbad\r\nline"))
    table.setItem(1, 0, QTableWidgetItem("-12.5"))
    table.setItem(1, 1, QTableWidgetItem("normal"))

    tsv = format_table_to_tsv(table)
    lines = tsv.split("\n")
    assert len(lines) == 3  # 1 header + 2 data rows; no embedded newline broke row count
    for line in lines:
        assert len(line.split("\t")) == 2  # exactly 2 columns per row
    assert lines[0] == "Col One\t' =Hdr Two"
    assert lines[1] == "a b c\t' =1+1 bad line"
    assert lines[2] == "-12.5\tnormal"


def test_aud04_defensive_size_caps_tgproj_xlsx_and_csvgz(tmp_path, monkeypatch) -> None:
    """AUD-04: enforce size guards on .tgproj, .xlsx zip payload, and .csv.gz decompressed stream."""
    import gzip

    from treegov.core import _io_tabular, project_io

    # 1. Oversized .tgproj guard
    tgproj = tmp_path / "oversized.tgproj"
    tgproj.write_text('{"schema_version": "2.0", "padding": "' + "x" * 100 + '"}', encoding="utf-8")
    monkeypatch.setattr(project_io, "MAX_TGPROJ_BYTES", 32)
    with pytest.raises(ValueError, match="maximum allowed size"):
        project_io.load_project(tgproj)

    # 2. Oversized .xlsx decompressed zip guard
    xlsx_path = tmp_path / "sample.xlsx"
    pd.DataFrame({"a": range(50), "b": range(50)}).to_excel(xlsx_path, index=False, engine="openpyxl")
    monkeypatch.setattr(_io_tabular, "MAX_DECOMPRESSED_BYTES", 64)
    with pytest.raises(ValueError, match="maximum allowed limit"):
        _io_tabular.read_tabular_file(xlsx_path)

    # 3. Oversized .csv.gz decompressed stream guard (both read and chunked iter)
    gz_path = tmp_path / "bomb.csv.gz"
    payload = ("col1,col2\n" + "1234567890,abcdefghij\n" * 50).encode("utf-8")
    with gzip.open(gz_path, "wb") as fh:
        fh.write(payload)
    monkeypatch.setattr(_io_tabular, "MAX_DECOMPRESSED_BYTES", 128)
    with pytest.raises(ValueError, match="maximum allowed limit"):
        _io_tabular.read_tabular_file(gz_path)
    with pytest.raises(ValueError, match="maximum allowed limit"):
        list(_io_tabular.iter_tabular_chunks(gz_path, chunksize=10))


def test_aud05_aud08_packaging_dependencies() -> None:
    """AUD-05 & AUD-08: pyproject.toml pins setuptools>=84.1.0 and explicit pydantic>=2.0 in mcp."""
    import tomllib
    from pathlib import Path

    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    with pyproject.open("rb") as fh:
        data = tomllib.load(fh)

    build_reqs = data["build-system"]["requires"]
    assert "setuptools>=84.1.0" in build_reqs
    mcp_reqs = data["project"]["optional-dependencies"]["mcp"]
    assert "pydantic>=2.0" in mcp_reqs
    assert any(req.startswith("mcp>=") for req in mcp_reqs)
