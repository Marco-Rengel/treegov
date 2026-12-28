"""Comprehensive unit tests for Phase 9.2A (DEC-56, DEC-57, DEC-58) — Backend & MCP.

Covers:
  - DEC-56: treegov.core._session_univariate multi-scheme univariate engine
    (holdout / cv leak-free / none in-sample), continuous + ordinal + nominal
    split_summary (zero bin_N), monotonicity_flag oracles, governance/weights/
    population/CHAID intervals propagation, and atomic catalog invalidation.
  - DEC-57: Session.create_univariate_child_session fingerprint parity, parent
    immutability, and full analytical parity (summary/gains/rules/cases/OOT).
  - DEC-58: Session.export_univariate_features + export_univariate_sql zero
    data leakage, CSV/Parquet/SQLite exact parity across unseen_policy, safe
    logit_pd boundary handling, zero WOE/IV, formula-injection neutralization,
    atomic anti-overwrite writes, and MCP tool #33 security confinement.
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from treegov.core import _session_modeling, _session_univariate
from treegov.core.chaid_engine import ChaidEngine
from treegov.core.crt_engine import CrtEngine
from treegov.core.quest_engine import QuestEngine
from treegov.core.session_state import FlowState, Session
from treegov.core.tree_builder import TreeModel, TreeNode
from treegov.core.types import PredictorType, SplitConfig, TargetType
from treegov.mcp import server
from treegov.mcp.dto import _jsonable
from treegov.mcp.tools import TOOLS, validate_registry_sync


def _quiet_logger() -> logging.Logger:
    log = logging.getLogger("test_phase9_2")
    log.handlers.clear()
    log.addHandler(logging.NullHandler())
    log.propagate = False
    return log


def _write_csv(df: pd.DataFrame, path: Path) -> str:
    df.to_csv(path, index=False, lineterminator="\n")
    return str(path)


def _make_credit_dataset(n: int = 320, seed: int = 101) -> pd.DataFrame:
    """Synthetic credit dataset with monotonic inc/dec, non-monotonic, ordinal, nominal, noise."""
    rng = np.random.default_rng(seed)
    x_inc = rng.uniform(0.0, 100.0, size=n)
    x_dec = rng.uniform(0.0, 100.0, size=n)
    x_u = rng.uniform(-50.0, 50.0, size=n)
    x_noise = rng.normal(0.0, 1.0, size=n)
    ord_tier = rng.choice(["1_Low", "2_Mid", "3_High"], size=n, p=[0.35, 0.35, 0.30])
    nom_seg = rng.choice(["Prime", "NearPrime", "Subprime"], size=n, p=[0.4, 0.3, 0.3])

    # Strong deterministic probability surface so each feature has clear signal
    logit = (
        -2.0
        + 0.045 * x_inc
        - 0.035 * x_dec
        + np.where(nom_seg == "Subprime", 1.8, np.where(nom_seg == "NearPrime", 0.4, -1.2))
        + np.where(ord_tier == "3_High", 1.2, np.where(ord_tier == "2_Mid", 0.0, -1.2))
    )
    prob = 1.0 / (1.0 + np.exp(-logit))
    y = (rng.uniform(0.0, 1.0, size=n) < prob).astype(int)

    # Inject a few NaN values to verify TrainOnlyImputer & SQL COALESCE parity
    x_inc_na = x_inc.copy()
    x_inc_na[::25] = np.nan
    nom_na = nom_seg.astype(object)
    nom_na[3::30] = None

    return pd.DataFrame(
        {
            "cust_id": [f"C{i:05d}" for i in range(n)],
            "x_inc": x_inc_na,
            "x_dec": x_dec,
            "x_u": x_u,
            "x_noise": x_noise,
            "ord_tier": ord_tier,
            "nom_seg": nom_na,
            "weight": rng.uniform(0.5, 2.5, size=n),
            "pop_status": np.where(np.arange(n) % 20 == 0, "EXCLUDED", "OK"),
            "y": y,
        }
    )


def _train_base_session(
    tmp_path: Path,
    df: pd.DataFrame,
    *,
    engine: object = "CRT",
    scheme: str = "holdout",
    k: int = 4,
    predictors: list[str] | None = None,
    spec: dict[str, PredictorType] | None = None,
    apply_jeffreys: bool = True,
    pd_floor: float | None = 0.0005,
    weight_col: str | None = None,
    population_col: str | None = None,
    population_ok_values: tuple[str, ...] | None = None,
    intervals: dict[str, list[float]] | None = None,
    engine_params: dict[str, object] | None = None,
    min_child_size: int = 12,
    max_depth: int = 3,
    evaluate: bool = False,
) -> Session:
    csv_path = _write_csv(df, tmp_path / "dev.csv")
    s = Session(logger=_quiet_logger())
    s.load_dataset(csv_path)
    s.fix_spec(
        target="y",
        spec=spec,
        predictors=predictors if spec is None else None,
        target_class=1,
        class_labels={0: "Good", 1: "Bad"},
        weight_col=weight_col,
        population_col=population_col,
        population_ok_values=population_ok_values,
        intervals=intervals,
    )
    if scheme == "holdout":
        s.partition(train_frac=0.7, seed=42, scheme="holdout")
    elif scheme == "cv":
        s.partition(seed=42, scheme="cv", k=k)
    else:
        s.partition(seed=42, scheme="none")

    s.train(
        engine,
        max_depth=max_depth,
        min_child_size=min_child_size,
        pd_floor=pd_floor,
        apply_jeffreys=apply_jeffreys,
        engine_params=engine_params,
    )
    if evaluate and scheme != "none":
        s.evaluate_oos()
    return s


@pytest.fixture
def mcp_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("TREEGOV_MCP_ROOT", str(tmp_path))
    server._session = None
    yield tmp_path
    server._session = None


# ---------------------------------------------------------------------------
# DEC-56: Multi-scheme univariate engine, split summaries, monotonicity, cache
# ---------------------------------------------------------------------------


def test_dec56_three_validation_schemes_and_determinism(tmp_path: Path) -> None:
    df = _make_credit_dataset(n=300, seed=11)
    spec = {
        "x_inc": PredictorType.CONTINUOUS,
        "x_dec": PredictorType.CONTINUOUS,
        "ord_tier": PredictorType.ORDINAL,
        "nom_seg": PredictorType.NOMINAL,
    }

    # 1. Holdout
    s_ho = _train_base_session(tmp_path, df, spec=spec, scheme="holdout")
    rows_1 = s_ho.get_univariate_trees(max_depth=2)
    rows_2 = s_ho.get_univariate_trees(max_depth=2)
    assert rows_1 == rows_2
    assert json.dumps(rows_1, allow_nan=False)
    assert len(rows_1) == 4
    assert set(s_ho.univariate_models.keys()) == set(spec.keys())
    for row in rows_1:
        assert row["eval_basis"] == "oos"
        assert row["is_unvalidated"] is False
        assert row["validation_warning"] is None
        assert row["gini_std"] is None
        assert row["ks_std"] is None
        assert row["governance_mode"] == "BANKING"
        assert row["params_fingerprint"] == s_ho.get_univariate_model(row["predictor"]).params_fingerprint
        assert "bin_" not in row["split_summary"]
        assert "woe" not in row and "iv" not in row

    # Backward-compatible delegation via _session_modeling
    via_legacy = _session_modeling.get_univariate_trees(s_ho, max_depth=2)
    assert via_legacy == rows_1

    # 2. K-Fold CV (MAY-02 resolved, leak-free per-fold TrainOnlyImputer)
    s_cv = _train_base_session(tmp_path, df, spec=spec, scheme="cv", k=4)
    rows_cv = s_cv.get_univariate_trees(max_depth=2)
    assert json.dumps(rows_cv, allow_nan=False)
    assert len(rows_cv) == 4
    assert set(s_cv.univariate_models.keys()) == set(spec.keys())
    for row in rows_cv:
        assert row["eval_basis"] == "cv_kfold"
        assert row["is_unvalidated"] is False
        assert row["validation_warning"] is None
        assert row["gini_std"] is not None and row["gini_std"] >= 0.0
        assert row["ks_std"] is not None and row["ks_std"] >= 0.0
        assert row["auc"] is not None and 0.0 <= row["auc"] <= 1.0
        # Canonical full-train model persisted and inspectable
        uni_m = s_cv.get_univariate_model(row["predictor"])
        assert uni_m.nodes[0].n == len(df)

    # 3. None (100% Training, explicit UNVALIDATED — In-Sample warning)
    s_none = _train_base_session(tmp_path, df, spec=spec, scheme="none")
    rows_none = s_none.get_univariate_trees(max_depth=2)
    assert json.dumps(rows_none, allow_nan=False)
    for row in rows_none:
        assert row["eval_basis"] == "in_sample"
        assert row["is_unvalidated"] is True
        assert row["validation_warning"] == "UNVALIDATED — In-Sample"
        assert row["gini_std"] is None
        assert row["ks_std"] is None


def test_dec56_cv_zero_leakage_per_fold_imputation(tmp_path: Path) -> None:
    """Prove per-fold TrainOnlyImputer isolates validation-fold NaNs/values in CV."""
    rng = np.random.default_rng(77)
    n = 160
    x = rng.uniform(0.0, 10.0, size=n)
    y = (x > 5.0).astype(int)
    # Place NaNs on specific rows so imputation mean depends strictly on fold training rows
    x_with_na = x.copy()
    x_with_na[::10] = np.nan
    df = pd.DataFrame({"x": x_with_na, "y": y})

    s_cv = _train_base_session(
        tmp_path, df, spec={"x": PredictorType.CONTINUOUS}, scheme="cv", k=4
    )
    rows = s_cv.get_univariate_trees(max_depth=2)
    assert len(rows) == 1
    assert rows[0]["eval_basis"] == "cv_kfold"
    assert rows[0]["gini"] > 0.5
    assert rows[0]["n_leaves"] >= 2


def test_dec56_engines_chaid_quest_crt_continuous_and_categorical_summaries(
    tmp_path: Path,
) -> None:
    df = _make_credit_dataset(n=360, seed=21)
    spec = {
        "x_inc": PredictorType.CONTINUOUS,
        "ord_tier": PredictorType.ORDINAL,
        "nom_seg": PredictorType.NOMINAL,
    }
    for eng in ("CRT", "QUEST", "CHAID", "CHAID_EXHAUSTIVE"):
        intervals = {"x_inc": [25.0, 50.0, 75.0]} if eng.startswith("CHAID") else None
        s = _train_base_session(
            tmp_path,
            df,
            engine=eng,
            spec=spec,
            intervals=intervals,
            min_child_size=15,
        )
        rows = s.get_univariate_trees(max_depth=2)
        by_pred = {r["predictor"]: r for r in rows}

        # Continuous summary uses readable numeric intervals, NEVER bin_N
        cont = by_pred["x_inc"]
        assert cont["predictor_type"] == "CONTINUOUS"
        assert cont["status"] == "ok"
        assert cont["n_leaves"] >= 2
        assert len(cont["cut_points"]) >= 1
        assert "bin_" not in cont["split_summary"]
        assert "<=" in cont["split_summary"] and ">" in cont["split_summary"]

        # Nominal summary uses real category names and NOT_APPLICABLE monotonicity
        nom = by_pred["nom_seg"]
        assert nom["predictor_type"] == "NOMINAL"
        assert nom["monotonicity_flag"] == "NOT_APPLICABLE"
        if nom["n_leaves"] >= 2:
            assert "bin_" not in nom["split_summary"]
            assert any(lbl in nom["split_summary"] for lbl in ("Prime", "Subprime", "NearPrime"))
            assert nom["cut_points"] == []


def test_dec56_monotonicity_flag_oracles_and_multiclass(tmp_path: Path) -> None:
    rng = np.random.default_rng(55)
    n = 360
    x = rng.uniform(0.0, 100.0, size=n)
    # Monotonic increasing, monotonic decreasing, U-shaped non-monotonic, and constant noise
    y_inc = (x > 50.0).astype(int)
    # Introduce small noise to make multi-leaf splits cleanly ordered
    p_inc = np.clip(x / 100.0, 0.05, 0.95)
    p_dec = np.clip(1.0 - x / 100.0, 0.05, 0.95)
    p_u = np.where((x < 30.0) | (x > 70.0), 0.85, 0.10)

    df_inc = pd.DataFrame(
        {
            "x_m": x,
            "x_const": np.ones(n),
            "nom": rng.choice(["A", "B", "C"], size=n),
            "y": (rng.uniform(0.0, 1.0, size=n) < p_inc).astype(int),
        }
    )
    s_inc = _train_base_session(
        tmp_path,
        df_inc,
        spec={
            "x_m": PredictorType.CONTINUOUS,
            "x_const": PredictorType.CONTINUOUS,
            "nom": PredictorType.NOMINAL,
        },
        min_child_size=20,
    )
    r_inc = {r["predictor"]: r for r in s_inc.get_univariate_trees(max_depth=2)}
    assert r_inc["x_m"]["monotonicity_flag"] == "MONOTONIC_INC"
    assert r_inc["x_const"]["status"] == "no_split"
    assert r_inc["x_const"]["n_leaves"] == 1
    assert r_inc["x_const"]["monotonicity_flag"] == "SINGLE_LEAF"
    assert r_inc["x_const"]["split_summary"] == "No split (1 leaf)"
    assert r_inc["nom"]["monotonicity_flag"] in ("NOT_APPLICABLE", "SINGLE_LEAF")

    df_dec = pd.DataFrame(
        {
            "x_m": x,
            "y": (rng.uniform(0.0, 1.0, size=n) < p_dec).astype(int),
        }
    )
    s_dec = _train_base_session(
        tmp_path, df_dec, spec={"x_m": PredictorType.CONTINUOUS}, min_child_size=20
    )
    assert s_dec.get_univariate_trees(max_depth=2)[0]["monotonicity_flag"] == "MONOTONIC_DEC"

    df_u = pd.DataFrame(
        {
            "x_u": x,
            "y": (rng.uniform(0.0, 1.0, size=n) < p_u).astype(int),
        }
    )
    s_u = _train_base_session(
        tmp_path, df_u, spec={"x_u": PredictorType.CONTINUOUS}, min_child_size=20
    )
    assert s_u.get_univariate_trees(max_depth=2)[0]["monotonicity_flag"] == "NON_MONOTONIC"

    # Direct oracle check for FLAT (two leaves with equal pd_final[0])
    leaf_a = TreeNode(
        node_id=1, depth=1, parent_id=0, n=50, n_events=(10, 40),
        pd_jeffreys=(0.2, 0.8), pd_final=(0.2, 0.8),
        class_labels=("Bad", "Good"), is_leaf=True, split=None,
        child_ids=(), leaf_reason="max_depth",
    )
    leaf_b = TreeNode(
        node_id=2, depth=1, parent_id=0, n=50, n_events=(10, 40),
        pd_jeffreys=(0.2, 0.8), pd_final=(0.2, 0.8),
        class_labels=("Bad", "Good"), is_leaf=True, split=None,
        child_ids=(), leaf_reason="max_depth",
    )
    root = TreeNode(
        node_id=0, depth=0, parent_id=None, n=100, n_events=(20, 80),
        pd_jeffreys=(0.2, 0.8), pd_final=(0.2, 0.8),
        class_labels=("Bad", "Good"), is_leaf=False,
        split=SplitConfig(
            predictor="x",
            threshold=5.0,
            statistic=0.1,
            statistic_name="gini_gain",
            p_value=None,
            df=(),
            parent_n=100,
            child_ns=(50, 50),
            method="CRT",
            impurity_gain=0.1,
        ),
        child_ids=(1, 2), leaf_reason=None,
    )
    flat_model = TreeModel(
        root_id=0, nodes=(root, leaf_a, leaf_b), method="CRT",
        params_fingerprint="0" * 16, class_labels=("Bad", "Good"),
        target_class=1, target_class_index=0,
    )
    assert (
        _session_univariate._compute_monotonicity_flag(
            flat_model, PredictorType.CONTINUOUS, [leaf_a, leaf_b]
        )
        == "FLAT"
    )

    # Multiclass (K=3) -> NOT_APPLICABLE
    df_mc = pd.DataFrame(
        {
            "x": x,
            "y": np.where(x < 33, "Low", np.where(x < 66, "Mid", "High")),
        }
    )
    csv_mc = _write_csv(df_mc, tmp_path / "mc.csv")
    s_mc = Session(logger=_quiet_logger())
    s_mc.load_dataset(csv_mc)
    s_mc.fix_spec(
        "y",
        spec={"x": PredictorType.CONTINUOUS},
        target_class="High",
        class_labels={"Low": "Low", "Mid": "Mid", "High": "High"},
    )
    s_mc.partition(0.7, 42)
    s_mc.train("CRT", target_type=TargetType.CATEGORICAL, min_child_size=15)
    mc_rows = s_mc.get_univariate_trees(max_depth=2)
    assert mc_rows[0]["monotonicity_flag"] == "NOT_APPLICABLE"
    with pytest.raises(ValueError, match="binary"):
        s_mc.export_univariate_features(
            str(tmp_path / "mc_bad.csv"), include_logit_pd=True
        )


def test_dec56_governance_weights_population_and_catalog_invalidation(
    tmp_path: Path,
) -> None:
    df = _make_credit_dataset(n=300, seed=31)
    spec = {"x_inc": PredictorType.CONTINUOUS, "nom_seg": PredictorType.NOMINAL}

    # BANKING with weight_col & population_col
    s_bank = _train_base_session(
        tmp_path,
        df,
        spec=spec,
        apply_jeffreys=True,
        pd_floor=0.001,
        weight_col="weight",
        population_col="pop_status",
        population_ok_values=("OK",),
    )
    rows_bank = s_bank.get_univariate_trees(max_depth=2)
    assert rows_bank[0]["governance_mode"] == "BANKING"
    uni_bank = s_bank.get_univariate_model("x_inc")
    for nd in uni_bank.nodes:
        if nd.is_leaf:
            assert nd.pd_final[0] >= 0.001 - 1e-12

    # Read-only MappingProxyType protection
    with pytest.raises(TypeError):
        s_bank.univariate_models["hack"] = uni_bank  # type: ignore[index]

    # RESEARCH mode produces raw unfloored PDs and distinct governance_mode/fingerprint
    s_res = _train_base_session(
        tmp_path,
        df,
        spec=spec,
        apply_jeffreys=False,
        pd_floor=None,
        weight_col="weight",
        population_col="pop_status",
        population_ok_values=("OK",),
    )
    rows_res = s_res.get_univariate_trees(max_depth=2)
    assert rows_res[0]["governance_mode"] == "RESEARCH"
    assert rows_res[0]["params_fingerprint"] != rows_bank[0]["params_fingerprint"]

    # CUSTOM mode
    s_cust = _train_base_session(
        tmp_path, df, spec=spec, apply_jeffreys=True, pd_floor=0.0002
    )
    rows_cust = s_cust.get_univariate_trees(max_depth=2)
    assert rows_cust[0]["governance_mode"] == "CUSTOM"

    # Catalog invalidation across reset_to_data_loaded -> fix_spec -> partition -> train
    assert len(s_bank.univariate_models) == 2
    s_bank.reset_to_data_loaded()
    assert len(s_bank.univariate_models) == 0
    with pytest.raises(KeyError):
        s_bank.get_univariate_model("x_inc")

    s_bank.fix_spec(
        target="y", spec=spec, target_class=1, class_labels={0: "Good", 1: "Bad"}
    )
    assert len(s_bank.univariate_models) == 0
    s_bank.partition(0.7, 99)
    assert len(s_bank.univariate_models) == 0
    s_bank.train("CRT", max_depth=3, min_child_size=12)
    assert len(s_bank.univariate_models) == 0


# ---------------------------------------------------------------------------
# DEC-57: Standalone univariate child Session factory
# ---------------------------------------------------------------------------


def test_dec57_create_univariate_child_session_immutability_and_parity(
    tmp_path: Path,
) -> None:
    df_dev = _make_credit_dataset(n=280, seed=41)
    df_oot = _make_credit_dataset(n=100, seed=42)
    spec = {
        "x_inc": PredictorType.CONTINUOUS,
        "nom_seg": PredictorType.NOMINAL,
    }
    s_parent = _train_base_session(
        tmp_path,
        df_dev,
        engine="CHAID",
        spec=spec,
        intervals={"x_inc": [20.0, 50.0, 80.0]},
        weight_col="weight",
        population_col="pop_status",
        population_ok_values=("OK",),
        evaluate=True,
    )
    oot_cols = ["x_inc", "nom_seg", "weight", "pop_status", "y"]
    oot_csv = _write_csv(df_oot[oot_cols], tmp_path / "oot.csv")
    s_parent.load_oot(oot_csv)
    s_parent.evaluate_oot()

    uni_rows = s_parent.get_univariate_trees(max_depth=2)
    parent_state_before = s_parent.state
    parent_fp_before = s_parent.active_tree.params_fingerprint
    parent_catalog_keys = set(s_parent.univariate_models.keys())

    child = s_parent.create_univariate_child_session("x_inc")

    # Parent 100% immutable
    assert s_parent.state == parent_state_before
    assert s_parent.active_tree.params_fingerprint == parent_fp_before
    assert set(s_parent.univariate_models.keys()) == parent_catalog_keys

    # Bit-exact fingerprint parity with catalog model
    expected_fp = s_parent.get_univariate_model("x_inc").params_fingerprint
    assert child.active_tree is not None
    assert child.active_tree.params_fingerprint == expected_fp
    assert dict(child.state.spec) == {"x_inc": PredictorType.CONTINUOUS}

    # Child supports full MRM inspection natively (Summary, Gains, Rules, Node Cases, OOT)
    assert child.state.state == FlowState.OOT_EVALUATED
    summary = child.get_summary()
    assert summary is not None
    assert summary["model"]["fingerprint"] == expected_fp
    gains = child.get_gains_table(partition="oos", hold_training_order=True)
    assert gains is not None and len(gains["rows"]) >= 1
    rules_sql = child.get_rules(format="sql")
    assert rules_sql is not None and "CASE" in rules_sql
    rules_dec = child.get_rules(format="decision")
    assert rules_dec is not None and "Rule" in rules_dec
    cases = child.get_node_cases(0, partition="train", n_rows=10)
    assert cases["n_total"] > 0 and len(cases["rows"]) > 0

    # Child also works cleanly under CV and scheme="none"
    s_none = _train_base_session(tmp_path, df_dev, spec=spec, scheme="none")
    s_none.get_univariate_trees(max_depth=2)
    child_none = s_none.create_univariate_child_session("nom_seg")
    assert child_none.state.validation_scheme == "none"
    assert (
        child_none.active_tree.params_fingerprint
        == s_none.get_univariate_model("nom_seg").params_fingerprint
    )
    assert len(uni_rows) == 2


# ---------------------------------------------------------------------------
# DEC-58: Zero-leakage feature export (CSV/Parquet) + ANSI SQLite parity
# ---------------------------------------------------------------------------


def test_dec58_zero_data_leakage_train_to_test_and_oot(tmp_path: Path) -> None:
    """Adversarially mutating Testing/OOT values must not alter Training fit or outputs."""
    df_base = _make_credit_dataset(n=260, seed=61)
    spec = {"x_inc": PredictorType.CONTINUOUS, "nom_seg": PredictorType.NOMINAL}

    s1 = _train_base_session(tmp_path / "run1" if False else tmp_path, df_base, spec=spec)
    test_idx = list(s1.state.test_idx)
    out1 = tmp_path / "train_clean.csv"
    res1 = s1.export_univariate_features(
        str(out1),
        predictors=["x_inc", "nom_seg"],
        max_depth=2,
        include_pd=True,
        include_node=True,
        include_bin=True,
        include_logit_pd=True,
        row_scope="train",
    )

    # Adversarially corrupt Testing feature values (NOT target, so stratified_split is identical)
    df_adv = df_base.copy()
    df_adv.loc[test_idx, "x_inc"] = 999999.0
    df_adv.loc[test_idx, "nom_seg"] = "ADVERSARIAL_CAT"

    dir2 = tmp_path / "adv"
    dir2.mkdir()
    s2 = _train_base_session(dir2, df_adv, spec=spec)
    assert s2.state.train_idx == s1.state.train_idx
    assert s2.state.test_idx == s1.state.test_idx

    out2 = dir2 / "train_adv.csv"
    res2 = s2.export_univariate_features(
        str(out2),
        predictors=["x_inc", "nom_seg"],
        max_depth=2,
        include_pd=True,
        include_node=True,
        include_bin=True,
        include_logit_pd=True,
        row_scope="training",  # alias accepted
    )

    # Identical fingerprints, imputation specs, and bit-identical Training CSV output
    assert res1["univariate_fingerprints"] == res2["univariate_fingerprints"]
    assert s1._imputer.spec == s2._imputer.spec
    assert out1.read_bytes() == out2.read_bytes()


def test_dec58_csv_parquet_and_sqlite_exact_parity(tmp_path: Path) -> None:
    """Verify exact numerical/node/bin/logit parity across CSV, Parquet, and SQLite."""
    df_dev = _make_credit_dataset(n=300, seed=71)
    df_oot = _make_credit_dataset(n=80, seed=72)
    # Inject unseen category + NaN in OOT to test exclude & majority policies end-to-end
    df_oot.loc[0, "nom_seg"] = "UNSEEN_SEGMENT"
    df_oot.loc[1, "nom_seg"] = None
    df_oot.loc[2, "x_inc"] = np.nan

    spec = {
        "x_inc": PredictorType.CONTINUOUS,
        "nom_seg": PredictorType.NOMINAL,
    }
    for eng in ("CRT", "CHAID"):
        sub = tmp_path / eng
        sub.mkdir()
        s = _train_base_session(sub, df_dev, engine=eng, spec=spec, min_child_size=15)
        oot_cols = ["x_inc", "nom_seg", "y"]
        oot_csv = _write_csv(df_oot[oot_cols], sub / "oot.csv")
        s.load_oot(oot_csv)

        for policy in ("exclude", "majority"):
            csv_out = sub / f"oot_{policy}.csv"
            pq_out = sub / f"oot_{policy}.parquet"
            sql_out = sub / f"oot_{policy}.sql"

            res_csv = s.export_univariate_features(
                str(csv_out),
                predictors=["x_inc", "nom_seg"],
                max_depth=2,
                include_pd=True,
                include_node=True,
                include_bin=True,
                include_logit_pd=True,
                include_target=True,
                row_scope="oot",
                unseen_policy=policy,
                sql_output_path=str(sql_out),
                table_name="scoring_table",
            )
            res_pq = s.export_univariate_features(
                str(pq_out),
                predictors=["x_inc", "nom_seg"],
                max_depth=2,
                include_pd=True,
                include_node=True,
                include_bin=True,
                include_logit_pd=True,
                include_target=True,
                row_scope="oot",
                unseen_policy=policy,
            )

            # Strict zero WOE / IV check
            all_keys = " ".join(res_csv["generated_columns"]).lower()
            assert "woe" not in all_keys and "iv" not in all_keys
            assert "BCBS CRE 32.4" in res_csv["prudential_notice"]
            assert "IFRS 9" in res_csv["prudential_notice"]

            # UTF-8 without BOM and LF line endings
            raw_csv_bytes = csv_out.read_bytes()
            raw_sql_bytes = sql_out.read_bytes()
            assert not raw_csv_bytes.startswith(b"\xef\xbb\xbf")
            assert not raw_sql_bytes.startswith(b"\xef\xbb\xbf")
            assert b"\r\n" not in raw_csv_bytes
            assert b"\r\n" not in raw_sql_bytes

            # Parquet metadata verification
            pq_table = pq.read_table(pq_out)
            meta = pq_table.schema.metadata
            assert meta[b"treegov_governance_mode"] == b"BANKING"
            assert meta[b"treegov_unseen_policy"] == policy.encode("utf-8")
            assert b"BCBS CRE 32.4" in meta[b"treegov_prudential_notice"]
            assert res_pq["n_rows"] == len(df_oot)

            # Execute unified ANSI SQL in SQLite over raw df_oot (with NaNs + UNSEEN_SEGMENT)
            sql_text = sql_out.read_text(encoding="utf-8")
            assert "-- Governance Mode: BANKING" in sql_text
            assert "-- Prudential vs. PIT Notice:" in sql_text

            conn = sqlite3.connect(":memory:")
            try:
                df_oot[oot_cols].to_sql("scoring_table", conn, index=False)
                df_sql = pd.read_sql_query(sql_text, conn)
            finally:
                conn.close()

            df_csv = pd.read_csv(csv_out)
            df_pq = pq_table.to_pandas()

            assert len(df_csv) == len(df_sql) == len(df_pq) == len(df_oot)
            for p in ("x_inc", "nom_seg"):
                for col in (f"pd_{p}", f"logit_pd_{p}"):
                    for a, b, c in zip(df_csv[col], df_pq[col], df_sql[col]):
                        if pd.isna(a):
                            assert pd.isna(b) and pd.isna(c)
                        else:
                            assert math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)
                            assert math.isclose(float(a), float(c), rel_tol=1e-12, abs_tol=1e-12)
                for col in (f"node_{p}", f"bin_{p}"):
                    for a, b, c in zip(df_csv[col], df_pq[col], df_sql[col]):
                        if pd.isna(a):
                            assert pd.isna(b) and pd.isna(c)
                        else:
                            if col.startswith("node_"):
                                assert int(a) == int(b) == int(c)
                            else:
                                assert str(a) == str(b) == str(c)

            if policy == "exclude":
                assert res_csv["n_excluded_by_predictor"]["nom_seg"] == 1
                assert pd.isna(df_csv.loc[0, "pd_nom_seg"])
            else:
                assert res_csv["n_excluded_by_predictor"]["nom_seg"] == 0
                assert pd.notna(df_csv.loc[0, "pd_nom_seg"])

        # unseen_policy="error" fails fast on unseen category and emits ELSE 1/0 in SQL
        with pytest.raises(ValueError):
            s.export_univariate_features(
                str(sub / "err.csv"),
                predictors=["nom_seg"],
                row_scope="oot",
                unseen_policy="error",
            )
        sql_err = s.export_univariate_sql(
            predictors=["nom_seg"], unseen_policy="error"
        )
        assert "ELSE 1/0" in sql_err

        # row_scope="all" with include_oot_in_all=True emits TRAIN, TEST, and OOT
        all_oot_csv = sub / "all_plus_oot.csv"
        res_all_oot = s.export_univariate_features(
            str(all_oot_csv),
            predictors=["x_inc", "nom_seg"],
            row_scope="all",
            include_oot_in_all=True,
            unseen_policy="exclude",
        )
        assert res_all_oot["n_rows"] == len(df_dev) + len(df_oot)
        df_all_oot = pd.read_csv(all_oot_csv)
        assert set(df_all_oot["partition_split"].unique()) == {"TRAIN", "TEST", "OOT"}


def test_dec58_logit_boundary_safety_formula_injection_and_scopes(
    tmp_path: Path,
) -> None:
    # Pure-leaf dataset in RESEARCH mode (pd=0.0 and pd=1.0 -> boundary logit)
    n = 120
    x = np.concatenate([np.linspace(0.0, 10.0, n // 2), np.linspace(90.0, 100.0, n // 2)])
    y = np.concatenate([np.zeros(n // 2, dtype=int), np.ones(n // 2, dtype=int)])
    evil_ids = [
        "=SUM(A1)" if i == 0 else (
            "+cmd" if i == 1 else (
                "-cmd" if i == 2 else (
                    "@evil" if i == 3 else (
                        "-1.25" if i == 4 else f"ID_{i}"
                    )
                )
            )
        )
        for i in range(n)
    ]
    df = pd.DataFrame({"cust_id": evil_ids, "x": x, "y": y})
    s = _train_base_session(
        tmp_path,
        df,
        spec={"x": PredictorType.CONTINUOUS},
        apply_jeffreys=False,
        pd_floor=None,
        min_child_size=10,
    )

    # 1. logit_eps=None -> NaN in CSV, NULL in SQL, zero +/-inf
    csv_undef = tmp_path / "undef.csv"
    sql_undef = tmp_path / "undef.sql"
    res_undef = s.export_univariate_features(
        str(csv_undef),
        include_pd=True,
        include_bin=True,
        include_logit_pd=True,
        include_id_cols=["cust_id"],
        row_scope="all",
        sql_output_path=str(sql_undef),
    )
    assert res_undef["n_logit_undefined_by_predictor"]["x"] == n
    assert json.dumps(res_undef, allow_nan=False)
    df_out = pd.read_csv(csv_undef, keep_default_na=True)
    assert set(df_out["partition_split"].unique()) == {"TRAIN", "TEST"}
    assert df_out["logit_pd_x"].isna().all()
    assert "THEN NULL" in sql_undef.read_text(encoding="utf-8")

    # Formula-injection neutralization check (preserving pure negative number -1.25)
    raw_lines = csv_undef.read_text(encoding="utf-8").splitlines()
    raw_cust = [line.split(",")[1] for line in raw_lines[1:]]
    assert "'=SUM(A1)" in raw_cust
    assert "'+cmd" in raw_cust
    assert "'-cmd" in raw_cust
    assert "'@evil" in raw_cust
    assert "-1.25" in raw_cust

    # 2. logit_eps=1e-4 -> finite clipped values, zero undefined, exact SQL parity
    csv_clip = tmp_path / "clip.csv"
    sql_clip = tmp_path / "clip.sql"
    res_clip = s.export_univariate_features(
        str(csv_clip),
        include_pd=True,
        include_bin=False,
        include_logit_pd=True,
        row_scope="testing",  # alias for oos
        logit_eps=1e-4,
        sql_output_path=str(sql_clip),
    )
    assert res_clip["row_scope"] == "oos"
    assert res_clip["n_logit_undefined_by_predictor"]["x"] == 0
    df_clip = pd.read_csv(csv_clip)
    assert np.all(np.isfinite(df_clip["logit_pd_x"].to_numpy()))
    expected_abs = abs(math.log(1e-4 / (1.0 - 1e-4)))
    assert np.allclose(np.abs(df_clip["logit_pd_x"].to_numpy()), expected_abs, rtol=1e-12)
    assert "-- logit_eps: 0.0001" in sql_clip.read_text(encoding="utf-8")

    # 3. Anti-overwrite default
    with pytest.raises(ValueError, match="overwrite=False"):
        s.export_univariate_features(str(csv_clip), overwrite=False)

    # 4. Mutually exclusive predictors + top_n, and top_n selection
    with pytest.raises(ValueError, match="not both"):
        s.export_univariate_features(
            str(tmp_path / "bad.csv"), predictors=["x"], top_n=1
        )
    res_top = s.export_univariate_features(
        str(tmp_path / "top1.csv"), top_n=1, rank_by="ks", row_scope="train"
    )
    assert res_top["predictors"] == ["x"]


# ---------------------------------------------------------------------------
# MCP Tool #33 & Enriched get_univariate_trees
# ---------------------------------------------------------------------------


def test_dec58_mcp_tool33_and_enriched_get_univariate_trees(mcp_dir: Path) -> None:
    registered = set(server.app._tool_manager._tools.keys())
    validate_registry_sync(registered)
    assert len(TOOLS) == 45
    assert len(registered) == 45
    assert "list_engines" in registered
    assert "grow_and_prune" in registered
    assert "export_univariate_features" in registered
    assert "run_univariate_study" in registered
    assert "get_univariate_bins_table" in registered
    assert "get_univariate_rules_bundle" in registered

    df = _make_credit_dataset(n=240, seed=81)
    csv_in = _write_csv(df, mcp_dir / "dev.csv")

    server.load_dataset(csv_in)
    server.fix_spec(
        target="y",
        target_class=1,
        class_labels={"0": "Good", "1": "Bad"},
        predictors=["x_inc", "x_dec", "nom_seg"],
    )
    server.partition(seed=42, scheme="cv", k=4)
    server.train(engine="CRT", max_depth=3, min_child_size=12, governance_mode="banking")

    # Enriched get_univariate_trees works on CV and supports predictors subset
    uni = server.get_univariate_trees(max_depth=2, predictors=["x_inc", "nom_seg"])
    assert json.dumps(uni, allow_nan=False)
    assert len(uni) == 2
    assert uni[0]["eval_basis"] == "cv_kfold"
    assert uni[0]["gini_std"] is not None

    # MCP tool #33: CSV + SQL export inside TREEGOV_MCP_ROOT
    res_mcp = server.export_univariate_features(
        output_path="features_top2.csv",
        top_n=2,
        rank_by="gini",
        include_pd=True,
        include_node=True,
        include_bin=True,
        include_logit_pd=True,
        row_scope="all",
        sql_output_path="features_top2.sql",
    )
    assert json.dumps(res_mcp, allow_nan=False)
    assert res_mcp["n_predictors"] == 2
    assert (mcp_dir / "features_top2.csv").is_file()
    assert (mcp_dir / "features_top2.sql").is_file()

    # Overwrite blocked by MCP security policy
    with pytest.raises(ValueError, match="overwrite is blocked"):
        server.export_univariate_features(output_path="features_top2.csv")

    # Path traversal blocked
    with pytest.raises(ValueError, match="outside authorized root"):
        server.export_univariate_features(output_path="../escape.csv")

    # Disallowed extensions blocked
    with pytest.raises(ValueError, match="unsupported output file extension"):
        server.export_univariate_features(output_path="bad.txt")
    with pytest.raises(ValueError, match="unsupported output file extension"):
        server.export_univariate_features(
            output_path="ok2.csv", sql_output_path="bad.txt"
        )

    # Parquet export via MCP
    res_pq = server.export_univariate_features(
        output_path="features_top2.parquet",
        predictors=["x_inc"],
        include_pd=True,
        include_bin=False,
        row_scope="train",
    )
    assert json.dumps(res_pq, allow_nan=False)
    assert res_pq["file_format"] == "parquet"
    assert (mcp_dir / "features_top2.parquet").is_file()


# ---------------------------------------------------------------------------
# Phase 9.2C-1: DEC-59 Autonomous Univariate Study, Bins Table & Rules Bundle
# ---------------------------------------------------------------------------


def test_dec59_autonomous_univariate_study_from_data_loaded(tmp_path: Path) -> None:
    """Run univariate study directly from DATA_LOADED without any prior multivariate tree."""
    df = _make_credit_dataset(n=280, seed=109)
    csv_path = _write_csv(df, tmp_path / "study.csv")

    s = Session(logger=_quiet_logger())
    s.load_dataset(csv_path)
    assert s.state.state == FlowState.DATA_LOADED
    assert s.active_tree is None

    # 1. Holdout study in BANKING mode directly from DATA_LOADED
    rows_ho = s.run_univariate_study(
        target_col="y",
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        train_frac=0.7,
        seed=42,
        governance_mode="banking",
        weight_col="weight",
        population_col="pop_status",
        population_ok_values=("OK",),
    )
    assert s.state.state == FlowState.DATA_LOADED
    assert s.active_tree is None
    assert json.dumps(rows_ho, allow_nan=False)
    pred_names = [r["predictor"] for r in rows_ho]
    assert "y" not in pred_names
    assert "weight" not in pred_names
    assert "pop_status" not in pred_names
    assert {"x_inc", "x_dec", "nom_seg", "ord_tier"} <= set(pred_names)
    for r in rows_ho:
        assert r["eval_basis"] == "oos"
        assert r["governance_mode"] == "BANKING"
        assert r["validation_warning"] is None
        assert "woe" not in r and "iv" not in r

    # 2. K-Fold CV study in RESEARCH mode directly from DATA_LOADED
    rows_cv = s.run_univariate_study(
        target_col="y",
        method="CHAID",
        max_depth=2,
        validation_scheme="cv",
        cv_k=4,
        seed=42,
        governance_mode="research",
        predictors=["x_inc", "nom_seg"],
    )
    assert s.state.state == FlowState.DATA_LOADED
    assert len(rows_cv) == 2
    assert all(r["eval_basis"] == "cv_kfold" for r in rows_cv)
    assert all(r["governance_mode"] == "RESEARCH" for r in rows_cv)
    assert all(r["gini_std"] is not None for r in rows_cv)

    # 3. Full-dataset (none) study emits explicit UNVALIDATED — In-Sample warning
    rows_none = s.run_univariate_study(
        target_col="y",
        method="CRT",
        max_depth=2,
        validation_scheme="none",
        seed=42,
        governance_mode="banking",
        predictors=["x_inc", "nom_seg"],
    )
    assert s.state.state == FlowState.DATA_LOADED
    assert all(r["eval_basis"] == "in_sample" for r in rows_none)
    assert all(r["validation_warning"] == "UNVALIDATED — In-Sample" for r in rows_none)

    # 4. On an already-trained session, run_univariate_study inherits config & never mutates tree
    s_trained = _train_base_session(
        tmp_path / "trained" if False else tmp_path,
        df,
        engine="CRT",
        spec={"x_inc": PredictorType.CONTINUOUS, "nom_seg": PredictorType.NOMINAL},
    )
    state_before = s_trained.state
    fp_before = s_trained.active_tree.params_fingerprint
    rows_inherited = s_trained.run_univariate_study(max_depth=2, method="CHAID")
    assert s_trained.state == state_before
    assert s_trained.active_tree.params_fingerprint == fp_before
    assert s_trained.active_tree.method == "CRT"
    assert len(rows_inherited) == 2
    assert all(r["governance_mode"] == "BANKING" for r in rows_inherited)


def test_dec59_univariate_bins_table_and_atomic_csv_export(tmp_path: Path) -> None:
    """Verify per-leaf bins table (continuous + categorical), pct_pop == 100%, and anti-formula CSV."""
    df = _make_credit_dataset(n=260, seed=113)
    # Inject spreadsheet formula-triggering category labels and predictor name
    df["nom_seg"] = df["nom_seg"].replace({"Prime": "=PRIME", "Subprime": "+SUBPRIME"})
    df["@risk_score"] = df["x_inc"]
    csv_path = _write_csv(df, tmp_path / "bins_study.csv")

    s = Session(logger=_quiet_logger())
    s.load_dataset(csv_path)
    s.run_univariate_study(
        target_col="y",
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        train_frac=0.7,
        seed=42,
        governance_mode="banking",
        predictors=["x_inc", "nom_seg", "@risk_score"],
    )

    bins = s.get_univariate_bins_table()
    assert json.dumps(bins, allow_nan=False)
    expected_keys = {
        "predictor",
        "predictor_type",
        "node_id",
        "split_rule",
        "n",
        "pct_pop",
        "n_events",
        "pd",
        "logit_pd",
        "gini",
        "ks",
        "auc",
        "monotonicity_flag",
    }
    assert len(bins) >= 6
    by_pred: dict[str, list[dict]] = {}
    for row in bins:
        assert set(row.keys()) == expected_keys
        assert "bin_" not in row["split_rule"]
        assert "woe" not in row and "iv" not in row
        assert row["n"] > 0
        assert 0.0 < row["pd"] < 1.0
        assert row["logit_pd"] is not None and math.isfinite(row["logit_pd"])
        by_pred.setdefault(row["predictor"], []).append(row)

    # Sum of pct_pop MUST equal 100.0% per predictor
    assert set(by_pred.keys()) == {"x_inc", "nom_seg", "@risk_score"}
    for pred, pred_rows in by_pred.items():
        total_pct = sum(r["pct_pop"] for r in pred_rows)
        assert math.isclose(total_pct, 100.0, rel_tol=1e-9, abs_tol=1e-9), (
            f"pct_pop sum for {pred} was {total_pct}"
        )

    # Subset filtering works cleanly
    bins_sub = s.get_univariate_bins_table(predictors=["nom_seg"])
    assert {r["predictor"] for r in bins_sub} == {"nom_seg"}

    # Atomic CSV export with anti-formula protection & anti-overwrite
    out_csv = tmp_path / "univariate_bins.csv"
    res = s.export_univariate_bins_csv(str(out_csv))
    assert json.dumps(res, allow_nan=False)
    assert res["n_rows"] == len(bins)
    assert res["n_predictors"] == 3
    raw_bytes = out_csv.read_bytes()
    assert not raw_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw_bytes

    raw_text = raw_bytes.decode("utf-8")
    # Predictor '@risk_score' neutralized in CSV cells as "'@risk_score"
    assert "'@risk_score" in raw_text
    # Anti-overwrite by default
    with pytest.raises(ValueError, match="overwrite=False"):
        s.export_univariate_bins_csv(str(out_csv), overwrite=False)


def test_dec59_univariate_rules_bundle_all_four_formats(tmp_path: Path) -> None:
    """Verify SQL, Python, Decision, and Markdown consolidated bundles without opening tabs."""
    df = _make_credit_dataset(n=260, seed=121)
    csv_path = _write_csv(df, tmp_path / "bundle.csv")

    s = Session(logger=_quiet_logger())
    s.load_dataset(csv_path)
    s.run_univariate_study(
        target_col="y",
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        train_frac=0.7,
        seed=42,
        governance_mode="banking",
        predictors=["x_inc", "nom_seg"],
    )

    # 1. SQL bundle: single GovernanceStamp + BANKING Prudential notice + executable in SQLite
    sql_bundle = s.get_univariate_rules_bundle(
        predictors=["x_inc", "nom_seg"],
        fmt="sql",
        unseen_policy="majority",
        table_name="dataset",
    )
    assert sql_bundle.count("-- TreeGov Univariate Rules Bundle (ANSI SQL)") == 1
    assert "-- Model Scope: UNIVARIATE_BUNDLE (2 predictors)" in sql_bundle
    assert "-- Governance Mode: BANKING" in sql_bundle
    assert "BCBS CRE 32.4" in sql_bundle and "IFRS 9" in sql_bundle
    assert 'FROM "dataset" AS t;' in sql_bundle

    # Execute SQL bundle in SQLite on sample with NaN and unseen category
    df_sample = df[["x_inc", "nom_seg"]].iloc[:20].copy()
    df_sample.loc[0, "nom_seg"] = "BRAND_NEW_SEG"
    df_sample.loc[1, "x_inc"] = np.nan
    conn = sqlite3.connect(":memory:")
    try:
        df_sample.to_sql("dataset", conn, index=False)
        df_sql = pd.read_sql_query(sql_bundle, conn)
    finally:
        conn.close()
    assert {"pd_x_inc", "bin_x_inc", "pd_nom_seg", "bin_nom_seg"} <= set(df_sql.columns)
    assert df_sql["pd_x_inc"].notna().all()
    assert df_sql["pd_nom_seg"].notna().all()

    # 2. Python bundle: single header, executable, and bit-identical parity with SQL
    py_bundle = s.get_univariate_rules_bundle(
        predictors=["x_inc", "nom_seg"],
        fmt="python",
        unseen_policy="majority",
    )
    assert py_bundle.count("# TreeGov Univariate Rules Bundle (Python)") == 1
    assert "# Model Scope: UNIVARIATE_BUNDLE (2 predictors)" in py_bundle
    assert "BCBS CRE 32.4" in py_bundle and "IFRS 9" in py_bundle
    ns: dict = {}
    exec(compile(py_bundle, "<univariate_bundle>", "exec"), ns)
    assert "score_univariate_bundle" in ns
    for idx in range(len(df_sample)):
        row_dict = df_sample.iloc[idx].to_dict()
        py_scores = ns["score_univariate_bundle"](row_dict)
        assert math.isclose(
            float(py_scores["x_inc"]),
            float(df_sql.loc[idx, "pd_x_inc"]),
            rel_tol=1e-12,
            abs_tol=1e-12,
        )
        assert math.isclose(
            float(py_scores["nom_seg"]),
            float(df_sql.loc[idx, "pd_nom_seg"]),
            rel_tol=1e-12,
            abs_tol=1e-12,
        )

    # 3. Decision bundle
    dec_bundle = s.get_univariate_rules_bundle(
        predictors=["x_inc", "nom_seg"],
        fmt="decision",
        unseen_policy="majority",
        use_labels=True,
    )
    assert "TreeGov Univariate Rules Bundle (Decision IF...THEN)" in dec_bundle
    assert "BCBS CRE 32.4" in dec_bundle and "IFRS 9" in dec_bundle
    assert "=== Predictor: x_inc" in dec_bundle
    assert "=== Predictor: nom_seg" in dec_bundle
    assert "IF " in dec_bundle and "THEN " in dec_bundle

    # 4. Markdown bundle
    md_bundle = s.get_univariate_rules_bundle(
        predictors=["x_inc", "nom_seg"],
        fmt="markdown",
        unseen_policy="majority",
    )
    assert "# TreeGov Univariate Rules Bundle" in md_bundle
    assert "## Governance Stamp" in md_bundle
    assert "BCBS CRE 32.4" in md_bundle and "IFRS 9" in md_bundle
    assert "## Predictor: x_inc" in md_bundle
    assert "## Predictor: nom_seg" in md_bundle
    assert "### Decision Rules" in md_bundle


# ---------------------------------------------------------------------------
# Phase 9.2C-1: DEC-60 Explicit UNIVARIATE Model Scope Provenance
# ---------------------------------------------------------------------------


def test_dec60_univariate_model_scope_provenance_and_export_headers(
    tmp_path: Path,
) -> None:
    """Verify model_scope='UNIVARIATE' & univariate_predictor across child Session, summary, and exports."""
    df = _make_credit_dataset(n=260, seed=131)
    spec = {
        "x_inc": PredictorType.CONTINUOUS,
        "nom_seg": PredictorType.NOMINAL,
    }
    parent = _train_base_session(tmp_path, df, spec=spec, evaluate=True)

    # Parent multivariate session defaults strictly to MULTIVARIATE / None
    assert parent.model_scope == "MULTIVARIATE"
    assert parent.univariate_predictor is None
    parent_summary = parent.get_summary()
    assert parent_summary is not None
    assert parent_summary["model"]["model_scope"] == "MULTIVARIATE"
    assert parent_summary["model"]["univariate_predictor"] is None
    # Parent rule export does NOT carry UNIVARIATE stamp
    parent_sql = parent.get_rules(format="sql")
    assert parent_sql is not None and "Model Scope: UNIVARIATE" not in parent_sql

    # Child session materialized from trained parent carries immutable UNIVARIATE scope
    parent.get_univariate_trees(max_depth=2)
    child = parent.create_univariate_child_session("x_inc")
    assert child.model_scope == "UNIVARIATE"
    assert child.univariate_predictor == "x_inc"
    assert child.state.model_scope == "UNIVARIATE"
    assert child.state.univariate_predictor == "x_inc"

    child_summary = child.get_summary()
    assert child_summary is not None
    assert child_summary["model"]["model_scope"] == "UNIVARIATE"
    assert child_summary["model"]["univariate_predictor"] == "x_inc"
    assert json.dumps(child_summary["model"], allow_nan=False)
    assert json.dumps(_jsonable(child_summary), allow_nan=False)

    # Every rule export format stamps 'Model Scope: UNIVARIATE (x_inc)'
    expected_stamp = "Model Scope: UNIVARIATE (x_inc)"
    for rule_fmt in ("sql", "sql_select", "sql_assign", "python", "decision", "markdown"):
        text = child.get_rules(format=rule_fmt)
        assert text is not None and expected_stamp in text, (
            f"Missing univariate scope stamp in format={rule_fmt!r}"
        )
    assert expected_stamp in (child.export_to_sql() or "")
    assert expected_stamp in (child.export_to_python() or "")
    assert expected_stamp in (child.export_to_markdown() or "")

    # Python export with stamp remains valid executable Python
    ns_child: dict = {}
    exec(compile(child.export_to_python() or "", "<uni_child>", "exec"), ns_child)
    assert callable(ns_child["predict"])

    # Structured JSON export also carries provenance
    parsed_json = json.loads(child.export_model_json() or "{}")
    assert parsed_json["governance"]["model_scope"] == "UNIVARIATE"
    assert parsed_json["governance"]["univariate_predictor"] == "x_inc"

    # Child materialized directly from autonomous DATA_LOADED study also carries UNIVARIATE scope
    s_auto = Session(logger=_quiet_logger())
    s_auto.load_dataset(_write_csv(df, tmp_path / "auto.csv"))
    s_auto.run_univariate_study(
        target_col="y",
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        predictors=["x_inc", "nom_seg"],
    )
    child_auto = s_auto.create_univariate_child_session("nom_seg")
    assert child_auto.model_scope == "UNIVARIATE"
    assert child_auto.univariate_predictor == "nom_seg"
    assert child_auto.active_tree is not None
    assert (
        child_auto.active_tree.params_fingerprint
        == s_auto.get_univariate_model("nom_seg").params_fingerprint
    )
    assert "Model Scope: UNIVARIATE (nom_seg)" in (child_auto.get_rules(format="sql") or "")


def test_dec59_mcp_autonomous_study_bins_and_rules_bundle(mcp_dir: Path) -> None:
    """End-to-end MCP parity from DATA_LOADED without multivariate training."""
    df = _make_credit_dataset(n=240, seed=141)
    csv_in = _write_csv(df, mcp_dir / "mcp_study.csv")

    server.load_dataset(csv_in)
    assert server.get_session_state()["state"] == "DATA_LOADED"

    study_rows = server.run_univariate_study(
        target_col="y",
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        train_frac=0.7,
        seed=42,
        governance_mode="banking",
        predictors=["x_inc", "nom_seg"],
    )
    assert json.dumps(study_rows, allow_nan=False)
    assert len(study_rows) == 2
    assert server.get_session_state()["state"] == "DATA_LOADED"

    bins = server.get_univariate_bins_table(predictors=["x_inc", "nom_seg"])
    assert json.dumps(bins, allow_nan=False)
    assert len(bins) >= 4
    for pred in ("x_inc", "nom_seg"):
        pred_pct = sum(r["pct_pop"] for r in bins if r["predictor"] == pred)
        assert math.isclose(pred_pct, 100.0, rel_tol=1e-9, abs_tol=1e-9)

    for bundle_fmt in ("sql", "python", "decision", "markdown"):
        bundle_text = server.get_univariate_rules_bundle(
            predictors=["x_inc", "nom_seg"],
            fmt=bundle_fmt,
            unseen_policy="majority",
            table_name="dataset",
            use_labels=True,
        )
        assert json.dumps(bundle_text, allow_nan=False)
        assert "UNIVARIATE_BUNDLE" in bundle_text
        assert "BCBS CRE 32.4" in bundle_text

    # Validation guardrails
    with pytest.raises(ValueError, match="fmt"):
        server.get_univariate_rules_bundle(fmt="yaml")
    with pytest.raises(ValueError, match="unseen_policy"):
        server.get_univariate_rules_bundle(unseen_policy="root")
    with pytest.raises(ValueError, match="logit_eps"):
        server.get_univariate_bins_table(logit_eps=0.5)


def test_dec61_run_univariate_study_target_class_label_and_predictor_subset(
    tmp_path: Path,
) -> None:
    """DEC-61: target_class, target_label, and predictors subset propagate end-to-end."""
    df = _make_credit_dataset(n=260, seed=161)
    csv_path = _write_csv(df, tmp_path / "credit_dec61.csv")
    sess = Session(logger=_quiet_logger())
    sess.load_dataset(csv_path)

    rows = sess.run_univariate_study(
        target_col="y",
        target_class=0,
        target_label="GOOD_EVENT",
        predictors=["x_inc", "nom_seg"],
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        governance_mode="banking",
    )
    assert [r["predictor"] for r in rows] == ["x_inc", "nom_seg"]
    assert set(sess.univariate_models.keys()) == {"x_inc", "nom_seg"}

    # Study model and metadata reflect chosen target_class=0 and target_label="GOOD_EVENT"
    uni_x = sess.get_univariate_model("x_inc")
    assert uni_x.class_labels[0] == "GOOD_EVENT"
    assert sess._univariate_meta is not None
    assert sess._univariate_meta["target_class"] == 0
    assert sess._univariate_meta["target_label"] == "GOOD_EVENT"

    # Promoted child tree inherits target_class=0 and target_label="GOOD_EVENT"
    child = sess.create_univariate_child_session("x_inc")
    assert child.state.target_class == 0
    assert dict(child.state.class_labels)[0] == "GOOD_EVENT"
    assert child.active_tree is not None
    assert child.active_tree.class_labels[0] == "GOOD_EVENT"
    assert child.active_tree.params_fingerprint == uni_x.params_fingerprint

    # Invalid target_label type fails fast
    with pytest.raises(ValueError, match="target_label"):
        sess.run_univariate_study(target_col="y", target_label=123)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Phase 9.2F: Full class_labels, OOS/CV child hydration & compact visual bounds
# ---------------------------------------------------------------------------


def test_phase9_2f_class_labels_binary_and_multiclass_propagation(
    tmp_path: Path,
) -> None:
    """Verify full class_labels (binary MALO/BUENO and multiclass K=3) propagate to children."""
    # 1. Binary target: custom labels for BOTH event and complement
    df_bin = _make_credit_dataset(n=260, seed=171)
    csv_bin = _write_csv(df_bin, tmp_path / "f_bin.csv")
    sess_bin = Session(logger=_quiet_logger())
    sess_bin.load_dataset(csv_bin)

    sess_bin.run_univariate_study(
        target_col="y",
        target_class=1,
        class_labels={1: "MALO", 0: "BUENO"},
        predictors=["x_inc", "nom_seg"],
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        governance_mode="banking",
    )
    uni_bin = sess_bin.get_univariate_model("x_inc")
    assert uni_bin.class_labels == ("MALO", "BUENO")
    assert sess_bin._univariate_study_session is not None
    assert dict(sess_bin._univariate_study_session.state.class_labels) == {
        0: "BUENO",
        1: "MALO",
    }

    child_bin = sess_bin.create_univariate_child_session("x_inc")
    assert dict(child_bin.state.class_labels) == {0: "BUENO", 1: "MALO"}
    assert child_bin.active_tree is not None
    assert child_bin.active_tree.class_labels == ("MALO", "BUENO")
    assert all(nd.class_labels == ("MALO", "BUENO") for nd in child_bin.active_tree.nodes)
    assert child_bin.get_summary() is not None
    assert child_bin.get_gains_table(partition="oos") is not None

    # 2. Multiclass K=3 target: all 3 custom labels propagate cleanly
    rng = np.random.default_rng(172)
    n = 270
    x_mc = rng.uniform(0.0, 100.0, size=n)
    y_mc = np.where(x_mc < 33.0, "Low", np.where(x_mc < 66.0, "Mid", "High"))
    df_mc = pd.DataFrame({"x_mc": x_mc, "y_mc": y_mc})
    csv_mc = _write_csv(df_mc, tmp_path / "f_mc.csv")
    sess_mc = Session(logger=_quiet_logger())
    sess_mc.load_dataset(csv_mc)

    sess_mc.run_univariate_study(
        target_col="y_mc",
        target_class="High",
        class_labels={"High": "ALTO", "Mid": "MEDIO", "Low": "BAJO"},
        predictors=["x_mc"],
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        governance_mode="banking",
    )
    uni_mc = sess_mc.get_univariate_model("x_mc")
    assert uni_mc.class_labels == ("ALTO", "BAJO", "MEDIO")
    child_mc = sess_mc.create_univariate_child_session("x_mc")
    assert dict(child_mc.state.class_labels) == {
        "High": "ALTO",
        "Low": "BAJO",
        "Mid": "MEDIO",
    }
    assert child_mc.active_tree is not None
    assert child_mc.active_tree.class_labels == ("ALTO", "BAJO", "MEDIO")
    assert all(
        nd.class_labels == ("ALTO", "BAJO", "MEDIO")
        for nd in child_mc.active_tree.nodes
    )

    # 3. Invalid class_labels inputs fail fast
    with pytest.raises(ValueError, match="class_labels"):
        sess_bin.run_univariate_study(target_col="y", class_labels=["MALO", "BUENO"])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="unobserved"):
        sess_bin.run_univariate_study(target_col="y", class_labels={99: "BAD"})
    with pytest.raises(ValueError, match="string"):
        sess_bin.run_univariate_study(target_col="y", class_labels={1: 42})  # type: ignore[dict-item]


def test_phase9_2f_child_session_hydrates_oos_cv_and_none(tmp_path: Path) -> None:
    """Promoted child sessions auto-hydrate OOS (holdout) and CV reports cleanly."""
    df = _make_credit_dataset(n=260, seed=173)
    csv_path = _write_csv(df, tmp_path / "f_hydrate.csv")

    # Holdout: child immediately populates OOS Gini / KS / AUC / Brier
    s_ho = Session(logger=_quiet_logger())
    s_ho.load_dataset(csv_path)
    s_ho.run_univariate_study(
        target_col="y",
        predictors=["x_inc"],
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
        governance_mode="banking",
    )
    child_ho = s_ho.create_univariate_child_session("x_inc")
    assert child_ho.state.oos_metrics is not None
    assert child_ho.state.oos_metrics.gini is not None
    assert child_ho.state.oos_metrics.ks is not None
    assert child_ho.state.oos_metrics.auc is not None
    assert math.isfinite(child_ho.state.oos_metrics.brier)

    # CV: child immediately hydrates CV report
    s_cv = Session(logger=_quiet_logger())
    s_cv.load_dataset(csv_path)
    s_cv.run_univariate_study(
        target_col="y",
        predictors=["x_inc"],
        method="CRT",
        max_depth=2,
        validation_scheme="cv",
        cv_k=4,
        governance_mode="banking",
    )
    child_cv = s_cv.create_univariate_child_session("x_inc")
    cv_rep = child_cv.get_cv_report()
    assert cv_rep is not None
    assert cv_rep["scheme"] == "cv"
    assert cv_rep["k"] == 4
    assert "gini" in cv_rep["metrics_mean"]

    # None: no OOS/CV report (UNVALIDATED — 100% Training only)
    s_none = Session(logger=_quiet_logger())
    s_none.load_dataset(csv_path)
    s_none.run_univariate_study(
        target_col="y",
        predictors=["x_inc"],
        method="CRT",
        max_depth=2,
        validation_scheme="none",
        governance_mode="banking",
    )
    child_none = s_none.create_univariate_child_session("x_inc")
    assert child_none.state.validation_scheme == "none"
    assert child_none.state.oos_metrics is None
    assert child_none.get_cv_report() is None


def test_phase9_2f_compact_visual_thresholds_preserve_sqlite_parity(
    tmp_path: Path,
) -> None:
    """Visual split_rule/split_summary hide 6+ decimal tails while SQLite parity stays 100% exact."""
    import re as _re

    rng = np.random.default_rng(174)
    n = 280
    # Generate continuous values with long irrational-like fractional parts
    x_precise = 3000.0 + rng.uniform(0.123456789, 99.987654321, size=n)
    prob = 1.0 / (1.0 + np.exp(-0.08 * (x_precise - 3050.0)))
    y = (rng.uniform(0.0, 1.0, size=n) < prob).astype(int)
    df = pd.DataFrame({"amount": x_precise, "y": y})
    csv_path = _write_csv(df, tmp_path / "f_precise.csv")

    sess = Session(logger=_quiet_logger())
    sess.load_dataset(csv_path)
    rows = sess.run_univariate_study(
        target_col="y",
        predictors=["amount"],
        method="CRT",
        max_depth=3,
        validation_scheme="holdout",
        governance_mode="banking",
    )
    assert len(rows) == 1
    assert rows[0]["n_leaves"] >= 2
    assert not _re.search(r"\.\d{6,}", rows[0]["split_summary"]), rows[0]["split_summary"]

    bins = sess.get_univariate_bins_table(predictors=["amount"])
    assert len(bins) >= 2
    for b in bins:
        assert not _re.search(r"\.\d{6,}", b["split_rule"]), b["split_rule"]

    # Export CSV + SQL and verify exact SQLite parity on raw unrounded values
    out_csv = tmp_path / "precise_feat.csv"
    out_sql = tmp_path / "precise_feat.sql"
    sess.export_univariate_features(
        str(out_csv),
        predictors=["amount"],
        include_pd=True,
        include_node=True,
        include_bin=True,
        row_scope="oos",
        sql_output_path=str(out_sql),
        table_name="scoring_table",
    )
    df_csv = pd.read_csv(out_csv)
    sql_text = out_sql.read_text(encoding="utf-8")

    # Build raw OOS frame from study session test_idx
    study = sess._univariate_study_session
    assert study is not None and study.state.test_idx is not None
    df_oos_raw = df.iloc[list(study.state.test_idx)].reset_index(drop=True)

    conn = sqlite3.connect(":memory:")
    try:
        df_oos_raw.to_sql("scoring_table", conn, index=False)
        df_sql = pd.read_sql_query(sql_text, conn)
    finally:
        conn.close()

    assert len(df_csv) == len(df_sql) == len(df_oos_raw)
    for a, b in zip(df_csv["pd_amount"], df_sql["pd_amount"]):
        assert math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)
    assert list(df_csv["node_amount"]) == list(df_sql["node_amount"])
    assert list(df_csv["bin_amount"]) == list(df_sql["bin_amount"])


# ---------------------------------------------------------------------------
# Phase 9.2G (DEC-63): Progress callback, cooperative cancellation & MRM params
# ---------------------------------------------------------------------------


def test_dec63_univariate_study_progress_callback_cancel_and_min_child_size(
    tmp_path: Path,
) -> None:
    """Verify progress_callback, clean cancel_check without cache corruption, and min_child_size."""
    from treegov.core.session_state import UnivariateCancelledError

    df = _make_credit_dataset(n=260, seed=211)
    csv_path = _write_csv(df, tmp_path / "dec63_backend.csv")

    sess = Session(logger=_quiet_logger())
    sess.load_dataset(csv_path)

    # 1. Baseline completed run reports 1..N progress with exact predictor names
    events: list[tuple[int, int, str]] = []
    preds = ["x_inc", "x_dec", "ord_tier", "nom_seg"]
    rows_base = sess.run_univariate_study(
        target_col="y",
        predictors=preds,
        method="CRT",
        max_depth=3,
        min_child_size=15,
        validation_scheme="holdout",
        train_frac=0.75,
        seed=99,
        governance_mode="banking",
        progress_callback=lambda done, total, p: events.append((done, total, p)),
    )
    assert len(rows_base) == 4
    assert events == [
        (1, 4, "x_inc"),
        (2, 4, "x_dec"),
        (3, 4, "ord_tier"),
        (4, 4, "nom_seg"),
    ]
    base_models_before = dict(sess.univariate_models)
    base_meta_before = dict(sess._univariate_meta or {})
    assert base_meta_before["train_params"]["min_child_size"] == 15

    # 2. Cooperative cancel mid-run raises UnivariateCancelledError & preserves prior cache
    seen_before_cancel: list[str] = []

    def _on_prog(done: int, _total: int, p: str) -> None:
        seen_before_cancel.append(p)

    with pytest.raises(UnivariateCancelledError):
        sess.run_univariate_study(
            target_col="y",
            predictors=preds,
            method="CRT",
            max_depth=3,
            validation_scheme="holdout",
            governance_mode="banking",
            progress_callback=_on_prog,
            cancel_check=lambda: len(seen_before_cancel) >= 2,
        )
    assert len(seen_before_cancel) == 2
    assert set(sess.univariate_models.keys()) == set(base_models_before.keys())
    assert sess._univariate_meta is not None
    assert sess._univariate_meta["train_params"]["min_child_size"] == 15
    for pred_name, mdl in base_models_before.items():
        assert sess.get_univariate_model(pred_name).params_fingerprint == mdl.params_fingerprint

    # 3. Cancel also respected under CV validation scheme
    cv_calls = 0

    def _cancel_in_cv() -> bool:
        nonlocal cv_calls
        cv_calls += 1
        return cv_calls >= 3

    with pytest.raises(UnivariateCancelledError):
        sess.run_univariate_study(
            target_col="y",
            predictors=preds,
            method="CRT",
            max_depth=2,
            validation_scheme="cv",
            cv_k=4,
            governance_mode="banking",
            cancel_check=_cancel_in_cv,
        )

    # 4. Explicit min_child_size controls split granularity (large min_child_size -> 1 leaf)
    rows_strict = sess.run_univariate_study(
        target_col="y",
        predictors=["x_inc"],
        method="CRT",
        max_depth=3,
        min_child_size=500,
        validation_scheme="holdout",
        governance_mode="banking",
    )
    assert rows_strict[0]["n_leaves"] == 1
    assert rows_strict[0]["status"] == "no_split"

    # 5. Invalid callbacks fail fast
    with pytest.raises(ValueError, match="progress_callback"):
        sess.run_univariate_study(
            target_col="y", predictors=["x_inc"], progress_callback="bad"  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="cancel_check"):
        sess.run_univariate_study(
            target_col="y", predictors=["x_inc"], cancel_check=123  # type: ignore[arg-type]
        )


# ---------------------------------------------------------------------------
# Phase 9.2H (DEC-64): Multiclass K >= 3 One-vs-Rest Gini/KS/AUC & promotion
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("gov_mode", ("banking", "research"))
def test_dec64_multiclass_k3_ovr_metrics_and_promotion(
    tmp_path: Path, gov_mode: str
) -> None:
    """Verify K=3 multiclass One-vs-Rest Gini/KS/AUC and clean promotion in BANKING & RESEARCH."""
    from treegov.core.validation import compute_oos_metrics, predict_pd

    rng = np.random.default_rng(264)
    n = 300
    score = rng.uniform(0.0, 100.0, size=n)
    # Skewed K=3 target: Modal 'Normal' (~45%, <= 50%), 'Watch' (~35%), 'Default' (~20%)
    noise = rng.normal(0.0, 6.0, size=n)
    s_noisy = score + noise
    tier = np.where(s_noisy < 20.0, "Default", np.where(s_noisy < 55.0, "Watch", "Normal"))
    region = np.where((np.arange(n) % 3) == 0, "North", np.where((np.arange(n) % 3) == 1, "South", "West"))
    df_mc = pd.DataFrame({"tier": tier, "score": score, "region": region})
    csv_path = _write_csv(df_mc, tmp_path / f"dec64_mc_{gov_mode}.csv")

    sess = Session(logger=_quiet_logger())
    sess.load_dataset(csv_path)

    rows = sess.run_univariate_study(
        target_col="tier",
        target_class="Default",
        predictors=["score", "region"],
        method="CRT",
        max_depth=3,
        validation_scheme="holdout",
        train_frac=0.7,
        seed=42,
        governance_mode=gov_mode,
    )
    assert len(rows) == 2
    by_pred = {r["predictor"]: r for r in rows}
    score_row = by_pred["score"]
    assert score_row["status"] == "ok"
    assert score_row["n_leaves"] >= 2
    assert score_row["gini"] > 0.3
    assert score_row["ks"] > 0.2
    assert score_row["auc"] is not None and score_row["auc"] > 0.65
    assert score_row["governance_mode"] == gov_mode.upper()

    # Exact One-vs-Rest parity against direct binary compute_oos_metrics on target_class='Default'
    study = sess._univariate_study_session
    assert study is not None and study._X_test is not None and study._y_test is not None
    uni_model = sess.get_univariate_model("score")
    p_2d = predict_pd(uni_model, study._X_test, unseen_policy="exclude")
    y_ovr = (np.asarray(study._y_test) == "Default").astype(int)
    n_groups = min(10, max(3, len(y_ovr) // 5))
    expected = compute_oos_metrics(p_2d[:, 0], y_ovr, n_groups=n_groups)
    assert math.isclose(score_row["auc"], expected.auc, rel_tol=1e-12, abs_tol=1e-12)
    assert math.isclose(score_row["gini"], expected.gini, rel_tol=1e-12, abs_tol=1e-12)
    assert math.isclose(score_row["ks"], expected.ks, rel_tol=1e-12, abs_tol=1e-12)

    # Promote child tree cleanly in both BANKING and RESEARCH
    child = sess.create_univariate_child_session("score")
    assert child.active_tree is not None
    assert child.active_tree.params_fingerprint == uni_model.params_fingerprint
    assert child.active_tree.class_labels[0] == "Default"
    assert child.state.oos_metrics is not None
    summary = child.get_summary()
    assert summary is not None
    assert summary["model"]["model_scope"] == "UNIVARIATE"
    assert summary["model"]["governance_mode"] == gov_mode.upper()
    assert child.get_gains_table(partition="oos") is not None
    assert child.get_rules(format="sql") is not None
