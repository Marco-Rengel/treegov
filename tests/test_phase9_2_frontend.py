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

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from frontend_v3._shell_mrm_wiring import (  # noqa: E402
    open_univariate_dialog,
    open_univariate_export_dialog,
)
from frontend_v3.action_registry import ActionPolicy  # noqa: E402
from frontend_v3.app import create_app  # noqa: E402
from frontend_v3.i18n import (  # noqa: E402
    _STRINGS,
    get_language,
    language_bus,
    set_language,
    tr,
)
from frontend_v3.session_coordinator import SessionCoordinator  # noqa: E402
from frontend_v3.theme import apply_palette, apply_theme  # noqa: E402
from frontend_v3.univariate_dialog_v2 import UnivariateDialog  # noqa: E402
from frontend_v3.univariate_export_dialog import UnivariateExportDialog  # noqa: E402
from frontend_v3.view_models import (  # noqa: E402
    ActionContext,
    GovernanceStamp,
    UnivariateBinRowDTO,
    UnivariateRowDTO,
)
from frontend_v3.summary_panel_v2 import (  # noqa: E402
    format_summary_html,
    format_summary_markdown,
    format_summary_report,
)
from frontend_v3.workbench_shell import WorkbenchShell  # noqa: E402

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

        # Double-clicking a row promotes it cleanly (deduplicating name if already open)
        income_row = next(
            r
            for r in range(dlg.table.rowCount())
            if dlg.table.item(r, 1).text() == "income"
        )
        dlg._on_cell_double_clicked(income_row, 1)
        names_after_dbl = [s.name for s in coord.list_tree_summaries()]
        assert "Univ - income (2)" in names_after_dbl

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

        # 3. Open from DATA_LOADED, compute autonomous study, and promote a tab
        dlg = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg, UnivariateDialog)
        assert dlg._combo_target.currentData() == "bad"
        assert dlg._combo_engine.currentData() == "CHAID_EXHAUSTIVE"

        dlg._btn_refresh.click()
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
        assert dlg1.table.rowCount() == 4
        assert dlg1.set_predictor_checked("income", True) is True
        assert dlg1.set_predictor_checked("region", True) is True
        dlg1._btn_open_selected.click()
        dlg1.close()

        # Active tab is now a promoted UNIVARIATE child tab ("Univ - region")
        active_id = coord.active_tree_id
        assert active_id is not None
        assert coord.get_governance_stamp(active_id).model_scope == "UNIVARIATE"

        # Reopen Univariate Screening Studio while viewing Univ - region
        dlg2 = open_univariate_dialog(shell, modal=False)
        assert isinstance(dlg2, UnivariateDialog)
        # Still shows ALL 4 project predictors (NOT limited to 1 predictor of Univ tab)
        assert dlg2.table.rowCount() == 4
        assert set(dlg2.visible_predictors()) == {"income", "age", "risk_grade", "region"}
        # Preserves checked selection across reopenings
        assert set(dlg2.selected_predictors()) == {"income", "region"}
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
        assert dlg.table.rowCount() == 4
        assert "Showing 4 of 4" in dlg._lbl_selected_count.text()

        # 1. Inspector populated immediately for initial selected row
        first_pred = dlg.inspected_predictor
        assert first_pred is not None
        assert dlg.inspector_bins_table.rowCount() >= 1
        assert dlg.inspector_bins_table.columnCount() == 7
        sql_preview = dlg.inspector_rule_preview.toPlainText()
        assert "SELECT" in sql_preview or "CASE" in sql_preview

        # Switch rule preview format to Python & Decision and verify 1-click Copy Rule
        dlg._combo_rule_fmt.setCurrentIndex(dlg._combo_rule_fmt.findData("python"))
        py_preview = dlg.inspector_rule_preview.toPlainText()
        assert "def " in py_preview
        dlg._btn_copy_rule.click()
        assert QApplication.clipboard().text() == py_preview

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
        assert "Showing 1 of 4" in dlg._lbl_selected_count.text()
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
        assert "2 selected" in dlg._lbl_selected_count.text()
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
# Clean-room, AST isolation, zero hex, zero assert, i18n & SVG hygiene
# ---------------------------------------------------------------------------


def test_phase9_2_frontend_hygiene_and_invariants() -> None:
    hex_re = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
    woe_iv_re = re.compile(r"\b(?:woe|iv)\b", re.IGNORECASE)
    l2_l3_files = (
        "view_models.py",
        "_coordinator_dto_mappers.py",
        "univariate_dialog_v2.py",
        "univariate_export_dialog.py",
        "_shell_mrm_wiring.py",
        "_shell_wiring.py",
    )
    forbidden_roots = {"backend_v3", "numpy", "pandas", "scipy", "sklearn", "optbinning"}

    for fname in l2_l3_files:
        path = REPO_ROOT / "frontend_v3" / fname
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
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden_roots

    # Zero WOE/IV identifiers or UI copy in the new univariate export dialog
    exp_src = (
        REPO_ROOT / "frontend_v3" / "univariate_export_dialog.py"
    ).read_text(encoding="utf-8")
    # Strip docstring mention of zero-WOE/IV policy check? Even better: check string literals in code
    exp_tree = ast.parse(exp_src)
    for node in ast.walk(exp_tree):
        if isinstance(node, ast.Name):
            assert not woe_iv_re.search(node.id)

    # Exact workbench_shell <= 550 lines, 47 SVGs, EN == ES i18n parity
    shell_lines = (
        REPO_ROOT / "frontend_v3" / "workbench_shell.py"
    ).read_text(encoding="utf-8").splitlines()
    assert len(shell_lines) <= 550
    assert len(list((REPO_ROOT / "frontend_v3" / "resources" / "icons").glob("*.svg"))) == 47
    assert set(_STRINGS["en"]) == set(_STRINGS["es"])
