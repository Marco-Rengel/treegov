"""Automated headless E2E and unit tests for Ola 3C panels, 7 exports, and WorkbenchShell."""

from __future__ import annotations

import ast
import csv
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QHeaderView, QTextBrowser

from treegov.gui._shell_wiring import (
    _adapt_population_profile,
    _adapt_target_profile,
    _adapt_weight_valid,
)
from treegov.gui.app import create_app
from treegov.gui.clipboard_utils import format_table_to_tsv
from treegov.gui.data_viewer import DataViewerV2
from treegov.gui.export_utils import (
    export_gains_chart,
    export_gains_table,
    export_model_artifact,
    export_risk_table,
    export_rules_file,
    export_summary_file,
    export_tree_html5,
)
from treegov.gui.gains_risks_panel import (
    GAINS_SORT_OPTIONS,
    GainsFormatDialog,
    GainsRisksPanelV2,
    _dto_to_charts_payload,
)
from treegov.gui.i18n import language_bus, set_language
from treegov.gui.rules_panel import RulesExportPackager, RulesPanelV2
from treegov.gui.session_coordinator import SessionCoordinator
from treegov.gui.summary_panel import SummaryPanelV2
from treegov.gui.theme import apply_palette, apply_theme
from treegov.gui.view_models import (
    DataPageDTO,
    GainsRisksSnapshotDTO,
    GovernanceStamp,
    NodeViewDTO,
    RulesViewDTO,
    SummaryDTO,
    TreeViewSnapshot,
)
from treegov.gui.workbench_shell import WorkbenchShell

REPO_ROOT = Path(__file__).resolve().parent.parent

OLA3C_MODULES: tuple[str, ...] = (
    "data_viewer.py",
    "gains_risks_panel.py",
    "summary_panel.py",
    "rules_panel.py",
    "export_utils.py",
    "_shell_wiring.py",
    "_shell_workspace.py",
    "_shell_menus.py",
    "workbench_shell.py",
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


def _write_synthetic_csv(tmp_path: Path, n_rows: int = 240) -> Path:
    csv_path = tmp_path / "synthetic_credit.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["bad", "income", "age", "region"])
        for i in range(n_rows):
            income = 20000 + (i % 40) * 1500
            age = 22 + (i % 35)
            region = ("North", "South", "East")[i % 3]
            bad = 1 if (income < 38000 and i % 2 == 0) else (1 if i % 11 == 0 else 0)
            writer.writerow([bad, income, age, region])
    return csv_path


def _wizard_spec_for(mode: str) -> dict[str, object]:
    is_bank = mode == "BANKING"
    return {
        "engine": "CRT",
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
        "max_depth": 3,
        "min_child_size": 15,
        "min_child_weight": None,
        "engine_params": {"min_impurity_decrease": 1e-9, "max_surrogates": 3},
        "apply_jeffreys": is_bank,
        "pd_floor": 0.0005 if is_bank else None,
    }


def test_e2e_workbench_two_trees_banking_and_research_plus_prune(
    qapp: QApplication, tmp_path: Path
) -> None:
    set_language("en")
    csv_path = _write_synthetic_csv(tmp_path)
    settings = QSettings(str(tmp_path / "ui.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")

    # Tree 1: BANKING.
    t1 = coord.open_dataset(str(csv_path), tree_name="Tree Banking")
    shell.run_wizard_spec(t1, _wizard_spec_for("BANKING"))

    assert shell.current_mode == "BANKING"
    assert not shell.properties_hud.isHidden()
    assert shell.toolbar_gov_pill_action.isVisible()
    assert "Validation" in shell.top_level_menus[4].title()
    assert len(shell.workspace.tree_canvas._node_items) >= 3
    assert len(shell.tree_map._positions) >= 3

    # All 5 South tabs switched to Page 1 (live v2 panels).
    for stack in shell.workspace._stacks:
        assert stack.currentIndex() == 1

    # Prune Branch from TreeCanvas -> SessionCoordinator.intervene_prune_branch (DEC-31).
    before_nodes = len(shell.workspace.tree_canvas._node_items)
    internal_ids = [
        nid
        for nid, item in shell.workspace.tree_canvas._node_items.items()
        if not item.node_dto.is_leaf and nid != 0
    ]
    if internal_ids:
        target_nid = internal_ids[0]
        shell.workspace.tree_canvas.prune_branch_requested.emit(
            target_nid, "Monotonicity", "Pruned for MRM monotonicity alignment."
        )
        assert len(shell.workspace.tree_canvas._node_items) < before_nodes

    # Tree 2: RESEARCH in parallel on the same workspace.
    t2 = coord.create_tree_session("Tree Research")
    shell.run_wizard_spec(t2, _wizard_spec_for("RESEARCH"))
    shell._select_tree(t2)

    assert shell.current_mode == "RESEARCH"
    assert "Analysis" in shell.top_level_menus[4].title()

    # Evaluate OOS auto-navigates to Gains & Risks -> OOS / OOT Stability (ZG-05).
    shell._on_evaluate_oos()
    assert shell.active_subtab_index == 2
    assert shell.workspace.gains_risks_panel.current_subview_index == 3

    # Clean shutdown & _detach_bus() (MAY-04).
    shell.close()
    assert shell._bus_connected is False
    assert shell.workspace.tree_canvas._bus_connected is False
    assert shell.tree_map._bus_connected is False
    language_bus.language_changed.emit("es")
    set_language("en")


def test_data_viewer_v2_pagination_column_order_and_tsv(qapp: QApplication) -> None:
    stamp = GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint="fp_dv",
        apply_jeffreys=True,
        pd_floor=0.0005,
    )
    page = DataPageDTO(
        tree_id="t1",
        active_sample="Training",
        node_ids=(2,),
        columns=("income", "bad", "w_col"),
        column_roles=(("bad", "target"), ("w_col", "weight")),
        rows=((12345.6789, 1, 1.5), (50000.0, 0, None)),
        offset=0,
        limit=2,
        total_rows=6,
        precision_hints=(("income", 4),),
        stamp=stamp,
    )
    dv = DataViewerV2(theme="light")
    requested: list[tuple[int, int]] = []
    dv.page_requested.connect(lambda off, lim: requested.append((off, lim)))
    dv.set_page(page)

    # Original column order preserved with role badges.
    model = dv.table_view.model()
    assert model.headerData(0, Qt.Orientation.Horizontal) == "income"
    assert "[Target]" in model.headerData(1, Qt.Orientation.Horizontal)
    assert "[Weight]" in model.headerData(2, Qt.Orientation.Horizontal)

    # Next page emits (2, 2).
    dv._btn_next.click()
    assert requested == [(2, 2)]

    # Ctrl+C -> TSV uses dot decimals and empty cell for None.
    tsv = format_table_to_tsv(dv.table_view)
    assert "12345.6789" in tsv
    assert "None" not in tsv
    dv.close()


def test_gains_risks_panel_v2_and_format_dialog_dec02(qapp: QApplication) -> None:
    # DEC-02 mutual enabling in GainsFormatDialog.
    dlg = GainsFormatDialog(gains_by="leaf", target_type="binary", theme="light")
    assert dlg._chk_cumulative.isEnabled() is True
    assert dlg._combo_increment.isEnabled() is False
    assert dlg._chk_display_chart.isEnabled() is False

    dlg._rb_percentiles.setChecked(True)
    assert dlg._chk_cumulative.isEnabled() is False
    assert dlg._combo_increment.isEnabled() is True
    assert dlg._chk_display_chart.isEnabled() is True
    dlg.close()

    dlg_cont = GainsFormatDialog(
        gains_by="percentile", target_type="continuous", theme="light"
    )
    assert dlg_cont._chk_target_pct.isEnabled() is False
    assert dlg_cont._chk_display_chart.isEnabled() is False
    dlg_cont.close()

    # GainsRisksPanelV2: 4 sub-views, exact 9 executive columns (DEC-51), zero WOE/IV.
    set_language("en")
    stamp_res = GovernanceStamp.from_summary_fields(
        governance_mode="RESEARCH",
        params_fingerprint="fp_res",
        apply_jeffreys=False,
        pd_floor=None,
    )
    dto = GainsRisksSnapshotDTO(
        tree_id="t1",
        active_sample="Testing",
        gains_by="leaf",
        gains_columns=(
            "label", "pd", "n", "n_good", "n_bad", "bad_rate",
            "n_cum", "n_bad_cum", "bad_rate_cum", "lift_cum",
            "n_decum", "pop_cum_pct", "bad_cum_pct", "WOE", "IV",
        ),
        gains_rows=(
            ("L2", 0.4273, 54, 31, 23, 0.4273, 54, 23, 0.4273, 2.154, 1748, 0.0309, 0.2300, 0.5, 0.1),
            ("L1", 0.0454, 1694, 1617, 77, 0.0454, 1748, 100, 0.0572, 1.000, 1694, 1.0000, 1.0000, -0.2, 0.05),
        ),
        roc_points=((0.0, 0.0), (1.0, 1.0)),
        gains_curve=((0.5, 0.8), (1.0, 1.0)),
        lift_curve=((0.5, 1.6), (1.0, 1.0)),
        confusion_labels=("Event", "Non-event"),
        confusion_matrix=((20.0, 5.0), (10.0, 65.0)),
        risk_estimate=0.15,
        risk_se=0.03,
        oos_metrics=(
            ("n_test", 750.0),
            ("n_events", 50.0),
            ("auc", 0.82),
            ("gini", 0.6423),
            ("hl_df", 7.0),
            ("hl_groups", 10.0),
            ("brier", 0.0512),
        ),
        cv_folds_summary=(),
        oot_stability=(("psi_flag", "STABLE"), ("psi", 0.0412)),
        stale_eval=False,
        stamp=stamp_res,
    )
    panel = GainsRisksPanelV2(theme="light")
    panel.set_snapshot(dto)

    # Short non-clipped sub-tab label for Risks (DEC-80).
    risks_btn_txt = panel._sub_buttons[2].text()
    assert risks_btn_txt == "Risks"
    assert "Risks _Classification" not in risks_btn_txt

    tbl = panel._tbl_gains
    assert tbl.columnCount() == 9
    assert (
        tbl.horizontalHeader().sectionResizeMode(0)
        == QHeaderView.ResizeMode.ResizeToContents
    )
    assert tbl.horizontalHeader().stretchLastSection() is False
    assert tbl.alternatingRowColors() is True

    headers = [
        tbl.horizontalHeaderItem(c).text()
        for c in range(tbl.columnCount())
    ]
    assert headers == [
        "Node",
        "Node: n",
        "Node: %",
        "Events: n",
        "Event Rate (%)",
        "Gain: n",
        "Gain (%)",
        "Index (%)",
        "Cum. Pop (%)",
    ]
    for forbidden in ("WOE", "IV", "n_good", "n_decum", "bad_rate_cum", "PD"):
        assert all(forbidden not in h for h in headers)

    # Row 0 formatted with dot decimal (DEC-10) in default descending order.
    assert tbl.item(0, 0).text() == "L2"
    assert tbl.item(0, 1).text() == "54"
    assert tbl.item(0, 2).text() == "3.09%"
    assert tbl.item(0, 3).text() == "23"
    assert tbl.item(0, 4).text() == "42.73%"
    assert tbl.item(0, 5).text() == "23"
    assert tbl.item(0, 6).text() == "23.00%"
    assert tbl.item(0, 7).text() == "215.4%"
    assert tbl.item(0, 8).text() == "3.09%"

    # Copy Table (TSV) button copies full visible table with headers.
    assert panel._btn_copy_gains.objectName() == "btnCopyGainsTable"
    panel._btn_copy_gains.click()
    clip = QApplication.clipboard()
    assert clip is not None
    copied_gains = clip.text()
    assert "Node\tNode: n\tNode: %" in copied_gains
    assert "42.73%" in copied_gains and "215.4%" in copied_gains and "WOE" not in copied_gains

    # Ascending / descending sort selector reorders rows and recalculates cumulatives.
    assert panel._combo_gains_sort.objectName() == "comboGainsSort"
    panel._combo_gains_sort.setCurrentIndex(1)  # Lowest first (asc)
    assert tbl.item(0, 0).text() == "L1"
    assert tbl.item(0, 4).text() == "4.54%"
    assert tbl.item(0, 5).text() == "77"
    assert tbl.item(0, 6).text() == "77.00%"
    assert tbl.item(0, 7).text() == "79.5%"
    assert tbl.item(0, 8).text() == "96.91%"
    assert tbl.item(1, 0).text() == "L2"
    assert tbl.item(1, 5).text() == "100"
    assert tbl.item(1, 6).text() == "100.00%"
    assert tbl.item(1, 7).text() == "100.0%"
    assert tbl.item(1, 8).text() == "100.00%"
    panel._combo_gains_sort.setCurrentIndex(0)  # Back to Highest first (desc)
    assert tbl.item(0, 0).text() == "L2"
    assert tbl.item(0, 7).text() == "215.4%"

    # TSV copy via clipboard_utils preserves clean 9-column dot-decimal layout.
    tsv = format_table_to_tsv(tbl)
    assert "42.73%" in tsv and "215.4%" in tsv and "WOE" not in tsv

    # BANKING tri-state header switches col 3/4 to Bad: n / PD (%).
    stamp_bank = GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint="fp_bnk",
        apply_jeffreys=True,
        pd_floor=0.0005,
    )
    dto_bank = GainsRisksSnapshotDTO(
        tree_id="t1", active_sample="Testing", gains_by="leaf",
        gains_columns=("node_id", "n", "pct_total", "bad", "pd", "cum_bad", "gain_pct", "lift", "cum_pop_pct"),
        gains_rows=((2, 54, 3.09, 23, 42.73, 23, 23.0, 2.154, 3.09),),
        roc_points=(), gains_curve=(), lift_curve=(),
        confusion_labels=("Non-event", "Event"),
        confusion_matrix=((65.0, 5.0), (10.0, 20.0)),
        risk_estimate=None, risk_se=None,
        oos_metrics=(), cv_folds_summary=(), oot_stability=(),
        stale_eval=False, stamp=stamp_bank,
    )
    panel.set_snapshot(dto_bank)
    assert tbl.columnCount() == 9
    assert tbl.horizontalHeaderItem(3).text() == "Bad: n"
    assert tbl.horizontalHeaderItem(4).text() == "PD (%)"
    assert tbl.item(0, 2).text() == "3.09%"
    assert tbl.item(0, 4).text() == "42.73%"
    assert tbl.item(0, 7).text() == "215.4%"

    # Risks & Classification: executive header + presentation calculation from matrix + Copy.
    panel.select_subview("risks")
    assert panel.current_subview_index == 2
    assert panel._lbl_risks_title.text() == "Misclassification Matrix"
    risk_txt = panel._lbl_risk_est.text()
    assert "0.1500" in risk_txt  # (5 + 10) / 100
    assert "0.0357" in risk_txt  # sqrt(0.15 * 0.85 / 100)
    assert "85.00%" in risk_txt  # (65 + 20) / 100
    panel._btn_copy_risks.click()
    assert "Non-event" in clip.text() and "65" in clip.text()

    # OOS / OOT Stability: readable localized labels, integer counts without .0000, 4dp reals + Copy.
    panel.set_snapshot(dto)
    panel.select_subview("oos_oot")
    assert panel.current_subview_index == 3
    st_tbl = panel._tbl_stability
    assert (
        st_tbl.horizontalHeader().sectionResizeMode(0)
        == QHeaderView.ResizeMode.ResizeToContents
    )
    stab_map = {
        st_tbl.item(r, 1).text(): st_tbl.item(r, 2).text()
        for r in range(st_tbl.rowCount())
    }
    assert stab_map["Test Observations (N)"] == "750"
    assert stab_map["Observed Events"] == "50"
    assert stab_map["Hosmer-Lemeshow Degrees of Freedom"] == "7"
    assert stab_map["Hosmer-Lemeshow Groups"] == "10"
    assert stab_map["ROC AUC"] == "0.8200"
    assert stab_map["Gini Coefficient"] == "0.6423"
    assert stab_map["Brier Score"] == "0.0512"
    assert stab_map["PSI Stability Status"] == "Low shift"
    assert stab_map["Population Stability Index (PSI)"] == "0.0412"
    for raw_key in ("n_test", "n_events", "hl_df", "hl_groups", "psi_flag"):
        assert raw_key not in stab_map
    panel._btn_copy_stability.click()
    assert "Test Observations (N)\t750" in clip.text()
    assert "0.6423" in clip.text()

    # Spanish localization check on OOS / OOT labels and Risks button.
    set_language("es")
    panel.retranslate_ui()
    assert panel._sub_buttons[2].text() == "Riesgos"
    es_metrics = [st_tbl.item(r, 1).text() for r in range(st_tbl.rowCount())]
    assert "Observaciones de Prueba (N)" in es_metrics
    assert "Coeficiente de Gini" in es_metrics
    set_language("en")
    panel.close()


def test_summary_and_rules_panel_v2_br03_tristate(qapp: QApplication) -> None:
    raw_sql = (
        "-- TreeGov Model Fingerprint: fp_123\n"
        "-- Unseen policy: exclude\n"
        "SELECT CASE WHEN income <= 30000 THEN 0.25 ELSE 0.05 END AS prediction_score;"
    )
    for mode, apply_j, floor, expected_locked in (
        ("BANKING", True, 0.0005, True),
        ("RESEARCH", False, None, False),
        ("CUSTOM", True, 0.0003, True),
    ):
        stamp = GovernanceStamp.from_summary_fields(
            governance_mode=mode,
            params_fingerprint="fp_123",
            apply_jeffreys=apply_j,
            pd_floor=floor,
        )
        sdto = SummaryDTO(
            tree_id="t1",
            tree_name="Tree 1",
            dataset_info=(("rows", "240"), ("target", "bad")),
            model_params=(("engine", "CRT"), ("n_nodes", "7"), ("n_terminal", "4"), ("max_depth", "3")),
            validation_info=(("scheme", "holdout"), ("n_train", "168"), ("n_test", "72"), ("auc", "0.825")),
            governance_audit=(("pd_floor", str(floor)), ("apply_jeffreys", str(apply_j))),
            prudential_disclaimer=None,
            stamp=stamp,
        )
        sp = SummaryPanelV2(theme="light")
        sp.set_summary(sdto)
        assert isinstance(sp.report_view, QTextBrowser)
        assert sp.report_view.objectName() == "summaryReportView"
        assert sp.report_view.isReadOnly() is True
        assert sp.report_view.openExternalLinks() is False
        assert sp._custom_banner.isHidden() is (mode != "CUSTOM")
        assert sp._lbl_prudential.isHidden() is (mode != "BANKING")

        html_out = sp.report_html()
        for bold_heading in (
            "<b>1. MODEL &amp; PROJECT</b>",
            "<b>2. VALIDATION &amp; PARTITION</b>",
            "<b>3. GOVERNANCE &amp; CALIBRATION</b>",
            "<b>4. PERFORMANCE METRICS</b>",
        ):
            assert bold_heading in html_out

        txt = sp.report_text()
        for heading in (
            "1. MODEL & PROJECT",
            "2. VALIDATION & PARTITION",
            "3. GOVERNANCE & CALIBRATION",
            "4. PERFORMANCE METRICS",
        ):
            assert heading in txt
        assert "fp_123" in txt
        assert "0.8250" in txt
        if mode == "RESEARCH":
            assert "PD Floor" not in txt
            assert "Jeffreys" not in txt
            assert "BCBS" not in txt
            assert "IFRS 9" not in txt
        elif mode == "CUSTOM":
            assert "Relaxed Invariants" in txt
        else:
            assert "PD Floor" in txt
            assert "Jeffreys" in txt

        # Copy Report button copies clean plain text without HTML tags.
        assert sp._btn_copy_report.objectName() == "btnCopySummaryReport"
        sp._btn_copy_report.click()
        clip = QApplication.clipboard()
        assert clip is not None and clip.text() == txt
        assert "<b>" not in clip.text() and "<table" not in clip.text()

        # HTML escaping (REM-10) & dark retheme check.
        sp.retheme("dark")
        assert "<b>1. MODEL &amp; PROJECT</b>" in sp.report_html()
        xss_dto = SummaryDTO(
            tree_id="t_xss",
            tree_name="<script>alert(1)</script>",
            dataset_info=(),
            model_params=(),
            validation_info=(),
            governance_audit=(),
            prudential_disclaimer=None,
            stamp=stamp,
        )
        sp.set_summary(xss_dto)
        assert "<script>" not in sp.report_html()
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in sp.report_html()
        sp.close()

        rdto = RulesViewDTO(
            tree_id="t1",
            tree_name="Tree 1",
            format="sql",
            unseen_policy="exclude",
            selected_node_ids=(),
            raw_code=raw_sql,
            include_audit_block=True,
            audit_block_locked=expected_locked,
            stamp=stamp,
        )
        rp = RulesPanelV2(theme="light")
        rp.set_rules(rdto)
        assert rp._chk_audit.isEnabled() is (not expected_locked)
        packaged = rp.packaged_text()
        # Raw exporter lines 0..2 preserved intact (zero regression on test_exporters).
        lines = packaged.splitlines()
        assert lines[0] == "-- TreeGov Model Fingerprint: fp_123"
        assert lines[1] == "-- Unseen policy: exclude"
        assert lines[2].startswith("SELECT CASE")
        if mode == "CUSTOM":
            assert "NON-REGULATORY" in packaged
        if mode == "RESEARCH":
            rp._chk_audit.setChecked(False)
            assert "Governance Mode:" not in rp.packaged_text()
        rp.close()


def test_seven_safe_exports_utf8_and_html5_xss_escape(
    qapp: QApplication, tmp_path: Path
) -> None:
    stamp = GovernanceStamp.from_summary_fields(
        governance_mode="CUSTOM",
        params_fingerprint="fp_export_01",
        apply_jeffreys=True,
        pd_floor=0.0003,
        utc_timestamp="2026-12-03T12:00:00Z",
    )
    # 1. Model JSON.
    p_model = export_model_artifact('{"schema_version": "1.0"}', tmp_path / "m.json")
    assert not p_model.read_bytes().startswith(b"\xef\xbb\xbf")

    # 2. Tree HTML5 with malicious <script> payload (REM-10).
    nd0 = NodeViewDTO(
        node_id=0, parent_id=None, depth=0, child_ids=(), is_leaf=True, n=100,
        pct_total=1.0, n_events=(10, 90), w_events=(10.0, 90.0),
        event_rates=(0.10, 0.90), class_labels=("Bad", "Good"),
        target_class_index=0, predicted_class="Good", gini_impurity=0.18,
        split_feature="<script>alert(1)</script>", split_stat_label=None,
        edge_label_from_parent="<script>evil()</script>", leaf_reason="max_depth",
        sample_n=None, sample_event_rate=None, is_pruned_override=False,
    )
    snap = TreeViewSnapshot(
        tree_id="t1", tree_name="<script>x</script>", active_sample="Training",
        sample_locked=False, root_id=0, nodes=(nd0,), target_name="bad",
        target_type="binary", class_labels=("Bad", "Good"),
        target_class_index=0, method="CRT", stamp=stamp,
        sample_projection_available=True,
    )
    p_html = export_tree_html5(snap, tmp_path / "tree.html")
    html_txt = p_html.read_text(encoding="utf-8")
    assert html_txt.startswith("<!DOCTYPE html>")
    assert 'id="node-0"' in html_txt
    assert "<script>" not in html_txt
    assert "&lt;script&gt;" in html_txt

    # 3, 4, 5. Gains Table, Gains Chart PNG/SVG, Risk Table.
    gr = GainsRisksSnapshotDTO(
        tree_id="t1", active_sample="Training", gains_by="leaf",
        gains_columns=("Node", "Rate"), gains_rows=((0, "=SUM(A1)"),),
        roc_points=(), gains_curve=((0.5, 0.8), (1.0, 1.0)),
        lift_curve=((0.5, 1.6), (1.0, 1.0)), confusion_labels=("Bad", "Good"),
        confusion_matrix=((8.0, 2.0), (5.0, 85.0)), risk_estimate=0.07,
        risk_se=0.02, oos_metrics=(("auc", 0.85),), cv_folds_summary=(),
        oot_stability=(), stale_eval=False, stamp=stamp,
    )
    p_gains = export_gains_table(gr, tmp_path / "gains.csv")
    assert "'=SUM(A1)" in p_gains.read_text(encoding="utf-8")

    panel = GainsRisksPanelV2(theme="light")
    panel.set_snapshot(gr)
    p_png = export_gains_chart(panel.gains_charts, stamp, tmp_path / "chart.png")
    p_svg = export_gains_chart(panel.gains_charts, stamp, tmp_path / "chart.svg")
    assert p_png.stat().st_size > 0 and p_svg.stat().st_size > 0
    panel.close()

    p_risk = export_risk_table(gr, tmp_path / "risk.tsv")
    assert "0.85" in p_risk.read_text(encoding="utf-8")

    # 6. Rules SQL.
    rdto = RulesViewDTO(
        tree_id="t1", tree_name="Tree 1", format="sql", unseen_policy="exclude",
        selected_node_ids=(), raw_code="SELECT 1;", include_audit_block=True,
        audit_block_locked=True, stamp=stamp,
    )
    p_rules = export_rules_file(rdto, tmp_path / "rules.sql")
    assert "fp_export_01" in p_rules.read_text(encoding="utf-8")

    # 7. Summary Markdown + HTML.
    sdto = SummaryDTO(
        tree_id="t1", tree_name="Tree 1", dataset_info=(("rows", "100"),),
        model_params=(), validation_info=(), governance_audit=(),
        prudential_disclaimer=None, stamp=stamp,
    )
    p_sum = export_summary_file(sdto, tmp_path / "summary.md")
    assert "2026-12-03T12:00:00Z" in p_sum.read_text(encoding="utf-8")


def test_e2e_real_credit_risk_wizard_5_steps_and_parity_adapters(
    qapp: QApplication, tmp_path: Path
) -> None:
    set_language("es")
    csv_path = REPO_ROOT / "data" / "credit_risk_dataset.csv"
    assert csv_path.is_file()

    settings = QSettings(str(tmp_path / "ui_e2e.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")

    # 1. Open real credit_risk_dataset.csv via coordinator.
    coord.open_dataset(str(csv_path), tree_name="Credit Risk E2E")

    # 2. Launch 5-step ModelWizard via shell.open_model_wizard().
    wiz = shell.open_model_wizard()
    assert wiz is not None
    wiz.restart()

    # 3. Step 1 of 5: select CHAID_EXHAUSTIVE.
    assert wiz.currentPage() is wiz.page_algorithm
    wiz.page_algorithm.select_engine("CHAID_EXHAUSTIVE")

    # 4. Step 2 of 5: real column profiles (zero "—"), default target & v1 safeguards.
    wiz.next()
    assert wiz.currentPage() is wiz.page_data
    tbl_vars = wiz.page_data._tbl_variables
    assert tbl_vars.rowCount() == 9
    for row_idx in range(tbl_vars.rowCount()):
        info_txt = tbl_vars.item(row_idx, 3).text()
        assert info_txt != "—" and info_txt != ""

    # Protection against continuous target (ingreso_mensual) without hanging.
    idx_ing = wiz.page_data._combo_target.findData("ingreso_mensual")
    wiz.page_data._combo_target.setCurrentIndex(idx_ing)
    assert wiz.page_data._tbl_classes.rowCount() == 0
    assert not wiz.page_data._lbl_class_warning.isHidden()

    # Switch back to "default" -> 2 classes, minority class 1 preselected without warning.
    idx_def = wiz.page_data._combo_target.findData("default")
    wiz.page_data._combo_target.setCurrentIndex(idx_def)
    assert wiz.page_data.n_classes() == 2
    assert wiz.page_data.target_class() == 1
    assert wiz.page_data._lbl_class_warning.isHidden()

    # Edit human labels {0: "Bueno", 1: "Malo"}.
    for row in wiz.page_data._class_rows:
        if row["value"] == 0:
            row["label_edit"].setText("Bueno")
        elif row["value"] == 1:
            row["label_edit"].setText("Malo")
    assert wiz.page_data.class_labels() == {0: "Bueno", 1: "Malo"}

    # Selecting majority class 0 shows amber warning; returning to 1 hides it.
    radio_0 = next(r["radio"] for r in wiz.page_data._class_rows if r["value"] == 0)
    radio_1 = next(r["radio"] for r in wiz.page_data._class_rows if r["value"] == 1)
    radio_0.setChecked(True)
    assert not wiz.page_data._lbl_class_warning.isHidden()
    assert wiz.page_data._lbl_class_warning.property("severity") == "warn"
    radio_1.setChecked(True)
    assert wiz.page_data._lbl_class_warning.isHidden()

    # Mutual exclusion mirror rules: Target <-> Weight <-> Population.
    idx_w_def = wiz.page_data._combo_weight.findData("default")
    wiz.page_data._combo_weight.setCurrentIndex(idx_w_def)
    assert wiz.page_data.target() is None
    assert wiz.page_data.weight_col() == "default"
    idx_p_def = wiz.page_data._combo_population.findData("default")
    wiz.page_data._combo_population.setCurrentIndex(idx_p_def)
    assert wiz.page_data.weight_col() is None
    assert wiz.page_data.population_col() == "default"
    wiz.page_data._combo_target.setCurrentIndex(idx_def)
    assert wiz.page_data.population_col() is None
    assert wiz.page_data.target() == "default"

    # Re-apply custom labels after resetting target.
    for row in wiz.page_data._class_rows:
        if row["value"] == 0:
            row["label_edit"].setText("Bueno")
        elif row["value"] == 1:
            row["label_edit"].setText("Malo")

    # 5. Step 3 of 5: starts in Custom (all 8 on left); enabling "All others" selects all 8.
    wiz.next()
    assert wiz.currentPage() is wiz.page_predictors
    assert wiz.page_predictors.is_all_others_mode() is False
    assert wiz.page_predictors.selected_predictors() == []
    assert wiz.page_predictors._lst_available.count() == 8
    wiz.page_predictors._rb_all_others.setChecked(True)
    assert wiz.page_predictors.is_all_others_mode() is True
    assert len(wiz.page_predictors.selected_predictors()) == 8
    assert wiz.page_predictors.validatePage() is True

    # 6. Step 4 & Step 5: advance and Finish.
    wiz.next()
    assert wiz.currentPage() is wiz.page_validation
    wiz.next()
    assert wiz.currentPage() is wiz.page_governance
    wiz.accept()

    # 7. Verify real training & synchronization across all v2 views.
    assert len(shell.workspace.tree_canvas._node_items) >= 3
    assert len(shell.tree_map._positions) >= 3
    assert not shell.properties_hud.isHidden()
    assert not shell._dock_right.isFloating()
    assert len(shell.workspace.summary_panel.report_text().strip()) > 0
    assert shell.workspace.gains_risks_panel._tbl_gains.columnCount() == 9
    assert shell.workspace.gains_risks_panel._tbl_gains.rowCount() > 0
    assert len(shell.workspace.rules_panel.packaged_text().strip()) > 0
    assert shell.workspace.data_viewer.table_view.model().rowCount() > 0

    # 8. Verify contract adapters and population <NaN> warning.
    assert _adapt_weight_valid({"exists": True, "n_nonpositive": 0, "n_nan": 0}) is True
    assert _adapt_weight_valid({"exists": True, "n_nonpositive": 2, "n_nan": 0}) is False
    assert _adapt_weight_valid({"exists": True, "n_nonpositive": 0, "n_nan": 1}) is False
    assert _adapt_weight_valid({"valid": False}) is False

    pop_adapted = _adapt_population_profile(
        {"exists": True, "n": 100, "values": (("OK", 95), ("<NaN>", 5))}
    )
    assert pop_adapted == {"values": ("OK", "<NaN>"), "counts": {"OK": 95, "<NaN>": 5}}

    tgt_tie = _adapt_target_profile({0: 50, 1: 50})
    assert tgt_tie["default_interest"] == 1

    # Population <NaN> warning in DataVariablesStep.
    wiz_pop = shell.open_model_wizard()
    assert wiz_pop is not None
    wiz_pop.page_data._population_profiles["tipo_empleo"] = pop_adapted
    idx_emp = wiz_pop.page_data._combo_population.findData("tipo_empleo")
    wiz_pop.page_data._combo_population.setCurrentIndex(idx_emp)
    assert not wiz_pop.page_data._lbl_pop_warning.isHidden()
    assert wiz_pop.page_data._lbl_pop_warning.property("severity") == "warn"
    wiz_pop.close()

    shell.close()
    set_language("en")


def test_dec50_b10_terminal_rule_dialog_and_wiring_helpers(
    qapp: QApplication, tmp_path: Path, monkeypatch
) -> None:
    """B10: TerminalRuleSelectionDialog filters leaves; B10 wiring helpers run cleanly."""
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QDialog

    from treegov.gui._shell_wiring import (
        open_advanced_options_dialog,
        open_define_variable_dialog,
        open_select_terminal_rule_dialog,
    )
    from treegov.gui.session_coordinator import SessionCoordinator
    from treegov.gui.terminal_rule_dialog import TerminalRuleSelectionDialog
    from treegov.gui.view_models import NodeViewDTO
    from treegov.gui.workbench_shell import WorkbenchShell

    set_language("en")
    nodes = (
        NodeViewDTO(
            node_id=0, parent_id=None, depth=0, child_ids=(1, 2, 3), is_leaf=False,
            n=1000, pct_total=1.0, n_events=(100, 900), w_events=(100.0, 900.0),
            event_rates=(0.10, 0.90), class_labels=("Bad", "Good"),
            target_class_index=0, predicted_class="Good", gini_impurity=0.18,
            split_feature="x", split_stat_label="chi2=10", edge_label_from_parent=None,
            leaf_reason=None, sample_n=None, sample_event_rate=None, is_pruned_override=False,
        ),
        NodeViewDTO(
            node_id=1, parent_id=0, depth=1, child_ids=(), is_leaf=True,
            n=500, pct_total=0.5, n_events=(20, 480), w_events=(20.0, 480.0),
            event_rates=(0.04, 0.96), class_labels=("Bad", "Good"),
            target_class_index=0, predicted_class="Good", gini_impurity=0.07,
            split_feature=None, split_stat_label=None, edge_label_from_parent="<= 1",
            leaf_reason="max_depth", sample_n=None, sample_event_rate=None, is_pruned_override=False,
        ),
        NodeViewDTO(
            node_id=2, parent_id=0, depth=1, child_ids=(), is_leaf=True,
            n=300, pct_total=0.3, n_events=(60, 240), w_events=(60.0, 240.0),
            event_rates=(0.20, 0.80), class_labels=("Bad", "Good"),
            target_class_index=0, predicted_class="Good", gini_impurity=0.32,
            split_feature=None, split_stat_label=None, edge_label_from_parent="1..2",
            leaf_reason="max_depth", sample_n=None, sample_event_rate=None, is_pruned_override=False,
        ),
        NodeViewDTO(
            node_id=3, parent_id=0, depth=1, child_ids=(), is_leaf=True,
            n=80, pct_total=0.08, n_events=(28, 52), w_events=(28.0, 52.0),
            event_rates=(0.35, 0.65), class_labels=("Bad", "Good"),
            target_class_index=0, predicted_class="Bad", gini_impurity=0.45,
            split_feature=None, split_stat_label=None, edge_label_from_parent="> 2",
            leaf_reason="max_depth", sample_n=None, sample_event_rate=None, is_pruned_override=False,
        ),
    )

    dlg = TerminalRuleSelectionDialog(nodes, governance_mode="BANKING", theme="light")
    assert dlg.matching_node_ids() == (1, 2, 3)
    dlg._spin_min_n.setValue(100)
    dlg._spin_min_rate.setValue(10.0)
    dlg._spin_max_rate.setValue(30.0)
    assert dlg.matching_node_ids() == (2,)
    assert "1 of 3" in dlg._lbl_preview.text()
    dlg.retheme("dark")
    dlg.close()
    assert dlg._bus_connected is False

    # Wiring helpers gracefully handle empty/cancelled states without raising.
    settings = QSettings(str(tmp_path / "b10.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        assert open_select_terminal_rule_dialog(shell) == ()
        assert open_advanced_options_dialog(shell) is False
        assert open_define_variable_dialog(shell) is False

        csv_path = REPO_ROOT / "data" / "credit_risk_dataset.csv"
        if csv_path.is_file():
            coord.open_dataset(str(csv_path), tree_name="B10 Tree")
            monkeypatch.setattr(QDialog, "exec", lambda _self: QDialog.DialogCode.Rejected)
            assert open_advanced_options_dialog(shell) is False
            assert open_define_variable_dialog(shell, column="edad") is False
    finally:
        shell.close()


def test_ola3l_gains_charts_payload_sorting_and_rules_header(
    qapp: QApplication,
) -> None:
    """Ola 3L: real GainsCharts payload from gains_rows, 7 sort modes, RulesPanelV2 header."""
    set_language("en")
    stamp_bank = GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint="fp_ola3l",
        apply_jeffreys=True,
        pd_floor=0.0005,
    )
    # 3 leaves with distinct orderings across Rate, Gain %, Size, and Node ID;
    # gains_curve is intentionally empty () to mirror real SessionCoordinator DTOs.
    dto = GainsRisksSnapshotDTO(
        tree_id="t_3l",
        active_sample="Training",
        gains_by="leaf",
        gains_columns=(
            "label", "pd", "n", "n_good", "n_bad", "bad_rate",
            "n_cum", "n_bad_cum", "bad_rate_cum", "lift_cum",
            "pop_cum_pct", "bad_cum_pct",
        ),
        gains_rows=(
            ("L1", 0.04, 500, 480, 20, 0.04, 500, 20, 0.04, 0.2667, 0.625, 0.1667),
            ("L2", 0.30, 200, 140, 60, 0.30, 700, 80, 0.1143, 0.7619, 0.875, 0.6667),
            ("L3", 0.40, 100, 60, 40, 0.40, 800, 120, 0.15, 1.0000, 1.000, 1.0000),
        ),
        roc_points=(),
        gains_curve=(),
        lift_curve=(),
        confusion_labels=("Good", "Bad"),
        confusion_matrix=((680.0, 20.0), (40.0, 60.0)),
        risk_estimate=None,
        risk_se=None,
        oos_metrics=(),
        cv_folds_summary=(),
        oot_stability=(),
        stale_eval=False,
        stamp=stamp_bank,
    )

    # 1. _dto_to_charts_payload builds real metrics from gains_rows even with gains_curve=().
    payload = _dto_to_charts_payload(dto)
    assert payload is not None
    assert payload["n_total"] == pytest.approx(800.0)
    assert payload["n_bad"] == pytest.approx(120.0)
    assert payload["bad_rate_global"] == pytest.approx(0.15)
    chart_rows = payload["rows"]
    assert isinstance(chart_rows, list) and len(chart_rows) == 3
    # Sorted descending by rate: L3 (0.40) -> L2 (0.30) -> L1 (0.04).
    assert chart_rows[0]["pop_cum_pct"] == pytest.approx(100.0 / 800.0)
    assert chart_rows[0]["bad_cum_pct"] == pytest.approx(40.0 / 120.0)
    assert chart_rows[0]["bad_rate"] == pytest.approx(0.40)
    assert chart_rows[0]["lift_cum"] == pytest.approx(0.40 / 0.15)
    assert chart_rows[2]["pop_cum_pct"] == pytest.approx(1.0)
    assert chart_rows[2]["bad_cum_pct"] == pytest.approx(1.0)
    assert chart_rows[2]["lift_cum"] == pytest.approx(1.0)

    # GainsCharts hides empty label and draws all 3 curves (cumulative / response / lift).
    panel = GainsRisksPanelV2(theme="light")
    panel.set_snapshot(dto)
    assert panel._sub_buttons[1].text() == "Charts (Lift · KS · ROC)"
    charts = panel.gains_charts
    assert charts._empty_label.isHidden() is True
    for kind in ("cumulative", "response", "lift"):
        assert len(charts._series[kind]) == 3
        assert charts._charts[kind].isHidden() is False

    # 2. All 7 flexible sort options in comboGainsSort with coherent cumulative recalculation.
    combo = panel._combo_gains_sort
    tbl = panel._tbl_gains
    assert combo.count() == len(GAINS_SORT_OPTIONS) == 7

    def _row_ids() -> list[str]:
        return [tbl.item(r, 0).text() for r in range(tbl.rowCount())]

    # Default: PD / Rate (%) — Descending (↓) -> L3, L2, L1.
    assert _row_ids() == ["L3", "L2", "L1"]
    assert tbl.item(0, 6).text() == "33.33%"
    assert tbl.item(2, 6).text() == "100.00%"

    # Gain (%) — Descending (↓) -> L2 (50%), L3 (33.33%), L1 (16.67%).
    combo.setCurrentIndex(combo.findData("gain_desc"))
    assert _row_ids() == ["L2", "L3", "L1"]
    assert tbl.item(0, 5).text() == "60"
    assert tbl.item(0, 6).text() == "50.00%"
    assert tbl.item(1, 5).text() == "100"
    assert tbl.item(1, 6).text() == "83.33%"
    assert tbl.item(2, 6).text() == "100.00%"

    # Gain (%) — Ascending (↑) -> L1 (16.67%), L3 (33.33%), L2 (50%).
    combo.setCurrentIndex(combo.findData("gain_asc"))
    assert _row_ids() == ["L1", "L3", "L2"]
    assert tbl.item(0, 5).text() == "20"
    assert tbl.item(0, 6).text() == "16.67%"
    assert tbl.item(1, 5).text() == "60"
    assert tbl.item(1, 6).text() == "50.00%"
    assert tbl.item(2, 6).text() == "100.00%"

    # Index / Lift (%) — Descending (↓) -> L3, L2, L1.
    combo.setCurrentIndex(combo.findData("lift_desc"))
    assert _row_ids() == ["L3", "L2", "L1"]

    # Node Size (n) — Descending (↓) -> L1 (500), L2 (200), L3 (100).
    combo.setCurrentIndex(combo.findData("size_desc"))
    assert _row_ids() == ["L1", "L2", "L3"]
    assert tbl.item(0, 8).text() == "62.50%"

    # Node ID (A–Z) -> L1, L2, L3.
    combo.setCurrentIndex(combo.findData("node_asc"))
    assert _row_ids() == ["L1", "L2", "L3"]

    # Copy Table (TSV) remains intact.
    panel._btn_copy_gains.click()
    clip = QApplication.clipboard()
    assert clip is not None and "L1" in clip.text() and "L3" in clip.text()

    # Spanish sub-view title parity check.
    set_language("es")
    panel.retranslate_ui()
    assert panel._sub_buttons[1].text() == "Gráficos (Lift · KS · ROC)"
    set_language("en")
    panel.close()

    # 3. RulesPanelV2 executive header band + plain executable Copy/Export across formats.
    rp = RulesPanelV2(theme="light")
    assert rp.header_band.isHidden() is True
    for fmt_code, expected_fmt, raw_code, sel_nodes in (
        ("sql", "SQL", "-- header\nSELECT CASE WHEN x <= 1 THEN 0.25 ELSE 0.05 END;", ()),
        ("python", "Python", "# header\ndef score(row):\n    return 0.25\n", (2, 5)),
        ("markdown", "Markdown", "# TreeGov Decision Tree\n- **Leaf 1**: `0.25`\n", ()),
    ):
        rdto = RulesViewDTO(
            tree_id="t_3l",
            tree_name="Tree 3L",
            format=fmt_code,
            unseen_policy="exclude",
            selected_node_ids=sel_nodes,
            raw_code=raw_code,
            include_audit_block=True,
            audit_block_locked=True,
            stamp=stamp_bank,
        )
        rp.set_rules(rdto)
        assert rp.header_band.isHidden() is False
        assert "BANKING" in rp._lbl_header_mode.text()
        assert expected_fmt in rp._lbl_header_fmt.text()
        assert "fp_ola3l" in rp._lbl_header_fp.text()
        if sel_nodes:
            assert "Selected nodes: 2, 5" in rp._lbl_scope.text()
        else:
            assert "All nodes" in rp._lbl_scope.text()

        # Plain executable text preserved identically in viewer and clipboard.
        expected_pkg = RulesExportPackager.package(rdto, include_audit_block=True)
        assert rp.packaged_text() == expected_pkg
        assert rp.code_view.toPlainText() == expected_pkg
        rp._btn_copy.click()
        assert clip is not None and clip.text() == expected_pkg

    rp.retheme("dark")
    assert "fp_ola3l" in rp._lbl_header_fp.text()
    rp.clear()
    assert rp.header_band.isHidden() is True
    rp.close()


def test_ola3m_format_visibility_response_scale_and_kfold_cv(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Ola 3M: contextual Format button, response Y-axis scaling, and K-Fold CV stability."""
    from PySide6.QtGui import QPainter, QPixmap

    from treegov.gui._coordinator_dto_mappers import build_gains_risks_dto
    from treegov.gui.gains_charts import _GainsChartView

    set_language("en")
    stamp = GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint="fp_ola3m",
        apply_jeffreys=True,
        pd_floor=0.0005,
    )

    # 1. Contextual visibility of #btnGainsFormat across all 4 sub-views.
    panel = GainsRisksPanelV2(theme="light")
    assert panel.current_subview_index == 0
    assert not panel._btn_format.isHidden()

    panel.select_subview(1)
    assert not panel._btn_format.isHidden()

    panel.select_subview(2)
    assert panel._btn_format.isHidden()

    panel.select_subview(3)
    assert panel._btn_format.isHidden()

    panel.select_subview(0)
    assert not panel._btn_format.isHidden()

    # 2. K-Fold CV summary renders readable EN/ES rows when OOS/OOT are empty.
    cv_dto = build_gains_risks_dto(
        tree_id="t_cv",
        eff_sample="Training",
        gains_by="leaf",
        gains_raw=None,
        cm_raw=None,
        oos_oot={},
        cv_raw={
            "scheme": "cv",
            "k": 5,
            "metrics_mean": {
                "n_test": 200.0,
                "n_events": 24.0,
                "auc": 0.81234,
                "gini": 0.62468,
                "ks": 0.4512,
                "brier": 0.09123,
            },
            "metrics_std": {
                "n_test": 0.0,
                "n_events": 1.2,
                "auc": 0.0215,
                "gini": 0.0430,
                "ks": 0.0310,
                "brier": 0.0064,
            },
        },
        stale_eval=False,
        stamp=stamp,
    )
    assert cv_dto.oos_metrics == ()
    assert cv_dto.oot_stability == ()
    assert len(cv_dto.cv_folds_summary) > 0

    panel.set_snapshot(cv_dto)
    panel.select_subview("oos_oot")
    assert panel._lbl_stab_empty.isHidden() is True
    assert panel._btn_copy_stability.isEnabled() is True

    st_tbl = panel._tbl_stability
    assert st_tbl.rowCount() == len(cv_dto.cv_folds_summary)
    rows_en = {
        st_tbl.item(r, 1).text(): (st_tbl.item(r, 0).text(), st_tbl.item(r, 2).text())
        for r in range(st_tbl.rowCount())
    }
    assert rows_en["Cross-Validation Folds (k)"] == ("Cross-Validation (CV)", "5")
    assert rows_en["Test Observations (N)"] == ("Cross-Validation (CV)", "200")
    assert rows_en["Observed Events"] == ("Cross-Validation (CV)", "24")
    assert rows_en["ROC AUC"] == ("Cross-Validation (CV)", "0.8123")
    assert rows_en["ROC AUC (Std Dev)"] == ("Cross-Validation (CV)", "0.0215")
    assert rows_en["Gini Coefficient"] == ("Cross-Validation (CV)", "0.6247")
    assert rows_en["Gini Coefficient (Std Dev)"] == ("Cross-Validation (CV)", "0.0430")
    assert rows_en["Brier Score"] == ("Cross-Validation (CV)", "0.0912")
    assert rows_en["Brier Score (Std Dev)"] == ("Cross-Validation (CV)", "0.0064")

    panel._btn_copy_stability.click()
    clip = QApplication.clipboard()
    assert clip is not None and "Cross-Validation Folds (k)\t5" in clip.text()
    assert "0.8123" in clip.text()

    set_language("es")
    panel.retranslate_ui()
    rows_es = {
        st_tbl.item(r, 1).text(): st_tbl.item(r, 2).text()
        for r in range(st_tbl.rowCount())
    }
    assert rows_es["Folds de Validación Cruzada (k)"] == "5"
    assert rows_es["ROC AUC (Desv. Est.)"] == "0.0215"
    assert rows_es["Coeficiente de Gini (Desv. Est.)"] == "0.0430"
    set_language("en")
    panel.close()

    # 3. End-to-end K-Fold CV training via SessionCoordinator + WorkbenchShell populates Estabilidad.
    csv_path = REPO_ROOT / "data" / "credit_risk_dataset.csv"
    assert csv_path.is_file()
    settings = QSettings(str(tmp_path / "ola3m_cv.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        tid = coord.open_dataset(str(csv_path), tree_name="CV E2E Tree")
        shell.run_wizard_spec(
            tid,
            {
                "target": "default",
                "predictors": ["edad", "ingreso_mensual", "antiguedad_laboral_meses"],
                "target_class": 1,
                "class_labels": {0: "Bueno", 1: "Malo"},
                "train_frac": 0.7,
                "seed": 42,
                "scheme": "cv",
                "k": 3,
                "engine": "CRT",
                "target_type": "binary",
                "max_depth": 3,
                "min_child_size": 25,
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
            },
        )
        gr_panel = shell.workspace.gains_risks_panel
        assert gr_panel._lbl_stab_empty.isHidden() is True
        assert gr_panel._btn_copy_stability.isEnabled() is True
        assert gr_panel._tbl_stability.rowCount() >= 4
        cv_labels = [
            gr_panel._tbl_stability.item(r, 1).text()
            for r in range(gr_panel._tbl_stability.rowCount())
        ]
        assert "Cross-Validation Folds (k)" in cv_labels
        assert "ROC AUC" in cv_labels
    finally:
        shell.close()

    # 4. _GainsChartView("response") proportional Y-axis auto-scale and safe painting.
    resp_view = _GainsChartView("response")
    resp_view.resize(260, 200)
    resp_view.set_points([(0.25, 0.20), (0.60, 0.10), (1.0, 0.04)], reference=0.11)
    assert resp_view._compute_y_max() == pytest.approx(0.20 * 1.15)
    assert resp_view._compute_y_max() < 0.30

    # Tiny rates respect lower floor 0.05 * 1.15; high rates cap cleanly at 1.0 (100%).
    resp_view.set_points([(0.5, 0.01), (1.0, 0.005)], reference=0.008)
    assert resp_view._compute_y_max() == pytest.approx(0.05 * 1.15)
    resp_view.set_points([(0.5, 0.96), (1.0, 0.40)], reference=0.50)
    assert resp_view._compute_y_max() == pytest.approx(1.0)

    # Paint offscreen onto a QPixmap without raising.
    resp_view.set_points([(0.3, 0.18), (0.7, 0.09), (1.0, 0.03)], reference=0.08)
    pix = QPixmap(260, 200)
    painter = QPainter(pix)
    try:
        resp_view._paint(painter)
    finally:
        painter.end()
    resp_view.close()

    # Cumulative/KS/ROC use exact 1.0 (0%..100% at 20% intervals); lift keeps * 1.05.
    cum_view = _GainsChartView("cumulative")
    cum_view.set_points([(0.5, 0.8), (1.0, 1.0)], reference=1.0)
    assert cum_view._compute_y_max() == pytest.approx(1.0)
    cum_view.close()

    lift_view = _GainsChartView("lift")
    lift_view.set_points([(0.2, 2.4), (1.0, 1.0)], reference=1.0)
    assert lift_view._compute_y_max() == pytest.approx(2.4 * 1.05)
    lift_view.close()


def test_ola3n_executive_gains_charts_and_copy_png(
    qapp: QApplication,
) -> None:
    """Ola 3N: executive GainsCharts painting/tooltips and Copy Charts (PNG) button."""
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent, QPainter, QPixmap

    from treegov.gui.gains_charts import _GainsChartView

    set_language("en")
    stamp = GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint="fp_ola3n",
        apply_jeffreys=True,
        pd_floor=0.0005,
    )
    dto = GainsRisksSnapshotDTO(
        tree_id="t_3n",
        active_sample="Training",
        gains_by="leaf",
        gains_columns=(
            "label", "pd", "n", "n_good", "n_bad", "bad_rate",
            "n_cum", "n_bad_cum", "bad_rate_cum", "lift_cum",
            "pop_cum_pct", "bad_cum_pct",
        ),
        gains_rows=(
            ("L1", 0.03, 500, 485, 15, 0.03, 500, 15, 0.03, 0.30, 0.50, 0.15),
            ("L2", 0.12, 300, 264, 36, 0.12, 800, 51, 0.0638, 0.638, 0.80, 0.51),
            ("L3", 0.245, 200, 151, 49, 0.245, 1000, 100, 0.10, 1.00, 1.00, 1.00),
        ),
        roc_points=(),
        gains_curve=(),
        lift_curve=(),
        confusion_labels=("Good", "Bad"),
        confusion_matrix=((860.0, 40.0), (50.0, 50.0)),
        risk_estimate=None,
        risk_se=None,
        oos_metrics=(),
        cv_folds_summary=(),
        oot_stability=(),
        stale_eval=False,
        stamp=stamp,
    )

    panel = GainsRisksPanelV2(theme="light")
    panel.resize(760, 420)
    assert panel._btn_copy_charts.objectName() == "btnCopyChartsImage"
    assert panel._btn_copy_charts.isEnabled() is False

    # 1. Contextual visibility of _btn_copy_charts: visible ONLY on sub-view 1.
    assert panel._btn_copy_charts.isHidden() is True
    panel.select_subview(1)
    assert panel._btn_copy_charts.isHidden() is False
    panel.select_subview(2)
    assert panel._btn_copy_charts.isHidden() is True
    panel.select_subview(3)
    assert panel._btn_copy_charts.isHidden() is True
    panel.select_subview(0)
    assert panel._btn_copy_charts.isHidden() is True

    # 2. Populate DTO -> _btn_copy_charts enabled and copies a non-null QPixmap.
    panel.set_snapshot(dto)
    assert panel._btn_copy_charts.isEnabled() is True
    panel.select_subview(1)
    assert panel._btn_copy_charts.isHidden() is False
    assert panel._btn_copy_charts.text() == "Copy Charts (PNG)"

    clip = QApplication.clipboard()
    assert clip is not None
    clip.clear()
    panel._on_copy_charts_image()
    copied = clip.pixmap()
    assert not copied.isNull()
    assert copied.width() > 0 and copied.height() > 0

    # Verify Spanish label translation.
    set_language("es")
    panel.retranslate_ui()
    assert panel._btn_copy_charts.text() == "Copiar Gráficos (PNG)"
    set_language("en")
    panel.retranslate_ui()

    # 3. Verify _GainsChartView executive painting, tick formatting, and tooltip metadata.
    charts = panel.gains_charts
    for kind in ("cumulative", "response", "lift"):
        view = charts._charts[kind]
        assert isinstance(view, _GainsChartView)
        assert view.hasMouseTracking() is True
        assert view.viewport().hasMouseTracking() is True
        assert len(view._point_meta) == 3
        assert view._point_meta[0]["node_label"] == "L3"
        assert view._point_meta[1]["node_label"] == "L2"
        assert view._point_meta[2]["node_label"] == "L1"

        view.resize(280, 210)
        pix = QPixmap(280, 210)
        painter = QPainter(pix)
        try:
            view._paint(painter)
        finally:
            painter.end()
        assert not pix.isNull()

        entries = view._mapped_point_entries()
        assert len(entries) == 3
        pt0, meta0 = entries[0]
        assert view._find_hover_meta(pt0) == meta0
        assert view._find_hover_meta(QPointF(0.0, 0.0)) is None
        tip = view._tooltip_for_meta(meta0)
        assert "L3" in tip
        assert "20.0%" in tip

        # Trigger mouseMoveEvent near point and far away without raising.
        ev_near = QMouseEvent(
            QEvent.Type.MouseMove,
            pt0,
            pt0,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        view.mouseMoveEvent(ev_near)
        ev_far = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(1.0, 1.0),
            QPointF(1.0, 1.0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        view.mouseMoveEvent(ev_far)

    # Tick formatting checks across percentage, sub-25% decimal percentage, and lift multiplier.
    assert charts._charts["cumulative"]._format_y_tick(0.5, 1.05) == "50%"
    assert charts._charts["response"]._format_y_tick(0.125, 0.20) == "12.5%"
    assert charts._charts["response"]._format_y_tick(0.20, 0.40) == "20%"
    assert charts._charts["lift"]._format_y_tick(1.5, 2.5) == "1.5x"

    panel.clear()
    assert panel._btn_copy_charts.isEnabled() is False
    panel.close()


def test_ola3o_gains_charts_synchronized_crosshair_and_click_pin(
    qapp: QApplication,
) -> None:
    """Ola 3O: synchronized set_active_index, X-proximity hover, click-pin, and offscreen paint."""
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent, QPainter, QPixmap

    from treegov.gui.gains_charts import GainsCharts

    set_language("en")
    charts = GainsCharts()
    charts.resize(900, 240)
    charts.show()
    qapp.processEvents()
    charts.set_data(
        {
            "rows": [
                {
                    "label": "L3",
                    "pop_cum_pct": 0.20,
                    "bad_cum_pct": 0.49,
                    "bad_rate": 0.245,
                    "lift_cum": 2.45,
                },
                {
                    "label": "L2",
                    "pop_cum_pct": 0.50,
                    "bad_cum_pct": 0.85,
                    "bad_rate": 0.12,
                    "lift_cum": 1.70,
                },
                {
                    "label": "L1",
                    "pop_cum_pct": 1.00,
                    "bad_cum_pct": 1.00,
                    "bad_rate": 0.03,
                    "lift_cum": 1.00,
                },
            ],
            "n_total": 1000.0,
            "n_bad": 100.0,
            "bad_rate_global": 0.10,
        }
    )
    qapp.processEvents()

    for view in charts._charts.values():
        assert view.active_index() == -1

    # 1. Programmatic set_active_index synchronizes all 3 views and paints cleanly offscreen.
    charts.set_active_index(1)
    assert charts.active_index() == 1
    for kind, view in charts._charts.items():
        assert view.active_index() == 1, f"{kind} not synced to index 1"
        pix = QPixmap(view.viewport().size())
        painter = QPainter(pix)
        try:
            view._paint(painter)
        finally:
            painter.end()
        assert not pix.isNull()

    # Out-of-range and -1 clear all 3 views.
    charts.set_active_index(99)
    assert charts.active_index() == -1
    assert all(v.active_index() == -1 for v in charts._charts.values())

    # 2. Continuous X-proximity hover (even far vertically from curve) syncs all 3 views.
    cum_view = charts._charts["cumulative"]
    entries = cum_view._mapped_point_entries()
    _w, _h, _left, _right, top, bottom = cum_view._plot_bounds()
    assert bottom - top > 50.0
    pt_mid = entries[1][0]
    far_y_pos = QPointF(pt_mid.x() + 2.0, bottom - 4.0)
    assert abs(far_y_pos.y() - pt_mid.y()) > 20.0
    ev_hover = QMouseEvent(
        QEvent.Type.MouseMove,
        far_y_pos,
        far_y_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    cum_view.mouseMoveEvent(ev_hover)
    assert charts.active_index() == 1
    assert all(v.active_index() == 1 for v in charts._charts.values())

    # Leaving clears hover when not pinned.
    cum_view.leaveEvent(QEvent(QEvent.Type.Leave))
    assert charts.active_index() == -1
    assert all(v.active_index() == -1 for v in charts._charts.values())

    # 3. Clicking a point on Response chart pins selection across all 3 charts.
    resp_view = charts._charts["response"]
    resp_entries = resp_view._mapped_point_entries()
    pt0_resp = resp_entries[0][0]
    ev_click_0 = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        pt0_resp,
        pt0_resp,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    resp_view.mousePressEvent(ev_click_0)
    assert charts.pinned_index() == 0
    assert charts.active_index() == 0
    assert all(v.active_index() == 0 for v in charts._charts.values())

    # Hovering another point or leaving does NOT clear the pinned selection.
    pt2_resp = resp_entries[2][0]
    ev_hover_2 = QMouseEvent(
        QEvent.Type.MouseMove,
        pt2_resp,
        pt2_resp,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    resp_view.mouseMoveEvent(ev_hover_2)
    resp_view.leaveEvent(QEvent(QEvent.Type.Leave))
    assert charts.pinned_index() == 0
    assert all(v.active_index() == 0 for v in charts._charts.values())

    # Clicking outside plot bounds unpins all 3 charts.
    ev_click_out = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(2.0, 2.0),
        QPointF(2.0, 2.0),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    resp_view.mousePressEvent(ev_click_out)
    assert charts.pinned_index() == -1
    assert charts.active_index() == -1
    assert all(v.active_index() == -1 for v in charts._charts.values())

    # GainsFormatDialog increment label & combo disabled in Nodes, enabled in Percentiles.
    dlg = GainsFormatDialog(gains_by="leaf", target_type="binary", theme="light")
    assert not dlg._lbl_increment.isEnabled()
    assert not dlg._combo_increment.isEnabled()
    dlg._rb_percentiles.setChecked(True)
    assert dlg._lbl_increment.isEnabled()
    assert dlg._combo_increment.isEnabled()
    dlg.close()

    charts.close()


def test_ola3c_ast_guardrails() -> None:
    theme_light_re = re.compile(r'theme\s*=\s*["\']light["\']')
    hex_re = re.compile(r"#[0-9A-Fa-f]{6}\b")

    for filename in OLA3C_MODULES:
        path = REPO_ROOT / "treegov" / "gui" / filename
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM in {filename}"
        assert b"\r\n" not in raw, f"CRLF in {filename}"
        text = raw.decode("utf-8")

        if filename != "export_utils.py":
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
                    ), f"Forbidden import {alias.name} in {filename}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                assert root not in FORBIDDEN_IMPORTS and not (
                    node.module == "treegov.core" or node.module.startswith("treegov.core.")
                ), f"Forbidden import {node.module} in {filename}"


def test_dec81_pass2_gains_charts_five_curves_kpis_subtabs_and_bidirectional_sync(
    qapp: QApplication,
) -> None:
    """DEC-81 Pass 2: 5 GainsCharts curves (Gains, KS, ROC, Response, Lift), exact
    AUC/Gini/KS/Max Lift KPIs, unclipped EN/ES sub-tabs, and bidirectional node sync.
    """
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent, QPainter, QPixmap

    from treegov.gui.i18n import get_language

    prev_lang = get_language()
    try:
        set_language("en")
        stamp = GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            params_fingerprint="fp_dec81_p2",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )
        dto = GainsRisksSnapshotDTO(
            tree_id="t_dec81",
            active_sample="Training",
            gains_by="leaf",
            gains_columns=(
                "label", "pd", "n", "n_good", "n_bad", "bad_rate",
                "n_cum", "n_bad_cum", "bad_rate_cum", "lift_cum",
                "pop_cum_pct", "bad_cum_pct",
            ),
            gains_rows=(
                ("L1", 0.03, 500, 485, 15, 0.03, 500, 15, 0.03, 0.30, 0.50, 0.15),
                ("L2", 0.12, 300, 264, 36, 0.12, 800, 51, 0.0638, 0.638, 0.80, 0.51),
                ("L3", 0.245, 200, 151, 49, 0.245, 1000, 100, 0.10, 1.00, 1.00, 1.00),
            ),
            roc_points=(),
            gains_curve=(),
            lift_curve=(),
            confusion_labels=("Good", "Bad"),
            confusion_matrix=((860.0, 40.0), (50.0, 50.0)),
            risk_estimate=None,
            risk_se=None,
            oos_metrics=(),
            cv_folds_summary=(),
            oot_stability=(),
            stale_eval=False,
            stamp=stamp,
        )

        panel = GainsRisksPanelV2(theme="light")
        panel.resize(780, 560)
        panel.show()
        qapp.processEvents()

        # 1. Zero clipping on all 4 sub-tabs in EN and ES at compact width.
        for lang in ("en", "es"):
            set_language(lang)
            panel.retranslate_ui()
            qapp.processEvents()
            for btn in panel._sub_buttons:
                assert btn.width() >= btn.sizeHint().width(), (
                    f"{btn.objectName()} clipped in {lang}: {btn.width()} < {btn.sizeHint().width()}"
                )
        set_language("en")
        panel.retranslate_ui()

        # KPI strip is hidden when empty.
        assert panel.gains_charts._kpi_strip.isHidden() is True

        # 2. Populate DTO -> all 5 curves rendered and exact KPI metrics computed.
        panel.set_snapshot(dto)
        panel.select_subview("charts")
        qapp.processEvents()
        charts = panel.gains_charts
        assert charts._kpi_strip.isHidden() is False
        assert tuple(charts._charts.keys()) == (
            "cumulative", "ks", "roc", "response", "lift"
        )
        for kind, view in charts._charts.items():
            assert view.minimumHeight() >= 220
            view.resize(280, 225)
            pix = QPixmap(280, 225)
            painter = QPainter(pix)
            try:
                view._paint(painter)
            finally:
                painter.end()
            assert not pix.isNull(), f"{kind} failed to paint"

        # Exact expected math:
        # L3: pop=0.20, tpr=0.49, fpr=151/900=0.167778
        # L2: pop=0.50, tpr=0.85, fpr=415/900=0.461111
        # L1: pop=1.00, tpr=1.00, fpr=1.00
        # AUC = 0.736111..., Gini = 0.472222..., KS = 0.85 - 415/900 = 0.388889 @ 0.50, Max Lift = 2.45
        kpis = charts.kpi_metrics()
        assert kpis["auc"] == pytest.approx(0.7361111111, abs=1e-4)
        assert kpis["gini"] == pytest.approx(0.4722222222, abs=1e-4)
        assert kpis["ks"] == pytest.approx(0.3888888889, abs=1e-4)
        assert kpis["ks_pop_pct"] == pytest.approx(0.50, abs=1e-4)
        assert kpis["max_lift"] == pytest.approx(2.45, abs=1e-4)
        assert "0.472" in charts._kpi_vals["gini"].text()
        assert "38.9%" in charts._kpi_vals["ks"].text()
        assert "0.736" in charts._kpi_vals["auc"].text()
        assert "2.45x" in charts._kpi_vals["max_lift"].text()

        # Copy Charts (PNG) captures KPI strip + all 5 charts cleanly.
        panel._on_copy_charts_image()
        copied = QApplication.clipboard().pixmap()
        assert not copied.isNull() and copied.height() >= 400

        # 3. Bidirectional sync signals with zero recursion ping-pong.
        emitted_nodes: list[int] = []
        emitted_points: list[int] = []
        panel.node_selected.connect(emitted_nodes.append)
        charts.point_selected.connect(emitted_points.append)

        # Programmatic highlight_node MUST NOT emit node_selected back.
        assert panel.highlight_node(2) is True
        assert emitted_nodes == []
        assert charts.active_index() == 1

        # Clicking a point on the KS chart emits point_selected & node_selected(node_id=3).
        ks_view = charts._charts["ks"]
        ks_entries = ks_view._mapped_point_entries()
        pt0 = ks_entries[0][0]  # L3
        ev_click = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            pt0,
            pt0,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        ks_view.mousePressEvent(ev_click)
        assert emitted_points == [0]
        assert emitted_nodes == [3]
        assert all(v.active_index() == 0 for v in charts._charts.values())

        # Clicking a row in Gains Table emits node_selected(1) (L1 is row 2 in desc order).
        panel.select_subview("gains")
        panel._on_gains_table_cell_clicked(2, 0)
        assert emitted_nodes[-1] == 1
        assert charts.active_index() == 2
        panel.close()
    finally:
        set_language(prev_lang)
