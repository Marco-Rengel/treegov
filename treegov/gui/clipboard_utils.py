"""Shared clipboard and TSV export utilities for Qt tables (L0 — DEC-08).

Provides locale-independent TSV serialization (REM-05), spreadsheet formula
injection protection (MAY-01), full-table fallback compatible with
SingleSelection (3.11 section 4.1.1 / REM-02), and scoped Ctrl+C shortcuts
for both QTableWidget and virtualized QTableView instances.
"""

from __future__ import annotations

import math
import re
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QTableView, QTableWidget

_FORMULA_PREFIXES: frozenset[str] = frozenset({"=", "+", "-", "@", "\t", "\r"})
_PURE_NEGATIVE_NUMBER_RE = re.compile(
    r"^-(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$"
)


def _is_finite_negative_number(text: str) -> bool:
    """Return True strictly for finite pure negative numeric literals."""
    if not _PURE_NEGATIVE_NUMBER_RE.match(text):
        return False
    try:
        return math.isfinite(float(text))
    except ValueError:
        return False


def _escape_tsv_delimiters(text: str) -> str:
    """Replace internal tabs and line breaks with spaces so TSV columns never shift."""
    if "\t" not in text and "\r" not in text and "\n" not in text:
        return text
    return (
        text.replace("\r\n", " ")
        .replace("\r", " ")
        .replace("\n", " ")
        .replace("\t", " ")
    )


def sanitize_spreadsheet_cell(value: str) -> str:
    """Neutralize leading spreadsheet formula triggers (MAY-01 / AUD-03).

    Prefixes cells starting (directly or after leading whitespace/newlines)
    with ``=``, ``+``, ``-``, ``@``, ``\\t``, or ``\\r`` with a leading single
    quote ``'`` so spreadsheet applications treat them as literal text rather
    than executable formulas. Pure finite negative numeric literals (e.g.
    ``"-0.1234"``, ``"-42"``, ``"-1.5e-3"``) are preserved unmodified.
    """
    if not value:
        return value
    if _is_finite_negative_number(value):
        return value
    stripped = value.lstrip(" \t\r\n")
    if value[0] in _FORMULA_PREFIXES or (
        stripped and stripped[0] in _FORMULA_PREFIXES
    ):
        return f"'{value}"
    return value


def _format_cell_value(raw: Any) -> str:
    """Format a Qt model value using locale-independent dot decimals (REM-05)."""
    if raw is None:
        return ""
    if isinstance(raw, bool):
        return str(raw)
    if isinstance(raw, int):
        return str(raw)
    if isinstance(raw, float):
        if math.isnan(raw):
            return "NaN"
        if math.isinf(raw):
            return "Inf" if raw > 0 else "-Inf"
        # Python's str(float) is guaranteed locale-independent with '.' decimal.
        return str(raw)
    return str(raw)


def _header_text(table: QTableWidget | QTableView, col: int) -> str:
    """Return the visible horizontal header label for column ``col``."""
    if isinstance(table, QTableWidget):
        item = table.horizontalHeaderItem(col)
        return item.text() if item is not None else ""
    model = table.model()
    if model is None:
        return ""
    raw = model.headerData(
        col,
        Qt.Orientation.Horizontal,
        Qt.ItemDataRole.DisplayRole,
    )
    return _format_cell_value(raw)


def format_table_to_tsv(
    table: QTableWidget | QTableView,
    *,
    sanitize_formulas: bool = True,
) -> str:
    """Serialize selected cells (or the entire table if none) to TSV.

    The first line contains visible horizontal headers for the exported
    columns; subsequent lines contain tab-separated cell values joined by
    ``\\n``. When no cells are selected, all visible rows and columns are
    iterated directly without calling ``selectAll()``, preserving support for
    ``SelectionMode.SingleSelection`` (3.11 section 4.1.1). Returns ``""`` if
    the table has no visible data.
    """
    model = table.model()
    if model is None:
        return ""
    row_count = model.rowCount()
    col_count = model.columnCount()
    if row_count <= 0 or col_count <= 0:
        return ""

    indexes = table.selectedIndexes()
    if indexes:
        pairs = [
            (idx.row(), idx.column())
            for idx in indexes
            if idx.isValid()
            and not table.isRowHidden(idx.row())
            and not table.isColumnHidden(idx.column())
        ]
    else:
        pairs = [
            (r, c)
            for r in range(row_count)
            if not table.isRowHidden(r)
            for c in range(col_count)
            if not table.isColumnHidden(c)
        ]

    if not pairs:
        return ""

    cols = sorted({c for _r, c in pairs})
    row_indices = sorted({r for r, _c in pairs})
    selected_set = set(pairs)

    headers = [_header_text(table, c) for c in cols]
    if sanitize_formulas:
        headers = [sanitize_spreadsheet_cell(h) for h in headers]
    headers = [_escape_tsv_delimiters(h) for h in headers]

    lines: list[str] = ["\t".join(headers)]
    for r in row_indices:
        row_cells: list[str] = []
        for c in cols:
            if (r, c) in selected_set:
                raw = model.data(
                    model.index(r, c),
                    Qt.ItemDataRole.DisplayRole,
                )
                text = _format_cell_value(raw)
                if sanitize_formulas:
                    text = sanitize_spreadsheet_cell(text)
                text = _escape_tsv_delimiters(text)
            else:
                text = ""
            row_cells.append(text)
        lines.append("\t".join(row_cells))

    return "\n".join(lines)


def copy_table_to_tsv(
    table: QTableWidget | QTableView,
    *,
    sanitize_formulas: bool = True,
) -> bool:
    """Copy a Qt table's selection (or full contents) as TSV to the clipboard.

    Returns ``True`` when TSV content was written to the system clipboard, or
    ``False`` without touching the clipboard when the table is empty.
    """
    tsv = format_table_to_tsv(table, sanitize_formulas=sanitize_formulas)
    if not tsv:
        return False
    clipboard = QApplication.clipboard()
    if clipboard is None:
        raise RuntimeError("copy_table_to_tsv requires a QApplication instance")
    clipboard.setText(tsv)
    return True


def install_table_copy_shortcut(
    table: QTableWidget | QTableView,
    *,
    sanitize_formulas: bool = True,
) -> QShortcut:
    """Bind standard Copy (Ctrl+C) to TSV export scoped to ``table``."""
    shortcut = QShortcut(
        QKeySequence.StandardKey.Copy,
        table,
        context=Qt.ShortcutContext.WidgetWithChildrenShortcut,
    )
    shortcut.activated.connect(
        lambda: copy_table_to_tsv(table, sanitize_formulas=sanitize_formulas)
    )
    return shortcut


__all__ = [
    "copy_table_to_tsv",
    "format_table_to_tsv",
    "install_table_copy_shortcut",
    "sanitize_spreadsheet_cell",
]
