"""Step 5 of 5 in ModelWizard: Two-Mode Institutional Governance, Advanced Options, Summary (Layer L2).

Architectural contract (docs/9.0 section 6.7.2, DEC-78, DEC-11):
- Pure Layer L2 QWizardPage: zero treegov.core, numpy, pandas, or scipy imports.
- Derives effective governance mode strictly via Layer L1
  ``GovernanceStamp.from_summary_fields(...)`` (zero treegov.core).
- Exposes ONLY the two institutional modes in the GUI:
  - BANKING (Regulatory, default): Jeffreys Bayesian smoothing ON (locked) +
    configurable prudent ``pd_floor`` in ``[0.0005, 0.2000]`` (default ``0.0005``,
    BCBS CRE 32.4 minimum — any value >= 0.0005 with Jeffreys ON stays BANKING).
  - RESEARCH (Exploratory): raw empirical probabilities (``apply_jeffreys=False``,
    ``pd_floor=None``), hides prudential controls, zero banking jargon.
- Prominent ``Advanced Options...`` button opens ``AdvancedOptionsDialog`` for
  the active engine and refreshes the summary card immediately.
- Summary card styled 100% via QSS (``#summaryCard``, ``#wizardAccentLabel``),
  zero inline hex colors (MEN-04), zero hardcoded light icons.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QWizardPage,
)

from treegov.gui._advanced_tabs import builtin_engine_descriptor, is_uniform_cost_matrix
from treegov.gui.advanced_options_dialog import (
    AdvancedOptionsDialog,
    format_engine_display_name,
)
from treegov.gui.i18n import tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import (
    BASEL_PD_FLOOR_MIN,
    EngineDescriptorDTO,
    GovernanceStamp,
)

__all__ = ["GovernanceStep"]

_DEFAULT_THEME: str = available_themes()[0]

_PILL_KEY_BY_MODE: dict[str, str] = {
    "BANKING": "gov_pill_banking",
    "RESEARCH": "gov_pill_research",
    "CUSTOM": "gov_pill_custom",
}


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


class GovernanceStep(QWizardPage):
    """Step 5 of 5: Fail-closed Governance, Advanced Options, and Summary."""

    governance_changed = Signal()
    options_changed = Signal()

    def __init__(
        self,
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._last_spec: dict[str, object] = {}
        self._engine: str = "CRT"
        self._descriptor: EngineDescriptorDTO | None = None
        self._has_weight_col: bool = False
        self._class_labels: tuple[str, ...] = ("1", "0")
        self._validation_scheme: str = "holdout"
        self._max_depth: int = 4
        self._min_parent_size: int | None = None
        self._min_child_size: int = 50
        self._min_child_weight: float | None = None
        self._cost_matrix: tuple[tuple[float, ...], ...] | None = None
        self._priors_mode: str = "training"
        self._priors_vector: tuple[float, ...] = ()
        self._adjust_priors_by_costs: bool = False
        self._auto_prune: bool = False
        self._se_multiplier: float = 1.0
        self._engine_params_by_engine: dict[str, dict[str, object]] = {
            "CHAID": {
                "alpha_merge": 0.05,
                "alpha_split": 0.05,
                "chi2_method": "pearson",
                "allow_split_merged": False,
                "bonferroni_adjust": True,
            },
            "CHAID_EXHAUSTIVE": {
                "alpha_merge": 0.05,
                "alpha_split": 0.05,
                "chi2_method": "pearson",
                "bonferroni_adjust": True,
            },
            "CRT": {
                "criterion": "gini",
                "min_impurity_decrease": 1e-9,
                "max_surrogates": 3,
            },
            "QUEST": {
                "alpha": 0.05,
                "bonferroni_family": 2,
                "qda_root_restriction": True,
            },
        }

        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()
        self._sync_governance_state()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Primary selector: two cleanly separated bordered cards (DEC-79).
        self._group_mode = QGroupBox()
        mode_layout = QVBoxLayout(self._group_mode)
        mode_layout.setContentsMargins(12, 8, 12, 10)
        mode_layout.setSpacing(8)

        header_row = QHBoxLayout()
        self._lbl_gov_pill = QLabel()
        self._lbl_gov_pill.setObjectName("lblGovernancePill")
        self._lbl_gov_pill.setProperty("governanceMode", "BANKING")
        header_row.addStretch(1)
        header_row.addWidget(self._lbl_gov_pill)
        mode_layout.addLayout(header_row)

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._rb_banking = QRadioButton()
        self._rb_banking.setObjectName("rbBanking")
        self._rb_research = QRadioButton()
        self._rb_research.setObjectName("rbResearch")
        self._mode_group.addButton(self._rb_banking)
        self._mode_group.addButton(self._rb_research)
        self._rb_banking.setChecked(True)

        # Card 1: BANKING (MRM / IFRS 9) containing Jeffreys + PD floor directly inside.
        self._card_banking = QFrame()
        self._card_banking.setObjectName("govCardBanking")
        self._card_banking.setProperty("govCard", True)
        self._card_banking.setProperty("selected", True)
        card_bank_lay = QVBoxLayout(self._card_banking)
        card_bank_lay.setContentsMargins(10, 8, 10, 8)
        card_bank_lay.setSpacing(4)

        self._lbl_banking_desc = QLabel()
        self._lbl_banking_desc.setProperty("role", "secondary")
        self._lbl_banking_desc.setIndent(24)
        self._lbl_banking_desc.setWordWrap(True)

        card_bank_lay.addWidget(self._rb_banking)
        card_bank_lay.addWidget(self._lbl_banking_desc)

        self._banking_controls = QWidget(self._card_banking)
        self._banking_controls.setObjectName("bankingControlsBox")
        bank_form = QFormLayout(self._banking_controls)
        bank_form.setContentsMargins(24, 6, 0, 2)

        self._lbl_banking_jeffreys = QLabel()
        self._chk_banking_jeffreys = QCheckBox()
        self._chk_banking_jeffreys.setObjectName("chkBankingJeffreys")
        self._chk_banking_jeffreys.setChecked(True)
        self._chk_banking_jeffreys.setEnabled(False)  # locked ON in BANKING

        self._lbl_banking_floor = QLabel()
        self._spin_banking_floor = QDoubleSpinBox()
        self._spin_banking_floor.setObjectName("spinBankingPdFloor")
        self._spin_banking_floor.setLocale(QLocale.c())
        self._spin_banking_floor.setDecimals(4)
        self._spin_banking_floor.setRange(BASEL_PD_FLOOR_MIN, 0.2000)
        self._spin_banking_floor.setSingleStep(0.0005)
        self._spin_banking_floor.setValue(BASEL_PD_FLOOR_MIN)
        self._spin_banking_floor.setMinimumWidth(140)
        self._spin_banking_floor.setEnabled(True)  # configurable prudent floor >= 0.0005

        bank_form.addRow(self._lbl_banking_jeffreys, self._chk_banking_jeffreys)
        bank_form.addRow(self._lbl_banking_floor, self._spin_banking_floor)
        card_bank_lay.addWidget(self._banking_controls)
        mode_layout.addWidget(self._card_banking)

        # Card 2: RESEARCH (Exploratory / raw empirical) cleanly separated below.
        self._card_research = QFrame()
        self._card_research.setObjectName("govCardResearch")
        self._card_research.setProperty("govCard", True)
        self._card_research.setProperty("selected", False)
        card_res_lay = QVBoxLayout(self._card_research)
        card_res_lay.setContentsMargins(10, 8, 10, 8)
        card_res_lay.setSpacing(4)

        self._lbl_research_desc = QLabel()
        self._lbl_research_desc.setProperty("role", "secondary")
        self._lbl_research_desc.setIndent(24)
        self._lbl_research_desc.setWordWrap(True)

        card_res_lay.addWidget(self._rb_research)
        card_res_lay.addWidget(self._lbl_research_desc)
        mode_layout.addWidget(self._card_research)

        layout.addWidget(self._group_mode)

        # Prominent Advanced Options... button between Governance and Summary.
        adv_row = QHBoxLayout()
        self._btn_advanced = QPushButton()
        self._btn_advanced.setObjectName("btnAdvancedOptions")
        self._btn_advanced.clicked.connect(self._on_open_advanced)
        adv_row.addWidget(self._btn_advanced)
        adv_row.addStretch(1)
        layout.addLayout(adv_row)

        # Summary card styled 100% via QSS (#summaryCard + #wizardAccentLabel).
        self._summary_card = QFrame()
        self._summary_card.setObjectName("summaryCard")
        self._summary_card.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        card_layout = QVBoxLayout(self._summary_card)
        card_layout.setContentsMargins(10, 8, 10, 8)
        card_layout.setSpacing(4)
        self._lbl_summary_title = QLabel()
        self._lbl_summary_title.setObjectName("wizardAccentLabel")
        card_layout.addWidget(self._lbl_summary_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(3)
        self._sum_caps: dict[str, QLabel] = {}
        self._sum_vals: dict[str, QLabel] = {}
        for row_idx, key in enumerate(
            (
                "engine",
                "target",
                "predictors",
                "validation",
                "stopping",
                "advanced",
                "governance",
            )
        ):
            cap = QLabel()
            cap.setProperty("role", "secondary")
            cap.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            val = QLabel("—")
            val.setWordWrap(True)
            val.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            val.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
            )
            if key in ("engine", "target", "governance"):
                val.setObjectName("wizardAccentLabel")
            grid.addWidget(
                cap,
                row_idx,
                0,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            )
            grid.addWidget(val, row_idx, 1)
            self._sum_caps[key] = cap
            self._sum_vals[key] = val
        grid.setColumnStretch(1, 1)
        card_layout.addLayout(grid)
        layout.addWidget(self._summary_card)
        self._lbl_validation_error = QLabel()
        self._lbl_validation_error.setObjectName("wizardErrorLabel")
        self._lbl_validation_error.setProperty("role", "error")
        self._lbl_validation_error.setWordWrap(True)
        self._lbl_validation_error.setVisible(False)
        layout.addWidget(self._lbl_validation_error)
        layout.addStretch(1)

        # Signal wiring.
        self._rb_banking.toggled.connect(lambda _c: self._sync_governance_state())
        self._rb_research.toggled.connect(lambda _c: self._sync_governance_state())
        self._spin_banking_floor.valueChanged.connect(
            lambda _v: self._sync_governance_state()
        )

    # --- Public governance state -------------------------------------------

    def is_custom_enabled(self) -> bool:
        return False

    def apply_jeffreys(self) -> bool:
        return bool(self._rb_banking.isChecked())

    def pd_floor(self) -> float | None:
        if self._rb_banking.isChecked():
            return max(BASEL_PD_FLOOR_MIN, float(self._spin_banking_floor.value()))
        return None

    def effective_stamp(self) -> GovernanceStamp:
        """Compute effective GovernanceStamp deterministically (L1)."""
        return GovernanceStamp.from_summary_fields(
            apply_jeffreys=self.apply_jeffreys(),
            pd_floor=self.pd_floor(),
        )

    def governance_mode(self) -> str:
        return str(self.effective_stamp().governance_mode)

    def relaxed_invariants(self) -> tuple[str, ...]:
        return self.effective_stamp().relaxed_invariants

    def custom_confirmed(self) -> bool:
        return False

    def max_depth(self) -> int:
        return self._max_depth

    def min_parent_size(self) -> int | None:
        return self._min_parent_size

    def min_child_size(self) -> int:
        return self._min_child_size

    def min_child_weight(self) -> float | None:
        return self._min_child_weight if self._has_weight_col else None

    def engine_params(self) -> dict[str, object]:
        return dict(self._engine_params_by_engine.get(self._engine, {}))

    def cost_matrix(self) -> tuple[tuple[float, ...], ...] | None:
        return self._cost_matrix

    def priors_mode(self) -> str:
        return self._priors_mode

    def priors_vector(self) -> tuple[float, ...]:
        return self._priors_vector

    def priors(self) -> str | tuple[float, ...]:
        if self._priors_mode == "custom" and self._priors_vector:
            return self._priors_vector
        return self._priors_mode

    def adjust_priors_by_costs(self) -> bool:
        return bool(self._adjust_priors_by_costs) and self._cost_matrix is not None

    def auto_prune(self) -> bool:
        return bool(self._auto_prune) and self._validation_scheme != "none"

    def se_multiplier(self) -> float:
        return float(self._se_multiplier)

    def _effective_descriptor(self) -> EngineDescriptorDTO:
        if (
            self._descriptor is not None
            and self._descriptor.engine_id == self._engine
        ):
            return self._descriptor
        return builtin_engine_descriptor(self._engine or "CRT")

    def set_engine_context(
        self,
        engine: str,
        has_weight_col: bool,
        *,
        descriptor: EngineDescriptorDTO | None = None,
        class_labels: Sequence[str] | None = None,
        validation_scheme: str | None = None,
    ) -> None:
        """Synchronize active engine, descriptor, classes, and validation scheme."""
        self._engine = str(engine).strip().upper()
        self._descriptor = descriptor
        self._has_weight_col = bool(has_weight_col)
        if validation_scheme is not None:
            self._validation_scheme = str(validation_scheme).strip().lower()
        if class_labels is not None:
            new_labels = tuple(str(c) for c in class_labels)
            if len(new_labels) >= 2 and new_labels != self._class_labels:
                self._cost_matrix = None
                self._priors_vector = ()
                if self._priors_mode == "custom":
                    self._priors_mode = "training"
                self._adjust_priors_by_costs = False
            if len(new_labels) >= 2:
                self._class_labels = new_labels

        desc = self._effective_descriptor()
        if not desc.supports_pruning or self._validation_scheme == "none":
            self._auto_prune = False
        if not desc.supports_priors:
            self._priors_mode = "training"
            self._priors_vector = ()
            self._adjust_priors_by_costs = False
        self._render_summary()

    def _on_open_advanced(self) -> None:
        desc = self._effective_descriptor()
        dlg = AdvancedOptionsDialog(
            desc,
            max_depth=self._max_depth,
            min_parent_size=self._min_parent_size,
            min_child_size=self._min_child_size,
            min_child_weight=self._min_child_weight,
            has_weight_col=self._has_weight_col,
            engine_params=self._engine_params_by_engine.get(self._engine, {}),
            class_labels=self._class_labels,
            cost_matrix=self._cost_matrix,
            priors_mode=self._priors_mode,
            priors_vector=self._priors_vector or None,
            adjust_priors_by_costs=self._adjust_priors_by_costs,
            auto_prune=self._auto_prune,
            se_multiplier=self._se_multiplier,
            validation_scheme=self._validation_scheme,
            theme=self._theme,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            common = dlg.common_params()
            self._max_depth = int(common["max_depth"])  # type: ignore[arg-type]
            raw_mp = common.get("min_parent_size")
            self._min_parent_size = None if raw_mp is None else int(raw_mp)  # type: ignore[arg-type]
            self._min_child_size = int(common["min_child_size"])  # type: ignore[arg-type]
            raw_w = common["min_child_weight"]
            self._min_child_weight = None if raw_w is None else float(raw_w)  # type: ignore[arg-type]
            self._engine_params_by_engine[self._engine] = dlg.engine_params()

            pr_params = dlg.pruning_params()
            self._auto_prune = bool(pr_params.get("auto_prune", False))
            self._se_multiplier = float(pr_params.get("se_multiplier", 1.0))  # type: ignore[arg-type]

            priors_p = dlg.priors_params()
            self._priors_mode = str(priors_p.get("priors_mode", "training"))
            raw_pvec = priors_p.get("priors_vector", ())
            self._priors_vector = (
                tuple(float(v) for v in raw_pvec)
                if isinstance(raw_pvec, (list, tuple))
                else ()
            )
            self._adjust_priors_by_costs = bool(
                priors_p.get("adjust_priors_by_costs", False)
            )
            cm = dlg.cost_matrix()
            self._cost_matrix = None if (cm is None or is_uniform_cost_matrix(cm)) else cm

            self._render_summary()
            self.options_changed.emit()

    # --- State synchronization ---------------------------------------------

    def _sync_governance_state(self) -> None:
        banking_on = self._rb_banking.isChecked()

        self._card_banking.setProperty("selected", banking_on)
        self._card_research.setProperty("selected", not banking_on)
        _repolish(self._card_banking)
        _repolish(self._card_research)

        self._banking_controls.setVisible(banking_on)
        self._banking_controls.setEnabled(banking_on)
        self._chk_banking_jeffreys.setChecked(True)
        self._chk_banking_jeffreys.setEnabled(False)  # locked ON in BANKING
        self._lbl_banking_jeffreys.setEnabled(banking_on)
        self._lbl_banking_floor.setEnabled(banking_on)
        self._spin_banking_floor.setEnabled(banking_on)

        stamp = self.effective_stamp()
        mode = stamp.governance_mode
        self._lbl_gov_pill.setProperty("governanceMode", mode)
        self._lbl_gov_pill.setText(tr(_PILL_KEY_BY_MODE[mode]))
        _repolish(self._lbl_gov_pill)

        self._render_summary()
        self.governance_changed.emit()
        self.completeChanged.emit()

    def update_summary(self, spec: Mapping[str, object]) -> None:
        """Update the Step 4 summary card from the current wizard spec."""
        self._last_spec = dict(spec)
        self._render_summary()

    def _render_summary(self) -> None:
        spec = self._last_spec
        eng_raw = str(spec.get("engine") or self._engine or "").strip()
        self._sum_vals["engine"].setText(
            format_engine_display_name(eng_raw) if eng_raw else "—"
        )
        tgt = spec.get("target")
        tgt_cls = spec.get("target_class")
        cls_labels = spec.get("class_labels")
        if tgt:
            if tgt_cls is not None:
                cls_lbl = (
                    cls_labels.get(tgt_cls, str(tgt_cls))
                    if isinstance(cls_labels, Mapping)
                    else str(tgt_cls)
                )
                tgt_txt = f"{tgt} ({cls_lbl})"
            else:
                tgt_txt = str(tgt)
        else:
            tgt_txt = "—"
        self._sum_vals["target"].setText(tgt_txt)

        preds = spec.get("predictors", ())
        pred_count = len(preds) if isinstance(preds, (list, tuple)) else 0
        self._sum_vals["predictors"].setText(str(pred_count))

        scheme = str(spec.get("scheme", "holdout")).strip().lower()
        seed = spec.get("seed", 42)
        if scheme == "cv":
            val_txt = f"{tr('step3_scheme_cv')} (k={spec.get('k', 5)}, seed={seed})"
        elif scheme == "none":
            val_txt = tr("step3_scheme_none")
        else:
            frac = float(spec.get("train_frac", 0.70))
            val_txt = f"{tr('step3_scheme_partition')} ({int(round(frac * 100))}%, seed={seed})"
        strat = str(spec.get("stratify_by", "count")).strip().lower()
        if strat == "weight" and scheme in ("holdout", "cv"):
            val_txt = f"{val_txt} · {tr('wiz2_s3_stratify_weight')}"
        self._sum_vals["validation"].setText(val_txt)

        stop_parts = [f"max_depth={self._max_depth}"]
        if self._min_parent_size is not None:
            stop_parts.append(f"min_parent_size={self._min_parent_size}")
        stop_parts.append(f"min_child_size={self._min_child_size}")
        eff_weight = self.min_child_weight()
        if eff_weight is not None:
            stop_parts.append(f"min_child_weight={eff_weight:g}")
        self._sum_vals["stopping"].setText(" · ".join(stop_parts))

        adv_parts: list[str] = []
        if self.auto_prune():
            if self._se_multiplier <= 1e-12:
                adv_parts.append(tr("wiz2_s4_sum_autoprune_0se"))
            else:
                adv_parts.append(
                    tr("wiz2_s4_sum_autoprune_se_fmt").format(
                        se=f"{self._se_multiplier:.2f}"
                    )
                )
        if self._priors_mode != "training" or self.adjust_priors_by_costs():
            if self._priors_mode == "equal":
                p_base = tr("wiz2_s4_sum_priors_equal")
            elif self._priors_mode == "custom":
                p_base = tr("wiz2_s4_sum_priors_custom")
            else:
                p_base = tr("wiz2_s4_sum_priors_training")
            if self.adjust_priors_by_costs():
                p_base = tr("wiz2_s4_sum_priors_cost_adj_fmt").format(base=p_base)
            adv_parts.append(p_base)
        if self._cost_matrix is not None:
            adv_parts.append(tr("wiz2_s4_sum_costs_custom"))
        self._sum_vals["advanced"].setText(
            " · ".join(adv_parts) if adv_parts else tr("wiz2_s4_sum_adv_default")
        )

        mode = self.governance_mode()
        self._sum_vals["governance"].setText(tr(_PILL_KEY_BY_MODE[mode]))

    def set_validation_error(self, message: str) -> None:
        """Display or clear an inline validation error message on the Governance page."""
        text = str(message or "").strip()
        self._lbl_validation_error.setText(text)
        self._lbl_validation_error.setVisible(bool(text))

    def isComplete(self) -> bool:
        return True

    def validatePage(self) -> bool:
        return self.isComplete()

    # --- Theme & i18n -----------------------------------------------------

    def _refresh_icons(self) -> None:
        self._rb_banking.setIcon(load_icon("gov-banking", theme=self._theme))
        self._rb_research.setIcon(load_icon("gov-research", theme=self._theme))

    def retheme(self, theme: str) -> None:
        """Reload all icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all visible strings for the active language."""
        self.setTitle(tr("wiz2_s5_title"))
        self.setSubTitle(tr("step4_subtitle"))
        self._group_mode.setTitle(tr("step4_govmode_title"))
        self._rb_banking.setText(tr("step4_govmode_banking"))
        self._rb_research.setText(tr("step4_govmode_research"))
        self._lbl_banking_desc.setText(tr("step4_govmode_banking_desc"))
        self._lbl_research_desc.setText(tr("step4_govmode_research_desc"))
        self._lbl_banking_jeffreys.setText(tr("step4_apply_jeffreys"))
        self._chk_banking_jeffreys.setToolTip(tr("wiz2_s4_banking_lock_tip"))
        self._lbl_banking_floor.setText(tr("step4_pd_floor"))
        self._spin_banking_floor.setToolTip(tr("wiz2_s4_banking_floor_tip"))
        self._btn_advanced.setText(tr("step4_advanced_options"))

        self._lbl_summary_title.setText(tr("step4_summary_label"))
        self._sum_caps["engine"].setText(f"{tr('step4_summary_engine')}:")
        self._sum_caps["target"].setText(tr("step2_target_label"))
        self._sum_caps["predictors"].setText(f"{tr('step2_selected')}:")
        self._sum_caps["validation"].setText(tr("wiz2_s4_summary_validation"))
        self._sum_caps["stopping"].setText(tr("wiz2_s4_summary_stopping"))
        self._sum_caps["advanced"].setText(tr("wiz2_s4_summary_advanced"))
        self._sum_caps["governance"].setText(f"{tr('step4_govmode_title')}:")
        self._sync_governance_state()
