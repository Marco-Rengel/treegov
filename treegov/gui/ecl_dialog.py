"""Layer L2 IFRS 9 / ECL dialog restricted strictly to BANKING mode (DEC-34).

Architectural contract (docs/8.0.e section 5.1, DEC-08, DEC-10, DEC-12, DEC-34):
- Pure Layer L2 modal QDialog: zero treegov.core, numpy, pandas, or scipy imports.
- Enforces defense-in-depth BANKING gate: if ``stamp.governance_mode != "BANKING"``,
  disables calculation controls, shows a critical regulatory block banner, and
  refuses execution.
- Displays ``GovernanceStamp`` metadata, explicit regulatory notice separating
  prudential PD (BCBS CRE 32.4) from IFRS 9 Point-in-Time (PIT) accounting PD,
  LGD/EAD portfolio schema parameters, EIR discount controls (``QLocale.c()``),
  and the contractual IFRS 9 ECL results table with Copy Table (TSV).
- Zero inline hex colors, zero hardcoded light icons, zero production asserts,
  and idempotent ``language_bus`` detachment on close/done (MAY-04).
"""

from __future__ import annotations

import math
import os
from typing import Any

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.clipboard_utils import (
    copy_table_to_tsv,
    install_table_copy_shortcut,
)
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import ECLSummaryDTO, GovernanceStamp

__all__ = ["ECLDialog", "ECLDialogV2"]

_DEFAULT_THEME: str = available_themes()[0]


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after updating dynamic properties."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _format_ecl_amount(value: object) -> str:
    """Format monetary ECL values to 4 decimals with dot separator."""
    if value is None or isinstance(value, bool):
        return "—"
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(num):
        return "—"
    return f"{num:.4f}"


class ECLDialog(QDialog):
    """Modal Layer L2 IFRS 9 / ECL dialog exclusive to BANKING governance mode."""

    calculation_completed = Signal(object)

    def __init__(
        self,
        coordinator: Any,
        *,
        tree_id: str | None = None,
        stamp: GovernanceStamp | None = None,
        is_stale_eval: bool | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._tree_id = tree_id
        self._stamp = self._resolve_stamp(stamp)
        self._is_stale_eval = self._resolve_stale(is_stale_eval)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._result_dto: ECLSummaryDTO | None = None
        self._bus_connected = False

        self.setObjectName("eclDialogV2")
        self.setModal(True)
        self.resize(760, 520)

        self._build_ui()
        self._apply_banking_gate()
        self._refresh_icons()
        self.retranslate_ui()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _resolve_stamp(self, stamp: GovernanceStamp | None) -> GovernanceStamp:
        self._context_unresolved = False
        if stamp is not None:
            return stamp
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_governance_stamp"
        ):
            try:
                return self._coordinator.get_governance_stamp(self._tree_id)
            except (KeyError, ValueError, RuntimeError):
                pass
        self._context_unresolved = True
        return GovernanceStamp.from_summary_fields(
            governance_mode="RESEARCH",
            params_fingerprint="",
            apply_jeffreys=False,
            pd_floor=None,
        )

    def _resolve_stale(self, supplied: bool | None) -> bool:
        if supplied is not None:
            return bool(supplied)
        if self._coordinator is not None and hasattr(
            self._coordinator, "is_stale_eval"
        ):
            try:
                return bool(self._coordinator.is_stale_eval(self._tree_id))
            except (KeyError, ValueError, RuntimeError):
                pass
        return False

    @property
    def is_banking_allowed(self) -> bool:
        """Return True only when the active tree is in BANKING governance mode."""
        return self._stamp.governance_mode == "BANKING"

    @property
    def result_dto(self) -> ECLSummaryDTO | None:
        """Return the last ECLSummaryDTO produced by calculation."""
        return self._result_dto

    @property
    def table(self) -> QTableWidget:
        """Return the IFRS 9 ECL results QTableWidget."""
        return self._table

    @property
    def prudential_notice_label(self) -> QLabel:
        """Return the prudential vs. IFRS 9 PIT separation notice label."""
        return self._lbl_prudential_notice

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # 1. GovernanceStamp header card (DEC-78: compact fixed vertical policy)
        self._stamp_card = QFrame(self)
        self._stamp_card.setObjectName("eclGovStampCard")
        self._stamp_card.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        stamp_lay = QHBoxLayout(self._stamp_card)
        stamp_lay.setContentsMargins(8, 6, 8, 6)
        self._lbl_gov_pill = QLabel(self._stamp_card)
        self._lbl_gov_pill.setObjectName("eclGovPill")
        self._lbl_gov_pill.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self._lbl_stamp_info = QLabel(self._stamp_card)
        self._lbl_stamp_info.setObjectName("eclStampInfo")
        self._lbl_stamp_info.setProperty("numeric", True)
        self._lbl_stamp_info.setWordWrap(True)
        stamp_lay.addWidget(self._lbl_gov_pill, 0)
        stamp_lay.addWidget(self._lbl_stamp_info, 1)
        layout.addWidget(self._stamp_card)

        # 2. Defensive non-BANKING block banner (DEC-12 / DEC-34)
        self._blocked_banner = QFrame(self)
        self._blocked_banner.setObjectName("eclBlockedBanner")
        self._blocked_banner.setProperty("severity", "crit")
        self._blocked_banner.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        blk_lay = QHBoxLayout(self._blocked_banner)
        blk_lay.setContentsMargins(8, 6, 8, 6)
        self._lbl_blocked = QLabel(self._blocked_banner)
        self._lbl_blocked.setWordWrap(True)
        blk_lay.addWidget(self._lbl_blocked, 1)
        self._blocked_banner.setVisible(False)
        layout.addWidget(self._blocked_banner)

        # 3. Prudential vs. IFRS 9 PIT regulatory separation notice
        self._prudential_frame = QFrame(self)
        self._prudential_frame.setObjectName("eclPrudentialFrame")
        self._prudential_frame.setProperty("severity", "unknown")
        self._prudential_frame.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        prud_lay = QVBoxLayout(self._prudential_frame)
        prud_lay.setContentsMargins(6, 2, 6, 2)
        self._lbl_prudential_notice = QLabel(self._prudential_frame)
        self._lbl_prudential_notice.setObjectName("eclPrudentialNotice")
        self._lbl_prudential_notice.setWordWrap(True)
        prud_lay.addWidget(self._lbl_prudential_notice)
        layout.addWidget(self._prudential_frame)

        # 4. Conditional MRM stale / overrides warning banner
        self._stale_banner = QFrame(self)
        self._stale_banner.setObjectName("eclStaleBanner")
        self._stale_banner.setProperty("severity", "warn")
        self._stale_banner.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        stale_lay = QHBoxLayout(self._stale_banner)
        stale_lay.setContentsMargins(8, 5, 8, 5)
        self._lbl_stale = QLabel(self._stale_banner)
        self._lbl_stale.setWordWrap(True)
        stale_lay.addWidget(self._lbl_stale, 1)
        self._stale_banner.setVisible(False)
        layout.addWidget(self._stale_banner)

        # 5. Parameters form (Portfolio CSV, PD column, LGD/EAD schema, EIR %)
        form = QFormLayout()
        layout.addLayout(form)

        self._csv_edit = QLineEdit(self)
        self._csv_edit.setObjectName("eclCsvEdit")
        self._btn_browse = QPushButton(self)
        self._btn_browse.setObjectName("btnBrowseEclCsv")
        self._btn_browse.clicked.connect(self._browse_csv)
        csv_row = QHBoxLayout()
        csv_row.setContentsMargins(0, 0, 0, 0)
        csv_row.addWidget(self._csv_edit, 1)
        csv_row.addWidget(self._btn_browse)
        csv_box = QWidget(self)
        csv_box.setLayout(csv_row)
        self._lbl_csv = QLabel(self)
        form.addRow(self._lbl_csv, csv_box)

        self._lbl_csv_hint = QLabel(self)
        self._lbl_csv_hint.setObjectName("lblEclCsvHint")
        self._lbl_csv_hint.setProperty("role", "secondary")
        self._lbl_csv_hint.setWordWrap(True)
        form.addRow("", self._lbl_csv_hint)

        self._pd_edit = QLineEdit("pd_current", self)
        self._pd_edit.setObjectName("eclPdColEdit")
        self._lbl_pd = QLabel(self)
        form.addRow(self._lbl_pd, self._pd_edit)

        self._lbl_lgd_ead_cap = QLabel(self)
        self._lbl_lgd_ead_val = QLabel(self)
        self._lbl_lgd_ead_val.setObjectName("eclLgdEadSchemaLabel")
        self._lbl_lgd_ead_val.setProperty("role", "secondary")
        self._lbl_lgd_ead_val.setWordWrap(True)
        form.addRow(self._lbl_lgd_ead_cap, self._lbl_lgd_ead_val)

        self._eir_spin = QDoubleSpinBox(self)
        self._eir_spin.setObjectName("eclEirSpin")
        self._eir_spin.setLocale(QLocale.c())
        self._eir_spin.setDecimals(4)
        self._eir_spin.setRange(0.0, 200.0)
        self._eir_spin.setValue(0.0)
        self._eir_spin.setEnabled(False)
        self._lbl_eir = QLabel(self)
        form.addRow(self._lbl_eir, self._eir_spin)

        self._discount_check = QCheckBox(self)
        self._discount_check.setObjectName("eclApplyEirCheck")
        self._discount_check.toggled.connect(self._on_discount_toggled)
        form.addRow("", self._discount_check)

        self._lbl_error = QLabel(self)
        self._lbl_error.setObjectName("eclErrorLabel")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        # 6. Results table (contractual IFRS 9 order, non-sortable)
        self._table = QTableWidget(0, 2, self)
        self._table.setObjectName("eclResultsTable")
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self._table.setVisible(False)
        self._copy_shortcut = install_table_copy_shortcut(self._table)
        layout.addWidget(self._table, 1)

        self._results_spacer = QWidget(self)
        self._results_spacer.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        layout.addWidget(self._results_spacer, 1)

        btn_row = QHBoxLayout()
        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopyEclTsv")
        self._btn_copy.setEnabled(False)
        self._btn_copy.clicked.connect(self._on_copy_tsv)
        btn_row.addWidget(self._btn_copy)
        btn_row.addStretch(1)

        self._btn_calculate = QPushButton(self)
        self._btn_calculate.setObjectName("btnCalculateEcl")
        self._btn_calculate.setProperty("primary", True)
        self._btn_calculate.setEnabled(False)
        self._btn_calculate.clicked.connect(self.execute_calculation)
        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnCloseEcl")
        self._btn_close.clicked.connect(self.reject)
        btn_row.addWidget(self._btn_calculate)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

        self._csv_edit.textChanged.connect(self._sync_calculate_button)
        self._pd_edit.textChanged.connect(self._sync_calculate_button)

    def _apply_banking_gate(self) -> None:
        allowed = self.is_banking_allowed and not getattr(
            self, "_context_unresolved", False
        )
        self._blocked_banner.setVisible(not allowed)
        if getattr(self, "_context_unresolved", False):
            self._lbl_error.setText(tr("ecl_disabled_custom_tooltip"))
            self._lbl_error.setVisible(True)
        for widget in (
            self._csv_edit,
            self._btn_browse,
            self._pd_edit,
            self._discount_check,
        ):
            widget.setEnabled(allowed)
        self._eir_spin.setEnabled(allowed and self._discount_check.isChecked())
        show_stale = allowed and (
            self._stamp.manual_overrides_count > 0 or self._is_stale_eval
        )
        self._stale_banner.setVisible(show_stale)
        self._sync_calculate_button()

    def _on_discount_toggled(self, checked: bool) -> None:
        self._eir_spin.setEnabled(self.is_banking_allowed and bool(checked))

    def _sync_calculate_button(self) -> None:
        self._btn_calculate.setEnabled(
            self.is_banking_allowed
            and self._coordinator is not None
            and bool(self._csv_edit.text().strip())
            and bool(self._pd_edit.text().strip())
        )

    def _browse_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("ecl_input_dialog_title"),
            "",
            tr("scoring_csv_filter"),
        )
        if path:
            self._csv_edit.setText(os.path.normpath(path))

    def execute_calculation(self) -> ECLSummaryDTO | None:
        """Execute IFRS 9 ECL calculation via SessionCoordinator (BANKING only)."""
        if not self.is_banking_allowed:
            self._blocked_banner.setVisible(True)
            return None
        csv_path = self._csv_edit.text().strip()
        pd_col = self._pd_edit.text().strip()
        if not csv_path or not pd_col or self._coordinator is None:
            return None

        self._lbl_error.setVisible(False)
        eir = (
            float(self._eir_spin.value()) / 100.0
            if self._discount_check.isChecked()
            else None
        )
        try:
            dto = self._coordinator.calculate_ecl(
                csv_path,
                tree_id=self._tree_id,
                pd_column=pd_col,
                eir=eir,
            )
        except (KeyError, ValueError, RuntimeError, OSError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)
            return None

        self.render_result(dto)
        self.calculation_completed.emit(dto)
        return dto

    def render_result(self, dto: ECLSummaryDTO) -> None:
        """Render the contractual IFRS 9 ECL rows from ECLSummaryDTO."""
        self._result_dto = dto
        ecl_12m, ecl_life, ecl_staged = dto.stage_ecl
        s1, s2, s3 = dto.stage_counts
        rows = (
            (tr("ecl_total_staged"), _format_ecl_amount(ecl_staged)),
            (tr("ecl_total_12m"), _format_ecl_amount(ecl_12m)),
            (tr("ecl_total_lifetime"), _format_ecl_amount(ecl_life)),
            (tr("ecl_stage_1"), str(int(s1))),
            (tr("ecl_stage_2"), str(int(s2))),
            (tr("ecl_stage_3"), str(int(s3))),
            (tr("mrm2_ecl_row_accounts"), str(int(dto.n_accounts))),
        )
        self._table.setSortingEnabled(False)
        self._table.setRowCount(len(rows))
        for idx, (label, val_txt) in enumerate(rows):
            self._table.setItem(idx, 0, QTableWidgetItem(label))
            val_item = QTableWidgetItem(val_txt)
            val_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self._table.setItem(idx, 1, val_item)
        self._results_spacer.setVisible(False)
        self._table.setVisible(True)
        self._btn_copy.setEnabled(True)

    def _on_copy_tsv(self) -> None:
        copy_table_to_tsv(self._table)

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("gov-banking", theme=self._theme))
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
        """Refresh all visible dialog texts for the active language."""
        mode = self._stamp.governance_mode
        self.setWindowTitle(tr("ecl_dlg_title"))

        pill_keys = {
            "BANKING": "gov_pill_banking",
            "RESEARCH": "gov_pill_research",
            "CUSTOM": "gov_pill_custom",
        }
        self._lbl_gov_pill.setText(tr(pill_keys.get(mode, "gov_pill_custom")))
        self._lbl_gov_pill.setProperty("governanceMode", mode)
        _repolish(self._lbl_gov_pill)

        self._lbl_stamp_info.setText(
            tr("mrm2_ecl_stamp_fmt").format(
                mode=mode,
                fp=self._stamp.params_fingerprint or "—",
                utc=self._stamp.utc_timestamp or "—",
            )
        )
        self._lbl_blocked.setText(
            tr("mrm2_ecl_blocked_banner").format(mode=mode)
        )
        self._lbl_prudential_notice.setText(tr("mrm2_ecl_prudential_notice"))
        n_ov = int(self._stamp.manual_overrides_count)
        if n_ov > 0 and self._is_stale_eval:
            self._lbl_stale.setText(tr("mrm2_ecl_warn_both").format(overrides=n_ov))
        elif n_ov > 0:
            self._lbl_stale.setText(tr("mrm2_ecl_warn_overrides_only").format(overrides=n_ov))
        else:
            self._lbl_stale.setText(tr("mrm2_ecl_warn_stale_only"))
        self._lbl_csv.setText(tr("ecl_input_csv"))
        self._lbl_csv_hint.setText(tr("mrm2_ecl_csv_hint"))
        self._lbl_pd.setText(tr("ecl_pd_col"))
        self._lbl_lgd_ead_cap.setText(tr("mrm2_ecl_lgd_ead_label"))
        self._lbl_lgd_ead_val.setText(tr("mrm2_ecl_lgd_ead_value"))
        self._lbl_eir.setText(tr("ecl_eir"))
        self._discount_check.setText(tr("ecl_apply_eir"))
        self._btn_browse.setText(tr("scoring_btn_browse"))
        self._btn_copy.setText(tr("mrm2_btn_copy_tsv"))
        self._btn_calculate.setText(tr("ecl_btn_calculate"))
        self._btn_close.setText(tr("mrm2_btn_close"))
        self._table.setHorizontalHeaderLabels(
            [tr("mrm2_ecl_col_segment"), tr("ecl_col_value")]
        )
        if self._result_dto is not None:
            self.render_result(self._result_dto)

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


ECLDialogV2 = ECLDialog
