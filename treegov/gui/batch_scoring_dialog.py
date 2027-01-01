"""Layer L2 Batch Scoring dialog over SessionCoordinator (DEC-34).

Architectural contract (docs/8.0.e section 5.2, DEC-08, DEC-10, DEC-34, DEC-35):
- Pure Layer L2 modal QDialog: zero treegov.core, numpy, pandas, or scipy imports.
- Consumes ``SessionCoordinator.score_batch()`` and renders immutable
  ``BatchScoreSummaryDTO`` results cleanly without raw local path leaks (MAY-03).
- Guards against overwriting the input dataset path (``input != output``),
  adapts banners to tri-state governance (BANKING / RESEARCH / CUSTOM),
  formats integers without ``.0000`` and real numbers with ``.`` decimal, and
  exposes Copy Table (TSV) via ``clipboard_utils``.
- Zero inline hex colors, zero hardcoded light icons, zero production asserts,
  and idempotent ``language_bus`` detachment on close/done (MAY-04).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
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
from treegov.gui.view_models import BatchScoreSummaryDTO, GovernanceStamp

__all__ = ["BatchScoringDialog"]

_DEFAULT_THEME: str = available_themes()[0]
_POLICIES: tuple[str, ...] = ("exclude", "error", "majority")


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after updating dynamic properties."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _same_path(first: str, second: str) -> bool:
    """Return True if two non-empty paths resolve to the same target."""
    if not first.strip() or not second.strip():
        return False
    try:
        return Path(first).resolve() == Path(second).resolve()
    except OSError:
        return os.path.normcase(os.path.normpath(first)) == os.path.normcase(
            os.path.normpath(second)
        )


class BatchScoringDialog(QDialog):
    """Modal Layer L2 Batch Scoring dialog consuming SessionCoordinator."""

    scoring_completed = Signal(object)

    def __init__(
        self,
        coordinator: Any,
        *,
        tree_id: str | None = None,
        stamp: GovernanceStamp | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._tree_id = tree_id
        self._context_unresolved: bool = False
        self._stamp = self._resolve_stamp(stamp)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._summary_dto: BatchScoreSummaryDTO | None = None
        self._bus_connected = False

        self.setObjectName("batchScoringDialogV2")
        self.setModal(True)
        self.resize(640, 440)

        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _resolve_stamp(self, stamp: GovernanceStamp | None) -> GovernanceStamp:
        if stamp is not None:
            self._context_unresolved = False
            return stamp
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_governance_stamp"
        ):
            try:
                resolved = self._coordinator.get_governance_stamp(self._tree_id)
                self._context_unresolved = False
                return resolved
            except (KeyError, ValueError, RuntimeError):
                self._context_unresolved = True
                return GovernanceStamp.from_summary_fields(
                    governance_mode="CUSTOM",
                    params_fingerprint="",
                    apply_jeffreys=True,
                    pd_floor=None,
                )
        return GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            params_fingerprint="",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )

    @property
    def summary_dto(self) -> BatchScoreSummaryDTO | None:
        """Return the last BatchScoreSummaryDTO produced by execution."""
        return self._summary_dto

    @property
    def summary_table(self) -> QTableWidget:
        """Return the post-run summary QTableWidget."""
        return self._summary_table

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # Tri-state governance banner (DEC-78: compact fixed vertical policy)
        self._gov_banner = QFrame(self)
        self._gov_banner.setObjectName("batchGovBanner")
        self._gov_banner.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        banner_lay = QHBoxLayout(self._gov_banner)
        banner_lay.setContentsMargins(8, 6, 8, 6)
        self._lbl_gov_pill = QLabel(self._gov_banner)
        self._lbl_gov_pill.setObjectName("batchGovPill")
        self._lbl_gov_pill.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self._lbl_gov_msg = QLabel(self._gov_banner)
        self._lbl_gov_msg.setWordWrap(True)
        banner_lay.addWidget(self._lbl_gov_pill, 0)
        banner_lay.addWidget(self._lbl_gov_msg, 1)
        layout.addWidget(self._gov_banner)

        form = QFormLayout()
        layout.addLayout(form)

        self._input_edit = QLineEdit(self)
        self._input_edit.setObjectName("batchInputEdit")
        self._btn_browse_in = QPushButton(self)
        self._btn_browse_in.setObjectName("btnBrowseBatchInput")
        self._btn_browse_in.clicked.connect(self._browse_input)
        in_row = QHBoxLayout()
        in_row.setContentsMargins(0, 0, 0, 0)
        in_row.addWidget(self._input_edit, 1)
        in_row.addWidget(self._btn_browse_in)
        in_box = QWidget(self)
        in_box.setLayout(in_row)
        self._lbl_input = QLabel(self)
        form.addRow(self._lbl_input, in_box)

        self._output_edit = QLineEdit(self)
        self._output_edit.setObjectName("batchOutputEdit")
        self._btn_browse_out = QPushButton(self)
        self._btn_browse_out.setObjectName("btnBrowseBatchOutput")
        self._btn_browse_out.clicked.connect(self._browse_output)
        out_row = QHBoxLayout()
        out_row.setContentsMargins(0, 0, 0, 0)
        out_row.addWidget(self._output_edit, 1)
        out_row.addWidget(self._btn_browse_out)
        out_box = QWidget(self)
        out_box.setLayout(out_row)
        self._lbl_output = QLabel(self)
        form.addRow(self._lbl_output, out_box)

        self._policy_combo = QComboBox(self)
        self._policy_combo.setObjectName("batchPolicyCombo")
        for policy in _POLICIES:
            self._policy_combo.addItem("", policy)
        self._lbl_policy = QLabel(self)
        form.addRow(self._lbl_policy, self._policy_combo)

        self._chunksize_spin = QSpinBox(self)
        self._chunksize_spin.setObjectName("batchChunksizeSpin")
        self._chunksize_spin.setLocale(QLocale.c())
        self._chunksize_spin.setRange(1, 10_000_000)
        self._chunksize_spin.setValue(50000)
        self._lbl_chunksize = QLabel(self)
        form.addRow(self._lbl_chunksize, self._chunksize_spin)

        self._rules_check = QCheckBox(self)
        self._rules_check.setObjectName("batchIncludeRulesCheck")
        self._rules_check.setChecked(True)
        self._lbl_rules = QLabel(self)
        form.addRow(self._lbl_rules, self._rules_check)

        self._lbl_error = QLabel(self)
        self._lbl_error.setObjectName("batchErrorLabel")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        self._summary_table = QTableWidget(0, 2, self)
        self._summary_table.setObjectName("batchSummaryTable")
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

        self._results_spacer = QWidget(self)
        self._results_spacer.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        layout.addWidget(self._results_spacer, 1)

        btn_row = QHBoxLayout()
        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopyBatchTsv")
        self._btn_copy.setEnabled(False)
        self._btn_copy.clicked.connect(self._on_copy_tsv)
        btn_row.addWidget(self._btn_copy)
        btn_row.addStretch(1)

        self._btn_run = QPushButton(self)
        self._btn_run.setObjectName("btnRunBatchScoring")
        self._btn_run.setProperty("primary", True)
        self._btn_run.setEnabled(False)
        self._btn_run.clicked.connect(self.execute_scoring)
        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnCloseBatchScoring")
        self._btn_close.clicked.connect(self.reject)
        btn_row.addWidget(self._btn_run)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

        self._input_edit.textChanged.connect(self._sync_run_button)
        self._output_edit.textChanged.connect(self._sync_run_button)

    def _sync_run_button(self) -> None:
        if self._context_unresolved:
            self._btn_run.setEnabled(False)
            return
        in_path = self._input_edit.text().strip()
        out_path = self._output_edit.text().strip()
        if in_path and out_path and _same_path(in_path, out_path):
            self._lbl_error.setText(tr("mrm2_batch_same_path_err"))
            self._lbl_error.setVisible(True)
            self._btn_run.setEnabled(False)
            return
        self._lbl_error.setVisible(False)
        self._btn_run.setEnabled(
            bool(in_path) and bool(out_path) and self._coordinator is not None
        )

    def _browse_input(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("batch_input_dialog_title"),
            "",
            tr("scoring_csv_filter"),
        )
        if path:
            self._input_edit.setText(os.path.normpath(path))

    def _browse_output(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("batch_output_dialog_title"),
            "scored.csv",
            tr("mrm2_batch_file_filter"),
        )
        if path:
            self._output_edit.setText(os.path.normpath(path))

    def execute_scoring(self) -> BatchScoreSummaryDTO | None:
        """Run SessionCoordinator.score_batch and populate the summary table."""
        if self._context_unresolved:
            return None
        in_path = self._input_edit.text().strip()
        out_path = self._output_edit.text().strip()
        if not in_path or not out_path or self._coordinator is None:
            return None
        if _same_path(in_path, out_path):
            self._lbl_error.setText(tr("mrm2_batch_same_path_err"))
            self._lbl_error.setVisible(True)
            return None

        self._lbl_error.setVisible(False)
        try:
            dto = self._coordinator.score_batch(
                in_path,
                out_path,
                tree_id=self._tree_id,
                unseen_policy=str(self._policy_combo.currentData()),
                chunksize=int(self._chunksize_spin.value()),
                include_rules=bool(self._rules_check.isChecked()),
            )
        except (KeyError, ValueError, RuntimeError, OSError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)
            return None

        self._render_summary(dto)
        self.scoring_completed.emit(dto)
        return dto

    def _render_summary(self, dto: BatchScoreSummaryDTO) -> None:
        self._summary_dto = dto
        rows = (
            (tr("mrm2_batch_row_output"), Path(dto.output_path).name),
            (tr("mrm2_batch_row_scored"), str(int(dto.n_scored))),
            (tr("mrm2_batch_row_unseen"), str(int(dto.n_unseen))),
            (tr("mrm2_batch_row_coverage"), f"{dto.coverage_pct * 100.0:.2f}%"),
            (tr("mrm2_batch_row_policy"), dto.unseen_policy),
            (tr("mrm2_batch_row_pd_col"), tr("mrm2_batch_pd_col_val")),
            (tr("mrm2_batch_row_fp"), dto.stamp.params_fingerprint or "—"),
        )
        self._summary_table.setSortingEnabled(False)
        self._summary_table.setRowCount(len(rows))
        for idx, (field, value) in enumerate(rows):
            self._summary_table.setItem(idx, 0, QTableWidgetItem(field))
            val_item = QTableWidgetItem(value)
            if idx in (1, 2, 3):
                val_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
            self._summary_table.setItem(idx, 1, val_item)
        self._results_spacer.setVisible(False)
        self._summary_table.setVisible(True)
        self._btn_copy.setEnabled(True)

    def _on_copy_tsv(self) -> None:
        copy_table_to_tsv(self._summary_table)

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("export", theme=self._theme))
        self._btn_copy.setIcon(load_icon("copy-tsv", theme=self._theme))

    def retheme(self, theme: str) -> None:
        """Reload dialog icons for the active theme."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Refresh all visible strings while preserving canonical form data."""
        mode = self._stamp.governance_mode
        self.setWindowTitle(tr_term("act_batch", mode).rstrip("."))
        self._lbl_input.setText(tr("batch_input_label"))
        self._lbl_output.setText(tr("batch_output_label"))
        self._lbl_policy.setText(tr("scoring_policy_label"))
        self._lbl_chunksize.setText(tr("batch_chunksize_label"))
        self._lbl_rules.setText(tr("batch_include_rules_label"))
        self._btn_browse_in.setText(tr("scoring_btn_browse"))
        self._btn_browse_out.setText(tr("scoring_btn_browse"))
        self._btn_copy.setText(tr("mrm2_btn_copy_tsv"))
        self._btn_run.setText(tr("scoring_btn_execute"))
        self._btn_close.setText(tr("mrm2_btn_close"))
        self._summary_table.setHorizontalHeaderLabels(
            [tr("mrm2_batch_col_field"), tr("mrm2_batch_col_value")]
        )
        for index in range(self._policy_combo.count()):
            policy = str(self._policy_combo.itemData(index))
            self._policy_combo.setItemText(index, tr(f"unseen_policy_{policy}"))

        pill_keys = {
            "BANKING": "gov_pill_banking",
            "RESEARCH": "gov_pill_research",
            "CUSTOM": "gov_pill_custom",
        }
        self._lbl_gov_pill.setText(tr(pill_keys.get(mode, "gov_pill_custom")))
        self._lbl_gov_pill.setProperty("governanceMode", mode)
        _repolish(self._lbl_gov_pill)

        if mode == "CUSTOM":
            inv = ", ".join(self._stamp.relaxed_invariants) or "custom"
            self._gov_banner.setProperty("severity", "warn")
            self._lbl_gov_msg.setText(
                tr("mrm2_batch_custom_banner").format(invariants=inv)
            )
        elif mode == "RESEARCH":
            self._gov_banner.setProperty("severity", "unknown")
            self._lbl_gov_msg.setText(tr("mrm2_batch_research_banner"))
        else:
            fp = self._stamp.params_fingerprint or "—"
            self._gov_banner.setProperty("severity", "ok")
            self._lbl_gov_msg.setText(
                f"{tr('v2p_gov_label_banking')} · FP: {fp}"
            )
        _repolish(self._gov_banner)

        if self._summary_dto is not None:
            self._render_summary(self._summary_dto)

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
