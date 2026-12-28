"""Modular Layer L2 tab builders for dynamic AdvancedOptionsDialog (DEC-71).

Architectural contract (docs/9.0 section 5.6.2, DEC-37, DEC-47, DEC-71):
- Pure Layer L2 helper module: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hexadecimal color literals (zero hardcoded light icons).
- Zero production assert statements.
- Enforces QLocale.c() dot-decimal formatting on all numeric spinboxes and
  strict visual disabling on inactive branches (DEC-47).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QBrush, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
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

from treegov.gui.i18n import tr
from treegov.gui.view_models import EngineDescriptorDTO, EngineParameterSpecDTO

__all__ = [
    "ChaidTab",
    "CostsTab",
    "CrtTab",
    "GenericEngineTab",
    "PriorsTab",
    "PruningTab",
    "QuestTab",
    "StoppingTab",
    "builtin_engine_descriptor",
    "is_uniform_cost_matrix",
]


def _c_locale() -> QLocale:
    return QLocale.c()


def _parse_finite_float(text: str) -> float | None:
    cleaned = text.strip()
    if not cleaned:
        return None
    try:
        val = float(cleaned)
    except ValueError:
        return None
    return val if math.isfinite(val) else None


def is_uniform_cost_matrix(
    cm: Sequence[Sequence[float]] | None,
) -> bool:
    """Return True if cm is empty/None or has 0.0 diagonal and 1.0 off-diagonals."""
    if not cm:
        return True
    k = len(cm)
    for i, row in enumerate(cm):
        if len(row) != k:
            return False
        for j, val in enumerate(row):
            fval = float(val)
            if i == j:
                if abs(fval) > 1e-12:
                    return False
            elif abs(fval - 1.0) > 1e-12:
                return False
    return True


def builtin_engine_descriptor(engine_id: str) -> EngineDescriptorDTO:
    """Return Layer L2 built-in EngineDescriptorDTO without importing treegov.core."""
    eid = str(engine_id).strip().upper()
    alpha_m = EngineParameterSpecDTO(
        name="alpha_merge", param_type="float", default=0.05,
        min_value=0.0, max_value=1.0, strict_min=True, strict_max=True,
        step=0.01, decimals=4, ui_group="chaid",
    )
    alpha_s = EngineParameterSpecDTO(
        name="alpha_split", param_type="float", default=0.05,
        min_value=0.0, max_value=1.0, strict_min=True, strict_max=True,
        step=0.01, decimals=4, ui_group="chaid",
    )
    chi2_m = EngineParameterSpecDTO(
        name="chi2_method", param_type="enum", default="pearson",
        choices=("pearson", "likelihood_ratio"), ui_group="chaid",
    )
    allow_sm = EngineParameterSpecDTO(
        name="allow_split_merged", param_type="bool", default=False,
        ui_group="chaid",
    )
    bonf_adj = EngineParameterSpecDTO(
        name="bonferroni_adjust", param_type="bool", default=True,
        ui_group="chaid",
    )
    if eid == "CHAID":
        return EngineDescriptorDTO(
            engine_id="CHAID",
            display_name="CHAID",
            family="chi_square",
            supports_pruning=False,
            supports_surrogates=False,
            supports_costs=True,
            supports_cost_sensitive_growth=False,
            supports_priors=False,
            supports_intervals=True,
            supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
            advanced_tabs=("stopping", "chaid", "costs"),
            parameters=(alpha_m, alpha_s, chi2_m, allow_sm, bonf_adj),
            icon_name="engine-chaid",
        )
    if eid == "CHAID_EXHAUSTIVE":
        return EngineDescriptorDTO(
            engine_id="CHAID_EXHAUSTIVE",
            display_name="Exhaustive CHAID",
            family="chi_square",
            supports_pruning=False,
            supports_surrogates=False,
            supports_costs=True,
            supports_cost_sensitive_growth=False,
            supports_priors=False,
            supports_intervals=True,
            supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
            advanced_tabs=("stopping", "chaid", "costs"),
            parameters=(alpha_m, alpha_s, chi2_m, bonf_adj),
            icon_name="engine-chaid-exhaustive",
        )
    if eid == "CRT":
        return EngineDescriptorDTO(
            engine_id="CRT",
            display_name="C&RT",
            family="impurity",
            supports_pruning=True,
            supports_surrogates=True,
            supports_costs=True,
            supports_cost_sensitive_growth=True,
            supports_priors=True,
            supports_intervals=False,
            supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
            advanced_tabs=("stopping", "crt", "pruning", "priors", "costs"),
            parameters=(
                EngineParameterSpecDTO(
                    name="criterion", param_type="enum", default="gini",
                    choices=("gini", "twoing", "ordered_twoing"), ui_group="crt",
                ),
                EngineParameterSpecDTO(
                    name="min_impurity_decrease", param_type="float", default=1e-9,
                    min_value=0.0, max_value=1.0, step=1e-4, decimals=9, ui_group="crt",
                ),
                EngineParameterSpecDTO(
                    name="max_exhaustive_cardinality", param_type="int", default=10,
                    min_value=2, max_value=20, step=1.0, ui_group="crt",
                ),
                EngineParameterSpecDTO(
                    name="max_surrogates", param_type="int", default=3,
                    min_value=0, max_value=20, step=1.0, ui_group="crt",
                ),
            ),
            icon_name="engine-crt",
        )
    if eid == "QUEST":
        return EngineDescriptorDTO(
            engine_id="QUEST",
            display_name="QUEST",
            family="unbiased_statistical",
            supports_pruning=True,
            supports_surrogates=False,
            supports_costs=True,
            supports_cost_sensitive_growth=True,
            supports_priors=True,
            supports_intervals=False,
            supported_target_types=("BINARY", "CATEGORICAL"),
            advanced_tabs=("stopping", "quest", "pruning", "priors", "costs"),
            parameters=(
                EngineParameterSpecDTO(
                    name="alpha", param_type="float", default=0.05,
                    min_value=0.0, max_value=1.0, strict_min=True, strict_max=True,
                    step=0.01, decimals=4, ui_group="quest",
                ),
                EngineParameterSpecDTO(
                    name="bonferroni_family", param_type="int", default=2,
                    min_value=1, max_value=10, step=1.0, ui_group="quest",
                ),
                EngineParameterSpecDTO(
                    name="max_exhaustive_cardinality", param_type="int", default=10,
                    min_value=2, max_value=20, step=1.0, ui_group="quest",
                ),
                EngineParameterSpecDTO(
                    name="qda_root_restriction", param_type="bool", default=True,
                    ui_group="quest",
                ),
            ),
            icon_name="engine-quest",
        )
    raise ValueError(
        f"Unsupported engine: {engine_id!r} "
        "(valid: ('CHAID', 'CHAID_EXHAUSTIVE', 'CRT', 'QUEST'))"
    )


class StoppingTab(QWidget):
    """Common TreeBuilder stopping rules tab (max_depth, min_parent, min_child)."""

    def __init__(
        self,
        *,
        max_depth: int = 4,
        min_parent_size: int | None = None,
        min_child_size: int = 50,
        min_child_weight: float | None = None,
        has_weight_col: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._has_weight_col = bool(has_weight_col)
        form = QFormLayout(self)

        self._lbl_max_depth = QLabel(self)
        self.spin_max_depth = QSpinBox(self)
        self.spin_max_depth.setObjectName("spinMaxDepth")
        self.spin_max_depth.setLocale(_c_locale())
        self.spin_max_depth.setRange(0, 20)
        self.spin_max_depth.setValue(max(0, min(20, int(max_depth))))

        self.chk_min_parent = QCheckBox(self)
        self.chk_min_parent.setObjectName("chkMinParentEnabled")
        self.spin_min_parent = QSpinBox(self)
        self.spin_min_parent.setObjectName("spinMinParentSize")
        self.spin_min_parent.setLocale(_c_locale())
        self.spin_min_parent.setRange(2, 100_000)
        default_parent = (
            max(2, int(min_parent_size))
            if min_parent_size is not None
            else max(100, 2 * max(1, int(min_child_size)))
        )
        self.spin_min_parent.setValue(min(100_000, default_parent))
        parent_on = min_parent_size is not None
        self.chk_min_parent.setChecked(parent_on)
        self.spin_min_parent.setEnabled(parent_on)
        self.chk_min_parent.toggled.connect(self.spin_min_parent.setEnabled)

        self._lbl_min_child = QLabel(self)
        self.spin_min_child = QSpinBox(self)
        self.spin_min_child.setObjectName("spinMinChildSize")
        self.spin_min_child.setLocale(_c_locale())
        self.spin_min_child.setRange(1, 50_000)
        self.spin_min_child.setValue(max(1, min(50_000, int(min_child_size))))

        self._lbl_min_weight = QLabel(self)
        self.spin_min_weight = QDoubleSpinBox(self)
        self.spin_min_weight.setObjectName("spinMinChildWeight")
        self.spin_min_weight.setLocale(_c_locale())
        self.spin_min_weight.setDecimals(4)
        self.spin_min_weight.setRange(0.0, 1_000_000_000.0)
        self.spin_min_weight.setSingleStep(1.0)
        wval = 0.0 if min_child_weight is None else max(0.0, float(min_child_weight))
        self.spin_min_weight.setValue(wval)
        self.spin_min_weight.setEnabled(self._has_weight_col)

        form.addRow(self._lbl_max_depth, self.spin_max_depth)
        form.addRow(self.chk_min_parent, self.spin_min_parent)
        form.addRow(self._lbl_min_child, self.spin_min_child)
        form.addRow(self._lbl_min_weight, self.spin_min_weight)

    def values(self) -> dict[str, object]:
        raw_w = float(self.spin_min_weight.value())
        w_opt = None if (not self._has_weight_col or raw_w <= 0.0) else raw_w
        parent_opt = (
            int(self.spin_min_parent.value())
            if self.chk_min_parent.isChecked()
            else None
        )
        return {
            "max_depth": int(self.spin_max_depth.value()),
            "min_parent_size": parent_opt,
            "min_child_size": int(self.spin_min_child.value()),
            "min_child_weight": w_opt,
        }

    def retranslate_ui(self) -> None:
        self._lbl_max_depth.setText(tr("step4_max_depth"))
        self._lbl_max_depth.setToolTip(tr("wiz2_adv_max_depth_tip"))
        self.spin_max_depth.setToolTip(tr("wiz2_adv_max_depth_tip"))
        self.chk_min_parent.setText(tr("wiz2_adv_min_parent_size"))
        self.spin_min_parent.setToolTip(tr("wiz2_adv_min_parent_tip"))
        self._lbl_min_child.setText(tr("step4_min_child"))
        self._lbl_min_weight.setText(tr("step4_min_child_weight"))
        self.spin_min_weight.setToolTip(
            tr("step4_min_child_weight_hint")
            if self._has_weight_col
            else tr("wiz2_adv_weight_disabled_tip")
        )


class ChaidTab(QWidget):
    """CHAID / Exhaustive CHAID engine-specific parameters tab (DEC-67, DEC-71)."""

    def __init__(
        self,
        descriptor: EngineDescriptorDTO,
        engine_params: Mapping[str, object],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        param_names = {p.name for p in descriptor.parameters}
        self._supports_resplit = "allow_split_merged" in param_names

        root = QVBoxLayout(self)
        form = QFormLayout()

        self._lbl_chi2 = QLabel(self)
        self.combo_chi2 = QComboBox(self)
        self.combo_chi2.setObjectName("comboChaidChi2Method")
        self.combo_chi2.addItem("", "pearson")
        self.combo_chi2.addItem("", "likelihood_ratio")
        cur_chi2 = str(engine_params.get("chi2_method", "pearson")).strip().lower()
        idx = self.combo_chi2.findData(cur_chi2)
        self.combo_chi2.setCurrentIndex(idx if idx >= 0 else 0)

        self._lbl_alpha_merge = QLabel(self)
        self.spin_alpha_merge = QDoubleSpinBox(self)
        self.spin_alpha_merge.setObjectName("spinAlphaMerge")
        self.spin_alpha_merge.setLocale(_c_locale())
        self.spin_alpha_merge.setDecimals(4)
        self.spin_alpha_merge.setRange(0.0001, 0.5000)
        self.spin_alpha_merge.setSingleStep(0.01)
        self.spin_alpha_merge.setValue(float(engine_params.get("alpha_merge", 0.05)))

        self._lbl_alpha_split = QLabel(self)
        self.spin_alpha_split = QDoubleSpinBox(self)
        self.spin_alpha_split.setObjectName("spinAlphaSplit")
        self.spin_alpha_split.setLocale(_c_locale())
        self.spin_alpha_split.setDecimals(4)
        self.spin_alpha_split.setRange(0.0001, 0.5000)
        self.spin_alpha_split.setSingleStep(0.01)
        self.spin_alpha_split.setValue(float(engine_params.get("alpha_split", 0.05)))

        self.chk_allow_split_merged = QCheckBox(self)
        self.chk_allow_split_merged.setObjectName("chkAllowSplitMerged")
        self.chk_allow_split_merged.setEnabled(self._supports_resplit)
        self.chk_allow_split_merged.setChecked(
            bool(engine_params.get("allow_split_merged", False))
            if self._supports_resplit
            else False
        )

        self.chk_bonferroni = QCheckBox(self)
        self.chk_bonferroni.setObjectName("chkBonferroniAdjust")
        self.chk_bonferroni.setChecked(
            bool(engine_params.get("bonferroni_adjust", True))
        )

        form.addRow(self._lbl_chi2, self.combo_chi2)
        form.addRow(self._lbl_alpha_merge, self.spin_alpha_merge)
        form.addRow(self._lbl_alpha_split, self.spin_alpha_split)
        form.addRow("", self.chk_allow_split_merged)
        form.addRow("", self.chk_bonferroni)
        root.addLayout(form)

        # Amber MRM warning banner visible only when Bonferroni adjustment is unchecked.
        self.bonf_warning = QFrame(self)
        self.bonf_warning.setObjectName("chaidBonferroniWarning")
        self.bonf_warning.setProperty("severity", "warn")
        warn_lay = QHBoxLayout(self.bonf_warning)
        warn_lay.setContentsMargins(10, 6, 10, 6)
        self._lbl_bonf_warn = QLabel(self.bonf_warning)
        self._lbl_bonf_warn.setObjectName("lblChaidBonferroniWarning")
        self._lbl_bonf_warn.setWordWrap(True)
        warn_lay.addWidget(self._lbl_bonf_warn, 1)
        root.addWidget(self.bonf_warning)
        root.addStretch(1)

        self.bonf_warning.setVisible(not self.chk_bonferroni.isChecked())
        self.chk_bonferroni.toggled.connect(
            lambda checked: self.bonf_warning.setVisible(not checked)
        )

    def engine_params(self) -> dict[str, object]:
        out: dict[str, object] = {
            "alpha_merge": float(self.spin_alpha_merge.value()),
            "alpha_split": float(self.spin_alpha_split.value()),
            "chi2_method": str(self.combo_chi2.currentData() or "pearson"),
            "bonferroni_adjust": bool(self.chk_bonferroni.isChecked()),
        }
        if self._supports_resplit:
            out["allow_split_merged"] = bool(self.chk_allow_split_merged.isChecked())
        return out

    def retranslate_ui(self) -> None:
        self._lbl_chi2.setText(tr("wiz2_adv_chi2_method"))
        self.combo_chi2.setItemText(0, tr("wiz2_adv_chi2_pearson"))
        self.combo_chi2.setItemText(1, tr("wiz2_adv_chi2_lr"))
        self._lbl_alpha_merge.setText(tr("wiz2_adv_alpha_merge"))
        self._lbl_alpha_split.setText(tr("wiz2_adv_alpha_split"))
        self.chk_allow_split_merged.setText(tr("wiz2_adv_allow_split_merged"))
        self.chk_allow_split_merged.setToolTip(
            tr("wiz2_adv_allow_split_merged_tip")
            if self._supports_resplit
            else tr("wiz2_adv_allow_split_merged_disabled_tip")
        )
        self.chk_bonferroni.setText(tr("wiz2_adv_bonferroni_adjust"))
        self._lbl_bonf_warn.setText(tr("wiz2_adv_bonferroni_warn"))


class CrtTab(QWidget):
    """C&RT engine-specific parameters tab (criterion, impurity, surrogates)."""

    def __init__(
        self,
        engine_params: Mapping[str, object],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        form = QFormLayout(self)

        self._lbl_criterion = QLabel(self)
        self.combo_criterion = QComboBox(self)
        self.combo_criterion.setObjectName("comboCrtCriterion")
        self.combo_criterion.addItem("", "gini")
        self.combo_criterion.addItem("", "twoing")
        self.combo_criterion.addItem("", "ordered_twoing")
        cur_crit = str(engine_params.get("criterion", "gini")).strip().lower()
        idx = self.combo_criterion.findData(cur_crit)
        self.combo_criterion.setCurrentIndex(idx if idx >= 0 else 0)

        self._lbl_min_impurity = QLabel(self)
        self.spin_min_impurity = QDoubleSpinBox(self)
        self.spin_min_impurity.setObjectName("spinMinImpurityDecrease")
        self.spin_min_impurity.setLocale(_c_locale())
        self.spin_min_impurity.setDecimals(9)
        self.spin_min_impurity.setRange(0.0, 1.0)
        self.spin_min_impurity.setSingleStep(0.0001)
        self.spin_min_impurity.setValue(
            float(engine_params.get("min_impurity_decrease", 1e-9))
        )

        self._lbl_max_surrogates = QLabel(self)
        self.spin_max_surrogates = QSpinBox(self)
        self.spin_max_surrogates.setObjectName("spinMaxSurrogates")
        self.spin_max_surrogates.setLocale(_c_locale())
        self.spin_max_surrogates.setRange(0, 20)
        self.spin_max_surrogates.setValue(int(engine_params.get("max_surrogates", 3)))

        form.addRow(self._lbl_criterion, self.combo_criterion)
        form.addRow(self._lbl_min_impurity, self.spin_min_impurity)
        form.addRow(self._lbl_max_surrogates, self.spin_max_surrogates)

    def engine_params(self) -> dict[str, object]:
        return {
            "criterion": str(self.combo_criterion.currentData() or "gini"),
            "min_impurity_decrease": float(self.spin_min_impurity.value()),
            "max_surrogates": int(self.spin_max_surrogates.value()),
        }

    def retranslate_ui(self) -> None:
        self._lbl_criterion.setText(tr("wiz2_adv_crt_criterion"))
        self.combo_criterion.setItemText(0, tr("wiz2_adv_crt_gini"))
        self.combo_criterion.setItemText(1, tr("wiz2_adv_crt_twoing"))
        self.combo_criterion.setItemText(2, tr("wiz2_adv_crt_ordered_twoing"))
        self._lbl_min_impurity.setText(tr("wiz2_adv_min_impurity"))
        self._lbl_max_surrogates.setText(tr("wiz2_adv_max_surrogates"))


class QuestTab(QWidget):
    """QUEST engine-specific parameters tab (alpha, bonferroni_family, QDA)."""

    def __init__(
        self,
        engine_params: Mapping[str, object],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        form = QFormLayout(self)

        self._lbl_alpha = QLabel(self)
        self.spin_alpha = QDoubleSpinBox(self)
        self.spin_alpha.setObjectName("spinQuestAlpha")
        self.spin_alpha.setLocale(_c_locale())
        self.spin_alpha.setDecimals(4)
        self.spin_alpha.setRange(0.0001, 0.5000)
        self.spin_alpha.setSingleStep(0.01)
        self.spin_alpha.setValue(float(engine_params.get("alpha", 0.05)))

        self._lbl_bonf_family = QLabel(self)
        self.spin_bonf_family = QSpinBox(self)
        self.spin_bonf_family.setObjectName("spinBonferroniFamily")
        self.spin_bonf_family.setLocale(_c_locale())
        self.spin_bonf_family.setRange(1, 10)
        self.spin_bonf_family.setValue(int(engine_params.get("bonferroni_family", 2)))

        self.chk_qda_root = QCheckBox(self)
        self.chk_qda_root.setObjectName("chkQdaRootRestriction")
        self.chk_qda_root.setChecked(bool(engine_params.get("qda_root_restriction", True)))

        form.addRow(self._lbl_alpha, self.spin_alpha)
        form.addRow(self._lbl_bonf_family, self.spin_bonf_family)
        form.addRow("", self.chk_qda_root)

    def engine_params(self) -> dict[str, object]:
        return {
            "alpha": float(self.spin_alpha.value()),
            "bonferroni_family": int(self.spin_bonf_family.value()),
            "qda_root_restriction": bool(self.chk_qda_root.isChecked()),
        }

    def retranslate_ui(self) -> None:
        self._lbl_alpha.setText(tr("wiz2_adv_quest_alpha"))
        self._lbl_bonf_family.setText(tr("wiz2_adv_bonferroni_family"))
        self.chk_qda_root.setText(tr("wiz2_adv_qda_root"))


class GenericEngineTab(QWidget):
    """Auto-generated parameter tab for future registered white-box engines."""

    def __init__(
        self,
        descriptor: EngineDescriptorDTO,
        engine_params: Mapping[str, object],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._controls: dict[str, tuple[EngineParameterSpecDTO, QWidget]] = {}
        form = QFormLayout(self)

        for pspec in descriptor.parameters:
            val = engine_params.get(pspec.name, pspec.default)
            if pspec.param_type == "bool":
                chk = QCheckBox(pspec.name, self)
                chk.setObjectName(f"chkParam_{pspec.name}")
                chk.setChecked(bool(val))
                if pspec.description:
                    chk.setToolTip(pspec.description)
                form.addRow("", chk)
                self._controls[pspec.name] = (pspec, chk)
            elif pspec.param_type == "enum":
                cmb = QComboBox(self)
                cmb.setObjectName(f"comboParam_{pspec.name}")
                for choice in pspec.choices:
                    cmb.addItem(choice, choice)
                pos = cmb.findData(str(val))
                cmb.setCurrentIndex(pos if pos >= 0 else 0)
                if pspec.description:
                    cmb.setToolTip(pspec.description)
                form.addRow(QLabel(pspec.name, self), cmb)
                self._controls[pspec.name] = (pspec, cmb)
            elif pspec.param_type == "int":
                sp = QSpinBox(self)
                sp.setObjectName(f"spinParam_{pspec.name}")
                sp.setLocale(_c_locale())
                lo = int(pspec.min_value) if pspec.min_value is not None else -1_000_000
                hi = int(pspec.max_value) if pspec.max_value is not None else 1_000_000
                sp.setRange(lo, hi)
                sp.setValue(int(val))  # type: ignore[arg-type]
                if pspec.description:
                    sp.setToolTip(pspec.description)
                form.addRow(QLabel(pspec.name, self), sp)
                self._controls[pspec.name] = (pspec, sp)
            else:
                dsp = QDoubleSpinBox(self)
                dsp.setObjectName(f"spinParam_{pspec.name}")
                dsp.setLocale(_c_locale())
                dsp.setDecimals(pspec.decimals if pspec.decimals is not None else 4)
                lo_f = float(pspec.min_value) if pspec.min_value is not None else -1e9
                hi_f = float(pspec.max_value) if pspec.max_value is not None else 1e9
                dsp.setRange(lo_f, hi_f)
                if pspec.step is not None:
                    dsp.setSingleStep(float(pspec.step))
                dsp.setValue(float(val))  # type: ignore[arg-type]
                if pspec.description:
                    dsp.setToolTip(pspec.description)
                form.addRow(QLabel(pspec.name, self), dsp)
                self._controls[pspec.name] = (pspec, dsp)

    def engine_params(self) -> dict[str, object]:
        out: dict[str, object] = {}
        for name, (pspec, widget) in self._controls.items():
            if isinstance(widget, QCheckBox):
                out[name] = bool(widget.isChecked())
            elif isinstance(widget, QComboBox):
                out[name] = str(widget.currentData() or pspec.default)
            elif isinstance(widget, QSpinBox):
                out[name] = int(widget.value())
            elif isinstance(widget, QDoubleSpinBox):
                out[name] = float(widget.value())
        return out

    def retranslate_ui(self) -> None:
        return None


class PruningTab(QWidget):
    """Automated 1-SE cost-complexity pruning tab (CRT / QUEST only, DEC-69)."""

    def __init__(
        self,
        *,
        auto_prune: bool = False,
        se_multiplier: float = 1.0,
        validation_scheme: str = "holdout",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._is_unvalidated = str(validation_scheme).strip().lower() == "none"

        root = QVBoxLayout(self)
        self.chk_auto_prune = QCheckBox(self)
        self.chk_auto_prune.setObjectName("chkAutoPrune")
        self.chk_auto_prune.setChecked(bool(auto_prune) and not self._is_unvalidated)
        root.addWidget(self.chk_auto_prune)

        self._rule_box = QWidget(self)
        rule_lay = QVBoxLayout(self._rule_box)
        rule_lay.setContentsMargins(20, 4, 0, 4)

        self._btn_group = QButtonGroup(self)
        self._btn_group.setExclusive(True)
        self.rb_min_risk = QRadioButton(self._rule_box)
        self.rb_min_risk.setObjectName("rbPruneMinRisk")
        self.rb_se_rule = QRadioButton(self._rule_box)
        self.rb_se_rule.setObjectName("rbPruneSeRule")
        self._btn_group.addButton(self.rb_min_risk)
        self._btn_group.addButton(self.rb_se_rule)

        mult = max(0.0, min(2.5, float(se_multiplier)))
        if mult <= 1e-12:
            self.rb_min_risk.setChecked(True)
        else:
            self.rb_se_rule.setChecked(True)

        se_row = QHBoxLayout()
        se_row.setContentsMargins(24, 0, 0, 0)
        self._lbl_se = QLabel(self._rule_box)
        self.spin_se = QDoubleSpinBox(self._rule_box)
        self.spin_se.setObjectName("spinSeMultiplier")
        self.spin_se.setLocale(_c_locale())
        self.spin_se.setDecimals(2)
        self.spin_se.setRange(0.0, 2.5)
        self.spin_se.setSingleStep(0.25)
        self.spin_se.setValue(1.0 if mult <= 1e-12 else mult)
        se_row.addWidget(self._lbl_se)
        se_row.addWidget(self.spin_se)
        se_row.addStretch(1)

        self._lbl_hint = QLabel(self._rule_box)
        self._lbl_hint.setObjectName("lblPruneSeHint")
        self._lbl_hint.setProperty("role", "secondary")
        self._lbl_hint.setWordWrap(True)

        rule_lay.addWidget(self.rb_min_risk)
        rule_lay.addWidget(self.rb_se_rule)
        rule_lay.addLayout(se_row)
        rule_lay.addWidget(self._lbl_hint)
        root.addWidget(self._rule_box)
        root.addStretch(1)

        self.chk_auto_prune.toggled.connect(lambda _c: self._sync_enabled())
        self.rb_min_risk.toggled.connect(lambda _c: self._sync_enabled())
        self.rb_se_rule.toggled.connect(lambda _c: self._sync_enabled())
        self._sync_enabled()

    def _sync_enabled(self) -> None:
        if self._is_unvalidated:
            self.chk_auto_prune.setChecked(False)
            self.chk_auto_prune.setEnabled(False)
            self._rule_box.setEnabled(False)
            self.rb_min_risk.setEnabled(False)
            self.rb_se_rule.setEnabled(False)
            self.spin_se.setEnabled(False)
            return
        self.chk_auto_prune.setEnabled(True)
        on = self.chk_auto_prune.isChecked()
        self._rule_box.setEnabled(on)
        self.rb_min_risk.setEnabled(on)
        self.rb_se_rule.setEnabled(on)
        self.spin_se.setEnabled(on and self.rb_se_rule.isChecked())

    def values(self) -> dict[str, object]:
        if self._is_unvalidated or not self.chk_auto_prune.isChecked():
            return {"auto_prune": False, "se_multiplier": 1.0}
        se_val = (
            0.0 if self.rb_min_risk.isChecked() else float(self.spin_se.value())
        )
        return {"auto_prune": True, "se_multiplier": se_val}

    def retranslate_ui(self) -> None:
        self.chk_auto_prune.setText(tr("wiz2_adv_prune_auto_chk"))
        self.rb_min_risk.setText(tr("wiz2_adv_prune_min_risk"))
        self.rb_se_rule.setText(tr("wiz2_adv_prune_se_rule"))
        self._lbl_se.setText(tr("wiz2_adv_prune_se_mult"))
        self._lbl_hint.setText(tr("wiz2_adv_prune_se_hint"))
        tip = (
            tr("wiz2_adv_prune_unvalidated_tip")
            if self._is_unvalidated
            else tr("wiz2_adv_prune_auto_tip")
        )
        self.chk_auto_prune.setToolTip(tip)
        self._rule_box.setToolTip(tip)


class PriorsTab(QWidget):
    """Class priors configuration tab (CRT / QUEST only, DEC-68)."""

    validation_changed = Signal(bool)

    def __init__(
        self,
        *,
        class_labels: Sequence[str],
        priors_mode: str = "training",
        priors_vector: Sequence[float] | None = None,
        adjust_priors_by_costs: bool = False,
        cost_matrix_active: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._labels = tuple(str(x) for x in class_labels) or ("1", "0")
        self._cost_matrix_active = bool(cost_matrix_active)
        self._updating_table = False
        self._spinboxes: list[QDoubleSpinBox] = []

        root = QVBoxLayout(self)
        self._btn_group = QButtonGroup(self)
        self._btn_group.setExclusive(True)
        self.rb_training = QRadioButton(self)
        self.rb_training.setObjectName("rbPriorsTraining")
        self.rb_equal = QRadioButton(self)
        self.rb_equal.setObjectName("rbPriorsEqual")
        self.rb_custom = QRadioButton(self)
        self.rb_custom.setObjectName("rbPriorsCustom")
        for rb in (self.rb_training, self.rb_equal, self.rb_custom):
            self._btn_group.addButton(rb)
            root.addWidget(rb)

        norm_mode = str(priors_mode or "training").strip().lower()
        if norm_mode == "equal":
            self.rb_equal.setChecked(True)
        elif norm_mode == "custom":
            self.rb_custom.setChecked(True)
        else:
            self.rb_training.setChecked(True)

        self.tbl_priors = QTableWidget(len(self._labels), 2, self)
        self.tbl_priors.setObjectName("tblCustomPriors")
        self.tbl_priors.verticalHeader().setVisible(False)
        self.tbl_priors.verticalHeader().setMinimumSectionSize(32)
        self.tbl_priors.verticalHeader().setDefaultSectionSize(34)
        self.tbl_priors.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.tbl_priors.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Fixed
        )
        self.tbl_priors.setColumnWidth(1, 160)
        self.tbl_priors.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._populate_priors_table(priors_vector)
        root.addWidget(self.tbl_priors, 1)

        action_row = QHBoxLayout()
        self.btn_normalize = QPushButton(self)
        self.btn_normalize.setObjectName("btnNormalizePriors")
        self.btn_normalize.clicked.connect(self.normalize_priors)
        self.lbl_sum = QLabel(self)
        self.lbl_sum.setObjectName("lblPriorsSum")
        self.lbl_sum.setProperty("numeric", True)
        action_row.addWidget(self.btn_normalize)
        action_row.addStretch(1)
        action_row.addWidget(self.lbl_sum)
        root.addLayout(action_row)

        self.chk_adjust_by_costs = QCheckBox(self)
        self.chk_adjust_by_costs.setObjectName("chkAdjustPriorsByCosts")
        self.chk_adjust_by_costs.setChecked(
            bool(adjust_priors_by_costs) and self._cost_matrix_active
        )
        root.addWidget(self.chk_adjust_by_costs)

        self.lbl_adj_costs_hint = QLabel(self)
        self.lbl_adj_costs_hint.setObjectName("lblAdjustPriorsHint")
        self.lbl_adj_costs_hint.setProperty("role", "secondary")
        self.lbl_adj_costs_hint.setWordWrap(True)
        self.lbl_adj_costs_hint.setIndent(22)
        root.addWidget(self.lbl_adj_costs_hint)

        self.rb_training.toggled.connect(lambda _c: self._sync_state())
        self.rb_equal.toggled.connect(lambda _c: self._sync_state())
        self.rb_custom.toggled.connect(lambda _c: self._sync_state())
        self.tbl_priors.itemChanged.connect(self._on_item_changed)
        self.tbl_priors.cellClicked.connect(self._focus_row_spin)
        self._sync_state()

    def _focus_row_spin(self, row: int, col: int) -> None:
        if col == 1 and 0 <= row < len(self._spinboxes):
            spin = self._spinboxes[row]
            if spin.isEnabled():
                if (le := spin.lineEdit()) is not None:
                    le.setFocus(Qt.FocusReason.MouseFocusReason)
                else:
                    spin.setFocus(Qt.FocusReason.MouseFocusReason)

    def _populate_priors_table(self, priors_vector: Sequence[float] | None) -> None:
        k = len(self._labels)
        vals = (
            [float(v) for v in priors_vector]
            if priors_vector is not None and len(priors_vector) == k
            else [1.0 / k] * k
        )
        transparent_brush = QBrush(Qt.GlobalColor.transparent)
        self._spinboxes = []
        self._updating_table = True
        try:
            for row, (lbl, val) in enumerate(zip(self._labels, vals)):
                it_cls = QTableWidgetItem(lbl)
                it_cls.setFlags(it_cls.flags() & ~Qt.ItemFlag.ItemIsEditable)
                clamped = max(0.000001, min(1.0, float(val)))
                it_val = QTableWidgetItem(f"{clamped:.6f}")
                it_val.setFlags(
                    it_val.flags()
                    & ~(Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsSelectable)
                )
                it_val.setForeground(transparent_brush)
                it_val.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                self.tbl_priors.setItem(row, 0, it_cls)
                self.tbl_priors.setItem(row, 1, it_val)

                spin = QDoubleSpinBox(self.tbl_priors)
                spin.setObjectName(f"spinPrior_{row}")
                spin.setLocale(_c_locale())
                spin.setDecimals(6)
                spin.setRange(0.000001, 1.0)
                spin.setSingleStep(0.05)
                spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
                spin.setFrame(True)
                spin.setReadOnly(False)
                spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                if (le := spin.lineEdit()) is not None:
                    le.setReadOnly(False)
                spin.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                spin.setValue(clamped)
                spin.valueChanged.connect(
                    lambda v, r=row: self._on_spin_changed(r, v)
                )
                self.tbl_priors.setCellWidget(row, 1, spin)
                self._spinboxes.append(spin)
        finally:
            self._updating_table = False

    def _on_spin_changed(self, row: int, value: float) -> None:
        if self._updating_table:
            return
        self._updating_table = True
        try:
            if (it := self.tbl_priors.item(row, 1)) is not None:
                it.setText(f"{float(value):.6f}")
        finally:
            self._updating_table = False
        self._sync_state()

    def set_cost_matrix_active(self, active: bool) -> None:
        self._cost_matrix_active = bool(active)
        if not self._cost_matrix_active:
            self.chk_adjust_by_costs.setChecked(False)
        self.chk_adjust_by_costs.setEnabled(self._cost_matrix_active)
        self.chk_adjust_by_costs.setToolTip(
            tr("wiz2_adv_priors_adj_costs_tip")
            if self._cost_matrix_active
            else tr("wiz2_adv_priors_adj_costs_disabled_tip")
        )
        self.lbl_adj_costs_hint.setVisible(not self._cost_matrix_active)

    def _read_custom_values(self) -> tuple[list[float] | None, float]:
        vals: list[float] = []
        for row in range(self.tbl_priors.rowCount()):
            item = self.tbl_priors.item(row, 1)
            parsed = _parse_finite_float(item.text() if item is not None else "")
            if parsed is None or parsed <= 0.0:
                return None, float("nan")
            vals.append(parsed)
        return vals, math.fsum(vals)

    def is_valid(self) -> bool:
        if not self.rb_custom.isChecked():
            return True
        vals, total = self._read_custom_values()
        return vals is not None and math.isfinite(total) and abs(total - 1.0) <= 1e-6

    def normalize_priors(self) -> None:
        vals, total = self._read_custom_values()
        if vals is None or not math.isfinite(total) or total <= 0.0:
            k = max(1, self.tbl_priors.rowCount())
            vals = [1.0 / k] * k
            total = 1.0
        normed = [v / total for v in vals]
        # Adjust last entry for exact 1.000000 sum.
        if len(normed) >= 2:
            rounded = [round(v, 6) for v in normed[:-1]]
            last = max(1e-6, round(1.0 - sum(rounded), 6))
            normed = [*rounded, last]
        self._updating_table = True
        try:
            for row, v in enumerate(normed):
                item = self.tbl_priors.item(row, 1)
                if item is not None:
                    item.setText(f"{v:.6f}")
                if row < len(self._spinboxes):
                    self._spinboxes[row].setValue(v)
        finally:
            self._updating_table = False
        self._sync_state()

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_table:
            return
        if item.column() == 1:
            parsed = _parse_finite_float(item.text())
            row = item.row()
            if parsed is not None and parsed > 0.0 and row < len(self._spinboxes):
                self._updating_table = True
                try:
                    self._spinboxes[row].setValue(max(0.000001, min(1.0, parsed)))
                finally:
                    self._updating_table = False
        self._sync_state()

    def _sync_state(self) -> None:
        custom_on = self.rb_custom.isChecked()
        self.tbl_priors.setEnabled(custom_on)
        self.btn_normalize.setEnabled(custom_on)
        for spin in self._spinboxes:
            spin.setEnabled(custom_on)
        self.set_cost_matrix_active(self._cost_matrix_active)

        valid = self.is_valid()
        if custom_on:
            vals, total = self._read_custom_values()
            if vals is None or not math.isfinite(total):
                self.lbl_sum.setText(tr("wiz2_adv_priors_sum_invalid"))
                self.lbl_sum.setProperty("severity", "crit")
            else:
                self.lbl_sum.setText(
                    tr("wiz2_adv_priors_sum_fmt").format(total=f"{total:.6f}")
                )
                self.lbl_sum.setProperty("severity", "ok" if valid else "crit")
        else:
            self.lbl_sum.setText("")
            self.lbl_sum.setProperty("severity", "")
        if (st := self.lbl_sum.style()) is not None:
            st.unpolish(self.lbl_sum)
            st.polish(self.lbl_sum)
        self.validation_changed.emit(valid)

    def values(self) -> dict[str, object]:
        adj = bool(self.chk_adjust_by_costs.isChecked()) and self._cost_matrix_active
        if self.rb_equal.isChecked():
            return {
                "priors": "equal",
                "priors_mode": "equal",
                "priors_vector": (),
                "adjust_priors_by_costs": adj,
            }
        if self.rb_custom.isChecked():
            vals, _total = self._read_custom_values()
            vec = tuple(vals) if vals is not None else ()
            return {
                "priors": vec if vec else "training",
                "priors_mode": "custom" if vec else "training",
                "priors_vector": vec,
                "adjust_priors_by_costs": adj,
            }
        return {
            "priors": "training",
            "priors_mode": "training",
            "priors_vector": (),
            "adjust_priors_by_costs": adj,
        }

    def retranslate_ui(self) -> None:
        self.rb_training.setText(tr("wiz2_adv_priors_training"))
        self.rb_equal.setText(tr("wiz2_adv_priors_equal"))
        self.rb_custom.setText(tr("wiz2_adv_priors_custom"))
        self.tbl_priors.setHorizontalHeaderLabels(
            [tr("wiz2_adv_priors_col_class"), tr("wiz2_adv_priors_col_prior")]
        )
        self.btn_normalize.setText(tr("wiz2_adv_priors_normalize"))
        self.chk_adjust_by_costs.setText(tr("wiz2_adv_priors_adj_costs"))
        self.lbl_adj_costs_hint.setText(tr("wiz2_adv_priors_adj_costs_inline_hint"))
        self._sync_state()


class CostsTab(QWidget):
    """Editable K x K misclassification cost matrix tab (DEC-68, DEC-71)."""

    costs_changed = Signal(bool)
    validation_changed = Signal(bool)

    def __init__(
        self,
        *,
        class_labels: Sequence[str],
        supports_cost_sensitive_growth: bool,
        cost_matrix: Sequence[Sequence[float]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._labels = tuple(str(x) for x in class_labels) or ("1", "0")
        self._supports_growth = bool(supports_cost_sensitive_growth)
        self._updating = False
        self._spinboxes: dict[tuple[int, int], QDoubleSpinBox] = {}

        root = QVBoxLayout(self)
        self.lbl_scope = QLabel(self)
        self.lbl_scope.setObjectName("lblCostsScopeNote")
        self.lbl_scope.setProperty("role", "secondary")
        self.lbl_scope.setWordWrap(True)
        root.addWidget(self.lbl_scope)

        self.lbl_example = QLabel(self)
        self.lbl_example.setObjectName("lblCostsExampleNote")
        self.lbl_example.setProperty("role", "secondary")
        self.lbl_example.setWordWrap(True)
        root.addWidget(self.lbl_example)

        k = len(self._labels)
        self.tbl_costs = QTableWidget(k, k, self)
        self.tbl_costs.setObjectName("tblCostMatrix")
        self.tbl_costs.verticalHeader().setMinimumSectionSize(32)
        self.tbl_costs.verticalHeader().setDefaultSectionSize(34)
        self.tbl_costs.horizontalHeader().setMinimumSectionSize(110)
        self.tbl_costs.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.tbl_costs.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._populate_matrix(cost_matrix)
        root.addWidget(self.tbl_costs, 1)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(8)
        self.chk_symmetric = QCheckBox(self)
        self.chk_symmetric.setObjectName("chkCostsSymmetric")
        self.btn_copy_upper = QPushButton(self)
        self.btn_copy_upper.setObjectName("btnCostsCopyUpper")
        self.btn_copy_lower = QPushButton(self)
        self.btn_copy_lower.setObjectName("btnCostsCopyLower")
        self.btn_reset = QPushButton(self)
        self.btn_reset.setObjectName("btnCostsReset")
        ctrl_row.addWidget(self.chk_symmetric)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(self.btn_copy_upper)
        ctrl_row.addWidget(self.btn_copy_lower)
        ctrl_row.addWidget(self.btn_reset)
        root.addLayout(ctrl_row)

        self.lbl_error = QLabel(self)
        self.lbl_error.setObjectName("lblCostsError")
        self.lbl_error.setProperty("severity", "crit")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setVisible(False)
        root.addWidget(self.lbl_error)

        self.tbl_costs.itemChanged.connect(self._on_cell_changed)
        self.tbl_costs.cellClicked.connect(self._focus_cell_spin)
        self.btn_copy_upper.clicked.connect(self.copy_upper_to_lower)
        self.btn_copy_lower.clicked.connect(self.copy_lower_to_upper)
        self.btn_reset.clicked.connect(self.reset_uniform)

    def _focus_cell_spin(self, row: int, col: int) -> None:
        if (spin := self._spinboxes.get((row, col))) is not None and spin.isEnabled():
            if (le := spin.lineEdit()) is not None:
                le.setFocus(Qt.FocusReason.MouseFocusReason)
            else:
                spin.setFocus(Qt.FocusReason.MouseFocusReason)

    def _populate_matrix(
        self, cost_matrix: Sequence[Sequence[float]] | None
    ) -> None:
        k = len(self._labels)
        valid_cm = (
            cost_matrix is not None
            and len(cost_matrix) == k
            and all(len(row) == k for row in cost_matrix)
        )
        muted_brush = self.palette().brush(
            QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText
        )
        transparent_brush = QBrush(Qt.GlobalColor.transparent)
        self._spinboxes = {}
        self._updating = True
        try:
            for i in range(k):
                for j in range(k):
                    if i == j:
                        item = QTableWidgetItem("0.0000")
                        item.setFlags(
                            Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                        )
                        item.setForeground(muted_brush)
                        item.setTextAlignment(
                            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                        )
                        self.tbl_costs.setItem(i, j, item)
                    else:
                        v = max(0.0, min(10000.0, float(cost_matrix[i][j]) if valid_cm else 1.0))  # type: ignore[index]
                        item = QTableWidgetItem(f"{v:.4f}")
                        item.setFlags(
                            item.flags()
                            & ~(
                                Qt.ItemFlag.ItemIsEditable
                                | Qt.ItemFlag.ItemIsSelectable
                            )
                        )
                        item.setForeground(transparent_brush)
                        item.setTextAlignment(
                            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                        )
                        self.tbl_costs.setItem(i, j, item)
                        spin = QDoubleSpinBox(self.tbl_costs)
                        spin.setObjectName(f"spinCost_{i}_{j}")
                        spin.setLocale(_c_locale())
                        spin.setDecimals(4)
                        spin.setRange(0.0, 10000.0)
                        spin.setSingleStep(1.0)
                        spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
                        spin.setFrame(True)
                        spin.setReadOnly(False)
                        spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                        if (le := spin.lineEdit()) is not None:
                            le.setReadOnly(False)
                        spin.setAlignment(
                            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                        )
                        spin.setValue(v)
                        spin.valueChanged.connect(
                            lambda val, r=i, c=j: self._on_spin_changed(r, c, val)
                        )
                        self.tbl_costs.setCellWidget(i, j, spin)
                        self._spinboxes[(i, j)] = spin
        finally:
            self._updating = False

    def set_cost_matrix(self, cost_matrix: Sequence[Sequence[float]] | None) -> None:
        """Update off-diagonal cost cells programmatically and emit status."""
        k = len(self._labels)
        valid_cm = (
            cost_matrix is not None
            and len(cost_matrix) == k
            and all(len(row) == k for row in cost_matrix)
        )
        self._updating = True
        try:
            for i in range(k):
                for j in range(k):
                    if i == j:
                        continue
                    v = max(0.0, min(10000.0, float(cost_matrix[i][j]) if valid_cm else 1.0))  # type: ignore[index]
                    if (it := self.tbl_costs.item(i, j)) is not None:
                        it.setText(f"{v:.4f}")
                    if (sp := self._spinboxes.get((i, j))) is not None:
                        sp.setValue(v)
        finally:
            self._updating = False
        self._emit_status()

    def _on_spin_changed(self, r: int, c: int, value: float) -> None:
        if self._updating or r == c:
            return
        formatted = f"{float(value):.4f}"
        self._updating = True
        try:
            if (it := self.tbl_costs.item(r, c)) is not None:
                it.setText(formatted)
            if self.chk_symmetric.isChecked():
                if (m_sp := self._spinboxes.get((c, r))) is not None:
                    m_sp.setValue(float(value))
                if (m_it := self.tbl_costs.item(c, r)) is not None:
                    m_it.setText(formatted)
        finally:
            self._updating = False
        self._emit_status()

    def _on_cell_changed(self, item: QTableWidgetItem) -> None:
        if self._updating:
            return
        r, c = item.row(), item.column()
        if r == c:
            self._updating = True
            try:
                item.setText("0.0000")
            finally:
                self._updating = False
            return
        parsed = _parse_finite_float(item.text())
        self._updating = True
        try:
            if parsed is not None and parsed >= 0.0:
                clamped = min(10000.0, parsed)
                if (sp := self._spinboxes.get((r, c))) is not None:
                    sp.setValue(clamped)
            if self.chk_symmetric.isChecked():
                mirror = self.tbl_costs.item(c, r)
                if mirror is not None and mirror.text() != item.text():
                    mirror.setText(item.text())
                if parsed is not None and parsed >= 0.0:
                    if (m_sp := self._spinboxes.get((c, r))) is not None:
                        m_sp.setValue(min(10000.0, parsed))
        finally:
            self._updating = False
        self._emit_status()

    def copy_upper_to_lower(self) -> None:
        k = self.tbl_costs.rowCount()
        self._updating = True
        try:
            for i in range(k):
                for j in range(i + 1, k):
                    src = self.tbl_costs.item(i, j)
                    dst = self.tbl_costs.item(j, i)
                    if src is not None and dst is not None:
                        dst.setText(src.text())
                    if (s_sp := self._spinboxes.get((i, j))) is not None and (
                        d_sp := self._spinboxes.get((j, i))
                    ) is not None:
                        d_sp.setValue(s_sp.value())
        finally:
            self._updating = False
        self._emit_status()

    def copy_lower_to_upper(self) -> None:
        k = self.tbl_costs.rowCount()
        self._updating = True
        try:
            for i in range(k):
                for j in range(i + 1, k):
                    src = self.tbl_costs.item(j, i)
                    dst = self.tbl_costs.item(i, j)
                    if src is not None and dst is not None:
                        dst.setText(src.text())
                    if (s_sp := self._spinboxes.get((j, i))) is not None and (
                        d_sp := self._spinboxes.get((i, j))
                    ) is not None:
                        d_sp.setValue(s_sp.value())
        finally:
            self._updating = False
        self._emit_status()

    def reset_uniform(self) -> None:
        k = self.tbl_costs.rowCount()
        self._updating = True
        try:
            for i in range(k):
                for j in range(k):
                    it = self.tbl_costs.item(i, j)
                    if it is not None:
                        it.setText("0.0000" if i == j else "1.0000")
                    if i != j and (sp := self._spinboxes.get((i, j))) is not None:
                        sp.setValue(1.0)
        finally:
            self._updating = False
        self._emit_status()

    def raw_matrix(self) -> tuple[tuple[float, ...], ...] | None:
        k = self.tbl_costs.rowCount()
        rows: list[tuple[float, ...]] = []
        for i in range(k):
            row_vals: list[float] = []
            for j in range(k):
                if i == j:
                    row_vals.append(0.0)
                else:
                    it = self.tbl_costs.item(i, j)
                    parsed = _parse_finite_float(it.text() if it is not None else "")
                    if parsed is None or parsed < 0.0:
                        return None
                    row_vals.append(parsed)
            rows.append(tuple(row_vals))
        return tuple(rows)

    def is_valid(self) -> bool:
        return self.raw_matrix() is not None

    def is_uniform(self) -> bool:
        mat = self.raw_matrix()
        return True if mat is None else is_uniform_cost_matrix(mat)

    def is_non_uniform(self) -> bool:
        return self.is_valid() and not self.is_uniform()

    def cost_matrix(self) -> tuple[tuple[float, ...], ...] | None:
        return self.cost_matrix_or_none()

    def cost_matrix_or_none(self) -> tuple[tuple[float, ...], ...] | None:
        mat = self.raw_matrix()
        if mat is None or is_uniform_cost_matrix(mat):
            return None
        return mat

    def _emit_status(self) -> None:
        valid = self.is_valid()
        self.lbl_error.setVisible(not valid)
        if not valid:
            self.lbl_error.setText(tr("wiz2_adv_costs_invalid"))
        self.validation_changed.emit(valid)
        self.costs_changed.emit(valid and not self.is_uniform())

    def retranslate_ui(self) -> None:
        self.lbl_scope.setText(
            tr("wiz2_adv_costs_scope_growth")
            if self._supports_growth
            else tr("wiz2_adv_costs_scope_terminal")
        )
        event_lbl = self._labels[0] if self._labels else "1"
        other_lbl = self._labels[1] if len(self._labels) > 1 else "0"
        self.lbl_example.setText(
            tr("wiz2_adv_costs_example_fmt").format(event=event_lbl, other=other_lbl)
        )
        self.tbl_costs.setVerticalHeaderLabels(
            [tr("wiz2_adv_costs_hdr_actual").format(label=lbl) for lbl in self._labels]
        )
        self.tbl_costs.setHorizontalHeaderLabels(
            [tr("wiz2_adv_costs_hdr_predicted").format(label=lbl) for lbl in self._labels]
        )
        self.chk_symmetric.setText(tr("wiz2_adv_costs_symmetric"))
        self.btn_copy_upper.setText(tr("wiz2_adv_costs_copy_upper"))
        self.btn_copy_lower.setText(tr("wiz2_adv_costs_copy_lower"))
        self.btn_reset.setText(tr("wiz2_adv_costs_reset"))
        if self.lbl_error.isVisible():
            self.lbl_error.setText(tr("wiz2_adv_costs_invalid"))
