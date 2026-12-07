"""Layer L2 Univariate Trees diagnostic dialog over SessionCoordinator.

Architectural contract (docs/8.0.c section 5.1, DEC-08, DEC-10, DEC-35, CB-S3-05):
- Pure Layer L2 modal QDialog: zero backend_v3, numpy, pandas, or scipy imports.
- Consumes univariate tree diagnostics from SessionCoordinator.get_univariate_trees().
- Renders a numerically sortable table (Predictor | Gini | KS | Cuts) with clean
  dot-decimal metrics (integers without .0000, real metrics at 4 decimals) and
  Copy Table (TSV) via clipboard_utils.
- Zero inline hex colors, zero hardcoded light icons, zero production asserts,
  and idempotent language_bus detachment on close/done (MAY-04).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from frontend_v3.clipboard_utils import (
    copy_table_to_tsv,
    install_table_copy_shortcut,
)
from frontend_v3.i18n import disconnect_language_bus, language_bus, tr
from frontend_v3.icons import load_icon
from frontend_v3.theme import available_themes
from frontend_v3.view_models import GovernanceStamp

__all__ = ["UnivariateDialog", "UnivariateDialogV2"]

_DEFAULT_THEME: str = available_themes()[0]
_HEADERS: tuple[str, ...] = (
    "univariate_col_predictor",
    "univariate_col_gini",
    "univariate_col_ks",
    "univariate_col_cuts",
)


class _NumericTableItem(QTableWidgetItem):
    """QTableWidgetItem sorting numerically by float key instead of text."""

    def __init__(self, text: str, sort_value: float) -> None:
        super().__init__(text)
        self._sort_value = sort_value

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, _NumericTableItem):
            return self._sort_value < other._sort_value
        return super().__lt__(other)


def _format_metric(value: object) -> tuple[str, float]:
    """Format a real metric to 4 decimals with '.' and return numeric sort key."""
    if value is None or isinstance(value, bool):
        return "—", float("-inf")
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(value), float("-inf")
    if not math.isfinite(num):
        return "—", float("-inf")
    return f"{num:.4f}", num


def _format_cut_value(raw: object) -> str:
    """Format cut thresholds cleanly: exact integers without .0000, reals to 4dp."""
    if isinstance(raw, bool):
        return str(raw)
    if isinstance(raw, int):
        return str(raw)
    if isinstance(raw, float):
        if not math.isfinite(raw):
            return "—"
        if raw.is_integer():
            return str(int(raw))
        return f"{raw:.4f}"
    return str(raw)


def _format_cuts(cut_points: object) -> str:
    """Format predictor cut_points sequence into readable semicolon-separated text."""
    if not isinstance(cut_points, Sequence) or isinstance(cut_points, (str, bytes)):
        return tr("mrm2_uni_no_cuts")
    parts: list[str] = []
    for entry in cut_points:
        if isinstance(entry, Sequence) and not isinstance(entry, (str, bytes)) and len(entry) >= 2:
            var, thr = entry[0], entry[1]
            parts.append(f"{var}: {_format_cut_value(thr)}")
        else:
            parts.append(_format_cut_value(entry))
    return "; ".join(parts) if parts else tr("mrm2_uni_no_cuts")


class UnivariateDialog(QDialog):
    """Modal Layer L2 Univariate Trees diagnostic table dialog."""

    def __init__(
        self,
        coordinator: Any | None = None,
        *,
        tree_id: str | None = None,
        stamp: GovernanceStamp | None = None,
        rows: Sequence[Mapping[str, object]] | None = None,
        max_depth: int = 3,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._tree_id = tree_id
        self._stamp = self._resolve_stamp(stamp)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._rows: tuple[dict[str, object], ...] = ()
        self._bus_connected = False

        self.setObjectName("univariateDialogV2")
        self.setModal(True)
        self.resize(680, 420)

        self._build_ui(max_depth=max_depth)
        self._refresh_icons()

        if rows is not None:
            self.set_data(rows)
        elif coordinator is not None:
            self._load_from_coordinator()
        else:
            self.set_data(())

        self.retranslate_ui()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _resolve_stamp(self, stamp: GovernanceStamp | None) -> GovernanceStamp:
        if stamp is not None:
            return stamp
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_governance_stamp"
        ):
            try:
                return self._coordinator.get_governance_stamp(self._tree_id)
            except (KeyError, ValueError, RuntimeError):
                pass
        return GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            params_fingerprint="",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )

    @property
    def table(self) -> QTableWidget:
        """Return the univariate metrics QTableWidget."""
        return self._table

    def _build_ui(self, *, max_depth: int) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        ctrl_row = QHBoxLayout()
        self._lbl_depth = QLabel(self)
        self._spin_depth = QSpinBox(self)
        self._spin_depth.setObjectName("univariateDepthSpin")
        self._spin_depth.setLocale(QLocale.c())
        self._spin_depth.setRange(1, 6)
        self._spin_depth.setValue(max(1, min(6, int(max_depth))))

        self._btn_refresh = QPushButton(self)
        self._btn_refresh.setObjectName("btnRefreshUnivariate")
        self._btn_refresh.setEnabled(self._coordinator is not None)
        self._btn_refresh.clicked.connect(self._load_from_coordinator)

        self._lbl_summary = QLabel(self)
        self._lbl_summary.setObjectName("univariateSummaryLabel")
        self._lbl_summary.setProperty("role", "secondary")

        ctrl_row.addWidget(self._lbl_depth)
        ctrl_row.addWidget(self._spin_depth)
        ctrl_row.addWidget(self._btn_refresh)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(self._lbl_summary)
        layout.addLayout(ctrl_row)

        self._lbl_error = QLabel(self)
        self._lbl_error.setObjectName("univariateErrorLabel")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        self._lbl_empty = QLabel(self)
        self._lbl_empty.setObjectName("univariateEmptyLabel")
        self._lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_empty.setWordWrap(True)
        self._lbl_empty.setVisible(False)
        layout.addWidget(self._lbl_empty)

        self._table = QTableWidget(0, len(_HEADERS), self)
        self._table.setObjectName("univariateTableV2")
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
        self._btn_copy.setObjectName("btnCopyUnivariateTsv")
        self._btn_copy.clicked.connect(self._on_copy_tsv)
        btn_row.addWidget(self._btn_copy)
        btn_row.addStretch(1)
        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnCloseUnivariate")
        self._btn_close.clicked.connect(self.accept)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

    def _load_from_coordinator(self) -> None:
        if self._coordinator is None:
            return
        self._lbl_error.setVisible(False)
        try:
            raw = self._coordinator.get_univariate_trees(
                self._tree_id, max_depth=int(self._spin_depth.value())
            )
            self.set_data(raw)
        except (KeyError, ValueError, RuntimeError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)
            self.set_data(())

    def set_data(self, rows: Sequence[Mapping[str, object]]) -> None:
        """Populate the sortable table from SessionCoordinator univariate rows."""
        self._rows = tuple(dict(r) for r in rows)
        self._table.setSortingEnabled(False)
        self._table.setRowCount(0)
        self._table.setRowCount(len(self._rows))

        for row_idx, entry in enumerate(self._rows):
            pred_item = QTableWidgetItem(str(entry.get("predictor", "")))
            gini_txt, gini_key = _format_metric(entry.get("gini"))
            ks_txt, ks_key = _format_metric(entry.get("ks"))
            gini_item = _NumericTableItem(gini_txt, gini_key)
            ks_item = _NumericTableItem(ks_txt, ks_key)
            for num_item in (gini_item, ks_item):
                num_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
            cuts_item = QTableWidgetItem(_format_cuts(entry.get("cut_points")))

            self._table.setItem(row_idx, 0, pred_item)
            self._table.setItem(row_idx, 1, gini_item)
            self._table.setItem(row_idx, 2, ks_item)
            self._table.setItem(row_idx, 3, cuts_item)

        self._table.setSortingEnabled(True)
        self._table.sortItems(1, Qt.SortOrder.DescendingOrder)

        has_data = len(self._rows) > 0
        self._table.setVisible(has_data)
        self._lbl_empty.setVisible(not has_data)
        self._btn_copy.setEnabled(has_data)
        self._update_summary_label()

    def _update_summary_label(self) -> None:
        self._lbl_summary.setText(
            tr("mrm2_uni_summary_fmt").format(
                n=len(self._rows),
                mode=self._stamp.governance_mode,
            )
        )

    def _on_copy_tsv(self) -> None:
        copy_table_to_tsv(self._table)

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("evaluate-oos", theme=self._theme))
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
        """Refresh all localized strings without losing loaded rows."""
        self.setWindowTitle(tr("univariate_title"))
        self._lbl_depth.setText(tr("mrm2_uni_depth_label"))
        self._btn_refresh.setText(tr("mrm2_uni_btn_refresh"))
        self._lbl_empty.setText(tr("univariate_empty"))
        self._table.setHorizontalHeaderLabels([tr(key) for key in _HEADERS])
        self._btn_copy.setText(tr("mrm2_btn_copy_tsv"))
        self._btn_close.setText(tr("mrm2_btn_close"))
        self._update_summary_label()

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


UnivariateDialogV2 = UnivariateDialog
