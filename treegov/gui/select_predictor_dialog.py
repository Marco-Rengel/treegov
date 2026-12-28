"""Select Predictor interactive editing dialog (Layer L2, DEC-74/77).

Architectural contract (docs/9.0 section 6.5.4):
- Pure Layer L2 module: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero hardcoded light icons.
- Sortable QTableView with columns:
  ``Predictor | Type | Statistic | Adj. p / ΔI | Branches | Split Preview``.
- Adapts headers to ``ranking_key``, disables ineligible rows with localized
  skip reason, badges the current predictor, supports TSV copy via
  ``clipboard_utils``, embeds ``MrmJustificationStrip``, and gates
  ``Apply Split`` on eligible selection + valid strip.
"""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt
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
from treegov.gui.view_models import NodeCandidateDTO, NodeCandidatesSnapshotDTO

__all__ = ["SelectPredictorDialog"]

_DEFAULT_THEME: str = available_themes()[0]
_SORT_ROLE: int = int(Qt.ItemDataRole.UserRole) + 1
_PRED_ROLE: int = int(Qt.ItemDataRole.UserRole) + 2
_ELIG_ROLE: int = int(Qt.ItemDataRole.UserRole) + 3
_CURR_ROLE: int = int(Qt.ItemDataRole.UserRole) + 4

_PRED_TYPE_KEYS: dict[str, str] = {
    "CONTINUOUS": "pred_type_continuous",
    "ORDINAL": "pred_type_ordinal",
    "NOMINAL": "pred_type_nominal",
}


def _localized_pred_type(ptype: str) -> str:
    key = _PRED_TYPE_KEYS.get(str(ptype).strip().upper())
    return tr(key) if key else str(ptype)

_SKIP_REASON_KEYS: dict[str, str] = {
    "constant_at_node": "iedit_skip_constant",
    "no_valid_split": "iedit_skip_no_split",
    "rama_insuficiente": "iedit_skip_min_child",
}


class _NumericSortProxy(QSortFilterProxyModel):
    """Proxy sorting by numeric ``_SORT_ROLE`` with ineligible rows pushed last."""

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        l_elig = bool(left.sibling(left.row(), 0).data(_ELIG_ROLE))
        r_elig = bool(right.sibling(right.row(), 0).data(_ELIG_ROLE))
        if l_elig != r_elig:
            return l_elig if self.sortOrder() == Qt.SortOrder.AscendingOrder else r_elig
        lv = left.data(_SORT_ROLE)
        rv = right.data(_SORT_ROLE)
        if isinstance(lv, (int, float)) and isinstance(rv, (int, float)):
            return float(lv) < float(rv)
        return str(left.data(Qt.ItemDataRole.DisplayRole) or "").casefold() < str(
            right.data(Qt.ItemDataRole.DisplayRole) or ""
        ).casefold()


def _fmt_float(val: float | None, *, fmt: str = ".4g") -> str:
    if val is None:
        return "—"
    return format(float(val), fmt)


def _skip_label(reason: str | None) -> str:
    if not reason:
        return tr("iedit_skip_no_split")
    return tr(_SKIP_REASON_KEYS.get(reason, "iedit_skip_no_split"))


class SelectPredictorDialog(QDialog):
    """Modal dialog to choose a ranked candidate predictor for a tree node."""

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

        self.setObjectName("selectPredictorDialog")
        self.setModal(True)
        self.resize(780, 520)
        self.setMinimumSize(620, 420)
        self._build_ui(mode)
        self._populate_rows()
        self._refresh_icons()
        self.retranslate_ui()
        self._sync_apply_state()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def table(self) -> QTableView:
        """Return the sortable candidate predictor QTableView."""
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
        self._lbl_header.setObjectName("lblSelectPredictorHeader")
        self._lbl_header.setProperty("dialogHeader", True)
        self._lbl_header.setWordWrap(True)
        hdr_row.addWidget(self._lbl_header, 1)

        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopyPredictorsTsv")
        self._btn_copy.setAutoDefault(False)
        self._btn_copy.clicked.connect(lambda: copy_table_to_tsv(self._table))
        hdr_row.addWidget(self._btn_copy)
        root.addLayout(hdr_row)

        self._lbl_note = QLabel(self)
        self._lbl_note.setObjectName("lblSelectPredictorNote")
        self._lbl_note.setProperty("role", "secondary")
        self._lbl_note.setWordWrap(True)
        self._lbl_note.setVisible(self._snapshot.adjustment_family == "single_predictor")
        root.addWidget(self._lbl_note)

        self._model = QStandardItemModel(0, 6, self)
        self._proxy = _NumericSortProxy(self)
        self._proxy.setSourceModel(self._model)

        self._table = QTableView(self)
        self._table.setObjectName("selectPredictorTable")
        self._table.setModel(self._proxy)
        self._table.setSortingEnabled(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(26)
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        hh.setStretchLastSection(True)
        self._table.selectionModel().selectionChanged.connect(self._sync_apply_state)
        self._table.doubleClicked.connect(self._on_double_click)
        self._copy_shortcut = install_table_copy_shortcut(self._table)
        root.addWidget(self._table, 1)

        self._lbl_sel_hint = QLabel(self)
        self._lbl_sel_hint.setObjectName("lblSelectPredictorHint")
        self._lbl_sel_hint.setProperty("role", "secondary")
        self._lbl_sel_hint.setWordWrap(True)
        self._lbl_sel_hint.setVisible(False)
        root.addWidget(self._lbl_sel_hint)

        self._strip = MrmJustificationStrip(mode, theme=self._theme, parent=self)
        self._strip.validity_changed.connect(self._sync_apply_state)
        root.addWidget(self._strip)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setObjectName("btnApplyPredictor")
            ok_btn.setProperty("primary", True)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        root.addWidget(self._buttons)

    def _populate_rows(self) -> None:
        self._model.setRowCount(0)
        cur_badge = tr("iedit_badge_current")
        for cand in self._snapshot.candidates:
            row_items = self._build_row(cand, cur_badge)
            self._model.appendRow(row_items)
        # Default sort preserves backend rank order (column 3: Adj. p / ΔI).
        sort_order = (
            Qt.SortOrder.DescendingOrder
            if self._snapshot.ranking_key == "impurity_gain"
            else Qt.SortOrder.AscendingOrder
        )
        self._table.sortByColumn(3, sort_order)
        self._auto_select_candidate()

    def _auto_select_candidate(self) -> None:
        """Auto-select the first eligible non-current row (fallback: first eligible)."""
        first_eligible: int | None = None
        for row in range(self._proxy.rowCount()):
            idx = self._proxy.index(row, 0)
            if not bool(idx.data(_ELIG_ROLE)):
                continue
            if first_eligible is None:
                first_eligible = row
            if not bool(idx.data(_CURR_ROLE)):
                self._table.selectRow(row)
                return
        if first_eligible is not None:
            self._table.selectRow(first_eligible)

    def _has_any_eligible(self) -> bool:
        return any(
            bool(self._proxy.index(row, 0).data(_ELIG_ROLE))
            for row in range(self._proxy.rowCount())
        )

    def _build_row(self, cand: NodeCandidateDTO, cur_badge: str) -> list[QStandardItem]:
        name_text = f"{cand.predictor} [{cur_badge}]" if cand.is_current else cand.predictor
        it_name = QStandardItem(name_text)
        it_name.setData(cand.predictor, _PRED_ROLE)
        it_name.setData(cand.eligible, _ELIG_ROLE)
        it_name.setData(cand.is_current, _CURR_ROLE)
        it_name.setData(cand.predictor.casefold(), _SORT_ROLE)

        type_label = _localized_pred_type(cand.predictor_type)
        it_type = QStandardItem(type_label)
        it_type.setData(type_label.casefold(), _SORT_ROLE)

        stat_text = _fmt_float(cand.statistic)
        it_stat = QStandardItem(stat_text)
        it_stat.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        it_stat.setData(float("-inf") if cand.statistic is None else float(cand.statistic), _SORT_ROLE)

        if self._snapshot.ranking_key == "impurity_gain":
            metric_val = cand.impurity_gain
            missing_sort = float("-inf")
        else:
            metric_val = cand.p_value_adjusted
            missing_sort = float("inf")
        it_metric = QStandardItem(_fmt_float(metric_val))
        it_metric.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        it_metric.setData(missing_sort if metric_val is None else float(metric_val), _SORT_ROLE)

        br_text = "—" if cand.n_branches is None else str(cand.n_branches)
        it_br = QStandardItem(br_text)
        it_br.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        it_br.setData(-1 if cand.n_branches is None else int(cand.n_branches), _SORT_ROLE)

        preview_text = cand.split_preview if cand.eligible else _skip_label(cand.skip_reason)
        it_prev = QStandardItem(preview_text)
        it_prev.setData(preview_text.casefold(), _SORT_ROLE)

        items = [it_name, it_type, it_stat, it_metric, it_br, it_prev]
        tip = (
            f"{cand.predictor}: {preview_text}"
            if cand.eligible
            else tr("iedit_ineligible_tip_fmt").format(reason=preview_text)
        )
        for it in items:
            it.setToolTip(tip)
            if not cand.eligible:
                it.setEnabled(False)
                it.setSelectable(False)
        return items

    def _stat_headers(self) -> tuple[str, str]:
        rk = self._snapshot.ranking_key
        if rk == "impurity_gain":
            return tr("iedit_col_improvement"), tr("iedit_col_delta_i")
        if rk == "p_value":
            return tr("iedit_col_stat_quest"), tr("iedit_col_p_value")
        first_stat = next(
            (c.statistic_name for c in self._snapshot.candidates if c.statistic_name),
            None,
        )
        if first_stat == "g2":
            return tr("iedit_col_g2"), tr("iedit_col_adj_p")
        if first_stat == "f":
            return tr("iedit_col_f_stat"), tr("iedit_col_adj_p")
        return tr("iedit_col_chi2"), tr("iedit_col_adj_p")

    def selected_predictor(self) -> str | None:
        """Return the selected eligible predictor name, or ``None``."""
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return None
        idx = rows[0]
        if not bool(idx.sibling(idx.row(), 0).data(_ELIG_ROLE)):
            return None
        raw = idx.sibling(idx.row(), 0).data(_PRED_ROLE)
        return str(raw) if raw else None

    def payload(self) -> tuple[str, str, str]:
        """Return ``(predictor, category, reason)`` for coordinator submission."""
        pred = self.selected_predictor() or ""
        cat, reason = self._strip.payload()
        return pred, cat, reason

    def _sync_apply_state(self, *_args: object) -> None:
        sel = self.selected_predictor()
        has_elig = self._has_any_eligible()
        if not has_elig:
            self._lbl_sel_hint.setText(tr("iedit_sel_pred_hint_no_eligible"))
            self._lbl_sel_hint.setVisible(True)
        elif sel is None:
            self._lbl_sel_hint.setText(tr("iedit_sel_pred_hint_none"))
            self._lbl_sel_hint.setVisible(True)
        else:
            self._lbl_sel_hint.setVisible(False)
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setEnabled(sel is not None and self._strip.is_valid())

    def _on_double_click(self, _index: QModelIndex) -> None:
        if self.selected_predictor() is not None and self._strip.is_valid():
            self.accept()

    def accept(self) -> None:
        if self.selected_predictor() is None or not self._strip.is_valid():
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
        self.setWindowTitle(tr("iedit_sel_pred_title").format(node_id=snap.node_id))
        cur = snap.current_predictor or tr("iedit_none_leaf")
        self._lbl_header.setText(
            tr("iedit_sel_pred_header_fmt").format(
                node_id=snap.node_id,
                n=snap.node_n,
                engine=format_engine_display_name(snap.engine),
                current=cur,
            )
        )
        self._lbl_note.setText(tr("iedit_quest_single_pred_note"))
        self._btn_copy.setText(tr("iedit_btn_copy_tsv"))
        stat_hdr, metric_hdr = self._stat_headers()
        self._model.setHorizontalHeaderLabels(
            [
                tr("iedit_col_predictor"),
                tr("iedit_col_type"),
                stat_hdr,
                metric_hdr,
                tr("iedit_col_branches"),
                tr("iedit_col_split_preview"),
            ]
        )
        localize_button_box(self._buttons)
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText(tr("iedit_btn_apply_split"))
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
