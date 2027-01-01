"""Layer L2 Manual Override Audit Trail dialog (6 regulatory columns, DEC-31).

Architectural contract (docs/8.0.e section 4.2, DEC-08, DEC-31, DEC-35):
- Pure Layer L2 modal QDialog: zero treegov.core, numpy, pandas, or scipy imports.
- Consumes immutable ``OverrideRowDTO`` records from
  ``SessionCoordinator.get_override_rows()``.
- Exposes all 6 regulatory columns:
  1. Timestamp (UTC)
  2. Node ID
  3. Action
  4. Fingerprint Before
  5. Fingerprint After
  6. Justification / Details
- Adapts title and banner to tri-state governance (BANKING / RESEARCH / CUSTOM),
  copies via ``clipboard_utils.copy_table_to_tsv``, and detaches ``language_bus``
  idempotently on close/done (MAY-04).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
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
from treegov.gui.view_models import GovernanceStamp, OverrideRowDTO

__all__ = ["ManualOverrideDialog", "ManualOverrideDialogV2"]

_DEFAULT_THEME: str = available_themes()[0]
_HEADERS: tuple[str, ...] = (
    "override_col_time",
    "override_col_node",
    "override_col_action",
    "override_col_fp_before",
    "override_col_fp_after",
    "override_col_justification",
)


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after updating dynamic properties."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


_MRM_CATEGORY_I18N: dict[str, str] = {
    "Business Policy": "mrm_cat_business_policy",
    "Monotonicity": "mrm_cat_monotonicity",
    "Regulatory Alignment": "mrm_cat_regulatory_alignment",
    "Low Sample Stability": "mrm_cat_low_sample_stability",
    "Other": "mrm_cat_other",
}


def _localize_category(cat: str) -> str:
    """Translate known canonical MRM category tags into the active language."""
    key = _MRM_CATEGORY_I18N.get(cat)
    return tr(key) if key is not None else cat


def _format_justification(row: OverrideRowDTO) -> str:
    """Render structured category + justification details for column 6."""
    cat = row.category.strip()
    loc_cat = _localize_category(cat) if cat else ""
    just = row.justification.strip()
    if loc_cat and just:
        return f"[{loc_cat}] {just}"
    if just:
        return just
    if loc_cat:
        return f"[{loc_cat}]"
    raw = row.raw_params.strip()
    return raw if raw else "—"


class ManualOverrideDialog(QDialog):
    """Modal Layer L2 6-column Manual Override Audit Trail dialog (DEC-31)."""

    def __init__(
        self,
        coordinator: Any | None = None,
        *,
        tree_id: str | None = None,
        stamp: GovernanceStamp | None = None,
        rows: Sequence[OverrideRowDTO] | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._tree_id = tree_id
        self._context_unresolved: bool = False
        self._stamp = self._resolve_stamp(stamp)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._rows: tuple[OverrideRowDTO, ...] = ()
        self._bus_connected = False

        self.setObjectName("manualOverrideDialogV2")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setModal(False)
        self.resize(820, 380)

        self._build_ui()
        self._refresh_icons()

        if rows is not None:
            self.set_override_rows(rows)
        elif coordinator is not None:
            try:
                loaded = coordinator.get_override_rows(tree_id)
            except (KeyError, ValueError, RuntimeError):
                loaded = ()
            self.set_override_rows(loaded)
        else:
            self.set_override_rows(())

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

    def set_tree_context(self, tree_id: str | None) -> None:
        """Atomically switch dialog context to ``tree_id`` (DEC-93C, T8-01)."""
        self._tree_id = tree_id
        self._stamp = self._resolve_stamp(None)
        rows: Sequence[OverrideRowDTO] = ()
        if not self._context_unresolved and self._coordinator is not None:
            try:
                rows = self._coordinator.get_override_rows(tree_id)
            except (KeyError, ValueError, RuntimeError):
                rows = ()
        self.set_override_rows(rows)
        self.retranslate_ui()

    @property
    def table(self) -> QTableWidget:
        """Return the 6-column audit trail QTableWidget."""
        return self._table

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        self._header_frame = QFrame(self)
        self._header_frame.setObjectName("overrideHeaderFrame")
        self._header_frame.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        hdr_lay = QHBoxLayout(self._header_frame)
        hdr_lay.setContentsMargins(8, 6, 8, 6)
        self._lbl_gov_pill = QLabel(self._header_frame)
        self._lbl_gov_pill.setObjectName("overrideGovPill")
        self._lbl_gov_pill.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self._lbl_stamp = QLabel(self._header_frame)
        self._lbl_stamp.setObjectName("overrideStampLabel")
        self._lbl_stamp.setProperty("numeric", True)
        self._lbl_stamp.setWordWrap(True)
        hdr_lay.addWidget(self._lbl_gov_pill, 0)
        hdr_lay.addWidget(self._lbl_stamp, 1)
        layout.addWidget(self._header_frame)

        self._lbl_empty = QLabel(self)
        self._lbl_empty.setObjectName("overrideEmptyLabel")
        self._lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_empty.setWordWrap(True)
        self._lbl_empty.setVisible(False)
        layout.addWidget(self._lbl_empty)

        self._table = QTableWidget(0, len(_HEADERS), self)
        self._table.setObjectName("overrideTableV2")
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self._copy_shortcut = install_table_copy_shortcut(self._table)
        layout.addWidget(self._table, 1)

        btn_row = QHBoxLayout()
        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopyOverrideTsv")
        self._btn_copy.clicked.connect(self._on_copy_tsv)
        btn_row.addWidget(self._btn_copy)
        btn_row.addStretch(1)
        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnCloseOverride")
        self._btn_close.clicked.connect(self.accept)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

    def set_override_rows(self, rows: Sequence[OverrideRowDTO]) -> None:
        """Populate the 6-column table from immutable OverrideRowDTO entries."""
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_governance_stamp"
        ):
            try:
                self._stamp = self._coordinator.get_governance_stamp(self._tree_id)
                self._context_unresolved = False
            except (KeyError, ValueError, RuntimeError):
                self._context_unresolved = True
                self._stamp = GovernanceStamp.from_summary_fields(
                    governance_mode="CUSTOM",
                    params_fingerprint="",
                    apply_jeffreys=True,
                    pd_floor=None,
                )
        self._rows = tuple(rows)
        self._table.setRowCount(0)
        self._table.setRowCount(len(self._rows))

        for row_idx, entry in enumerate(self._rows):
            values = (
                entry.utc_timestamp,
                str(int(entry.node_id)),
                entry.action,
                entry.fp_before,
                entry.fp_after,
                _format_justification(entry),
            )
            for col_idx, text in enumerate(values):
                item = QTableWidgetItem(text)
                if col_idx == 1:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self._table.setItem(row_idx, col_idx, item)

        has_rows = len(self._rows) > 0
        self._table.setVisible(has_rows)
        self._lbl_empty.setVisible(not has_rows)
        self._btn_copy.setEnabled(has_rows and not self._context_unresolved)
        self._update_stamp_header()

    def _update_stamp_header(self) -> None:
        mode = self._stamp.governance_mode
        pill_keys = {
            "BANKING": "gov_pill_banking",
            "RESEARCH": "gov_pill_research",
            "CUSTOM": "gov_pill_custom",
        }
        self._lbl_gov_pill.setText(tr(pill_keys.get(mode, "gov_pill_custom")))
        self._lbl_gov_pill.setProperty("governanceMode", mode)
        _repolish(self._lbl_gov_pill)

        fp = self._stamp.params_fingerprint or "—"
        self._lbl_stamp.setText(
            tr("mrm2_override_stamp_fmt").format(
                mode=mode, fp=fp, count=len(self._rows)
            )
        )
        if mode == "CUSTOM":
            self._header_frame.setProperty("severity", "warn")
        else:
            self._header_frame.setProperty("severity", "unknown")
        _repolish(self._header_frame)

    def _on_copy_tsv(self) -> None:
        copy_table_to_tsv(self._table)

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("audit-shield", theme=self._theme))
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
        """Refresh all visible dialog texts for the active language and mode."""
        mode = self._stamp.governance_mode
        if mode == "RESEARCH":
            self.setWindowTitle(tr("mrm2_override_title_research"))
            self._lbl_empty.setText(tr("override_empty"))
        elif mode == "CUSTOM":
            self.setWindowTitle(tr("mrm2_override_title_custom"))
            self._lbl_empty.setText(tr("override_empty"))
        else:
            self.setWindowTitle(tr("override_title"))
            self._lbl_empty.setText(tr("mrm2_override_empty_banking"))

        self._table.setHorizontalHeaderLabels([tr(key) for key in _HEADERS])
        for row_idx, entry in enumerate(self._rows):
            if (it := self._table.item(row_idx, 5)) is not None:
                it.setText(_format_justification(entry))
        self._btn_copy.setText(tr("mrm2_btn_copy_tsv"))
        self._btn_close.setText(tr("mrm2_btn_close"))
        self._update_stamp_header()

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


ManualOverrideDialogV2 = ManualOverrideDialog
