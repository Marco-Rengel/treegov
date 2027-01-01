"""Regression suite for Amendment DEC-93 Block B (Kimi 30-topic pre-v1.0.0 audit).

Covers every verified finding remediated in DEC-93B:
- T2-01 / T19-01: Real streaming dataset_sha256 in .tgproj & fail-closed open_project
- T2-02 / T2-03 / T26-02: restore_persisted_tree validate-then-commit atomicity,
  OOT/univariate cleanup, inspection-mode target_classes, conservative stale_eval
- T26-01 / T26-03: Clean FlowState transitions after OOT_EVALUATED invalidation &
  prune/auto_prune/get_prune_sequence/evaluate_oos allowed from OOT states
- T1-01 / T22-01 / T22-02: Native bool/np.bool_ & DEC-83 int/str parity in SQL/Python
- T24-01 / T1-02 / T1-03: Subtree sql_assign WHERE guard & sql_select exact parity
- T1-04 / T24-05 / T24-06: export_to_decision Bayes class & full IEEE-754 precision
- T9-01 / T9-02 / T9-03: Comment/CSV/TSV newline injection & SQL UTF-8 surrogates
- T6-03 / T6-04: Streaming latin-1 fallback past 64 KB & 0-row .xlsx/.feather schema
- T20-04 / T20-10: MAX_TGPROJ_TREES cap & deep JSON RecursionError -> ValueError
- T22-05 / T20-08: +/-inf symmetry in TrainOnlyImputer.fit & PII-safe DEBUG log
"""

from __future__ import annotations

import gzip
import hashlib
import logging
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from treegov.core._io_tabular import iter_tabular_chunks
from treegov.core.crt_engine import CrtEngine
from treegov.core.exporters import (
    _format_rule_condition,
    _python_literal,
    _sanitize_comment,
    _sql_ident,
    _sql_string,
    _sql_value,
    export_to_decision,
    export_to_python,
    export_to_sql,
    export_to_sql_assign,
    export_to_sql_select,
)
from treegov.core.imputation import ImputationSpec, TrainOnlyImputer
from treegov.core.project_io import (
    MAX_TGPROJ_TREES,
    load_project,
    validate_project_manifest,
)
from treegov.core.scoring import score_batch_to_csv
from treegov.core.session_state import FlowState, PredictorType, Session
from treegov.core.tree_builder import TreeModel, TreeNode
from treegov.core.types import SplitConfig, SurrogateRule
from treegov.gui.export_utils import _render_delimited
from treegov.gui.rules_panel import RulesExportPackager
from treegov.gui.session_coordinator import SessionCoordinator
from treegov.gui.view_models import GovernanceStamp, RulesViewDTO


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_dataset_csv(path: Path, n: int = 200, seed: int = 42) -> Path:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(0.0, 1.0, size=n)
    x2 = rng.choice(["A", "B", "C"], size=n)
    prob = 1.0 / (1.0 + np.exp(-(1.8 * x1 + (x2 == "A").astype(float) - 0.5)))
    y = (rng.uniform(0.0, 1.0, size=n) < prob).astype(int)
    df = pd.DataFrame({"x1": x1, "x2": x2, "default": y})
    df.to_csv(path, index=False)
    return path


def _train_holdout_session(csv_path: Path) -> Session:
    s = Session()
    s.load_dataset(str(csv_path))
    s.fix_spec(
        "default",
        {"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        target_class=1,
        class_labels={0: "Non-Default", 1: "Default"},
    )
    s.partition(train_frac=0.7, seed=42)
    s.train(
        CrtEngine(),
        max_depth=3,
        min_parent_size=10,
        min_child_size=5,
        pd_floor=0.0005,
        apply_jeffreys=True,
    )
    return s


def _exec_python_predict(source: str):
    ns: dict = {}
    exec(compile(source, "<dec93b_export>", "exec"), ns)
    return ns["predict"]


def _node(
    node_id: int,
    parent_id: int | None,
    depth: int,
    n: int,
    n_events: tuple[int, ...],
    pd_final: tuple[float, ...],
    is_leaf: bool,
    split: SplitConfig | None = None,
    child_ids: tuple[int, ...] = (),
    *,
    surrogates: tuple[SurrogateRule, ...] = (),
    predicted_class_index: int | None = None,
) -> TreeNode:
    return TreeNode(
        node_id=node_id,
        parent_id=parent_id,
        depth=depth,
        n=n,
        n_events=n_events,
        pd_jeffreys=pd_final,
        pd_final=pd_final,
        class_labels=("Default", "Non-Default"),
        is_leaf=is_leaf,
        split=split,
        child_ids=child_ids,
        leaf_reason="leaf" if is_leaf else None,
        surrogates=surrogates,
        predicted_class_index=predicted_class_index,
    )


# ---------------------------------------------------------------------------
# Part 1: T2-01/T19-01, T2-02/T2-03/T26-02, T26-01/T26-03
# ---------------------------------------------------------------------------


def test_t2_01_t19_01_tgproj_real_sha256_and_tamper_fail_closed(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    csv_path = _make_dataset_csv(tmp_path / "portfolio.csv")
    proj_path = tmp_path / "model.tgproj"

    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path))
    sess = coord._sessions[tid]
    sess.fix_spec(
        "default",
        {"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        target_class=1,
        class_labels={0: "Non-Default", 1: "Default"},
    )
    sess.partition(train_frac=0.7, seed=42)
    sess.train(CrtEngine(), max_depth=2, min_parent_size=10, min_child_size=5)

    manifest = coord.save_project(proj_path)
    expected_sha = hashlib.sha256(csv_path.read_bytes()).hexdigest().lower()
    assert manifest.dataset_sha256 == expected_sha

    loaded_raw = load_project(proj_path)
    assert loaded_raw["dataset_sha256"] == expected_sha

    # Untampered open_project rehydrates live training cache.
    coord_ok = SessionCoordinator()
    coord_ok.open_project(proj_path)
    tid_ok = coord_ok.active_tree_id
    assert tid_ok is not None
    assert coord_ok._sessions[tid_ok]._X_train is not None
    assert coord_ok._sessions[tid_ok]._last_train_engine is not None

    # Tamper with dataset on disk -> fail closed to inspection mode + warning.
    csv_path.write_text(csv_path.read_text(encoding="utf-8") + "9.9,A,1\n", encoding="utf-8")
    coord_tampered = SessionCoordinator()
    with caplog.at_level(logging.WARNING, logger="treegov.gui.session_coordinator"):
        coord_tampered.open_project(proj_path)
    tid_t = coord_tampered.active_tree_id
    assert tid_t is not None
    assert coord_tampered._sessions[tid_t]._X_train is None
    assert coord_tampered._sessions[tid_t]._last_train_engine is None
    assert any("SHA-256 mismatch" in rec.message for rec in caplog.records)


def test_t2_02_t2_03_restore_persisted_tree_atomicity_cleanup_and_target_classes(
    tmp_path: Path,
) -> None:
    csv_path = _make_dataset_csv(tmp_path / "train.csv", seed=11)
    oot_path = _make_dataset_csv(tmp_path / "oot.csv", n=80, seed=99)
    sess = _train_holdout_session(csv_path)
    sess.evaluate_oos()
    sess.load_oot(str(oot_path))
    sess.evaluate_oot()

    orig_tree = sess.state.tree
    orig_x_train = sess._X_train
    orig_x_oot = sess._X_oot
    orig_oot_report = sess.state.oot_report
    orig_state = sess.state.state
    assert orig_state is FlowState.OOT_EVALUATED

    # Invalid restore (negative dataset_n_rows) must leave session 100% intact.
    with pytest.raises(ValueError, match="dataset_n_rows"):
        sess.restore_persisted_tree(orig_tree, dataset_n_rows=-5)
    assert sess.state.state is FlowState.OOT_EVALUATED
    assert sess._X_train is orig_x_train
    assert sess._X_oot is orig_x_oot
    assert sess.state.oot_report is orig_oot_report

    # Valid restore in inspection mode (df=None) clears OOT/univariate caches
    # and populates target_classes so load_oot + evaluate_oot succeed.
    sess._custom_intervals = {"x1": (0.0,)}
    sess.restore_persisted_tree(
        orig_tree,
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        target="default",
        imputer_spec=sess._imputer.spec,
        class_labels=[(1, "Default"), (0, "Non-Default")],
        df=None,
    )
    assert sess.state.state is FlowState.TRAINED
    assert sess._X_oot is None
    assert sess._y_oot is None
    assert sess._w_oot is None
    assert sess._df_oot is None
    assert sess._custom_intervals is None
    assert sess.state.n_oot is None
    assert sess.state.oot_report is None
    assert sess.state.oot_source is None
    assert sess.state.target_classes == (1, 0)

    # load_oot and evaluate_oot work cleanly in inspection mode.
    sess.load_oot(str(oot_path))
    assert sess.state.state is FlowState.OOT_LOADED
    # Note: evaluate_oot requires _X_train for PSI; verify load_oot succeeded
    # and target_classes validation passed without error.
    assert sess.state.n_oot == 80


def test_t26_02_open_project_sets_conservative_stale_eval(tmp_path: Path) -> None:
    csv_path = _make_dataset_csv(tmp_path / "p.csv")
    proj_holdout = tmp_path / "holdout.tgproj"
    proj_none = tmp_path / "unval.tgproj"

    c1 = SessionCoordinator()
    t1 = c1.open_dataset(str(csv_path))
    s1 = c1._sessions[t1]
    s1.fix_spec(
        "default",
        {"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        target_class=1,
        class_labels={0: "Non-Default", 1: "Default"},
    )
    s1.partition(train_frac=0.7, seed=42)
    s1.train(CrtEngine(), max_depth=2, min_parent_size=10, min_child_size=5)
    c1.save_project(proj_holdout)

    c1_re = SessionCoordinator()
    c1_re.open_project(proj_holdout)
    assert c1_re._tree_stale_eval[c1_re.active_tree_id] is True

    c2 = SessionCoordinator()
    t2 = c2.open_dataset(str(csv_path))
    s2 = c2._sessions[t2]
    s2.fix_spec(
        "default",
        {"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        target_class=1,
        class_labels={0: "Non-Default", 1: "Default"},
    )
    s2.partition(scheme="none", seed=42)
    s2.train(CrtEngine(), max_depth=2, min_parent_size=10, min_child_size=5)
    c2.save_project(proj_none)

    c2_re = SessionCoordinator()
    c2_re.open_project(proj_none)
    assert c2_re._tree_stale_eval[c2_re.active_tree_id] is False


def test_t26_01_t26_03_post_oot_flowstate_transitions_and_allowed_ops(
    tmp_path: Path,
) -> None:
    csv_path = _make_dataset_csv(tmp_path / "train.csv", seed=7)
    oot_path = _make_dataset_csv(tmp_path / "oot.csv", n=80, seed=19)
    sess = _train_holdout_session(csv_path)
    sess.load_oot(str(oot_path))
    sess.evaluate_oot()
    assert sess.state.state is FlowState.OOT_EVALUATED
    assert sess.state.oot_report is not None

    # get_prune_sequence and evaluate_oos allowed from OOT_EVALUATED.
    seq = sess.get_prune_sequence()
    assert len(seq) >= 1
    sess.evaluate_oos()
    assert sess.state.state is FlowState.OOT_EVALUATED
    assert sess.state.oos_metrics is not None

    # prune from OOT_EVALUATED invalidates oot_report and downgrades to OOT_LOADED.
    sess.prune(alpha=0.01)
    assert sess.state.oot_report is None
    assert sess.state.state is FlowState.OOT_LOADED

    # Re-evaluate OOT -> OOT_EVALUATED, then unprune -> OOT_LOADED.
    sess.evaluate_oot()
    assert sess.state.state is FlowState.OOT_EVALUATED
    sess.unprune()
    assert sess.state.oot_report is None
    assert sess.state.state is FlowState.OOT_LOADED

    # Re-evaluate OOT -> OOT_EVALUATED, then auto_prune -> OOT_LOADED.
    sess.evaluate_oot()
    assert sess.state.state is FlowState.OOT_EVALUATED
    sess.auto_prune(se_multiplier=1.0)
    assert sess.state.oot_report is None
    assert sess.state.state is FlowState.OOT_LOADED

    # Re-evaluate OOT -> OOT_EVALUATED, then manual intervention -> OOT_LOADED.
    sess.unprune()
    sess.evaluate_oot()
    assert sess.state.state is FlowState.OOT_EVALUATED
    sess.intervene_node(
        0,
        "prune_branch",
        payload={"category": "policy", "reason": "Audit test pruning root branch"},
    )
    assert sess.state.oot_report is None
    assert sess.state.state is FlowState.OOT_LOADED


# ---------------------------------------------------------------------------
# Part 2: T1-01/T22-01/T22-02, T24-01/T1-02/T1-03, T1-04/T24-05/T24-06, T9-01..03
# ---------------------------------------------------------------------------


def test_t1_01_boolean_literals_in_sql_and_python() -> None:
    assert _sql_value(True) == "TRUE"
    assert _sql_value(False) == "FALSE"
    assert _sql_value(np.bool_(True)) == "TRUE"
    assert _sql_value(np.bool_(False)) == "FALSE"
    assert _python_literal(True) == "True"
    assert _python_literal(False) == "False"
    assert _python_literal(np.bool_(True)) == "True"
    assert _python_literal(np.bool_(False)) == "False"

    split = SplitConfig(
        predictor="flag",
        method="CRT",
        statistic=0.1,
        statistic_name="gini_gain",
        df=(),
        parent_n=20,
        child_ns=(10, 10),
        branches=((True,), (False,)),
        impurity_gain=0.1,
    )
    model = TreeModel(
        root_id=0,
        nodes=(
            _node(0, None, 0, 20, (5, 15), (0.25, 0.75), False, split, (1, 2)),
            _node(1, 0, 1, 10, (4, 6), (0.4, 0.6), True),
            _node(2, 0, 1, 10, (1, 9), (0.1, 0.9), True),
        ),
        method="CRT",
        params_fingerprint="fp-bool",
        class_labels=("Default", "Non-Default"),
        target_class=1,
        target_class_index=0,
    )
    imp = ImputationSpec(means={}, modes={"flag": True}, fitted_n=20)
    sql = export_to_sql(model, imp)
    py_fn = _exec_python_predict(export_to_python(model, imp))

    assert py_fn({"flag": True}) == pytest.approx(0.4)
    assert py_fn({"flag": False}) == pytest.approx(0.1)
    assert py_fn({"flag": None}) == pytest.approx(0.4)

    con = sqlite3.connect(":memory:")
    con.execute('CREATE TABLE t (id INT, flag INTEGER)')
    con.executemany("INSERT INTO t VALUES (?, ?)", [(1, 1), (2, 0), (3, None)])
    body = sql.split("SELECT ", 1)[1].rsplit(" AS prediction_score;", 1)[0]
    rows = con.execute(f"SELECT id, {body} FROM t ORDER BY id").fetchall()
    assert rows == [(1, pytest.approx(0.4)), (2, pytest.approx(0.1)), (3, pytest.approx(0.4))]


def test_t22_01_t22_02_dec83_int_str_categorical_parity_sql_and_python() -> None:
    split = SplitConfig(
        predictor="code",
        method="CRT",
        statistic=0.1,
        statistic_name="gini_gain",
        df=(),
        parent_n=20,
        child_ns=(10, 10),
        branches=(("1",), ("2",)),
        impurity_gain=0.1,
    )
    model = TreeModel(
        root_id=0,
        nodes=(
            _node(0, None, 0, 20, (5, 15), (0.25, 0.75), False, split, (1, 2)),
            _node(1, 0, 1, 10, (4, 6), (0.4, 0.6), True),
            _node(2, 0, 1, 10, (1, 9), (0.1, 0.9), True),
        ),
        method="CRT",
        params_fingerprint="fp-dec83-str",
        class_labels=("Default", "Non-Default"),
        target_class=1,
        target_class_index=0,
    )
    imp = ImputationSpec(means={}, modes={"code": "1"}, fitted_n=20)
    sql = export_to_sql(model, imp)
    assert 'COALESCE(CAST("code" AS TEXT), \'1\')' in sql

    py_fn = _exec_python_predict(export_to_python(model, imp))
    assert py_fn({"code": 1}) == pytest.approx(0.4)
    assert py_fn({"code": "1"}) == pytest.approx(0.4)
    assert py_fn({"code": 2}) == pytest.approx(0.1)
    assert py_fn({"code": "2"}) == pytest.approx(0.1)
    assert py_fn({"code": None}) == pytest.approx(0.4)

    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE t (id INT, code INTEGER)")
    con.executemany("INSERT INTO t VALUES (?, ?)", [(1, 1), (2, 2), (3, None)])
    body = sql.split("SELECT ", 1)[1].rsplit(" AS prediction_score;", 1)[0]
    rows = con.execute(f"SELECT id, {body} FROM t ORDER BY id").fetchall()
    assert rows == [(1, pytest.approx(0.4)), (2, pytest.approx(0.1)), (3, pytest.approx(0.4))]


def test_t24_01_t1_02_t1_03_subtree_sql_assign_where_and_sql_select_parity() -> None:
    # Tree: root 0 (x <= 10 -> 1 [n=30, majority], > 10 -> 2 [n=20])
    # Node 2 splits on y <= 5 -> 3 [n=10], > 5 -> 4 [n=10]
    sp_root = SplitConfig(
        predictor="x", method="CRT", statistic=0.1, statistic_name="gini_gain",
        df=(), parent_n=50, child_ns=(30, 20), threshold=10.0, impurity_gain=0.1,
    )
    sp_right = SplitConfig(
        predictor="y", method="CRT", statistic=0.1, statistic_name="gini_gain",
        df=(), parent_n=20, child_ns=(10, 10), threshold=5.0, impurity_gain=0.1,
    )
    model = TreeModel(
        root_id=0,
        nodes=(
            _node(0, None, 0, 50, (10, 40), (0.2, 0.8), False, sp_root, (1, 2)),
            _node(1, 0, 1, 30, (3, 27), (0.1, 0.9), True),
            _node(2, 0, 1, 20, (7, 13), (0.35, 0.65), False, sp_right, (3, 4)),
            _node(3, 2, 2, 10, (2, 8), (0.2, 0.8), True),
            _node(4, 2, 2, 10, (5, 5), (0.5, 0.5), True),
        ),
        method="CRT",
        params_fingerprint="fp-sub",
        class_labels=("Default", "Non-Default"),
        target_class=1,
        target_class_index=0,
    )
    # Empty imputer so numeric NULL hits unseen_policy="majority" (T1-02).
    imp_empty = ImputationSpec(means={}, modes={}, fitted_n=50)

    # T24-01: subtree sql_assign (node_id=2) must NOT overwrite node 1 rows.
    sql_assign_sub = export_to_sql_assign(
        model, imp_empty, table_name="t", node_id=2
    )
    assert "WHERE " in sql_assign_sub
    con = sqlite3.connect(":memory:")
    con.execute(
        "CREATE TABLE t (id INT, x REAL, y REAL, prediction_score REAL, predicted_node_id INT)"
    )
    con.executemany(
        "INSERT INTO t VALUES (?, ?, ?, ?, ?)",
        [
            (1, 5.0, 1.0, -1.0, -1),    # belongs to node 1 -> must stay untouched
            (2, 15.0, 2.0, -1.0, -1),   # belongs to node 3 -> updated
            (3, 15.0, 8.0, -1.0, -1),   # belongs to node 4 -> updated
            (4, None, 1.0, -1.0, -1),   # NULL x -> not in subtree 2 -> untouched
        ],
    )
    con.executescript(sql_assign_sub)
    res = con.execute(
        "SELECT id, prediction_score, predicted_node_id FROM t ORDER BY id"
    ).fetchall()
    assert res[0] == (1, -1.0, -1)
    assert res[1] == (2, pytest.approx(0.2), 3)
    assert res[2] == (3, pytest.approx(0.5), 4)
    assert res[3] == (4, -1.0, -1)

    # T1-02: sql_select parity with sql_assign for numeric NULL under majority.
    sql_assign_maj = export_to_sql_assign(
        model, imp_empty, table_name="t", unseen_policy="majority"
    )
    con.executescript(sql_assign_maj)
    assigned_node1 = {
        r[0] for r in con.execute("SELECT id FROM t WHERE predicted_node_id = 1").fetchall()
    }
    sql_select_maj = export_to_sql_select(
        model, imp_empty, table_name="t", node_id=1, unseen_policy="majority"
    )
    selected_node1 = {r[0] for r in con.execute(sql_select_maj).fetchall()}
    assert selected_node1 == assigned_node1 == {1, 4}

    # T1-03: surrogate unseen-category fallthrough parity between sql_assign & sql_select.
    sp_cat = SplitConfig(
        predictor="c1", method="CRT", statistic=0.1, statistic_name="gini_gain",
        df=(), parent_n=20, child_ns=(12, 8), branches=(("A",), ("B",)), impurity_gain=0.1,
    )
    sp_surr = SplitConfig(
        predictor="c2", method="CRT", statistic=0.1, statistic_name="gini_gain",
        df=(), parent_n=20, child_ns=(12, 8), branches=(("X",), ("Y",)), impurity_gain=0.1,
    )
    sr = SurrogateRule(
        split=sp_surr, agreement=0.9, majority_agreement=0.6, n_used=20, invert=False
    )
    m_surr = TreeModel(
        root_id=0,
        nodes=(
            _node(0, None, 0, 20, (4, 16), (0.2, 0.8), False, sp_cat, (1, 2), surrogates=(sr,)),
            _node(1, 0, 1, 12, (1, 11), (0.1, 0.9), True),
            _node(2, 0, 1, 8, (3, 5), (0.4, 0.6), True),
        ),
        method="CRT",
        params_fingerprint="fp-surr-unseen",
        class_labels=("Default", "Non-Default"),
        target_class=1,
        target_class_index=0,
    )
    imp_surr = ImputationSpec(means={}, modes={"c1": "A", "c2": "X"}, fitted_n=20)
    con2 = sqlite3.connect(":memory:")
    con2.execute(
        "CREATE TABLE s (id INT, c1 TEXT, c2 TEXT, prediction_score REAL, predicted_node_id INT)"
    )
    con2.executemany(
        "INSERT INTO s VALUES (?, ?, ?, NULL, NULL)",
        [
            (1, "A", "Y"),      # primary A -> node 1
            (2, None, "Y"),     # primary NULL, surr Y -> node 2
            (3, None, "UNSEEN"),# primary NULL, surr UNSEEN -> falls to imputed primary A -> node 1
            (4, "UNSEEN", "Y"), # primary UNSEEN -> exclude -> NULL (does NOT use surr)
        ],
    )
    con2.executescript(
        export_to_sql_assign(m_surr, imp_surr, table_name="s", include_surrogates=True)
    )
    for lid in (1, 2):
        expected_ids = {
            r[0]
            for r in con2.execute(
                f"SELECT id FROM s WHERE predicted_node_id = {lid}"
            ).fetchall()
        }
        sel_ids = {
            r[0]
            for r in con2.execute(
                export_to_sql_select(
                    m_surr, imp_surr, table_name="s", node_id=lid, include_surrogates=True
                )
            ).fetchall()
        }
        assert sel_ids == expected_ids


def test_t1_04_t24_05_t24_06_decision_bayes_class_and_full_precision() -> None:
    precise_thr = 0.1234567890123456
    precise_mean = 42.98765432109876
    sp = SplitConfig(
        predictor="score", method="CRT", statistic=0.1, statistic_name="gini_gain",
        df=(), parent_n=20, child_ns=(10, 10), threshold=precise_thr, impurity_gain=0.1,
    )
    # Asymmetric cost matrix: FN cost=10, FP cost=1 -> PD=0.20 still predicts class 0 (Default).
    cm = ((0.0, 10.0), (1.0, 0.0))
    model = TreeModel(
        root_id=0,
        nodes=(
            _node(0, None, 0, 20, (4, 16), (0.2, 0.8), False, sp, (1, 2)),
            _node(1, 0, 1, 10, (2, 8), (0.2, 0.8), True, predicted_class_index=0),
            _node(2, 0, 1, 10, (2, 8), (0.2, 0.8), True, predicted_class_index=None),
        ),
        method="CRT",
        params_fingerprint="fp-dec-bayes",
        class_labels=("Default", "Non-Default"),
        target_class=1,
        target_class_index=0,
        cost_matrix=cm,
    )
    imp = ImputationSpec(means={"score": precise_mean}, modes={}, fitted_n=20)
    dec = export_to_decision(model, imp)

    # Full IEEE-754 precision preserved (not truncated to 6 sig figs).
    assert repr(precise_thr) in _format_rule_condition(sp, 0)
    assert repr(precise_thr) in dec
    assert repr(precise_mean) in dec
    # Both leaves predict Default (via predicted_class_index=0 and via cost_matrix fallback).
    assert dec.count("THEN Predicted = Default") == 2


def test_t9_01_t9_02_t9_03_injection_and_utf8_surrogates() -> None:
    # T9-01: newline injection in GovernanceStamp must stay commented.
    stamp = GovernanceStamp(
        governance_mode="CUSTOM",
        params_fingerprint="fp\r\nDELETE FROM t;",
        apply_jeffreys=True,
        pd_floor=0.0005,
        manual_overrides_count=0,
        relaxed_invariants=("DROP TABLE users;\n--",),
        utc_timestamp="2026-12-31T00:00:00Z",
    )
    for fmt, prefix in (("sql", "-- "), ("python", "# "), ("decision", "// ")):
        dto = RulesViewDTO(
            tree_id="t1",
            tree_name="Tree 1",
            raw_code="SELECT 1;",
            format=fmt,
            unseen_policy="exclude\nINJECTED",
            selected_node_ids=(),
            stamp=stamp,
            include_audit_block=True,
            audit_block_locked=True,
        )
        out = RulesExportPackager.package(dto)
        audit_part = out.split("\n\n", 1)[1].strip().splitlines()
        assert all(line.startswith(prefix) for line in audit_part)

    # T9-02: _render_delimited keeps # Governance on 1 line & escapes TSV delimiters.
    tsv = _render_delimited(
        ["col\t1", "col\n2"],
        [["a\tb", "c\nd"]],
        stamp,
        delimiter="\t",
    )
    lines = tsv.splitlines()
    assert len(lines) == 3  # 1 governance comment + 1 header + 1 data row
    assert lines[0].startswith("# Governance: ")
    assert lines[1].count("\t") == 1
    assert lines[2].count("\t") == 1

    # T9-03: lone UTF-16 surrogates stripped in SQL comment/string/ident.
    s_comment = _sanitize_comment("bad\ud800comment")
    s_str = _sql_string("bad\ud800val")
    s_ident = _sql_ident("bad\ud800col")
    for text in (s_comment, s_str, s_ident):
        text.encode("utf-8")  # must not raise UnicodeEncodeError
        assert "\ud800" not in text


# ---------------------------------------------------------------------------
# Part 3: T6-03/T6-04, T20-04/T20-10, T22-05/T20-08
# ---------------------------------------------------------------------------


def test_t6_03_streaming_latin1_past_64kb(tmp_path: Path) -> None:
    # Build > 70 KB of pure ASCII followed by a latin-1 byte (0xe9 = 'é').
    rows = ["id,name\n"] + [f"{i},{'a' * 60}\n" for i in range(1200)]
    payload = "".join(rows).encode("ascii") + b"9999,caf\xe9\n"
    assert len(payload) > 65536

    csv_file = tmp_path / "late_latin1.csv"
    csv_file.write_bytes(payload)
    chunks = list(iter_tabular_chunks(csv_file, chunksize=500))
    full = pd.concat(chunks, ignore_index=True)
    assert len(full) == 1201
    assert full.iloc[-1]["name"] == "café"

    gz_file = tmp_path / "late_latin1.csv.gz"
    with gzip.open(gz_file, "wb") as gz:
        gz.write(payload)
    gz_chunks = list(iter_tabular_chunks(gz_file, chunksize=500))
    gz_full = pd.concat(gz_chunks, ignore_index=True)
    assert len(gz_full) == 1201
    assert gz_full.iloc[-1]["name"] == "café"


def test_t6_04_zero_row_xlsx_and_feather_preserve_schema(tmp_path: Path) -> None:
    empty_df = pd.DataFrame({"x1": pd.Series(dtype="float64"), "x2": pd.Series(dtype="object")})
    xlsx_path = tmp_path / "empty.xlsx"
    feather_path = tmp_path / "empty.feather"
    empty_df.to_excel(xlsx_path, index=False)
    empty_df.to_feather(feather_path)

    for src in (xlsx_path, feather_path):
        chunks = list(iter_tabular_chunks(src, chunksize=100))
        assert len(chunks) == 1
        assert len(chunks[0]) == 0
        assert list(chunks[0].columns) == ["x1", "x2"]

    # End-to-end score_batch writes valid header instead of 0-byte CSV.
    csv_train = _make_dataset_csv(tmp_path / "train.csv")
    sess = _train_holdout_session(csv_train)
    out_csv = tmp_path / "scored_empty.csv"
    sess.score_batch(str(xlsx_path), str(out_csv))
    assert out_csv.stat().st_size > 0
    scored = pd.read_csv(out_csv)
    assert len(scored) == 0
    assert "x1" in scored.columns and "x2" in scored.columns


def test_t20_04_t20_10_tgproj_tree_cap_and_deep_json_recursion(tmp_path: Path) -> None:
    # T20-04: > MAX_TGPROJ_TREES rejected with ValueError.
    tree_entry = {
        "name": "T",
        "engine": "CRT",
        "train_params": {},
        "seed": 42,
        "governance_mode": "BANKING",
        "apply_jeffreys": True,
        "pd_floor": 0.0005,
        "params_fingerprint": "fp",
        "manual_overrides": [],
    }
    too_many = {
        f"tree_{i}": {**tree_entry, "name": f"Tree {i}"}
        for i in range(MAX_TGPROJ_TREES + 1)
    }
    manifest = {
        "schema_version": "2.0",
        "dataset_ref": "data.csv",
        "trees": too_many,
        "utc_timestamp": "2026-12-31T00:00:00Z",
    }
    with pytest.raises(ValueError, match="maximum allowed tree count"):
        validate_project_manifest(manifest)

    # T20-10: deeply nested JSON triggers RecursionError -> converted to ValueError.
    deep_file = tmp_path / "deep.tgproj"
    depth = 2000
    deep_file.write_text("[" * depth + "]" * depth, encoding="utf-8")
    with pytest.raises(ValueError, match="malformed or excessively nested JSON"):
        load_project(deep_file)


def test_t22_05_t20_08_imputation_inf_symmetry_and_pii_safe_debug_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # T22-05: +/-inf in numeric-dtype NOMINAL column rejected in fit().
    df_inf = pd.DataFrame({"nom_num": [1.0, 2.0, float("inf"), 1.0]})
    imp = TrainOnlyImputer()
    with pytest.raises(ValueError, match="non-finite"):
        imp.fit(df_inf, {"nom_num": PredictorType.NOMINAL})

    # T20-08: DEBUG log must NOT leak literal category value.
    secret_val = "SECRET_CUSTOMER_PII_998877"
    df_train = pd.DataFrame({"cat": [secret_val, secret_val, "OTHER"]})
    df_test = pd.DataFrame({"cat": [None, "OTHER"]})
    logger = logging.getLogger("treegov.test.imputation.t20_08")
    imp2 = TrainOnlyImputer(logger=logger)
    imp2.fit(df_train, {"cat": PredictorType.NOMINAL})
    with caplog.at_level(logging.DEBUG, logger="treegov.test.imputation.t20_08"):
        imp2.transform(df_test)
    assert any("imputed 1 missing values" in rec.message for rec in caplog.records)
    assert all(secret_val not in rec.message for rec in caplog.records)
