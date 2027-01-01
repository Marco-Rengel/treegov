"""Virtualized DataViewerV2 and DataTableModel (Layer L2, DEC-24, REM-02/05/12).

Architectural contract (docs/8.0.d §2, DEC-24, REM-02, REM-05, REM-12, MAY-04):
- Pure Layer L2 widget: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero hardcoded light icons.
- Consumes immutable ``DataPageDTO`` (Layer L1) only, preserving original column
  order with compact role badges in horizontal headers.
- Adaptive display precision on screen, full dot-decimal precision on
  ``Ctrl+C -> TSV`` via ``clipboard_utils.install_table_copy_shortcut``.
- Real offset/limit pagination emitting ``page_requested(offset, limit)``.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.clipboard_utils import copy_table_to_tsv, install_table_copy_shortcut
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import DataPageDTO

__all__ = ["DEFAULT_PAGE_LIMIT", "DataTableModel", "DataViewerV2"]

DEFAULT_PAGE_LIMIT: int = 200
_DEFAULT_THEME: str = available_themes()[0]

_ROLE_BADGES: dict[str, str] = {
    "target": "[Target]",
    "weight": "[Weight]",
    "population": "[Pop]",
    "oot": "[OOT]",
}

_SAMPLE_DISPLAY_KEYS: dict[str, str] = {
    "Training": "menu_view_sample_train",
    "Testing": "menu_view_sample_test",
    "OOT": "menu_view_sample_oot",
}


def _format_display_value(val: object, precision: int | None) -> str:
    """Format cell for adaptive display without truncating to 2 decimals."""
    if val is None:
        return ""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return ""
        if precision is not None and precision >= 0:
            return f"{val:.{precision}f}".rstrip("0").rstrip(".") or "0"
        return format(val, ".6g")
    return str(val)


class DataTableModel(QAbstractTableModel):
    """Virtualized QAbstractTableModel backed by a single immutable DataPageDTO."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._columns: tuple[str, ...] = ()
        self._role_map: dict[str, str] = {}
        self._precision_map: dict[str, int] = {}
        self._rows: tuple[tuple[object, ...], ...] = ()

    def set_page(self, page: DataPageDTO | None) -> None:
        self.beginResetModel()
        if page is None:
            self._columns = ()
            self._role_map = {}
            self._precision_map = {}
            self._rows = ()
        else:
            self._columns = page.columns
            self._role_map = {str(c): str(r).lower() for c, r in page.column_roles}
            self._precision_map = {str(c): int(p) for c, p in page.precision_hints}
            self._rows = page.rows
        self.endResetModel()

    def rowCount(self, _parent: QModelIndex = QModelIndex()) -> int:
        return len(self._rows)

    def columnCount(self, _parent: QModelIndex = QModelIndex()) -> int:
        return len(self._columns)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if r < 0 or r >= len(self._rows) or c < 0 or c >= len(self._columns):
            return None
        row = self._rows[r]
        val = row[c] if c < len(row) else None

        if role == Qt.ItemDataRole.DisplayRole:
            col_name = self._columns[c]
            return _format_display_value(val, self._precision_map.get(col_name))
        if role == Qt.ItemDataRole.UserRole:
            return val
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._columns):
            col = self._columns[section]
            if role == Qt.ItemDataRole.DisplayRole:
                badge = _ROLE_BADGES.get(self._role_map.get(col, ""), "")
                return f"{col} {badge}".strip()
            if role == Qt.ItemDataRole.ToolTipRole:
                col_role = self._role_map.get(col, "predictor")
                return f"{col} ({col_role})"
        if orientation == Qt.Orientation.Vertical and role == Qt.ItemDataRole.DisplayRole:
            return str(section + 1)
        return None


class DataViewerV2(QWidget):
    """Virtualized paginated data viewer consuming ``DataPageDTO`` (L2)."""

    page_requested = Signal(int, int)  # (offset, limit)

    def __init__(
        self,
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._page: DataPageDTO | None = None
        self._syncing_page_spin: bool = False
        self._bus_connected: bool = False

        self._model = DataTableModel(self)
        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def table_view(self) -> QTableView:
        return self._table

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Header strip: active sample, node filter scope, and Copy TSV button.
        top_row = QHBoxLayout()
        self._lbl_context = QLabel()
        self._lbl_context.setObjectName("lblDataViewerContext")
        self._lbl_context.setProperty("role", "secondary")
        self._btn_copy = QPushButton()
        self._btn_copy.setObjectName("btnDataCopyTsv")
        self._btn_copy.clicked.connect(lambda: copy_table_to_tsv(self._table))
        top_row.addWidget(self._lbl_context, 1)
        top_row.addWidget(self._btn_copy, 0)
        layout.addLayout(top_row)

        # Virtualized QTableView with uniform row height and Ctrl+C -> TSV.
        self._table = QTableView(self)
        self._table.setObjectName("dataViewerTableV2")
        self._table.setModel(self._model)
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setDefaultSectionSize(24)
        self._table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self._table.horizontalHeader().setStretchLastSection(False)
        self._copy_shortcut = install_table_copy_shortcut(self._table)
        layout.addWidget(self._table, 1)

        # Pagination bar.
        nav_row = QHBoxLayout()
        self._btn_prev = QPushButton()
        self._btn_prev.setObjectName("btnDataPrevPage")
        self._btn_prev.clicked.connect(self._on_prev_page)
        self._spin_page = QSpinBox()
        self._spin_page.setObjectName("spinDataPage")
        self._spin_page.setRange(1, 1)
        self._spin_page.valueChanged.connect(self._on_page_spin_changed)
        self._btn_next = QPushButton()
        self._btn_next.setObjectName("btnDataNextPage")
        self._btn_next.clicked.connect(self._on_next_page)
        self._lbl_page_info = QLabel()
        self._lbl_page_info.setObjectName("lblDataPageInfo")
        self._lbl_page_info.setProperty("role", "secondary")

        nav_row.addWidget(self._btn_prev)
        nav_row.addWidget(self._spin_page)
        nav_row.addWidget(self._btn_next)
        nav_row.addWidget(self._lbl_page_info, 1)
        layout.addLayout(nav_row)

    # --- Public API --------------------------------------------------------

    def set_page(self, page: DataPageDTO | None) -> None:
        """Render an immutable DataPageDTO and synchronize pagination controls."""
        self._page = page
        self._model.set_page(page)
        self._refresh_labels()

    def clear(self) -> None:
        self.set_page(None)

    def current_node_ids(self) -> tuple[int, ...]:
        """Return active node filter IDs from the current page DTO (DEC-93C, T17-03)."""
        return () if self._page is None else tuple(self._page.node_ids)

    def current_sample(self) -> str | None:
        """Return active sample literal from the current page DTO (DEC-93C, T17-03)."""
        return None if self._page is None else self._page.active_sample

    def _total_pages(self) -> int:
        if self._page is None or self._page.total_rows <= 0:
            return 1
        limit = max(1, int(self._page.limit))
        return max(1, (int(self._page.total_rows) + limit - 1) // limit)

    def _current_page_index(self) -> int:
        if self._page is None or self._page.limit <= 0:
            return 1
        return (int(self._page.offset) // int(self._page.limit)) + 1

    def _refresh_labels(self) -> None:
        if self._page is None:
            self._lbl_context.setText("")
            self._lbl_page_info.setText("")
            self._btn_prev.setEnabled(False)
            self._btn_next.setEnabled(False)
            self._spin_page.setRange(1, 1)
            self._spin_page.setEnabled(False)
            return

        if self._page.node_ids:
            ids_str = ", ".join(str(nid) for nid in self._page.node_ids)
            scope = tr("v2p_data_scope_nodes").format(ids=ids_str)
        else:
            scope = tr("v2p_data_scope_all")
        sample_key = _SAMPLE_DISPLAY_KEYS.get(self._page.active_sample)
        sample_disp = (
            tr(sample_key) if sample_key is not None else self._page.active_sample
        )
        self._lbl_context.setText(
            tr("v2p_data_sample_fmt").format(
                sample=sample_disp,
                scope=scope,
                total=f"{self._page.total_rows:,}",
            )
        )

        pages = self._total_pages()
        cur = min(pages, max(1, self._current_page_index()))
        self._syncing_page_spin = True
        try:
            self._spin_page.setRange(1, pages)
            self._spin_page.setValue(cur)
            self._spin_page.setEnabled(pages > 1)
        finally:
            self._syncing_page_spin = False

        self._btn_prev.setEnabled(cur > 1)
        self._btn_next.setEnabled(cur < pages)
        start = self._page.offset + 1 if self._page.rows else 0
        end = self._page.offset + len(self._page.rows)
        self._lbl_page_info.setText(
            tr("v2p_data_page_fmt").format(page=cur, pages=pages, start=start, end=end)
        )

    def _emit_page(self, page_num: int) -> None:
        if self._page is None:
            return
        limit = max(1, int(self._page.limit))
        offset = max(0, (page_num - 1) * limit)
        self.page_requested.emit(offset, limit)

    def _on_prev_page(self) -> None:
        cur = self._current_page_index()
        if cur > 1:
            self._emit_page(cur - 1)

    def _on_next_page(self) -> None:
        cur = self._current_page_index()
        if cur < self._total_pages():
            self._emit_page(cur + 1)

    def _on_page_spin_changed(self, value: int) -> None:
        if not self._syncing_page_spin:
            self._emit_page(int(value))

    # --- Theme, i18n, and lifecycle (MAY-04) -------------------------------

    def _refresh_icons(self) -> None:
        self._btn_copy.setIcon(load_icon("copy-tsv", theme=self._theme))
        self._btn_prev.setIcon(load_icon("move-one-left", theme=self._theme))
        self._btn_next.setIcon(load_icon("move-one-right", theme=self._theme))

    def retheme(self, theme: str) -> None:
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        self._btn_copy.setText(tr("v2p_data_copy_tsv"))
        self._btn_prev.setText(tr("v2p_data_prev"))
        self._btn_next.setText(tr("v2p_data_next"))
        self._refresh_labels()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)
