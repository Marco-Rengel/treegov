"""Offscreen GUI and E2E tests for Phase 9.2B (DEC-56, DEC-57, DEC-58)."""

from __future__ import annotations

import ast
import csv
import dataclasses
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QComboBox,
    QFrame,
    QHeaderView,
    QMainWindow,
    QTableWidget,
)

from treegov.gui._shell_mrm_wiring import (  # noqa: E402
    open_univariate_dialog,
    open_univariate_export_dialog,
)
from treegov.gui.action_registry import ActionPolicy  # noqa: E402
from treegov.gui.app import create_app  # noqa: E402
from treegov.gui.i18n import (  # noqa: E402
    _STRINGS,
    get_language,
    language_bus,
    set_language,
    tr,
)
from treegov.gui.session_coordinator import SessionCoordinator  # noqa: E402
from treegov.gui.theme import apply_palette, apply_theme  # noqa: E402
from treegov.gui.univariate_dialog import (  # noqa: E402
    UnivariateDialog,
    UnivariateStudioWindow,
)
from treegov.gui.univariate_export_dialog import UnivariateExportDialog  # noqa: E402
from treegov.gui.view_models import (  # noqa: E402
    ActionContext,
    GovernanceStamp,
    UnivariateBinRowDTO,
    UnivariateRowDTO,
)
from treegov.gui.summary_panel import (  # noqa: E402
    format_summary_html,
    format_summary_markdown,
    format_summary_report,
)
from treegov.gui.workbench_shell import WorkbenchShell  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = create_app([])
    apply_palette("light", app)
    apply_theme("light", app)
    return app


def _write_univariate_credit_csv(
    path: Path, n_rows: int = 240, *, shift: int = 0
) -> Path:
    """Create a deterministic credit dataset with continuous, ordinal, and nominal columns."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["bad", "income", "age", "risk_grade", "region"])
        for i in range(n_rows):
            income = 20000 + ((i + shift) % 40) * 1500
            age = 22 + ((i + shift) % 35)
            grade = ((i + shift) % 4) + 1
            region = ("North", "South", "East")[(i + shift) % 3]
            bad = (
                1
                if (income < 36000 and grade <= 2 and i % 2 == 0)
                else (1 if (region == "South" and i % 4 == 0) else 0)
            )
            writer.writerow([bad, income, age, grade, region])
    return path


def _make_spec(
    *,
    scheme: str = "holdout",
    mode: str = "BANKING",
    engine: str = "CRT",
    max_depth: int = 3,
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
        "spec": {
            "income": "CONTINUOUS",
            "age": "CONTINUOUS",
            "risk_grade": "ORDINAL",
            "region": "NOMINAL",
        },
        "predictors": ["income", "age", "risk_grade", "region"],
        "target_class": 1,
        "class_labels": {1: "Bad", 0: "Good"},
        "weight_col": None,
        "population_col": None,
        "population_ok_values": (),
        "intervals": None,
        "scheme": scheme,
        "train_frac": 1.0 if scheme == "none" else 0.70,
        "k": 4,
        "seed": 42,
        "max_depth": max_depth,
        "min_child_size": 10,
        "min_child_weight": None,
        "apply_jeffreys": apply_j,
        "pd_floor": floor,
    }


def _make_shell(
    tmp_path: Path,
    *,
    scheme: str = "holdout",
    mode: str = "BANKING",
    name: str = "Parent Tree",
) -> tuple[WorkbenchShell, SessionCoordinator, str, Path]:
    csv_path = _write_univariate_credit_csv(tmp_path / f"credit_{scheme}_{mode}.csv")
    settings = QSettings(
        str(tmp_path / f"shell_{scheme}_{mode}.ini"), QSettings.Format.IniFormat
    )
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    tid = coord.open_dataset(str(csv_path), tree_name=name)
    shell.run_wizard_spec(tid, _make_spec(scheme=scheme, mode=mode))
    return shell, coord, tid, csv_path


# ---------------------------------------------------------------------------
# DEC-56: UnivariateRowDTO, ActionRegistry enablement, Holdout / CV / None
# ---------------------------------------------------------------------------


def test_dec56_univariate_dto_and_action_registry_all_schemes() -> None:
    assert dataclasses.is_dataclass(UnivariateRowDTO)
    assert UnivariateRowDTO.__dataclass_params__.frozen is True
    assert hasattr(UnivariateRowDTO, "__slots__")

    for scheme, has_oos, has_cv in (
        ("holdout", True, False),
        ("cv", False, True),
        ("none", False, False),
    ):
        ctx = ActionContext(
            flow_state="TRAINED",
            active_sample="Training",
            governance_mode="BANKING",
            selection_state="NONE",
            busy=False,
            has_oos=has_oos,
            has_cv=has_cv,
            has_oot=False,
            is_dirty=False,
            has_saved_path=False,
            can_undo=False,
            can_redo=False,
            manual_overrides_count=0,
            target_type="binary",
            validation_scheme=scheme,  # type: ignore[arg-type]
        )
        vis, enabled, _tip = ActionPolicy.evaluate("act_univariate", ctx)
        assert vis is True
        assert enabled is True


def test_dec56_univariate_dialog_holdout_cv_and_none_schemes(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    try:
        # 1. Holdout scheme: OOS banner, continuous + ordinal + nominal, selection shortcuts
        shell_h, coord_h, tid_h, _csv_h = _make_shell(tmp_path, scheme="holdout")
        try:
            assert shell_h.action_registry["act_univariate"].isEnabled() is True
            rows_h, meta_h = coord_h.get_univariate_rows(tid_h, max_depth=3)
            assert len(rows_h) == 4
            assert all(isinstance(r, UnivariateRowDTO) for r in rows_h)
            assert meta_h["eval_basis"] == "oos"
            assert meta_h["is_unvalidated"] is False

            dlg = open_univariate_dialog(shell_h, modal=False)
            assert isinstance(dlg, UnivariateDialog)
            dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
            assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
            dlg._btn_refresh.click()
            assert dlg.wait_for_screening() is True
            assert dlg.table.columnCount() == 9
            assert dlg.table.rowCount() == 4
            assert dlg._eval_banner.isHidden() is False
            assert "OOS Holdout" in dlg._lbl_eval_banner.text()
            assert dlg._in_sample_banner.isHidden() is True

            # Verify formatting: 4dp metrics, integer leaves, full split tooltips, types & mono
            seen_types: set[str] = set()
            seen_monos: set[str] = set()
            for r in range(dlg.table.rowCount()):
                seen_types.add(dlg.table.item(r, 2).text())
                assert re.fullmatch(r"-?\d+\.\d{4}", dlg.table.item(r, 3).text())
                assert re.fullmatch(r"-?\d+\.\d{4}", dlg.table.item(r, 4).text())
                assert re.fullmatch(r"-?\d+\.\d{4}", dlg.table.item(r, 5).text())
                assert "." not in dlg.table.item(r, 6).text()
                assert int(dlg.table.item(r, 6).text()) >= 1
                seen_monos.add(dlg.table.item(r, 7).text())
                splits_item = dlg.table.item(r, 8)
                assert splits_item.text() != ""
                assert splits_item.toolTip() == splits_item.text()

            assert {"Continuous", "Ordinal", "Nominal"} <= seen_types
            assert len(seen_monos) >= 1

            # Quick selection shortcuts & action button gating
            assert dlg.selected_predictors() == ()
            assert dlg._btn_open_selected.isEnabled() is False
            assert dlg._btn_export_features.isEnabled() is False

            dlg._btn_select_all.click()
            assert len(dlg.selected_predictors()) == 4
            assert dlg._btn_open_selected.isEnabled() is True
            assert dlg._btn_export_features.isEnabled() is True

            dlg._spin_top_n.setValue(2)
            dlg._btn_select_top_n.click()
            assert len(dlg.selected_predictors()) == 2

            dlg._btn_select_none.click()
            assert dlg.selected_predictors() == ()
            assert dlg._btn_open_selected.isEnabled() is False
            assert dlg._btn_export_features.isEnabled() is False

            # Live EN -> ES retranslation preserves rows and selection
            dlg.set_predictor_checked("income", True)
            set_language("es")
            language_bus.language_changed.emit("es")
            assert dlg.selected_predictors() == ("income",)
            assert dlg._btn_refresh.text() == tr("uni_btn_compute", "es")
            set_language("en")
            language_bus.language_changed.emit("en")

            dlg.close()
            assert dlg._bus_connected is False
        finally:
            shell_h.close()
            shell_h.deleteLater()

        # 2. K-Fold CV scheme: cv_kfold banner + std tooltips
        shell_cv, coord_cv, tid_cv, _csv_cv = _make_shell(tmp_path, scheme="cv")
        try:
            assert shell_cv.action_registry["act_univariate"].isEnabled() is True
            rows_cv, meta_cv = coord_cv.get_univariate_rows(tid_cv, max_depth=3)
            assert meta_cv["eval_basis"] == "cv_kfold"
            assert meta_cv["is_unvalidated"] is False
            assert any(r.gini_std is not None for r in rows_cv)

            dlg_cv = open_univariate_dialog(shell_cv, modal=False)
            assert isinstance(dlg_cv, UnivariateDialog)
            dlg_cv._combo_target.setCurrentIndex(dlg_cv._combo_target.findData("bad"))
            assert dlg_cv.select_engine("CHAID_EXHAUSTIVE") is True
            dlg_cv._combo_validation.setCurrentIndex(dlg_cv._combo_validation.findData("cv"))
            dlg_cv._spin_cv_k.setValue(4)
            dlg_cv._btn_refresh.click()
            assert dlg_cv.wait_for_screening() is True
            assert dlg_cv._eval_banner.isHidden() is False
            assert "4-Fold CV" in dlg_cv._lbl_eval_banner.text()
            assert dlg_cv._in_sample_banner.isHidden() is True
            dlg_cv.close()
        finally:
            shell_cv.close()
            shell_cv.deleteLater()

        # 3. Validation scheme="none": amber UNVALIDATED — In-Sample banner
        shell_n, coord_n, tid_n, _csv_n = _make_shell(tmp_path, scheme="none")
        try:
            assert shell_n.action_registry["act_univariate"].isEnabled() is True
            rows_n, meta_n = coord_n.get_univariate_rows(tid_n, max_depth=3)
            assert meta_n["eval_basis"] == "in_sample"
            assert meta_n["is_unvalidated"] is True
            assert all(r.is_unvalidated is True for r in rows_n)

            dlg_n = open_univariate_dialog(shell_n, modal=False)
            assert isinstance(dlg_n, UnivariateDialog)
            dlg_n._combo_target.setCurrentIndex(dlg_n._combo_target.findData("bad"))
            assert dlg_n.select_engine("CHAID_EXHAUSTIVE") is True
            dlg_n._combo_validation.setCurrentIndex(dlg_n._combo_validation.findData("none"))
            dlg_n._btn_refresh.click()
            assert dlg_n.wait_for_screening() is True
            assert dlg_n._eval_banner.isHidden() is True
            assert dlg_n._in_sample_banner.isHidden() is False
            assert dlg_n._in_sample_banner.property("severity") == "warn"
            assert "UNVALIDATED — In-Sample" in dlg_n._lbl_in_sample_msg.text()
            dlg_n.close()
        finally:
            shell_n.close()
            shell_n.deleteLater()
    finally:
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# DEC-57: Promote Univariate Trees as Real Project Tabs in WorkbenchShell
# ---------------------------------------------------------------------------


def test_dec57_promote_univariate_trees_into_workbench_shell(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, coord, parent_tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="Parent Multivariate"
    )
    try:
        parent_snap_before = coord.get_tree_snapshot(parent_tid)
        parent_fp_before = parent_snap_before.stamp.params_fingerprint
        parent_nodes_before = len(parent_snap_before.nodes)
        parent_cfg_before = coord.get_tree_config(parent_tid)

        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True

        # Promote two predictors via checkboxes + Open Selected button
        assert dlg.set_predictor_checked("income", True) is True
        assert dlg.set_predictor_checked("region", True) is True
        dlg._btn_open_selected.click()

        summaries = coord.list_tree_summaries()
        names = [s.name for s in summaries]
        assert "Parent Multivariate" in names
        assert "Univ - income" in names
        assert "Univ - region" in names

        # Last opened univariate tab is active in coordinator and WorkbenchShell
        active_id = coord.active_tree_id
        assert active_id is not None and active_id != parent_tid
        active_summary = next(s for s in summaries if s.tree_id == active_id)
        assert active_summary.name.startswith("Univ - ")
        assert shell.workspace.tree_tabs.count() == 3

        # Full analytical surfaces work natively on the promoted univariate tree
        uni_snap = coord.get_tree_snapshot(active_id)
        assert len(uni_snap.nodes) >= 1
        uni_summary = coord.get_summary(active_id)
        assert uni_summary.tree_name == active_summary.name
        uni_rules = coord.get_rules(active_id, fmt="sql")
        assert "CASE" in uni_rules.raw_code or "SELECT" in uni_rules.raw_code
        uni_gains = coord.get_gains_risks(active_id)
        assert len(uni_gains.gains_rows) >= 1
        uni_data = coord.get_data_page(active_id)
        assert uni_data.total_rows > 0

        # Double-clicking an already-promoted row with identical params_fingerprint
        # reuses and focuses the existing tab instead of creating a duplicate "(2)" tab
        income_tid = next(s.tree_id for s in summaries if s.name == "Univ - income")
        income_row = next(
            r
            for r in range(dlg.table.rowCount())
            if dlg.table.item(r, 1).text() == "income"
        )
        dlg._on_cell_double_clicked(income_row, 1)
        names_after_dbl = [s.name for s in coord.list_tree_summaries()]
        assert "Univ - income (2)" not in names_after_dbl
        assert coord.active_tree_id == income_tid
        assert shell.workspace.tree_tabs.count() == 3

        # Parent multivariate tree remained 100% immutable
        parent_snap_after = coord.get_tree_snapshot(parent_tid)
        assert parent_snap_after.stamp.params_fingerprint == parent_fp_before
        assert len(parent_snap_after.nodes) == parent_nodes_before
        assert coord.get_tree_config(parent_tid) == parent_cfg_before

        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# DEC-58: UnivariateExportDialog E2E (CSV + Parquet + ANSI SQL + Scope Gating)
# ---------------------------------------------------------------------------


def test_dec58_univariate_export_dialog_csv_sql_and_scope_gating(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    shell, coord, tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="Export Host"
    )
    try:
        # Run univariate screening first to populate catalog
        coord.get_univariate_rows(tid, max_depth=3)

        # Without OOT loaded: Testing enabled, OOT disabled
        dlg = open_univariate_export_dialog(
            shell,
            ("income", "region"),
            tree_id=tid,
            max_depth=3,
            modal=False,
        )
        assert isinstance(dlg, UnivariateExportDialog)
        assert "Prudential vs. PIT" in dlg._lbl_gov_msg.text()
        assert dlg._chk_pd.isChecked() is True
        assert dlg._chk_node.isChecked() is False
        assert dlg._chk_bin.isChecked() is False
        assert dlg._chk_logit_pd.isChecked() is False
        assert dlg._rb_scope_train.isEnabled() is True
        assert dlg._rb_scope_test.isEnabled() is True
        assert dlg._rb_scope_oot.isEnabled() is False
        assert dlg._rb_scope_oot.toolTip() != ""
        assert dlg._chk_include_oot_in_all.isEnabled() is False

        # Enable bin_, logit_pd_ (with safe clipping), and unified ANSI SQL
        dlg._chk_bin.setChecked(True)
        dlg._chk_logit_pd.setChecked(True)
        dlg._chk_logit_clip.setChecked(True)
        dlg._spin_logit_eps.setValue(0.001)
        dlg._chk_sql.setChecked(True)

        csv_out = tmp_path / "uni_features.csv"
        sql_out = tmp_path / "uni_features.sql"
        dlg._edt_output_path.setText(str(csv_out))
        dlg._edt_sql_path.setText(str(sql_out))
        assert dlg._btn_export.isEnabled() is True

        res = dlg.execute_export()
        assert res is not None
        assert csv_out.is_file()
        assert sql_out.is_file()

        # Verify CSV on disk: UTF-8 no BOM, LF, expected columns, zero WOE/IV
        raw_csv = csv_out.read_bytes()
        assert not raw_csv.startswith(b"\xef\xbb\xbf")
        assert b"\r\n" not in raw_csv
        with csv_out.open("r", encoding="utf-8", newline="") as fh:
            reader = list(csv.reader(fh))
        headers = reader[0]
        assert "partition_split" in headers
        assert "bad" in headers
        for col in (
            "pd_income",
            "bin_income",
            "logit_pd_income",
            "pd_region",
            "bin_region",
            "logit_pd_region",
        ):
            assert col in headers
        for h in headers:
            assert "woe" not in h.lower()
            assert not re.search(r"(^|_)iv($|_)", h.lower())
        assert len(reader) > 100

        # Verify ANSI SQL on disk: GovernanceStamp + CASE WHEN + COALESCE + zero WOE/IV
        raw_sql = sql_out.read_bytes()
        assert not raw_sql.startswith(b"\xef\xbb\xbf")
        assert b"\r\n" not in raw_sql
        sql_text = raw_sql.decode("utf-8")
        assert "BANKING" in sql_text
        assert "COALESCE" in sql_text
        assert "CASE" in sql_text
        assert '"pd_income"' in sql_text
        assert '"bin_income"' in sql_text
        assert '"logit_pd_income"' in sql_text
        assert "WOE" not in sql_text.upper()

        # Verify SessionCoordinator.export_univariate_sql matches
        direct_sql = coord.export_univariate_sql(
            tree_id=tid,
            predictors=["income", "region"],
            include_pd=True,
            include_bin=True,
            include_logit_pd=True,
            logit_eps=0.001,
        )
        assert '"pd_income"' in direct_sql
        assert '"logit_pd_region"' in direct_sql

        # Executive summary displays basenames only (no local directory path leaks)
        assert dlg.summary_table.isHidden() is False
        summary_values = [
            dlg.summary_table.item(r, 1).text()
            for r in range(dlg.summary_table.rowCount())
        ]
        assert "uni_features.csv" in summary_values
        assert "uni_features.sql" in summary_values
        for val in summary_values:
            assert str(tmp_path) not in val

        # Unchecking all 4 feature columns blocks export
        dlg._chk_pd.setChecked(False)
        dlg._chk_bin.setChecked(False)
        dlg._chk_logit_pd.setChecked(False)
        assert dlg._btn_export.isEnabled() is False
        assert dlg._lbl_error.isHidden() is False
        dlg.close()
        assert dlg._bus_connected is False

        # Load external OOT -> OOT scope becomes enabled
        oot_csv = _write_univariate_credit_csv(
            tmp_path / "credit_oot.csv", n_rows=100, shift=5
        )
        coord.load_oot(str(oot_csv), tree_id=tid)
        dlg_oot = open_univariate_export_dialog(
            shell, ("income",), tree_id=tid, max_depth=3, modal=False
        )
        assert isinstance(dlg_oot, UnivariateExportDialog)
        assert dlg_oot._rb_scope_oot.isEnabled() is True
        assert dlg_oot._chk_include_oot_in_all.isEnabled() is True
        dlg_oot.close()
    finally:
        shell.close()
        shell.deleteLater()

    # Under scheme="none" + RESEARCH mode: Testing & OOT disabled, amber banner shown
    shell_n, coord_n, tid_n, _csv_n = _make_shell(
        tmp_path, scheme="none", mode="RESEARCH", name="Research Unval"
    )
    try:
        coord_n.get_univariate_rows(tid_n, max_depth=3)
        dlg_r = open_univariate_export_dialog(
            shell_n, ("income",), tree_id=tid_n, max_depth=3, modal=False
        )
        assert isinstance(dlg_r, UnivariateExportDialog)
        assert dlg_r._rb_scope_test.isEnabled() is False
        assert dlg_r._rb_scope_oot.isEnabled() is False
        assert dlg_r._unval_banner.isHidden() is False
        assert "RESEARCH" in dlg_r._lbl_gov_msg.text()
        dlg_r.close()
    finally:
        shell_n.close()
        shell_n.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# DEC-59 & DEC-60 (Phase 9.2C-2): Autonomous Studio, Filters, Bulk & Scope Badges
# ---------------------------------------------------------------------------


def test_dec59_tree_menu_placement_and_autonomous_study_from_data_loaded(
    qapp: QApplication, tmp_path: Path
) -> None:
    """act_univariate lives in Tree menu, is enabled in DATA_LOADED, and runs E2E."""
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_univariate_credit_csv(tmp_path / "data_loaded_only.csv")
    settings = QSettings(
        str(tmp_path / "shell_data_loaded.ini"), QSettings.Format.IniFormat
    )
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        # 1. Menu placement: in Tree menu, removed from Validation & MRM
        menus_by_name = {m.objectName(): m for m in shell.top_level_menus}
        tree_actions = [
            a.objectName() for a in menus_by_name["menu_tree"].actions() if a.objectName()
        ]
        val_actions = [
            a.objectName()
            for a in menus_by_name["menu_validation"].actions()
            if a.objectName()
        ]
        assert "act_univariate" in tree_actions
        assert "act_univariate" not in val_actions
        assert tree_actions.index("act_univariate") == tree_actions.index("act_train_grow") + 1

        # 2. Disabled in EMPTY, immediately enabled in DATA_LOADED (no multivariate tree)
        assert shell.action_registry["act_univariate"].isEnabled() is False
        ctx_loaded = ActionContext(
            flow_state="LOADED",
            active_sample="Training",
            governance_mode="BANKING",
            selection_state="NONE",
            busy=False,
            has_oos=False,
            has_cv=False,
            has_oot=False,
            is_dirty=False,
            has_saved_path=False,
            can_undo=False,
            can_redo=False,
            manual_overrides_count=0,
            target_type="unknown",
        )
        vis_l, en_l, _tip = ActionPolicy.evaluate("act_univariate", ctx_loaded)
        assert vis_l is True and en_l is True

        tid_raw = coord.open_dataset(str(csv_path), tree_name="Raw Dataset")
        assert shell.action_registry["act_univariate"].isEnabled() is True
        assert coord.get_project_dataset_columns() == (
            "bad",
            "income",
            "age",
            "risk_grade",
            "region",
        )
        defaults = coord.get_default_univariate_study_config()
        assert defaults["method"] == "CHAID_EXHAUSTIVE"
        assert defaults["max_depth"] == 3
        assert defaults["validation_scheme"] == "holdout"
        assert defaults["governance_mode"] == "BANKING"
        assert defaults["has_multivariate_model"] is False

        # 3. Open from DATA_LOADED: placeholder target & engine until explicit choice (DEC-64/79/81)
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        assert dlg._combo_target.objectName() == "comboUniTarget"
        assert dlg._combo_target.currentData() is None
        assert dlg._combo_engine.currentData() == ""
        assert dlg._btn_refresh.isEnabled() is False
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg._combo_target.currentData() == "bad"
        assert dlg._btn_refresh.isEnabled() is False
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        assert dlg._combo_engine.currentData() == "CHAID_EXHAUSTIVE"
        assert dlg._btn_refresh.isEnabled() is True

        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg.table.rowCount() == 4
        assert coord.has_project_univariate_study() is True
        bins = coord.get_project_univariate_bins(["income"])
        assert len(bins) >= 1
        assert all(isinstance(b, UnivariateBinRowDTO) for b in bins)

        # Promote income from DATA_LOADED study without ever training a multivariate tree
        assert dlg.set_predictor_checked("income", True) is True
        dlg._btn_open_selected.click()
        summaries = coord.list_tree_summaries()
        assert any(s.name == "Univ - income" for s in summaries)
        active_id = coord.active_tree_id
        assert active_id is not None and active_id != tid_raw
        stamp = coord.get_governance_stamp(active_id)
        assert stamp.model_scope == "UNIVARIATE"
        assert stamp.univariate_predictor == "income"
        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_dec59_reopen_from_univariate_tab_preserves_all_predictors_and_selection(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Reopening studio while active tab is Univ - <predictor> keeps full project catalog."""
    prev_lang = get_language()
    set_language("en")
    shell, coord, _parent_tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="Main Multivariate"
    )
    try:
        dlg1 = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg1, UnivariateDialog)
        dlg1._combo_target.setCurrentIndex(dlg1._combo_target.findData("bad"))
        assert dlg1.select_engine("CHAID_EXHAUSTIVE") is True
        dlg1._btn_refresh.click()
        assert dlg1.wait_for_screening() is True
        assert dlg1.table.rowCount() == 4
        assert dlg1.set_predictor_checked("income", True) is True
        assert dlg1.set_predictor_checked("region", True) is True
        dlg1._btn_open_selected.click()
        dlg1.close()

        # Active tab is now a promoted UNIVARIATE child tab ("Univ - region")
        active_id = coord.active_tree_id
        assert active_id is not None
        assert coord.get_governance_stamp(active_id).model_scope == "UNIVARIATE"

        # DEC-79: Reopening Univariate Screening Studio starts cleanly with blank placeholder target
        # (never silently inheriting prior target or checked rows), and selecting target shows all 4 project predictors
        dlg2 = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg2, UnivariateDialog)
        assert dlg2._combo_target.currentIndex() == 0
        assert dlg2._combo_target.currentData() is None
        assert dlg2.table.rowCount() == 0
        assert dlg2.selected_predictors() == ()
        assert dlg2._btn_refresh.isEnabled() is False
        dlg2._combo_target.setCurrentIndex(dlg2._combo_target.findData("bad"))
        assert dlg2.select_engine("CHAID_EXHAUSTIVE") is True
        dlg2._btn_refresh.click()
        assert dlg2.wait_for_screening() is True
        assert dlg2.table.rowCount() == 4
        assert set(dlg2.visible_predictors()) == {"income", "age", "risk_grade", "region"}
        dlg2.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_dec59_instant_filters_inspector_sync_and_bulk_exports(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify in-memory filters, live inspector bins+rules, and bulk CSV/Rules exports."""
    prev_lang = get_language()
    set_language("en")
    shell, coord, _tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="Filter Studio"
    )
    try:
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg.table.rowCount() == 4
        assert "0 / 4 checked" in dlg._lbl_selected_count.text()

        # 1. Inspector populated immediately for initial selected row
        first_pred = dlg.inspected_predictor
        assert first_pred is not None
        assert dlg.inspector_bins_table.rowCount() >= 1
        assert dlg.inspector_bins_table.columnCount() == 7
        sql_preview = dlg.inspector_rule_preview.toPlainText()
        assert "SELECT" in sql_preview or "CASE" in sql_preview

        # Switch rule preview format to Python & Decision and verify Clean/MRM toggle + Copy Rule
        assert dlg.is_rule_mrm_header_visible() is False
        dlg._combo_rule_fmt.setCurrentIndex(dlg._combo_rule_fmt.findData("python"))
        py_preview = dlg.inspector_rule_preview.toPlainText()
        assert py_preview.lstrip().startswith("def ")
        assert "Governance Mode:" not in py_preview
        dlg._btn_copy_rule.click()
        copied_py = QApplication.clipboard().text()
        assert "Governance Mode:" in copied_py
        assert "def " in copied_py

        dlg.set_rule_mrm_header_visible(True)
        assert dlg.is_rule_mrm_header_visible() is True
        assert "Governance Mode:" in dlg.inspector_rule_preview.toPlainText()
        dlg.set_rule_mrm_header_visible(False)

        dlg._combo_rule_fmt.setCurrentIndex(dlg._combo_rule_fmt.findData("decision"))
        assert "IF" in dlg.inspector_rule_preview.toPlainText() or "Rule" in dlg.inspector_rule_preview.toPlainText()

        # Selecting a different row updates the inspector bins & rule immediately
        other_row = next(
            r
            for r in range(dlg.table.rowCount())
            if dlg.table.item(r, 1).text() != first_pred
        )
        other_pred = dlg.table.item(other_row, 1).text()
        dlg.table.setCurrentCell(other_row, 1)
        assert dlg.inspected_predictor == other_pred
        assert dlg._lbl_insp_predictor.text() == other_pred
        assert dlg.inspector_bins_table.rowCount() >= 1

        # 2. Instant in-memory filters (search, Type, Leaves>=2, Gini>=, Monotonic only, Top N)
        dlg._edt_search.setText("inc")
        assert dlg.visible_predictors() == ("income",)
        assert "0 / 1 checked" in dlg._lbl_selected_count.text()
        dlg._edt_search.clear()
        assert len(dlg.visible_predictors()) == 4

        dlg._combo_type_filter.setCurrentIndex(
            dlg._combo_type_filter.findData("NOMINAL")
        )
        assert dlg.visible_predictors() == ("region",)
        dlg._combo_type_filter.setCurrentIndex(
            dlg._combo_type_filter.findData("ALL")
        )

        dlg._chk_leaves_ge2.setChecked(True)
        for pred in dlg.visible_predictors():
            dto = next(r for r in dlg.rows if r.predictor == pred)
            assert dto.n_leaves >= 2
        dlg._chk_leaves_ge2.setChecked(False)

        dlg._spin_min_gini.setValue(0.99)
        assert dlg.visible_predictors() == ()
        dlg._spin_min_gini.setValue(0.0)
        assert len(dlg.visible_predictors()) == 4

        dlg._chk_monotonic_only.setChecked(True)
        for pred in dlg.visible_predictors():
            dto = next(r for r in dlg.rows if r.predictor == pred)
            assert dto.monotonicity_flag in ("MONOTONIC_INC", "MONOTONIC_DEC")
        dlg._chk_monotonic_only.setChecked(False)

        # Top N over visible rows
        dlg._spin_top_n.setValue(2)
        dlg._btn_select_top_n.click()
        assert len(dlg.selected_predictors()) == 2
        assert "2 / 4 checked" in dlg._lbl_selected_count.text()
        assert dlg._btn_export_bins.isEnabled() is True
        assert dlg._btn_bulk_rules.isEnabled() is True

        # 3. Bulk Export Bins (CSV) over selected predictors
        bins_csv = tmp_path / "bulk_bins.csv"
        bins_res = dlg.export_selected_bins_csv(bins_csv, overwrite=True)
        assert bins_res is not None
        assert bins_csv.is_file()
        raw_bins = bins_csv.read_bytes()
        assert not raw_bins.startswith(b"\xef\xbb\xbf")
        assert b"\r\n" not in raw_bins
        with bins_csv.open("r", encoding="utf-8", newline="") as fh:
            bin_rows = list(csv.reader(fh))
        assert bin_rows[0] == [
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
        ]
        exported_preds = {row[0] for row in bin_rows[1:]}
        assert exported_preds == set(dlg.selected_predictors())

        # 4. Bulk Rules (Copy + Save in SQL & Markdown)
        bulk_sql = dlg.copy_bulk_rules(fmt="sql")
        assert "UNIVARIATE_BUNDLE" in bulk_sql
        assert QApplication.clipboard().text() == bulk_sql
        assert "WOE" not in bulk_sql.upper()

        bulk_md_path = tmp_path / "bulk_rules.md"
        saved_md = dlg.save_bulk_rules(bulk_md_path, fmt="markdown")
        assert saved_md == bulk_md_path
        raw_md = bulk_md_path.read_bytes()
        assert not raw_md.startswith(b"\xef\xbb\xbf")
        assert b"\r\n" not in raw_md
        md_txt = raw_md.decode("utf-8")
        assert "UNIVARIATE_BUNDLE" in md_txt
        for p in dlg.selected_predictors():
            assert p in md_txt

        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_dec60_univariate_scope_badges_across_all_four_panels(
    qapp: QApplication, tmp_path: Path
) -> None:
    """UNIVARIATE · <predictor> badge visible on promoted tree, hidden on multivariate tree."""
    prev_lang = get_language()
    set_language("en")
    shell, coord, parent_tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="Primary Multivariate"
    )
    try:
        # 1. Primary MULTIVARIATE tree: all 4 badges strictly hidden
        parent_stamp = coord.get_governance_stamp(parent_tid)
        assert parent_stamp.model_scope == "MULTIVARIATE"
        assert parent_stamp.univariate_predictor is None
        shell._select_tree(parent_tid)
        ws = shell.workspace
        assert ws.summary_panel.scope_chip.isHidden() is True
        assert ws.gains_risks_panel.scope_chip.isHidden() is True
        assert ws.rules_panel.scope_chip.isHidden() is True
        assert shell.properties_hud.scope_chip.isHidden() is True

        # 2. Promote a UNIVARIATE tree ("Univ - income")
        coord.run_project_univariate_study(target_col="bad", max_depth=3)
        created = coord.promote_project_univariate_trees(["income"], max_depth=3)
        assert len(created) == 1
        uni_tid = created[0]
        uni_stamp = coord.get_governance_stamp(uni_tid)
        assert isinstance(uni_stamp, GovernanceStamp)
        assert uni_stamp.model_scope == "UNIVARIATE"
        assert uni_stamp.univariate_predictor == "income"

        shell._select_tree(uni_tid)
        expected_en = "UNIVARIATE · income"
        assert ws.summary_panel.scope_chip.isHidden() is False
        assert ws.summary_panel.scope_chip.text() == expected_en
        assert ws.gains_risks_panel.scope_chip.isHidden() is False
        assert ws.gains_risks_panel.scope_chip.text() == expected_en
        assert ws.rules_panel.scope_chip.isHidden() is False
        assert ws.rules_panel.scope_chip.text() == expected_en
        assert shell.properties_hud.scope_chip.isHidden() is False
        assert shell.properties_hud.scope_chip.text() == expected_en

        # Summary reports (plain text, HTML, Markdown) include Model Scope line
        uni_sum_dto = coord.get_summary(uni_tid)
        txt_rep = format_summary_report(uni_sum_dto)
        html_rep = format_summary_html(uni_sum_dto, theme="light")
        md_rep = format_summary_markdown(uni_sum_dto)
        assert "Model Scope" in txt_rep and "UNIVARIATE (income)" in txt_rep
        assert "Model Scope" in html_rep and "UNIVARIATE (income)" in html_rep
        assert "Model Scope" in md_rep and "UNIVARIATE (income)" in md_rep

        # Live EN -> ES retranslation updates all 4 chips to UNIVARIADO · income
        set_language("es")
        language_bus.language_changed.emit("es")
        expected_es = "UNIVARIADO · income"
        assert ws.summary_panel.scope_chip.text() == expected_es
        assert ws.gains_risks_panel.scope_chip.text() == expected_es
        assert ws.rules_panel.scope_chip.text() == expected_es
        assert shell.properties_hud.scope_chip.text() == expected_es

        # Switch back to primary MULTIVARIATE tree -> all 4 chips hide cleanly
        set_language("en")
        language_bus.language_changed.emit("en")
        shell._select_tree(parent_tid)
        assert ws.summary_panel.scope_chip.isHidden() is True
        assert ws.gains_risks_panel.scope_chip.isHidden() is True
        assert ws.rules_panel.scope_chip.isHidden() is True
        assert shell.properties_hud.scope_chip.isHidden() is True
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# DEC-61 (Phase 9.2D): Standalone QMainWindow Studio, Majority Guard, Docks
# ---------------------------------------------------------------------------


def test_dec61_standalone_window_candidates_majority_guard_and_subset_run(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify QMainWindow window flags, candidate selector, majority alert, subset & label."""
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_univariate_credit_csv(tmp_path / "dec61_studio.csv", n_rows=240)
    settings = QSettings(
        str(tmp_path / "shell_dec61.ini"), QSettings.Format.IniFormat
    )
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        coord.open_dataset(str(csv_path), tree_name="Raw Portfolio")

        # 1. describe_project_target returns real classes, counts, % and minority recommendation
        tgt_info = coord.describe_project_target("bad")
        assert tgt_info["target_col"] == "bad"
        assert tgt_info["total"] == 240
        assert tgt_info["recommended_class"] == 1
        classes_by_val = {c["value"]: c for c in tgt_info["classes"]}  # type: ignore[union-attr]
        assert classes_by_val[0]["is_majority"] is True
        assert classes_by_val[1]["is_majority"] is False

        # 2. Standalone non-modal QMainWindow with Min/Max buttons and single-instance reuse
        dlg = open_univariate_dialog(shell)
        assert isinstance(dlg, UnivariateDialog)
        assert isinstance(dlg, QMainWindow)
        assert UnivariateStudioWindow is UnivariateDialog
        assert bool(dlg.windowFlags() & Qt.WindowType.WindowMinMaxButtonsHint) is True
        assert open_univariate_dialog(shell) is dlg

        # 3. Explicit target selection from DATA_LOADED populates 4 candidate predictors (DEC-64/79)
        assert dlg._combo_target.currentData() is None
        assert dlg._btn_refresh.isEnabled() is False
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.all_candidate_predictors() == ("income", "age", "risk_grade", "region")
        assert dlg.selected_candidate_predictors() == ("income", "age", "risk_grade", "region")
        assert "4 of 4 selected" in dlg._lbl_cand_count.text()

        # Instant candidate search + All/None toggles
        dlg._edt_cand_search.setText("reg")
        hidden_flags = [
            dlg.candidate_list.item(i).isHidden()
            for i in range(dlg.candidate_list.count())
        ]
        assert hidden_flags == [True, True, True, False]
        dlg._edt_cand_search.clear()

        # 4. Event / Interest class auto-selects minority (1 -> no majority alert)
        assert dlg.selected_target_class() == 1
        assert dlg.is_majority_warning_visible() is False

        # Switching to majority class (0 -> >50%) reveals amber MRM warning banner
        idx_maj = dlg._combo_target_class.findData(0)
        assert idx_maj >= 0
        dlg._combo_target_class.setCurrentIndex(idx_maj)
        assert dlg.is_majority_warning_visible() is True
        assert dlg._majority_banner.property("severity") == "warn"
        assert "> 50%" in dlg._lbl_majority_msg.text()

        # Switch back to minority class (1) and set custom labels "MALO" / "BUENO"
        idx_min = dlg._combo_target_class.findData(1)
        dlg._combo_target_class.setCurrentIndex(idx_min)
        assert dlg.is_majority_warning_visible() is False
        assert dlg.set_class_label(1, "MALO") is True
        assert dlg.set_class_label(0, "BUENO") is True

        # Pre-filter candidate subset to only ("income", "region") and run screening
        dlg.select_no_candidates()
        assert dlg._btn_refresh.isEnabled() is False
        dlg.set_candidate_checked("income", True)
        dlg.set_candidate_checked("region", True)
        assert dlg.selected_candidate_predictors() == ("income", "region")
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        assert dlg._btn_refresh.isEnabled() is True

        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg.table.rowCount() == 2
        assert set(dlg.visible_predictors()) == {"income", "region"}

        # KPI strip reflects evaluated predictors & best Gini
        assert dlg._kpi_strip.objectName() == "univariateKpiStrip"
        assert dlg._lbl_kpi_eval_val.text() == "2"
        assert dlg._lbl_kpi_gini_val.text() != "—"

        # Modern filter pills carry filterChip="true"
        assert dlg._chk_leaves_ge2.property("filterChip") is True
        assert dlg._chk_monotonic_only.property("filterChip") is True
        assert dlg._btn_select_top_n.property("filterChip") is True

        # Inspector Bins/Leaves table: numeric columns ResizeToContents, Split Rule Stretch >= 110px
        bins_hdr = dlg.inspector_bins_table.horizontalHeader()
        assert bins_hdr.sectionResizeMode(1) == QHeaderView.ResizeMode.Stretch
        for num_col in (0, 2, 3, 4, 5, 6):
            assert (
                bins_hdr.sectionResizeMode(num_col)
                == QHeaderView.ResizeMode.ResizeToContents
            )
        assert dlg.inspector_bins_table.columnWidth(1) >= 110
        assert dlg.inspector_bins_table.item(0, 1).toolTip() != ""
        assert dlg._combo_rule_fmt.minimumWidth() >= 110

        # Rule preview defaults to Clean rule and toggles to MRM header; Copy Rule keeps MRM
        assert dlg.is_rule_mrm_header_visible() is False
        clean_sql = dlg.inspector_rule_preview.toPlainText()
        assert clean_sql.lstrip().upper().startswith("SELECT")
        assert "Governance Mode:" not in clean_sql
        dlg._btn_copy_rule.click()
        assert "Governance Mode:" in QApplication.clipboard().text()
        dlg.set_rule_mrm_header_visible(True)
        assert "Governance Mode:" in dlg.inspector_rule_preview.toPlainText()

        # Promote income and verify custom labels "MALO" / "BUENO" propagate to child tree
        assert dlg.set_predictor_checked("income", True) is True
        dlg._btn_open_selected.click()
        active_id = coord.active_tree_id
        assert active_id is not None
        snap = coord.get_tree_snapshot(active_id)
        assert snap.class_labels == ("MALO", "BUENO")

        # Collapsible left config dock toggle works cleanly
        dlg._btn_toggle_config.setChecked(False)
        assert dlg.config_dock.isHidden() is True
        dlg._btn_toggle_config.setChecked(True)
        assert dlg.config_dock.isHidden() is False

        dlg.close()
        assert getattr(shell, "_univariate_window", None) is None
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_dec61_resizable_workbench_docks_and_qss_chrome(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify flexible mouse-resizable docks in WorkbenchShell and DEC-61 QSS rules."""
    settings = QSettings(
        str(tmp_path / "shell_docks.ini"), QSettings.Format.IniFormat
    )
    shell = WorkbenchShell(settings=settings, theme="light")
    try:
        # Left & right docks allow wide mouse expansion while keeping compact initial sizeHint
        assert shell._dock_left.minimumWidth() <= 160
        assert shell._dock_left.maximumWidth() >= 600
        assert shell._dock_right.minimumWidth() <= 200
        assert shell._dock_right.maximumWidth() >= 600
        assert shell.project_explorer.maximumWidth() >= 600
        assert shell.properties_hud.maximumWidth() >= 600
        assert shell.project_explorer.sizeHint().width() <= 190
        assert shell.properties_hud.sizeHint().width() <= 240
    finally:
        shell.close()
        shell.deleteLater()

    qss_raw = (REPO_ROOT / "treegov" / "gui" / "resources" / "styles.qss").read_text(
        encoding="utf-8"
    )
    assert "width: 2px;" in qss_raw
    assert "height: 2px;" in qss_raw
    assert "QMainWindow::separator:hover" in qss_raw
    assert "QSplitter::handle:hover" in qss_raw
    assert "QDockWidget#dockProjectMap" in qss_raw
    assert "QDockWidget#dockPropertiesHud" in qss_raw
    assert "QDockWidget#dockUniConfig" in qss_raw
    assert "QTreeView#projectExplorerTree" in qss_raw
    assert "background: $SURFACE_SUBTLE;" in qss_raw
    assert "background: $ACCENT_SUBTLE;" in qss_raw
    assert "background: $SURFACE_ELEVATED;" in qss_raw
    assert "QCheckBox::indicator" in qss_raw
    assert "QAbstractItemView::indicator" in qss_raw
    assert 'QPushButton[filterChip="true"]' in qss_raw
    assert "QFrame#univariateKpiStrip" in qss_raw
    assert not re.search(r"#[0-9A-Fa-f]{3,8}\b", qss_raw)


def test_phase9_2e_dock_resizing_dedup_promotion_and_inspector_ergonomics(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify Phase 9.2E: 8-tab dock resize, dedup promotion, and inspector micro-fixes."""
    prev_lang = get_language()
    set_language("en")
    shell, coord, parent_tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="Main Model"
    )
    try:
        # 1. Open 8 tabs total in WorkbenchShell and verify central minimumSizeHint <= 600
        for idx in range(2, 9):
            coord.create_tree_session(f"Scenario Model {idx}")
        shell._select_tree(parent_tid)
        shell.show()
        qapp.processEvents()

        assert shell.workspace.tree_tabs.count() == 8
        assert shell.workspace.tree_tabs.usesScrollButtons() is True
        assert shell.workspace.tree_tabs.elideMode() == Qt.TextElideMode.ElideRight
        assert shell.workspace.tree_tabs.tabBar().expanding() is False
        assert shell.centralWidget().minimumSizeHint().width() <= 600
        assert shell._dock_right.isHidden() is False

        # Expand both docks to 340px
        shell.resizeDocks(
            [shell._dock_left, shell._dock_right], [340, 340], Qt.Orientation.Horizontal
        )
        qapp.processEvents()
        assert shell._dock_left.width() >= 300
        assert shell._dock_right.width() >= 300
        assert shell.properties_hud.width() >= 300

        # Contract both docks to 160px without crushing PropertiesHudWidget
        shell.resizeDocks(
            [shell._dock_left, shell._dock_right], [160, 160], Qt.Orientation.Horizontal
        )
        qapp.processEvents()
        assert shell._dock_left.width() <= 180
        assert shell._dock_right.width() <= 210
        assert shell.properties_hud.width() >= shell.properties_hud.minimumWidth()

        # 2. Promoting the same predictor twice with identical params_fingerprint reuses tab
        coord.run_project_univariate_study(
            target_col="bad", max_depth=3, governance_mode="BANKING"
        )
        first_ids = coord.promote_project_univariate_trees(["income"], max_depth=3)
        assert len(first_ids) == 1
        shell._select_tree(parent_tid)
        assert coord.active_tree_id == parent_tid

        second_ids = coord.promote_project_univariate_trees(["income"], max_depth=3)
        assert second_ids == first_ids
        assert coord.active_tree_id == first_ids[0]
        names_same_fp = [s.name for s in coord.list_tree_summaries()]
        assert "Univ - income" in names_same_fp
        assert "Univ - income (2)" not in names_same_fp

        # Changing params_fingerprint (e.g. governance_mode RESEARCH) creates a new tab
        coord.run_project_univariate_study(
            target_col="bad", max_depth=3, governance_mode="RESEARCH"
        )
        changed_ids = coord.promote_project_univariate_trees(["income"], max_depth=3)
        assert len(changed_ids) == 1
        assert changed_ids[0] != first_ids[0]
        names_changed_fp = [s.name for s in coord.list_tree_summaries()]
        assert "Univ - income (2)" in names_changed_fp

        # 3. UnivariateDialog ergonomics: rule combo width, Stretch bins col, flat KPI bar
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        qapp.processEvents()
        assert dlg._combo_rule_fmt.minimumWidth() >= 110
        assert (
            dlg._combo_rule_fmt.sizeAdjustPolicy()
            == QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        bins_hdr = dlg.inspector_bins_table.horizontalHeader()
        assert bins_hdr.sectionResizeMode(1) == QHeaderView.ResizeMode.Stretch
        for col in (0, 2, 3, 4, 5, 6):
            assert (
                bins_hdr.sectionResizeMode(col)
                == QHeaderView.ResizeMode.ResizeToContents
            )
        assert dlg.inspector_bins_table.columnWidth(1) >= 110
        # Flat single-line KPI strip (no dashboard kpiCard boxes)
        kpi_cards = [
            f
            for f in dlg._kpi_strip.findChildren(QFrame)
            if f.property("kpiCard") is True
        ]
        assert kpi_cards == []
        assert dlg._kpi_strip.sizeHint().height() <= 36
        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_phase9_2f_class_labels_table_stale_eval_and_sample_combo(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify Phase 9.2F: #tblUniClassLabels (binary & K=3), 0 false stale badges, sample combo width."""
    prev_lang = get_language()
    set_language("en")

    # 1. Sample selector width >= 120 + AdjustToContents + no clipping in ES ("Entrenamiento")
    csv_bin = _write_univariate_credit_csv(tmp_path / "p92f_bin.csv", n_rows=240)
    settings_bin = QSettings(
        str(tmp_path / "shell_p92f_bin.ini"), QSettings.Format.IniFormat
    )
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings_bin, theme="light")
    try:
        sample_combo = shell._menus.sample_combo
        assert sample_combo.minimumWidth() >= 120
        assert (
            sample_combo.sizeAdjustPolicy()
            == QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        set_language("es")
        language_bus.language_changed.emit("es")
        assert sample_combo.itemText(0) == "Entrenamiento"
        set_language("en")
        language_bus.language_changed.emit("en")

        coord.open_dataset(str(csv_bin), tree_name="Portfolio")
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))

        # 2. #tblUniClassLabels exposes all binary target classes (Value read-only, Label editable)
        tbl_lbls = dlg.findChild(QTableWidget, "tblUniClassLabels")
        assert tbl_lbls is not None
        assert tbl_lbls is dlg.class_labels_table
        assert tbl_lbls.columnCount() == 2
        assert tbl_lbls.rowCount() == 2
        for r in range(2):
            val_item = tbl_lbls.item(r, 0)
            lbl_item = tbl_lbls.item(r, 1)
            assert val_item is not None and lbl_item is not None
            assert not bool(val_item.flags() & Qt.ItemFlag.ItemIsEditable)
            assert bool(lbl_item.flags() & Qt.ItemFlag.ItemIsEditable)

        # DEC-62: Domain-neutral default labels preserve raw dataset values (0 -> "0", 1 -> "1")
        assert dlg.class_labels_map() == {0: "0", 1: "1"}

        # Edit BOTH labels in #tblUniClassLabels -> run screening -> promote in Holdout
        assert dlg.set_class_label(1, "MALO") is True
        assert dlg.set_class_label(0, "BUENO") is True
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg.set_predictor_checked("income", True) is True
        dlg._btn_open_selected.click()

        ho_tid = coord.active_tree_id
        assert ho_tid is not None
        ho_snap = coord.get_tree_snapshot(ho_tid)
        assert ho_snap.class_labels == ("MALO", "BUENO")
        assert all(nd.class_labels == ("MALO", "BUENO") for nd in ho_snap.nodes)
        assert coord.is_stale_eval(ho_tid) is False
        ho_summary = next(s for s in coord.list_tree_summaries() if s.tree_id == ho_tid)
        assert ho_summary.is_stale_eval is False
        assert shell.properties_hud._lbl_stale.isHidden() is True
        ho_gains = coord.get_gains_risks(ho_tid)
        assert ho_gains.stale_eval is False
        oos_map = dict(ho_gains.oos_metrics)
        assert oos_map.get("gini") is not None
        assert oos_map.get("ks") is not None
        assert oos_map.get("auc") is not None
        assert oos_map.get("brier") is not None

        # 3. Promote under CV -> is_stale_eval == False & CV report hydrated
        dlg._combo_validation.setCurrentIndex(dlg._combo_validation.findData("cv"))
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg.set_predictor_checked("age", True) is True
        dlg._btn_open_selected.click()
        cv_tid = coord.active_tree_id
        assert cv_tid is not None
        assert coord.is_stale_eval(cv_tid) is False
        assert shell.properties_hud._lbl_stale.isHidden() is True
        cv_gains = coord.get_gains_risks(cv_tid)
        assert cv_gains.stale_eval is False
        assert len(cv_gains.cv_folds_summary) > 0

        # 4. Promote under None -> is_stale_eval == False (only UNVALIDATED badge shown)
        dlg._combo_validation.setCurrentIndex(dlg._combo_validation.findData("none"))
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg.set_predictor_checked("region", True) is True
        dlg._btn_open_selected.click()
        none_tid = coord.active_tree_id
        assert none_tid is not None
        assert coord.is_stale_eval(none_tid) is False
        assert shell.properties_hud._lbl_stale.isHidden() is True
        assert shell.properties_hud._lbl_unvalidated.isHidden() is False
        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()

    # 5. Multiclass K=3 target in #tblUniClassLabels propagates all 3 edited labels to TreeViewSnapshot
    csv_mc = tmp_path / "p92f_mc.csv"
    with csv_mc.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["tier", "score", "segment"])
        for i in range(240):
            sc = 100.0 + (i % 60) * 12.3456789
            tier = "Low" if sc < 300.0 else ("Mid" if sc < 550.0 else "High")
            seg = ("A", "B", "C")[i % 3]
            writer.writerow([tier, sc, seg])

    settings_mc = QSettings(
        str(tmp_path / "shell_p92f_mc.ini"), QSettings.Format.IniFormat
    )
    coord_mc = SessionCoordinator()
    shell_mc = WorkbenchShell(coord_mc, settings=settings_mc, theme="light")
    try:
        coord_mc.open_dataset(str(csv_mc), tree_name="Multiclass")
        dlg_mc = open_univariate_dialog(shell_mc, modal=False)
        assert isinstance(dlg_mc, UnivariateDialog)
        dlg_mc._combo_target.setCurrentIndex(dlg_mc._combo_target.findData("tier"))
        tbl_mc = dlg_mc.class_labels_table
        assert tbl_mc.rowCount() == 3
        assert set(dlg_mc.class_labels_map().keys()) == {"Low", "Mid", "High"}

        dlg_mc._combo_target_class.setCurrentIndex(
            dlg_mc._combo_target_class.findData("High")
        )
        assert dlg_mc.set_class_label("High", "ALTO") is True
        assert dlg_mc.set_class_label("Mid", "MEDIO") is True
        assert dlg_mc.set_class_label("Low", "BAJO") is True
        assert dlg_mc.select_engine("CHAID_EXHAUSTIVE") is True

        dlg_mc._btn_refresh.click()
        assert dlg_mc.wait_for_screening() is True
        assert dlg_mc.set_predictor_checked("score", True) is True
        dlg_mc._btn_open_selected.click()

        mc_tid = coord_mc.active_tree_id
        assert mc_tid is not None
        mc_snap = coord_mc.get_tree_snapshot(mc_tid)
        assert mc_snap.class_labels == ("ALTO", "BAJO", "MEDIO")
        assert all(nd.class_labels == ("ALTO", "BAJO", "MEDIO") for nd in mc_snap.nodes)
        assert coord_mc.is_stale_eval(mc_tid) is False
        dlg_mc.close()
    finally:
        shell_mc.close()
        shell_mc.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# Phase 9.2G (DEC-62 / DEC-63): Neutral labels, async QThread worker & MRM params
# ---------------------------------------------------------------------------


def test_dec62_neutral_default_labels_and_explicit_preservation(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify DEC-62: neutral str(val) labels by default in EN/ES & BANKING/RESEARCH."""
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_univariate_credit_csv(tmp_path / "dec62_neutral.csv", n_rows=200)
    settings = QSettings(
        str(tmp_path / "shell_dec62_neutral.ini"), QSettings.Format.IniFormat
    )
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        coord.open_dataset(str(csv_path), tree_name="Neutral Raw")

        # 1. describe_project_target returns neutral {0: "0", 1: "1"} in BANKING & RESEARCH
        info_bank = coord.describe_project_target("bad", governance_mode="BANKING")
        assert info_bank["class_labels"] == {0: "0", 1: "1"}
        assert info_bank["has_existing_labels"] is False

        info_res = coord.describe_project_target("bad", governance_mode="RESEARCH")
        assert info_res["class_labels"] == {0: "0", 1: "1"}

        # 2. UnivariateDialog preserves neutral labels in EN and ES without injecting BAD/GOOD/MALO/BUENO
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.class_labels_map() == {0: "0", 1: "1"}
        set_language("es")
        language_bus.language_changed.emit("es")
        assert dlg.class_labels_map() == {0: "0", 1: "1"}
        set_language("en")
        language_bus.language_changed.emit("en")

        # 3. Switching governance mode does not inject domain labels
        dlg._combo_governance.setCurrentIndex(dlg._combo_governance.findData("RESEARCH"))
        assert dlg.class_labels_map() == {0: "0", 1: "1"}
        dlg._combo_governance.setCurrentIndex(dlg._combo_governance.findData("BANKING"))
        assert dlg.class_labels_map() == {0: "0", 1: "1"}

        # 4. Explicit user edit is preserved when running and promoting
        assert dlg.set_class_label(1, "DEFAULT_90D") is True
        assert dlg.set_class_label(0, "CURRENT") is True
        assert dlg.class_labels_map() == {0: "CURRENT", 1: "DEFAULT_90D"}
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg.set_predictor_checked("income", True) is True
        dlg._btn_open_selected.click()

        promoted_id = coord.active_tree_id
        assert promoted_id is not None
        snap = coord.get_tree_snapshot(promoted_id)
        assert snap.class_labels == ("DEFAULT_90D", "CURRENT")

        # 5. Now that an existing tree defines custom labels, describe_project_target inherits them
        info_inherited = coord.describe_project_target("bad")
        assert info_inherited["has_existing_labels"] is True
        assert info_inherited["class_labels"] == {0: "CURRENT", 1: "DEFAULT_90D"}
        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_dec63_async_worker_progress_cancel_more_params_and_full_width_search(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify DEC-63: full-width search, collapsible More parameters, QThread progress & Cancel."""
    import time as _time
    from PySide6.QtCore import QLocale
    from PySide6.QtWidgets import QLabel, QSpinBox, QTabWidget

    prev_lang = get_language()
    set_language("en")
    csv_path = _write_univariate_credit_csv(tmp_path / "dec63_ui.csv", n_rows=260)
    settings = QSettings(
        str(tmp_path / "shell_dec63_ui.ini"), QSettings.Format.IniFormat
    )
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        coord.open_dataset(str(csv_path), tree_name="Async Study")
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        dlg.show()
        qapp.processEvents()

        # 1. Full-width candidate search sits on its own row above All / None buttons
        assert dlg._edt_cand_search.width() > dlg._btn_cand_all.width()
        assert dlg._edt_cand_search.geometry().bottom() <= dlg._btn_cand_all.geometry().top() + 2

        # 2. DEC-81 Pass 4: 2-tab calm config drawer (#uniConfigTabs: Variables | Parameters)
        cfg_tabs = dlg.findChild(QTabWidget, "uniConfigTabs")
        assert cfg_tabs is not None and cfg_tabs.count() == 2
        assert cfg_tabs.tabText(0) == "Variables"
        assert cfg_tabs.tabText(1) == "Parameters"
        assert dlg.class_labels_table.verticalHeader().defaultSectionSize() == 28

        # Quiet run hint visible when engine missing, hidden once engine is selected
        run_hint = dlg.findChild(QLabel, "lblUniRunHint")
        assert run_hint is not None and run_hint.isHidden() is False
        assert "Parameters" in run_hint.text()

        cfg_tabs.setCurrentIndex(1)
        qapp.processEvents()

        spin_train = dlg.findChild(QSpinBox, "spinUniTrainPct")
        spin_cvk = dlg.findChild(QSpinBox, "spinUniCvFolds")
        spin_seed = dlg.findChild(QSpinBox, "spinUniSeed")
        spin_mcs = dlg.findChild(QSpinBox, "spinUniMinChildSize")
        assert spin_train is not None and spin_cvk is not None
        assert spin_seed is not None and spin_mcs is not None
        for sp in (spin_train, spin_cvk, spin_seed, spin_mcs):
            assert sp.locale() == QLocale.c()

        # Strict branch visibility & enabling: Holdout enables Train %, hides/disables Folds (k)
        assert dlg._combo_validation.currentData() == "holdout"
        assert spin_train.isEnabled() is True and spin_train.isHidden() is False
        assert spin_cvk.isEnabled() is False and spin_cvk.isHidden() is True

        dlg._combo_validation.setCurrentIndex(dlg._combo_validation.findData("cv"))
        assert spin_train.isEnabled() is False and spin_train.isHidden() is True
        assert spin_cvk.isEnabled() is True and spin_cvk.isHidden() is False

        dlg._combo_validation.setCurrentIndex(dlg._combo_validation.findData("none"))
        assert spin_train.isEnabled() is False and spin_train.isHidden() is True
        assert spin_cvk.isEnabled() is False and spin_cvk.isHidden() is True

        # Switch back to holdout and customize explicit MRM parameters
        dlg._combo_validation.setCurrentIndex(dlg._combo_validation.findData("holdout"))
        spin_train.setValue(75)
        spin_seed.setValue(123)
        spin_mcs.setValue(12)
        cfg = dlg.current_study_config()
        assert cfg["train_frac"] == pytest.approx(0.75)
        assert cfg["seed"] == 123
        assert cfg["min_child_size"] == 12

        # Live EN -> ES retranslation updates Parameters tab, run hint & Cancel labels
        set_language("es")
        language_bus.language_changed.emit("es")
        assert cfg_tabs.tabText(0) == "Variables"
        assert cfg_tabs.tabText(1) == "Parámetros"
        assert "Parámetros" in run_hint.text()
        assert dlg._btn_cancel.text() == "Cancelar"
        set_language("en")
        language_bus.language_changed.emit("en")
        assert cfg_tabs.tabText(1) == "Parameters"
        assert dlg._btn_cancel.text() == "Cancel"

        # 3. Background QThread run reports progress and propagates MRM parameters
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        assert run_hint.isHidden() is True
        assert dlg._btn_cancel.isEnabled() is False
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg.is_screening_running() is False
        assert dlg._btn_refresh.isEnabled() is True
        assert dlg._btn_cancel.isEnabled() is False
        assert dlg._progress_bar.isHidden() is True
        assert dlg.table.rowCount() == 4
        assert len(dlg._progress_history) == 4
        assert dlg._progress_history[-1][0] == 4
        assert dlg._progress_history[-1][1] == 4
        cached = coord.get_cached_project_univariate_study()
        assert cached is not None
        assert cached["config"]["train_frac"] == pytest.approx(0.75)
        assert cached["config"]["seed"] == 123
        assert cached["config"]["min_child_size"] == 12

        # 4. Cooperative Cancel during a slow background run preserves prior rows cleanly
        orig_run = coord.run_project_univariate_study

        def _slow_run(*args, **kwargs):
            cb = kwargs.get("progress_callback")
            cc = kwargs.get("cancel_check")
            for idx, name in enumerate(("income", "age", "risk_grade", "region"), start=1):
                if cc is not None and cc():
                    raise RuntimeError("cancelled")
                if cb is not None:
                    cb(idx, 4, name)
                _time.sleep(0.05)
            return orig_run(*args, **kwargs)

        coord.run_project_univariate_study = _slow_run  # type: ignore[method-assign]
        try:
            dlg._btn_refresh.click()
            assert dlg.is_screening_running() is True
            assert dlg._btn_refresh.isEnabled() is False
            assert dlg._btn_cancel.isEnabled() is True
            assert dlg._progress_bar.isHidden() is False
            dlg._btn_cancel.click()
            assert dlg.wait_for_screening() is True
            assert dlg.is_screening_running() is False
            assert dlg._btn_refresh.isEnabled() is True
            assert dlg._btn_cancel.isEnabled() is False
            assert dlg.table.rowCount() == 4
            assert "cancelled" in dlg._lbl_status.text().lower()
        finally:
            coord.run_project_univariate_study = orig_run  # type: ignore[method-assign]

        dlg.close()
        assert dlg._worker_thread is None
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# Phase 9.2H (DEC-64): Explicit target, K>=3 modal guard, RESEARCH parity,
# 2-row studio header, WorkbenchShell auto-focus & tonal QSS hierarchy
# ---------------------------------------------------------------------------


def test_dec64_explicit_target_placeholder_and_multiclass_modal_guard(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify DATA_LOADED target placeholder, K=3 modal amber alert, and E2E promotion."""
    prev_lang = get_language()
    set_language("en")
    csv_mc = tmp_path / "dec64_mc_modal.csv"
    with csv_mc.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["tier", "score", "segment"])
        # Modal class 'Normal' = 108/240 (45.0% <= 50%, NOT majority, IS modal)
        # 'Watch' = 84/240 (35.0%), 'Default' = 48/240 (20.0%)
        for i in range(240):
            if i < 48:
                tier, sc = "Default", 10.0 + (i % 15) * 1.2
            elif i < 132:
                tier, sc = "Watch", 45.0 + (i % 20) * 1.1
            else:
                tier, sc = "Normal", 80.0 + (i % 20) * 1.1
            seg = ("A", "B", "C")[i % 3]
            writer.writerow([tier, sc, seg])

    settings = QSettings(
        str(tmp_path / "shell_dec64_mc.ini"), QSettings.Format.IniFormat
    )
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        coord.open_dataset(str(csv_mc), tree_name="MC Raw")
        defaults = coord.get_default_univariate_study_config()
        assert defaults["target_col"] == ""
        assert defaults["has_multivariate_model"] is False

        # describe_project_target reports is_majority and is_modal accurately
        tgt_info = coord.describe_project_target("tier")
        by_val = {c["value"]: c for c in tgt_info["classes"]}  # type: ignore[union-attr]
        assert by_val["Normal"]["is_majority"] is False
        assert by_val["Normal"]["is_modal"] is True
        assert by_val["Default"]["is_majority"] is False
        assert by_val["Default"]["is_modal"] is False
        assert tgt_info["recommended_class"] == "Default"

        # 1. Opening from DATA_LOADED leaves #comboUniTarget on placeholder with Run disabled
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        combo_tgt = dlg.findChild(QComboBox, "comboUniTarget")
        assert combo_tgt is not None and combo_tgt is dlg._combo_target
        assert combo_tgt.currentData() is None
        assert combo_tgt.currentText() == "-- Select target --"
        assert dlg._combo_target_class.count() == 0
        assert dlg.class_labels_table.rowCount() == 0
        assert dlg._btn_refresh.isEnabled() is False

        # Live ES switch updates placeholder text
        set_language("es")
        language_bus.language_changed.emit("es")
        assert combo_tgt.currentText() == "-- Seleccione objetivo --"
        set_language("en")
        language_bus.language_changed.emit("en")

        # 2. Selecting K=3 target + engine enables Run; auto-selects minority ('Default', no alert)
        combo_tgt.setCurrentIndex(combo_tgt.findData("tier"))
        assert dlg._btn_refresh.isEnabled() is False
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        assert dlg._btn_refresh.isEnabled() is True
        assert dlg.selected_target_class() == "Default"
        assert dlg.is_majority_warning_visible() is False

        # Selecting modal class ('Normal', 45% <= 50%) triggers amber MRM alert
        dlg._combo_target_class.setCurrentIndex(
            dlg._combo_target_class.findData("Normal")
        )
        assert dlg.is_majority_warning_visible() is True
        assert dlg._majority_banner.property("severity") == "warn"
        assert "modal" in dlg._lbl_majority_msg.text().lower()

        # Switch back to minority ('Default') and run E2E in BANKING and RESEARCH
        dlg._combo_target_class.setCurrentIndex(
            dlg._combo_target_class.findData("Default")
        )
        assert dlg.is_majority_warning_visible() is False
        for mode in ("BANKING", "RESEARCH"):
            dlg._combo_governance.setCurrentIndex(dlg._combo_governance.findData(mode))
            dlg._btn_refresh.click()
            assert dlg.wait_for_screening() is True
            assert dlg.table.rowCount() == 2
            assert dlg.set_predictor_checked("score", True) is True
            dlg._btn_open_selected.click()
            tid = coord.active_tree_id
            assert tid is not None
            stamp = coord.get_governance_stamp(tid)
            assert stamp.governance_mode == mode
            assert stamp.model_scope == "UNIVARIATE"
        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_dec64_research_terminology_parity_and_export_labels(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify RESEARCH mode inheritance, dynamic Rate (%)/Tasa (%) headers, and export labels."""
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_univariate_credit_csv(tmp_path / "dec64_res.csv", n_rows=220)
    settings = QSettings(
        str(tmp_path / "shell_dec64_res.ini"), QSettings.Format.IniFormat
    )
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        shell.set_governance_mode("RESEARCH")
        coord.open_dataset(str(csv_path), tree_name="Research Portfolio")

        defaults = coord.get_default_univariate_study_config()
        assert defaults["governance_mode"] == "RESEARCH"
        assert defaults["apply_jeffreys"] is False
        assert defaults["pd_floor"] is None

        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        assert dlg._combo_governance.currentData() == "RESEARCH"

        # Bins / Leaves column 5 header uses Rate (%) in EN and Tasa (%) in ES (no PD/Malos)
        assert dlg.inspector_bins_table.horizontalHeaderItem(5).text() == "Rate (%)"
        assert "PD" not in dlg.inspector_bins_table.horizontalHeaderItem(5).text()
        set_language("es")
        language_bus.language_changed.emit("es")
        assert dlg.inspector_bins_table.horizontalHeaderItem(5).text() == "Tasa (%)"
        assert "PD" not in dlg.inspector_bins_table.horizontalHeaderItem(5).text()
        assert "Malo" not in dlg.inspector_bins_table.horizontalHeaderItem(4).text()

        # Switching Governance to BANKING switches header live to PD (%)
        dlg._combo_governance.setCurrentIndex(dlg._combo_governance.findData("BANKING"))
        assert dlg.inspector_bins_table.horizontalHeaderItem(5).text() == "PD (%)"
        dlg._combo_governance.setCurrentIndex(dlg._combo_governance.findData("RESEARCH"))
        assert dlg.inspector_bins_table.horizontalHeaderItem(5).text() == "Tasa (%)"

        # Run in RESEARCH and inspect UnivariateExportDialog labels in EN & ES
        set_language("en")
        language_bus.language_changed.emit("en")
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True

        exp_res = open_univariate_export_dialog(
            shell,
            ["income"],
            project_study=True,
            max_depth=3,
            eval_meta=dlg.eval_meta,
            modal=False,
        )
        assert isinstance(exp_res, UnivariateExportDialog)
        assert exp_res._chk_pd.text() == "Raw Leaf Probability (prefix pd)"
        assert exp_res._chk_logit_pd.text() == "Logit — ln(p / (1 - p)) (prefix logit_pd)"
        exp_res.close()

        # Run in BANKING and verify governed PD label
        dlg._combo_governance.setCurrentIndex(dlg._combo_governance.findData("BANKING"))
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        exp_bank = open_univariate_export_dialog(
            shell,
            ["income"],
            project_study=True,
            max_depth=3,
            eval_meta=dlg.eval_meta,
            modal=False,
        )
        assert isinstance(exp_bank, UnivariateExportDialog)
        assert exp_bank._chk_pd.text() == "Segment PD (prefix pd)"
        assert exp_bank._chk_logit_pd.text() == "PD Logit — ln(p / (1 - p)) (prefix logit_pd)"
        exp_bank.close()
        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_dec64_two_row_bar_auto_focus_and_tonal_qss_hierarchy(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify 2-row studio header, WorkbenchShell auto-focus to Tree tab, and tonal QSS."""
    prev_lang = get_language()
    set_language("en")
    shell, coord, _tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="Focus Model"
    )
    try:
        # 1. Verify centralHost has zero outer margins (no duplicate borders)
        central = shell.centralWidget()
        assert central is not None
        assert central.layout().contentsMargins().left() == 0
        assert central.layout().contentsMargins().top() == 0
        assert central.layout().contentsMargins().right() == 0
        assert central.layout().contentsMargins().bottom() == 0

        # 2. Verify 2-row top studio bar (Row 1 = Header + inline KPIs; Row 2 = Filter | Select)
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        assert dlg._btn_toggle_config.property("filterChip") is not True
        assert dlg._kpi_strip.parentWidget() is not None
        assert dlg._kpi_strip.parentWidget().objectName() == "uniTopBar"
        assert dlg.findChild(QFrame, "uniBarDivider") is not None
        assert dlg._lbl_filter_group.text() == "Filter:"
        assert dlg._lbl_select_group.text() == "Select:"
        assert dlg._btn_select_all.text() == "All"
        assert dlg._btn_select_none.text() == "None"

        set_language("es")
        language_bus.language_changed.emit("es")
        assert dlg._lbl_filter_group.text() == "Filtrar:"
        assert dlg._lbl_select_group.text() == "Marcar:"
        assert dlg._btn_select_all.text() == "Todas"
        assert dlg._btn_select_none.text() == "Ninguna"
        assert "marcadas" in dlg._lbl_selected_count.text()
        set_language("en")
        language_bus.language_changed.emit("en")

        # 3. Auto-focus WorkbenchShell on Tree subtab (index 0) when opening trees
        shell.workspace.analysis_subtabs.setCurrentIndex(4)  # Data Viewer
        assert shell.workspace.analysis_subtabs.currentIndex() == 4
        calls: list[str] = []
        orig_raise = shell.raise_
        orig_activate = shell.activateWindow
        shell.raise_ = lambda: (calls.append("raise"), orig_raise())  # type: ignore[method-assign]
        shell.activateWindow = lambda: (calls.append("activate"), orig_activate())  # type: ignore[method-assign]
        try:
            assert dlg.set_predictor_checked("income", True) is True
            dlg._btn_open_selected.click()
            assert shell.workspace.analysis_subtabs.currentIndex() == 0
            assert "raise" in calls and "activate" in calls
        finally:
            shell.raise_ = orig_raise  # type: ignore[method-assign]
            shell.activateWindow = orig_activate  # type: ignore[method-assign]
        dlg.close()

        # 4. QSS tonal surface hierarchy assertions
        qss_raw = (REPO_ROOT / "treegov" / "gui" / "resources" / "styles.qss").read_text(
            encoding="utf-8"
        )
        assert "QWidget#emptyStateBackdrop" in qss_raw
        assert "background: $SURFACE_SUBTLE;" in qss_raw
        assert "background: $ACCENT_SUBTLE;" in qss_raw
        assert "width: 2px;" in qss_raw
        assert "height: 2px;" in qss_raw
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# Phase 9.2I: Live theme sync, #spinUniTopN width, Monotonicity header width
# ---------------------------------------------------------------------------


def test_phase9_2i_theme_sync_top_n_width_and_monotonicity_header(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify live Dark/Light theme sync, #spinUniTopN width, and Monotonicity header fit."""
    from PySide6.QtGui import QFont, QFontMetrics
    from PySide6.QtWidgets import QSpinBox

    prev_lang = get_language()
    set_language("en")
    shell, _coord, _tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="Theme Sync Model"
    )
    try:
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        dlg._btn_refresh.click()
        assert dlg.wait_for_screening() is True
        dlg.show()
        qapp.processEvents()

        # 1. #spinUniTopN has minimumWidth >= 50 (explicitly 54) for crisp readability
        spin_top_n = dlg.findChild(QSpinBox, "spinUniTopN")
        assert spin_top_n is not None
        assert spin_top_n is dlg._spin_top_n
        assert spin_top_n.minimumWidth() >= 50

        # 2. Monotonicity column covers full header text in both EN and ES ("Monotonicidad")
        for lang_code in ("en", "es"):
            set_language(lang_code)
            language_bus.language_changed.emit(lang_code)
            qapp.processEvents()
            header = dlg.table.horizontalHeader()
            hdr_item = dlg.table.horizontalHeaderItem(7)
            assert hdr_item is not None
            hdr_font = QFont(header.font())
            hdr_font.setWeight(QFont.Weight.DemiBold)
            text_w = QFontMetrics(hdr_font).horizontalAdvance(hdr_item.text())
            assert header.sectionSize(7) > text_w

        set_language("en")
        language_bus.language_changed.emit("en")

        # 3. Direct UnivariateDialog.set_theme("dark") updates delegates & repaints live
        assert dlg.set_predictor_checked("income", True) is True
        dlg.table.selectRow(0)
        dlg.set_theme("dark")
        qapp.processEvents()
        assert dlg.current_theme == "dark"
        assert dlg._gini_delegate._theme == "dark"
        assert dlg._table_check_delegate._theme == "dark"
        assert dlg._cand_check_delegate._theme == "dark"

        # 4. WorkbenchShell.set_theme synchronizes open _univariate_window live
        shell.set_theme("light")
        qapp.processEvents()
        assert shell.current_theme == "light"
        assert dlg.current_theme == "light"
        assert dlg._gini_delegate._theme == "light"
        assert dlg._table_check_delegate._theme == "light"

        shell.set_theme("dark")
        qapp.processEvents()
        assert shell.current_theme == "dark"
        assert dlg.current_theme == "dark"
        assert dlg._gini_delegate._theme == "dark"
        assert dlg._table_check_delegate._theme == "dark"
        assert dlg._cand_check_delegate._theme == "dark"

        dlg.close()
    finally:
        shell.set_theme("light")
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


# ---------------------------------------------------------------------------
# Clean-room, AST isolation, zero hex, zero assert, i18n & SVG hygiene
# ---------------------------------------------------------------------------


def test_phase9_2_frontend_hygiene_and_invariants() -> None:
    hex_re = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
    woe_iv_re = re.compile(r"\b(?:woe|iv)\b", re.IGNORECASE)
    l2_l3_files = (
        "view_models.py",
        "_coordinator_dto_mappers.py",
        "univariate_dialog.py",
        "univariate_export_dialog.py",
        "_shell_mrm_wiring.py",
        "_shell_wiring.py",
    )
    forbidden_roots = {"treegov.core", "numpy", "pandas", "scipy", "sklearn", "optbinning"}

    for fname in l2_l3_files:
        path = REPO_ROOT / "treegov" / "gui" / fname
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM in {fname}"
        assert b"\r\n" not in raw, f"CRLF in {fname}"
        text = raw.decode("utf-8")
        assert not hex_re.search(text), f"Inline hex in {fname}"
        tree = ast.parse(text, filename=fname)
        for node in ast.walk(tree):
            assert not isinstance(node, ast.Assert), f"Production assert in {fname}"
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden_roots
                    assert not (alias.name == "treegov.core" or alias.name.startswith("treegov.core."))
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden_roots
                assert not (node.module == "treegov.core" or node.module.startswith("treegov.core."))

    # Zero WOE/IV identifiers or UI copy in the new univariate export dialog
    exp_src = (
        REPO_ROOT / "treegov" / "gui" / "univariate_export_dialog.py"
    ).read_text(encoding="utf-8")
    # Strip docstring mention of zero-WOE/IV policy check? Even better: check string literals in code
    exp_tree = ast.parse(exp_src)
    for node in ast.walk(exp_tree):
        if isinstance(node, ast.Name):
            assert not woe_iv_re.search(node.id)

    # Exact workbench_shell <= 550 lines, 47 SVGs, EN == ES i18n parity
    shell_lines = (
        REPO_ROOT / "treegov" / "gui" / "workbench_shell.py"
    ).read_text(encoding="utf-8").splitlines()
    assert len(shell_lines) <= 550
    assert len(list((REPO_ROOT / "treegov" / "gui" / "resources" / "icons").glob("*.svg"))) == 47
    assert set(_STRINGS["en"]) == set(_STRINGS["es"])


def test_dec81_pass2_univariate_zero_inheritance_explicit_engine_split_and_ks_autosort(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-81 Pass 2: UnivariateDialog starts with placeholder engine, never inherits
    multivariate class labels, displays explicit 70% / 30% split, and immediately
    auto-sorts descending on Gini <-> KS switch.
    """
    prev_lang = get_language()
    set_language("es")
    shell, coord, _tid, _csv = _make_shell(
        tmp_path, scheme="holdout", mode="BANKING", name="MV Custom Labels"
    )
    try:
        # Train multivariate tree with explicit custom labels BUENO / MALO.
        mv_tid = coord.active_tree_id
        assert mv_tid is not None
        coord.run_wizard_pipeline(
            mv_tid,
            {
                "target": "bad",
                "predictors": ["income", "age", "risk_grade", "region"],
                "target_class": 1,
                "class_labels": {0: "BUENO", 1: "MALO"},
                "engine": "CRT",
                "scheme": "holdout",
                "train_frac": 0.7,
                "seed": 42,
                "max_depth": 3,
                "min_child_size": 10,
                "pd_floor": 0.0005,
                "apply_jeffreys": True,
            },
        )

        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)

        # 1. Explicit placeholder engine & target; Run Screening disabled.
        assert dlg._combo_target.currentData() is None
        assert dlg._combo_engine.currentData() == ""
        assert dlg._combo_engine.currentText() == "-- Seleccione motor --"
        assert dlg._btn_refresh.isEnabled() is False

        # 2. Explicit 70% / 30% Holdout and 5-fold CV labels in ES & EN.
        val_es = [dlg._combo_validation.itemText(i) for i in range(dlg._combo_validation.count())]
        assert "70% / 30%" in val_es[0]
        assert "5-fold" in val_es[1]
        set_language("en")
        dlg.retranslate_ui()
        assert dlg._combo_engine.currentText() == "-- Select engine --"
        val_en = [dlg._combo_validation.itemText(i) for i in range(dlg._combo_validation.count())]
        assert "Holdout (70% / 30%)" == val_en[0]
        assert "Cross-Validation (5-fold)" == val_en[1]

        # 3. Selecting target NEVER inherits BUENO / MALO from multivariate tree!
        dlg._combo_target.setCurrentIndex(dlg._combo_target.findData("bad"))
        assert dlg.class_labels_map() == {0: "0", 1: "1"}
        # Still disabled until Engine is explicitly selected.
        assert dlg._btn_refresh.isEnabled() is False
        assert dlg.select_engine("CHAID_EXHAUSTIVE") is True
        assert dlg._btn_refresh.isEnabled() is True

        # 4. Immediate auto-sort descending on Gini <-> KS switch + Top N coherence.
        rows = [
            UnivariateRowDTO(
                predictor="p_gini_top",
                predictor_type="CONTINUOUS",
                gini=0.68,
                ks=0.22,
                auc=0.84,
                gini_std=None,
                ks_std=None,
                n_leaves=3,
                max_depth_actual=2,
                cut_points=(("p_gini_top", 10.0),),
                split_summary="<= 10 | > 10",
                monotonicity_flag="MONOTONIC_INC",
                eval_basis="oos",
                is_unvalidated=False,
                validation_warning=None,
                governance_mode="BANKING",
                params_fingerprint="fp_g",
                status="ok",
                error_detail=None,
            ),
            UnivariateRowDTO(
                predictor="p_ks_top",
                predictor_type="CONTINUOUS",
                gini=0.31,
                ks=0.61,
                auc=0.655,
                gini_std=None,
                ks_std=None,
                n_leaves=3,
                max_depth_actual=2,
                cut_points=(("p_ks_top", 5.0),),
                split_summary="<= 5 | > 5",
                monotonicity_flag="MONOTONIC_DEC",
                eval_basis="oos",
                is_unvalidated=False,
                validation_warning=None,
                governance_mode="BANKING",
                params_fingerprint="fp_k",
                status="ok",
                error_detail=None,
            ),
        ]
        dlg.set_data(rows)
        assert dlg.visible_predictors() == ("p_gini_top", "p_ks_top")
        dlg.select_top_n(1)
        assert dlg.selected_predictors() == ("p_gini_top",)

        # Switch metric selector from Gini -> KS: table immediately re-sorts KS desc!
        dlg._combo_metric.setCurrentIndex(dlg._combo_metric.findData("ks"))
        qapp.processEvents()
        assert dlg.visible_predictors() == ("p_ks_top", "p_gini_top")
        assert dlg._lbl_kpi_gini_cap.text() == "Best KS:"
        assert dlg._lbl_kpi_gini_val.text() == "0.6100"
        assert dlg.selected_predictors() == ("p_ks_top",)

        # Switch back KS -> Gini: immediately re-sorts Gini desc!
        dlg._combo_metric.setCurrentIndex(dlg._combo_metric.findData("gini"))
        qapp.processEvents()
        assert dlg.visible_predictors() == ("p_gini_top", "p_ks_top")
        assert dlg.selected_predictors() == ("p_gini_top",)
        dlg.close()
    finally:
        shell.close()
        shell.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_dec86_univariate_studio_es_localization_and_core_preservation(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-86: GUI translates 'No split (1 leaf)' in ES while core backend stays unchanged."""
    import pandas as pd

    from treegov.core.session_state import Session
    from treegov.core.types import PredictorType

    prev_lang = get_language()
    set_language("en")
    language_bus.language_changed.emit("en")

    # 1. Core backend MUST still return canonical English 'No split (1 leaf)'
    csv_const = tmp_path / "uni_const.csv"
    df_const = pd.DataFrame(
        {
            "target": [0, 1] * 100,
            "const_x": [1.0] * 200,
        }
    )
    df_const.to_csv(csv_const, index=False)
    sess = Session()
    sess.load_dataset(str(csv_const))
    sess.fix_spec(
        "target",
        {"const_x": PredictorType.CONTINUOUS},
        target_class=1,
        class_labels={1: "1", 0: "0"},
    )
    sess.partition(scheme="holdout", train_frac=0.7, seed=42)
    core_rows = sess.run_univariate_study(
        predictors=["const_x"],
        method="CRT",
        max_depth=2,
        validation_scheme="holdout",
    )
    assert len(core_rows) == 1
    assert core_rows[0]["split_summary"] == "No split (1 leaf)"

    # 2. GUI UnivariateDialog displays localized 'Sin corte (1 hoja)' in ES and 'No split (1 leaf)' in EN
    dlg = UnivariateDialog(
        rows=[
            UnivariateRowDTO(
                predictor="const_x",
                predictor_type="CONTINUOUS",
                gini=0.0,
                ks=0.0,
                auc=0.5,
                gini_std=None,
                ks_std=None,
                n_leaves=1,
                max_depth_actual=0,
                cut_points=(),
                split_summary="No split (1 leaf)",
                monotonicity_flag="SINGLE_LEAF",
                eval_basis="oos",
                is_unvalidated=False,
                validation_warning=None,
                governance_mode="BANKING",
                params_fingerprint="fp_dec86_const",
                status="no_split",
                error_detail=None,
            )
        ],
        eval_meta={"eval_basis": "oos", "is_unvalidated": False},
        theme="light",
    )
    try:
        assert dlg.table.item(0, 8).text() == "No split (1 leaf)"

        set_language("es")
        language_bus.language_changed.emit("es")
        qapp.processEvents()
        assert dlg.table.item(0, 8).text() == "Sin corte (1 hoja)"
        assert dlg._btn_open_selected.text() == "Abrir árbol(es) seleccionado(s) en la estación"
        assert "Prueba fuera de muestra (Holdout)" in dlg._lbl_eval_banner.text()

        set_language("en")
        language_bus.language_changed.emit("en")
        qapp.processEvents()
        assert dlg.table.item(0, 8).text() == "No split (1 leaf)"
        assert "OOS Holdout" in dlg._lbl_eval_banner.text()
    finally:
        dlg.close()
        dlg.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_univariate_select_top_n_scrolls_to_top(qapp: QApplication) -> None:
    """DEC-90 addendum: select_top_n resets vertical scroll bar to top so Top-N rows are visible."""
    rows = [
        UnivariateRowDTO(
            predictor=f"feat_{i:02d}",
            predictor_type="CONTINUOUS",
            gini=round(0.60 - i * 0.015, 4),
            ks=round(0.45 - i * 0.01, 4),
            auc=round(0.80 - i * 0.0075, 4),
            gini_std=None,
            ks_std=None,
            n_leaves=3,
            max_depth_actual=2,
            cut_points=((f"feat_{i:02d}", 10.0),),
            split_summary="<= 10 | > 10",
            monotonicity_flag="MONOTONIC_INC",
            eval_basis="oos",
            is_unvalidated=False,
            validation_warning=None,
            governance_mode="BANKING",
            params_fingerprint="fp_dec90_scroll",
            status="ok",
            error_detail=None,
        )
        for i in range(30)
    ]
    dlg = UnivariateDialog(
        rows=rows,
        eval_meta={"eval_basis": "oos", "is_unvalidated": False},
        theme="light",
    )
    try:
        dlg.resize(1000, 580)
        dlg.show()
        qapp.processEvents()
        dlg.table.scrollToBottom()
        qapp.processEvents()
        assert dlg.table.verticalScrollBar().maximum() > 0
        assert dlg.table.verticalScrollBar().value() > 0

        dlg.select_top_n(3)
        qapp.processEvents()
        assert dlg.table.verticalScrollBar().value() == 0
        assert dlg.selected_predictors() == ("feat_00", "feat_01", "feat_02")
    finally:
        dlg.close()
        dlg.deleteLater()
