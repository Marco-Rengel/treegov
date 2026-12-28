"""Bounded CHAID continuous intervals editor dialog (Layer L2, REM-07, EXT-03).

Architectural contract (docs/8.0.c section 4.2, REM-07, EXT-03):
- Pure Layer L2 dialog: zero treegov.core, numpy, pandas, or scipy imports.
- Strictly bounds interval count to [2, MAX_INTERVALS] where MAX_INTERVALS=100.
- Automatic mode returns ``None`` (1:1 compatible with Session.fix_spec
  ``intervals=None``); Custom mode exposes a clean ``Start | End`` numeric table
  using '.' decimal parsing with fail-fast validation of finiteness and
  strictly increasing monotonicity before accept.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes

__all__ = [
    "DEFAULT_INTERVALS",
    "IntervalsDialog",
    "MAX_INTERVALS",
    "MIN_INTERVALS",
    "validate_cutpoints",
]

MIN_INTERVALS: int = 2
MAX_INTERVALS: int = 100
DEFAULT_INTERVALS: int = 10

_DEFAULT_THEME: str = available_themes()[0]


def validate_cutpoints(
    raw_values: Sequence[str | float],
    *,
    max_intervals: int = MAX_INTERVALS,
) -> tuple[list[float] | None, str | None]:
    """Parse and validate strictly increasing finite cutpoints (REM-07).

    Returns ``(cutpoints, None)`` on success, or ``(None, i18n_error_key)``.
    """
    if not raw_values:
        return None, "wiz2_int_err_empty"

    parsed: list[float] = []
    for raw in raw_values:
        if isinstance(raw, bool):
            return None, "wiz2_int_err_numeric"
        if isinstance(raw, str):
            cleaned = raw.strip()
            if not cleaned or "," in cleaned:
                return None, "wiz2_int_err_numeric"
            try:
                val = float(cleaned)
            except ValueError:
                return None, "wiz2_int_err_numeric"
        elif isinstance(raw, (int, float)):
            val = float(raw)
        else:
            return None, "wiz2_int_err_numeric"
        if not math.isfinite(val):
            return None, "wiz2_int_err_numeric"
        parsed.append(val)

    n_intervals = len(parsed) + 1
    if n_intervals < MIN_INTERVALS or n_intervals > max_intervals:
        return None, "wiz2_int_err_range"

    for idx in range(1, len(parsed)):
        if parsed[idx] <= parsed[idx - 1]:
            return None, "wiz2_int_err_monotonic"

    return parsed, None


class IntervalsDialog(QDialog):
    """Modal editor for CHAID / Exhaustive CHAID continuous bin cutpoints."""

    def __init__(
        self,
        column_name: str,
        *,
        n_distinct: int | None = None,
        initial_cutpoints: Sequence[float] | None = None,
        quantile_provider: Callable[[int], Sequence[float]] | None = None,
        min_val: float | None = None,
        max_val: float | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        name = str(column_name).strip()
        if not name:
            raise ValueError("column_name must be a non-empty string")

        self._theme: str = theme
        self._column_name: str = name
        self._max_intervals: int = (
            MAX_INTERVALS
            if n_distinct is None
            else min(MAX_INTERVALS, max(MIN_INTERVALS, int(n_distinct) - 1))
        )
        self._default_count: int = min(DEFAULT_INTERVALS, self._max_intervals)
        self._quantile_provider: Callable[[int], Sequence[float]] | None = (
            quantile_provider
        )
        self._min_val: float | None = (
            float(min_val)
            if isinstance(min_val, (int, float))
            and not isinstance(min_val, bool)
            and math.isfinite(float(min_val))
            else None
        )
        self._max_val: float | None = (
            float(max_val)
            if isinstance(max_val, (int, float))
            and not isinstance(max_val, bool)
            and math.isfinite(float(max_val))
            else None
        )
        self._validated_cutpoints: list[float] | None = None
        self._syncing_table: bool = False
        self._bus_connected: bool = False

        self.setModal(True)
        self.setMinimumWidth(460)
        self.setMinimumHeight(380)
        self._build_ui(initial_cutpoints)
        self._refresh_icons()
        self.retranslate_ui()
        self._sync_mode_state()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _build_ui(self, initial_cutpoints: Sequence[float] | None) -> None:
        layout = QVBoxLayout(self)

        self._lbl_column = QLabel()
        self._lbl_column.setObjectName("wizardAccentLabel")
        layout.addWidget(self._lbl_column)

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._rb_auto = QRadioButton()
        self._rb_auto.setObjectName("rbIntervalsAuto")
        self._rb_custom = QRadioButton()
        self._rb_custom.setObjectName("rbIntervalsCustom")
        self._mode_group.addButton(self._rb_auto)
        self._mode_group.addButton(self._rb_custom)

        layout.addWidget(self._rb_auto)
        auto_row = QHBoxLayout()
        auto_row.setContentsMargins(20, 0, 0, 4)
        self._lbl_count = QLabel()
        self._spin_count = QSpinBox()
        self._spin_count.setObjectName("spinNumIntervals")
        self._spin_count.setRange(MIN_INTERVALS, self._max_intervals)
        self._spin_count.setValue(self._default_count)
        self._spin_count.valueChanged.connect(self._on_count_changed)
        auto_row.addWidget(self._lbl_count)
        auto_row.addWidget(self._spin_count)
        auto_row.addStretch(1)
        layout.addLayout(auto_row)

        layout.addWidget(self._rb_custom)

        self._tbl_intervals = QTableWidget(0, 2)
        self._tbl_intervals.setObjectName("tblIntervals")
        self._tbl_intervals.verticalHeader().setVisible(False)
        header = self._tbl_intervals.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._tbl_intervals.itemChanged.connect(self._on_table_item_changed)
        layout.addWidget(self._tbl_intervals, 1)

        btn_row = QHBoxLayout()
        self._btn_add = QPushButton()
        self._btn_add.setObjectName("btnAddCutpoint")
        self._btn_add.clicked.connect(self._on_add_cutpoint)
        self._btn_delete = QPushButton()
        self._btn_delete.setObjectName("btnDeleteCutpoint")
        self._btn_delete.clicked.connect(self._on_delete_cutpoint)
        self._btn_reset = QPushButton()
        self._btn_reset.setObjectName("btnResetCutpoints")
        self._btn_reset.clicked.connect(self._on_reset_cutpoints)
        btn_row.addWidget(self._btn_add)
        btn_row.addWidget(self._btn_delete)
        btn_row.addWidget(self._btn_reset)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        self._lbl_error = QLabel()
        self._lbl_error.setObjectName("lblIntervalsError")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        layout.addWidget(self._buttons)

        self._rb_auto.toggled.connect(lambda _c: self._sync_mode_state())
        self._rb_custom.toggled.connect(lambda _c: self._sync_mode_state())

        if initial_cutpoints is not None:
            self._populate_cutpoints(list(initial_cutpoints))
            self._rb_custom.setChecked(True)
        else:
            self._populate_cutpoints(
                self._compute_auto_cutpoints(int(self._spin_count.value()))
            )
            self._rb_auto.setChecked(True)

    def _compute_real_cutpoints(self, n_intervals: int) -> list[float] | None:
        """Compute data-driven quantile or range cutpoints, or None if unavailable."""
        k = max(MIN_INTERVALS, min(self._max_intervals, int(n_intervals)))
        if self._quantile_provider is not None:
            try:
                raw = list(self._quantile_provider(k))
            except (KeyError, TypeError, ValueError, RuntimeError):
                raw = []
            parsed, err = validate_cutpoints(raw, max_intervals=self._max_intervals)
            if err is None and parsed:
                return parsed
        if (
            self._min_val is not None
            and self._max_val is not None
            and self._max_val > self._min_val
        ):
            span = self._max_val - self._min_val
            return [self._min_val + span * (i / k) for i in range(1, k)]
        return None

    def _compute_auto_cutpoints(self, n_intervals: int) -> list[float]:
        """Return real cutpoints when available, else [0.0, 1.0] last-resort fallback."""
        real = self._compute_real_cutpoints(n_intervals)
        return real if real is not None else [0.0, 1.0]

    def _on_count_changed(self, value: int) -> None:
        if self._rb_auto.isChecked():
            self._populate_cutpoints(self._compute_auto_cutpoints(int(value)))
            self._validate_live()

    def _populate_cutpoints(self, cuts: Sequence[float]) -> None:
        """Render intervals (-inf, c0], (c0, c1], ..., (c_{k-1}, +inf)."""
        self._syncing_table = True
        try:
            self._tbl_intervals.setRowCount(0)
            n_cuts = len(cuts)
            n_rows = n_cuts + 1
            self._tbl_intervals.setRowCount(n_rows)
            for row_idx in range(n_rows):
                start_txt = "-Inf" if row_idx == 0 else f"{cuts[row_idx - 1]:g}"
                end_txt = "+Inf" if row_idx == n_cuts else f"{cuts[row_idx]:g}"

                start_item = QTableWidgetItem(start_txt)
                start_item.setFlags(
                    start_item.flags() & ~Qt.ItemFlag.ItemIsEditable
                )
                end_item = QTableWidgetItem(end_txt)
                if row_idx == n_cuts:
                    end_item.setFlags(
                        end_item.flags() & ~Qt.ItemFlag.ItemIsEditable
                    )
                self._tbl_intervals.setItem(row_idx, 0, start_item)
                self._tbl_intervals.setItem(row_idx, 1, end_item)
        finally:
            self._syncing_table = False

    def _extract_raw_cutpoints(self) -> list[str]:
        rows = self._tbl_intervals.rowCount()
        if rows <= 1:
            return []
        raw: list[str] = []
        for row_idx in range(rows - 1):
            item = self._tbl_intervals.item(row_idx, 1)
            raw.append("" if item is None else item.text())
        return raw

    def _sync_start_column(self) -> None:
        self._syncing_table = True
        try:
            rows = self._tbl_intervals.rowCount()
            for row_idx in range(1, rows):
                prev_end = self._tbl_intervals.item(row_idx - 1, 1)
                start_item = self._tbl_intervals.item(row_idx, 0)
                if prev_end is not None and start_item is not None:
                    start_item.setText(prev_end.text().strip())
        finally:
            self._syncing_table = False

    def _on_table_item_changed(self, item: QTableWidgetItem) -> None:
        if self._syncing_table or item.column() != 1:
            return
        self._sync_start_column()
        self._validate_live()

    def _on_add_cutpoint(self) -> None:
        raw = self._extract_raw_cutpoints()
        if len(raw) + 2 > self._max_intervals:
            self._show_error("wiz2_int_err_range")
            return
        parsed, _err = validate_cutpoints(raw, max_intervals=self._max_intervals)
        next_val = (parsed[-1] + 1.0) if parsed else 0.0
        new_cuts = list(parsed) if parsed else []
        new_cuts.append(next_val)
        self._populate_cutpoints(new_cuts)
        self._validate_live()

    def _on_delete_cutpoint(self) -> None:
        raw = self._extract_raw_cutpoints()
        if len(raw) <= 1:
            return
        cur_row = self._tbl_intervals.currentRow()
        if cur_row < 0 or cur_row >= len(raw):
            cur_row = len(raw) - 1
        remaining = [val for i, val in enumerate(raw) if i != cur_row]
        parsed, err = validate_cutpoints(remaining, max_intervals=self._max_intervals)
        if parsed is not None:
            self._populate_cutpoints(parsed)
        else:
            self._tbl_intervals.removeRow(cur_row)
            self._sync_start_column()
        self._validate_live()

    def _on_reset_cutpoints(self) -> None:
        self._populate_cutpoints(
            self._compute_auto_cutpoints(int(self._spin_count.value()))
        )
        self._validate_live()

    def _show_error(self, err_key: str | None) -> None:
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if err_key is None:
            self._lbl_error.setVisible(False)
            self._lbl_error.setText("")
            if ok_btn is not None:
                ok_btn.setEnabled(True)
            return
        msg = tr(err_key)
        if "{max}" in msg:
            msg = msg.format(max=self._max_intervals)
        self._lbl_error.setText(msg)
        self._lbl_error.setVisible(True)
        if ok_btn is not None:
            ok_btn.setEnabled(False)

    def _validate_live(self) -> bool:
        if self._rb_auto.isChecked():
            self._validated_cutpoints = None
            self._show_error(None)
            return True
        parsed, err_key = validate_cutpoints(
            self._extract_raw_cutpoints(), max_intervals=self._max_intervals
        )
        self._validated_cutpoints = parsed
        self._show_error(err_key)
        return err_key is None

    def _sync_mode_state(self) -> None:
        is_custom = self._rb_custom.isChecked()
        self._spin_count.setEnabled(not is_custom)
        self._tbl_intervals.setEnabled(True)
        if is_custom:
            self._tbl_intervals.setEditTriggers(
                QAbstractItemView.EditTrigger.DoubleClicked
                | QAbstractItemView.EditTrigger.EditKeyPressed
            )
        else:
            self._tbl_intervals.setEditTriggers(
                QAbstractItemView.EditTrigger.NoEditTriggers
            )
        self._btn_add.setEnabled(is_custom)
        self._btn_delete.setEnabled(is_custom)
        self._btn_reset.setEnabled(is_custom)
        self._validate_live()

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("define-split", theme=self._theme))

    def cutpoints(self) -> list[float] | None:
        """Return validated custom cutpoints, real auto cutpoints if count changed, or None."""
        if self._rb_auto.isChecked():
            count = int(self._spin_count.value())
            if count == self._default_count:
                return None
            return self._compute_real_cutpoints(count)
        parsed, err_key = validate_cutpoints(
            self._extract_raw_cutpoints(), max_intervals=self._max_intervals
        )
        if err_key is not None or parsed is None:
            return None
        return list(parsed)

    def num_intervals(self) -> int:
        """Return the configured number of intervals in [2, MAX_INTERVALS]."""
        if self._rb_auto.isChecked():
            return int(self._spin_count.value())
        cuts = self.cutpoints()
        return len(cuts) + 1 if cuts is not None else int(self._spin_count.value())

    def max_intervals(self) -> int:
        """Return the upper bound enforced on interval count."""
        return self._max_intervals

    def accept(self) -> None:
        """Fail-fast validation before accepting custom cutpoints (REM-07)."""
        if not self._validate_live():
            return
        super().accept()

    def retheme(self, theme: str) -> None:
        """Reload dialog icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all visible strings for the active language."""
        self.setWindowTitle(tr("wiz2_int_title"))
        self._lbl_column.setText(
            tr("wiz2_int_column_fmt").format(col=self._column_name)
        )
        self._rb_auto.setText(tr("wiz2_int_mode_auto"))
        self._rb_custom.setText(tr("wiz2_int_mode_custom"))
        self._lbl_count.setText(
            tr("wiz2_int_count_label").format(max=self._max_intervals)
        )
        self._tbl_intervals.setHorizontalHeaderLabels(
            [tr("wiz2_int_col_start"), tr("wiz2_int_col_end")]
        )
        self._btn_add.setText(tr("wiz2_int_btn_add"))
        self._btn_delete.setText(tr("wiz2_int_btn_delete"))
        self._btn_reset.setText(tr("wiz2_int_btn_reset"))
        custom_tip = tr("wiz2_int_custom_only_tip")
        self._btn_add.setToolTip(custom_tip)
        self._btn_delete.setToolTip(custom_tip)
        self._btn_reset.setToolTip(custom_tip)
        localize_button_box(self._buttons)
        self._validate_live()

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
