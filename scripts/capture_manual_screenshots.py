"""Automated offscreen bilingual screenshot generator for the TreeGov User Manual.

Generates 29 reproducible PNG figures in English (``treegov/gui/resources/manual/en/``)
and 29 equivalent PNG figures in Spanish (``treegov/gui/resources/manual/es/``) — 58 PNGs
total — from the tracked public UCI fixtures (``german_credit.csv`` and ``iris.csv``).
Temporary derived OOT, Batch, and IFRS 9 ECL CSVs live strictly inside a
``TemporaryDirectory`` and leave zero stray files in the repository.

Usage:
    QT_QPA_PLATFORM=offscreen python scripts/capture_manual_screenshots.py
    QT_QPA_PLATFORM=offscreen python scripts/capture_manual_screenshots.py --only-29
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32" and "QT_QPA_FONTDIR" not in os.environ:
    _win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if _win_fonts.is_dir():
        os.environ["QT_QPA_FONTDIR"] = str(_win_fonts)

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtGui import QFont, QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QHeaderView, QWidget  # noqa: E402

from treegov.gui._shell_interactive_wiring import (  # noqa: E402
    open_define_split_dialog,
    open_select_predictor_dialog,
    push_structural_edit,
)
from treegov.gui._shell_mrm_wiring import (  # noqa: E402
    open_batch_scoring_dialog,
    open_champion_challenger_dialog,
    open_ecl_dialog,
    open_manual_override_dialog,
    open_prune_dialog,
    open_univariate_dialog,
    open_univariate_export_dialog,
)
from treegov.gui._shell_wiring import launch_model_wizard, refresh_all_panels  # noqa: E402
from treegov.gui.advanced_options_dialog import AdvancedOptionsDialog  # noqa: E402
from treegov.gui.help_dialogs import NodeColorsGuideDialog  # noqa: E402
from treegov.gui.i18n import set_language  # noqa: E402
from treegov.gui.intervals_dialog import IntervalsDialog  # noqa: E402
from treegov.gui.session_coordinator import SessionCoordinator  # noqa: E402
from treegov.gui.theme import apply_palette, apply_theme  # noqa: E402
from treegov.gui.workbench_shell import WorkbenchShell  # noqa: E402

OUTPUT_DIR = REPO_ROOT / "treegov" / "gui" / "resources" / "manual"
OUTPUT_ROOT = OUTPUT_DIR
FIXTURE_CSV = (
    REPO_ROOT / "tests" / "fixtures" / "uci" / "german_credit" / "german_credit.csv"
)
IRIS_CSV = REPO_ROOT / "tests" / "fixtures" / "uci" / "iris" / "iris.csv"
IRIS_PREDICTORS: list[str] = [
    "sepal_length",
    "sepal_width",
    "petal_length",
    "petal_width",
]
IRIS_CLASS_LABELS: dict[int, str] = {
    0: "Iris-setosa",
    1: "Iris-versicolor",
    2: "Iris-virginica",
}

CORE_PREDICTORS: list[str] = [
    "checking_status",
    "duration_months",
    "credit_history",
    "credit_amount",
    "savings_status",
    "employment",
    "age",
    "property_magnitude",
]

LANG_CONFIG: dict[str, dict[str, object]] = {
    "en": {
        "class_labels": {1: "Default", 0: "Non-Default"},
        "event_label": "Default",
        "nonevent_label": "Non-Default",
        "crt_name": "German Credit — C&RT",
        "chaid_name": "German Credit — CHAID",
        "res_name": "German Credit — Research",
        "iris_name": "Iris (K=3) — C&RT Twoing",
        "select_pred_reason": (
            "Select savings_status for underwriting liquidity tiering and policy clarity."
        ),
        "define_split_reason": (
            "Credit policy cutoff at 24 months aligns with retail installment maturity bands."
        ),
        "override_reason": (
            "Business policy intervention to simplify segment review for credit committee."
        ),
    },
    "es": {
        "class_labels": {1: "Incumplimiento", 0: "Cumplimiento"},
        "event_label": "Incumplimiento",
        "nonevent_label": "Cumplimiento",
        "crt_name": "German Credit — C&RT",
        "chaid_name": "German Credit — CHAID",
        "res_name": "German Credit — Research",
        "iris_name": "Iris (K=3) — C&RT Twoing",
        "select_pred_reason": (
            "Selección de savings_status por liquidez del solicitante y claridad de política crediticia."
        ),
        "define_split_reason": (
            "Umbral de política crediticia de 24 meses alineado con bandas estándar de plazo."
        ),
        "override_reason": (
            "Intervención por política de negocio para simplificar el segmento ante comité."
        ),
    },
}


def _pump(app: QApplication, cycles: int = 8) -> None:
    """Process pending Qt layout and paint events cleanly."""
    for _ in range(cycles):
        app.processEvents()


def _capture_widget(
    app: QApplication,
    widget: QWidget,
    target: Path,
    *,
    min_w: int = 440,
    min_h: int = 320,
) -> tuple[int, int, int]:
    """Grab ``widget`` into ``target`` PNG and return ``(width, height, bytes)``."""
    _pump(app, 12)
    pixmap = widget.grab()
    if pixmap.isNull() or pixmap.width() < min_w or pixmap.height() < min_h:
        raise RuntimeError(
            f"Captured invalid pixmap for {target}: "
            f"{pixmap.width()}x{pixmap.height()} (expected >= {min_w}x{min_h})"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    if not pixmap.save(str(target), "PNG"):
        raise RuntimeError(f"Failed to save screenshot: {target}")
    return pixmap.width(), pixmap.height(), target.stat().st_size


def _build_derived_csvs(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create temporary OOT, Batch, and IFRS 9 ECL CSVs derived from german_credit.csv."""
    df = pd.read_csv(FIXTURE_CSV)

    # 1. Out-of-Time (OOT) cohort: trailing 350 rows with mild realistic drift.
    oot_df = df.tail(350).copy().reset_index(drop=True)
    oot_df["duration_months"] = (oot_df["duration_months"] + 3).clip(upper=72)
    oot_df["credit_amount"] = (oot_df["credit_amount"] * 1.08).round(0).astype(int)
    oot_csv = tmp_path / "german_credit_oot.csv"
    oot_df.to_csv(oot_csv, index=False)

    # 2. Batch scoring input: 250 records without target column.
    batch_df = df.head(250).drop(columns=["target"]).copy()
    batch_csv = tmp_path / "german_credit_batch.csv"
    batch_df.to_csv(batch_csv, index=False)

    # 3. IFRS 9 ECL portfolio derived deterministically from german_credit.csv.
    rng = np.random.default_rng(42)
    ecl_src = df.head(300).copy().reset_index(drop=True)
    n = len(ecl_src)
    dpd = np.where(
        ecl_src["target"].to_numpy() == 1,
        rng.choice([35, 62, 95, 120], size=n, p=[0.30, 0.25, 0.25, 0.20]),
        rng.choice([0, 5, 15, 38], size=n, p=[0.65, 0.15, 0.10, 0.10]),
    )
    pd_initial = np.clip(
        0.04 + 0.004 * ecl_src["duration_months"].to_numpy(), 0.015, 0.30
    )
    pd_current = np.where(
        dpd > 90,
        0.95,
        np.where(
            dpd > 30,
            np.clip(pd_initial * 2.4, 0.05, 0.65),
            np.clip(pd_initial * 1.1, 0.01, 0.35),
        ),
    )
    pd_lifetime = np.where(
        dpd > 90,
        1.0,
        np.clip(pd_current * 1.85, pd_current, 0.95),
    )
    ecl_df = pd.DataFrame(
        {
            "exposure_id": [f"EXP-{i + 1:04d}" for i in range(n)],
            "ead": ecl_src["credit_amount"].astype(float),
            "lgd": np.round(rng.uniform(0.35, 0.55, size=n), 2),
            "days_past_due": dpd.astype(int),
            "pd_initial": np.round(pd_initial, 4),
            "pd_current": np.round(pd_current, 4),
            "pd_lifetime": np.round(pd_lifetime, 4),
        }
    )
    ecl_csv = tmp_path / "german_credit_ecl_portfolio.csv"
    ecl_df.to_csv(ecl_csv, index=False)

    return oot_csv, batch_csv, ecl_csv


def _capture_language_suite(app: QApplication, lang: str) -> list[tuple[str, int, int, int]]:
    """Capture all 29 screenshots for ``lang`` ('en' or 'es')."""
    cfg = LANG_CONFIG[lang]
    out_dir = OUTPUT_ROOT / lang
    out_dir.mkdir(parents=True, exist_ok=True)
    class_labels: dict[int, str] = cfg["class_labels"]  # type: ignore[assignment]
    event_label = str(cfg["event_label"])
    nonevent_label = str(cfg["nonevent_label"])

    set_language(lang)
    apply_theme("light", app)
    apply_palette("light", app)

    results: list[tuple[str, int, int, int]] = []

    def _record(name: str, widget: QWidget, *, min_w: int = 440, min_h: int = 320) -> None:
        w, h, sz = _capture_widget(app, widget, out_dir / name, min_w=min_w, min_h=min_h)
        results.append((name, w, h, sz))
        print(f"[{lang}] {name}: {w}x{h} ({sz:,} B)")

    with tempfile.TemporaryDirectory(prefix=f"treegov_manual_{lang}_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        oot_csv, batch_csv, ecl_csv = _build_derived_csvs(tmp_path)

        settings = QSettings(
            str(tmp_path / f"manual_capture_{lang}.ini"),
            QSettings.Format.IniFormat,
        )
        coord = SessionCoordinator()
        shell = WorkbenchShell(coord, settings=settings, theme="light")
        try:
            shell.resize(1560, 1020)
            shell.show()
            shell.resizeDocks(
                [shell._dock_left, shell._dock_right],
                [225, 355],
                Qt.Orientation.Horizontal,
            )
            _pump(app, 6)

            # Primary BANKING C&RT tree.
            crt_tid = coord.open_dataset(str(FIXTURE_CSV), tree_name=str(cfg["crt_name"]))
            crt_spec: dict[str, object] = {
                "engine": "CRT",
                "target": "target",
                "target_class": 1,
                "class_labels": class_labels,
                "predictors": CORE_PREDICTORS,
                "scheme": "holdout",
                "train_frac": 0.70,
                "seed": 42,
                "max_depth": 3,
                "min_parent_size": 100,
                "min_child_size": 45,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "engine_params": {"criterion": "gini", "max_surrogates": 2},
            }
            shell.run_wizard_spec(crt_tid, crt_spec)
            coord.evaluate_oos(crt_tid)
            refresh_all_panels(shell, crt_tid)
            _pump(app, 10)

            # 01. Workbench Light (BANKING mode, Blue/Green/Amber/Red + unclipped 100% zoom).
            shell.workspace.select_subtab(0)
            shell._menus.set_zoom(100)
            tc = shell.workspace.tree_canvas
            if hasattr(tc, "_view") and tc._view.scene() is not None:
                tc._view.centerOn(tc._view.scene().itemsBoundingRect().center())
            else:
                tc.center_on_node(0)
            _pump(app, 10)
            _record("01_workbench_light_banking.png", shell, min_w=1200, min_h=720)

            # Standard executive desktop proportions for subsequent shell views.
            shell.resize(1460, 860)
            shell.resizeDocks(
                [shell._dock_left, shell._dock_right],
                [230, 355],
                Qt.Orientation.Horizontal,
            )
            _pump(app, 6)

            # 02. Workbench Dark mode.
            shell.set_theme("dark")
            refresh_all_panels(shell, crt_tid)
            shell.workspace.select_subtab(0)
            shell.workspace.tree_canvas.zoom_fit()
            _pump(app, 10)
            _record("02_workbench_dark_mode.png", shell, min_w=1200, min_h=720)

            # Restore Light theme for remaining captures.
            shell.set_theme("light")
            refresh_all_panels(shell, crt_tid)
            _pump(app, 6)

            # 03. Workbench RESEARCH mode (uniform neutral headers + neutral terms).
            res_tid = coord.create_tree_session(str(cfg["res_name"]))
            coord.select_active_tree(res_tid)
            res_spec: dict[str, object] = {
                "engine": "CRT",
                "target": "target",
                "target_class": 1,
                "class_labels": class_labels,
                "predictors": CORE_PREDICTORS,
                "scheme": "holdout",
                "train_frac": 0.70,
                "seed": 42,
                "max_depth": 3,
                "min_parent_size": 100,
                "min_child_size": 45,
                "governance_mode": "RESEARCH",
                "apply_jeffreys": False,
                "pd_floor": None,
                "engine_params": {"criterion": "gini", "max_surrogates": 2},
            }
            shell.run_wizard_spec(res_tid, res_spec)
            coord.evaluate_oos(res_tid)
            refresh_all_panels(shell, res_tid)
            shell.workspace.select_subtab(0)
            shell.workspace.tree_canvas.zoom_fit()
            _pump(app, 10)
            _record("03_workbench_research_mode.png", shell, min_w=1200, min_h=720)

            # Switch back to BANKING C&RT tree.
            coord.select_active_tree(crt_tid)
            shell._sync_from_coordinator()
            refresh_all_panels(shell, crt_tid)
            _pump(app, 8)

            # 04..09. ModelWizard Steps 1-5 + IntervalsDialog.
            wiz = launch_model_wizard(shell, new_tree=True)
            if wiz is None:
                raise RuntimeError("Failed to launch ModelWizard")
            try:
                wiz.resize(1060, 740)
                wiz.show()
                _pump(app, 8)

                # 04. Wizard Step 1 — 2-Column Algorithm Catalog (CHAID selected).
                wiz.page_algorithm.select_engine("CHAID")
                _pump(app, 8)
                _record("04_wizard_step1_algorithm.png", wiz, min_w=900, min_h=620)

                # 05. Wizard Step 2 — Target, Event Class, Editable Labels, Roles Table.
                wiz.next()
                _pump(app, 6)
                idx_tgt = wiz.page_data._combo_target.findData("target")
                if idx_tgt >= 0:
                    wiz.page_data._combo_target.setCurrentIndex(idx_tgt)
                _pump(app, 6)
                tbl_lbls = getattr(wiz.page_data, "_tbl_class_labels", None)
                if tbl_lbls is not None:
                    for r in range(tbl_lbls.rowCount()):
                        val_item = tbl_lbls.item(r, 0)
                        lbl_item = tbl_lbls.item(r, 1)
                        if val_item is not None and lbl_item is not None:
                            if val_item.text().strip() == "1":
                                lbl_item.setText(event_label)
                            elif val_item.text().strip() == "0":
                                lbl_item.setText(nonevent_label)
                _pump(app, 8)
                _record("05_wizard_step2_target_variables.png", wiz, min_w=900, min_h=620)

                # 06. Wizard Step 3 — Dual-List Predictors + Intervals enabled for CHAID.
                wiz.next()
                _pump(app, 6)
                ps = wiz.page_predictors
                # Move CORE_PREDICTORS into Selected list.
                ps._lst_available.clearSelection()
                for i in range(ps._lst_available.count()):
                    it = ps._lst_available.item(i)
                    if it is not None and str(it.data(Qt.ItemDataRole.UserRole)) in CORE_PREDICTORS:
                        it.setSelected(True)
                ps._btn_add.click()
                _pump(app, 6)
                # Highlight continuous predictor 'duration_months' so Intervals... is enabled.
                for i in range(ps._lst_selected.count()):
                    it = ps._lst_selected.item(i)
                    if it is not None and str(it.data(Qt.ItemDataRole.UserRole)) == "duration_months":
                        ps._lst_selected.setCurrentRow(i)
                        it.setSelected(True)
                        break
                _pump(app, 8)
                _record("06_wizard_step3_predictors.png", wiz, min_w=900, min_h=620)

                # 07. IntervalsDialog — CHAID continuous custom cutpoints.
                int_dlg = IntervalsDialog(
                    "duration_months",
                    n_distinct=33,
                    initial_cutpoints=[12.0, 24.0, 36.0, 48.0],
                    quantile_provider=lambda k: coord.compute_variable_intervals(
                        "duration_months", k, tree_id=crt_tid
                    ),
                    min_val=4.0,
                    max_val=72.0,
                    theme="light",
                    parent=wiz,
                )
                try:
                    int_dlg.resize(520, 440)
                    int_dlg.show()
                    _pump(app, 8)
                    _record("07_dialog_custom_intervals.png", int_dlg, min_w=460, min_h=380)
                finally:
                    int_dlg.close()
                    int_dlg.deleteLater()
                    _pump(app, 4)

                # 08. Wizard Step 4 — Validation Scheme.
                wiz.next()
                _pump(app, 8)
                _record("08_wizard_step4_validation.png", wiz, min_w=900, min_h=620)

                # 09. Wizard Step 5 — Two-Mode Governance & Summary Card.
                wiz.next()
                _pump(app, 8)
                _record("09_wizard_step5_governance.png", wiz, min_w=900, min_h=620)
            finally:
                wiz.close()
                wiz.deleteLater()
                _pump(app, 4)

            # 10. AdvancedOptionsDialog — Misclassification Costs tab with 5.0 FN cost.
            adv_dlg = AdvancedOptionsDialog(
                coord.get_engine_descriptor("CRT"),
                max_depth=3,
                min_parent_size=100,
                min_child_size=45,
                has_weight_col=False,
                engine_params={"criterion": "gini", "max_surrogates": 2},
                class_labels=(event_label, nonevent_label),
                cost_matrix=((0.0, 5.0), (1.0, 0.0)),
                priors_mode="training",
                adjust_priors_by_costs=True,
                auto_prune=False,
                validation_scheme="holdout",
                theme="light",
                parent=shell,
            )
            try:
                adv_dlg.resize(740, 470)
                tab_ids = adv_dlg.tab_ids()
                if "costs" in tab_ids:
                    adv_dlg.tab_widget.setCurrentIndex(tab_ids.index("costs"))
                adv_dlg.show()
                _pump(app, 8)
                _record("10_dialog_advanced_options.png", adv_dlg, min_w=640, min_h=380)
            finally:
                adv_dlg.close()
                adv_dlg.deleteLater()
                _pump(app, 4)

            # 11. SelectPredictorDialog — ranked predictors + MRM justification strip.
            sp_dlg = open_select_predictor_dialog(shell, node_id=0, modal=False)
            if sp_dlg is None:
                raise RuntimeError("Failed to open SelectPredictorDialog")
            try:
                sp_dlg.resize(860, 560)
                sp_dlg.strip.set_category("Business Policy")
                sp_dlg.strip.set_reason(str(cfg["select_pred_reason"]))
                sp_dlg.show()
                _pump(app, 8)
                _record("11_dialog_select_predictor.png", sp_dlg, min_w=700, min_h=450)
            finally:
                sp_dlg.close()
                sp_dlg.deleteLater()
                _pump(app, 4)

            # 12. DefineSplitDialog — manual threshold editor + live preview + MRM strip.
            ds_dlg = open_define_split_dialog(shell, node_id=0, modal=False)
            if ds_dlg is None:
                raise RuntimeError("Failed to open DefineSplitDialog")
            try:
                ds_dlg.resize(840, 670)
                ds_dlg.select_predictor("duration_months")
                if ds_dlg.continuous_editor.spins:
                    ds_dlg.continuous_editor.spins[0].setValue(24.0)
                ds_dlg.strip.set_category("Business Policy")
                ds_dlg.strip.set_reason(str(cfg["define_split_reason"]))
                ds_dlg.show()
                _pump(app, 8)
                _record("12_dialog_define_split.png", ds_dlg, min_w=700, min_h=540)
            finally:
                ds_dlg.close()
                ds_dlg.deleteLater()
                _pump(app, 4)

            # 13. PruneDialog — Cost-Complexity Pruning sequence & 1-SE auto-prune.
            pr_dlg = open_prune_dialog(shell, modal=False)
            if pr_dlg is None:
                raise RuntimeError("Failed to open PruneDialog")
            try:
                pr_dlg.resize(640, 520)
                pr_dlg.show()
                _pump(app, 8)
                _record("13_dialog_prune_ccp.png", pr_dlg, min_w=540, min_h=420)
            finally:
                pr_dlg.close()
                pr_dlg.deleteLater()
                _pump(app, 4)

            # 14. Sub-Tab 2: Summary (4-section MRM model record).
            shell.workspace.select_subtab(1)
            _pump(app, 10)
            _record("14_subtab_summary.png", shell, min_w=1200, min_h=720)

            # 15. Sub-Tab 3a: Gains & Risks > Gains (9-column executive table).
            shell.workspace.select_subtab(2)
            shell.workspace.gains_risks_panel.select_subview("gains")
            _pump(app, 10)
            _record("15_subtab_gains_table.png", shell, min_w=1200, min_h=720)

            # 16. Sub-Tab 3b: Gains & Risks > Charts (Lift · KS · ROC).
            shell.workspace.gains_risks_panel.select_subview("charts")
            _pump(app, 10)
            _record("16_subtab_gains_charts.png", shell, min_w=1200, min_h=720)

            # 17. Sub-Tab 3c: Gains & Risks > Risks (Misclassification Matrix).
            shell.workspace.gains_risks_panel.select_subview("risks")
            _pump(app, 10)
            _record("17_subtab_risks_matrix.png", shell, min_w=1200, min_h=720)

            # 18. Sub-Tab 3d: Gains & Risks > Validation & Stability (OOS + OOT + PSI/CSI/Gini Drop).
            coord.load_oot(str(oot_csv), tree_id=crt_tid)
            shell._sync_from_coordinator()
            refresh_all_panels(shell, crt_tid)
            shell.resize(1440, 920)
            shell.workspace.select_subtab(2)
            shell.workspace.gains_risks_panel.select_subview("oos_oot")
            _pump(app, 8)
            stab_tbl = getattr(shell.workspace.gains_risks_panel, "_tbl_stability", None)
            if stab_tbl is not None and stab_tbl.rowCount() > 0:
                stab_tbl.scrollToBottom()
            _pump(app, 8)
            _record("18_subtab_validation_stability.png", shell, min_w=1200, min_h=720)
            shell.resize(1440, 860)
            _pump(app, 4)

            # 19. Sub-Tab 4: Rules (ANSI SQL CASE WHEN + Governance Audit Block).
            shell.workspace.select_subtab(3)
            rules_panel = shell.workspace.rules_panel
            combo_fmt = rules_panel.findChild(QComboBox, "comboRulesFormat")
            if combo_fmt is not None:
                sql_idx = combo_fmt.findData("sql")
                if sql_idx >= 0:
                    combo_fmt.setCurrentIndex(sql_idx)
            dto_sql = coord.get_rules(
                crt_tid,
                fmt="sql",
                unseen_policy="exclude",
                include_surrogates=False,
                table_name="credit_portfolio",
            )
            shell.workspace.render_rules(dto_sql)
            _pump(app, 10)
            _record("19_subtab_rules_sql.png", shell, min_w=1200, min_h=720)

            # 20. Sub-Tab 5: Data Viewer on Testing (OOS) with purple Read-only lock banner.
            shell.set_active_sample("Testing")
            shell.workspace.select_subtab(4)
            _pump(app, 10)
            _record("20_subtab_data_viewer.png", shell, min_w=1200, min_h=720)

            # Return to Training sample before further tools and edits.
            shell.set_active_sample("Training")
            shell.workspace.select_subtab(0)
            _pump(app, 6)

            # 21. Standalone Univariate Screening Studio (1440x840, zero clipping).
            uni = open_univariate_dialog(shell, modal=False)
            if uni is None:
                raise RuntimeError("Failed to open UnivariateDialog")
            try:
                uni.resize(1660, 860)
                uni.show()
                _pump(app, 6)
                idx_target = uni._combo_target.findData("target")
                if idx_target >= 0:
                    uni._combo_target.setCurrentIndex(idx_target)
                _pump(app, 4)
                # Apply localized class labels for clean readable Bins / Leaves.
                lbl_tbl = uni.class_labels_table
                for r in range(lbl_tbl.rowCount()):
                    val_it = lbl_tbl.item(r, 0)
                    lbl_it = lbl_tbl.item(r, 1)
                    if val_it is not None and lbl_it is not None:
                        if val_it.text().strip() == "1":
                            lbl_it.setText(event_label)
                        elif val_it.text().strip() == "0":
                            lbl_it.setText(nonevent_label)
                uni.select_engine("CHAID_EXHAUSTIVE")
                uni._btn_refresh.click()
                if not uni.wait_for_screening():
                    raise RuntimeError("Univariate screening did not complete cleanly")
                _pump(app, 8)
                if uni.table.rowCount() > 0:
                    uni.table.selectRow(0)
                    uni.table.setCurrentCell(0, 1)
                _pump(app, 6)
                # Tune dock, splitter, master columns, and Bins/Leaves columns for 0% clipping.
                uni.resizeDocks([uni.config_dock], [245], Qt.Orientation.Horizontal)
                uni._splitter.setSizes([800, 595])
                hh = uni.table.horizontalHeader()
                hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
                master_widths = {
                    0: 44,
                    1: 132,
                    2: 86,
                    3: 72,
                    4: 58,
                    5: 58,
                    6: 54,
                    7: 118,
                    8: 175,
                }
                for col_idx, col_w in master_widths.items():
                    uni.table.setColumnWidth(col_idx, col_w)
                bins_tbl = uni.inspector_bins_table
                bhh = bins_tbl.horizontalHeader()
                bins_tbl.resizeColumnsToContents()
                bhh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
                for col_idx in (0, 2, 3, 4, 5, 6):
                    bhh.setSectionResizeMode(col_idx, QHeaderView.ResizeMode.Interactive)
                bins_tbl.setColumnWidth(0, 44)
                bins_tbl.setColumnWidth(2, 46)
                bins_tbl.setColumnWidth(3, 64)
                bins_tbl.setColumnWidth(4, 58)
                bins_tbl.setColumnWidth(5, 64)
                bins_tbl.setColumnWidth(6, 86)
                _pump(app, 10)
                _record("21_studio_univariate_screening.png", uni, min_w=1440, min_h=780)

                # 22. UnivariateExportDialog (pd_, node_, bin_, logit_pd_, CSV/Parquet, SQL).
                top_preds = [
                    str(uni.table.item(r, 1).text())
                    for r in range(min(5, uni.table.rowCount()))
                    if uni.table.item(r, 1) is not None
                ]
                exp_dlg = open_univariate_export_dialog(
                    shell,
                    top_preds or CORE_PREDICTORS[:5],
                    tree_id=crt_tid,
                    project_study=True,
                    max_depth=uni.current_max_depth(),
                    eval_meta=uni.eval_meta,
                    parent=uni,
                    modal=False,
                )
                if exp_dlg is None:
                    raise RuntimeError("Failed to open UnivariateExportDialog")
                try:
                    exp_dlg.resize(780, 680)
                    exp_dlg._chk_pd.setChecked(True)
                    exp_dlg._chk_node.setChecked(True)
                    exp_dlg._chk_bin.setChecked(True)
                    exp_dlg._chk_logit_pd.setChecked(True)
                    exp_dlg._chk_logit_clip.setChecked(True)
                    exp_dlg._chk_sql.setChecked(True)
                    p_idx = exp_dlg._combo_format.findData("parquet")
                    if p_idx >= 0:
                        exp_dlg._combo_format.setCurrentIndex(p_idx)
                    exp_dlg._edt_output_path.setText("exports/univariate_features.parquet")
                    exp_dlg._edt_sql_path.setText("exports/univariate_discretization.sql")
                    exp_dlg.show()
                    _pump(app, 8)
                    _record("22_dialog_univariate_export.png", exp_dlg, min_w=680, min_h=560)
                finally:
                    exp_dlg.close()
                    exp_dlg.deleteLater()
                    _pump(app, 4)
            finally:
                uni.close()
                uni.deleteLater()
                _pump(app, 4)

            # 23. BatchScoringDialog (input/output, unseen_policy, chunksize, rule path + run).
            bs_dlg = open_batch_scoring_dialog(shell, modal=False)
            if bs_dlg is None:
                raise RuntimeError("Failed to open BatchScoringDialog")
            try:
                bs_dlg.resize(720, 560)
                bs_dlg._input_edit.setText(str(batch_csv))
                bs_dlg._output_edit.setText(str(tmp_path / "german_credit_scored.parquet"))
                bs_dlg._rules_check.setChecked(True)
                bs_dlg.show()
                _pump(app, 6)
                bs_dlg.execute_scoring()
                bs_dlg._input_edit.setText("data/german_credit_batch.csv")
                bs_dlg._output_edit.setText("exports/german_credit_scored.parquet")
                _pump(app, 8)
                _record("23_dialog_batch_scoring.png", bs_dlg, min_w=640, min_h=460)
            finally:
                bs_dlg.close()
                bs_dlg.deleteLater()
                _pump(app, 4)

            # Train a CHAID challenger tree in the same project for Champion-Challenger.
            chaid_tid = coord.create_tree_session(str(cfg["chaid_name"]))
            coord.select_active_tree(chaid_tid)
            chaid_spec: dict[str, object] = {
                "engine": "CHAID",
                "target": "target",
                "target_class": 1,
                "class_labels": class_labels,
                "predictors": CORE_PREDICTORS,
                "scheme": "holdout",
                "train_frac": 0.70,
                "seed": 42,
                "max_depth": 3,
                "min_parent_size": 100,
                "min_child_size": 45,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "engine_params": {"chi2_method": "pearson", "bonferroni_adjust": True},
            }
            shell.run_wizard_spec(chaid_tid, chaid_spec)
            coord.evaluate_oos(chaid_tid)
            coord.select_active_tree(crt_tid)
            shell._sync_from_coordinator()
            refresh_all_panels(shell, crt_tid)
            _pump(app, 6)

            # 24. ChampionChallengerDialog (C&RT vs CHAID completed comparison).
            cc_dlg = open_champion_challenger_dialog(shell, modal=False)
            if cc_dlg is None:
                raise RuntimeError("Failed to open ChampionChallengerDialog")
            try:
                cc_dlg.resize(840, 620)
                c_idx = cc_dlg._champ_combo.findData(crt_tid)
                if c_idx >= 0:
                    cc_dlg._champ_combo.setCurrentIndex(c_idx)
                ch_idx = cc_dlg._chall_combo.findData(chaid_tid)
                if ch_idx >= 0:
                    cc_dlg._chall_combo.setCurrentIndex(ch_idx)
                cc_dlg._eval_edit.setText(str(FIXTURE_CSV))
                cc_dlg.show()
                _pump(app, 6)
                cc_dlg.execute_comparison()
                cc_dlg._eval_edit.setText(
                    "tests/fixtures/uci/german_credit/german_credit.csv"
                )
                _pump(app, 8)
                _record("24_dialog_champion_challenger.png", cc_dlg, min_w=760, min_h=540)
            finally:
                cc_dlg.close()
                cc_dlg.deleteLater()
                _pump(app, 4)

            # 25. ECLDialog (BANKING mode, completed Stages 1/2/3 + EIR discounting).
            ecl_dlg = open_ecl_dialog(shell, modal=False)
            if ecl_dlg is None:
                raise RuntimeError("Failed to open ECLDialog")
            try:
                ecl_dlg.resize(820, 660)
                ecl_dlg._csv_edit.setText(str(ecl_csv))
                ecl_dlg._pd_edit.setText("pd_current")
                ecl_dlg._discount_check.setChecked(True)
                ecl_dlg._eir_spin.setValue(8.5)
                ecl_dlg.show()
                _pump(app, 6)
                ecl_dlg.execute_calculation()
                ecl_dlg._csv_edit.setText("data/german_credit_ecl_portfolio.csv")
                _pump(app, 8)
                _record("25_dialog_ecl_ifrs9.png", ecl_dlg, min_w=740, min_h=560)
            finally:
                ecl_dlg.close()
                ecl_dlg.deleteLater()
                _pump(app, 4)

            # 26. ManualOverrideDialog (populated 6-column Audit Trail with -i1 fingerprint).
            snap = coord.get_tree_snapshot(crt_tid)
            internal_nodes = [nd.node_id for nd in snap.nodes if not nd.is_leaf and nd.node_id != 0]
            target_node = internal_nodes[0] if internal_nodes else 0
            ok = push_structural_edit(
                shell,
                "remove_branch",
                target_node,
                category="Business Policy",
                reason=str(cfg["override_reason"]),
                tree_id=crt_tid,
                label="Prune Branch",
            )
            if not ok:
                raise RuntimeError(f"Failed to execute interactive override on node {target_node}")
            _pump(app, 6)
            ov_dlg = open_manual_override_dialog(shell, modal=False)
            if ov_dlg is None:
                raise RuntimeError("Failed to open ManualOverrideDialog")
            try:
                ov_dlg.resize(1100, 380)
                ov_dlg.table.resizeColumnsToContents()
                ov_dlg.table.horizontalHeader().setStretchLastSection(True)
                ov_dlg.show()
                _pump(app, 8)
                _record("26_dialog_audit_trail.png", ov_dlg, min_w=900, min_h=340)
            finally:
                ov_dlg.close()
                ov_dlg.deleteLater()
                _pump(app, 4)
        finally:
            shell.close()
            shell.deleteLater()
            _pump(app, 6)

        # 27 & 28. Multiclass (K = 3) Iris RESEARCH model (C&RT Twoing).
        iris_coord = SessionCoordinator()
        iris_shell = WorkbenchShell(iris_coord, settings=settings, theme="light")
        try:
            iris_shell.resize(1500, 920)
            iris_shell.show()
            iris_shell.resizeDocks(
                [iris_shell._dock_left, iris_shell._dock_right],
                [245, 360],
                Qt.Orientation.Horizontal,
            )
            _pump(app, 6)

            iris_tid = iris_coord.open_dataset(
                str(IRIS_CSV), tree_name=str(cfg.get("iris_name", "Iris (K=3) — C&RT Twoing"))
            )
            iris_spec: dict[str, object] = {
                "engine": "CRT",
                "target": "target",
                "target_class": 2,
                "class_labels": IRIS_CLASS_LABELS,
                "predictors": IRIS_PREDICTORS,
                "scheme": "holdout",
                "train_frac": 0.70,
                "seed": 42,
                "max_depth": 3,
                "min_parent_size": 20,
                "min_child_size": 10,
                "governance_mode": "RESEARCH",
                "apply_jeffreys": False,
                "pd_floor": None,
                "engine_params": {"criterion": "twoing", "max_surrogates": 0},
            }
            iris_shell.run_wizard_spec(iris_tid, iris_spec)
            iris_coord.evaluate_oos(iris_tid)
            refresh_all_panels(iris_shell, iris_tid)
            _pump(app, 10)

            # 27. Multiclass RESEARCH tree canvas + 3-class node cards + neutral HUD.
            iris_shell.workspace.select_subtab(0)
            iris_shell._menus.set_zoom(100)
            tc_iris = iris_shell.workspace.tree_canvas
            if hasattr(tc_iris, "_view") and tc_iris._view.scene() is not None:
                tc_iris._view.centerOn(tc_iris._view.scene().itemsBoundingRect().center())
            else:
                tc_iris.center_on_node(0)
            _pump(app, 10)
            _record("27_multiclass_research_tree.png", iris_shell, min_w=1200, min_h=720)

            # 28. Multiclass 3x3 Misclassification Matrix (Gains & Risks > Risks).
            iris_shell.workspace.select_subtab(2)
            iris_shell.workspace.gains_risks_panel.select_subview("risks")
            _pump(app, 10)
            _record("28_multiclass_confusion_matrix.png", iris_shell, min_w=1200, min_h=720)
        finally:
            iris_shell.close()
            iris_shell.deleteLater()
            _pump(app, 6)

        # 29. NodeColorsGuideDialog (BANKING relative risk bands + RESEARCH neutral header).
        results.append(_capture_node_colors_guide(app, lang, out_dir))

    return results


def _capture_node_colors_guide(
    app: QApplication,
    lang: str,
    out_dir: Path,
) -> tuple[str, int, int, int]:
    """Capture Figure 29 (``29_node_colors_guide.png``) for ``lang`` ('en' or 'es')."""
    out_dir.mkdir(parents=True, exist_ok=True)
    set_language(lang)
    apply_theme("light", app)
    apply_palette("light", app)
    dlg = NodeColorsGuideDialog(theme="light")
    try:
        dlg.resize(860, 560)
        dlg.show()
        _pump(app, 8)
        dlg.banking_table.resizeRowsToContents()
        dlg.research_table.resizeRowsToContents()
        _pump(app, 6)
        target = out_dir / "29_node_colors_guide.png"
        w, h, size = _capture_widget(app, dlg, target, min_w=760, min_h=500)
        return ("29_node_colors_guide.png", w, h, size)
    finally:
        dlg.close()
        dlg.deleteLater()
        _pump(app, 4)


def _cleanup_legacy_flat_pngs() -> int:
    """Remove legacy flat PNGs directly inside ``treegov/gui/resources/manual/``."""
    removed = 0
    for legacy in sorted(OUTPUT_DIR.glob("*.png")):
        legacy.unlink()
        removed += 1
    return removed


def main() -> int:
    if not FIXTURE_CSV.is_file():
        raise FileNotFoundError(f"Public UCI fixture not found: {FIXTURE_CSV}")
    if not IRIS_CSV.is_file():
        raise FileNotFoundError(f"Public Iris UCI fixture not found: {IRIS_CSV}")

    app = QApplication.instance()
    if app is None:
        app = QApplication([sys.argv[0]])

    if sys.platform == "win32":
        font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        for fname in (
            "segoeui.ttf",
            "segoeuib.ttf",
            "segoeuii.ttf",
            "seguisb.ttf",
            "consola.ttf",
            "consolab.ttf",
            "arial.ttf",
        ):
            fpath = font_dir / fname
            if fpath.is_file():
                QFontDatabase.addApplicationFont(str(fpath))
        app.setFont(QFont("Segoe UI", 9))

    if "--only-29" in sys.argv[1:]:
        en_item = _capture_node_colors_guide(app, "en", OUTPUT_ROOT / "en")
        es_item = _capture_node_colors_guide(app, "es", OUTPUT_ROOT / "es")
        print(
            f"Captured Figure 29 EN ({en_item[1]}x{en_item[2]}, {en_item[3]:,} B) and "
            f"ES ({es_item[1]}x{es_item[2]}, {es_item[3]:,} B)."
        )
        return 0

    en_res = _capture_language_suite(app, "en")
    es_res = _capture_language_suite(app, "es")
    removed = _cleanup_legacy_flat_pngs()

    total_en = sum(item[3] for item in en_res)
    total_es = sum(item[3] for item in es_res)
    print(
        f"Captured {len(en_res)} EN PNGs ({total_en:,} B) and "
        f"{len(es_res)} ES PNGs ({total_es:,} B); removed {removed} legacy flat PNGs."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
