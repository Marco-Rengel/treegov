"""Mode-specific split editor widgets for DefineSplitDialog (Layer L2, DEC-75/77).

Flat private L2 helper (DEC-43): zero treegov.core, numpy, pandas, or scipy
imports, zero inline hex colors. Provides:
- ``ContinuousSplitEditor``: C-locale QDoubleSpinBox cutpoints clamped to
  ``[observed_min, observed_max]`` with decile hint and strictly-increasing check.
- ``OrdinalSplitEditor`` (REM-08): ordered categories + toggleable adjacent
  boundaries with recursion-guarded atomic resync.
- ``NominalSplitEditor`` (REM-09): one drag-and-drop QListWidget column per
  group with ``New Group``, ``Delete Group`` (empty only), ``Move Left``,
  ``Move Right``, and live coverage check.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QLocale, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QDoubleSpinBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QScrollArea, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from treegov.gui.i18n import tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import PALETTES, available_themes
from treegov.gui.view_models import NodeCandidateDTO

__all__ = ["ContinuousSplitEditor", "NominalSplitEditor", "OrdinalSplitEditor"]


def _clear_layout(layout: QHBoxLayout | QVBoxLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if (w := item.widget()) is not None: w.deleteLater()
        elif (child := item.layout()) is not None: _clear_layout(child)  # type: ignore[arg-type]


class ContinuousSplitEditor(QWidget):
    """Continuous threshold editor with clamped C-locale QDoubleSpinBoxes."""

    changed = Signal()

    def __init__(self, is_binary: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._is_binary = is_binary
        self._cand: NodeCandidateDTO | None = None
        self.spins: list[QDoubleSpinBox] = []

        lay = QVBoxLayout(self); lay.setContentsMargins(0, 4, 0, 4); lay.setSpacing(6)
        self._lbl_deciles = QLabel(self); self._lbl_deciles.setObjectName("lblDecileHint")
        self._lbl_deciles.setProperty("role", "secondary"); self._lbl_deciles.setWordWrap(True)
        lay.addWidget(self._lbl_deciles)

        bar = QHBoxLayout()
        self.btn_add = QPushButton(self); self.btn_add.setObjectName("btnAddCutpoint"); self.btn_add.setAutoDefault(False)
        self.btn_add.clicked.connect(self._add_cutpoint)
        self.btn_remove = QPushButton(self); self.btn_remove.setObjectName("btnRemoveCutpoint"); self.btn_remove.setAutoDefault(False)
        self.btn_remove.clicked.connect(self._remove_cutpoint)
        bar.addWidget(self.btn_add); bar.addWidget(self.btn_remove); bar.addStretch(1)
        lay.addLayout(bar)

        scroll = QScrollArea(self); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        host = QWidget(scroll); self._rows_lay = QVBoxLayout(host)
        self._rows_lay.setContentsMargins(0, 0, 0, 0); self._rows_lay.setSpacing(6)
        scroll.setWidget(host); lay.addWidget(scroll, 1)

    def load(self, cand: NodeCandidateDTO) -> None:
        self._cand = cand
        lo = 0.0 if cand.observed_min is None else float(cand.observed_min)
        hi = 1.0 if cand.observed_max is None else float(cand.observed_max)
        if hi < lo: lo, hi = hi, lo
        dec_txt = ", ".join(f"{d:g}" for d in cand.observed_deciles) if cand.observed_deciles else "—"
        self._lbl_deciles.setText(tr("iedit_def_deciles_fmt").format(lo=f"{lo:g}", hi=f"{hi:g}", deciles=dec_txt))
        mid = cand.observed_deciles[len(cand.observed_deciles) // 2] if cand.observed_deciles else (lo + hi) / 2.0
        _clear_layout(self._rows_lay); self.spins = []
        self._append_row(lo, hi, mid); self._rows_lay.addStretch(1); self._sync_buttons()

    def _append_row(self, lo: float, hi: float, val: float) -> None:
        row_w = QWidget(self)
        rlay = QHBoxLayout(row_w)
        rlay.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel(tr("iedit_def_cutpoint_fmt").format(n=len(self.spins) + 1), row_w)
        spin = QDoubleSpinBox(row_w); spin.setObjectName("spinDefineCutpoint")
        spin.setLocale(QLocale.c()); spin.setDecimals(6); spin.setRange(lo, hi)
        spin.setSingleStep(max((hi - lo) / 20.0, 1e-4) if hi > lo else 0.1)
        spin.setValue(max(lo, min(hi, val))); spin.setMinimumWidth(160); spin.setMinimumHeight(26)
        spin.valueChanged.connect(lambda _v: self.changed.emit())
        rlay.addWidget(lbl); rlay.addWidget(spin); rlay.addStretch(1)
        self.spins.append(spin)
        pos = max(0, self._rows_lay.count() - 1) if self._rows_lay.count() > 0 else 0
        self._rows_lay.insertWidget(pos, row_w)

    def _add_cutpoint(self) -> None:
        if self._is_binary or self._cand is None: return
        lo = 0.0 if self._cand.observed_min is None else float(self._cand.observed_min)
        hi = 1.0 if self._cand.observed_max is None else float(self._cand.observed_max)
        if hi < lo: lo, hi = hi, lo
        existing = [float(s.value()) for s in self.spins]
        if existing and existing[-1] < hi and (cand_val := (existing[-1] + hi) / 2.0) > existing[-1]:
            self._append_row(lo, hi, cand_val)
            self._sync_buttons(); self.changed.emit()
            return
        pts = [lo, *sorted(existing), hi]
        best_a, best_b = max(zip(pts, pts[1:]), key=lambda pair: pair[1] - pair[0])
        merged = sorted(existing + [(best_a + best_b) / 2.0])
        self._append_row(lo, hi, merged[-1])
        for spin, val in zip(self.spins, merged):
            spin.blockSignals(True); spin.setValue(max(lo, min(hi, val))); spin.blockSignals(False)
        self._sync_buttons(); self.changed.emit()

    def _remove_cutpoint(self) -> None:
        if self._is_binary or len(self.spins) <= 1: return
        self.spins.pop()
        if (item := self._rows_lay.takeAt(len(self.spins))) is not None and (w := item.widget()) is not None:
            w.deleteLater()
        self._sync_buttons(); self.changed.emit()

    def _sync_buttons(self) -> None:
        self.btn_add.setEnabled(not self._is_binary)
        self.btn_remove.setEnabled((not self._is_binary) and len(self.spins) > 1)

    def thresholds(self) -> list[float]:
        return [float(s.value()) for s in self.spins]

    def validation_error(self) -> str | None:
        ts = self.thresholds()
        return tr("iedit_def_non_increasing_err") if any(ts[i] <= ts[i - 1] for i in range(1, len(ts))) else None

    def retranslate(self) -> None:
        self.btn_add.setText(tr("iedit_btn_add_cutpoint")); self.btn_remove.setText(tr("iedit_btn_remove_cutpoint"))
        if self._cand is not None:
            lo = 0.0 if self._cand.observed_min is None else float(self._cand.observed_min)
            hi = 1.0 if self._cand.observed_max is None else float(self._cand.observed_max)
            dec_txt = ", ".join(f"{d:g}" for d in self._cand.observed_deciles) if self._cand.observed_deciles else "—"
            self._lbl_deciles.setText(tr("iedit_def_deciles_fmt").format(lo=f"{lo:g}", hi=f"{hi:g}", deciles=dec_txt))


class OrdinalSplitEditor(QWidget):
    """Ordinal 4-column table boundary editor with recursion-guarded resync (REM-08)."""

    changed = Signal()

    def __init__(self, is_binary: bool, parent: QWidget | None = None, *, theme: str | None = None) -> None:
        super().__init__(parent)
        self._is_binary, self._syncing = is_binary, False
        self._theme = theme if theme in available_themes() else available_themes()[0]
        self._cats: list[tuple[str, int]] = []
        self._cuts: set[int] = set()

        lay = QVBoxLayout(self); lay.setContentsMargins(0, 4, 0, 4); lay.setSpacing(6)
        bar = QHBoxLayout()
        self.btn_add_cut = QPushButton(self); self.btn_add_cut.setObjectName("btnOrdinalAddCut"); self.btn_add_cut.setAutoDefault(False)
        self.btn_add_cut.clicked.connect(self.add_cut)
        self.btn_remove_cut = QPushButton(self); self.btn_remove_cut.setObjectName("btnOrdinalRemoveCut"); self.btn_remove_cut.setAutoDefault(False)
        self.btn_remove_cut.clicked.connect(self.remove_cut)
        bar.addWidget(self.btn_add_cut); bar.addWidget(self.btn_remove_cut); bar.addStretch(1)
        lay.addLayout(bar)

        self.table = QTableWidget(0, 4, self); self.table.setObjectName("ordinalSplitTable")
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False); self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setMinimumHeight(185)
        hh = self.table.horizontalHeader(); hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in (1, 2, 3): hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self.table.currentCellChanged.connect(self._on_row_changed)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        lay.addWidget(self.table, 1)

    def load(self, cand: NodeCandidateDTO) -> None:
        self._cats = list(cand.observed_categories)
        if len(self._cats) < 2: self._cuts = set()
        else:
            total = sum(max(0, int(cnt)) for _lbl, cnt in self._cats)
            if total > 0:
                half, cum, cut_idx = 0.5 * total, 0, 0
                for i, (_lbl, cnt) in enumerate(self._cats[:-1]):
                    cum += max(0, int(cnt)); cut_idx = i
                    if cum >= half: break
                self._cuts = {max(0, min(cut_idx, len(self._cats) - 2))}
            else: self._cuts = {max(0, len(self._cats) // 2 - 1)}
        self.rebuild(keep_row=0)

    def rebuild(self, *, keep_row: int | None = None) -> None:
        self._syncing = True
        try:
            prev = self.table.currentRow() if keep_row is None else keep_row
            self.table.setRowCount(len(self._cats))
            pal = PALETTES[self._theme]
            accent_fg, cut_bg = QBrush(QColor(pal["ACCENT"])), QBrush(QColor(pal["ACCENT_SUBTLE"]))
            bold_font = QFont(); bold_font.setBold(True)
            grp_idx = 1
            for i, (label, cnt) in enumerate(self._cats):
                is_cut = i in self._cuts
                it_cat = QTableWidgetItem(label)
                it_n = QTableWidgetItem(str(cnt)); it_n.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                it_grp = QTableWidgetItem(f"B{grp_idx}"); it_grp.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                it_grp.setFont(bold_font); it_grp.setForeground(accent_fg)
                it_cut = QTableWidgetItem("")
                if i < len(self._cats) - 1:
                    it_cut.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
                    it_cut.setCheckState(Qt.CheckState.Checked if is_cut else Qt.CheckState.Unchecked)
                else:
                    it_cut.setFlags(Qt.ItemFlag.NoItemFlags)
                for col_i, it in enumerate((it_cat, it_n, it_grp, it_cut)):
                    if is_cut: it.setBackground(cut_bg)
                    self.table.setItem(i, col_i, it)
                if is_cut: grp_idx += 1
            if 0 <= prev < self.table.rowCount(): self.table.selectRow(prev)
        finally:
            self._syncing = False
        self._sync_buttons()

    def selected_boundary(self) -> int | None:
        """Return boundary index below the selected category row (REM-08)."""
        row = self.table.currentRow()
        if len(self._cats) < 2 or row < 0: return None
        return row if row < len(self._cats) - 1 else len(self._cats) - 2

    def _sync_buttons(self) -> None:
        bnd = self.selected_boundary()
        if bnd is None:
            self.btn_add_cut.setEnabled(False); self.btn_remove_cut.setEnabled(False); return
        active = bnd in self._cuts
        self.btn_add_cut.setEnabled(not active)
        self.btn_remove_cut.setEnabled(active and (not self._is_binary) and len(self._cuts) > 1)

    def _on_row_changed(self, *_args: object) -> None:
        if self._syncing: return
        self._syncing = True
        try: self._sync_buttons()
        finally: self._syncing = False

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._syncing or item.column() != 3: return
        r = item.row()
        if r >= len(self._cats) - 1: return
        if item.checkState() == Qt.CheckState.Checked:
            self._cuts = {r} if self._is_binary else (self._cuts | {r})
        elif (not self._is_binary) and len(self._cuts) > 1:
            self._cuts.discard(r)
        self.rebuild(keep_row=r); self.changed.emit()

    def add_cut(self) -> None:
        bnd = self.selected_boundary()
        if bnd is None or bnd in self._cuts: return
        self._cuts = {bnd} if self._is_binary else (self._cuts | {bnd})
        self.rebuild(); self.changed.emit()

    def remove_cut(self) -> None:
        bnd = self.selected_boundary()
        if bnd is None or bnd not in self._cuts or self._is_binary or len(self._cuts) <= 1: return
        self._cuts.discard(bnd)
        self.rebuild(); self.changed.emit()

    def _on_double_click(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._cats) - 1:
            self.table.selectRow(row)
            self.remove_cut() if row in self._cuts else self.add_cut()

    def groups(self) -> list[list[str]]:
        if not self._cats: return []
        out: list[list[str]] = []
        start = 0
        for c in sorted(self._cuts):
            out.append([self._cats[i][0] for i in range(start, c + 1)]); start = c + 1
        out.append([self._cats[i][0] for i in range(start, len(self._cats))])
        return out

    def retheme(self, theme: str) -> None:
        self._theme = theme if theme in available_themes() else available_themes()[0]
        self.rebuild()

    def retranslate(self) -> None:
        self.btn_add_cut.setText(tr("iedit_btn_add_cut")); self.btn_remove_cut.setText(tr("iedit_btn_remove_cut"))
        self.table.setHorizontalHeaderLabels([
            tr("iedit_ord_col_category"), tr("iedit_ord_col_n"),
            tr("iedit_ord_col_group"), tr("iedit_ord_col_cut_below"),
        ])
        self.rebuild()


class _NominalGroupList(QListWidget):
    """Drag-and-drop QListWidget for one nominal category group."""

    def __init__(self, on_drop: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_drop = on_drop
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True); self.setAcceptDrops(True); self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setMinimumWidth(140); self.setMinimumHeight(110)

    def dropEvent(self, event) -> None:  # type: ignore[override]
        super().dropEvent(event)
        QTimer.singleShot(0, self._on_drop)


class NominalSplitEditor(QWidget):
    """Multi-column nominal group editor with live coverage guard (REM-09)."""

    changed = Signal()

    def __init__(self, is_binary: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._is_binary = is_binary
        self._syncing = False
        self._cats: list[tuple[str, int]] = []
        self.group_lists: list[_NominalGroupList] = []
        self._headers: list[QLabel] = []
        self._active_idx = 0

        lay = QVBoxLayout(self); lay.setContentsMargins(0, 4, 0, 4); lay.setSpacing(6)
        bar = QHBoxLayout()
        self.btn_new = QPushButton(self); self.btn_new.setObjectName("btnNominalNewGroup"); self.btn_new.setAutoDefault(False)
        self.btn_new.clicked.connect(self.new_group)
        self.btn_delete = QPushButton(self); self.btn_delete.setObjectName("btnNominalDeleteGroup"); self.btn_delete.setAutoDefault(False)
        self.btn_delete.clicked.connect(self.delete_group)
        self.btn_left = QPushButton(self); self.btn_left.setObjectName("btnNominalMoveLeft"); self.btn_left.setAutoDefault(False)
        self.btn_left.clicked.connect(lambda: self.move_selected(-1))
        self.btn_right = QPushButton(self); self.btn_right.setObjectName("btnNominalMoveRight"); self.btn_right.setAutoDefault(False)
        self.btn_right.clicked.connect(lambda: self.move_selected(1))
        self.lbl_coverage = QLabel(self); self.lbl_coverage.setObjectName("lblNominalCoverage")
        for b in (self.btn_new, self.btn_delete, self.btn_left, self.btn_right): bar.addWidget(b)
        bar.addStretch(1); bar.addWidget(self.lbl_coverage); lay.addLayout(bar)

        scroll = QScrollArea(self); scroll.setWidgetResizable(True)
        host = QWidget(scroll); self._cols_lay = QHBoxLayout(host)
        self._cols_lay.setContentsMargins(4, 4, 4, 4); self._cols_lay.setSpacing(8)
        scroll.setWidget(host); lay.addWidget(scroll, 1)

    def load(self, cand: NodeCandidateDTO) -> None:
        self._cats = list(cand.observed_categories)
        self.group_lists, self._headers, self._active_idx = [], [], 0
        _clear_layout(self._cols_lay)
        for _ in range(2):
            self._append_column()
        mid = max(1, len(self._cats) // 2)
        for i, (label, _cnt) in enumerate(self._cats):
            self.group_lists[0 if i < mid else 1].addItem(QListWidgetItem(label))
        self.sync_controls()

    def _append_column(self) -> None:
        idx = len(self.group_lists)
        col = QFrame(self); col.setObjectName("nominalGroupColumn"); col.setFrameShape(QFrame.Shape.StyledPanel)
        clay = QVBoxLayout(col); clay.setContentsMargins(6, 6, 6, 6); clay.setSpacing(4)
        hdr = QLabel(tr("iedit_nom_group_fmt").format(n=idx + 1), col)
        lst = _NominalGroupList(self._on_mutated, col)
        lst.setObjectName(f"listNominalGroup_{idx}")
        lst.itemSelectionChanged.connect(lambda: self._on_list_focus(lst))
        lst.currentRowChanged.connect(lambda _r: self._on_list_focus(lst))
        clay.addWidget(hdr); clay.addWidget(lst, 1)
        self._headers.append(hdr); self.group_lists.append(lst); self._cols_lay.addWidget(col, 1)

    def _on_list_focus(self, lst: _NominalGroupList) -> None:
        if self._syncing or lst not in self.group_lists: return
        self._active_idx = self.group_lists.index(lst)
        if lst.selectedItems():
            self._syncing = True
            try:
                for other in self.group_lists:
                    if other is not lst: other.clearSelection()
            finally: self._syncing = False
        self.sync_controls()

    def _on_mutated(self) -> None:
        if not self._syncing: self.sync_controls(); self.changed.emit()

    def new_group(self) -> None:
        if not self._is_binary: self._append_column(); self.sync_controls(); self.changed.emit()

    def _find_deletable_empty_index(self) -> int | None:
        if self._is_binary or len(self.group_lists) <= 2: return None
        if 0 <= self._active_idx < len(self.group_lists) and self.group_lists[self._active_idx].count() == 0:
            return self._active_idx
        return next((i for i in range(len(self.group_lists) - 1, -1, -1) if self.group_lists[i].count() == 0), None)

    def delete_group(self) -> None:
        if (idx := self._find_deletable_empty_index()) is None: return
        self.group_lists.pop(idx); self._headers.pop(idx)
        if (it := self._cols_lay.takeAt(idx)) is not None and (w := it.widget()) is not None: w.deleteLater()
        for i, (h, l) in enumerate(zip(self._headers, self.group_lists)):
            h.setText(tr("iedit_nom_group_fmt").format(n=i + 1)); l.setObjectName(f"listNominalGroup_{i}")
        self._active_idx = min(idx, len(self.group_lists) - 1)
        self.sync_controls(); self.changed.emit()

    def move_selected(self, delta: int) -> None:
        src_i, dst_i = self._active_idx, self._active_idx + delta
        if not (0 <= src_i < len(self.group_lists) and 0 <= dst_i < len(self.group_lists)): return
        src, dst = self.group_lists[src_i], self.group_lists[dst_i]
        selected = src.selectedItems()
        if not selected: return
        self._syncing = True
        try:
            for it in selected:
                if (taken := src.takeItem(src.row(it))) is not None: dst.addItem(taken)
            self._active_idx = dst_i
        finally:
            self._syncing = False
        self.sync_controls(); self.changed.emit()

    def groups(self) -> list[list[str]]:
        return [[lst.item(r).text() for r in range(lst.count())] for lst in self.group_lists]

    def validation_error(self) -> str | None:
        expected, grps = [lbl for lbl, _ in self._cats], self.groups()
        assigned = [lbl for g in grps for lbl in g]
        missing = [lbl for lbl in expected if lbl not in assigned]
        if missing: return tr("iedit_nom_unassigned_fmt").format(n=len(missing))
        if len(assigned) != len(set(assigned)): return tr("iedit_nom_duplicate_err")
        if any(len(g) == 0 for g in grps): return tr("iedit_nom_empty_group_err")
        if self._is_binary and len(grps) != 2: return tr("iedit_nom_arity_binary_err")
        return tr("iedit_nom_arity_multi_err") if len(grps) < 2 else None

    def sync_controls(self) -> None:
        n_grp = len(self.group_lists)
        idx = max(0, min(self._active_idx, n_grp - 1)) if n_grp else 0
        self._active_idx = idx
        cur = self.group_lists[idx] if n_grp else None
        has_sel = bool(cur and cur.selectedItems())
        self.btn_new.setEnabled(not self._is_binary)
        self.btn_delete.setEnabled(self._find_deletable_empty_index() is not None)
        self.btn_left.setEnabled(has_sel and idx > 0)
        self.btn_right.setEnabled(has_sel and idx < n_grp - 1)
        expected = {lbl for lbl, _ in self._cats}
        n_miss = len(expected - {lbl for g in self.groups() for lbl in g})
        if n_miss == 0 and expected:
            self.lbl_coverage.setText(tr("iedit_nom_cov_complete")); self.lbl_coverage.setProperty("state", "ok")
        else:
            self.lbl_coverage.setText(tr("iedit_nom_unassigned_fmt").format(n=n_miss)); self.lbl_coverage.setProperty("state", "warn")

    def retheme(self, theme: str) -> None:
        self.btn_left.setIcon(load_icon("move-one-left", theme=theme))
        self.btn_right.setIcon(load_icon("move-one-right", theme=theme))

    def retranslate(self) -> None:
        self.btn_new.setText(tr("iedit_btn_new_group")); self.btn_delete.setText(tr("iedit_btn_delete_group"))
        self.btn_left.setText(tr("iedit_btn_move_left")); self.btn_right.setText(tr("iedit_btn_move_right"))
        for i, hdr in enumerate(self._headers): hdr.setText(tr("iedit_nom_group_fmt").format(n=i + 1))
        self.sync_controls()
