"""Tests for frontend_v3.clipboard_utils (DEC-08, REM-02, REM-05, MAY-01)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from PySide6.QtCore import QLocale, Qt  # noqa: E402
from PySide6.QtGui import QKeySequence, QStandardItem, QStandardItemModel  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractItemView,
    QApplication,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
)

from frontend_v3.clipboard_utils import (  # noqa: E402
    copy_table_to_tsv,
    format_table_to_tsv,
    install_table_copy_shortcut,
    sanitize_spreadsheet_cell,
)


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_table_widget() -> QTableWidget:
    table = QTableWidget(3, 3)
    table.setHorizontalHeaderLabels(["Node", "PD", "Note"])
    rows = [
        ("N1", "0.0125", "Normal"),
        ("N2", "-0.05", "=SUM(A1:A2)"),
        ("N3", "-42", "+CMD|' /C calc'!A0"),
    ]
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            table.setItem(r, c, QTableWidgetItem(val))
    return table


def test_sanitize_spreadsheet_cell_protects_formulas_and_preserves_negatives():
    """Formula triggers are prefixed with single quote; negative numbers stay intact."""
    assert sanitize_spreadsheet_cell("=SUM(A1)") == "'=SUM(A1)"
    assert sanitize_spreadsheet_cell("+1+1") == "'+1+1"
    assert sanitize_spreadsheet_cell("+CMD|' /C calc'!A0") == "'+CMD|' /C calc'!A0"
    assert sanitize_spreadsheet_cell("-SUM(A1)") == "'-SUM(A1)"
    assert sanitize_spreadsheet_cell("-1+1") == "'-1+1"
    assert sanitize_spreadsheet_cell("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_spreadsheet_cell("\t=1+1") == "'\t=1+1"
    assert sanitize_spreadsheet_cell("\r=1+1") == "'\r=1+1"

    # Valid negative numeric literals must remain untouched
    assert sanitize_spreadsheet_cell("-0.1234") == "-0.1234"
    assert sanitize_spreadsheet_cell("-42") == "-42"
    assert sanitize_spreadsheet_cell("-1.5e-3") == "-1.5e-3"
    assert sanitize_spreadsheet_cell("-.5") == "-.5"

    # Regular text and empty strings remain untouched
    assert sanitize_spreadsheet_cell("") == ""
    assert sanitize_spreadsheet_cell("0.05") == "0.05"
    assert sanitize_spreadsheet_cell("BANKING") == "BANKING"


def test_copy_table_to_tsv_partial_selection():
    """Partial selection exports only involved columns and selected cells."""
    _get_app()
    table = _make_table_widget()
    table.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
    table.item(1, 0).setSelected(True)
    table.item(1, 1).setSelected(True)
    table.item(1, 2).setSelected(True)

    assert copy_table_to_tsv(table) is True
    text = QApplication.clipboard().text()
    assert text == "Node\tPD\tNote\nN2\t-0.05\t'=SUM(A1:A2)"


def test_copy_table_to_tsv_no_selection_single_selection_mode():
    """With no selection in SingleSelection mode, the full table is exported."""
    _get_app()
    table = _make_table_widget()
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.clearSelection()

    assert copy_table_to_tsv(table) is True
    lines = QApplication.clipboard().text().split("\n")
    assert len(lines) == 4
    assert lines[0] == "Node\tPD\tNote"
    assert lines[1] == "N1\t0.0125\tNormal"
    assert lines[2] == "N2\t-0.05\t'=SUM(A1:A2)"
    assert lines[3] == "N3\t-42\t'+CMD|' /C calc'!A0"


def test_copy_table_to_tsv_empty_table_preserves_clipboard():
    """An empty table returns False and leaves clipboard contents untouched."""
    _get_app()
    clipboard = QApplication.clipboard()
    clipboard.setText("KEEP_EXISTING_CLIPBOARD")

    empty_table = QTableWidget(0, 3)
    empty_table.setHorizontalHeaderLabels(["A", "B", "C"])

    assert format_table_to_tsv(empty_table) == ""
    assert copy_table_to_tsv(empty_table) is False
    assert clipboard.text() == "KEEP_EXISTING_CLIPBOARD"


def test_format_table_to_tsv_locale_independent_qtableview():
    """Float values in QTableView serialize with dot decimals under comma locales."""
    _get_app()
    prev_locale = QLocale()
    try:
        QLocale.setDefault(QLocale("es_ES"))
        model = QStandardItemModel(2, 2)
        model.setHorizontalHeaderLabels(["Metric", "Value"])

        item_label_0 = QStandardItem("Gini")
        item_val_0 = QStandardItem()
        item_val_0.setData(0.4567, Qt.ItemDataRole.DisplayRole)

        item_label_1 = QStandardItem("Delta")
        item_val_1 = QStandardItem()
        item_val_1.setData(-0.0125, Qt.ItemDataRole.DisplayRole)

        model.setItem(0, 0, item_label_0)
        model.setItem(0, 1, item_val_0)
        model.setItem(1, 0, item_label_1)
        model.setItem(1, 1, item_val_1)

        view = QTableView()
        view.setModel(model)

        tsv = format_table_to_tsv(view)
        assert tsv == "Metric\tValue\nGini\t0.4567\nDelta\t-0.0125"
        assert "," not in tsv
    finally:
        QLocale.setDefault(prev_locale)


def test_format_table_to_tsv_sanitize_flag_off():
    """Disabling sanitize_formulas exports raw cell text unchanged."""
    _get_app()
    table = _make_table_widget()
    tsv = format_table_to_tsv(table, sanitize_formulas=False)
    assert "=SUM(A1:A2)" in tsv
    assert "'=SUM(A1:A2)" not in tsv


def test_install_table_copy_shortcut():
    """install_table_copy_shortcut registers Copy with WidgetWithChildrenShortcut."""
    _get_app()
    table = _make_table_widget()
    shortcut = install_table_copy_shortcut(table)

    assert shortcut.key() == QKeySequence(QKeySequence.StandardKey.Copy)
    assert shortcut.context() == Qt.ShortcutContext.WidgetWithChildrenShortcut

    QApplication.clipboard().setText("")
    shortcut.activated.emit()
    assert QApplication.clipboard().text().startswith("Node\tPD\tNote\n")
