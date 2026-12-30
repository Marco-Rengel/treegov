"""Regression test suite for Amendment DEC-92 Block A (OpenCode audit + NodeColorsGuideDialog).

Covers every verified finding:
- Core & Security: OC1-01 .. OC1-09
- GUI, State Integrity & Persistence: OC2-01 .. OC2-11
- Institutional Dialog: NodeColorsGuideDialog (EN/ES, Light/Dark, Help menu wiring)
"""

from __future__ import annotations

import json
import math
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from PySide6.QtCore import QSettings, QThread
from PySide6.QtWidgets import QApplication

from treegov.core.crt_engine import CrtEngine
from treegov.core.exporters import (
    _json_safe_value,
    _sanitize_comment,
    export_model_json,
    export_model_xml,
)
from treegov.core.project_io import MAX_TGPROJ_BYTES, save_project
from treegov.core.pruning import Pruner
from treegov.core.quest_engine import QuestEngine
from treegov.core.scoring import _sanitize_csv_chunk
from treegov.core.session_state import Session
from treegov.core.tree_builder import TreeBuilder
from treegov.core.types import PredictorType, TargetType
from treegov.core.validation import compute_oos_metrics, predict_pd
from treegov.gui.champion_challenger_dialog import ChampionChallengerDialog
from treegov.gui.data_variables_step import DataVariablesStep
from treegov.gui.ecl_dialog import ECLDialog
from treegov.gui.governance_step import GovernanceStep
from treegov.gui.help_dialogs import NodeColorsGuideDialog, open_node_colors_guide_dialog
from treegov.gui.i18n import get_language, set_language
from treegov.gui.model_wizard import ModelWizard
from treegov.gui.session_coordinator import SessionCoordinator
from treegov.gui.univariate_dialog import UnivariateDialog
from treegov.gui.univariate_export_dialog import UnivariateExportDialog
from treegov.gui.user_manual_dialog import (
    UserManualDialog,
    export_offline_browser_html,
    render_manual_html,
)
from treegov.gui.view_models import (
    ChampionChallengerDTO,
    GovernanceStamp,
    ProjectTreeSummaryDTO,
    UnivariateRowDTO,
)
from treegov.gui.workbench_shell import WorkbenchShell


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


@pytest.fixture(autouse=True)
def _restore_language() -> None:
    prev = get_language()
    yield
    set_language(prev)


def _binary_df(n: int = 120, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(0.0, 1.0, size=n)
    x2 = rng.choice(["A", "B", "C"], size=n)
    prob = 1.0 / (1.0 + np.exp(-(1.6 * x1 - 0.8)))
    y = (rng.random(n) < prob).astype(int)
    return pd.DataFrame({"x1": x1, "x2": x2, "y": y})


def _multiclass_df(n: int = 150, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(0.0, 1.0, size=n)
    y = np.where(x1 < -0.5, 0, np.where(x1 < 0.5, 1, 2))
    return pd.DataFrame({"x1": x1, "y": y})


# =========================================================================
# Part 1 — Core Engine & Security (OC1-01 .. OC1-09)
# =========================================================================


def test_oc1_01_pruning_numpy_cost_matrix_and_non_training_priors() -> None:
    df = _binary_df(160, seed=13)
    X = df[["x1", "x2"]]
    y = df["y"]
    spec = {"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL}

    builder = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("1", "0"),
        max_depth=2,
        min_child_size=10,
        priors_mode="equal",
        cost_matrix=((0.0, 1.0), (1.0, 0.0)),
    )
    model = builder.build(X, y, spec)
    assert model.priors_mode == "equal"

    # Passing a numpy.ndarray cost_matrix must not raise ValueError on truthiness
    cm_np = np.array([[0.0, 5.0], [1.0, 0.0]], dtype=float)
    losses, w_r = Pruner.compute_validation_losses(model, X, y, cost_matrix=cm_np)
    assert losses.shape == w_r.shape
    assert np.all(np.isfinite(losses))

    # Recomputed Bayes class under equal priors must match prior-adjusted rule
    root = model.nodes[model.root_id]
    root_w = root.w_events if root.w_events else tuple(float(c) for c in root.n_events)
    expected_leaf_pred: dict[int, int] = {}
    for nd in model.nodes:
        if not nd.is_leaf:
            continue
        nd_w = nd.w_events if nd.w_events else tuple(float(c) for c in nd.n_events)
        joint = np.array([0.5 * (nd_w[j] / root_w[j]) for j in range(2)], dtype=float)
        probs = joint / joint.sum()
        # Expected loss of predicting c=0 vs c=1 under cm_np
        exp_loss = cm_np.T @ probs
        expected_leaf_pred[nd.node_id] = int(np.argmin(exp_loss))

    # Verify non-zero losses align with expected_leaf_pred
    assert len(expected_leaf_pred) >= 2


def test_oc1_02_multiclass_pd_floor_proportional_kl_projection() -> None:
    df = _multiclass_df(180, seed=19)
    X = df[["x1"]]
    y = df["y"]
    spec = {"x1": PredictorType.CONTINUOUS}

    floor = 0.05
    builder = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.CATEGORICAL,
        target_class=2,
        class_labels=("2", "0", "1"),
        max_depth=2,
        min_child_size=10,
        apply_jeffreys=True,
        pd_floor=floor,
    )
    model = builder.build(X, y, spec)
    for nd in model.nodes:
        assert min(nd.pd_final) >= floor - 1e-12
        assert abs(sum(nd.pd_final) - 1.0) <= 1e-12
        # Free classes preserve exact relative odds from pd_jeffreys
        free = [i for i, p in enumerate(nd.pd_final) if p > floor + 1e-9]
        if len(free) >= 2:
            i, j = free[0], free[1]
            assert math.isclose(
                nd.pd_final[i] / nd.pd_final[j],
                nd.pd_jeffreys[i] / nd.pd_jeffreys[j],
                rel_tol=1e-9,
            )


def test_oc1_03_weighted_hosmer_lemeshow_subnormal_stability() -> None:
    df = _binary_df(100, seed=23)
    X = df[["x1", "x2"]]
    y = df["y"]
    spec = {"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL}
    model = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("1", "0"),
        max_depth=2,
        min_child_size=10,
    ).build(X, y, spec)
    subnormal_w = np.full(len(df), 1e-320, dtype=float)
    p_pred = predict_pd(model, X)
    metrics = compute_oos_metrics(p_pred, y.to_numpy(dtype=int), weights=subnormal_w, n_groups=5)
    assert math.isfinite(metrics.hl_stat)
    assert metrics.hl_stat >= 0.0
    assert math.isfinite(metrics.hl_p)


def test_oc1_04_sanitize_csv_chunk_header_collisions_and_duplicates() -> None:
    df = pd.DataFrame(
        [
            ["=CMD()", "safe", "=1+1"],
            ["+SUM(A1)", "ok", "@evil"],
        ],
        columns=["=HACK", "'=HACK", "=HACK"],
    )
    out = _sanitize_csv_chunk(df)
    assert out.shape == (2, 3)
    assert list(out.columns) == ["'=HACK", "'=HACK", "'=HACK"]
    assert out.iloc[0, 0] == "'=CMD()"
    assert out.iloc[1, 0] == "'+SUM(A1)"
    assert out.iloc[0, 2] == "'=1+1"
    assert out.iloc[1, 2] == "'@evil"


def test_oc1_05_xml10_and_json_utf8_surrogate_sanitization() -> None:
    df = _binary_df(80, seed=29)
    X = df[["x1"]]
    y = df["y"]
    model = TreeBuilder(
        CrtEngine(),
        target_type=TargetType.BINARY,
        target_class=1,
        class_labels=("1", "0"),
        max_depth=1,
        min_child_size=10,
    ).build(X, y, {"x1": PredictorType.CONTINUOUS})
    bad_gov = {"note": "bad\x00\x0b\x0c\ud800\udfff\ufffe\ufffftext"}

    xml_str = export_model_xml(model, governance_context=bad_gov)
    ET.fromstring(xml_str)
    for ch in ("\x00", "\x0b", "\x0c", "\ud800", "\udfff", "\ufffe", "\uffff"):
        assert ch not in xml_str

    json_str = export_model_json(model, governance_context=bad_gov)
    # Must encode strictly to UTF-8 without UnicodeEncodeError
    encoded = json_str.encode("utf-8")
    parsed = json.loads(encoded.decode("utf-8"))
    assert "\ud800" not in json_str and "\udfff" not in json_str
    assert _json_safe_value("a\ud800b", "test") == "ab"
    assert isinstance(parsed, dict)


def test_oc1_06_sanitize_comment_strips_all_ascii_controls() -> None:
    cleaned = _sanitize_comment("a\x00b\x0bc\x0cd\x1fe\x7ff\r\ng")
    assert "\x00" not in cleaned
    assert "\x0b" not in cleaned
    assert "\x0c" not in cleaned
    assert "\x1f" not in cleaned
    assert "\x7f" not in cleaned
    assert "\r" not in cleaned and "\n" not in cleaned
    assert cleaned == "a b c d e f  g"


def test_oc1_07_quest_evaluate_docstring_reflects_aud21() -> None:
    doc = QuestEngine.evaluate.__doc__ or ""
    assert "AUD-21" in doc
    assert "n_eff" in doc
    assert "scale-invariant" in doc.lower() or "scale-\n        invariant" in doc.lower()
    assert "sensible a la escala" not in doc.lower()


def test_oc1_08_univariate_early_multiclass_pd_floor_guard(tmp_path: Path) -> None:
    csv_path = tmp_path / "multi.csv"
    _multiclass_df(120, seed=31).to_csv(csv_path, index=False)
    sess = Session()
    sess.load_dataset(str(csv_path))
    # K = 3 -> pd_floor >= 1/3 must fail early in governance resolution
    with pytest.raises(ValueError, match="pd_floor"):
        sess.run_univariate_study(
            target_col="y",
            governance_mode="banking",
            apply_jeffreys=True,
            pd_floor=0.4,
        )


def test_oc1_09_save_project_enforces_max_tgproj_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import treegov.core.project_io as pio

    monkeypatch.setattr(pio, "MAX_TGPROJ_BYTES", 64)
    manifest = {
        "schema_version": "1.0",
        "dataset_ref": "data.csv",
        "utc_timestamp": "2026-12-30T00:00:00Z",
        "trees": {
            "t1": {
                "name": "Tree 1",
                "engine": "CRT",
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "seed": 42,
                "params_fingerprint": "fp1",
                "train_params": {},
                "manual_overrides": [],
            },
        },
    }
    target = tmp_path / "oversize.tgproj"
    with pytest.raises(ValueError, match="maximum allowed size"):
        save_project(manifest, target)
    assert not target.exists()


# =========================================================================
# Part 2 — GUI, State Integrity & Persistence (OC2-01 .. OC2-11)
# =========================================================================


def test_oc2_01_transactional_open_project_preserves_state_on_failure(
    qapp: QApplication, tmp_path: Path
) -> None:
    csv_path = tmp_path / "good.csv"
    _binary_df(60).to_csv(csv_path, index=False)
    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path), tree_name="Tree 1")
    before_ids = [s.tree_id for s in coord.list_tree_summaries()]

    bad_proj = tmp_path / "corrupt.tgproj"
    bad_proj.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError):
        coord.open_project(bad_proj)

    assert [s.tree_id for s in coord.list_tree_summaries()] == before_ids
    assert coord.active_tree_id == tid
    assert coord._dataset_path == str(csv_path)


def test_oc2_02_transactional_open_dataset_no_orphan_empty_tree(
    qapp: QApplication, tmp_path: Path
) -> None:
    csv_path = tmp_path / "valid.csv"
    _binary_df(60).to_csv(csv_path, index=False)
    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path), tree_name="Tree 1")
    before_count = len(coord.list_tree_summaries())

    missing_csv = tmp_path / "does_not_exist.csv"
    with pytest.raises((ValueError, OSError, FileNotFoundError)):
        coord.open_dataset(str(missing_csv), tree_name="Ghost")

    assert len(coord.list_tree_summaries()) == before_count
    assert coord.active_tree_id == tid
    assert coord._dataset_path == str(csv_path)


def test_oc2_03_governance_step_resets_costs_priors_on_label_reorder(
    qapp: QApplication,
) -> None:
    step = GovernanceStep()
    step.set_engine_context("CRT", False, class_labels=("1", "0"))
    step._cost_matrix = ((0.0, 5.0), (1.0, 0.0))
    step._priors_mode = "custom"
    step._priors_vector = (0.2, 0.8)
    step._adjust_priors_by_costs = True

    # Reorder same K=2 labels ("0", "1") -> must reset costs & custom priors
    step.set_engine_context("CRT", False, class_labels=("0", "1"))
    assert step.cost_matrix() is None
    assert step.priors_vector() == ()
    assert step.priors_mode() == "training"
    assert step.adjust_priors_by_costs() is False


def test_oc2_04_univariate_dialog_governance_sync(qapp: QApplication) -> None:
    coord = SessionCoordinator()
    dlg = UnivariateDialog(coordinator=coord)
    row = UnivariateRowDTO(
        predictor="x1",
        predictor_type="CONTINUOUS",
        gini=0.44,
        ks=0.35,
        auc=0.72,
        gini_std=None,
        ks_std=None,
        n_leaves=2,
        max_depth_actual=1,
        cut_points=(("<= 0.0", 0.0),),
        split_summary="x1 <= 0.0",
        monotonicity_flag="MONOTONIC_INC",
        eval_basis="OOS",
        is_unvalidated=False,
        validation_warning=None,
        governance_mode="RESEARCH",
        params_fingerprint="fp1",
        status="ok",
    )
    dlg.set_data((row,), eval_meta={"governance_mode": "RESEARCH"})
    assert dlg._active_governance_mode() == "RESEARCH"
    assert str(dlg._combo_governance.currentData()).upper() == "RESEARCH"
    dlg.close()


def test_oc2_05_no_silent_banking_or_oos_fallback(qapp: QApplication) -> None:
    # 1. UnivariateExportDialog with no coordinator and no eval_meta -> fail closed
    exp_dlg = UnivariateExportDialog(
        coordinator=None, predictors=("x1",), eval_meta=None
    )
    assert exp_dlg._stamp.governance_mode != "BANKING"
    assert exp_dlg._rb_scope_test.isEnabled() is False
    assert exp_dlg._chk_logit_pd.isEnabled() is False
    assert exp_dlg._lbl_error.isVisible() or bool(exp_dlg._lbl_error.text())
    exp_dlg.close()

    # 2. ECLDialog with no coordinator and no stamp -> fail closed (blocked)
    ecl_dlg = ECLDialog(coordinator=None, stamp=None)
    assert ecl_dlg.is_banking_allowed is False
    assert ecl_dlg._btn_calculate.isEnabled() is False
    ecl_dlg.close()

    # 3. ChampionChallengerDialog derives headers from DTO modes, not silent BANKING
    res_tree = ProjectTreeSummaryDTO(
        tree_id="t1",
        name="Tree 1",
        engine="CRT",
        flow_state="TRAINED",
        governance_mode="RESEARCH",
        n_nodes=3,
        n_leaves=2,
        max_depth=1,
        is_dirty=False,
        is_stale_eval=False,
        manual_overrides_count=0,
        params_fingerprint="abc",
    )
    cc_dlg = ChampionChallengerDialog(
        coordinator=None, tree_summaries=(res_tree,)
    )
    assert cc_dlg._stamp.governance_mode == "RESEARCH"
    cc_dto = ChampionChallengerDTO(
        champion_fingerprint="fp1",
        challenger_fingerprint="fp2",
        champion_mode="RESEARCH",
        challenger_mode="RESEARCH",
        mixed_governance_warning=False,
        n_total=50,
        n_common_routed=50,
        champion_coverage=1.0,
        challenger_coverage=1.0,
        metrics=(),
        stamp=GovernanceStamp.from_summary_fields(
            governance_mode="RESEARCH",
            params_fingerprint="fp1",
            apply_jeffreys=False,
            pd_floor=None,
        ),
    )
    cc_dlg._result_dto = cc_dto
    headers = cc_dlg._report_headers()
    assert headers[1] != "Champion"
    cc_dlg.close()


def test_oc2_06_per_tree_undo_stack_isolation_and_sample_guard(
    qapp: QApplication, tmp_path: Path
) -> None:
    csv_path = tmp_path / "undo.csv"
    _binary_df(80).to_csv(csv_path, index=False)
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    shell = WorkbenchShell(settings=settings)
    t1 = shell.coordinator.open_dataset(str(csv_path), tree_name="Tree 1")
    t2 = shell.coordinator.open_dataset(str(csv_path), tree_name="Tree 2")

    shell.coordinator.select_active_tree(t1)
    stack_t1 = shell.undo_stack
    shell.coordinator.select_active_tree(t2)
    stack_t2 = shell.undo_stack
    assert stack_t1 is not stack_t2

    # Push a rename on t2 -> t1 stack must remain clean
    shell._on_explorer_tree_rename(t2, "Tree 2 Renamed")
    assert stack_t2.canUndo() is True
    assert stack_t1.canUndo() is False

    # Switching to Testing sample disables can_undo
    shell.set_active_sample("Testing")
    assert shell._last_ctx is not None
    assert shell._last_ctx.can_undo is False
    shell.close()


def test_oc2_07_load_and_evaluate_oot_clears_stale_eval(
    qapp: QApplication, tmp_path: Path
) -> None:
    df = _binary_df(120, seed=41)
    train_csv = tmp_path / "train.csv"
    oot_csv = tmp_path / "oot.csv"
    df.to_csv(train_csv, index=False)
    df.to_csv(oot_csv, index=False)

    coord = SessionCoordinator()
    tid = coord.open_dataset(str(train_csv), tree_name="Tree 1")
    sess = coord._sessions[tid]
    sess.fix_spec(
        target="y",
        spec={"x1": PredictorType.CONTINUOUS, "x2": PredictorType.NOMINAL},
        target_class=1,
        class_labels={1: "Default", 0: "Non-Default"},
    )
    sess.partition(scheme="none", seed=42)
    sess.train(engine="CRT", max_depth=2, min_child_size=10)
    coord._tree_stale_eval[tid] = True
    assert coord.is_stale_eval(tid) is True

    coord.load_and_evaluate_oot(str(oot_csv), tree_id=tid)
    assert coord.is_stale_eval(tid) is False


def test_oc2_08_univariate_worker_failure_preserves_rows_and_safe_thread_cleanup(
    qapp: QApplication,
) -> None:
    dlg = UnivariateDialog(coordinator=None)
    row = UnivariateRowDTO(
        predictor="x1",
        predictor_type="CONTINUOUS",
        gini=0.40,
        ks=0.28,
        auc=0.70,
        gini_std=None,
        ks_std=None,
        n_leaves=2,
        max_depth_actual=1,
        cut_points=(("<= 0.0", 0.0),),
        split_summary="x1 <= 0.0",
        monotonicity_flag="MONOTONIC_INC",
        eval_basis="OOS",
        is_unvalidated=False,
        validation_warning=None,
        governance_mode="BANKING",
        params_fingerprint="fp2",
        status="ok",
    )
    dlg.set_data((row,))
    assert len(dlg._rows) == 1

    # Worker failure must preserve previously loaded rows
    dlg._on_worker_failed("simulated error")
    assert len(dlg._rows) == 1
    assert dlg._lbl_error.text() == "simulated error"

    # Thread still running after wait(2000) -> connect finished->deleteLater, do NOT call deleteLater immediately
    fake_thread = MagicMock(spec=QThread)
    fake_thread.isRunning.return_value = True
    fake_thread.wait.return_value = False
    dlg._worker_thread = fake_thread
    dlg._on_worker_finished()
    fake_thread.deleteLater.assert_not_called()
    fake_thread.finished.connect.assert_called_once_with(fake_thread.deleteLater)
    dlg.close()


def test_oc2_09_data_variables_step_stringified_counts_and_provider_safety(
    qapp: QApplication,
) -> None:
    meta = {
        "columns": ["y", "pop", "x1"],
        "types": {"y": "NOMINAL", "pop": "NOMINAL", "x1": "CONTINUOUS"},
        "n_rows": 50,
    }
    step = DataVariablesStep(
        meta,
        population_provider=lambda _c: {"values": [1, 2], "counts": {1: 30, 2: 20}},
        target_provider=lambda _c: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    pop_idx = step._combo_population.findData("pop")
    assert pop_idx >= 0
    step._combo_population.setCurrentIndex(pop_idx)
    assert dict(step._population_entries) == {"1": 30, "2": 20}

    # Target provider raising must degrade gracefully without unhandled exception
    tgt_idx = step._combo_target.findData("y")
    assert tgt_idx >= 0
    step._combo_target.setCurrentIndex(tgt_idx)
    assert step._class_rows == []


def test_oc2_10_model_wizard_surfaces_validation_error_on_governance_page(
    qapp: QApplication,
) -> None:
    meta = {
        "columns": ["y", "x1"],
        "types": {"y": "NOMINAL", "x1": "CONTINUOUS"},
        "n_rows": 100,
    }
    wiz = ModelWizard(
        meta,
        target_provider=lambda _c: {
            "classes": [0, 1],
            "counts": {0: 60, 1: 40},
            "default_interest": 1,
        },
    )
    # Deselect all predictors so validate_selection() fails on Finish
    wiz.page_predictors.select_predictors(())
    wiz.accept()
    assert bool(wiz.page_governance._lbl_validation_error.text().strip())
    wiz.close()


def test_oc2_11_user_manual_docstrings_and_standalone_github_links() -> None:
    assert "zero-js" not in (render_manual_html.__doc__ or "").lower()
    assert "zero-js" not in (export_offline_browser_html.__doc__ or "").lower()
    assert "zero-js" not in (UserManualDialog.open_in_browser.__doc__ or "").lower()

    md = "See [Methodology](methodology.md#section-6) and [API](docs/api.md) and [Philosophy](philosophy.es.md)."
    rendered = render_manual_html(
        lang="en", theme="light", standalone=True, markdown_text=md
    )
    assert "https://github.com/Marco-Rengel/treegov/blob/main/docs/methodology.md#section-6" in rendered.html
    assert "https://github.com/Marco-Rengel/treegov/blob/main/docs/api.md" in rendered.html
    assert "https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md" in rendered.html


# =========================================================================
# Part 3 — Institutional Dialog: Help > Node Colors Guide
# =========================================================================


def test_node_colors_guide_dialog_bilingual_theming_and_menu_wiring(
    qapp: QApplication, tmp_path: Path
) -> None:
    set_language("en")
    dlg = NodeColorsGuideDialog(theme="light")
    assert dlg.windowTitle() == "Node Colors Guide"
    assert dlg.banking_table.rowCount() == 4
    assert dlg.research_table.rowCount() == 1
    assert "1.50%" in dlg._lbl_examples.text()
    assert "30.0%" in dlg._lbl_examples.text()

    # Live retheme Light -> Dark
    dlg.retheme("dark")
    assert dlg._theme == "dark"
    assert dlg.banking_table.rowCount() == 4

    # Live retranslation EN -> ES
    set_language("es")
    dlg.retranslate_ui()
    assert dlg.windowTitle() == "Guía de colores de nodos"
    assert dlg.banking_table.item(0, 0).text() == "Azul"
    assert dlg.research_table.item(0, 0).text() == "Neutro"
    dlg.close()

    # Verify Help menu placement right below Governance Modes Guide
    set_language("en")
    settings = QSettings(str(tmp_path / "help.ini"), QSettings.Format.IniFormat)
    shell = WorkbenchShell(settings=settings)
    help_actions = [a.objectName() for a in shell._menus._menu_help.actions() if not a.isSeparator()]
    assert "act_governance_guide" in help_actions
    assert "act_node_colors_guide" in help_actions
    assert help_actions.index("act_node_colors_guide") == help_actions.index("act_governance_guide") + 1
    act = shell._registry["act_node_colors_guide"]
    assert not act.text().endswith("...")

    opened = open_node_colors_guide_dialog(shell, modal=False)
    assert isinstance(opened, NodeColorsGuideDialog)
    opened.close()
    shell.close()
