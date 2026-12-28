"""Multi-variable metadata and CHAID intervals editor dialog (Layer L2, DEC-52).

Architectural contract (docs/9.0 Section 2.1, DEC-02, DEC-52, REM-07, REM-13, REM-16):
- Pure Layer L2 dialog: zero treegov.core, numpy, pandas, or scipy imports.
- Consumes immutable ``VariableProfileDTO`` sequences (with backward-compatible
  wrapping of a single legacy column metadata mapping).
- Master-detail layout: left ``QListWidget#listDefineVariables`` with live
  measurement-level icons and optional Target promotion to Row 1; right detail
  pane with ``Measurement level`` selector, inline non-blocking REM-16 alert,
  level-aware ``Observed Values`` panel (``Valid`` table + ``Missing`` for
  Nominal/Ordinal; ``Observed: min to max`` + ``Missing`` for Continuous), and
  integrated ``Intervals...`` button strictly enabled for CHAID / Exhaustive
  CHAID on Continuous predictor variables.
- Zero hidden/ghost QCheckBox controls (DEC-02), zero inline hex colors,
  zero hardcoded light icons, and idempotent ``language_bus`` detachment (MAY-04).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QFont, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.intervals_dialog import IntervalsDialog
from treegov.gui.theme import available_themes
from treegov.gui.view_models import (
    InferredTypeLiteral,
    MeasurementLevelLiteral,
    VariableProfileDTO,
    VariableRoleLiteral,
)

__all__ = ["DefineVariableDialog", "MEASUREMENT_LEVELS"]

_DEFAULT_THEME: str = available_themes()[0]

MEASUREMENT_LEVELS: tuple[tuple[str, str, str | None], ...] = (
    ("CONTINUOUS", "wiz2_defvar_level_continuous", "type-continuous"),
    ("ORDINAL", "wiz2_defvar_level_ordinal", "type-ordinal"),
    ("NOMINAL", "wiz2_defvar_level_nominal", "type-nominal"),
    ("IGNORE", "wiz2_defvar_level_ignore", None),
)

_VALID_LEVEL_CODES: frozenset[str] = frozenset(code for code, _, _ in MEASUREMENT_LEVELS)
_LEVEL_I18N_MAP: dict[str, str] = {
    code: i18n_key for code, i18n_key, _icon in MEASUREMENT_LEVELS
}


def _localized_level(code: str) -> str:
    """Return localized display label for a canonical measurement level code."""
    key = _LEVEL_I18N_MAP.get(str(code).strip().upper())
    return tr(key) if key is not None else str(code)
_CHAID_ENGINES: frozenset[str] = frozenset({"CHAID", "CHAID_EXHAUSTIVE"})
_LEVEL_ICON_MAP: dict[str, str] = {
    "CONTINUOUS": "type-continuous",
    "ORDINAL": "type-ordinal",
    "NOMINAL": "type-nominal",
}
_ROLE_I18N_MAP: dict[str, str] = {
    "target": "wiz2_s1_role_target",
    "predictor": "wiz2_s1_role_predictor",
    "weight": "wiz2_s1_role_weight",
    "population": "wiz2_s1_role_population",
    "ignored": "wiz2_s1_role_ignored",
}
_ROLE_TAG_MAP: dict[str, str] = {
    "target": "defvar_tag_target",
    "weight": "defvar_tag_weight",
    "population": "defvar_tag_population",
    "ignored": "defvar_tag_ignored",
}


def _parse_int(raw: object, default: int = 0) -> int:
    if raw is None or isinstance(raw, bool):
        return default
    try:
        return int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _as_finite_float(raw: object) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        fval = float(raw)
        return fval if math.isfinite(fval) else None
    try:
        fval = float(str(raw).strip())
    except ValueError:
        return None
    return fval if math.isfinite(fval) else None


def _coerce_mapping_to_dto(column_meta: Mapping[str, object]) -> VariableProfileDTO:
    """Wrap a legacy single-column metadata mapping into a VariableProfileDTO."""
    name = str(column_meta.get("name", "")).strip()
    if not name:
        raise ValueError("column_meta must include a non-empty 'name'")

    raw_inf = str(column_meta.get("inferred_type", "CONTINUOUS")).strip().upper()
    inferred: InferredTypeLiteral = (
        raw_inf if raw_inf in ("CONTINUOUS", "ORDINAL", "NOMINAL") else "CONTINUOUS"
    )  # type: ignore[assignment]

    raw_lvl = str(column_meta.get("current_level", inferred)).strip().upper()
    level: MeasurementLevelLiteral = (
        raw_lvl if raw_lvl in _VALID_LEVEL_CODES else inferred
    )  # type: ignore[assignment]

    raw_role = str(column_meta.get("role", "predictor")).strip().lower()
    if raw_role not in ("target", "predictor", "weight", "population", "ignored"):
        raw_role = "ignored" if level == "IGNORE" else "predictor"
    role: VariableRoleLiteral = raw_role  # type: ignore[assignment]

    n_total = _parse_int(column_meta.get("n_total"), 0)
    n_missing = _parse_int(column_meta.get("n_missing"), 0)
    n_valid = _parse_int(column_meta.get("n_valid"), max(0, n_total - n_missing))
    n_unique = _parse_int(column_meta.get("n_unique"), 0)

    raw_vals = column_meta.get("valid_values", ())
    valid_vals: list[tuple[str, int]] = []
    if isinstance(raw_vals, (list, tuple)):
        for pair in raw_vals:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                valid_vals.append((str(pair[0]), _parse_int(pair[1], 0)))

    raw_cuts = column_meta.get("custom_intervals")
    cuts: tuple[float, ...] | None = None
    if isinstance(raw_cuts, (list, tuple)):
        cleaned = tuple(
            fval for x in raw_cuts if (fval := _as_finite_float(x)) is not None
        )
        if cleaned:
            cuts = cleaned

    return VariableProfileDTO(
        name=name,
        role=role,
        inferred_type=inferred,
        current_level=level,
        n_total=n_total,
        n_valid=n_valid,
        n_missing=n_missing,
        n_unique=n_unique,
        is_integer=bool(column_meta.get("is_integer", False)),
        min_val=column_meta.get("min_val"),  # type: ignore[arg-type]
        max_val=column_meta.get("max_val"),  # type: ignore[arg-type]
        valid_values=tuple(valid_vals),
        values_truncated=bool(column_meta.get("values_truncated", False)),
        custom_intervals=cuts,
    )


def _mono_font() -> QFont:
    font = QFont("Cascadia Mono")
    font.setFamilies(["Cascadia Mono", "Consolas", "Courier New"])
    font.setPointSizeF(9.0)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


class DefineVariableDialog(QDialog):
    """Multi-variable master-detail editor for measurement levels and CHAID intervals."""

    def __init__(
        self,
        variables: VariableProfileDTO | Mapping[str, object] | Sequence[VariableProfileDTO | Mapping[str, object]],
        *,
        selected_column: str | None = None,
        promote_target_first: bool = False,
        engine: str = "",
        quantile_provider: Callable[[str, int], Sequence[float]] | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        profiles = self._normalize_profiles(variables, promote_target_first)
        if not profiles:
            raise ValueError("DefineVariableDialog requires at least one variable profile")

        self._theme: str = theme
        self._engine: str = str(engine or "").strip().upper()
        self._quantile_provider = quantile_provider
        self._profiles: tuple[VariableProfileDTO, ...] = profiles
        self._profile_by_name: dict[str, VariableProfileDTO] = {
            p.name: p for p in profiles
        }
        self._initial_levels: dict[str, str] = {p.name: p.current_level for p in profiles}
        self._staged_levels: dict[str, str] = dict(self._initial_levels)
        self._initial_intervals: dict[str, list[float] | None] = {
            p.name: (None if p.custom_intervals is None else list(p.custom_intervals))
            for p in profiles
        }
        self._staged_intervals: dict[str, list[float] | None] = {
            k: (None if v is None else list(v))
            for k, v in self._initial_intervals.items()
        }
        self._current_col: str = profiles[0].name
        self._syncing_detail: bool = False
        self._bus_connected: bool = False

        self.setModal(True)
        self.setMinimumSize(680, 460)
        self._build_ui()
        self._populate_list(selected_column)
        self._refresh_icons()
        self.retranslate_ui()
        self._load_detail(self._current_col)

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @staticmethod
    def _normalize_profiles(
        variables: VariableProfileDTO | Mapping[str, object] | Sequence[VariableProfileDTO | Mapping[str, object]],
        promote_target_first: bool,
    ) -> tuple[VariableProfileDTO, ...]:
        raw_items: list[VariableProfileDTO] = []
        if isinstance(variables, VariableProfileDTO):
            raw_items = [variables]
        elif isinstance(variables, Mapping):
            raw_items = [_coerce_mapping_to_dto(variables)]
        else:
            for item in variables:
                if isinstance(item, VariableProfileDTO):
                    raw_items.append(item)
                elif isinstance(item, Mapping):
                    raw_items.append(_coerce_mapping_to_dto(item))
                else:
                    raise TypeError(
                        f"Unsupported variable profile entry: {type(item).__name__}"
                    )
        if promote_target_first:
            targets = [p for p in raw_items if p.role == "target"]
            others = [p for p in raw_items if p.role != "target"]
            raw_items = targets + others
        return tuple(raw_items)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setSpacing(8)

        body = QHBoxLayout()
        body.setSpacing(10)

        # Left pane: Master variable list.
        left_box = QVBoxLayout()
        left_box.setSpacing(4)
        self._lbl_list_title = QLabel()
        self._lbl_list_title.setObjectName("panelTitle")
        self._list_vars = QListWidget()
        self._list_vars.setObjectName("listDefineVariables")
        self._list_vars.setMinimumWidth(220)
        self._list_vars.currentItemChanged.connect(self._on_list_selection_changed)
        left_box.addWidget(self._lbl_list_title)
        left_box.addWidget(self._list_vars, 1)
        body.addLayout(left_box, 2)

        # Right pane: Detail editor + Observed Values + Intervals...
        right_box = QVBoxLayout()
        right_box.setSpacing(8)

        form = QFormLayout()
        self._lbl_name = QLabel()
        self._edt_name = QLineEdit()
        self._edt_name.setObjectName("edtVarName")
        self._edt_name.setReadOnly(True)

        self._lbl_role_cap = QLabel()
        self._lbl_role_val = QLabel()
        self._lbl_role_val.setObjectName("lblVarRole")
        self._lbl_role_val.setProperty("role", "secondary")

        self._lbl_inferred_cap = QLabel()
        self._lbl_inferred_val = QLabel()
        self._lbl_inferred_val.setObjectName("lblInferredType")
        self._lbl_inferred_val.setProperty("role", "secondary")

        self._lbl_level = QLabel()
        self._combo_level = QComboBox()
        self._combo_level.setObjectName("comboMeasurementLevel")
        for code, _i18n_key, _icon_name in MEASUREMENT_LEVELS:
            self._combo_level.addItem("", userData=code)
        self._combo_level.currentIndexChanged.connect(self._on_level_changed)

        form.addRow(self._lbl_name, self._edt_name)
        form.addRow(self._lbl_role_cap, self._lbl_role_val)
        form.addRow(self._lbl_inferred_cap, self._lbl_inferred_val)
        form.addRow(self._lbl_level, self._combo_level)
        right_box.addLayout(form)

        # Inline explanation when level editing is constrained (Target / Weight / Population).
        self._lbl_role_note = QLabel()
        self._lbl_role_note.setObjectName("lblDefineRoleNote")
        self._lbl_role_note.setProperty("role", "secondary")
        self._lbl_role_note.setWordWrap(True)
        self._lbl_role_note.setVisible(False)
        right_box.addWidget(self._lbl_role_note)

        # Inline non-blocking REM-16 alert for low-cardinality integer columns.
        self._alert_container = QWidget()
        self._alert_container.setObjectName("lowCardAlertBox")
        alert_layout = QVBoxLayout(self._alert_container)
        alert_layout.setContentsMargins(0, 2, 0, 2)
        alert_layout.setSpacing(4)
        self._lbl_low_card = QLabel()
        self._lbl_low_card.setObjectName("lblDefineLowCardAlert")
        self._lbl_low_card.setProperty("role", "warning")
        self._lbl_low_card.setWordWrap(True)
        alert_layout.addWidget(self._lbl_low_card)

        quick_row = QHBoxLayout()
        self._btn_set_ordinal = QPushButton()
        self._btn_set_ordinal.setObjectName("btnQuickOrdinal")
        self._btn_set_ordinal.clicked.connect(lambda: self._select_level("ORDINAL"))
        self._btn_set_nominal = QPushButton()
        self._btn_set_nominal.setObjectName("btnQuickNominal")
        self._btn_set_nominal.clicked.connect(lambda: self._select_level("NOMINAL"))
        quick_row.addWidget(self._btn_set_ordinal)
        quick_row.addWidget(self._btn_set_nominal)
        quick_row.addStretch(1)
        alert_layout.addLayout(quick_row)
        self._alert_container.setVisible(False)
        right_box.addWidget(self._alert_container)

        # Observed Values Group: switches between Categorical/Ordinal and Continuous views.
        self._group_values = QGroupBox()
        self._group_values.setObjectName("grpObservedValues")
        val_lay = QVBoxLayout(self._group_values)
        val_lay.setSpacing(6)

        self._values_stack = QStackedWidget()
        self._values_stack.setObjectName("stackObservedValues")

        # Page 0: Categorical / Ordinal (Valid table + truncation footnote).
        cat_page = QWidget()
        cat_page.setObjectName("categoricalValuesPanel")
        cat_lay = QVBoxLayout(cat_page)
        cat_lay.setContentsMargins(0, 0, 0, 0)
        cat_lay.setSpacing(4)

        self._lbl_valid_header = QLabel()
        self._lbl_valid_header.setProperty("role", "secondary")
        cat_lay.addWidget(self._lbl_valid_header)

        self._tbl_valid = QTableWidget(0, 3)
        self._tbl_valid.setObjectName("tblValidValues")
        self._tbl_valid.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_valid.verticalHeader().setVisible(False)
        self._tbl_valid.setAlternatingRowColors(True)
        hdr = self._tbl_valid.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hdr.setStretchLastSection(True)
        cat_lay.addWidget(self._tbl_valid, 1)

        self._lbl_truncated = QLabel()
        self._lbl_truncated.setObjectName("lblValuesTruncated")
        self._lbl_truncated.setProperty("role", "secondary")
        self._lbl_truncated.setWordWrap(True)
        self._lbl_truncated.setVisible(False)
        cat_lay.addWidget(self._lbl_truncated)
        self._values_stack.addWidget(cat_page)

        # Page 1: Continuous (Observed: min to max + valid count + intervals badge).
        cont_page = QWidget()
        cont_page.setObjectName("continuousValuesPanel")
        cont_lay = QVBoxLayout(cont_page)
        cont_lay.setContentsMargins(0, 4, 0, 4)
        cont_lay.setSpacing(6)

        self._lbl_observed_range = QLabel()
        self._lbl_observed_range.setObjectName("lblObservedRange")
        self._lbl_observed_range.setProperty("numeric", True)
        cont_lay.addWidget(self._lbl_observed_range)

        self._lbl_valid_count = QLabel()
        self._lbl_valid_count.setObjectName("lblValidCountSummary")
        self._lbl_valid_count.setProperty("numeric", True)
        cont_lay.addWidget(self._lbl_valid_count)

        self._lbl_intervals_badge = QLabel()
        self._lbl_intervals_badge.setObjectName("lblIntervalsBadge")
        self._lbl_intervals_badge.setProperty("role", "secondary")
        cont_lay.addWidget(self._lbl_intervals_badge)
        cont_lay.addStretch(1)
        self._values_stack.addWidget(cont_page)

        val_lay.addWidget(self._values_stack, 1)

        # Shared Missing (<NaN>) panel at bottom of Observed Values group.
        self._lbl_missing = QLabel()
        self._lbl_missing.setObjectName("lblMissingSummary")
        self._lbl_missing.setProperty("numeric", True)
        val_lay.addWidget(self._lbl_missing)

        right_box.addWidget(self._group_values, 1)

        # Integrated CHAID Intervals... action row + inline disabled reason hint (DEC-78).
        int_row = QHBoxLayout()
        self._btn_intervals = QPushButton()
        self._btn_intervals.setObjectName("btnDefineIntervals")
        self._btn_intervals.clicked.connect(self._on_open_intervals)
        int_row.addWidget(self._btn_intervals)
        int_row.addStretch(1)
        right_box.addLayout(int_row)

        self._lbl_intervals_hint = QLabel()
        self._lbl_intervals_hint.setObjectName("lblIntervalsHint")
        self._lbl_intervals_hint.setProperty("role", "secondary")
        self._lbl_intervals_hint.setWordWrap(True)
        self._lbl_intervals_hint.setVisible(False)
        right_box.addWidget(self._lbl_intervals_hint)

        body.addLayout(right_box, 3)
        outer.addLayout(body, 1)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        if (ok_btn := self._buttons.button(QDialogButtonBox.StandardButton.Ok)) is not None:
            ok_btn.setProperty("primary", True)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        outer.addWidget(self._buttons)

    def _populate_list(self, selected_column: str | None) -> None:
        self._list_vars.blockSignals(True)
        try:
            self._list_vars.clear()
            target_row = 0
            for idx, prof in enumerate(self._profiles):
                item = QListWidgetItem(self._format_list_label(prof))
                item.setData(Qt.ItemDataRole.UserRole, prof.name)
                self._list_vars.addItem(item)
                if selected_column is not None and prof.name == selected_column:
                    target_row = idx
            self._list_vars.setCurrentRow(target_row)
            self._current_col = self._profiles[target_row].name
        finally:
            self._list_vars.blockSignals(False)

    def _effective_role(self, prof: VariableProfileDTO) -> str:
        lvl = self._staged_levels.get(prof.name, prof.current_level)
        if prof.role in ("target", "weight", "population"):
            return prof.role
        return "ignored" if lvl == "IGNORE" else "predictor"

    def _format_list_label(self, prof: VariableProfileDTO) -> str:
        eff_role = self._effective_role(prof)
        tag_key = _ROLE_TAG_MAP.get(eff_role)
        if tag_key is not None:
            return f"{prof.name} {tr(tag_key)}"
        return prof.name

    def _refresh_list_items(self) -> None:
        for row in range(self._list_vars.count()):
            item = self._list_vars.item(row)
            if item is None:
                continue
            col = str(item.data(Qt.ItemDataRole.UserRole))
            prof = self._profile_by_name.get(col)
            if prof is None:
                continue
            item.setText(self._format_list_label(prof))
            lvl = self._staged_levels.get(col, prof.current_level)
            icon_name = _LEVEL_ICON_MAP.get(lvl)
            if icon_name is not None:
                item.setIcon(load_icon(icon_name, theme=self._theme))
            else:
                item.setIcon(load_icon("define-variable", theme=self._theme, color_token="DISABLED"))

    def _on_list_selection_changed(
        self, current: QListWidgetItem | None, _previous: QListWidgetItem | None
    ) -> None:
        if current is None:
            return
        col = str(current.data(Qt.ItemDataRole.UserRole))
        if col in self._profile_by_name:
            self._current_col = col
            self._load_detail(col)

    def _set_ignore_item_enabled(self, enabled: bool) -> None:
        ignore_idx = self._combo_level.findData("IGNORE")
        model = self._combo_level.model()
        if ignore_idx >= 0 and isinstance(model, QStandardItemModel):
            item = model.item(ignore_idx)
            if item is not None:
                item.setEnabled(enabled)

    def _load_detail(self, col: str) -> None:
        prof = self._profile_by_name[col]
        lvl = self._staged_levels.get(col, prof.current_level)

        self._syncing_detail = True
        try:
            self._edt_name.setText(prof.name)
            eff_role = self._effective_role(prof)
            self._lbl_role_val.setText(tr(_ROLE_I18N_MAP.get(eff_role, "wiz2_s1_role_predictor")))
            self._lbl_inferred_val.setText(_localized_level(prof.inferred_type))

            if prof.role in ("weight", "population"):
                self._combo_level.setEnabled(False)
                self._set_ignore_item_enabled(True)
                self._lbl_role_note.setText(tr("defvar_metadata_locked"))
                self._lbl_role_note.setVisible(True)
            elif prof.role == "target":
                self._combo_level.setEnabled(True)
                self._set_ignore_item_enabled(False)
                if lvl == "IGNORE":
                    lvl = prof.inferred_type
                    self._staged_levels[col] = lvl
                self._lbl_role_note.setText(tr("defvar_target_no_ignore"))
                self._lbl_role_note.setVisible(True)
            else:
                self._combo_level.setEnabled(True)
                self._set_ignore_item_enabled(True)
                self._lbl_role_note.setVisible(False)
                self._lbl_role_note.setText("")

            idx = self._combo_level.findData(lvl)
            if idx >= 0:
                self._combo_level.setCurrentIndex(idx)
        finally:
            self._syncing_detail = False

        self._update_low_card_alert()
        self._render_values_panel(prof, lvl)
        self._update_intervals_controls(prof, lvl)

    def _on_level_changed(self, _index: int) -> None:
        if self._syncing_detail:
            return
        prof = self._profile_by_name[self._current_col]
        chosen = str(self._combo_level.currentData() or prof.inferred_type)
        if prof.role == "target" and chosen == "IGNORE":
            chosen = prof.inferred_type
            self._select_level(chosen)
            return
        self._staged_levels[self._current_col] = chosen
        eff_role = self._effective_role(prof)
        self._lbl_role_val.setText(tr(_ROLE_I18N_MAP.get(eff_role, "wiz2_s1_role_predictor")))
        self._refresh_list_items()
        self._update_low_card_alert()
        self._render_values_panel(prof, chosen)
        self._update_intervals_controls(prof, chosen)

    def _select_level(self, code: str) -> None:
        idx = self._combo_level.findData(code)
        if idx >= 0:
            self._combo_level.setCurrentIndex(idx)

    def _update_low_card_alert(self) -> None:
        prof = self._profile_by_name[self._current_col]
        lvl = self._staged_levels.get(self._current_col, prof.current_level)
        show = (
            prof.is_integer
            and 2 <= prof.n_unique <= 10
            and lvl == "CONTINUOUS"
            and prof.role not in ("weight", "population")
        )
        self._alert_container.setVisible(show)
        if show:
            self._lbl_low_card.setText(
                tr("wiz2_defvar_low_card_alert").format(n=prof.n_unique)
            )

    def _render_values_panel(self, prof: VariableProfileDTO, eff_level: str) -> None:
        total = max(0, prof.n_total)
        miss_pct = (100.0 * prof.n_missing / total) if total > 0 else 0.0
        self._lbl_missing.setText(
            tr("defvar_missing_panel_fmt").format(
                n_missing=prof.n_missing, pct=miss_pct
            )
        )

        if eff_level in ("ORDINAL", "NOMINAL"):
            self._values_stack.setCurrentIndex(0)
            self._tbl_valid.setRowCount(len(prof.valid_values))
            mono = _mono_font()
            denom = prof.n_valid if prof.n_valid > 0 else total
            for r_idx, (val_str, count) in enumerate(prof.valid_values):
                pct = (100.0 * count / denom) if denom > 0 else 0.0
                v_item = QTableWidgetItem(str(val_str))
                v_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )
                c_item = QTableWidgetItem(f"{count:,}")
                c_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                c_item.setFont(mono)
                p_item = QTableWidgetItem(f"{pct:.1f}%")
                p_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                p_item.setFont(mono)
                self._tbl_valid.setItem(r_idx, 0, v_item)
                self._tbl_valid.setItem(r_idx, 1, c_item)
                self._tbl_valid.setItem(r_idx, 2, p_item)
            self._tbl_valid.resizeColumnsToContents()
            if prof.values_truncated:
                self._lbl_truncated.setText(
                    tr("defvar_truncated_fmt").format(
                        shown=len(prof.valid_values), total=prof.n_unique
                    )
                )
                self._lbl_truncated.setVisible(True)
            else:
                self._lbl_truncated.setVisible(False)
        else:
            self._values_stack.setCurrentIndex(1)
            if prof.min_val is not None and prof.max_val is not None:
                self._lbl_observed_range.setText(
                    tr("defvar_observed_range_fmt").format(
                        min_val=prof.min_val, max_val=prof.max_val
                    )
                )
            else:
                self._lbl_observed_range.setText(tr("defvar_observed_empty"))
            valid_pct = (100.0 * prof.n_valid / total) if total > 0 else 0.0
            self._lbl_valid_count.setText(
                tr("defvar_valid_count_fmt").format(
                    n_valid=prof.n_valid, pct=valid_pct, n_unique=prof.n_unique
                )
            )
            self._update_intervals_badge(prof, eff_level)

    def _update_intervals_badge(self, prof: VariableProfileDTO, eff_level: str) -> None:
        show_badge = (
            self._engine in _CHAID_ENGINES
            and eff_level == "CONTINUOUS"
            and prof.role not in ("target", "weight", "population")
        )
        self._lbl_intervals_badge.setVisible(show_badge)
        if not show_badge:
            return
        cuts = self._staged_intervals.get(prof.name)
        if cuts:
            self._lbl_intervals_badge.setText(
                tr("defvar_intervals_badge_custom").format(n=len(cuts))
            )
        else:
            self._lbl_intervals_badge.setText(tr("defvar_intervals_badge_auto"))

    def _intervals_disabled_reason(self, prof: VariableProfileDTO, eff_level: str) -> str:
        if self._engine not in _CHAID_ENGINES:
            return tr("defvar_intervals_reason_engine")
        if prof.role in ("target", "weight", "population"):
            return tr("defvar_intervals_reason_role")
        if eff_level != "CONTINUOUS":
            return tr("defvar_intervals_reason_non_cont")
        return tr("defvar_intervals_disabled_tip")

    def _update_intervals_controls(self, prof: VariableProfileDTO, eff_level: str) -> None:
        enabled = (
            self._engine in _CHAID_ENGINES
            and eff_level == "CONTINUOUS"
            and prof.role not in ("target", "weight", "population")
        )
        self._btn_intervals.setEnabled(enabled)
        if enabled:
            self._btn_intervals.setToolTip(tr("defvar_intervals_enabled_tip"))
            self._lbl_intervals_hint.setVisible(False)
            self._lbl_intervals_hint.setText("")
        else:
            reason = self._intervals_disabled_reason(prof, eff_level)
            self._btn_intervals.setToolTip(reason)
            self._lbl_intervals_hint.setText(reason)
            self._lbl_intervals_hint.setVisible(True)
        self._update_intervals_badge(prof, eff_level)

    def _on_open_intervals(self) -> None:
        prof = self._profile_by_name[self._current_col]
        col = prof.name
        q_provider = (
            (lambda k, c=col: self._quantile_provider(c, k))
            if self._quantile_provider is not None
            else None
        )
        dlg = IntervalsDialog(
            col,
            n_distinct=prof.n_unique if prof.n_unique > 1 else None,
            initial_cutpoints=self._staged_intervals.get(col),
            quantile_provider=q_provider,
            min_val=_as_finite_float(prof.min_val),
            max_val=_as_finite_float(prof.max_val),
            theme=self._theme,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            cuts = dlg.cutpoints()
            self._staged_intervals[col] = None if cuts is None else list(cuts)
            lvl = self._staged_levels.get(col, prof.current_level)
            self._update_intervals_badge(prof, lvl)

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("define-variable", theme=self._theme))
        for idx, (_code, _key, icon_name) in enumerate(MEASUREMENT_LEVELS):
            if icon_name is not None:
                self._combo_level.setItemIcon(
                    idx, load_icon(icon_name, theme=self._theme)
                )
        self._btn_intervals.setIcon(load_icon("define-split", theme=self._theme))
        self._refresh_list_items()

    # --- Public / Staged Commit API ----------------------------------------

    def profiles(self) -> tuple[VariableProfileDTO, ...]:
        """Return ordered initial VariableProfileDTOs displayed in the list."""
        return self._profiles

    def column_name(self) -> str:
        """Return the currently selected column name."""
        return self._current_col

    def selected_level(self) -> str:
        """Return the staged measurement level code for the currently selected column."""
        return self._staged_levels.get(
            self._current_col, str(self._combo_level.currentData() or "CONTINUOUS")
        )

    def edited_levels(self) -> dict[str, str]:
        """Return staged measurement level mapping for all variables."""
        return dict(self._staged_levels)

    def edited_intervals(self) -> dict[str, list[float] | None]:
        """Return staged CHAID custom interval cutpoints for all variables."""
        return {
            col: (None if cuts is None else list(cuts))
            for col, cuts in self._staged_intervals.items()
        }

    def has_changes(self) -> bool:
        """Return True iff at least one measurement level or interval changed."""
        if self._staged_levels != self._initial_levels:
            return True
        for col, init_cuts in self._initial_intervals.items():
            if self._staged_intervals.get(col) != init_cuts:
                return True
        return False

    def retheme(self, theme: str) -> None:
        """Reload all dialog icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all visible labels for the active language."""
        self.setWindowTitle(tr("wiz2_defvar_title"))
        self._lbl_list_title.setText(tr("defvar_list_title"))
        self._lbl_name.setText(tr("wiz2_defvar_name"))
        self._lbl_role_cap.setText(tr("defvar_role_label"))
        self._lbl_inferred_cap.setText(tr("wiz2_defvar_inferred"))
        self._lbl_level.setText(tr("wiz2_defvar_level"))
        for idx, (_code, i18n_key, _icon_name) in enumerate(MEASUREMENT_LEVELS):
            self._combo_level.setItemText(idx, tr(i18n_key))
        self._btn_set_ordinal.setText(tr("wiz2_defvar_btn_set_ordinal"))
        self._btn_set_nominal.setText(tr("wiz2_defvar_btn_set_nominal"))
        self._group_values.setTitle(tr("defvar_values_group"))
        self._lbl_valid_header.setText(tr("defvar_valid_header"))
        self._tbl_valid.setHorizontalHeaderLabels(
            [
                tr("defvar_col_value"),
                tr("defvar_col_count"),
                tr("defvar_col_pct"),
            ]
        )
        self._btn_intervals.setText(tr("defvar_btn_intervals"))
        self._refresh_list_items()
        if self._current_col in self._profile_by_name:
            self._load_detail(self._current_col)
        localize_button_box(self._buttons)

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
