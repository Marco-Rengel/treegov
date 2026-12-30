"""Layer L2 Massive Univariate Feature Export dialog (DEC-58).

Architectural contract (docs/9.0 §4.3, DEC-08, DEC-10, DEC-35, DEC-58):
- Pure Layer L2 modal QDialog: zero treegov.core, numpy, pandas, or scipy imports.
- Consumes ``SessionCoordinator.export_univariate_features()`` (and optional
  unified ANSI SQL script generation) without leaking full local paths in
  executive summary reports (MAY-03).
- Displays tri-state governance banners (including the mandatory Prudential
  vs. PIT separation notice in BANKING mode) and an amber warning under
  ``scheme="none"`` (UNVALIDATED — In-Sample).
- Exports ``pd_<var>``, ``node_<var>``, ``bin_<var>``, and optional safe
  ``logit_pd_<var>`` with boundary extreme handling.
- Contextually disables ``Testing`` (when ``scheme != "holdout"``) and ``OOT``
  (when no OOT cohort is loaded) with clear localized tooltips.
- Zero inline hex colors, zero hardcoded light icons, zero production asserts,
  and idempotent ``language_bus`` detachment on close/done (MAY-04).
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.clipboard_utils import (
    copy_table_to_tsv,
    install_table_copy_shortcut,
)
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr, tr_term
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import GovernanceStamp

__all__ = ["UnivariateExportDialog"]

_DEFAULT_THEME: str = available_themes()[0]
_POLICIES: tuple[str, ...] = ("exclude", "majority", "error")
_FORMATS: tuple[tuple[str, str], ...] = (
    ("csv", "uni_exp_fmt_csv"),
    ("parquet", "uni_exp_fmt_parquet"),
)
_MAX_PRED_PREVIEW = 8


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after updating dynamic properties."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _same_path(first: str, second: str) -> bool:
    """Return True if two non-empty paths resolve to the same file."""
    if not first.strip() or not second.strip():
        return False
    try:
        return Path(first).resolve() == Path(second).resolve()
    except OSError:
        return os.path.normcase(os.path.normpath(first)) == os.path.normcase(
            os.path.normpath(second)
        )


class UnivariateExportDialog(QDialog):
    """Modal Layer L2 dialog for DEC-58 univariate feature & ANSI SQL export."""

    export_completed = Signal(object)

    def __init__(
        self,
        coordinator: Any,
        *,
        predictors: Sequence[str],
        tree_id: str | None = None,
        project_study: bool = False,
        max_depth: int | None = None,
        stamp: GovernanceStamp | None = None,
        eval_meta: Mapping[str, object] | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._tree_id = tree_id
        self._project_study = bool(project_study)
        self._max_depth = max_depth
        self._predictors: tuple[str, ...] = tuple(
            dict.fromkeys(str(p) for p in predictors if str(p).strip())
        )
        self._stamp = self._resolve_stamp(stamp)
        self._context_meta = self._resolve_context_meta(eval_meta)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._last_result: dict[str, object] | None = None
        self._bus_connected = False

        self.setObjectName("univariateExportDialog")
        self.setModal(True)
        self.setMinimumSize(680, 540)
        self.resize(740, 620)

        self._build_ui()
        self._apply_context_availability()
        self._refresh_icons()
        self.retranslate_ui()
        self._sync_controls()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _resolve_stamp(self, stamp: GovernanceStamp | None) -> GovernanceStamp:
        if stamp is not None:
            return stamp
        if (
            self._project_study
            and self._coordinator is not None
            and hasattr(self._coordinator, "get_project_univariate_stamp")
        ):
            try:
                return self._coordinator.get_project_univariate_stamp()
            except (KeyError, ValueError, RuntimeError):
                pass
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_governance_stamp"
        ):
            try:
                return self._coordinator.get_governance_stamp(self._tree_id)
            except (KeyError, ValueError, RuntimeError):
                pass
        return GovernanceStamp.from_summary_fields(
            governance_mode="RESEARCH",
            params_fingerprint="",
            apply_jeffreys=False,
            pd_floor=None,
        )

    def _resolve_context_meta(
        self, eval_meta: Mapping[str, object] | None
    ) -> dict[str, object]:
        meta: dict[str, object] = dict(eval_meta) if eval_meta else {}
        resolved = bool(eval_meta)
        if (
            not self._project_study
            and self._coordinator is not None
            and hasattr(self._coordinator, "build_action_context")
        ):
            try:
                ctx = self._coordinator.build_action_context(self._tree_id)
                meta.setdefault("validation_scheme", ctx.validation_scheme)
                meta.setdefault("has_oos", bool(ctx.has_oos))
                meta.setdefault("has_oot", bool(ctx.has_oot))
                meta.setdefault("is_binary", ctx.target_type != "multiclass")
                resolved = True
            except (KeyError, ValueError, RuntimeError):
                pass
        if not resolved:
            meta["validation_scheme"] = "none"
            meta["has_oos"] = False
            meta["has_oot"] = False
            meta["is_binary"] = False
            meta["is_unvalidated"] = True
            meta["context_missing"] = True
            return meta
        scheme = str(meta.get("validation_scheme") or "holdout").strip().lower()
        meta["validation_scheme"] = scheme
        meta["has_oos"] = bool(meta.get("has_oos", scheme == "holdout"))
        meta["has_oot"] = bool(meta.get("has_oot", False))
        meta["is_binary"] = bool(meta.get("is_binary", True))
        meta["is_unvalidated"] = bool(
            meta.get("is_unvalidated", scheme == "none")
        )
        meta["context_missing"] = False
        return meta

    @property
    def predictors(self) -> tuple[str, ...]:
        """Return the tuple of selected predictors targeted for export."""
        return self._predictors

    @property
    def last_result(self) -> dict[str, object] | None:
        """Return the last backend summary dict produced by execution."""
        return None if self._last_result is None else dict(self._last_result)

    @property
    def summary_table(self) -> QTableWidget:
        """Return the executive summary QTableWidget."""
        return self._summary_table

    def selected_row_scope(self) -> str:
        """Return the canonical backend row_scope code ('train'|'oos'|'oot'|'all')."""
        if self._rb_scope_train.isChecked():
            return "train"
        if self._rb_scope_test.isChecked():
            return "oos"
        if self._rb_scope_oot.isChecked():
            return "oot"
        return "all"

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # 1. Governance / Regulatory Notice Banner
        self._gov_banner = QFrame(self)
        self._gov_banner.setObjectName("uniExportGovBanner")
        gov_lay = QHBoxLayout(self._gov_banner)
        gov_lay.setContentsMargins(8, 6, 8, 6)
        gov_lay.setSpacing(8)
        self._lbl_gov_pill = QLabel(self._gov_banner)
        self._lbl_gov_pill.setObjectName("uniExportGovPill")
        self._lbl_gov_msg = QLabel(self._gov_banner)
        self._lbl_gov_msg.setObjectName("uniExportGovMsg")
        self._lbl_gov_msg.setTextFormat(Qt.TextFormat.PlainText)
        self._lbl_gov_msg.setWordWrap(True)
        gov_lay.addWidget(self._lbl_gov_pill, 0)
        gov_lay.addWidget(self._lbl_gov_msg, 1)
        layout.addWidget(self._gov_banner)

        # 1b. Optional amber unvalidated banner when scheme == "none"
        self._unval_banner = QFrame(self)
        self._unval_banner.setObjectName("uniExportUnvalidatedBanner")
        self._unval_banner.setProperty("severity", "warn")
        unval_lay = QHBoxLayout(self._unval_banner)
        unval_lay.setContentsMargins(8, 5, 8, 5)
        unval_lay.setSpacing(6)
        self._lbl_unval_icon = QLabel(self._unval_banner)
        self._lbl_unval_icon.setFixedSize(16, 16)
        self._lbl_unval_msg = QLabel(self._unval_banner)
        self._lbl_unval_msg.setWordWrap(True)
        unval_lay.addWidget(self._lbl_unval_icon, 0)
        unval_lay.addWidget(self._lbl_unval_msg, 1)
        self._unval_banner.setVisible(bool(self._context_meta.get("is_unvalidated")))
        layout.addWidget(self._unval_banner)

        # 2. Selected predictors summary
        self._lbl_pred_summary = QLabel(self)
        self._lbl_pred_summary.setObjectName("uniExportPredSummary")
        self._lbl_pred_summary.setWordWrap(True)
        layout.addWidget(self._lbl_pred_summary)

        # 3. Feature Columns Group
        self._grp_columns = QGroupBox(self)
        self._grp_columns.setObjectName("uniExportColumnsGroup")
        cols_grid = QGridLayout(self._grp_columns)
        cols_grid.setContentsMargins(10, 8, 10, 8)
        cols_grid.setHorizontalSpacing(16)
        cols_grid.setVerticalSpacing(6)
        cols_grid.setColumnStretch(0, 1)
        cols_grid.setColumnStretch(1, 1)

        self._chk_pd = QCheckBox(self._grp_columns)
        self._chk_pd.setObjectName("chkUniExpPd")
        self._chk_pd.setChecked(True)

        self._chk_node = QCheckBox(self._grp_columns)
        self._chk_node.setObjectName("chkUniExpNode")
        self._chk_node.setChecked(False)

        self._chk_bin = QCheckBox(self._grp_columns)
        self._chk_bin.setObjectName("chkUniExpBin")
        self._chk_bin.setChecked(False)

        self._chk_logit_pd = QCheckBox(self._grp_columns)
        self._chk_logit_pd.setObjectName("chkUniExpLogitPd")
        self._chk_logit_pd.setChecked(False)

        self._chk_target = QCheckBox(self._grp_columns)
        self._chk_target.setObjectName("chkUniExpTarget")
        self._chk_target.setChecked(True)

        # Extreme-value handling for logit_pd
        logit_row = QHBoxLayout()
        logit_row.setContentsMargins(18, 0, 0, 0)
        logit_row.setSpacing(6)
        self._chk_logit_clip = QCheckBox(self._grp_columns)
        self._chk_logit_clip.setObjectName("chkUniExpLogitClip")
        self._chk_logit_clip.setChecked(False)
        self._spin_logit_eps = QDoubleSpinBox(self._grp_columns)
        self._spin_logit_eps.setObjectName("spinUniExpLogitEps")
        self._spin_logit_eps.setLocale(QLocale.c())
        self._spin_logit_eps.setDecimals(5)
        self._spin_logit_eps.setRange(0.00001, 0.04999)
        self._spin_logit_eps.setSingleStep(0.00010)
        self._spin_logit_eps.setValue(0.00050)
        logit_row.addWidget(self._chk_logit_clip)
        logit_row.addWidget(self._spin_logit_eps)
        logit_row.addStretch(1)

        cols_grid.addWidget(self._chk_pd, 0, 0)
        cols_grid.addWidget(self._chk_node, 0, 1)
        cols_grid.addWidget(self._chk_bin, 1, 0)
        cols_grid.addWidget(self._chk_logit_pd, 1, 1)
        cols_grid.addLayout(logit_row, 2, 0, 1, 2)
        cols_grid.addWidget(self._chk_target, 3, 0, 1, 2)
        layout.addWidget(self._grp_columns)

        # 4. Row Scope Group
        self._grp_scope = QGroupBox(self)
        self._grp_scope.setObjectName("uniExportScopeGroup")
        scope_lay = QVBoxLayout(self._grp_scope)
        scope_lay.setSpacing(4)

        scope_radios = QHBoxLayout()
        scope_radios.setSpacing(12)
        self._scope_group = QButtonGroup(self)

        self._rb_scope_train = QRadioButton(self._grp_scope)
        self._rb_scope_train.setObjectName("rbUniScopeTrain")
        self._rb_scope_test = QRadioButton(self._grp_scope)
        self._rb_scope_test.setObjectName("rbUniScopeTest")
        self._rb_scope_oot = QRadioButton(self._grp_scope)
        self._rb_scope_oot.setObjectName("rbUniScopeOot")
        self._rb_scope_all = QRadioButton(self._grp_scope)
        self._rb_scope_all.setObjectName("rbUniScopeAll")
        self._rb_scope_all.setChecked(True)

        for rb in (
            self._rb_scope_train,
            self._rb_scope_test,
            self._rb_scope_oot,
            self._rb_scope_all,
        ):
            self._scope_group.addButton(rb)
            scope_radios.addWidget(rb)
        scope_radios.addStretch(1)
        scope_lay.addLayout(scope_radios)

        self._chk_include_oot_in_all = QCheckBox(self._grp_scope)
        self._chk_include_oot_in_all.setObjectName("chkUniIncludeOotInAll")
        self._chk_include_oot_in_all.setChecked(False)
        scope_lay.addWidget(self._chk_include_oot_in_all)
        layout.addWidget(self._grp_scope)

        # 5. Output Format, Path, Unseen Policy & Optional ANSI SQL
        form = QFormLayout()
        form.setSpacing(6)
        layout.addLayout(form)

        self._combo_format = QComboBox(self)
        self._combo_format.setObjectName("comboUniExpFormat")
        for code, _key in _FORMATS:
            self._combo_format.addItem("", code)
        self._lbl_format = QLabel(self)
        form.addRow(self._lbl_format, self._combo_format)

        self._edt_output_path = QLineEdit(self)
        self._edt_output_path.setObjectName("edtUniExpOutputPath")
        self._btn_browse_output = QPushButton(self)
        self._btn_browse_output.setObjectName("btnUniExpBrowseOutput")
        self._btn_browse_output.clicked.connect(self._browse_output)
        out_row = QHBoxLayout()
        out_row.setContentsMargins(0, 0, 0, 0)
        out_row.addWidget(self._edt_output_path, 1)
        out_row.addWidget(self._btn_browse_output)
        out_box = QWidget(self)
        out_box.setLayout(out_row)
        self._lbl_output_path = QLabel(self)
        form.addRow(self._lbl_output_path, out_box)

        self._combo_policy = QComboBox(self)
        self._combo_policy.setObjectName("comboUniExpUnseenPolicy")
        for policy in _POLICIES:
            self._combo_policy.addItem("", policy)
        self._lbl_policy = QLabel(self)
        form.addRow(self._lbl_policy, self._combo_policy)

        self._chk_sql = QCheckBox(self)
        self._chk_sql.setObjectName("chkUniExpSql")
        self._chk_sql.setChecked(False)
        form.addRow("", self._chk_sql)

        self._edt_sql_path = QLineEdit(self)
        self._edt_sql_path.setObjectName("edtUniExpSqlPath")
        self._btn_browse_sql = QPushButton(self)
        self._btn_browse_sql.setObjectName("btnUniExpBrowseSql")
        self._btn_browse_sql.clicked.connect(self._browse_sql)
        sql_row = QHBoxLayout()
        sql_row.setContentsMargins(0, 0, 0, 0)
        sql_row.addWidget(self._edt_sql_path, 1)
        sql_row.addWidget(self._btn_browse_sql)
        sql_box = QWidget(self)
        sql_box.setLayout(sql_row)
        self._lbl_sql_path = QLabel(self)
        form.addRow(self._lbl_sql_path, sql_box)

        self._edt_table_name = QLineEdit(self)
        self._edt_table_name.setObjectName("edtUniExpTableName")
        self._edt_table_name.setText("scoring_table")
        self._lbl_table_name = QLabel(self)
        form.addRow(self._lbl_table_name, self._edt_table_name)

        self._chk_overwrite = QCheckBox(self)
        self._chk_overwrite.setObjectName("chkUniExpOverwrite")
        self._chk_overwrite.setChecked(False)
        form.addRow("", self._chk_overwrite)

        # 6. Error banner
        self._lbl_error = QLabel(self)
        self._lbl_error.setObjectName("uniExportErrorLabel")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        # 7. Executive summary table (basename-only, zero path leaks)
        self._summary_table = QTableWidget(0, 2, self)
        self._summary_table.setObjectName("uniExportSummaryTable")
        self._summary_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self._summary_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._summary_table.setAlternatingRowColors(True)
        self._summary_table.verticalHeader().setVisible(False)
        header = self._summary_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self._summary_table.setVisible(False)
        self._copy_shortcut = install_table_copy_shortcut(self._summary_table)
        layout.addWidget(self._summary_table, 1)

        # 8. Bottom buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopyUniExportTsv")
        self._btn_copy.setEnabled(False)
        self._btn_copy.clicked.connect(self._on_copy_tsv)
        btn_row.addWidget(self._btn_copy)
        btn_row.addStretch(1)

        self._btn_export = QPushButton(self)
        self._btn_export.setObjectName("btnRunUniExport")
        self._btn_export.setEnabled(False)
        self._btn_export.clicked.connect(self.execute_export)

        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnCloseUniExport")
        self._btn_close.clicked.connect(self.reject)

        btn_row.addWidget(self._btn_export)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

        # Wire live validation & contextual controls
        for chk in (
            self._chk_pd,
            self._chk_node,
            self._chk_bin,
            self._chk_logit_pd,
            self._chk_logit_clip,
            self._chk_sql,
        ):
            chk.toggled.connect(self._sync_controls)
        self._chk_sql.toggled.connect(self._on_sql_toggled)
        self._scope_group.buttonToggled.connect(lambda _b, _c: self._sync_controls())
        self._combo_format.currentIndexChanged.connect(self._on_format_changed)
        self._edt_output_path.textChanged.connect(self._sync_controls)
        self._edt_sql_path.textChanged.connect(self._sync_controls)
        self._edt_table_name.textChanged.connect(self._sync_controls)

    def _apply_context_availability(self) -> None:
        scheme = str(self._context_meta.get("validation_scheme") or "holdout")
        has_oos = bool(self._context_meta.get("has_oos", False)) and scheme == "holdout"
        has_oot = bool(self._context_meta.get("has_oot", False))
        is_binary = bool(self._context_meta.get("is_binary", True))

        self._rb_scope_test.setEnabled(has_oos)
        self._rb_scope_oot.setEnabled(has_oot)
        if not has_oos and self._rb_scope_test.isChecked():
            self._rb_scope_all.setChecked(True)
        if not has_oot and self._rb_scope_oot.isChecked():
            self._rb_scope_all.setChecked(True)
        if not has_oot:
            self._chk_include_oot_in_all.setChecked(False)

        self._chk_logit_pd.setEnabled(is_binary)
        if not is_binary:
            self._chk_logit_pd.setChecked(False)
        if self._context_meta.get("context_missing"):
            self._lbl_error.setText(tr("uni_export_err_no_coordinator"))
            self._lbl_error.setVisible(True)

    def _on_format_changed(self) -> None:
        fmt = str(self._combo_format.currentData() or "csv")
        current = self._edt_output_path.text().strip()
        if current:
            p = Path(current)
            if fmt == "parquet" and p.suffix.lower() == ".csv":
                self._edt_output_path.setText(str(p.with_suffix(".parquet")))
            elif fmt == "csv" and p.suffix.lower() == ".parquet":
                self._edt_output_path.setText(str(p.with_suffix(".csv")))
        self._sync_controls()

    def _on_sql_toggled(self, checked: bool) -> None:
        if checked and not self._edt_sql_path.text().strip():
            out_path = self._edt_output_path.text().strip()
            if out_path:
                suggested = str(Path(out_path).with_suffix(".sql"))
                self._edt_sql_path.setText(suggested)

    def _sync_controls(self) -> None:
        logit_active = self._chk_logit_pd.isEnabled() and self._chk_logit_pd.isChecked()
        self._chk_logit_clip.setEnabled(logit_active)
        self._spin_logit_eps.setEnabled(
            logit_active and self._chk_logit_clip.isChecked()
        )

        has_oot = bool(self._context_meta.get("has_oot", False))
        self._chk_include_oot_in_all.setEnabled(
            has_oot and self._rb_scope_all.isChecked()
        )
        if not self._chk_include_oot_in_all.isEnabled():
            self._chk_include_oot_in_all.setChecked(False)

        sql_on = self._chk_sql.isChecked()
        self._edt_sql_path.setEnabled(sql_on)
        self._btn_browse_sql.setEnabled(sql_on)
        self._edt_table_name.setEnabled(sql_on)

        any_col = any(
            (
                self._chk_pd.isChecked(),
                self._chk_node.isChecked(),
                self._chk_bin.isChecked(),
                logit_active,
            )
        )
        out_path = self._edt_output_path.text().strip()
        sql_path = self._edt_sql_path.text().strip()
        table_name = self._edt_table_name.text().strip()

        error_msg = ""
        if not self._predictors:
            error_msg = tr("uni_exp_err_no_predictors")
        elif not any_col:
            error_msg = tr("uni_exp_err_no_columns")
        elif sql_on and out_path and sql_path and _same_path(out_path, sql_path):
            error_msg = tr("uni_exp_err_same_sql_path")

        if error_msg:
            self._lbl_error.setText(error_msg)
            self._lbl_error.setVisible(True)
            self._btn_export.setEnabled(False)
            return

        self._lbl_error.setVisible(False)
        ready = (
            self._coordinator is not None
            and bool(self._predictors)
            and any_col
            and bool(out_path)
            and (not sql_on or (bool(sql_path) and bool(table_name)))
        )
        self._btn_export.setEnabled(ready)

    def _browse_output(self) -> None:
        fmt = str(self._combo_format.currentData() or "csv")
        default_name = (
            "univariate_features.parquet"
            if fmt == "parquet"
            else "univariate_features.csv"
        )
        flt = (
            tr("uni_exp_filter_parquet")
            if fmt == "parquet"
            else tr("uni_exp_filter_csv")
        )
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("uni_exp_browse_output_title"),
            default_name,
            flt,
        )
        if path:
            norm = os.path.normpath(path)
            self._edt_output_path.setText(norm)
            if self._chk_sql.isChecked() and not self._edt_sql_path.text().strip():
                self._edt_sql_path.setText(str(Path(norm).with_suffix(".sql")))

    def _browse_sql(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("uni_exp_browse_sql_title"),
            "univariate_discretization.sql",
            tr("uni_exp_filter_sql"),
        )
        if path:
            self._edt_sql_path.setText(os.path.normpath(path))

    def execute_export(self) -> dict[str, object] | None:
        """Execute DEC-58 univariate feature export (+ optional ANSI SQL) via coordinator."""
        if self._coordinator is None or not self._predictors:
            return None
        out_path = self._edt_output_path.text().strip()
        if not out_path:
            return None

        include_pd = bool(self._chk_pd.isChecked())
        include_node = bool(self._chk_node.isChecked())
        include_bin = bool(self._chk_bin.isChecked())
        include_logit_pd = bool(
            self._chk_logit_pd.isEnabled() and self._chk_logit_pd.isChecked()
        )
        if not any((include_pd, include_node, include_bin, include_logit_pd)):
            self._lbl_error.setText(tr("uni_exp_err_no_columns"))
            self._lbl_error.setVisible(True)
            return None

        logit_eps: float | None = (
            float(self._spin_logit_eps.value())
            if (include_logit_pd and self._chk_logit_clip.isChecked())
            else None
        )
        sql_on = bool(self._chk_sql.isChecked())
        sql_path = self._edt_sql_path.text().strip() if sql_on else None
        table_name = self._edt_table_name.text().strip() or "scoring_table"

        if sql_on and (not sql_path or _same_path(out_path, sql_path)):
            self._lbl_error.setText(tr("uni_exp_err_same_sql_path"))
            self._lbl_error.setVisible(True)
            return None

        self._lbl_error.setVisible(False)
        try:
            if self._project_study and hasattr(
                self._coordinator, "export_project_univariate_features"
            ):
                result = self._coordinator.export_project_univariate_features(
                    out_path,
                    predictors=list(self._predictors),
                    max_depth=self._max_depth,
                    include_pd=include_pd,
                    include_node=include_node,
                    include_bin=include_bin,
                    include_logit_pd=include_logit_pd,
                    include_target=bool(self._chk_target.isChecked()),
                    row_scope=self.selected_row_scope(),
                    include_oot_in_all=bool(
                        self._chk_include_oot_in_all.isEnabled()
                        and self._chk_include_oot_in_all.isChecked()
                    ),
                    file_format=str(self._combo_format.currentData() or "csv"),
                    unseen_policy=str(self._combo_policy.currentData() or "exclude"),
                    sql_output_path=sql_path,
                    table_name=table_name,
                    logit_eps=logit_eps,
                    overwrite=bool(self._chk_overwrite.isChecked()),
                )
            else:
                result = self._coordinator.export_univariate_features(
                    out_path,
                    tree_id=self._tree_id,
                    predictors=list(self._predictors),
                    max_depth=self._max_depth,
                    include_pd=include_pd,
                    include_node=include_node,
                    include_bin=include_bin,
                    include_logit_pd=include_logit_pd,
                    include_target=bool(self._chk_target.isChecked()),
                    row_scope=self.selected_row_scope(),
                    include_oot_in_all=bool(
                        self._chk_include_oot_in_all.isEnabled()
                        and self._chk_include_oot_in_all.isChecked()
                    ),
                    file_format=str(self._combo_format.currentData() or "csv"),
                    unseen_policy=str(self._combo_policy.currentData() or "exclude"),
                    sql_output_path=sql_path,
                    table_name=table_name,
                    logit_eps=logit_eps,
                    overwrite=bool(self._chk_overwrite.isChecked()),
                )
        except (KeyError, ValueError, RuntimeError, OSError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)
            return None

        self._render_summary(result)
        self.export_completed.emit(result)
        return result

    def _render_summary(self, result: Mapping[str, object]) -> None:
        self._last_result = dict(result)
        out_name = Path(str(result.get("output_path", ""))).name
        sql_raw = result.get("sql_output_path")
        sql_name = Path(str(sql_raw)).name if sql_raw else None
        gen_cols = result.get("generated_columns", ())
        cols_list = [str(c) for c in gen_cols] if isinstance(gen_cols, Sequence) else []
        n_cols = len(cols_list)
        cols_preview = ", ".join(cols_list[:6])
        if n_cols > 6:
            cols_preview = f"{cols_preview}, +{n_cols - 6}"

        n_rows = int(result.get("n_rows", 0))  # type: ignore[arg-type]
        n_preds = int(result.get("n_predictors", len(self._predictors)))  # type: ignore[arg-type]
        gov_mode = str(result.get("governance_mode", self._stamp.governance_mode))
        parent_fp = str(result.get("parent_fingerprint", self._stamp.params_fingerprint) or "—")

        rows: list[tuple[str, str, bool]] = [
            (tr("uni_exp_row_output"), out_name, False),
        ]
        if sql_name:
            rows.append((tr("uni_exp_row_sql"), sql_name, False))
        rows.extend(
            [
                (tr("uni_exp_row_format"), str(result.get("file_format", "")).upper(), False),
                (tr("uni_exp_row_scope"), str(result.get("row_scope", "")), False),
                (tr("uni_exp_row_n_rows"), str(n_rows), True),
                (tr("uni_exp_row_n_preds"), str(n_preds), True),
                (
                    tr("uni_exp_row_columns"),
                    f"{n_cols} ({cols_preview})" if cols_preview else str(n_cols),
                    False,
                ),
                (tr("uni_exp_row_policy"), str(result.get("unseen_policy", "")), False),
                (tr("uni_exp_row_governance"), f"{gov_mode} · FP: {parent_fp}", False),
            ]
        )

        excl_map = result.get("n_excluded_by_predictor")
        if isinstance(excl_map, Mapping):
            total_excl = sum(int(v) for v in excl_map.values())
            if total_excl > 0:
                rows.append((tr("uni_exp_row_excluded"), str(total_excl), True))

        undef_map = result.get("n_logit_undefined_by_predictor")
        if isinstance(undef_map, Mapping):
            total_undef = sum(int(v) for v in undef_map.values())
            if total_undef > 0:
                rows.append((tr("uni_exp_row_logit_undef"), str(total_undef), True))

        self._summary_table.setSortingEnabled(False)
        self._summary_table.setRowCount(len(rows))
        for idx, (field, value, align_right) in enumerate(rows):
            self._summary_table.setItem(idx, 0, QTableWidgetItem(field))
            val_item = QTableWidgetItem(value)
            val_item.setToolTip(value)
            if align_right:
                val_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
            self._summary_table.setItem(idx, 1, val_item)
        self._summary_table.setVisible(True)
        self._btn_copy.setEnabled(True)

    def _on_copy_tsv(self) -> None:
        copy_table_to_tsv(self._summary_table)

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("export", theme=self._theme))
        self._btn_copy.setIcon(load_icon("copy-tsv", theme=self._theme))
        self._btn_export.setIcon(load_icon("export", theme=self._theme))
        warn_icon = load_icon(
            "warning-amber", theme=self._theme, color_token="STATUS_WARN_FG"
        )
        self._lbl_unval_icon.setPixmap(warn_icon.pixmap(16, 16))

    def retheme(self, theme: str) -> None:
        """Reload dialog icons for the active theme."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self._refresh_icons()

    def _update_pred_summary(self) -> None:
        n = len(self._predictors)
        shown = ", ".join(self._predictors[:_MAX_PRED_PREVIEW])
        if n > _MAX_PRED_PREVIEW:
            shown = f"{shown}, +{n - _MAX_PRED_PREVIEW}"
        self._lbl_pred_summary.setText(
            tr("uni_exp_pred_summary_fmt").format(n=n, names=shown)
        )
        self._lbl_pred_summary.setToolTip(", ".join(self._predictors))

    def retranslate_ui(self) -> None:
        """Refresh all localized strings without losing user form entries."""
        mode = self._stamp.governance_mode
        self.setWindowTitle(tr("uni_exp_title"))

        # Governance banner
        pill_keys = {
            "BANKING": "gov_pill_banking",
            "RESEARCH": "gov_pill_research",
            "CUSTOM": "gov_pill_custom",
        }
        self._lbl_gov_pill.setText(tr(pill_keys.get(mode, "gov_pill_custom")))
        self._lbl_gov_pill.setProperty("governanceMode", mode)
        _repolish(self._lbl_gov_pill)

        if mode == "BANKING":
            self._gov_banner.setProperty("severity", "ok")
            self._lbl_gov_msg.setText(tr("uni_exp_banking_notice"))
        elif mode == "RESEARCH":
            self._gov_banner.setProperty("severity", "unknown")
            self._lbl_gov_msg.setText(tr("uni_exp_research_notice"))
        else:
            inv = ", ".join(self._stamp.relaxed_invariants) or "custom"
            self._gov_banner.setProperty("severity", "warn")
            self._lbl_gov_msg.setText(
                tr("uni_exp_custom_notice").format(invariants=inv)
            )
        _repolish(self._gov_banner)

        self._lbl_unval_msg.setText(tr("uni_banner_in_sample"))
        self._update_pred_summary()

        # Columns group (mode-aware labels via tr_term; stable DEC-58 CSV/SQL column names)
        self._grp_columns.setTitle(tr("uni_exp_grp_columns"))
        self._chk_pd.setText(tr_term("uni_exp_col_pd", mode))
        self._chk_pd.setToolTip(tr_term("uni_gov_tooltip", mode))
        self._chk_node.setText(tr("uni_exp_col_node"))
        self._chk_bin.setText(tr("uni_exp_col_bin"))
        self._chk_logit_pd.setText(tr_term("uni_exp_col_logit", mode))
        if not self._chk_logit_pd.isEnabled():
            self._chk_logit_pd.setToolTip(tr("uni_exp_logit_binary_only_tip"))
        else:
            self._chk_logit_pd.setToolTip(tr("uni_exp_col_logit_pd_tip"))
        self._chk_logit_clip.setText(tr("uni_exp_logit_clip_label"))
        self._chk_logit_clip.setToolTip(tr("uni_exp_logit_clip_tip"))
        self._chk_target.setText(tr("uni_exp_col_target"))

        # Row scope group
        self._grp_scope.setTitle(tr("uni_exp_grp_scope"))
        self._rb_scope_train.setText(tr("uni_exp_scope_train"))
        self._rb_scope_test.setText(tr("uni_exp_scope_test"))
        self._rb_scope_oot.setText(tr("uni_exp_scope_oot"))
        self._rb_scope_all.setText(tr("uni_exp_scope_all"))
        self._chk_include_oot_in_all.setText(tr("uni_exp_include_oot_in_all"))

        if not self._rb_scope_test.isEnabled():
            self._rb_scope_test.setToolTip(tr("uni_exp_scope_test_disabled_tip"))
        else:
            self._rb_scope_test.setToolTip("")
        if not self._rb_scope_oot.isEnabled():
            self._rb_scope_oot.setToolTip(tr("uni_exp_scope_oot_disabled_tip"))
        else:
            self._rb_scope_oot.setToolTip("")

        # Format / paths / SQL
        self._lbl_format.setText(tr("uni_exp_format_label"))
        for idx, (_code, key) in enumerate(_FORMATS):
            self._combo_format.setItemText(idx, tr(key))
        self._lbl_output_path.setText(tr("uni_exp_output_path_label"))
        self._btn_browse_output.setText(tr("scoring_btn_browse"))
        self._lbl_policy.setText(tr("scoring_policy_label"))
        for idx in range(self._combo_policy.count()):
            policy = str(self._combo_policy.itemData(idx))
            self._combo_policy.setItemText(idx, tr(f"unseen_policy_{policy}"))
        self._chk_sql.setText(tr("uni_exp_also_sql"))
        self._lbl_sql_path.setText(tr("uni_exp_sql_path_label"))
        self._btn_browse_sql.setText(tr("scoring_btn_browse"))
        self._lbl_table_name.setText(tr("uni_exp_table_name_label"))
        self._chk_overwrite.setText(tr("uni_exp_overwrite_label"))

        # Summary table & buttons
        self._summary_table.setHorizontalHeaderLabels(
            [tr("mrm2_batch_col_field"), tr("mrm2_batch_col_value")]
        )
        self._btn_copy.setText(tr("mrm2_btn_copy_tsv"))
        self._btn_export.setText(tr("uni_exp_btn_export"))
        self._btn_close.setText(tr("mrm2_btn_close"))

        if self._last_result is not None:
            self._render_summary(self._last_result)

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def done(self, result: int) -> None:
        self._detach_bus()
        super().done(result)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)
