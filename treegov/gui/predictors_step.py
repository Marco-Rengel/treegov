"""Step 3 of 5 in ModelWizard: Predictors selection and CHAID Intervals (Layer L2).

Architectural contract (docs/8.0.c section 4, DEC-02, REM-07, EXT-03):
- Pure Layer L2 QWizardPage: zero treegov.core, numpy, pandas, or scipy imports.
- Supports ``Custom`` (default, all eligible columns start on the left) and
  ``All others`` dual-list selection with ExtendedSelection multi-move and
  double-click transfer.
- ``Intervals...`` enabled ONLY for CHAID / CHAID_EXHAUSTIVE with a CONTINUOUS
  predictor highlighted -> opens ``IntervalsDialog``.
- Shared pure validator ``validate_algorithm_target(...)`` executed both in
  ``validatePage()`` (Next) and ``ModelWizard.accept()`` (Finish) (DEC-02).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
    QWizardPage,
)

from treegov.gui.advanced_options_dialog import SUPPORTED_ENGINES
from treegov.gui.i18n import tr
from treegov.gui.icons import load_icon
from treegov.gui.intervals_dialog import IntervalsDialog
from treegov.gui.theme import available_themes

__all__ = [
    "PredictorsStep",
    "validate_algorithm_target",
]

_DEFAULT_THEME: str = available_themes()[0]

_TYPE_ICON_MAP: dict[str, str] = {
    "CONTINUOUS": "type-continuous",
    "ORDINAL": "type-ordinal",
    "NOMINAL": "type-nominal",
}


def validate_algorithm_target(
    engine: str,
    target: str | None,
    target_level: str | None,
    predictors: Sequence[str],
    *,
    n_classes: int = 2,
    weight_col: str | None = None,
    population_col: str | None = None,
) -> list[str]:
    """Single shared pure validator for Next and Finish (DEC-02).

    Returns a list of localized error messages (empty list means valid).
    """
    errors: list[str] = []
    norm_engine = str(engine).strip().upper()
    norm_level = "" if target_level is None else str(target_level).strip().upper()

    if norm_engine not in SUPPORTED_ENGINES:
        errors.append(f"Unsupported engine: {engine!r}")

    if not target:
        errors.append(tr("wiz2_s2_err_no_target"))
    elif norm_level == "CONTINUOUS":
        if norm_engine == "QUEST":
            errors.append(tr("wiz2_s2_err_quest_cont"))
        else:
            errors.append(tr("wiz2_s2_err_cont_target"))
    elif n_classes < 2:
        if norm_engine == "QUEST":
            errors.append(tr("wiz2_s2_err_quest_cont"))
        else:
            errors.append(tr("wiz2_s2_err_cont_target"))

    pred_list = [str(p) for p in predictors]
    if not pred_list:
        errors.append(tr("wiz2_s2_err_no_pred"))

    reserved = {col for col in (target, weight_col, population_col) if col}
    if any(p in reserved for p in pred_list):
        errors.append(tr("wiz2_s2_err_overlap"))

    return errors


class PredictorsStep(QWizardPage):
    """Step 3 of 5: All-others / Custom predictor selection and CHAID Intervals."""

    predictors_changed = Signal()

    def __init__(
        self,
        *,
        quantile_provider: Callable[[str, int], Sequence[float]] | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._quantile_provider: Callable[[str, int], Sequence[float]] | None = (
            quantile_provider
        )
        self._theme: str = theme
        self._engine: str = "CRT"
        self._columns: tuple[str, ...] = ()
        self._types: dict[str, str] = {}
        self._column_profiles: dict[str, dict[str, object]] = {}
        self._target: str | None = None
        self._target_level: str | None = None
        self._n_classes: int = 2
        self._weight_col: str | None = None
        self._population_col: str | None = None
        self._custom_intervals: dict[str, list[float]] = {}
        self._active_list: QListWidget | None = None
        self._syncing_selection: bool = False

        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()
        self._sync_mode_controls()
        self._update_intervals_button_state()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Predictor mode header: Custom (default) vs All others.
        mode_row = QHBoxLayout()
        self._lbl_mode = QLabel()
        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)

        self._rb_all_others = QRadioButton()
        self._rb_all_others.setObjectName("rbPredictorsAll")
        self._rb_custom = QRadioButton()
        self._rb_custom.setObjectName("rbPredictorsCustom")
        self._mode_group.addButton(self._rb_all_others)
        self._mode_group.addButton(self._rb_custom)
        self._rb_custom.setChecked(True)

        mode_row.addWidget(self._lbl_mode)
        mode_row.addWidget(self._rb_all_others)
        mode_row.addWidget(self._rb_custom)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)

        # Dual predictor lists with ExtendedSelection and double-click transfer.
        lists_row = QHBoxLayout()

        left_box = QVBoxLayout()
        self._lbl_available = QLabel()
        self._lst_available = QListWidget()
        self._lst_available.setObjectName("lstAvailable")
        self._lst_available.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self._lst_available.currentItemChanged.connect(
            lambda cur, _p: self._on_list_selection_active(
                self._lst_available, self._lst_selected, cur
            )
        )
        self._lst_available.itemClicked.connect(
            lambda item: self._on_list_selection_active(
                self._lst_available, self._lst_selected, item
            )
        )
        self._lst_available.itemSelectionChanged.connect(
            lambda: self._on_list_selection_changed(
                self._lst_available, self._lst_selected
            )
        )
        self._lst_available.itemDoubleClicked.connect(self._on_available_double_clicked)
        left_box.addWidget(self._lbl_available)
        left_box.addWidget(self._lst_available)
        lists_row.addLayout(left_box, 1)

        btns = QVBoxLayout()
        self._btn_add = QPushButton()
        self._btn_add.setObjectName("btnMoveOneRight")
        self._btn_add_all = QPushButton()
        self._btn_add_all.setObjectName("btnMoveAllRight")
        self._btn_remove = QPushButton()
        self._btn_remove.setObjectName("btnMoveOneLeft")
        self._btn_remove_all = QPushButton()
        self._btn_remove_all.setObjectName("btnMoveAllLeft")
        for btn in (
            self._btn_add,
            self._btn_add_all,
            self._btn_remove,
            self._btn_remove_all,
        ):
            btns.addWidget(btn)
        btns.addStretch(1)
        lists_row.addLayout(btns)

        right_box = QVBoxLayout()
        self._lbl_selected = QLabel()
        self._lst_selected = QListWidget()
        self._lst_selected.setObjectName("lstSelected")
        self._lst_selected.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self._lst_selected.currentItemChanged.connect(
            lambda cur, _p: self._on_list_selection_active(
                self._lst_selected, self._lst_available, cur
            )
        )
        self._lst_selected.itemClicked.connect(
            lambda item: self._on_list_selection_active(
                self._lst_selected, self._lst_available, item
            )
        )
        self._lst_selected.itemSelectionChanged.connect(
            lambda: self._on_list_selection_changed(
                self._lst_selected, self._lst_available
            )
        )
        self._lst_selected.itemDoubleClicked.connect(self._on_selected_double_clicked)
        right_box.addWidget(self._lbl_selected)
        right_box.addWidget(self._lst_selected)
        lists_row.addLayout(right_box, 1)

        layout.addLayout(lists_row, 1)

        self._lbl_hint = QLabel()
        self._lbl_hint.setObjectName("lblPredictorsHint")
        self._lbl_hint.setProperty("role", "secondary")
        self._lbl_hint.setWordWrap(True)
        layout.addWidget(self._lbl_hint)

        # Action bar: Intervals... (CHAID / Exhaustive CHAID + Continuous only).
        actions_row = QHBoxLayout()
        self._btn_intervals = QPushButton()
        self._btn_intervals.setObjectName("btnIntervals")
        self._btn_intervals.clicked.connect(self._on_open_intervals)
        actions_row.addWidget(self._btn_intervals)
        actions_row.addStretch(1)
        layout.addLayout(actions_row)

        # Inline validation error label.
        self._lbl_error = QLabel()
        self._lbl_error.setObjectName("lblStep3Error")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        self._rb_all_others.toggled.connect(self._on_mode_toggled)
        self._rb_custom.toggled.connect(self._on_mode_toggled)
        self._btn_add.clicked.connect(
            lambda: self._move(to_available=False, all_items=False)
        )
        self._btn_add_all.clicked.connect(
            lambda: self._move(to_available=False, all_items=True)
        )
        self._btn_remove.clicked.connect(
            lambda: self._move(to_available=True, all_items=False)
        )
        self._btn_remove_all.clicked.connect(
            lambda: self._move(to_available=True, all_items=True)
        )

    # --- Synchronization from Steps 1 & 2 ---------------------------------

    def set_engine(self, engine: str) -> None:
        """Update active engine from Step 1 and refresh Intervals eligibility."""
        self._engine = str(engine).strip().upper()
        self._refresh_predictor_labels()
        self._update_intervals_button_state()
        self._clear_error()

    def merge_custom_intervals(
        self, intervals: Mapping[str, Sequence[float]] | None
    ) -> None:
        """Merge staged CHAID custom intervals from Step 2 Define Variable dialog."""
        if not isinstance(intervals, Mapping):
            return
        for col, cuts in intervals.items():
            if cuts:
                self._custom_intervals[str(col)] = [float(x) for x in cuts]
            else:
                self._custom_intervals.pop(str(col), None)
        self._refresh_predictor_labels()

    def _valid_predictor_columns(self) -> list[str]:
        excluded = {
            c for c in (self._target, self._weight_col, self._population_col) if c
        }
        return [
            col
            for col in self._columns
            if col in self._types and col not in excluded
        ]

    def sync_from_step2(
        self,
        *,
        columns: Sequence[str],
        effective_types: Mapping[str, str],
        column_profiles: Mapping[str, Mapping[str, object]],
        target: str | None,
        target_level: str | None,
        n_classes: int,
        weight_col: str | None,
        population_col: str | None,
    ) -> None:
        """Synchronize available/selected predictors with Step 2 metadata."""
        self._columns = tuple(str(c) for c in columns)
        self._types = {str(k): str(v).upper() for k, v in effective_types.items()}
        self._column_profiles = {
            str(k): dict(v) for k, v in column_profiles.items()
        }
        self._target = target
        self._target_level = target_level
        self._n_classes = int(n_classes)
        self._weight_col = weight_col
        self._population_col = population_col

        valid_cols = self._valid_predictor_columns()
        valid_set = set(valid_cols)

        if self._rb_all_others.isChecked():
            self._lst_available.clear()
            self._lst_selected.clear()
            for col in valid_cols:
                self._lst_selected.addItem(self._make_predictor_item(col))
        else:
            prev_selected = [
                col for col in self.selected_predictors() if col in valid_set
            ]
            prev_set = set(prev_selected)
            self._lst_selected.clear()
            for col in prev_selected:
                self._lst_selected.addItem(self._make_predictor_item(col))
            self._lst_available.clear()
            for col in valid_cols:
                if col not in prev_set:
                    self._lst_available.addItem(self._make_predictor_item(col))

        self._sync_mode_controls()
        self._update_intervals_button_state()
        self._clear_error()
        self.completeChanged.emit()

    def _format_predictor_label(self, col: str) -> str:
        """Format display label, appending custom-intervals marker when active."""
        if (
            self._engine in ("CHAID", "CHAID_EXHAUSTIVE")
            and col in self._custom_intervals
            and self._types.get(col) == "CONTINUOUS"
        ):
            return tr("wiz2_s3_intervals_marker_fmt").format(col=col)
        return col

    def _refresh_predictor_labels(self) -> None:
        """Refresh display labels across both lists while preserving raw UserRole."""
        for lst in (self._lst_available, self._lst_selected):
            for idx in range(lst.count()):
                item = lst.item(idx)
                if item is None:
                    continue
                col = str(item.data(Qt.ItemDataRole.UserRole))
                item.setText(self._format_predictor_label(col))

    def _make_predictor_item(self, col: str) -> QListWidgetItem:
        ptype = self._types.get(col, "CONTINUOUS")
        item = QListWidgetItem(self._format_predictor_label(col))
        icon_name = _TYPE_ICON_MAP.get(ptype, "type-continuous")
        item.setIcon(load_icon(icon_name, theme=self._theme))
        item.setToolTip(ptype)
        item.setData(Qt.ItemDataRole.UserRole, col)
        return item

    def _sync_mode_controls(self) -> None:
        is_custom = self._rb_custom.isChecked()
        for widget in (
            self._lbl_available,
            self._lst_available,
            self._btn_add,
            self._btn_add_all,
            self._btn_remove,
            self._btn_remove_all,
            self._lbl_selected,
            self._lst_selected,
        ):
            widget.setEnabled(is_custom)
        self._lbl_hint.setVisible(is_custom)

    def _on_mode_toggled(self, checked: bool) -> None:
        if not checked:
            return
        if self._rb_all_others.isChecked():
            valid_cols = self._valid_predictor_columns()
            self._lst_available.clear()
            self._lst_selected.clear()
            for col in valid_cols:
                self._lst_selected.addItem(self._make_predictor_item(col))
        self._sync_mode_controls()
        self._update_intervals_button_state()
        self._clear_error()
        self.predictors_changed.emit()
        self.completeChanged.emit()

    def _on_list_selection_active(
        self,
        src: QListWidget,
        other: QListWidget,
        item: QListWidgetItem | None,
    ) -> None:
        if self._syncing_selection:
            return
        if item is not None:
            self._syncing_selection = True
            try:
                other.clearSelection()
                other.setCurrentItem(None)
                self._active_list = src
            finally:
                self._syncing_selection = False
        self._update_intervals_button_state()

    def _on_list_selection_changed(
        self, src: QListWidget, other: QListWidget
    ) -> None:
        if self._syncing_selection:
            return
        selected = src.selectedItems()
        if selected:
            self._syncing_selection = True
            try:
                other.clearSelection()
                other.setCurrentItem(None)
                if src.currentItem() not in selected:
                    src.setCurrentItem(selected[0])
                self._active_list = src
            finally:
                self._syncing_selection = False
        self._update_intervals_button_state()

    def _on_available_double_clicked(self, item: QListWidgetItem) -> None:
        if not self._rb_custom.isChecked():
            return
        row = self._lst_available.row(item)
        if row >= 0:
            moved = self._lst_available.takeItem(row)
            if moved is not None:
                self._lst_selected.addItem(moved)
                self._select_moved_items(self._lst_selected, self._lst_available, [moved])
            self._after_move()

    def _on_selected_double_clicked(self, item: QListWidgetItem) -> None:
        if not self._rb_custom.isChecked():
            return
        row = self._lst_selected.row(item)
        if row >= 0:
            moved = self._lst_selected.takeItem(row)
            if moved is not None:
                self._lst_available.addItem(moved)
                self._select_moved_items(self._lst_available, self._lst_selected, [moved])
            self._after_move()

    def _select_moved_items(
        self,
        dst: QListWidget,
        src: QListWidget,
        moved_items: list[QListWidgetItem],
    ) -> None:
        if not moved_items:
            return
        self._syncing_selection = True
        try:
            src.clearSelection()
            src.setCurrentItem(None)
            dst.clearSelection()
            for it in moved_items:
                it.setSelected(True)
            dst.setCurrentItem(moved_items[-1])
            self._active_list = dst
        finally:
            self._syncing_selection = False

    def _move(self, *, to_available: bool, all_items: bool) -> None:
        if not self._rb_custom.isChecked():
            return
        src = self._lst_selected if to_available else self._lst_available
        dst = self._lst_available if to_available else self._lst_selected
        moved: list[QListWidgetItem] = []
        if all_items:
            while src.count() > 0:
                it = src.takeItem(0)
                if it is not None:
                    dst.addItem(it)
                    moved.append(it)
        else:
            selected = src.selectedItems()
            if not selected and src.currentItem() is not None:
                selected = [src.currentItem()]
            rows = sorted((src.row(it) for it in selected), reverse=True)
            taken = [src.takeItem(r) for r in rows if r >= 0]
            for it in reversed(taken):
                if it is not None:
                    dst.addItem(it)
                    moved.append(it)
        self._select_moved_items(dst, src, moved)
        self._after_move()

    def _after_move(self) -> None:
        self._update_intervals_button_state()
        self._clear_error()
        self.predictors_changed.emit()
        self.completeChanged.emit()

    def _highlighted_predictor(self) -> str | None:
        if self._active_list is self._lst_available:
            ordered = (self._lst_available, self._lst_selected)
        elif self._active_list is self._lst_selected:
            ordered = (self._lst_selected, self._lst_available)
        elif self._lst_available.hasFocus():
            ordered = (self._lst_available, self._lst_selected)
        else:
            ordered = (self._lst_selected, self._lst_available)
        for lst in ordered:
            sel = lst.selectedItems()
            if sel:
                cur = lst.currentItem()
                chosen = cur if cur in sel else sel[0]
                return str(chosen.data(Qt.ItemDataRole.UserRole))
        for lst in ordered:
            item = lst.currentItem()
            if item is not None:
                return str(item.data(Qt.ItemDataRole.UserRole))
        return None

    def _update_intervals_button_state(self) -> None:
        pred = self._highlighted_predictor()
        is_chaid = self._engine in ("CHAID", "CHAID_EXHAUSTIVE")
        is_cont = pred is not None and self._types.get(pred) == "CONTINUOUS"
        self._btn_intervals.setEnabled(is_chaid and is_cont)

    def _on_open_intervals(self) -> None:
        pred = self._highlighted_predictor()
        if pred is None or self._types.get(pred) != "CONTINUOUS":
            return
        prof = self._column_profiles.get(pred, {})
        n_dist = prof.get("n_unique")
        n_distinct = (
            int(n_dist)
            if isinstance(n_dist, int) and not isinstance(n_dist, bool)
            else None
        )
        raw_min = prof.get("min_val")
        raw_max = prof.get("max_val")
        min_val = (
            float(raw_min)
            if isinstance(raw_min, (int, float)) and not isinstance(raw_min, bool)
            else None
        )
        max_val = (
            float(raw_max)
            if isinstance(raw_max, (int, float)) and not isinstance(raw_max, bool)
            else None
        )
        col_provider = (
            (lambda k, c=pred: self._quantile_provider(c, k))
            if self._quantile_provider is not None
            else None
        )
        dlg = IntervalsDialog(
            pred,
            n_distinct=n_distinct,
            initial_cutpoints=self._custom_intervals.get(pred),
            quantile_provider=col_provider,
            min_val=min_val,
            max_val=max_val,
            theme=self._theme,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            cuts = dlg.cutpoints()
            if cuts is None:
                self._custom_intervals.pop(pred, None)
            else:
                self._custom_intervals[pred] = cuts
            self._refresh_predictor_labels()
            self.predictors_changed.emit()

    # --- Public API & validation ------------------------------------------

    def is_all_others_mode(self) -> bool:
        return self._rb_all_others.isChecked()

    def selected_predictors(self) -> list[str]:
        return [
            str(self._lst_selected.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self._lst_selected.count())
        ]

    def select_predictors(self, names: Sequence[str]) -> None:
        """Switch to Custom mode and select exactly the named valid predictors."""
        self._rb_custom.blockSignals(True)
        self._rb_all_others.blockSignals(True)
        self._rb_custom.setChecked(True)
        self._rb_custom.blockSignals(False)
        self._rb_all_others.blockSignals(False)
        self._sync_mode_controls()

        valid_cols = self._valid_predictor_columns()
        valid_set = set(valid_cols)
        chosen: list[str] = []
        seen: set[str] = set()
        for raw_name in names:
            name = str(raw_name)
            if name in valid_set and name not in seen:
                chosen.append(name)
                seen.add(name)

        self._lst_selected.clear()
        for col in chosen:
            self._lst_selected.addItem(self._make_predictor_item(col))

        self._lst_available.clear()
        for col in valid_cols:
            if col not in seen:
                self._lst_available.addItem(self._make_predictor_item(col))

        self._update_intervals_button_state()
        self._clear_error()
        self.predictors_changed.emit()
        self.completeChanged.emit()

    def custom_intervals(self) -> dict[str, list[float]] | None:
        if self._engine not in ("CHAID", "CHAID_EXHAUSTIVE"):
            return None
        selected_set = set(self.selected_predictors())
        filtered = {
            col: list(cuts)
            for col, cuts in self._custom_intervals.items()
            if col in selected_set and self._types.get(col) == "CONTINUOUS"
        }
        return filtered or None

    def validation_errors(self) -> list[str]:
        """Run the single shared validator (DEC-02)."""
        return validate_algorithm_target(
            self._engine,
            self._target,
            self._target_level,
            self.selected_predictors(),
            n_classes=self._n_classes,
            weight_col=self._weight_col,
            population_col=self._population_col,
        )

    def _clear_error(self) -> None:
        self._lbl_error.setVisible(False)
        self._lbl_error.setText("")

    def validatePage(self) -> bool:
        """Enforce shared validator on Next (DEC-02)."""
        errors = self.validation_errors()
        if errors:
            self._lbl_error.setText("\n".join(errors))
            self._lbl_error.setVisible(True)
            return False
        self._clear_error()
        return True

    def isComplete(self) -> bool:
        return len(self.selected_predictors()) >= 1

    # --- Theme & i18n -----------------------------------------------------

    def _refresh_icons(self) -> None:
        self._btn_add.setIcon(load_icon("move-one-right", theme=self._theme))
        self._btn_add_all.setIcon(load_icon("move-all-right", theme=self._theme))
        self._btn_remove.setIcon(load_icon("move-one-left", theme=self._theme))
        self._btn_remove_all.setIcon(load_icon("move-all-left", theme=self._theme))
        self._btn_intervals.setIcon(load_icon("define-split", theme=self._theme))

        for lst in (self._lst_available, self._lst_selected):
            for idx in range(lst.count()):
                item = lst.item(idx)
                col = str(item.data(Qt.ItemDataRole.UserRole))
                ptype = self._types.get(col, "CONTINUOUS")
                item.setIcon(
                    load_icon(
                        _TYPE_ICON_MAP.get(ptype, "type-continuous"),
                        theme=self._theme,
                    )
                )

    def retheme(self, theme: str) -> None:
        """Reload all icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all visible strings for the active language."""
        self.setTitle(tr("wiz2_s3_pred_title"))
        self.setSubTitle(tr("wiz2_s3_pred_subtitle"))
        self._lbl_mode.setText(tr("wiz2_s3_pred_mode_label"))
        self._rb_all_others.setText(tr("wiz2_s3_pred_all_others"))
        self._rb_custom.setText(tr("wiz2_s3_pred_custom"))
        self._lbl_available.setText(tr("step2_available"))
        self._lbl_selected.setText(tr("step2_selected"))
        self._lbl_hint.setText(tr("step2_hint_min_one"))
        self._btn_add.setToolTip(tr("step2_btn_move_one"))
        self._btn_add_all.setToolTip(tr("step2_btn_move_all"))
        self._btn_remove.setToolTip(tr("step2_btn_move_back_one"))
        self._btn_remove_all.setToolTip(tr("step2_btn_move_back_all"))
        self._btn_intervals.setText(tr("wiz2_s2_btn_intervals"))
        self._btn_intervals.setToolTip(tr("wiz2_s2_intervals_tip"))
        self._refresh_predictor_labels()
