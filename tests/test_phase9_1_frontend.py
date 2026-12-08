"""Offscreen GUI and E2E tests for Phase 9.1B (DEC-52, DEC-53, DEC-54, DEC-55)."""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QTableWidget

from frontend_v3._shell_wiring import open_define_variable_dialog
from frontend_v3.action_registry import ActionPolicy
from frontend_v3.app import create_app
from frontend_v3.define_variable_dialog import DefineVariableDialog
from frontend_v3.gains_risks_panel_v2 import (
    GainsFormatDialog,
    GainsRisksPanelV2,
    _dto_to_charts_payload,
)
from frontend_v3.i18n import language_bus, set_language
from frontend_v3.model_wizard import ModelWizard
from frontend_v3.properties_hud import PropertiesHudWidget
from frontend_v3.rules_panel_v2 import (
    RULES_FORMATS,
    RulesExportPackager,
    RulesPanelV2,
    UNSEEN_POLICIES,
)
from frontend_v3.session_coordinator import SessionCoordinator
from frontend_v3.summary_panel_v2 import SummaryPanelV2, format_summary_markdown
from frontend_v3.theme import apply_palette, apply_theme
from frontend_v3.view_models import (
    ActionContext,
    GainsRisksSnapshotDTO,
    GovernanceStamp,
    RulesViewDTO,
    SummaryDTO,
    VariableProfileDTO,
)
from frontend_v3.workbench_shell import WorkbenchShell

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = create_app([])
    apply_palette("light", app)
    apply_theme("light", app)
    return app


def _write_correlated_csv(tmp_path: Path, name: str = "phase9_1.csv", n: int = 240) -> Path:
    path = tmp_path / name
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["x_primary", "x_surr", "score_int", "segment", "ignored_id", "bad"]
        )
        for i in range(n):
            x_primary = 20.0 + (i % 50) * 1.6
            x_surr = x_primary * 1.5 + (i % 3) * 0.2
            score_int = (i % 5) + 1
            seg = ("HIGH", "LOW", "MID")[i % 3]
            bad = 1 if (x_primary > 55.0 and i % 2 == 0) else (1 if i % 13 == 0 else 0)
            row = [
                "" if i in (1, 2) else f"{x_primary:.2f}",
                f"{x_surr:.2f}",
                score_int,
                "" if i == 3 else seg,
                f"ID_{i:04d}",
                bad,
            ]
            writer.writerow(row)
    return path


def _write_oot_csv(tmp_path: Path, name: str = "phase9_1_oot.csv", n: int = 90) -> Path:
    path = tmp_path / name
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["x_primary", "x_surr", "segment", "bad"])
        for i in range(n):
            x_primary = 22.0 + (i % 45) * 1.7
            x_surr = x_primary * 1.5 + (i % 2) * 0.3
            seg = ("HIGH", "LOW", "MID")[i % 3]
            bad = 1 if (x_primary > 52.0 and i % 2 == 0) else (1 if i % 11 == 0 else 0)
            writer.writerow([f"{x_primary:.2f}", f"{x_surr:.2f}", seg, bad])
    return path


def _crt_spec(*, scheme: str = "holdout", engine: str = "CRT") -> dict[str, object]:
    eng_params: dict[str, object]
    if engine == "CRT":
        eng_params = {"min_impurity_decrease": 1e-9, "max_surrogates": 3}
    elif engine in ("CHAID", "CHAID_EXHAUSTIVE"):
        eng_params = {"alpha_merge": 0.05, "alpha_split": 0.05}
    else:
        eng_params = {"alpha": 0.05, "bonferroni_family": 2, "qda_root_restriction": True}
    return {
        "engine": engine,
        "target": "bad",
        "target_type": "BINARY",
        "spec": {
            "x_primary": "CONTINUOUS",
            "x_surr": "CONTINUOUS",
            "score_int": "CONTINUOUS",
            "segment": "NOMINAL",
        },
        "predictors": ["x_primary", "x_surr", "score_int", "segment"],
        "target_class": 1,
        "class_labels": {0: "Good", 1: "Bad"},
        "weight_col": None,
        "population_col": None,
        "population_ok_values": (),
        "intervals": None,
        "scheme": scheme,
        "train_frac": 1.0 if scheme == "none" else 0.70,
        "k": 5,
        "seed": 42,
        "max_depth": 3,
        "min_child_size": 12,
        "min_child_weight": None,
        "engine_params": eng_params,
        "apply_jeffreys": True,
        "pd_floor": 0.0005,
    }


# ---------------------------------------------------------------------------
# DEC-52: Multi-variable DefineVariableDialog + VariableProfileDTO
# ---------------------------------------------------------------------------


def test_dec52_coordinator_describe_all_variables_and_dialog_panels(
    qapp: QApplication, tmp_path: Path
) -> None:
    set_language("en")
    csv_path = _write_correlated_csv(tmp_path)
    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path), tree_name="DEC52 Tree")
    coord.run_wizard_pipeline(tid, _crt_spec(engine="CHAID"))

    profiles = coord.describe_all_variables(tid, promote_target=True)
    assert len(profiles) == 6
    assert all(isinstance(p, VariableProfileDTO) for p in profiles)
    # Target promoted to Row 1 when promote_target=True.
    assert profiles[0].name == "bad"
    assert profiles[0].role == "target"

    # Open multi-variable DefineVariableDialog under CHAID.
    dlg_chaid = DefineVariableDialog(
        profiles,
        promote_target_first=True,
        engine="CHAID",
        quantile_provider=lambda col, k: coord.compute_variable_intervals(
            col, k, tree_id=tid
        ),
        theme="light",
    )
    assert dlg_chaid._list_vars.count() == 6
    # Row 0 is target with [Target] tag; Intervals disabled on target.
    assert dlg_chaid._list_vars.item(0).text().startswith("bad")
    assert "[Target]" in dlg_chaid._list_vars.item(0).text()
    assert dlg_chaid._btn_intervals.isEnabled() is False
    assert dlg_chaid._btn_intervals.toolTip() != ""

    # Select continuous predictor x_primary -> Continuous panel + Intervals enabled in CHAID.
    idx_x = next(i for i, p in enumerate(profiles) if p.name == "x_primary")
    dlg_chaid._list_vars.setCurrentRow(idx_x)
    assert dlg_chaid.column_name() == "x_primary"
    assert dlg_chaid._values_stack.currentIndex() == 1
    assert "Observed:" in dlg_chaid._lbl_observed_range.text()
    assert "Missing (<NaN>): 2" in dlg_chaid._lbl_missing.text()
    assert dlg_chaid._btn_intervals.isEnabled() is True

    # Select categorical predictor segment -> Valid table + Missing panel + Intervals disabled.
    idx_seg = next(i for i, p in enumerate(profiles) if p.name == "segment")
    dlg_chaid._list_vars.setCurrentRow(idx_seg)
    assert dlg_chaid._values_stack.currentIndex() == 0
    assert dlg_chaid._tbl_valid.rowCount() == 3
    assert "Missing (<NaN>): 1" in dlg_chaid._lbl_missing.text()
    assert dlg_chaid._btn_intervals.isEnabled() is False

    # Select low-cardinality integer score_int -> REM-16 alert visible; switch to ORDINAL resolves.
    idx_sc = next(i for i, p in enumerate(profiles) if p.name == "score_int")
    dlg_chaid._list_vars.setCurrentRow(idx_sc)
    assert dlg_chaid._alert_container.isHidden() is False
    dlg_chaid._btn_set_ordinal.click()
    assert dlg_chaid.selected_level() == "ORDINAL"
    assert dlg_chaid._alert_container.isHidden() is True
    assert dlg_chaid._values_stack.currentIndex() == 0
    assert dlg_chaid._btn_intervals.isEnabled() is False
    assert dlg_chaid.has_changes() is True
    assert dlg_chaid.edited_levels()["score_int"] == "ORDINAL"
    dlg_chaid.close()
    assert dlg_chaid._bus_connected is False

    # Under CRT, Intervals... must remain disabled even on a CONTINUOUS predictor.
    dlg_crt = DefineVariableDialog(
        profiles,
        selected_column="x_primary",
        promote_target_first=True,
        engine="CRT",
        theme="light",
    )
    assert dlg_crt.column_name() == "x_primary"
    assert dlg_crt._btn_intervals.isEnabled() is False
    assert dlg_crt._btn_intervals.toolTip() != ""
    dlg_crt.close()


def test_dec52_menu_retrain_requires_rem06_confirmation_and_wizard_step2(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    set_language("en")
    csv_path = _write_correlated_csv(tmp_path)
    settings = QSettings(str(tmp_path / "dec52.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        tid = coord.open_dataset(str(csv_path), tree_name="DEC52 Shell")
        shell.run_wizard_spec(tid, _crt_spec(engine="CHAID"))

        # Confirm destructive REM-06 is invoked when modifying a trained tree via menu.
        confirm_calls: list[tuple[str, str]] = []

        def _fake_exec(dlg_self: DefineVariableDialog) -> int:
            idx_sc = next(
                i for i, p in enumerate(dlg_self.profiles()) if p.name == "score_int"
            )
            dlg_self._list_vars.setCurrentRow(idx_sc)
            dlg_self._select_level("ORDINAL")
            return int(QDialog.DialogCode.Accepted)

        monkeypatch.setattr(DefineVariableDialog, "exec", _fake_exec)
        monkeypatch.setattr(
            shell,
            "_confirm_destructive",
            lambda title, body: (confirm_calls.append((title, body)) or False),
        )
        assert open_define_variable_dialog(shell) is False
        assert len(confirm_calls) == 1

        # Confirming retrains with the updated spec.
        monkeypatch.setattr(shell, "_confirm_destructive", lambda _t, _b: True)
        assert open_define_variable_dialog(shell) is True
        assert coord.get_tree_config(tid)["spec"]["score_int"] == "ORDINAL"

        # Wizard Step 2 builds full VariableProfileDTOs including valid_values.
        wiz = shell.open_model_wizard()
        assert wiz is not None
        wiz.page_algorithm.select_engine("CHAID_EXHAUSTIVE")
        idx_tgt = wiz.page_data._combo_target.findData("bad")
        wiz.page_data._combo_target.setCurrentIndex(idx_tgt)
        step2_profiles = wiz.page_data.build_variable_profiles()
        assert step2_profiles[0].name == "bad"
        assert step2_profiles[0].role == "target"
        seg_prof = next(p for p in step2_profiles if p.name == "segment")
        assert len(seg_prof.valid_values) == 3
        wiz.close()
    finally:
        shell.close()


# ---------------------------------------------------------------------------
# DEC-53: 6 Rules formats, contextual Use labels & Include surrogates, policy
# ---------------------------------------------------------------------------


def test_dec53_rules_six_formats_contextual_options_and_unseen_policy(
    qapp: QApplication, tmp_path: Path
) -> None:
    set_language("en")
    assert tuple(code for code, _ in UNSEEN_POLICIES) == ("exclude", "majority", "error")
    assert tuple(code for code, _ in RULES_FORMATS) == (
        "sql",
        "sql_select",
        "sql_assign",
        "python",
        "decision",
        "markdown",
    )

    csv_path = _write_correlated_csv(tmp_path)
    coord = SessionCoordinator()

    # 1. CRT tree -> has_surrogates == True.
    t_crt = coord.open_dataset(str(csv_path), tree_name="CRT Surr")
    coord.run_wizard_pipeline(t_crt, _crt_spec(engine="CRT"))

    panel = RulesPanelV2(theme="light")
    assert [
        panel._combo_unseen.itemData(i) for i in range(panel._combo_unseen.count())
    ] == ["exclude", "majority", "error"]
    assert panel._combo_fmt.count() == 6

    for fmt_code in ("sql", "sql_select", "sql_assign", "python", "decision", "markdown"):
        dto = coord.get_rules(
            t_crt,
            fmt=fmt_code,
            unseen_policy="majority",
            include_surrogates=(fmt_code in ("sql", "sql_select", "sql_assign", "python")),
            table_name="credit_portfolio",
            use_labels=True,
        )
        assert dto.has_surrogates is True
        assert dto.raw_code.strip() != ""
        panel.set_rules(dto)
        packaged = panel.packaged_text()
        assert packaged.strip() != ""
        assert dto.stamp.params_fingerprint in packaged
        assert panel.code_view.toPlainText() == packaged

        # Strict contextual enabling: Use labels ONLY in Decision.
        assert panel._chk_use_labels.isEnabled() is (fmt_code == "decision")
        # Include surrogates ONLY in SQL / Python when has_surrogates is True.
        assert panel._chk_surrogates.isEnabled() is (
            fmt_code in ("sql", "sql_select", "sql_assign", "python")
        )
        # Table name visible only in sql_select / sql_assign.
        assert panel._edt_table_name.isHidden() is (
            fmt_code not in ("sql_select", "sql_assign")
        )

    # Verify Decision format respects use_labels=True vs False.
    dec_labels = coord.get_rules(t_crt, fmt="decision", use_labels=True)
    dec_raw = coord.get_rules(t_crt, fmt="decision", use_labels=False)
    assert dec_labels.raw_code.strip() != ""
    assert dec_raw.raw_code.strip() != ""
    assert "// --- Governance Audit Block ---" in RulesExportPackager.package(dec_labels)

    # 2. CHAID tree -> has_surrogates == False -> chkRulesSurrogates disabled with tooltip.
    t_chaid = coord.create_tree_session("CHAID No Surr")
    coord.run_wizard_pipeline(t_chaid, _crt_spec(engine="CHAID"))
    dto_chaid = coord.get_rules(t_chaid, fmt="sql", unseen_policy="error")
    assert dto_chaid.has_surrogates is False
    panel.set_rules(dto_chaid)
    assert panel._chk_surrogates.isEnabled() is False
    assert panel._chk_surrogates.isChecked() is False
    assert "surrogate" in panel._chk_surrogates.toolTip().lower()
    panel.close()


# ---------------------------------------------------------------------------
# DEC-54: Hold sort order constant based on Training Data
# ---------------------------------------------------------------------------


def test_dec54_hold_training_order_dialog_chip_sort_disable_and_charts(
    qapp: QApplication, tmp_path: Path
) -> None:
    set_language("en")

    # 1. GainsFormatDialog exposes #chkGainsHoldTrainingOrder and returns it.
    dlg = GainsFormatDialog(gains_by="leaf", hold_training_order=True, theme="light")
    assert dlg._chk_hold_training_order.objectName() == "chkGainsHoldTrainingOrder"
    assert dlg._chk_hold_training_order.isChecked() is True
    assert dlg._chk_hold_training_order.isEnabled() is True
    assert dlg._chk_hold_training_order.toolTip() != ""
    assert dlg.format_options()["hold_training_order"] is True
    dlg._rb_percentiles.setChecked(True)
    assert dlg._chk_hold_training_order.isEnabled() is True
    dlg.close()

    # 2. Panel locks table & GainsCharts to Training order on Testing/OOT, shows chip, disables combo.
    stamp = GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint="fp_dec54",
        apply_jeffreys=True,
        pd_floor=0.0005,
    )
    cols = (
        "label", "pd", "n", "n_good", "n_bad", "bad_rate",
        "n_cum", "n_bad_cum", "bad_rate_cum", "lift_cum",
        "pop_cum_pct", "bad_cum_pct",
    )
    # On Training: L3 (0.40) > L2 (0.20) > L1 (0.05).
    dto_train = GainsRisksSnapshotDTO(
        tree_id="t54",
        active_sample="Training",
        gains_by="leaf",
        gains_columns=cols,
        gains_rows=(
            ("L1", 0.05, 400, 380, 20, 0.05, 400, 20, 0.05, 0.35, 0.50, 0.14),
            ("L2", 0.20, 200, 160, 40, 0.20, 600, 60, 0.10, 0.70, 0.75, 0.43),
            ("L3", 0.40, 200, 120, 80, 0.40, 800, 140, 0.175, 1.00, 1.00, 1.00),
        ),
        roc_points=(), gains_curve=(), lift_curve=(),
        confusion_labels=("Good", "Bad"), confusion_matrix=((660.0, 20.0), (40.0, 80.0)),
        risk_estimate=None, risk_se=None, oos_metrics=(), cv_folds_summary=(), oot_stability=(),
        stale_eval=False, stamp=stamp,
        hold_training_order=True,
        training_label_order=("L1", "L2", "L3"),
    )
    # On Testing: rank-order reversal — L2 has higher realized bad_rate (0.50) than L3 (0.15)!
    dto_test_held = GainsRisksSnapshotDTO(
        tree_id="t54",
        active_sample="Testing",
        gains_by="leaf",
        gains_columns=cols,
        gains_rows=(
            ("L1", 0.05, 100, 95, 5, 0.05, 100, 5, 0.05, 0.25, 0.50, 0.10),
            ("L2", 0.20, 50, 25, 25, 0.50, 150, 30, 0.20, 0.85, 0.75, 0.65),
            ("L3", 0.40, 50, 42, 8, 0.16, 200, 38, 0.19, 1.00, 1.00, 1.00),
        ),
        roc_points=(), gains_curve=(), lift_curve=(),
        confusion_labels=("Good", "Bad"), confusion_matrix=((160.0, 5.0), (10.0, 25.0)),
        risk_estimate=None, risk_se=None, oos_metrics=(), cv_folds_summary=(), oot_stability=(),
        stale_eval=False, stamp=stamp,
        hold_training_order=True,
        training_label_order=("L1", "L2", "L3"),
    )

    panel = GainsRisksPanelV2(theme="light")
    panel.set_snapshot(dto_train)
    # On Training: chip hidden, sort combo enabled, rows L3 -> L2 -> L1 (default rate_desc).
    assert panel._lbl_order_locked.isHidden() is True
    assert panel._combo_gains_sort.isEnabled() is True
    assert [panel._tbl_gains.item(r, 0).text() for r in range(3)] == ["L3", "L2", "L1"]

    # Switch to Testing with hold_training_order=True: keeps Training visual order L3, L2, L1!
    panel.set_snapshot(dto_test_held)
    assert panel._lbl_order_locked.isHidden() is False
    assert panel._lbl_order_locked.text() == "Training order held"
    assert panel._combo_gains_sort.isEnabled() is False
    assert panel._combo_gains_sort.toolTip() != ""
    assert [panel._tbl_gains.item(r, 0).text() for r in range(3)] == ["L3", "L2", "L1"]
    # Charts preserve L3 -> L2 -> L1 so reversal (0.16 then 0.50) is exposed.
    resp_meta = panel.gains_charts._charts["response"]._point_meta
    assert [m["node_label"] for m in resp_meta] == ["L3", "L2", "L1"]

    # Spanish translation check on chip.
    set_language("es")
    panel.retranslate_ui()
    assert panel._lbl_order_locked.text() == "Orden de Entrenamiento fijado"
    set_language("en")
    panel.retranslate_ui()

    # Direct _dto_to_charts_payload with hold_training_order=True respects training_label_order.
    payload_held = _dto_to_charts_payload(dto_test_held)
    assert payload_held is not None
    assert [r["label"] for r in payload_held["rows"]] == ["L1", "L2", "L3"]
    panel.close()

    # 3. Coordinator propagation of hold_training_order.
    csv_path = _write_correlated_csv(tmp_path)
    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path), tree_name="DEC54 Coord")
    coord.run_wizard_pipeline(tid, _crt_spec(engine="CRT"))
    dto_coord = coord.get_gains_risks(tid, sample="Testing", hold_training_order=True)
    assert dto_coord.hold_training_order is True
    assert len(dto_coord.training_label_order) >= 2


# ---------------------------------------------------------------------------
# DEC-55: scheme="none" (No validation, 100% Training) E2E + MRM warnings
# ---------------------------------------------------------------------------


def test_dec55_e2e_scheme_none_wizard_warnings_and_action_policy(
    qapp: QApplication, tmp_path: Path
) -> None:
    set_language("es")
    csv_path = _write_correlated_csv(tmp_path)
    oot_path = _write_oot_csv(tmp_path)
    settings = QSettings(str(tmp_path / "dec55.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")

    try:
        tid = coord.open_dataset(str(csv_path), tree_name="Unvalidated E2E")

        # 1. ModelWizard Step 4 & Step 5 with scheme="none" in Spanish.
        wiz = shell.open_model_wizard()
        assert wiz is not None
        wiz.restart()
        wiz.page_algorithm.select_engine("CRT")
        wiz.next()
        idx_tgt = wiz.page_data._combo_target.findData("bad")
        wiz.page_data._combo_target.setCurrentIndex(idx_tgt)
        wiz.next()
        wiz.page_predictors.select_predictors(["x_primary", "x_surr", "segment"])
        wiz.next()

        # Step 4: select No validation (100% training) -> disables Holdout & CV, shows amber warning.
        val_step = wiz.page_validation
        val_step._rb_none.setChecked(True)
        assert val_step.validation_scheme() == "none"
        assert val_step._holdout_box.isEnabled() is False
        assert val_step._cv_box.isEnabled() is False
        assert val_step._none_warning_box.isHidden() is False
        assert val_step._none_warning_box.property("severity") == "warn"
        assert "100%" in val_step._lbl_none_warning.text()

        # Step 5 summary reflects Spanish "Sin validación (100% entrenamiento)".
        wiz.next()
        assert wiz.currentPage() is wiz.page_governance
        assert "Sin validación (100% entrenamiento)" in wiz.page_governance._sum_vals["validation"].text()

        # Finish wizard -> trains E2E without invoking evaluate_oos.
        wiz.accept()

        # 2. ActionRegistry: act_evaluate_oos disabled with tooltip, act_sample_test disabled, act_load_oot enabled!
        act_oos = shell.action_registry["act_evaluate_oos"]
        act_load_oot = shell.action_registry["act_load_oot"]
        act_sample_test = shell.action_registry["act_sample_test"]
        assert act_oos.isEnabled() is False
        assert act_oos.toolTip() != ""
        assert act_sample_test.isEnabled() is False
        assert act_load_oot.isEnabled() is True

        # 3. Verify localized MRM warning across SummaryPanelV2, PropertiesHudWidget, and OOS/OOT Stability.
        sp = shell.workspace.summary_panel
        assert sp._unvalidated_banner.isHidden() is False
        assert "SIN VALIDAR" in sp._lbl_unvalidated_text.text()
        assert "SIN VALIDAR" in sp.report_text()
        assert "SIN VALIDAR" in sp.report_html()

        hud = shell.properties_hud
        assert hud._lbl_unvalidated.isHidden() is False
        assert hud._lbl_unvalidated.property("severity") == "warn"
        assert "SIN VALIDAR" in hud._lbl_unvalidated.text()
        assert hud._lbl_unvalidated.toolTip() != ""

        gr = shell.workspace.gains_risks_panel
        gr.select_subview("oos_oot")
        assert gr._stability_unvalidated_banner.isHidden() is False
        assert "OOT" in gr._lbl_stab_unvalidated.text()
        assert gr._lbl_stab_empty.isHidden() is True

        # Switch to English -> live retranslation updates all 3 surfaces to UNVALIDATED.
        shell.set_language_code("en")
        assert "UNVALIDATED — 100% Training" in sp._lbl_unvalidated_text.text()
        assert "UNVALIDATED — 100% Training" in hud._lbl_unvalidated.text()
        assert "UNVALIDATED — 100% Training" in gr._lbl_stab_unvalidated.text()
        md = format_summary_markdown(coord.get_summary(tid))
        assert "UNVALIDATED — 100% Training" in md

        # 4. External OOT loading still works cleanly on scheme="none"!
        oot_dto = coord.load_and_evaluate_oot(str(oot_path), tree_id=tid)
        assert oot_dto.n_oot == 90
        shell._sync_from_coordinator()
        gr_dto = coord.get_gains_risks(tid)
        assert gr_dto.validation_scheme == "none"
        assert len(gr_dto.oot_stability) > 0
        assert gr._stability_unvalidated_banner.isHidden() is False
        assert gr._tbl_stability.rowCount() > 0

        # Coordinator evaluate_oos fails fast on scheme="none".
        with pytest.raises(ValueError, match="validation_scheme='none'"):
            coord.evaluate_oos(tid)
    finally:
        set_language("en")
        shell.close()


def test_dec55_action_policy_direct_matrix(qapp: QApplication) -> None:
    set_language("en")
    ctx_none = ActionContext(
        flow_state="TRAINED",
        active_sample="Training",
        governance_mode="BANKING",
        selection_state="NONE",
        busy=False,
        has_oos=False,
        has_cv=False,
        has_oot=False,
        is_dirty=True,
        has_saved_path=False,
        can_undo=False,
        can_redo=False,
        manual_overrides_count=0,
        target_type="binary",
        validation_scheme="none",
    )
    vis_oos, en_oos, tip_oos = ActionPolicy.evaluate("act_evaluate_oos", ctx_none)
    assert vis_oos is True
    assert en_oos is False
    assert tip_oos is not None and "OOT" in tip_oos

    vis_oot, en_oot, _tip_oot = ActionPolicy.evaluate("act_load_oot", ctx_none)
    assert vis_oot is True
    assert en_oot is True

    vis_st, en_st, _tip_st = ActionPolicy.evaluate("act_sample_test", ctx_none)
    assert vis_st is True
    assert en_st is False
