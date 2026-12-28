"""Select Surrogate interactive editing dialog (Layer L2, DEC-74/77).

Architectural contract (docs/9.0 section 6.5.4):
- Pure Layer L2 module: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero hardcoded light icons.
- Table with columns: ``Rank | Predictor | Agreement λ_w | Split Preview``
  (raw ``agreement`` and ``n_used`` exposed in row tooltips).
- Supports TSV copy via ``clipboard_utils``, embeds ``MrmJustificationStrip``,
  and gates ``Promote Surrogate`` on row selection + valid strip.
"""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QCloseEvent, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.advanced_options_dialog import format_engine_display_name
from treegov.gui.clipboard_utils import copy_table_to_tsv, install_table_copy_shortcut
from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.mrm_justification_strip import MrmJustificationStrip
from treegov.gui.theme import available_themes
from treegov.gui.view_models import NodeCandidatesSnapshotDTO, SurrogateCandidateDTO

__all__ = ["SelectSurrogateDialog"]

_DEFAULT_THEME: str = available_themes()[0]
_SURR_IDX_ROLE: int = int(Qt.ItemDataRole.UserRole) + 1


class SelectSurrogateDialog(QDialog):
    """Modal dialog to promote a surrogate split to primary on an internal node."""

    def __init__(
        self,
        snapshot: NodeCandidatesSnapshotDTO,
        mode: str = "BANKING",
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._snapshot: NodeCandidatesSnapshotDTO = snapshot
        self._theme: str = theme
        self._bus_connected: bool = False

        self.setObjectName("selectSurrogateDialog")
        self.setModal(True)
        self.resize(680, 440)
        self.setMinimumSize(540, 360)
        self._build_ui(mode)
        self._populate_rows()
        self._refresh_icons()
        self.retranslate_ui()
        self._sync_apply_state()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def table(self) -> QTableView:
        """Return the surrogate splits QTableView."""
        return self._table

    @property
    def strip(self) -> MrmJustificationStrip:
        """Return the embedded ``MrmJustificationStrip``."""
        return self._strip

    def _build_ui(self, mode: str) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        hdr_row = QHBoxLayout()
        self._lbl_header = QLabel(self)
        self._lbl_header.setObjectName("lblSelectSurrogateHeader")
        self._lbl_header.setProperty("dialogHeader", True)
        self._lbl_header.setWordWrap(True)
        hdr_row.addWidget(self._lbl_header, 1)

        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopySurrogatesTsv")
        self._btn_copy.setAutoDefault(False)
        self._btn_copy.clicked.connect(lambda: copy_table_to_tsv(self._table))
        hdr_row.addWidget(self._btn_copy)
        root.addLayout(hdr_row)

        self._model = QStandardItemModel(0, 4, self)
        self._table = QTableView(self)
        self._table.setObjectName("selectSurrogateTable")
        self._table.setModel(self._model)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(26)
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hh.setStretchLastSection(True)
        self._table.selectionModel().selectionChanged.connect(self._sync_apply_state)
        self._table.doubleClicked.connect(self._on_double_click)
        self._copy_shortcut = install_table_copy_shortcut(self._table)
        root.addWidget(self._table, 1)

        self._strip = MrmJustificationStrip(mode, theme=self._theme, parent=self)
        self._strip.validity_changed.connect(self._sync_apply_state)
        root.addWidget(self._strip)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setObjectName("btnPromoteSurrogate")
            ok_btn.setProperty("primary", True)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        root.addWidget(self._buttons)

    def _populate_rows(self) -> None:
        self._model.setRowCount(0)
        for surr in self._snapshot.surrogates:
            self._model.appendRow(self._build_row(surr))
        if self._model.rowCount() > 0:
            self._table.selectRow(0)

    def _build_row(self, surr: SurrogateCandidateDTO) -> list[QStandardItem]:
        it_rank = QStandardItem(str(surr.rank))
        it_rank.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        it_rank.setData(int(surr.index), _SURR_IDX_ROLE)

        it_pred = QStandardItem(surr.predictor)

        it_lam = QStandardItem(f"{surr.lambda_w:.4f}")
        it_lam.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        it_prev = QStandardItem(surr.split_preview)

        tip = tr("iedit_surr_tooltip_fmt").format(
            agreement=f"{surr.agreement:.4f}",
            majority=f"{surr.majority_agreement:.4f}",
            n_used=surr.n_used,
            invert=str(surr.invert),
        )
        items = [it_rank, it_pred, it_lam, it_prev]
        for it in items:
            it.setToolTip(tip)
        return items

    def selected_surrogate_index(self) -> int | None:
        """Return the zero-based backend surrogate index for the selected row."""
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return None
        raw = rows[0].sibling(rows[0].row(), 0).data(_SURR_IDX_ROLE)
        if isinstance(raw, int) and not isinstance(raw, bool):
            return int(raw)
        return None

    def payload(self) -> tuple[int, str, str]:
        """Return ``(surrogate_index, category, reason)`` for submission."""
        idx = self.selected_surrogate_index()
        cat, reason = self._strip.payload()
        return (-1 if idx is None else idx), cat, reason

    def _sync_apply_state(self, *_args: object) -> None:
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setEnabled(
                self.selected_surrogate_index() is not None and self._strip.is_valid()
            )

    def _on_double_click(self, _index: QModelIndex) -> None:
        if self.selected_surrogate_index() is not None and self._strip.is_valid():
            self.accept()

    def accept(self) -> None:
        if self.selected_surrogate_index() is None or not self._strip.is_valid():
            self._sync_apply_state()
            return
        super().accept()

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("define-split", theme=self._theme))
        self._btn_copy.setIcon(load_icon("copy-tsv", theme=self._theme))

    def retheme(self, theme: str) -> None:
        """Refresh dialog and strip icons for the active theme."""
        self._theme = theme
        self._refresh_icons()
        self._strip.retheme(theme)

    def retranslate_ui(self) -> None:
        """Update visible titles, headers, and embedded strip labels."""
        snap = self._snapshot
        self.setWindowTitle(tr("iedit_sel_surr_title").format(node_id=snap.node_id))
        cur = snap.current_predictor or tr("iedit_none_leaf")
        self._lbl_header.setText(
            tr("iedit_sel_surr_header_fmt").format(
                node_id=snap.node_id,
                engine=format_engine_display_name(snap.engine),
                current=cur,
            )
        )
        self._btn_copy.setText(tr("iedit_btn_copy_tsv"))
        self._model.setHorizontalHeaderLabels(
            [
                tr("iedit_col_rank"),
                tr("iedit_col_predictor"),
                tr("iedit_col_lambda_w"),
                tr("iedit_col_split_preview"),
            ]
        )
        localize_button_box(self._buttons)
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText(tr("iedit_btn_promote_surrogate"))
        self._strip.retranslate()

    def _on_language_changed(self, _lang: str) -> None:
        self._populate_rows()
        self.retranslate_ui()
        self._sync_apply_state()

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
