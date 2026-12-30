"""Headless offscreen unit & integration tests for Ola 4A MRM Dialogs V2 (L2).

Covers all 7 MRM workflows wired over SessionCoordinator (DEC-31, DEC-34):
1. PruneDialog (CCP pruning + QUndoStack undo/redo + stale eval + TSV)
2. UnivariateDialog (sortable metrics, clean decimals/ints, TSV)
3. Load OOT flow (_shell_wiring / _shell_mrm_wiring + auto-nav to OOS / OOT Stability)
4. BatchScoringDialog (input!=output guard, CSV scoring, summary table, TSV)
5. ChampionChallengerDialog (2 project trees, mixed_governance_warning amber alert, TSV)
6. ECLDialog (BANKING-only gate, GovernanceStamp, Prudential vs. PIT notice, LGD/EAD, TSV)
7. ManualOverrideDialog (6 regulatory columns incl. Justification / Details, menu + HUD, TSV)
8. AST Clean Room, zero inline hex, zero production asserts, 47 SVGs, i18n EN==ES, <=550 L.
"""

from __future__ import annotations

import ast
import csv
import os
import re
from pathlib import Path
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

from treegov.gui._shell_wiring import (  # noqa: E402
    open_batch_scoring_dialog,
    open_champion_challenger_dialog,
    open_ecl_dialog,
    open_load_oot_dialog,
    open_manual_override_dialog,
    open_prune_dialog,
    open_univariate_dialog,
)
from treegov.gui.app import create_app  # noqa: E402
from treegov.gui.batch_scoring_dialog import BatchScoringDialog  # noqa: E402
from treegov.gui.champion_challenger_dialog import (  # noqa: E402
    ChampionChallengerDialog,
)
from treegov.gui.ecl_dialog import ECLDialog  # noqa: E402
from treegov.gui.i18n import (  # noqa: E402
    _STRINGS,
    get_language,
    language_bus,
    set_language,
    tr,
)
from treegov.gui.manual_override_dialog import ManualOverrideDialog  # noqa: E402
from treegov.gui.prune_dialog import PruneDialog  # noqa: E402
from treegov.gui.session_coordinator import SessionCoordinator  # noqa: E402
from treegov.gui.theme import apply_palette, apply_theme  # noqa: E402
from treegov.gui.univariate_dialog import (  # noqa: E402
    UnivariateDialog,
    UnivariateStudioWindow,
)
from treegov.gui.view_models import (  # noqa: E402
    GovernanceStamp,
    OOTReportDTO,
)
from treegov.gui.workbench_shell import WorkbenchShell  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent

OLA4A_L2_L3_MODULES: tuple[str, ...] = (
    "prune_dialog.py",
    "univariate_dialog.py",
    "batch_scoring_dialog.py",
    "champion_challenger_dialog.py",
    "ecl_dialog.py",
    "manual_override_dialog.py",
    "_shell_mrm_wiring.py",
    "_shell_wiring.py",
    "_shell_menus.py",
    "workbench_shell.py",
    "action_registry.py",
)

FORBIDDEN_IMPORTS: frozenset[str] = frozenset(
    {
        "treegov.core",
        "numpy",
        "pandas",
        "scipy",
        "sklearn",
        "scikit-learn",
        "scikit_learn",
        "statsmodels",
        "xgboost",
        "lightgbm",
        "catboost",
        "torch",
        "optbinning",
        "scorecardpy",
        "tensorflow",
        "keras",
    }
)


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = create_app([])
    apply_palette("light", app)
    apply_theme("light", app)
    return app


def _write_credit_csv(path: Path, n_rows: int = 240, *, shift: int = 0) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["bad", "income", "age", "region"])
        for i in range(n_rows):
            income = 20000 + ((i + shift) % 40) * 1500
            age = 22 + ((i + shift) % 35)
            region = ("North", "South", "East")[(i + shift) % 3]
            bad = 1 if (income < 38000 and i % 2 == 0) else (1 if i % 11 == 0 else 0)
            writer.writerow([bad, income, age, region])
    return path


def _write_scoring_input_csv(path: Path, n_rows: int = 30) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["income", "age", "region"])
        for i in range(n_rows):
            income = 22000 + (i % 20) * 2000
            age = 24 + (i % 30)
            region = ("North", "South", "East")[i % 3]
            writer.writerow([income, age, region])
    return path


def _write_ecl_csv(path: Path) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "exposure_id",
                "ead",
                "lgd",
                "days_past_due",
                "pd_initial",
                "pd_current",
                "pd_lifetime",
            ]
        )
        rows = [
            ("E001", 1000.0, 0.45, 0, 0.02, 0.02, 0.10),
            ("E002", 2000.0, 0.45, 45, 0.02, 0.05, 0.20),
            ("E003", 500.0, 0.45, 100, 0.05, 0.20, 0.80),
            ("E004", 1200.0, 0.40, 0, 0.01, 0.01, 0.08),
            ("E005", 800.0, 0.50, 40, 0.02, 0.05, 0.20),
            ("E006", 600.0, 0.45, 95, 0.04, 0.15, 0.70),
        ]
        writer.writerows(rows)
    return path


def _wizard_spec(
    *, mode: str = "BANKING", engine: str = "CRT", max_depth: int = 3
) -> dict[str, object]:
    if mode == "BANKING":
        apply_j, floor = True, 0.0005
    elif mode == "RESEARCH":
        apply_j, floor = False, None
    else:
        apply_j, floor = True, 0.0003
    return {
        "engine": engine,
        "target": "bad",
        "target_type": "BINARY",
        "spec": {"income": "CONTINUOUS", "age": "CONTINUOUS", "region": "NOMINAL"},
        "predictors": ["income", "age", "region"],
        "target_class": 1,
        "class_labels": {1: "Bad", 0: "Good"},
        "weight_col": None,
        "population_col": None,
        "population_ok_values": (),
        "intervals": None,
        "scheme": "holdout",
        "train_frac": 0.70,
        "k": 5,
        "seed": 42,
        "max_depth": max_depth,
        "min_child_size": 10,
        "min_child_weight": None,
        "apply_jeffreys": apply_j,
        "pd_floor": floor,
    }


def _make_shell_with_trained_tree(
    tmp_path: Path, *, mode: str = "BANKING", engine: str = "CRT"
) -> tuple[WorkbenchShell, SessionCoordinator, str, Path]:
    csv_path = _write_credit_csv(tmp_path / "credit_train.csv")
    settings = QSettings(str(tmp_path / "shell_mrm.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    tid = coord.open_dataset(str(csv_path), tree_name=f"Tree {mode}")
    shell.run_wizard_spec(tid, _wizard_spec(mode=mode, engine=engine))
    return shell, coord, tid, csv_path


# ---------------------------------------------------------------------------
# 1. PruneDialog (CCP Pruning + QUndoStack + Stale Eval + TSV)
# ---------------------------------------------------------------------------


def test_prune_dialog_v2_preview_apply_undo_and_tsv(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, coord, tid, _csv = _make_shell_with_trained_tree(tmp_path, mode="BANKING")
    try:
        seq = coord.get_prune_sequence(tid)
        assert len(seq) >= 1
        initial_nodes = len(coord.get_tree_snapshot(tid).nodes)
        assert initial_nodes > 1

        dlg = open_prune_dialog(shell, modal=False)
        assert isinstance(dlg, PruneDialog)
        # DEC-72: base unpruned tree T_0 row prepended before CCP sequence steps
        assert dlg.table.rowCount() == len(seq) + 1
        assert dlg.table.columnCount() == 3
        assert "Unpruned" in dlg.table.item(0, 0).text()

        # Clean formatting: Terminal Nodes column has integer without '.0000'
        leaves_cell = dlg.table.item(0, 1).text()
        assert "." not in leaves_cell
        assert int(leaves_cell) >= 1
        # Real alpha formatted with dot decimal
        assert "." in dlg.table.item(1, 0).text()

        # Copy Table (TSV)
        dlg._btn_copy.click()
        clip = QApplication.clipboard().text()
        assert tr("prune_col_alpha") in clip
        assert tr("prune_col_terminal_nodes") in clip

        # Pick the coarsest pruning step and apply via QUndoStack
        target_row = dlg.table.rowCount() - 1
        dlg.table.selectRow(target_row)
        assert dlg._lbl_preview.text()
        dlg._btn_apply.click()

        pruned_nodes = len(coord.get_tree_snapshot(tid).nodes)
        assert pruned_nodes < initial_nodes
        assert coord.is_stale_eval(tid) is True
        assert shell.undo_stack.canUndo() is True

        # Undo restores original tree node count cleanly
        shell.undo_stack.undo()
        assert len(coord.get_tree_snapshot(tid).nodes) == initial_nodes

        # Clean language_bus detachment
        assert dlg._bus_connected is False
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 2. UnivariateDialog (Sortable Metrics, Clean Decimals/Ints, TSV)
# ---------------------------------------------------------------------------


def test_univariate_dialog_v2_sorting_formatting_and_tsv(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, _coord, _tid, _csv = _make_shell_with_trained_tree(tmp_path, mode="BANKING")
    try:
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        # DEC-79: fresh open starts with blank placeholder target (MRM discipline)
        assert dlg._combo_target.currentIndex() == 0
        assert dlg._combo_target.currentData() is None
        assert dlg._btn_refresh.isEnabled() is False
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.selected_engine() == ""
        assert dlg._btn_refresh.isEnabled() is False
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert isinstance(dlg, QMainWindow)
        assert UnivariateStudioWindow is UnivariateDialog
        assert dlg.table.columnCount() == 9
        assert dlg.table.rowCount() == 3

        # Sorted descending by Gini numerically (col 3 = Gini, col 4 = KS, col 6 = Leaves)
        ginis = [float(dlg.table.item(r, 3).text()) for r in range(dlg.table.rowCount())]
        assert ginis == sorted(ginis, reverse=True)
        # 4 decimal places with dot separator; integer Leaves without '.0000'
        for r in range(dlg.table.rowCount()):
            assert re.fullmatch(r"-?\d+\.\d{4}", dlg.table.item(r, 3).text())
            assert re.fullmatch(r"-?\d+\.\d{4}", dlg.table.item(r, 4).text())
            assert "." not in dlg.table.item(r, 6).text()

        # Integer cutpoints render without '.0000'
        dlg.set_data(
            [
                {"predictor": "age", "gini": 0.45, "ks": 0.30, "cut_points": [("age", 40.0)]},
                {"predictor": "income", "gini": 0.62, "ks": 0.41, "cut_points": [("income", 35000.5)]},
            ]
        )
        assert dlg.table.item(0, 1).text() == "income"
        assert dlg.table.item(1, 1).text() == "age"
        assert "age: 40" in dlg.table.item(1, 8).text()
        assert "40.0000" not in dlg.table.item(1, 8).text()
        assert "35000.5000" in dlg.table.item(0, 8).text()

        # Copy Table (TSV) excludes checkbox column 0
        dlg._btn_copy.click()
        clip = QApplication.clipboard().text()
        assert "Predictor\tType\tGini\tKS\tAUC\tLeaves\tMonotonicity\tSplits" in clip
        assert "0.6200" in clip

        # Live EN -> ES retranslation
        set_language("es")
        language_bus.language_changed.emit("es")
        assert dlg.windowTitle() == tr("univariate_title", "es")
        assert dlg._btn_copy.text() == tr("mrm2_btn_copy_tsv", "es")

        dlg.close()
        assert dlg._bus_connected is False
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# 3. Load OOT Flow (Auto-navigation to Gains & Risks > OOS / OOT Stability)
# ---------------------------------------------------------------------------


def test_load_oot_flow_refreshes_and_autonavigates_to_stability(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, coord, tid, _csv = _make_shell_with_trained_tree(tmp_path, mode="BANKING")
    oot_csv = _write_credit_csv(tmp_path / "credit_oot.csv", n_rows=160, shift=7)
    try:
        # Start on Tree sub-tab (index 0)
        shell.workspace.select_subtab(0)
        assert shell.active_subtab_index == 0
        assert not shell.action_registry["act_sample_oot"].isEnabled()

        # Trigger Load OOT through QFileDialog mock via the menu action
        with patch(
            "treegov.gui._shell_mrm_wiring.QFileDialog.getOpenFileName",
            return_value=(str(oot_csv), "CSV (*.csv)"),
        ):
            shell.action_registry["act_load_oot"].trigger()

        assert coord.build_action_context(tid).flow_state == "OOT_READY"
        assert coord.build_action_context(tid).has_oot is True
        assert shell.action_registry["act_sample_oot"].isEnabled()

        # Auto-navigation: Gains & Risks (subtab 2) -> OOS / OOT Stability (subview 3)
        assert shell.active_subtab_index == 2
        assert shell.workspace.gains_risks_panel.current_subview_index == 3

        # Direct programmatic call on a second trained tree returns OOTReportDTO and auto-navigates
        t2 = coord.create_tree_session("Tree OOT Direct")
        shell.run_wizard_spec(t2, _wizard_spec(mode="BANKING"))
        shell._select_tree(t2)
        shell.workspace.select_subtab(0)
        dto = open_load_oot_dialog(shell, path=oot_csv)
        assert isinstance(dto, OOTReportDTO)
        assert dto.n_oot == 160
        assert shell.active_subtab_index == 2
        assert shell.workspace.gains_risks_panel.current_subview_index == 3
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 4. BatchScoringDialog (Same-path Guard, Scoring, Summary, TSV)
# ---------------------------------------------------------------------------


def test_batch_scoring_dialog_v2_executes_and_renders_summary(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, _coord, _tid, _csv = _make_shell_with_trained_tree(tmp_path, mode="BANKING")
    in_csv = _write_scoring_input_csv(tmp_path / "batch_in.csv", n_rows=25)
    out_csv = tmp_path / "batch_out.csv"
    try:
        dlg = open_batch_scoring_dialog(shell, modal=False)
        assert isinstance(dlg, BatchScoringDialog)
        assert not dlg._btn_run.isEnabled()

        # Same path guard blocks execution
        dlg._input_edit.setText(str(in_csv))
        dlg._output_edit.setText(str(in_csv))
        assert not dlg._btn_run.isEnabled()
        assert not dlg._lbl_error.isHidden()

        # Distinct output path enables Run and executes scoring cleanly
        dlg._output_edit.setText(str(out_csv))
        assert dlg._btn_run.isEnabled()
        dto = dlg.execute_scoring()
        assert dto is not None
        assert dto.n_scored == 25
        assert out_csv.is_file()

        assert not dlg.summary_table.isHidden()
        assert dlg.summary_table.rowCount() == 7
        # Output cell uses basename only (MAY-03) and integer count has no '.0000'
        assert dlg.summary_table.item(0, 1).text() == "batch_out.csv"
        assert dlg.summary_table.item(1, 1).text() == "25"
        assert "." not in dlg.summary_table.item(1, 1).text()

        # Copy Table (TSV)
        dlg._btn_copy.click()
        clip = QApplication.clipboard().text()
        assert "batch_out.csv" in clip
        assert "25" in clip

        dlg.close()
        assert dlg._bus_connected is False
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 5. ChampionChallengerDialog (2 Project Trees + Mixed Governance Amber Alert)
# ---------------------------------------------------------------------------


def test_champion_challenger_dialog_v2_mixed_governance_amber_warning(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, coord, t_bank, csv_path = _make_shell_with_trained_tree(
        tmp_path, mode="BANKING", engine="CRT"
    )
    try:
        # Add a second tree in RESEARCH mode and a third tree in BANKING mode
        t_res = coord.create_tree_session("Tree Research")
        shell.run_wizard_spec(t_res, _wizard_spec(mode="RESEARCH", engine="CHAID"))

        t_bank2 = coord.create_tree_session("Tree Banking 2")
        shell.run_wizard_spec(t_bank2, _wizard_spec(mode="BANKING", engine="CHAID"))

        shell._select_tree(t_bank)
        dlg = open_champion_challenger_dialog(shell, modal=False)
        assert isinstance(dlg, ChampionChallengerDialog)

        # Select BANKING champion vs RESEARCH challenger -> amber warning visible immediately
        dlg._champ_combo.setCurrentIndex(dlg._champ_combo.findData(t_bank))
        dlg._chall_combo.setCurrentIndex(dlg._chall_combo.findData(t_res))
        assert dlg.mixed_governance_warning is True
        assert not dlg.mixed_governance_banner.isHidden()
        assert dlg.mixed_governance_banner.property("severity") == "warn"
        assert "BANKING" in dlg._lbl_mixed_msg.text()
        assert "RESEARCH" in dlg._lbl_mixed_msg.text()

        # Execute comparison via SessionCoordinator.compare_project_trees
        dlg._eval_edit.setText(str(csv_path))
        dto = dlg.execute_comparison()
        assert dto is not None
        assert dto.champion_mode == "BANKING"
        assert dto.challenger_mode == "RESEARCH"
        assert dto.mixed_governance_warning is True
        assert not dlg.mixed_governance_banner.isHidden()
        assert dlg.table.rowCount() >= 3
        assert dlg.table.columnCount() == 4

        # Copy TSV stamps MIXED_GOVERNANCE_COMPARISON
        dlg._btn_copy.click()
        clip = QApplication.clipboard().text()
        assert "MIXED_GOVERNANCE_COMPARISON" in clip

        # Homogeneous BANKING vs BANKING clears the mixed governance amber warning
        dlg._chall_combo.setCurrentIndex(dlg._chall_combo.findData(t_bank2))
        assert dlg.mixed_governance_warning is False
        assert dlg.mixed_governance_banner.isHidden()
        dto_homo = dlg.execute_comparison()
        assert dto_homo is not None
        assert dto_homo.mixed_governance_warning is False
        assert dlg.mixed_governance_banner.isHidden()

        dlg.close()
        assert dlg._bus_connected is False
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 6. ECLDialog (BANKING-Only Gate, GovernanceStamp, Prudential vs PIT, TSV)
# ---------------------------------------------------------------------------


def test_ecl_dialog_v2_banking_only_gate_and_calculation(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, coord, t_bank, _csv = _make_shell_with_trained_tree(tmp_path, mode="BANKING")
    ecl_csv = _write_ecl_csv(tmp_path / "ecl_portfolio.csv")
    try:
        # BANKING mode: ActionRegistry enables act_ecl; dialog runs and renders table
        assert shell.action_registry["act_ecl"].isVisible()
        assert shell.action_registry["act_ecl"].isEnabled()

        dlg_bank = open_ecl_dialog(shell, modal=False)
        assert isinstance(dlg_bank, ECLDialog)
        assert dlg_bank.is_banking_allowed is True
        assert dlg_bank._blocked_banner.isHidden()
        assert "Point-in-Time" in dlg_bank.prudential_notice_label.text()
        assert "BCBS CRE 32.4" in dlg_bank.prudential_notice_label.text()
        assert "lgd, ead" in dlg_bank._lbl_lgd_ead_val.text()

        dlg_bank._csv_edit.setText(str(ecl_csv))
        # Empty PD column disables Calculate even with valid CSV path
        dlg_bank._pd_edit.setText("")
        assert not dlg_bank._btn_calculate.isEnabled()
        dlg_bank._pd_edit.setText("pd_current")
        assert dlg_bank._btn_calculate.isEnabled()

        dlg_bank._discount_check.setChecked(True)
        dlg_bank._eir_spin.setValue(12.0)

        dto = dlg_bank.execute_calculation()
        assert dto is not None
        assert dto.eir_used == pytest.approx(0.12)
        assert dto.n_accounts == 6
        assert dto.total_ecl > 0.0
        assert not dlg_bank.table.isHidden()
        assert dlg_bank.table.rowCount() == 7
        # Integer stage counts without '.0000'
        assert dlg_bank.table.item(3, 1).text() == "2"
        assert dlg_bank.table.item(4, 1).text() == "2"
        assert dlg_bank.table.item(5, 1).text() == "2"
        assert dlg_bank.table.item(6, 1).text() == "6"

        # Live EN -> ES retranslation preserves calculated ECL values
        set_language("es")
        language_bus.language_changed.emit("es")
        assert dlg_bank.windowTitle() == tr("ecl_dlg_title", "es")
        assert dlg_bank.table.item(0, 0).text() == tr("ecl_total_staged", "es")
        assert dlg_bank.table.item(3, 1).text() == "2"
        set_language("en")
        language_bus.language_changed.emit("en")

        # Copy Table (TSV)
        dlg_bank._btn_copy.click()
        clip = QApplication.clipboard().text()
        assert tr("ecl_total_staged") in clip
        dlg_bank.close()
        assert dlg_bank._bus_connected is False

        # RESEARCH mode: act_ecl hidden+disabled with explanatory tooltip; launcher returns None
        t_res = coord.create_tree_session("Tree Research ECL")
        shell.run_wizard_spec(t_res, _wizard_spec(mode="RESEARCH"))
        shell._select_tree(t_res)
        assert not shell.action_registry["act_ecl"].isVisible()
        assert not shell.action_registry["act_ecl"].isEnabled()
        assert shell.action_registry["act_ecl"].toolTip() == tr(
            "ecl_disabled_custom_tooltip"
        )
        assert open_ecl_dialog(shell, modal=False) is None

        # Direct instantiation in RESEARCH or CUSTOM blocks execution defensively
        for non_bank_mode, aj, fl in (("RESEARCH", False, None), ("CUSTOM", True, 0.0003)):
            bad_stamp = GovernanceStamp.from_summary_fields(
                governance_mode=non_bank_mode,
                params_fingerprint="fp-nonbank",
                apply_jeffreys=aj,
                pd_floor=fl,
            )
            dlg_blocked = ECLDialog(coord, tree_id=t_res, stamp=bad_stamp, theme="light")
            assert dlg_blocked.is_banking_allowed is False
            assert not dlg_blocked._blocked_banner.isHidden()
            assert not dlg_blocked._btn_calculate.isEnabled()
            dlg_blocked._csv_edit.setText(str(ecl_csv))
            assert not dlg_blocked._btn_calculate.isEnabled()
            assert dlg_blocked.execute_calculation() is None
            dlg_blocked.close()

        # CUSTOM mode in shell: act_ecl visible-disabled with regulatory tooltip
        t_cust = coord.create_tree_session("Tree Custom ECL")
        shell.run_wizard_spec(t_cust, _wizard_spec(mode="CUSTOM"))
        shell._select_tree(t_cust)
        assert shell.action_registry["act_ecl"].isVisible()
        assert not shell.action_registry["act_ecl"].isEnabled()
        assert shell.action_registry["act_ecl"].toolTip() == tr(
            "ecl_disabled_custom_tooltip"
        )
        assert open_ecl_dialog(shell, modal=False) is None
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 7. ManualOverrideDialog (6 Regulatory Columns incl. Justification / Details)
# ---------------------------------------------------------------------------


def test_manual_override_dialog_v2_six_columns_and_hud_wiring(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, coord, tid, _csv = _make_shell_with_trained_tree(tmp_path, mode="BANKING")
    try:
        # Apply an audited manual override via SessionCoordinator (DEC-31)
        coord.intervene_prune_branch(
            0,
            "MRM_MONOTONICITY",
            "Approved by risk committee for monotonic risk buckets.",
            tree_id=tid,
        )
        shell._sync_from_coordinator()

        dlg = open_manual_override_dialog(shell, modal=False)
        assert isinstance(dlg, ManualOverrideDialog)
        assert dlg.table.columnCount() == 6
        assert dlg.table.rowCount() == 1

        headers = [
            dlg.table.horizontalHeaderItem(c).text() for c in range(6)
        ]
        assert headers[5] == "Justification / Details"
        assert headers[5] == tr("override_col_justification", "en")

        assert dlg.table.item(0, 1).text() == "0"
        assert dlg.table.item(0, 2).text() == "prune_branch"
        assert "MRM_MONOTONICITY" in dlg.table.item(0, 5).text()
        assert "monotonic risk buckets" in dlg.table.item(0, 5).text()

        # Copy Table (TSV) exports all 6 columns
        dlg._btn_copy.click()
        clip = QApplication.clipboard().text()
        assert "Justification / Details" in clip
        assert "MRM_MONOTONICITY" in clip

        # Live EN -> ES retranslation updates 6th column header
        set_language("es")
        language_bus.language_changed.emit("es")
        assert dlg.table.horizontalHeaderItem(5).text() == tr(
            "override_col_justification", "es"
        )
        dlg.close()
        assert dlg._bus_connected is False

        # HUD audit button triggers non-modal open_manual_override_dialog (DEC-78)
        opened: list[object] = []
        with patch.object(
            ManualOverrideDialog, "show", lambda self: opened.append(self)
        ):
            shell.properties_hud.audit_button.click()
        assert len(opened) == 1
        opened[0].close()  # type: ignore[union-attr]
        assert isinstance(opened[0], ManualOverrideDialog)
        assert opened[0].table.columnCount() == 6
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# 8. Architecture, Clean Room (DEC-29), SVG, i18n, and Line Budget Audit
# ---------------------------------------------------------------------------


def test_ola4a_clean_room_ast_svg_i18n_and_line_budget() -> None:
    hex_re = re.compile(r"#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b")
    theme_light_re = re.compile(r'theme\s*=\s*["\']light["\']')

    for filename in OLA4A_L2_L3_MODULES:
        path = REPO_ROOT / "treegov" / "gui" / filename
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM in {filename}"
        assert b"\r\n" not in raw, f"CRLF in {filename}"
        text = raw.decode("utf-8")

        assert not hex_re.search(text), f"Inline hex color in {filename}"
        assert not theme_light_re.search(text), f"Hardcoded theme='light' in {filename}"
        assert "TODO(zona_gris)" not in text, f"TODO(zona_gris) in {filename}"

        tree = ast.parse(text, filename=filename)
        for node in ast.walk(tree):
            assert not isinstance(node, ast.Assert), f"Production assert in {filename}"
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root not in FORBIDDEN_IMPORTS and not (
                        alias.name == "treegov.core" or alias.name.startswith("treegov.core.")
                    ), f"Forbidden import {alias.name!r} in {filename}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                assert root not in FORBIDDEN_IMPORTS and not (
                    node.module == "treegov.core" or node.module.startswith("treegov.core.")
                ), f"Forbidden import {node.module!r} in {filename}"

    # workbench_shell.py line budget <= 550
    shell_lines = (
        REPO_ROOT / "treegov" / "gui" / "workbench_shell.py"
    ).read_text(encoding="utf-8").splitlines()
    assert len(shell_lines) <= 550

    # Exact 47 SVG icons
    svg_files = list((REPO_ROOT / "treegov" / "gui" / "resources" / "icons").glob("*.svg"))
    assert len(svg_files) == 47

    # Exact i18n EN == ES parity
    assert set(_STRINGS["en"]) == set(_STRINGS["es"])


def test_workbench_e2e_weighted_population_cv_and_multiclass(
    qapp: QApplication, tmp_path: Path
) -> None:
    """E2E regression invariants: weights, population filter, K-fold CV, and K=3 multiclass."""
    prev_lang = get_language()
    set_language("en")
    csv_path = tmp_path / "weighted_pop_multi.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["bad", "tier", "income", "age", "w", "pop"])
        for i in range(240):
            income = 20000 + (i % 30) * 1800
            age = 22 + (i % 35)
            bad = 1 if (income < 38000 and i % 2 == 0) else (1 if i % 9 == 0 else 0)
            tier = "High" if income < 32000 else ("Mid" if income < 50000 else "Low")
            weight = 1.0 + (i % 4) * 0.5
            pop = "OK" if i % 10 != 0 else "REJECT"
            writer.writerow([bad, tier, income, age, weight, pop])

    settings = QSettings(str(tmp_path / "e2e_inv.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        # 1. Weighted + Population filter + K-Fold CV
        t_cv = coord.open_dataset(str(csv_path), tree_name="Weighted Pop CV")
        shell.run_wizard_spec(
            t_cv,
            {
                "engine": "CRT",
                "target": "bad",
                "target_type": "BINARY",
                "spec": {"income": "CONTINUOUS", "age": "CONTINUOUS"},
                "predictors": ["income", "age"],
                "target_class": 1,
                "class_labels": {1: "Bad", 0: "Good"},
                "weight_col": "w",
                "population_col": "pop",
                "population_ok_values": ("OK",),
                "scheme": "cv",
                "k": 4,
                "seed": 42,
                "max_depth": 3,
                "min_child_size": 10,
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
            },
        )
        ctx = coord.build_action_context(t_cv)
        assert ctx.has_cv is True
        assert shell.action_registry["act_view_cv"].isEnabled()
        gains_cv = coord.get_gains_risks(t_cv)
        assert len(gains_cv.cv_folds_summary) > 0

        # 2. K=3 string multiclass target -> 3x3 confusion matrix
        t_mc = coord.create_tree_session("Multiclass K3")
        shell.run_wizard_spec(
            t_mc,
            {
                "engine": "CRT",
                "target": "tier",
                "target_type": "CATEGORICAL",
                "spec": {"income": "CONTINUOUS", "age": "CONTINUOUS"},
                "predictors": ["income", "age"],
                "target_class": "High",
                "class_labels": {"High": "High", "Mid": "Mid", "Low": "Low"},
                "scheme": "holdout",
                "train_frac": 0.70,
                "seed": 42,
                "max_depth": 3,
                "min_child_size": 10,
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
            },
        )
        snap_mc = coord.get_tree_snapshot(t_mc)
        assert snap_mc.target_type == "multiclass"
        assert len(snap_mc.class_labels) == 3
        gains_mc = coord.get_gains_risks(t_mc, sample="Testing")
        assert len(gains_mc.confusion_matrix) == 3
        assert len(gains_mc.confusion_labels) == 3
        assert all(len(row) == 3 for row in gains_mc.confusion_matrix)
        assert sum(sum(row) for row in gains_mc.confusion_matrix) > 0
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 9. DEC-85: OOT Excel/Extra-Column Reload, Visible Error Alert & Group 1 Filters
# ---------------------------------------------------------------------------


def test_dec85_load_oot_xlsx_extra_cols_reload_and_warning_alert(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-85: OOT loads .xlsx and extra-col .csv, reloads cleanly, and warns interactively."""
    import numpy as np
    import pandas as pd

    prev_lang = get_language()
    set_language("en")
    shell, coord, tid, _csv = _make_shell_with_trained_tree(tmp_path, mode="BANKING")

    rng = np.random.default_rng(77)
    n_oot = 120
    inc = rng.uniform(20000.0, 80000.0, size=n_oot)
    age = rng.integers(22, 66, size=n_oot)
    region = rng.choice(["North", "South", "East"], size=n_oot)
    bad = ((inc < 38000.0) | (region == "East")).astype(int)

    oot_xlsx = tmp_path / "oot_cohort1.xlsx"
    pd.DataFrame(
        {"bad": bad, "income": inc, "age": age, "region": region}
    ).to_excel(oot_xlsx, index=False, engine="openpyxl")

    oot_extra_csv = tmp_path / "oot_cohort2_extra.csv"
    pd.DataFrame(
        {
            "id": np.arange(1, n_oot + 1),
            "bad": bad,
            "income": inc,
            "age": age,
            "region": region,
        }
    ).to_csv(oot_extra_csv, index=False)

    oot_bad_csv = tmp_path / "oot_missing_col.csv"
    pd.DataFrame({"income": inc, "age": age, "bad": bad}).to_csv(
        oot_bad_csv, index=False
    )

    try:
        # 1. Load .xlsx OOT cleanly
        dto1 = open_load_oot_dialog(shell, path=oot_xlsx)
        assert isinstance(dto1, OOTReportDTO)
        assert dto1.n_oot == n_oot
        assert coord.build_action_context(tid).flow_state == "OOT_READY"
        assert shell.action_registry["act_sample_oot"].isEnabled()

        # 2. Reload a 2nd OOT (.csv with extra 'id' column) cleanly on the same tree
        dto2 = open_load_oot_dialog(shell, path=oot_extra_csv)
        assert isinstance(dto2, OOTReportDTO)
        assert dto2.n_oot == n_oot
        assert coord.build_action_context(tid).flow_state == "OOT_READY"
        assert shell.action_registry["act_sample_oot"].isEnabled()

        # 3. Interactive failure (path=None) MUST display QMessageBox.warning + status bar
        with patch(
            "treegov.gui._shell_mrm_wiring.QFileDialog.getOpenFileName",
            return_value=(str(oot_bad_csv), ""),
        ), patch(
            "treegov.gui._shell_mrm_wiring.QMessageBox.warning"
        ) as mock_warn:
            res_fail = open_load_oot_dialog(shell, path=None)
            assert res_fail is None
            assert mock_warn.call_count == 1
            args = mock_warn.call_args.args
            assert args[1] == tr("mrm2_oot_error_title")
            assert "missing required columns" in args[2]

        # 4. Programmatic failure (path != None) must NOT open a modal QMessageBox
        with patch(
            "treegov.gui._shell_mrm_wiring.QMessageBox.warning"
        ) as mock_warn_prog:
            res_prog = open_load_oot_dialog(shell, path=oot_bad_csv)
            assert res_prog is None
            assert mock_warn_prog.call_count == 0

        # 5. Aligned Group 1 file filters in EN and ES (zero *.xls)
        for lang_code in ("en", "es"):
            set_language(lang_code)
            for key in (
                "dlg_open_dataset_filter",
                "mrm2_oot_file_filter",
                "scoring_csv_filter",
            ):
                filt = tr(key)
                for pat in ("*.csv", "*.csv.gz", "*.tsv", "*.txt", "*.xlsx", "*.parquet", "*.feather"):
                    assert pat in filt, f"Missing {pat} in {key} ({lang_code})"
                assert "*.xls " not in filt and "*.xls)" not in filt
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 10. DEC-86: UI Gray-Zone Remediation Regression Coverage
# ---------------------------------------------------------------------------


def test_dec86_ui_gray_zones_batch_cc_ecl_summary_stability_hud(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-86: Verify Batch, CC, ECL, Summary, Stability, Wizard, Advanced, and HUD fixes."""
    from treegov.gui.gains_risks_panel import _format_stability_value
    from treegov.gui.i18n import language_bus
    from treegov.gui.summary_panel import format_summary_report
    from treegov.gui.view_models import SummaryDTO

    prev_lang = get_language()
    set_language("en")
    language_bus.language_changed.emit("en")
    shell, coord, tid, csv_path = _make_shell_with_trained_tree(tmp_path, mode="BANKING")

    try:
        # 1. Batch Scoring summary reports real treegov_leaf_id, treegov_pd columns & neutral labels
        batch_dlg = BatchScoringDialog(coord, tree_id=tid, theme="light")
        try:
            assert batch_dlg._lbl_input.text() == "Input file:"
            assert batch_dlg._lbl_output.text() == "Output file:"
            batch_dlg._input_edit.setText(str(csv_path))
            batch_dlg._output_edit.setText(str(tmp_path / "dec86_scored.csv"))
            dto = batch_dlg.execute_scoring()
            assert dto is not None
            summary_vals = [
                batch_dlg.summary_table.item(r, 1).text()
                for r in range(batch_dlg.summary_table.rowCount())
                if batch_dlg.summary_table.item(r, 1) is not None
            ]
            assert any(
                "treegov_leaf_id, treegov_pd" in v and "leaf_id, pd_1" not in v
                for v in summary_vals
            )

            set_language("es")
            language_bus.language_changed.emit("es")
            qapp.processEvents()
            assert batch_dlg._lbl_input.text() == "Archivo de entrada:"
            assert batch_dlg._lbl_output.text() == "Archivo de salida:"
            assert "BANKING — Validado MRM" in batch_dlg._lbl_gov_msg.text()
        finally:
            batch_dlg.close()
            batch_dlg.deleteLater()

        # 2. Champion-Challenger explicit Delta sign convention + format-neutral label
        cc_dlg = ChampionChallengerDialog(coord, tree_id=tid, theme="light")
        try:
            set_language("en")
            language_bus.language_changed.emit("en")
            qapp.processEvents()
            assert cc_dlg._lbl_eval.text() == "Evaluation file:"
            assert cc_dlg.table.horizontalHeaderItem(3).text() == "Delta (Challenger − Champion)"

            set_language("es")
            language_bus.language_changed.emit("es")
            qapp.processEvents()
            assert cc_dlg._lbl_eval.text() == "Archivo de evaluación:"
            assert cc_dlg.table.horizontalHeaderItem(3).text() == "Delta (Retador − Campeón)"
        finally:
            cc_dlg.close()
            cc_dlg.deleteLater()

        # 3. ECL IFRS 9 format-neutral labels and helper text
        ecl_dlg = ECLDialog(coord, tree_id=tid, theme="light")
        try:
            set_language("en")
            language_bus.language_changed.emit("en")
            qapp.processEvents()
            assert ecl_dlg._lbl_csv.text() == "Scored portfolio file:"
            assert "tabular file" in ecl_dlg._lbl_csv_hint.text()
            assert "CSV" not in ecl_dlg._lbl_csv_hint.text()

            set_language("es")
            language_bus.language_changed.emit("es")
            qapp.processEvents()
            assert ecl_dlg._lbl_csv.text() == "Archivo de cartera puntuada:"
            assert "archivo tabular" in ecl_dlg._lbl_csv_hint.text()
            assert "CSV" not in ecl_dlg._lbl_csv_hint.text()
        finally:
            ecl_dlg.close()
            ecl_dlg.deleteLater()

        # 4. Degradation alert localization in Validation & Stability
        set_language("en")
        assert _format_stability_value("alert_oos", "NONE", "BANKING") == ("None", False)
        assert _format_stability_value("alert_oot", "WARNING", "BANKING") == ("Warning", False)
        assert _format_stability_value("alert_oot", "CRITICAL", "BANKING") == ("Critical", False)
        set_language("es")
        assert _format_stability_value("alert_oos", "NONE", "BANKING") == ("Ninguna", False)
        assert _format_stability_value("alert_oot", "WARNING", "BANKING") == ("Advertencia", False)
        assert _format_stability_value("alert_oot", "CRITICAL", "BANKING") == ("Crítica", False)

        # 5. SummaryPanel Spanish localization: (clase=1), Holdout/CV/Sin validación, Validado MRM
        stamp = coord.get_governance_stamp(tid)
        sum_dto = SummaryDTO(
            tree_id=tid,
            tree_name="Tree 1",
            stamp=stamp,
            dataset_info=(("target", "bad"),),
            model_params=(("target_class", "1"),),
            validation_info=(("scheme", "holdout"),),
            governance_audit=(),
            prudential_disclaimer=None,
            validation_scheme="holdout",
        )
        set_language("es")
        rpt_es = format_summary_report(sum_dto)
        assert "bad (clase=1)" in rpt_es
        assert "Holdout" in rpt_es
        assert "BANKING — Validado MRM" in rpt_es
        assert "MRM Validated" not in rpt_es

        set_language("en")
        rpt_en = format_summary_report(sum_dto)
        assert "bad (class=1)" in rpt_en
        assert "BANKING — MRM Validated" in rpt_en

        # 6. Target variable label, Priors tab, Costs prose, UnivariateExport notice, Audit HUD button
        assert tr("step2_target_label", "en") == "Target variable:"
        assert tr("step2_target_label", "es") == "Variable objetivo:"
        assert tr("wiz2_adv_tab_priors", "en") == "Priors"
        assert tr("wiz2_adv_tab_priors", "es") == "Prob. a priori"
        assert "params_fingerprint" not in tr("wiz2_adv_costs_scope_growth", "en")
        assert "params_fingerprint" not in tr("wiz2_adv_costs_scope_growth", "es")
        assert "huella criptográfica SHA-256" in tr("wiz2_adv_costs_scope_growth", "es")
        assert "PD contables Point-in-Time (PIT) bajo IFRS 9" in tr("uni_exp_banking_notice", "es")
        assert "PDs" not in tr("uni_exp_banking_notice", "es")
        assert "NIIF" not in tr("uni_exp_banking_notice", "es")
        assert tr("term_banking_act_audit_trail", "en") == "View Audit Trail"
        assert tr("term_banking_act_audit_trail", "es") == "Ver bitácora de auditoría"
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)
