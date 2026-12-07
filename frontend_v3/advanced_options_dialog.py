"""Engine-conditional Advanced Options dialog for ModelWizard (Layer L2).

Architectural contract (docs/8.0.c section 4.3, DEC-20, EXT-02, BR-08):
- Pure Layer L2 dialog: zero backend_v3, numpy, pandas, or scipy imports.
- Strict Zero-Simulation policy: exposes ONLY real backend parameters backed by
  TreeBuilder and EXT-02 ``engine_params``:
  - Common: ``max_depth`` (2..10, default 4), ``min_child_size`` (10..50000,
    default 50), ``min_child_weight`` (0.0 = None).
  - CHAID / CHAID_EXHAUSTIVE: ``alpha_merge`` (0.05), ``alpha_split`` (0.05).
  - CRT: ``min_impurity_decrease`` (1e-9), ``max_surrogates`` (3).
  - QUEST: ``alpha`` (0.05), ``bonferroni_family`` (2),
    ``qda_root_restriction`` (True).
- Zero controls for cost_matrix, Priors, Scores, 1-SE, or min_parent_size.
"""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import QLocale
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from frontend_v3.i18n import disconnect_language_bus, language_bus, tr
from frontend_v3.icons import load_icon
from frontend_v3.theme import available_themes

__all__ = ["AdvancedOptionsDialog", "ENGINE_DISPLAY_NAMES", "SUPPORTED_ENGINES"]

_DEFAULT_THEME: str = available_themes()[0]

SUPPORTED_ENGINES: tuple[str, ...] = (
    "CHAID",
    "CHAID_EXHAUSTIVE",
    "CRT",
    "QUEST",
)

ENGINE_DISPLAY_NAMES: dict[str, str] = {
    "CHAID": "CHAID",
    "CHAID_EXHAUSTIVE": "CHAID (Exhaustive)",
    "CRT": "C&RT",
    "QUEST": "QUEST",
}

_ENGINE_ICON_MAP: dict[str, str] = {
    "CHAID": "engine-chaid",
    "CHAID_EXHAUSTIVE": "engine-chaid-exhaustive",
    "CRT": "engine-crt",
    "QUEST": "engine-quest",
}


class AdvancedOptionsDialog(QDialog):
    """Modal dialog for common TreeBuilder and engine-specific EXT-02 options."""

    def __init__(
        self,
        engine: str,
        *,
        max_depth: int = 4,
        min_child_size: int = 50,
        min_child_weight: float | None = None,
        has_weight_col: bool = True,
        engine_params: Mapping[str, object] | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        norm_engine = str(engine).strip().upper()
        if norm_engine not in SUPPORTED_ENGINES:
            raise ValueError(
                f"Unsupported engine: {engine!r} (valid: {SUPPORTED_ENGINES})"
            )

        self._engine: str = norm_engine
        self._has_weight_col: bool = bool(has_weight_col)
        self._theme: str = theme
        self._initial_engine_params: dict[str, object] = (
            dict(engine_params) if engine_params is not None else {}
        )
        self._bus_connected: bool = False

        # Engine-specific control handles (only those belonging to self._engine exist).
        self._spin_alpha_merge: QDoubleSpinBox | None = None
        self._spin_alpha_split: QDoubleSpinBox | None = None
        self._spin_min_impurity: QDoubleSpinBox | None = None
        self._spin_max_surrogates: QSpinBox | None = None
        self._spin_quest_alpha: QDoubleSpinBox | None = None
        self._spin_bonferroni_family: QSpinBox | None = None
        self._chk_qda_root: QCheckBox | None = None

        self._lbl_alpha_merge: QLabel | None = None
        self._lbl_alpha_split: QLabel | None = None
        self._lbl_min_impurity: QLabel | None = None
        self._lbl_max_surrogates: QLabel | None = None
        self._lbl_quest_alpha: QLabel | None = None
        self._lbl_bonferroni_family: QLabel | None = None

        self.setModal(True)
        self.setMinimumWidth(420)
        self._build_ui(max_depth, min_child_size, min_child_weight)
        self._refresh_icons()
        self.retranslate_ui()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _build_ui(
        self,
        max_depth: int,
        min_child_size: int,
        min_child_weight: float | None,
    ) -> None:
        layout = QVBoxLayout(self)

        # Common TreeBuilder stopping rules.
        self._group_stopping = QGroupBox()
        stop_form = QFormLayout(self._group_stopping)

        self._lbl_max_depth = QLabel()
        self._spin_max_depth = QSpinBox()
        self._spin_max_depth.setObjectName("spinMaxDepth")
        self._spin_max_depth.setRange(2, 10)
        self._spin_max_depth.setValue(max(2, min(10, int(max_depth))))

        self._lbl_min_child_size = QLabel()
        self._spin_min_child_size = QSpinBox()
        self._spin_min_child_size.setObjectName("spinMinChildSize")
        self._spin_min_child_size.setRange(10, 50000)
        self._spin_min_child_size.setValue(max(10, min(50000, int(min_child_size))))

        self._lbl_min_child_weight = QLabel()
        self._spin_min_child_weight = QDoubleSpinBox()
        self._spin_min_child_weight.setObjectName("spinMinChildWeight")
        self._spin_min_child_weight.setLocale(QLocale.c())
        self._spin_min_child_weight.setDecimals(4)
        self._spin_min_child_weight.setRange(0.0, 1_000_000_000.0)
        self._spin_min_child_weight.setSingleStep(1.0)
        weight_val = 0.0 if min_child_weight is None else max(0.0, float(min_child_weight))
        self._spin_min_child_weight.setValue(weight_val)
        self._spin_min_child_weight.setEnabled(self._has_weight_col)

        stop_form.addRow(self._lbl_max_depth, self._spin_max_depth)
        stop_form.addRow(self._lbl_min_child_size, self._spin_min_child_size)
        stop_form.addRow(self._lbl_min_child_weight, self._spin_min_child_weight)
        layout.addWidget(self._group_stopping)

        # Engine-specific real EXT-02 parameters.
        self._group_engine = QGroupBox()
        eng_form = QFormLayout(self._group_engine)
        ep = self._initial_engine_params

        if self._engine in ("CHAID", "CHAID_EXHAUSTIVE"):
            self._lbl_alpha_merge = QLabel()
            self._spin_alpha_merge = QDoubleSpinBox()
            self._spin_alpha_merge.setObjectName("spinAlphaMerge")
            self._spin_alpha_merge.setLocale(QLocale.c())
            self._spin_alpha_merge.setDecimals(4)
            self._spin_alpha_merge.setRange(0.0001, 0.5000)
            self._spin_alpha_merge.setSingleStep(0.01)
            self._spin_alpha_merge.setValue(float(ep.get("alpha_merge", 0.05)))

            self._lbl_alpha_split = QLabel()
            self._spin_alpha_split = QDoubleSpinBox()
            self._spin_alpha_split.setObjectName("spinAlphaSplit")
            self._spin_alpha_split.setLocale(QLocale.c())
            self._spin_alpha_split.setDecimals(4)
            self._spin_alpha_split.setRange(0.0001, 0.5000)
            self._spin_alpha_split.setSingleStep(0.01)
            self._spin_alpha_split.setValue(float(ep.get("alpha_split", 0.05)))

            eng_form.addRow(self._lbl_alpha_merge, self._spin_alpha_merge)
            eng_form.addRow(self._lbl_alpha_split, self._spin_alpha_split)

        elif self._engine == "CRT":
            self._lbl_min_impurity = QLabel()
            self._spin_min_impurity = QDoubleSpinBox()
            self._spin_min_impurity.setObjectName("spinMinImpurityDecrease")
            self._spin_min_impurity.setLocale(QLocale.c())
            self._spin_min_impurity.setDecimals(9)
            self._spin_min_impurity.setRange(0.0, 1.0)
            self._spin_min_impurity.setSingleStep(0.0001)
            self._spin_min_impurity.setValue(
                float(ep.get("min_impurity_decrease", 1e-9))
            )

            self._lbl_max_surrogates = QLabel()
            self._spin_max_surrogates = QSpinBox()
            self._spin_max_surrogates.setObjectName("spinMaxSurrogates")
            self._spin_max_surrogates.setRange(0, 20)
            self._spin_max_surrogates.setValue(int(ep.get("max_surrogates", 3)))

            eng_form.addRow(self._lbl_min_impurity, self._spin_min_impurity)
            eng_form.addRow(self._lbl_max_surrogates, self._spin_max_surrogates)

        elif self._engine == "QUEST":
            self._lbl_quest_alpha = QLabel()
            self._spin_quest_alpha = QDoubleSpinBox()
            self._spin_quest_alpha.setObjectName("spinQuestAlpha")
            self._spin_quest_alpha.setLocale(QLocale.c())
            self._spin_quest_alpha.setDecimals(4)
            self._spin_quest_alpha.setRange(0.0001, 0.5000)
            self._spin_quest_alpha.setSingleStep(0.01)
            self._spin_quest_alpha.setValue(float(ep.get("alpha", 0.05)))

            self._lbl_bonferroni_family = QLabel()
            self._spin_bonferroni_family = QSpinBox()
            self._spin_bonferroni_family.setObjectName("spinBonferroniFamily")
            self._spin_bonferroni_family.setRange(1, 10)
            self._spin_bonferroni_family.setValue(int(ep.get("bonferroni_family", 2)))

            self._chk_qda_root = QCheckBox()
            self._chk_qda_root.setObjectName("chkQdaRootRestriction")
            self._chk_qda_root.setChecked(bool(ep.get("qda_root_restriction", True)))

            eng_form.addRow(self._lbl_quest_alpha, self._spin_quest_alpha)
            eng_form.addRow(self._lbl_bonferroni_family, self._spin_bonferroni_family)
            eng_form.addRow("", self._chk_qda_root)

        layout.addWidget(self._group_engine)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon(_ENGINE_ICON_MAP[self._engine], theme=self._theme))

    def common_params(self) -> dict[str, object]:
        """Return common TreeBuilder stopping parameters."""
        raw_weight = float(self._spin_min_child_weight.value())
        weight_opt: float | None = (
            None
            if (not self._has_weight_col or raw_weight <= 0.0)
            else raw_weight
        )
        return {
            "max_depth": int(self._spin_max_depth.value()),
            "min_child_size": int(self._spin_min_child_size.value()),
            "min_child_weight": weight_opt,
        }

    def engine_params(self) -> dict[str, object]:
        """Return real EXT-02 engine_params for the active engine only."""
        if self._engine in ("CHAID", "CHAID_EXHAUSTIVE"):
            return {
                "alpha_merge": float(self._spin_alpha_merge.value())
                if self._spin_alpha_merge is not None
                else 0.05,
                "alpha_split": float(self._spin_alpha_split.value())
                if self._spin_alpha_split is not None
                else 0.05,
            }
        if self._engine == "CRT":
            return {
                "min_impurity_decrease": float(self._spin_min_impurity.value())
                if self._spin_min_impurity is not None
                else 1e-9,
                "max_surrogates": int(self._spin_max_surrogates.value())
                if self._spin_max_surrogates is not None
                else 3,
            }
        return {
            "alpha": float(self._spin_quest_alpha.value())
            if self._spin_quest_alpha is not None
            else 0.05,
            "bonferroni_family": int(self._spin_bonferroni_family.value())
            if self._spin_bonferroni_family is not None
            else 2,
            "qda_root_restriction": bool(self._chk_qda_root.isChecked())
            if self._chk_qda_root is not None
            else True,
        }

    def all_params(self) -> dict[str, object]:
        """Return combined common parameters and nested ``engine_params``."""
        out = self.common_params()
        out["engine_params"] = self.engine_params()
        return out

    def retheme(self, theme: str) -> None:
        """Reload dialog icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all visible strings for the active language."""
        display = ENGINE_DISPLAY_NAMES[self._engine]
        self.setWindowTitle(tr("wiz2_adv_title").format(engine=display))
        self._group_stopping.setTitle(tr("wiz2_adv_group_stopping"))
        self._lbl_max_depth.setText(tr("step4_max_depth"))
        self._lbl_min_child_size.setText(tr("step4_min_child"))
        self._lbl_min_child_weight.setText(tr("step4_min_child_weight"))
        tip = (
            tr("step4_min_child_weight_hint")
            if self._has_weight_col
            else tr("wiz2_adv_weight_disabled_tip")
        )
        self._spin_min_child_weight.setToolTip(tip)

        self._group_engine.setTitle(tr("wiz2_adv_group_engine").format(engine=display))
        if self._lbl_alpha_merge is not None:
            self._lbl_alpha_merge.setText(tr("wiz2_adv_alpha_merge"))
        if self._lbl_alpha_split is not None:
            self._lbl_alpha_split.setText(tr("wiz2_adv_alpha_split"))
        if self._lbl_min_impurity is not None:
            self._lbl_min_impurity.setText(tr("wiz2_adv_min_impurity"))
        if self._lbl_max_surrogates is not None:
            self._lbl_max_surrogates.setText(tr("wiz2_adv_max_surrogates"))
        if self._lbl_quest_alpha is not None:
            self._lbl_quest_alpha.setText(tr("wiz2_adv_quest_alpha"))
        if self._lbl_bonferroni_family is not None:
            self._lbl_bonferroni_family.setText(tr("wiz2_adv_bonferroni_family"))
        if self._chk_qda_root is not None:
            self._chk_qda_root.setText(tr("wiz2_adv_qda_root"))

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
