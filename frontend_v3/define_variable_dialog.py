"""Dedicated variable metadata editor dialog for ModelWizard (Layer L2).

Architectural contract (docs/8.0.c section 4.2, DEC-02, REM-13, REM-16):
- Pure Layer L2 dialog: zero backend_v3, numpy, pandas, or scipy imports.
- Consumes plain Python metadata dicts only.
- Exposes read-only column name, inferred type, measurement level selector
  (Continuous / Ordinal / Nominal / Ignore), cardinality/missing summary, and
  inline non-blocking low-cardinality integer alert (REM-16).
- Zero hidden/ghost controls (DEC-02, REM-13), zero hardcoded light icons,
  zero inline hex colors, and idempotent language_bus detachment (MAY-04).
"""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from frontend_v3.i18n import disconnect_language_bus, language_bus, tr
from frontend_v3.icons import load_icon
from frontend_v3.theme import available_themes

__all__ = ["DefineVariableDialog", "MEASUREMENT_LEVELS"]

_DEFAULT_THEME: str = available_themes()[0]

MEASUREMENT_LEVELS: tuple[tuple[str, str, str | None], ...] = (
    ("CONTINUOUS", "wiz2_defvar_level_continuous", "type-continuous"),
    ("ORDINAL", "wiz2_defvar_level_ordinal", "type-ordinal"),
    ("NOMINAL", "wiz2_defvar_level_nominal", "type-nominal"),
    ("IGNORE", "wiz2_defvar_level_ignore", None),
)

_VALID_LEVEL_CODES: frozenset[str] = frozenset(code for code, _, _ in MEASUREMENT_LEVELS)


class DefineVariableDialog(QDialog):
    """Modal editor for a single column's measurement level and metadata."""

    def __init__(
        self,
        column_meta: Mapping[str, object],
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        name = str(column_meta.get("name", "")).strip()
        if not name:
            raise ValueError("column_meta must include a non-empty 'name'")

        self._theme: str = theme
        self._column_name: str = name
        self._inferred_type: str = str(
            column_meta.get("inferred_type", "CONTINUOUS")
        ).strip().upper()
        initial_level = str(
            column_meta.get("current_level", self._inferred_type)
        ).strip().upper()
        if initial_level not in _VALID_LEVEL_CODES:
            initial_level = "CONTINUOUS"

        self._n_unique: int | None = self._parse_optional_int(
            column_meta.get("n_unique")
        )
        self._n_missing: int | None = self._parse_optional_int(
            column_meta.get("n_missing")
        )
        self._n_total: int | None = self._parse_optional_int(
            column_meta.get("n_total")
        )
        self._is_integer: bool = bool(column_meta.get("is_integer", False))
        self._min_val: object = column_meta.get("min_val")
        self._max_val: object = column_meta.get("max_val")
        self._bus_connected: bool = False

        self.setModal(True)
        self.setMinimumWidth(420)
        self._build_ui(initial_level)
        self._refresh_icons()
        self.retranslate_ui()
        self._update_low_card_alert()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @staticmethod
    def _parse_optional_int(raw: object) -> int | None:
        if raw is None or isinstance(raw, bool):
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    def _build_ui(self, initial_level: str) -> None:
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self._lbl_name = QLabel()
        self._edt_name = QLineEdit(self._column_name)
        self._edt_name.setObjectName("edtVarName")
        self._edt_name.setReadOnly(True)

        self._lbl_inferred_cap = QLabel()
        self._lbl_inferred_val = QLabel(self._inferred_type)
        self._lbl_inferred_val.setObjectName("lblInferredType")
        self._lbl_inferred_val.setProperty("role", "secondary")

        self._lbl_level = QLabel()
        self._combo_level = QComboBox()
        self._combo_level.setObjectName("comboMeasurementLevel")
        for code, _i18n_key, _icon_name in MEASUREMENT_LEVELS:
            self._combo_level.addItem("", userData=code)
        idx = self._combo_level.findData(initial_level)
        if idx >= 0:
            self._combo_level.setCurrentIndex(idx)
        self._combo_level.currentIndexChanged.connect(
            lambda _i: self._update_low_card_alert()
        )

        form.addRow(self._lbl_name, self._edt_name)
        form.addRow(self._lbl_inferred_cap, self._lbl_inferred_val)
        form.addRow(self._lbl_level, self._combo_level)
        layout.addLayout(form)

        # Inline non-blocking REM-16 alert for low-cardinality integer columns.
        self._alert_container = QWidget()
        self._alert_container.setObjectName("lowCardAlertBox")
        alert_layout = QVBoxLayout(self._alert_container)
        alert_layout.setContentsMargins(0, 4, 0, 4)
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
        layout.addWidget(self._alert_container)

        # Read-only metadata summary group.
        self._group_summary = QGroupBox()
        summary_form = QFormLayout(self._group_summary)
        self._lbl_card_cap = QLabel()
        self._lbl_card_val = QLabel(
            "—" if self._n_unique is None else str(self._n_unique)
        )
        self._lbl_card_val.setProperty("numeric", True)

        self._lbl_missing_cap = QLabel()
        missing_txt = "—" if self._n_missing is None else str(self._n_missing)
        if self._n_missing is not None and self._n_total and self._n_total > 0:
            pct = (100.0 * self._n_missing) / self._n_total
            missing_txt = f"{self._n_missing} ({pct:.1f}%)"
        self._lbl_missing_val = QLabel(missing_txt)
        self._lbl_missing_val.setProperty("numeric", True)

        self._lbl_range_cap = QLabel()
        if self._min_val is not None and self._max_val is not None:
            range_txt = f"[{self._min_val}, {self._max_val}]"
        else:
            range_txt = "—"
        self._lbl_range_val = QLabel(range_txt)
        self._lbl_range_val.setProperty("numeric", True)

        summary_form.addRow(self._lbl_card_cap, self._lbl_card_val)
        summary_form.addRow(self._lbl_missing_cap, self._lbl_missing_val)
        summary_form.addRow(self._lbl_range_cap, self._lbl_range_val)
        layout.addWidget(self._group_summary)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)

    def _select_level(self, code: str) -> None:
        idx = self._combo_level.findData(code)
        if idx >= 0:
            self._combo_level.setCurrentIndex(idx)

    def _update_low_card_alert(self) -> None:
        show = (
            self._is_integer
            and self._n_unique is not None
            and 2 <= self._n_unique <= 10
            and self.selected_level() == "CONTINUOUS"
        )
        self._alert_container.setVisible(show)
        if show and self._n_unique is not None:
            self._lbl_low_card.setText(
                tr("wiz2_defvar_low_card_alert").format(n=self._n_unique)
            )

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("define-variable", theme=self._theme))
        for idx, (_code, _key, icon_name) in enumerate(MEASUREMENT_LEVELS):
            if icon_name is not None:
                self._combo_level.setItemIcon(
                    idx, load_icon(icon_name, theme=self._theme)
                )

    def column_name(self) -> str:
        """Return the column name being edited."""
        return self._column_name

    def selected_level(self) -> str:
        """Return the chosen measurement level code."""
        return str(self._combo_level.currentData())

    def retheme(self, theme: str) -> None:
        """Reload all dialog icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all visible labels for the active language."""
        self.setWindowTitle(tr("wiz2_defvar_title"))
        self._lbl_name.setText(tr("wiz2_defvar_name"))
        self._lbl_inferred_cap.setText(tr("wiz2_defvar_inferred"))
        self._lbl_level.setText(tr("wiz2_defvar_level"))
        for idx, (_code, i18n_key, _icon_name) in enumerate(MEASUREMENT_LEVELS):
            self._combo_level.setItemText(idx, tr(i18n_key))
        self._btn_set_ordinal.setText(tr("wiz2_defvar_btn_set_ordinal"))
        self._btn_set_nominal.setText(tr("wiz2_defvar_btn_set_nominal"))
        self._group_summary.setTitle(tr("wiz2_defvar_summary_group"))
        self._lbl_card_cap.setText(tr("wiz2_defvar_cardinality"))
        self._lbl_missing_cap.setText(tr("wiz2_defvar_missing"))
        self._lbl_range_cap.setText(tr("wiz2_defvar_range"))
        self._update_low_card_alert()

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
