"""Step 2 of 5 in ModelWizard: Data summary, Target, Roles, and REM-16 review (Layer L2).

Architectural contract (docs/8.0.c section 4.2, DEC-17, REM-16):
- Pure Layer L2 QWizardPage: zero treegov.core, numpy, pandas, or scipy imports.
- Receives dataset metadata and optional target/population profiles as plain
  Python mappings.
- Pins the selected Target column to Row 1 of the variables overview table.
- Enforces mutual exclusion across Target, Weight, and Population selectors.
- Displays inline non-blocking WCAG AA amber alerts (severity='warn') for
  invalid weight, population NaN values, REM-16 low-cardinality integers,
  continuous/high-cardinality targets (>20 classes), and majority-class choice.
- Keeps ``weight_col`` enabled for all 4 engines including QUEST (DEC-17).
- Opens ``DefineVariableDialog`` to update per-column measurement-level overrides.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QWizardPage,
)

from treegov.gui.define_variable_dialog import DefineVariableDialog
from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import (
    InferredTypeLiteral,
    MeasurementLevelLiteral,
    VariableProfileDTO,
    VariableRoleLiteral,
)

__all__ = [
    "DataVariablesStep",
    "LOW_CARDINALITY_THRESHOLD",
    "MAX_TARGET_CLASSES",
    "PopulationValuesDialog",
]

LOW_CARDINALITY_THRESHOLD: int = 10
MAX_TARGET_CLASSES: int = 20
_DEFAULT_THEME: str = available_themes()[0]

_LEVEL_ICON_MAP: dict[str, str] = {
    "CONTINUOUS": "type-continuous",
    "ORDINAL": "type-ordinal",
    "NOMINAL": "type-nominal",
}
_LEVEL_I18N_MAP: dict[str, str] = {
    "CONTINUOUS": "wiz2_defvar_level_continuous",
    "ORDINAL": "wiz2_defvar_level_ordinal",
    "NOMINAL": "wiz2_defvar_level_nominal",
    "IGNORE": "wiz2_defvar_level_ignore",
}


def _localized_level(level: str) -> str:
    """Return localized display text for a canonical measurement level code."""
    key = _LEVEL_I18N_MAP.get(str(level).strip().upper())
    return tr(key) if key is not None else str(level)


class PopulationValuesDialog(QDialog):
    """Compact modal dialog to configure Population OK values (DEC-79)."""

    def __init__(
        self,
        column_name: str,
        entries: Sequence[tuple[str, int]],
        selected_values: Collection[str],
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._column_name = str(column_name)
        self._entries: tuple[tuple[str, int], ...] = tuple(
            (str(v), int(c)) for v, c in entries
        )
        self._selected: set[str] = {str(v) for v in selected_values}
        self._theme = theme
        self._updating = False

        self.setObjectName("populationValuesDialog")
        self.setModal(True)
        self.setMinimumSize(460, 380)
        self.resize(500, 420)
        self._build_ui()
        self._populate()
        self._update_counter()

    def _build_ui(self) -> None:
        self.setWindowTitle(f"{tr('wiz2_pop_dlg_title')} — {self._column_name}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)

        lbl_hint = QLabel(tr("wizard_population_ok_hint"), self)
        lbl_hint.setProperty("role", "secondary")
        lbl_hint.setWordWrap(True)
        lay.addWidget(lbl_hint)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self._edt_search = QLineEdit(self)
        self._edt_search.setObjectName("edtPopValuesSearch")
        self._edt_search.setClearButtonEnabled(True)
        self._edt_search.setPlaceholderText(tr("wiz2_pop_dlg_search_placeholder"))
        self._edt_search.textChanged.connect(self._apply_filter)

        self._btn_select_all = QPushButton(tr("wiz2_pop_dlg_select_all"), self)
        self._btn_select_all.setObjectName("btnPopSelectAll")
        self._btn_select_all.clicked.connect(self.select_all)

        self._btn_clear_all = QPushButton(tr("wiz2_pop_dlg_clear_all"), self)
        self._btn_clear_all.setObjectName("btnPopClearAll")
        self._btn_clear_all.clicked.connect(self.clear_all)

        bar.addWidget(self._edt_search, 1)
        bar.addWidget(self._btn_select_all)
        bar.addWidget(self._btn_clear_all)
        lay.addLayout(bar)

        self._tbl = QTableWidget(0, 3, self)
        self._tbl.setObjectName("tblPopulationValues")
        self._tbl.verticalHeader().setVisible(False)
        self._tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tbl.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._tbl.setAlternatingRowColors(True)
        self._tbl.setHorizontalHeaderLabels(
            [
                tr("wizard_population_ok_col_ok"),
                tr("wizard_population_ok_col_value"),
                tr("wizard_population_ok_col_count"),
            ]
        )
        hdr = self._tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._tbl.itemChanged.connect(self._on_item_changed)
        lay.addWidget(self._tbl, 1)

        footer = QHBoxLayout()
        self._lbl_counter = QLabel(self)
        self._lbl_counter.setObjectName("lblPopValuesCounter")
        self._lbl_counter.setProperty("role", "secondary")
        footer.addWidget(self._lbl_counter, 1)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        if (ok_btn := self._buttons.button(QDialogButtonBox.StandardButton.Ok)) is not None:
            ok_btn.setProperty("primary", True)
            if (st := ok_btn.style()) is not None:
                st.unpolish(ok_btn)
                st.polish(ok_btn)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        footer.addWidget(self._buttons)
        lay.addLayout(footer)

    def _populate(self) -> None:
        self._updating = True
        try:
            self._tbl.setRowCount(len(self._entries))
            for idx, (val, cnt) in enumerate(self._entries):
                chk_item = QTableWidgetItem()
                chk_item.setData(Qt.ItemDataRole.UserRole, val)
                chk_item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
                )
                chk_item.setCheckState(
                    Qt.CheckState.Checked
                    if val in self._selected
                    else Qt.CheckState.Unchecked
                )
                val_item = QTableWidgetItem(val)
                val_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                cnt_item = QTableWidgetItem(f"{cnt:,}")
                cnt_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                cnt_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                self._tbl.setItem(idx, 0, chk_item)
                self._tbl.setItem(idx, 1, val_item)
                self._tbl.setItem(idx, 2, cnt_item)
        finally:
            self._updating = False

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating or item.column() != 0:
            return
        val = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if item.checkState() == Qt.CheckState.Checked:
            self._selected.add(val)
        else:
            self._selected.discard(val)
        self._update_counter()

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().casefold()
        for row in range(self._tbl.rowCount()):
            val_item = self._tbl.item(row, 1)
            val_txt = val_item.text().casefold() if val_item is not None else ""
            self._tbl.setRowHidden(row, bool(needle) and needle not in val_txt)

    def select_all(self) -> None:
        self._updating = True
        try:
            for row in range(self._tbl.rowCount()):
                if self._tbl.isRowHidden(row):
                    continue
                it = self._tbl.item(row, 0)
                if it is not None:
                    it.setCheckState(Qt.CheckState.Checked)
                    self._selected.add(str(it.data(Qt.ItemDataRole.UserRole) or ""))
        finally:
            self._updating = False
        self._update_counter()

    def clear_all(self) -> None:
        self._updating = True
        try:
            for row in range(self._tbl.rowCount()):
                if self._tbl.isRowHidden(row):
                    continue
                it = self._tbl.item(row, 0)
                if it is not None:
                    it.setCheckState(Qt.CheckState.Unchecked)
                    self._selected.discard(str(it.data(Qt.ItemDataRole.UserRole) or ""))
        finally:
            self._updating = False
        self._update_counter()

    def _update_counter(self) -> None:
        self._lbl_counter.setText(
            tr("wiz2_pop_dlg_counter_fmt").format(
                sel=len(self._selected), total=len(self._entries)
            )
        )

    def selected_values(self) -> tuple[str, ...]:
        """Return checked values preserving original display order."""
        return tuple(val for val, _cnt in self._entries if val in self._selected)


def _to_native_class_key(raw: object) -> int | float | str:
    """Normalize a class key (including duck-typed scalars) to native Python."""
    val = raw.item() if hasattr(raw, "item") and callable(raw.item) else raw
    if isinstance(val, int) and not isinstance(val, bool):
        return int(val)
    if isinstance(val, float):
        return float(val)
    return str(val)


def _normalize_target_info(
    raw: Mapping[object, object],
) -> tuple[tuple[object, ...], dict[object, int], object]:
    """Accept both structured target profiles and flat ``{val: count}`` dicts."""
    is_struct = "classes" in raw and isinstance(raw.get("counts"), Mapping)
    raw_counts: Mapping[object, object] = raw["counts"] if is_struct else raw  # type: ignore[assignment]
    explicit_default = raw.get("default_interest") if is_struct else None

    counts: dict[object, int] = {}
    for raw_k, raw_v in raw_counts.items():
        if isinstance(raw_v, (int, float)) and not isinstance(raw_v, bool):
            counts[_to_native_class_key(raw_k)] = int(raw_v)

    if not counts:
        return (), {}, None

    try:
        ordered: tuple[object, ...] = tuple(sorted(counts.keys()))  # type: ignore[type-var]
    except TypeError:
        ordered = tuple(sorted(counts.keys(), key=str))

    if explicit_default is not None:
        norm_def = _to_native_class_key(explicit_default)
        default_interest: object = norm_def if norm_def in counts else ordered[-1]
    else:
        min_cnt = min(counts.values())
        default_interest = [cls for cls in ordered if counts[cls] == min_cnt][-1]
    return ordered, counts, default_interest


class DataVariablesStep(QWizardPage):
    """Step 1: Dataset summary, Target, class of interest, weights, and variables."""

    target_changed = Signal()
    spec_changed = Signal()
    weight_changed = Signal()

    def __init__(
        self,
        dataset_meta: Mapping[str, object],
        *,
        target_profiles: Mapping[str, Mapping[str, object]] | None = None,
        target_provider: Callable[[str], Mapping[str, object]] | None = None,
        weight_validator: Callable[[str], bool] | None = None,
        population_profiles: Mapping[str, Mapping[str, object]] | None = None,
        population_provider: Callable[[str], Mapping[str, object]] | None = None,
        quantile_provider: Callable[[str, int], Sequence[float]] | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        raw_cols = dataset_meta.get("columns", ())
        columns = tuple(str(c) for c in raw_cols) if isinstance(raw_cols, (list, tuple)) else ()
        if not columns:
            raise ValueError("dataset_meta must include a non-empty 'columns' sequence")

        raw_types = dataset_meta.get("types", {})
        types_map: dict[str, str] = {}
        if isinstance(raw_types, Mapping):
            for col in columns:
                types_map[col] = str(raw_types.get(col, "CONTINUOUS")).strip().upper()
        else:
            for col in columns:
                types_map[col] = "CONTINUOUS"

        raw_profiles = dataset_meta.get("column_profiles", {})
        profiles_map: dict[str, dict[str, object]] = {}
        if isinstance(raw_profiles, Mapping):
            for col, prof in raw_profiles.items():
                if isinstance(prof, Mapping):
                    profiles_map[str(col)] = dict(prof)

        raw_filename = str(dataset_meta.get("filename", "dataset.csv"))
        self._filename: str = Path(raw_filename).name or "dataset.csv"
        self._n_rows: int = int(dataset_meta.get("n_rows", 0))
        self._columns: tuple[str, ...] = columns
        self._inferred_types: dict[str, str] = dict(types_map)
        self._type_overrides: dict[str, str] = dict(types_map)
        self._column_profiles: dict[str, dict[str, object]] = profiles_map

        self._target_profiles = target_profiles or {}
        self._target_provider = target_provider
        self._weight_validator = weight_validator
        self._population_profiles = population_profiles or {}
        self._population_provider = population_provider
        self._quantile_provider = quantile_provider
        self._engine: str = "CRT"
        self._custom_intervals: dict[str, list[float]] = {}
        self._theme: str = theme

        self._class_rows: list[dict[str, object]] = []
        self._interest_group: QButtonGroup | None = None
        self._updating_class_table: bool = False
        self._population_entries: list[tuple[str, int]] = []
        self._population_selected: set[str] = set()
        self._last_target: str = ""
        self._target_overflow_warning: bool = False

        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()
        self._refresh_variables_table()
        self._refresh_low_card_banner()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Dataset summary strip (logical filename only).
        self._lbl_dataset = QLabel()
        self._lbl_dataset.setObjectName("lblDatasetSummary")
        self._lbl_dataset.setProperty("role", "secondary")
        layout.addWidget(self._lbl_dataset)

        # Two-row role selectors (DEC-80): Target + Weight on Row 1; Population + OK Values on Row 2.
        selectors_grid = QGridLayout()
        selectors_grid.setContentsMargins(0, 0, 0, 0)
        selectors_grid.setHorizontalSpacing(10)
        selectors_grid.setVerticalSpacing(6)
        selectors_grid.setColumnStretch(1, 1)
        selectors_grid.setColumnStretch(3, 1)

        self._lbl_target = QLabel()
        self._combo_target = QComboBox()
        self._combo_target.setObjectName("comboTarget")
        self._combo_target.addItem("", userData=None)
        for col in self._columns:
            self._combo_target.addItem(col, userData=col)

        self._lbl_weight = QLabel()
        self._combo_weight = QComboBox()
        self._combo_weight.setObjectName("comboWeight")
        self._combo_weight.addItem("", userData=None)
        for col in self._columns:
            self._combo_weight.addItem(col, userData=col)

        self._lbl_population = QLabel()
        self._combo_population = QComboBox()
        self._combo_population.setObjectName("comboPopulation")
        self._combo_population.addItem("", userData=None)
        for col in self._columns:
            self._combo_population.addItem(col, userData=col)

        self._btn_configure_pop_ok = QPushButton()
        self._btn_configure_pop_ok.setObjectName("btnConfigurePopulationOk")
        self._btn_configure_pop_ok.setSizePolicy(
            QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed
        )
        self._btn_configure_pop_ok.setEnabled(False)
        self._btn_configure_pop_ok.clicked.connect(self._on_configure_population_ok)

        selectors_grid.addWidget(self._lbl_target, 0, 0)
        selectors_grid.addWidget(self._combo_target, 0, 1)
        selectors_grid.addWidget(self._lbl_weight, 0, 2)
        selectors_grid.addWidget(self._combo_weight, 0, 3)

        pop_btn_row = QHBoxLayout()
        pop_btn_row.setContentsMargins(0, 0, 0, 0)
        pop_btn_row.setSpacing(6)
        pop_btn_row.addWidget(self._btn_configure_pop_ok, 0)
        pop_btn_row.addStretch(1)

        selectors_grid.addWidget(self._lbl_population, 1, 0)
        selectors_grid.addWidget(self._combo_population, 1, 1)
        selectors_grid.addLayout(pop_btn_row, 1, 2, 1, 2)
        layout.addLayout(selectors_grid)

        # Inline non-blocking warnings (weight, population, REM-16 low cardinality).
        self._lbl_weight_warning = QLabel()
        self._lbl_weight_warning.setObjectName("lblWeightWarning")
        self._lbl_weight_warning.setProperty("role", "warning")
        self._lbl_weight_warning.setProperty("severity", "warn")
        self._lbl_weight_warning.setWordWrap(True)
        self._lbl_weight_warning.setVisible(False)
        layout.addWidget(self._lbl_weight_warning)

        self._lbl_pop_warning = QLabel()
        self._lbl_pop_warning.setObjectName("lblPopulationWarning")
        self._lbl_pop_warning.setProperty("role", "warning")
        self._lbl_pop_warning.setProperty("severity", "warn")
        self._lbl_pop_warning.setWordWrap(True)
        self._lbl_pop_warning.setVisible(False)
        layout.addWidget(self._lbl_pop_warning)

        self._lbl_low_card_banner = QLabel()
        self._lbl_low_card_banner.setObjectName("lblLowCardAlert")
        self._lbl_low_card_banner.setProperty("role", "warning")
        self._lbl_low_card_banner.setProperty("severity", "warn")
        self._lbl_low_card_banner.setWordWrap(True)
        self._lbl_low_card_banner.setVisible(False)
        layout.addWidget(self._lbl_low_card_banner)

        # Vertical splitter protects variables table height when Population expands (DEC-78).
        self._vsplitter = QSplitter(Qt.Orientation.Vertical)
        self._vsplitter.setObjectName("dataVariablesSplitter")
        self._vsplitter.setChildrenCollapsible(False)

        # Variables table (Target pinned to Row 1) + Define Variable button.
        var_host = QWidget()
        var_row = QHBoxLayout(var_host)
        var_row.setContentsMargins(0, 0, 0, 0)
        self._tbl_variables = QTableWidget(0, 4)
        self._tbl_variables.setObjectName("tblVariables")
        self._tbl_variables.setMinimumHeight(150)
        self._tbl_variables.verticalHeader().setVisible(False)
        self._tbl_variables.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_variables.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._tbl_variables.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )
        self._tbl_variables.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        var_row.addWidget(self._tbl_variables, 1)

        var_btns = QVBoxLayout()
        self._btn_define_var = QPushButton()
        self._btn_define_var.setObjectName("btnDefineVariable")
        self._btn_define_var.clicked.connect(self._on_define_variable)
        var_btns.addWidget(self._btn_define_var)
        var_btns.addStretch(1)
        var_row.addLayout(var_btns)
        self._vsplitter.addWidget(var_host)

        lower_host = QWidget()
        lower_lay = QVBoxLayout(lower_host)
        lower_lay.setContentsMargins(0, 2, 0, 0)
        lower_lay.setSpacing(6)

        # Class-of-interest table (native click-only editable items; zero hover focus-stealing, DEC-79).
        self._group_class = QGroupBox()
        self._group_class.setObjectName("groupClassOfInterest")
        cls_layout = QVBoxLayout(self._group_class)
        self._lbl_class_hint = QLabel()
        self._lbl_class_hint.setObjectName("lblClassHint")
        self._lbl_class_hint.setProperty("role", "secondary")
        self._lbl_class_hint.setWordWrap(True)
        cls_layout.addWidget(self._lbl_class_hint)

        self._tbl_classes = QTableWidget(0, 4)
        self._tbl_classes.setObjectName("tblClasses")
        self._tbl_classes.verticalHeader().setVisible(False)
        self._tbl_classes.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self._tbl_classes.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tbl_classes.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self._tbl_classes.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._tbl_classes.setMouseTracking(False)
        self._tbl_classes.viewport().setMouseTracking(False)
        self._tbl_classes.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self._tbl_classes.setMinimumHeight(88)
        self._tbl_classes.setMaximumHeight(160)
        self._tbl_classes.itemChanged.connect(self._on_class_item_changed)
        cls_layout.addWidget(self._tbl_classes)

        self._lbl_class_warning = QLabel()
        self._lbl_class_warning.setObjectName("lblClassWarning")
        self._lbl_class_warning.setProperty("role", "warning")
        self._lbl_class_warning.setProperty("severity", "warn")
        self._lbl_class_warning.setWordWrap(True)
        self._lbl_class_warning.setVisible(False)
        cls_layout.addWidget(self._lbl_class_warning)
        lower_lay.addWidget(self._group_class)

        self._vsplitter.addWidget(lower_host)
        self._vsplitter.setStretchFactor(0, 3)
        self._vsplitter.setStretchFactor(1, 2)
        layout.addWidget(self._vsplitter, 1)

        self._combo_target.currentIndexChanged.connect(self._on_target_change)
        self._combo_weight.currentIndexChanged.connect(self._on_weight_change)
        self._combo_population.currentIndexChanged.connect(self._on_population_change)

    # --- Public data access ------------------------------------------------

    def dataset_n_rows(self) -> int:
        return self._n_rows

    def columns(self) -> tuple[str, ...]:
        return self._columns

    def target(self) -> str | None:
        data = self._combo_target.currentData()
        return None if data is None else str(data)

    def target_level(self) -> str | None:
        tgt = self.target()
        if tgt is None:
            return None
        return self._type_overrides.get(tgt, self._inferred_types.get(tgt, "NOMINAL"))

    def weight_col(self) -> str | None:
        data = self._combo_weight.currentData()
        return None if data is None else str(data)

    def population_col(self) -> str | None:
        data = self._combo_population.currentData()
        return None if data is None else str(data)

    def population_ok_values(self) -> tuple[str, ...]:
        if self.population_col() is None:
            return ()
        return tuple(
            val for val, _cnt in self._population_entries if val in self._population_selected
        )

    def selected_ok_values(self) -> tuple[str, ...]:
        """Alias for ``population_ok_values()`` preserving Step 2 modal API."""
        return self.population_ok_values()

    def population_config(self) -> dict[str, object]:
        """Return selected population column and OK values mapping."""
        return {
            "population_col": self.population_col(),
            "population_ok_values": self.population_ok_values(),
        }

    def effective_types(self) -> dict[str, str]:
        """Return active measurement levels excluding ignored columns."""
        return {
            col: lvl
            for col, lvl in self._type_overrides.items()
            if lvl != "IGNORE"
        }

    def ignored_columns(self) -> frozenset[str]:
        return frozenset(
            col for col, lvl in self._type_overrides.items() if lvl == "IGNORE"
        )

    def column_profile(self, col: str) -> dict[str, object]:
        prof = dict(self._column_profiles.get(col, {}))
        prof.setdefault("name", col)
        prof.setdefault("inferred_type", self._inferred_types.get(col, "CONTINUOUS"))
        prof["current_level"] = self._type_overrides.get(
            col, self._inferred_types.get(col, "CONTINUOUS")
        )
        prof.setdefault("n_total", self._n_rows)
        return prof

    def low_cardinality_columns(self) -> tuple[str, ...]:
        """Return integer columns with <= 10 unique values still marked CONTINUOUS."""
        flagged: list[str] = []
        for col in self._columns:
            if self._type_overrides.get(col) != "CONTINUOUS":
                continue
            prof = self._column_profiles.get(col, {})
            is_int = bool(prof.get("is_integer", False))
            n_uniq = prof.get("n_unique")
            if (
                is_int
                and isinstance(n_uniq, int)
                and not isinstance(n_uniq, bool)
                and 2 <= n_uniq <= LOW_CARDINALITY_THRESHOLD
            ):
                flagged.append(col)
        return tuple(flagged)

    def target_class(self) -> object:
        for row in self._class_rows:
            radio = row["radio"]
            if isinstance(radio, QRadioButton) and radio.isChecked():
                return row["value"]
        return None

    def class_labels(self) -> dict[object, str]:
        out: dict[object, str] = {}
        for row in self._class_rows:
            item = row.get("label_item")
            if isinstance(item, QTableWidgetItem):
                txt = item.text().strip()
                out[row["value"]] = txt if txt else str(row["value"])
        return out

    def n_classes(self) -> int:
        return len(self._class_rows)

    def minority_class_count(self) -> int | None:
        counts = [int(r["count"]) for r in self._class_rows if "count" in r]
        return min(counts) if counts else None

    def set_column_level(self, col: str, level: str) -> None:
        """Programmatically update a column's measurement level."""
        if col not in self._inferred_types:
            raise KeyError(f"Unknown column: {col!r}")
        norm = str(level).strip().upper()
        self._type_overrides[col] = norm
        self._refresh_variables_table()
        self._refresh_low_card_banner()
        if col == self.target():
            self._refresh_class_table(preserve_labels=True)
        self.spec_changed.emit()

    # --- Internal handlers -------------------------------------------------

    def _ordered_columns(self) -> list[str]:
        """Pin selected Target column to Row 1 (index 0)."""
        tgt = self.target()
        if tgt is None or tgt not in self._columns:
            return list(self._columns)
        return [tgt] + [col for col in self._columns if col != tgt]

    def _role_for_column(self, col: str) -> str:
        if col == self.target():
            return tr("wiz2_s1_role_target")
        if col == self.weight_col():
            return tr("wiz2_s1_role_weight")
        if col == self.population_col():
            return tr("wiz2_s1_role_population")
        if self._type_overrides.get(col) == "IGNORE":
            return tr("wiz2_s1_role_ignored")
        return tr("wiz2_s1_role_predictor")

    def _refresh_variables_table(self) -> None:
        ordered = self._ordered_columns()
        low_card_set = set(self.low_cardinality_columns())
        self._tbl_variables.setRowCount(len(ordered))
        for row_idx, col in enumerate(ordered):
            lvl = self._type_overrides.get(col, "CONTINUOUS")
            name_item = QTableWidgetItem(col)
            name_item.setData(Qt.ItemDataRole.UserRole, col)
            icon_name = _LEVEL_ICON_MAP.get(lvl)
            if icon_name is not None:
                name_item.setIcon(load_icon(icon_name, theme=self._theme))

            role_item = QTableWidgetItem(self._role_for_column(col))
            lvl_item = QTableWidgetItem(_localized_level(lvl))
            lvl_item.setData(Qt.ItemDataRole.UserRole, lvl)

            prof = self._column_profiles.get(col, {})
            n_uniq = prof.get("n_unique")
            if col in low_card_set and isinstance(n_uniq, int):
                info_txt = tr("wiz2_s1_low_card_badge").format(n=n_uniq)
            elif isinstance(n_uniq, int):
                info_txt = str(n_uniq)
            else:
                info_txt = "—"
            info_item = QTableWidgetItem(info_txt)

            self._tbl_variables.setItem(row_idx, 0, name_item)
            self._tbl_variables.setItem(row_idx, 1, role_item)
            self._tbl_variables.setItem(row_idx, 2, lvl_item)
            self._tbl_variables.setItem(row_idx, 3, info_item)

    def _refresh_low_card_banner(self) -> None:
        flagged = self.low_cardinality_columns()
        if not flagged:
            self._lbl_low_card_banner.setVisible(False)
            self._lbl_low_card_banner.setText("")
            return
        self._lbl_low_card_banner.setText(
            tr("wiz2_s1_low_card_banner").format(cols=", ".join(flagged))
        )
        self._lbl_low_card_banner.setVisible(True)

    def set_engine(self, engine: str) -> None:
        """Store active Step 1 engine so Define Variable... enables Intervals... properly."""
        self._engine = str(engine or "CRT").strip().upper()

    def custom_intervals(self) -> dict[str, list[float]]:
        """Return CHAID custom intervals staged via Define Variable..."""
        return {col: list(cuts) for col, cuts in self._custom_intervals.items()}

    def set_custom_intervals(self, intervals: Mapping[str, Sequence[float]] | None) -> None:
        """Synchronize staged custom intervals from Step 3."""
        self._custom_intervals = (
            {str(k): [float(x) for x in v] for k, v in intervals.items() if v}
            if isinstance(intervals, Mapping)
            else {}
        )

    def build_variable_profiles(self) -> tuple[VariableProfileDTO, ...]:
        """Assemble immutable VariableProfileDTOs for multi-variable DefineVariableDialog."""
        tgt = self.target()
        wcol = self.weight_col()
        pcol = self.population_col()
        out: list[VariableProfileDTO] = []
        for col in self._ordered_columns():
            prof = self._column_profiles.get(col, {})
            raw_inf = str(self._inferred_types.get(col, "CONTINUOUS")).strip().upper()
            inferred: InferredTypeLiteral = (
                raw_inf if raw_inf in ("CONTINUOUS", "ORDINAL", "NOMINAL") else "CONTINUOUS"
            )  # type: ignore[assignment]
            raw_lvl = str(self._type_overrides.get(col, inferred)).strip().upper()
            level: MeasurementLevelLiteral = (
                raw_lvl if raw_lvl in ("CONTINUOUS", "ORDINAL", "NOMINAL", "IGNORE") else inferred
            )  # type: ignore[assignment]
            if col == tgt:
                role: VariableRoleLiteral = "target"
            elif col == wcol:
                role = "weight"
            elif col == pcol:
                role = "population"
            elif level == "IGNORE":
                role = "ignored"
            else:
                role = "predictor"

            n_total = int(prof.get("n_total", self._n_rows) or self._n_rows)  # type: ignore[arg-type]
            n_missing = int(prof.get("n_missing", 0) or 0)  # type: ignore[arg-type]
            n_valid = int(prof.get("n_valid", max(0, n_total - n_missing)))  # type: ignore[arg-type]
            n_unique = int(prof.get("n_unique", 0) or 0)  # type: ignore[arg-type]
            raw_vals = prof.get("valid_values", ())
            valid_vals = tuple(
                (str(p[0]), int(p[1]))
                for p in raw_vals  # type: ignore[union-attr]
                if isinstance(p, (list, tuple)) and len(p) >= 2
            ) if isinstance(raw_vals, (list, tuple)) else ()
            cuts = self._custom_intervals.get(col)
            out.append(
                VariableProfileDTO(
                    name=col,
                    role=role,
                    inferred_type=inferred,
                    current_level=level,
                    n_total=n_total,
                    n_valid=n_valid,
                    n_missing=n_missing,
                    n_unique=n_unique,
                    is_integer=bool(prof.get("is_integer", False)),
                    min_val=prof.get("min_val"),  # type: ignore[arg-type]
                    max_val=prof.get("max_val"),  # type: ignore[arg-type]
                    valid_values=valid_vals,
                    values_truncated=bool(prof.get("values_truncated", False)),
                    custom_intervals=tuple(cuts) if cuts else None,
                )
            )
        return tuple(out)

    def _on_define_variable(self) -> None:
        row = self._tbl_variables.currentRow()
        if row < 0:
            row = 0
        item = self._tbl_variables.item(row, 0)
        if item is None:
            return
        col = str(item.data(Qt.ItemDataRole.UserRole))
        dlg = DefineVariableDialog(
            self.build_variable_profiles(),
            selected_column=col,
            promote_target_first=self.target() is not None,
            engine=self._engine,
            quantile_provider=self._quantile_provider,
            theme=self._theme,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            changed = False
            for name, new_lvl in dlg.edited_levels().items():
                if name in self._type_overrides and self._type_overrides[name] != new_lvl:
                    self._type_overrides[name] = new_lvl
                    changed = True
            for name, cuts in dlg.edited_intervals().items():
                if cuts:
                    self._custom_intervals[name] = list(cuts)
                    changed = True
                elif name in self._custom_intervals:
                    self._custom_intervals.pop(name, None)
                    changed = True
            if changed:
                self._refresh_variables_table()
                self._refresh_low_card_banner()
                if self.target() is not None:
                    self._refresh_class_table(preserve_labels=True)
                self.spec_changed.emit()

    def _reset_weight_silently(self) -> None:
        self._combo_weight.blockSignals(True)
        self._combo_weight.setCurrentIndex(0)
        self._combo_weight.blockSignals(False)
        self._lbl_weight_warning.setVisible(False)
        self.weight_changed.emit()

    def _refresh_pop_ok_button(self) -> None:
        pcol = self.population_col()
        if pcol is None:
            self._btn_configure_pop_ok.setEnabled(False)
            self._btn_configure_pop_ok.setText(tr("wiz2_s1_btn_configure_pop_ok"))
            return
        self._btn_configure_pop_ok.setEnabled(True)
        self._btn_configure_pop_ok.setText(
            tr("wiz2_s1_btn_configure_pop_ok_fmt").format(
                sel=len(self._population_selected),
                total=len(self._population_entries),
            )
        )

    def _on_configure_population_ok(self) -> None:
        pcol = self.population_col()
        if pcol is None:
            return
        dlg = PopulationValuesDialog(
            pcol,
            self._population_entries,
            self._population_selected,
            theme=self._theme,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._population_selected = set(dlg.selected_values())
            self._refresh_pop_ok_button()
            self.spec_changed.emit()

    def _reset_population_silently(self) -> None:
        self._combo_population.blockSignals(True)
        self._combo_population.setCurrentIndex(0)
        self._combo_population.blockSignals(False)
        self._population_entries.clear()
        self._population_selected.clear()
        self._lbl_pop_warning.setVisible(False)
        self._refresh_pop_ok_button()

    def _reset_target_silently(self) -> None:
        self._combo_target.blockSignals(True)
        self._combo_target.setCurrentIndex(0)
        self._combo_target.blockSignals(False)
        self._last_target = ""
        self._refresh_class_table(preserve_labels=False)
        self.target_changed.emit()
        self.completeChanged.emit()

    def _on_target_change(self, _index: int) -> None:
        cur = self.target() or ""
        changed = cur != self._last_target
        self._last_target = cur
        if cur:
            if cur == self.weight_col():
                self._reset_weight_silently()
            if cur == self.population_col():
                self._reset_population_silently()
        self._refresh_variables_table()
        self._refresh_class_table(preserve_labels=not changed)
        if changed:
            self.target_changed.emit()
        self.spec_changed.emit()
        self.completeChanged.emit()

    def _on_weight_change(self, _index: int) -> None:
        wcol = self.weight_col()
        if wcol is not None:
            if wcol == self.target():
                self._reset_target_silently()
            if wcol == self.population_col():
                self._reset_population_silently()
        if wcol is not None and self._weight_validator is not None:
            valid = bool(self._weight_validator(wcol))
            self._lbl_weight_warning.setVisible(not valid)
            if not valid:
                self._lbl_weight_warning.setText(tr("wizard_weight_warning"))
        else:
            self._lbl_weight_warning.setVisible(False)
        self._refresh_variables_table()
        self.weight_changed.emit()
        self.spec_changed.emit()

    def _on_population_change(self, _index: int) -> None:
        pcol = self.population_col()
        if pcol is not None:
            if pcol == self.target():
                self._reset_target_silently()
            if pcol == self.weight_col():
                self._reset_weight_silently()
        self._population_entries.clear()
        self._population_selected.clear()
        self._lbl_pop_warning.setVisible(False)
        if pcol is None:
            self._refresh_pop_ok_button()
            self._refresh_variables_table()
            self.spec_changed.emit()
            return

        info: Mapping[str, object] | None = None
        if pcol in self._population_profiles:
            info = self._population_profiles[pcol]
        elif self._population_provider is not None:
            try:
                info = self._population_provider(pcol)
            except Exception:  # noqa: BLE001
                info = None

        raw_values = info.get("values", ()) if isinstance(info, Mapping) else ()
        counts = info.get("counts", {}) if isinstance(info, Mapping) else {}
        counts_by_str = (
            {str(k): v for k, v in counts.items()}
            if isinstance(counts, Mapping)
            else {}
        )
        values = tuple(str(v) for v in raw_values) if isinstance(raw_values, (list, tuple)) else ()

        has_nan = any(val == "<NaN>" for val in values)
        self._lbl_pop_warning.setVisible(has_nan)
        if has_nan:
            self._lbl_pop_warning.setText(tr("wizard_population_warning"))

        for val in values:
            raw_cnt = counts_by_str.get(val, 0)
            try:
                cnt = int(raw_cnt)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                cnt = 0
            self._population_entries.append((val, cnt))
            self._population_selected.add(val)

        self._refresh_pop_ok_button()
        self._refresh_variables_table()
        self.spec_changed.emit()

    def _on_class_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_class_table or item.column() != 2:
            return
        self.spec_changed.emit()

    def _refresh_class_table(self, *, preserve_labels: bool = False) -> None:
        prev_labels: dict[object, str] = {}
        if preserve_labels:
            for row in self._class_rows:
                item = row.get("label_item")
                if isinstance(item, QTableWidgetItem):
                    prev_labels[row["value"]] = item.text()

        self._updating_class_table = True
        try:
            self._class_rows.clear()
            self._tbl_classes.setRowCount(0)
            self._target_overflow_warning = False
            self._lbl_class_warning.setVisible(False)
            tgt = self.target()
            if tgt is None:
                return

            if self.target_level() == "CONTINUOUS":
                self._target_overflow_warning = True
                self._lbl_class_warning.setText(tr("wiz2_s1_target_too_many_classes"))
                self._lbl_class_warning.setVisible(True)
                return

            info: Mapping[object, object] | None = None
            if tgt in self._target_profiles:
                info = self._target_profiles[tgt]
            elif self._target_provider is not None:
                try:
                    info = self._target_provider(tgt)
                except Exception:  # noqa: BLE001
                    info = None
            if not isinstance(info, Mapping):
                return

            classes, counts, default_interest = _normalize_target_info(info)
            if not classes:
                return

            if len(classes) > MAX_TARGET_CLASSES:
                self._target_overflow_warning = True
                self._lbl_class_warning.setText(tr("wiz2_s1_target_too_many_classes"))
                self._lbl_class_warning.setVisible(True)
                return

            self._interest_group = QButtonGroup(self)
            self._interest_group.setExclusive(True)
            self._tbl_classes.setRowCount(len(classes))
            total_n = sum(counts.values())

            for idx, cls_val in enumerate(classes):
                radio = QRadioButton()
                radio.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
                self._interest_group.addButton(radio)
                is_default = (
                    cls_val == default_interest
                    if default_interest is not None
                    else idx == len(classes) - 1
                )
                radio.setChecked(is_default)
                radio.toggled.connect(lambda _c: self._update_class_warning())

                init_label = prev_labels.get(cls_val, str(cls_val))
                label_item = QTableWidgetItem(init_label)
                label_item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsEditable
                )
                cnt = int(counts.get(cls_val, 0))
                pct_str = f"{cnt} ({100.0 * cnt / total_n:.1f}%)" if total_n > 0 else str(cnt)

                val_item = QTableWidgetItem(str(cls_val))
                val_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                cnt_item = QTableWidgetItem(pct_str)
                cnt_item.setFlags(Qt.ItemFlag.ItemIsEnabled)

                self._tbl_classes.setCellWidget(idx, 0, radio)
                self._tbl_classes.setItem(idx, 1, val_item)
                self._tbl_classes.setItem(idx, 2, label_item)
                self._tbl_classes.setItem(idx, 3, cnt_item)
                self._class_rows.append(
                    {
                        "value": cls_val,
                        "radio": radio,
                        "label_item": label_item,
                        "label_edit": label_item,
                        "count": cnt,
                    }
                )
        finally:
            self._updating_class_table = False
        self._update_class_warning()

    def _update_class_warning(self) -> None:
        if self._target_overflow_warning:
            self._lbl_class_warning.setText(tr("wiz2_s1_target_too_many_classes"))
            self._lbl_class_warning.setVisible(True)
            return
        if len(self._class_rows) < 2:
            self._lbl_class_warning.setVisible(False)
            return
        max_cnt = max(int(r["count"]) for r in self._class_rows)
        n_max = sum(1 for r in self._class_rows if int(r["count"]) == max_cnt)
        selected_cnt = None
        for row in self._class_rows:
            radio = row["radio"]
            if isinstance(radio, QRadioButton) and radio.isChecked():
                selected_cnt = int(row["count"])
                break
        is_majority = (
            n_max == 1
            and selected_cnt is not None
            and selected_cnt == max_cnt
        )
        self._lbl_class_warning.setVisible(is_majority)
        if is_majority:
            self._lbl_class_warning.setText(tr("step2_class_warning_majority"))

    def _refresh_icons(self) -> None:
        self._btn_define_var.setIcon(load_icon("define-variable", theme=self._theme))
        self._refresh_variables_table()

    def isComplete(self) -> bool:
        return self.target() is not None

    def retheme(self, theme: str) -> None:
        """Reload all icons in Step 1 for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all visible labels for the active language."""
        self.setTitle(tr("wiz2_s1_title"))
        self.setSubTitle(tr("wiz2_s1_subtitle"))
        self._lbl_dataset.setText(
            tr("wiz2_s1_dataset_fmt").format(
                name=self._filename, rows=self._n_rows, cols=len(self._columns)
            )
        )
        self._lbl_target.setText(tr("step2_target_label"))
        self._combo_target.setItemText(0, tr("step2_target_placeholder"))
        self._lbl_weight.setText(tr("wizard_weight_label"))
        self._combo_weight.setItemText(0, tr("wizard_weight_none"))
        self._combo_weight.setToolTip(tr("wizard_weight_hint"))
        self._lbl_population.setText(tr("wizard_population_label"))
        self._combo_population.setItemText(0, tr("wizard_population_none"))
        self._combo_population.setToolTip(tr("wizard_population_hint"))
        self._btn_define_var.setText(tr("wiz2_s1_btn_define"))
        self._tbl_variables.setHorizontalHeaderLabels(
            [
                tr("wiz2_s1_col_name"),
                tr("wiz2_s1_col_role"),
                tr("wiz2_s1_col_level"),
                tr("wiz2_s1_col_info"),
            ]
        )
        self._refresh_pop_ok_button()
        if self._lbl_pop_warning.isVisible():
            self._lbl_pop_warning.setText(tr("wizard_population_warning"))
        if self._lbl_weight_warning.isVisible():
            self._lbl_weight_warning.setText(tr("wizard_weight_warning"))
        self._group_class.setTitle(tr("step2_class_group_title"))
        self._lbl_class_hint.setText(tr("step2_class_hint"))
        self._tbl_classes.setHorizontalHeaderLabels(
            [
                tr("step2_class_col_interest"),
                tr("step2_class_col_value"),
                tr("step2_class_col_label"),
                tr("step2_class_col_count"),
            ]
        )
        self._refresh_variables_table()
        self._refresh_low_card_banner()
        self._update_class_warning()
