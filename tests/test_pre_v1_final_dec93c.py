"""Deterministic regression suite for Amendment DEC-93 Block C (DEC-93C).

Covers all verified findings closed in Block C:
- T16-01 / T16-03: GainsCharts model-PD ordering & authoritative OOS/OOT/multiclass KPI parity
- T17-01 / T25-01: SelectionController.set_selection & Ctrl+Shift+R TerminalRuleDialog
- T17-03 / T25-04: DataViewerV2 pagination preserves active node_ids & sample filter
- T17-02 / T17-04: Transactional run_wizard_pipeline, bool return propagation, Priors/Costs validation
- T8-01 / T8-02 / T8-03 / T15-02: Multi-tree ManualOverrideDialog, per-tree QUndoStack & sample fallback
- T20-01 / T20-07 / T20-09: UnivariateDialog QThread shutdown safety, fail-closed stamps, OOS error logging
- T28-01..04: WCAG 2.1 AA node header contrast, QSS hover/focus rules, ValidationStep progress bar text
- T27-01 / T27-02: i18n exported column prefixes (pd / logit_pd) & tri-state 2x2 fallback labels
- T29-01 / T29-02 / T29-09: Hermetic conftest isolation (TREEGOV_LOG_DIR, QSettings IniFormat, i18n restore)
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QDialog

from treegov.gui._advanced_tabs import CostsTab, PriorsTab
from treegov.gui._shell_interactive_wiring import (
    push_structural_edit,
    refresh_after_edit,
)
from treegov.gui._shell_mrm_wiring import open_manual_override_dialog
from treegov.gui._shell_wiring import (
    apply_wizard_spec,
    open_advanced_options_dialog,
    open_select_terminal_rule_dialog,
)
from treegov.gui.batch_scoring_dialog import BatchScoringDialog
from treegov.gui.data_viewer import DataViewerV2
from treegov.gui.export_utils import export_risk_table
from treegov.gui.gains_charts import GainsCharts
from treegov.gui.gains_risks_panel import (
    GainsRisksPanelV2,
    _dto_to_charts_payload,
)
from treegov.gui.i18n import get_language, set_language, tr, tr_term
from treegov.gui.manual_override_dialog import ManualOverrideDialog
from treegov.gui.node_item import NodeItem
from treegov.gui.selection_controller import SelectionController
from treegov.gui.session_coordinator import SessionCoordinator
from treegov.gui.theme import PALETTES, contrast_ratio
from treegov.gui.univariate_dialog import UnivariateDialog
from treegov.gui.validation_step import ValidationStep
from treegov.gui.view_models import (
    DataPageDTO,
    GainsRisksSnapshotDTO,
    GovernanceStamp,
    NodeViewDTO,
    TreeViewSnapshot,
)
from treegov.gui.workbench_shell import WorkbenchShell


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_stamp(mode: str = "BANKING", fp: str = "abc123") -> GovernanceStamp:
    if mode == "RESEARCH":
        return GovernanceStamp.from_summary_fields(
            governance_mode="RESEARCH",
            params_fingerprint=fp,
            apply_jeffreys=False,
            pd_floor=None,
        )
    if mode == "CUSTOM":
        return GovernanceStamp.from_summary_fields(
            governance_mode="CUSTOM",
            params_fingerprint=fp,
            apply_jeffreys=True,
            pd_floor=None,
        )
    return GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint=fp,
        apply_jeffreys=True,
        pd_floor=0.0005,
    )


def _write_binary_csv(path: Path, n: int = 300, seed: int = 42) -> Path:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(0.0, 1.0, size=n)
    x2 = rng.choice(["A", "B", "C"], size=n)
    logits = 1.6 * x1 + np.where(x2 == "A", 0.9, -0.5)
    probs = 1.0 / (1.0 + np.exp(-logits))
    y = (rng.uniform(0.0, 1.0, size=n) < probs).astype(int)
    df = pd.DataFrame({"x1": x1, "x2": x2, "default": y})
    df.to_csv(path, index=False)
    return path


def _default_spec(scheme: str = "holdout") -> dict[str, object]:
    return {
        "target": "default",
        "predictors": ["x1", "x2"],
        "target_class": 1,
        "class_labels": {1: "Default", 0: "Non-Default"},
        "engine": "CRT",
        "max_depth": 3,
        "min_child_size": 15,
        "scheme": scheme,
        "train_frac": 0.7,
        "seed": 42,
        "apply_jeffreys": True,
        "pd_floor": 0.0005,
    }


def _make_snapshot() -> TreeViewSnapshot:
    stamp = _make_stamp("BANKING")
    nodes = (
        NodeViewDTO(
            node_id=0, parent_id=None, depth=0, child_ids=(1, 2), is_leaf=False,
            n=100, pct_total=1.0, n_events=(20, 80), w_events=(20.0, 80.0),
            event_rates=(0.20, 0.80), class_labels=("Default", "Non-Default"),
            target_class_index=0, predicted_class="Non-Default", gini_impurity=0.32,
            split_feature="x1", split_stat_label=None, edge_label_from_parent="",
            leaf_reason=None, sample_n=None, sample_event_rate=None,
            is_pruned_override=False,
        ),
        NodeViewDTO(
            node_id=1, parent_id=0, depth=1, child_ids=(), is_leaf=True,
            n=50, pct_total=0.5, n_events=(15, 35), w_events=(15.0, 35.0),
            event_rates=(0.30, 0.70), class_labels=("Default", "Non-Default"),
            target_class_index=0, predicted_class="Non-Default", gini_impurity=0.42,
            split_feature=None, split_stat_label=None, edge_label_from_parent="<= 0.0",
            leaf_reason="min_child_size", sample_n=None, sample_event_rate=None,
            is_pruned_override=False,
        ),
        NodeViewDTO(
            node_id=2, parent_id=0, depth=1, child_ids=(), is_leaf=True,
            n=50, pct_total=0.5, n_events=(5, 45), w_events=(5.0, 45.0),
            event_rates=(0.10, 0.90), class_labels=("Default", "Non-Default"),
            target_class_index=0, predicted_class="Non-Default", gini_impurity=0.18,
            split_feature=None, split_stat_label=None, edge_label_from_parent="> 0.0",
            leaf_reason="min_child_size", sample_n=None, sample_event_rate=None,
            is_pruned_override=False,
        ),
    )
    return TreeViewSnapshot(
        tree_id="tree-1", tree_name="Tree 1", active_sample="Training",
        sample_locked=False, root_id=0, nodes=nodes, target_name="default",
        target_type="BINARY", class_labels=("Default", "Non-Default"),
        target_class_index=0, method="CRT", stamp=stamp,
        sample_projection_available=True,
    )


# ---------------------------------------------------------------------------
# 1. T16-01 / T16-03: GainsCharts model-PD ordering & multiclass KPI parity
# ---------------------------------------------------------------------------


def test_t16_01_gains_charts_orders_by_model_pd_not_observed_bad_rate(qapp: QApplication) -> None:
    """On Testing/OOT, segments are ordered by model predicted pd descending, never observed bad_rate."""
    dto = GainsRisksSnapshotDTO(
        tree_id="t1",
        active_sample="Testing",
        gains_by="leaf",
        gains_columns=("label", "pd", "n", "n_bad", "bad_rate"),
        # Intentionally reversed: L1 has higher model pd (0.80) but lower observed bad_rate (0.10);
        # L2 has lower model pd (0.20) but higher observed bad_rate (0.90).
        gains_rows=(
            ("L2", 0.20, 100, 90, 0.90),
            ("L1", 0.80, 100, 10, 0.10),
        ),
        roc_points=(),
        gains_curve=(),
        lift_curve=(),
        confusion_labels=(),
        confusion_matrix=(),
        risk_estimate=None,
        risk_se=None,
        oos_metrics=(),
        cv_folds_summary=(),
        oot_stability=(),
        stale_eval=False,
        stamp=_make_stamp("BANKING"),
    )
    payload = _dto_to_charts_payload(dto)
    assert payload is not None
    rows = payload["rows"]
    assert [r["label"] for r in rows] == ["L1", "L2"]

    charts = GainsCharts()
    charts.set_data(payload)
    # Since model predicted L1 (bad_rate=0.10) before L2 (bad_rate=0.90), AUC must be < 0.5 (negative Gini),
    # NOT outcome-sorted hindsight AUC > 0.5!
    assert charts._kpi_values["auc"] is not None
    assert charts._kpi_values["auc"] < 0.5
    assert charts._kpi_values["gini"] is not None
    assert charts._kpi_values["gini"] < 0.0
    charts.close()


def test_t16_03_gains_charts_displays_authoritative_backend_kpis(qapp: QApplication) -> None:
    """Authoritative backend metrics (e.g. multiclass Hand & Till / weighted binary) match 1:1 on KPI strip."""
    dto = GainsRisksSnapshotDTO(
        tree_id="t1",
        active_sample="Testing",
        gains_by="leaf",
        gains_columns=("label", "pd", "n", "n_bad", "bad_rate"),
        gains_rows=(
            ("L1", 0.70, 50, 35, 0.70),
            ("L2", 0.30, 50, 15, 0.30),
        ),
        roc_points=(),
        gains_curve=(),
        lift_curve=(),
        confusion_labels=("C0", "C1", "C2"),
        confusion_matrix=((20.0, 2.0, 1.0), (3.0, 25.0, 2.0), (1.0, 4.0, 42.0)),
        risk_estimate=None,
        risk_se=None,
        # Authoritative Hand & Till K=3 metrics distinct from binary leaf trapezoid
        oos_metrics=(("gini", 0.6123), ("auc", 0.8062), ("ks", 0.5432)),
        cv_folds_summary=(),
        oot_stability=(),
        stale_eval=False,
        stamp=_make_stamp("BANKING"),
    )
    payload = _dto_to_charts_payload(dto)
    assert payload is not None
    assert payload["gini"] == pytest.approx(0.6123)
    assert payload["auc"] == pytest.approx(0.8062)
    assert payload["ks"] == pytest.approx(0.5432)

    charts = GainsCharts()
    charts.set_data(payload)
    assert charts._kpi_values["gini"] == pytest.approx(0.6123)
    assert charts._kpi_values["auc"] == pytest.approx(0.8062)
    assert charts._kpi_values["ks"] == pytest.approx(0.5432)
    assert "0.612" in charts._kpi_vals["gini"].text()
    assert "0.806" in charts._kpi_vals["auc"].text()
    assert "54.3%" in charts._kpi_vals["ks"].text()
    charts.close()


# ---------------------------------------------------------------------------
# 2. T17-01 / T25-01: SelectionController.set_selection & TerminalRuleDialog
# ---------------------------------------------------------------------------


def test_t17_01_selection_controller_set_selection_atomic(qapp: QApplication) -> None:
    ctrl = SelectionController()
    ctrl.load_snapshot(_make_snapshot())

    emitted: list[tuple[int, ...]] = []
    ctrl.selection_changed.connect(emitted.append)

    ctrl.select_single(0)
    emitted.clear()

    result = ctrl.set_selection([2, 1, 999])
    assert result == (1, 2)
    assert ctrl.selected_ids() == (1, 2)
    assert len(emitted) == 1
    assert emitted[0] == (1, 2)

    # Idempotent call emits nothing
    ctrl.set_selection([1, 2])
    assert len(emitted) == 1


def test_t25_01_open_select_terminal_rule_dialog_no_crash(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    shell = WorkbenchShell()
    try:
        snap = _make_snapshot()
        shell._workspace.render_tree_snapshot(snap)
        shell._workspace.tree_canvas.selection.select_single(0)

        class _FakeDlg:
            def __init__(self, *_a: object, **_kw: object) -> None:
                pass

            def exec(self) -> int:
                return int(QDialog.DialogCode.Accepted)

            def matching_node_ids(self) -> tuple[int, ...]:
                return (1, 2)

        monkeypatch.setattr(
            "treegov.gui._shell_wiring.TerminalRuleSelectionDialog", _FakeDlg
        )
        matched = open_select_terminal_rule_dialog(shell)
        assert matched == (1, 2)
        assert shell._workspace.tree_canvas.selection.selected_ids() == (1, 2)
    finally:
        shell.close()


# ---------------------------------------------------------------------------
# 3. T17-03 / T25-04: DataViewer pagination preserves node_ids & sample
# ---------------------------------------------------------------------------


def test_t17_03_data_viewer_pagination_preserves_node_ids(
    qapp: QApplication, tmp_path: Path
) -> None:
    csv_path = _write_binary_csv(tmp_path / "data.csv", n=300)
    shell = WorkbenchShell()
    try:
        coord = shell.coordinator
        coord.open_dataset(str(csv_path))
        tid = coord.active_tree_id
        assert tid is not None
        assert apply_wizard_spec(shell, tid, _default_spec("holdout")) is True

        snap = coord.get_tree_snapshot(tid)
        leaf_id = next(nd.node_id for nd in snap.nodes if nd.is_leaf)

        # Load page 1 filtered to a specific leaf node
        p1 = coord.get_data_page(tid, node_ids=(leaf_id,), sample="Training", offset=0, limit=10)
        shell._workspace.data_viewer.set_page(p1)
        assert shell._workspace.data_viewer.current_node_ids() == (leaf_id,)
        assert shell._workspace.data_viewer.current_sample() == "Training"

        # Request page 2 via signal (as when user clicks Next)
        shell._workspace.data_viewer.page_requested.emit(10, 10)
        assert shell._workspace.data_viewer.current_node_ids() == (leaf_id,)
        assert shell._workspace.data_viewer._page is not None
        assert shell._workspace.data_viewer._page.offset == 10
    finally:
        shell.close()


# ---------------------------------------------------------------------------
# 4. T17-02 / T17-04: Transactional run_wizard_pipeline & strict validation
# ---------------------------------------------------------------------------


def test_t17_02_transactional_wizard_retrain_and_bool_return(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    csv_path = _write_binary_csv(tmp_path / "data.csv", n=250)
    shell = WorkbenchShell()
    try:
        coord = shell.coordinator
        coord.open_dataset(str(csv_path))
        tid = coord.active_tree_id
        assert tid is not None

        assert apply_wizard_spec(shell, tid, _default_spec("holdout")) is True
        fp_before = coord.get_governance_stamp(tid).params_fingerprint
        assert fp_before

        # Trigger a backend ValueError with invalid priors summing to 2.0
        bad_spec = {
            **_default_spec("holdout"),
            "priors_mode": "custom",
            "priors_vector": (1.2, 0.8),
        }
        assert apply_wizard_spec(shell, tid, bad_spec) is False
        # Existing TRAINED model and fingerprint must be 100% preserved
        assert coord.build_action_context(tid).flow_state == "TRAINED"
        assert coord.get_governance_stamp(tid).params_fingerprint == fp_before

        # Verify open_advanced_options_dialog propagates False on failure
        class _BadAdvDlg:
            def __init__(self, *_a: object, **_kw: object) -> None:
                pass

            def exec(self) -> int:
                return int(QDialog.DialogCode.Accepted)

            def all_params(self) -> dict[str, object]:
                return {"priors_mode": "custom", "priors_vector": (1.2, 0.8)}

        monkeypatch.setattr(
            "treegov.gui._shell_wiring.AdvancedOptionsDialog", _BadAdvDlg
        )
        monkeypatch.setattr(shell, "_confirm_destructive", lambda *_a, **_kw: True)
        assert open_advanced_options_dialog(shell) is False
        assert coord.build_action_context(tid).flow_state == "TRAINED"
        assert coord.get_governance_stamp(tid).params_fingerprint == fp_before
    finally:
        shell.close()


def test_t17_04_priors_tolerance_and_costs_strict_positive(qapp: QApplication) -> None:
    ptab = PriorsTab(
        class_labels=("Event", "Non-Event"),
        priors_mode="custom",
        priors_vector=(0.5, 0.5),
    )
    try:
        assert ptab.is_valid() is True
        # Drift of 5e-7 exceeds 1e-9 (must now be invalid)
        ptab.tbl_priors.item(0, 1).setText("0.5000005")
        ptab.tbl_priors.item(1, 1).setText("0.5000000")
        assert ptab.is_valid() is False
    finally:
        ptab.close()

    ctab = CostsTab(
        class_labels=("Event", "Non-Event"),
        supports_cost_sensitive_growth=True,
        cost_matrix=((0.0, 1.0), (1.0, 0.0)),
    )
    try:
        assert ctab.is_valid() is True
        # All-zero off-diagonal cost matrix must be invalid
        ctab.tbl_costs.item(0, 1).setText("0.0")
        ctab.tbl_costs.item(1, 0).setText("0.0")
        assert ctab.is_valid() is False
        # One positive off-diagonal cost restores validity
        ctab.tbl_costs.item(0, 1).setText("2.5")
        assert ctab.is_valid() is True
    finally:
        ctab.close()


# ---------------------------------------------------------------------------
# 5. T8-01 / T8-02 / T8-03 / T15-02: Multi-tree isolation & sample fallback
# ---------------------------------------------------------------------------


def test_t8_01_02_03_t15_02_multi_tree_isolation_and_undo_clear(
    qapp: QApplication, tmp_path: Path
) -> None:
    csv_path = _write_binary_csv(tmp_path / "data.csv", n=260)
    shell = WorkbenchShell()
    try:
        coord = shell.coordinator
        coord.open_dataset(str(csv_path))
        t1 = coord.active_tree_id
        assert t1 is not None
        assert apply_wizard_spec(shell, t1, _default_spec("holdout")) is True

        # Create Tree 2 with scheme="none" (no OOS)
        t2 = coord.create_tree_session("Tree 2")
        assert apply_wizard_spec(shell, t2, _default_spec("none")) is True

        # T8-03: Switch to t1, select Testing, then switch to t2 (no OOS) -> falls back to Training
        coord.select_active_tree(t1)
        coord.set_active_sample("Testing")
        assert coord.active_sample == "Testing"
        coord.select_active_tree(t2)
        assert coord.active_sample == "Training"

        # T8-01: Open ManualOverrideDialog on t1, then switch to t2 and reopen -> syncs context
        coord.select_active_tree(t1)
        dlg = open_manual_override_dialog(shell, modal=False)
        assert dlg is not None
        assert dlg._tree_id == t1
        coord.select_active_tree(t2)
        # Refreshing t2 while dlg is still pointing at t1 must NOT overwrite dlg with t2 rows
        refresh_after_edit(shell, t2)
        assert dlg._tree_id == t1
        # Re-opening while t2 is active updates dialog context to t2
        dlg2 = open_manual_override_dialog(shell, modal=False)
        assert dlg2 is dlg
        assert dlg._tree_id == t2
        dlg.close()

        # T8-02: Rename non-active tree t1 while t2 is active -> pushes onto t1's stack, not t2's
        coord.select_active_tree(t2)
        shell._stack_for_tree(t1).clear()
        shell._stack_for_tree(t2).clear()
        shell._on_explorer_tree_rename(t1, "Tree 1 Renamed")
        assert shell._stack_for_tree(t1).count() == 1
        assert shell._stack_for_tree(t2).count() == 0

        # T8-02: Structural edit targeting t1 while t2 is active pushes onto t1's stack
        snap1 = coord.get_tree_snapshot(t1)
        internal_id = next(
            (nd.node_id for nd in snap1.nodes if not nd.is_leaf and nd.parent_id is not None),
            snap1.root_id,
        )
        ok = push_structural_edit(
            shell,
            "remove_branch",
            internal_id,
            category="Risk",
            reason="Valid MRM justification text",
            tree_id=t1,
        )
        if ok:
            assert shell._stack_for_tree(t1).count() == 2
            assert shell._stack_for_tree(t2).count() == 0

        # T15-02: Retraining t1 via apply_wizard_spec clears t1's QUndoStack
        assert shell._stack_for_tree(t1).count() >= 1
        assert apply_wizard_spec(shell, t1, _default_spec("holdout")) is True
        assert shell._stack_for_tree(t1).count() == 0
    finally:
        shell.close()


# ---------------------------------------------------------------------------
# 6. T20-01 / T20-07 / T20-09: QThread shutdown, fail-closed stamps, OOS log
# ---------------------------------------------------------------------------


def test_t20_01_univariate_stop_worker_handles_non_terminated_thread(qapp: QApplication) -> None:
    dlg = UnivariateDialog()
    try:
        # Case 1: thread does NOT finish within timeout -> detach parent & defer deleteLater
        fake_thread = MagicMock()
        fake_thread.isRunning.return_value = True
        fake_thread.wait.return_value = False
        dlg._worker_thread = fake_thread
        dlg._stop_screening_worker(timeout_ms=10)
        fake_thread.quit.assert_called_once()
        fake_thread.wait.assert_called_once_with(10)
        fake_thread.deleteLater.assert_not_called()
        fake_thread.setParent.assert_called_once_with(None)
        fake_thread.finished.connect.assert_called_once_with(fake_thread.deleteLater)

        # Case 2: thread finishes cleanly -> immediate deleteLater
        fake_thread2 = MagicMock()
        fake_thread2.isRunning.return_value = True
        fake_thread2.wait.return_value = True
        dlg._worker_thread = fake_thread2
        dlg._stop_screening_worker(timeout_ms=10)
        fake_thread2.deleteLater.assert_called_once()
        fake_thread2.setParent.assert_not_called()
    finally:
        dlg.close()


def test_t20_07_fail_closed_stamps_on_unresolved_coordinator(qapp: QApplication) -> None:
    class _BrokenCoord:
        def get_governance_stamp(self, _tid: object = None) -> GovernanceStamp:
            raise RuntimeError("broken governance context")

        def get_override_rows(self, _tid: object = None) -> tuple[object, ...]:
            return ()

    mod = ManualOverrideDialog(_BrokenCoord(), tree_id="bad")
    try:
        assert mod._context_unresolved is True
        assert mod._stamp.governance_mode != "BANKING"
        assert mod._btn_copy.isEnabled() is False
    finally:
        mod.close()

    bsd = BatchScoringDialog(_BrokenCoord(), tree_id="bad")
    try:
        assert bsd._context_unresolved is True
        assert bsd._stamp.governance_mode != "BANKING"
        bsd._input_edit.setText("in.csv")
        bsd._output_edit.setText("out.csv")
        assert bsd._btn_run.isEnabled() is False
        assert bsd.execute_scoring() is None
    finally:
        bsd.close()


def test_t20_09_apply_wizard_spec_logs_oos_failure(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    csv_path = _write_binary_csv(tmp_path / "data.csv", n=200)
    shell = WorkbenchShell()
    try:
        coord = shell.coordinator
        coord.open_dataset(str(csv_path))
        tid = coord.active_tree_id
        assert tid is not None

        def _boom(*_a: object, **_kw: object) -> None:
            raise RuntimeError("simulated OOS failure")

        monkeypatch.setattr(coord, "evaluate_oos", _boom)
        with caplog.at_level(logging.WARNING, logger="treegov.gui._shell_wiring"):
            assert apply_wizard_spec(shell, tid, _default_spec("holdout")) is True
        assert any("simulated OOS failure" in rec.message for rec in caplog.records)
        assert "simulated OOS failure" in shell.statusBar().currentMessage()
    finally:
        shell.close()


# ---------------------------------------------------------------------------
# 7. T28-01..04: WCAG 2.1 AA contrast, QSS hover/focus, ValidationStep bar
# ---------------------------------------------------------------------------


def test_t28_01_node_header_wcag_aa_contrast_all_themes_and_modes(qapp: QApplication) -> None:
    base_node = _make_snapshot().nodes[1]
    root_node = _make_snapshot().nodes[0]
    cases = [
        ("BANKING", root_node, 0.20),          # ACCENT (blue)
        ("BANKING", base_node, 0.50),          # STATUS_OK (green, rate < 0.7 * r0)
        ("BANKING", base_node, 0.30),          # STATUS_WARN (amber, 0.7*r0 <= rate <= 1.3*r0)
        ("BANKING", base_node, 0.10),          # STATUS_CRIT (red, rate > 1.3 * r0)
        ("RESEARCH", base_node, 0.20),         # MODE_RESEARCH_FG
    ]
    for theme_name in ("light", "dark"):
        pal = PALETTES[theme_name]
        for mode, nd, r0 in cases:
            item = NodeItem(nd, governance_mode=mode, palette=pal, root_rate=r0)
            bg_hex = pal[item.header_color_token()]
            fg_hex = item.header_fg_color()
            ratio = contrast_ratio(fg_hex, bg_hex)
            assert ratio >= 4.5, (
                f"WCAG AA failure: theme={theme_name}, mode={mode}, "
                f"token={item.header_color_token()}, fg={fg_hex}, bg={bg_hex}, ratio={ratio:.2f}"
            )


def test_t28_02_03_04_qss_and_validation_step_bar(qapp: QApplication) -> None:
    qss_path = Path(__file__).resolve().parents[1] / "treegov" / "gui" / "resources" / "styles.qss"
    qss = qss_path.read_text(encoding="utf-8")
    assert "QTableView::item:selected:hover" in qss
    assert "QTableWidget::item:selected:hover" in qss
    assert "background-color: $ACCENT_HOVER;" in qss
    assert 'QPushButton[subTab="true"]:focus {\n    border: 2px solid $FOCUS_RING;' in qss

    step = ValidationStep()
    try:
        assert step._bar_split.isTextVisible() is False
    finally:
        step.close()


# ---------------------------------------------------------------------------
# 8. T27-01 / T27-02: i18n column prefixes & tri-state 2x2 fallback
# ---------------------------------------------------------------------------


def test_t27_01_i18n_column_prefixes_match_real_exports() -> None:
    for lang in ("en", "es"):
        set_language(lang)
        for key in ("term_research_uni_exp_col_pd", "term_custom_uni_exp_col_pd"):
            val = tr(key)
            assert "pd)" in val
            assert "prefix p)" not in val and "prefijo p)" not in val
        for key in ("term_research_uni_exp_col_logit", "term_custom_uni_exp_col_logit"):
            val = tr(key)
            assert "logit_pd)" in val


def test_t27_02_tristate_2x2_fallback_labels(qapp: QApplication, tmp_path: Path) -> None:
    set_language("en")
    dto = GainsRisksSnapshotDTO(
        tree_id="t1",
        active_sample="Training",
        gains_by="leaf",
        gains_columns=(),
        gains_rows=(),
        roc_points=(),
        gains_curve=(),
        lift_curve=(),
        confusion_labels=(),
        confusion_matrix=((40.0, 5.0), (10.0, 45.0)),
        risk_estimate=0.15,
        risk_se=0.03,
        oos_metrics=(),
        cv_folds_summary=(),
        oot_stability=(),
        stale_eval=False,
        stamp=_make_stamp("BANKING"),
    )
    panel = GainsRisksPanelV2()
    try:
        panel.set_snapshot(dto)
        expected_no = tr_term("no_event", "BANKING")
        expected_ev = tr_term("event", "BANKING")
        assert panel._tbl_confusion.horizontalHeaderItem(1).text() == expected_no
        assert panel._tbl_confusion.horizontalHeaderItem(2).text() == expected_ev
    finally:
        panel.close()

    out_csv = export_risk_table(dto, tmp_path / "risks.csv")
    text = out_csv.read_text(encoding="utf-8")
    assert tr_term("no_event", "BANKING") in text
    assert tr_term("event", "BANKING") in text


# ---------------------------------------------------------------------------
# 9. T29-01 / T29-02 / T29-09: Hermetic test isolation
# ---------------------------------------------------------------------------


def test_t29_01_02_09_hermetic_conftest_isolation(qapp: QApplication, tmp_path: Path) -> None:
    # T29-01: TREEGOV_LOG_DIR points into tmp_path, never repo logs/
    log_dir = os.environ.get("TREEGOV_LOG_DIR", "")
    assert log_dir
    assert Path(log_dir).resolve() == (tmp_path / "logs").resolve()

    # T29-02: WorkbenchShell uses IniFormat settings inside tmp_path (zero registry writes)
    shell = WorkbenchShell()
    try:
        assert shell._settings.format() == QSettings.Format.IniFormat
        assert Path(shell._settings.fileName()).resolve().parent == tmp_path.resolve()
    finally:
        shell.close()

    # T29-09: Mutating language here will be restored after test exits
    prev = get_language()
    set_language("es" if prev == "en" else "en")
    assert get_language() != prev
