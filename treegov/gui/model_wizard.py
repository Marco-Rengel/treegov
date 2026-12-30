"""Lightweight 5-step ModelWizard orchestrator for TreeGov v2 (Layer L2).

Architectural contract (docs/8.0.c section 4.1, DEC-02, DEC-05, DEC-19, MAY-04):
- Pure Layer L2 QWizard: zero treegov.core, numpy, pandas, or scipy imports.
- Orchestrates the 5 uncluttered modular steps:
  1. ``AlgorithmStep`` (Step 1 of 5 — Growing Algorithm)
  2. ``DataVariablesStep`` (Step 2 of 5 — Target & Variables)
  3. ``PredictorsStep`` (Step 3 of 5 — Predictors & Intervals)
  4. ``ValidationStep`` (Step 4 of 5 — Validation Scheme)
  5. ``GovernanceStep`` (Step 5 of 5 — Governance & Advanced Options)
- Enforces Fusion + ClassicStyle, 950x700 (min 800x600), global QPalette
  inheritance, and ``setAutoFillBackground(True)``.
- Runs the single shared validator ``validate_algorithm_target`` both on
  ``validateCurrentPage()`` (Next) and on ``accept()`` (Finish) (DEC-02).
- Exposes ``build_wizard_spec() -> dict[str, object]`` compatible 1:1 with
  ``SessionCoordinator.run_wizard_pipeline(...)``.
- Supports live ``retheme(theme)`` and ``retranslate_ui()`` with idempotent
  ``_detach_bus()`` in ``closeEvent`` and ``done`` (MAY-04).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QStyleFactory,
    QWidget,
    QWizard,
)

from treegov.gui.algorithm_step import AlgorithmStep
from treegov.gui.data_variables_step import DataVariablesStep
from treegov.gui.governance_step import GovernanceStep
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_brand_icon
from treegov.gui.predictors_step import PredictorsStep, validate_algorithm_target
from treegov.gui.theme import available_themes
from treegov.gui.validation_step import ValidationStep
from treegov.gui.view_models import EngineDescriptorDTO

__all__ = ["ModelWizard"]

_DEFAULT_THEME: str = available_themes()[0]


class ModelWizard(QWizard):
    """Modular 5-step transactional wizard emitting a plain spec dict on Finish."""

    finished_with_spec = Signal(dict)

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
        engine_descriptors: Mapping[str, EngineDescriptorDTO] | Sequence[EngineDescriptorDTO] | None = None,
        initial_engine: str | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._bus_connected: bool = False
        self._engine_descriptors: dict[str, EngineDescriptorDTO] = {}
        if isinstance(engine_descriptors, Mapping):
            for k, v in engine_descriptors.items():
                if isinstance(v, EngineDescriptorDTO):
                    self._engine_descriptors[str(k).strip().upper()] = v
        elif isinstance(engine_descriptors, Sequence):
            for item in engine_descriptors:
                if isinstance(item, EngineDescriptorDTO):
                    self._engine_descriptors[item.engine_id] = item

        self.setModal(False)
        self._fusion_style = QStyleFactory.create("Fusion")
        if self._fusion_style is not None:
            self._fusion_style.setParent(self)
            self.setStyle(self._fusion_style)
        self.setWizardStyle(QWizard.WizardStyle.ClassicStyle)

        app = QApplication.instance()
        if app is not None:
            self.setPalette(app.palette())
        self.setAutoFillBackground(True)

        self.setMinimumSize(800, 600)
        self.resize(950, 700)
        self.setWindowIcon(load_brand_icon(theme=self._theme))

        # Instantiate and register the 5 uncluttered modular steps.
        self.page_algorithm = AlgorithmStep(
            initial_engine=initial_engine,
            engine_descriptors=self._engine_descriptors or None,
            theme=self._theme,
            parent=self,
        )
        self.page_data = DataVariablesStep(
            dataset_meta,
            target_profiles=target_profiles,
            target_provider=target_provider,
            weight_validator=weight_validator,
            population_profiles=population_profiles,
            population_provider=population_provider,
            quantile_provider=quantile_provider,
            theme=self._theme,
            parent=self,
        )
        self.page_predictors = PredictorsStep(
            quantile_provider=quantile_provider,
            theme=self._theme,
            parent=self,
        )
        self.page_validation = ValidationStep(theme=self._theme, parent=self)
        self.page_governance = GovernanceStep(theme=self._theme, parent=self)

        self._page_id_algorithm = self.addPage(self.page_algorithm)
        self._page_id_data = self.addPage(self.page_data)
        self._page_id_predictors = self.addPage(self.page_predictors)
        self._page_id_validation = self.addPage(self.page_validation)
        self._page_id_governance = self.addPage(self.page_governance)

        # Cross-step synchronization.
        self.page_algorithm.engine_changed.connect(self._on_engine_changed)
        self.page_data.spec_changed.connect(self._sync_downstream_pages)
        self.page_predictors.predictors_changed.connect(
            self._refresh_governance_summary
        )
        self.page_validation.validation_changed.connect(
            self._on_validation_changed
        )
        self.page_governance.options_changed.connect(
            self._refresh_governance_summary
        )
        self.currentIdChanged.connect(self._on_page_changed)

        self._on_engine_changed(self.page_algorithm.selected_engine())
        self._sync_downstream_pages()
        self.retranslate_ui()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    # --- Synchronization ---------------------------------------------------

    def _canonical_class_labels(self) -> tuple[str, ...]:
        labels_map = self.page_data.class_labels()
        target_cls = self.page_data.target_class()
        if not labels_map:
            return ("1", "0")
        if target_cls in labels_map:
            rest_keys = [k for k in labels_map if k != target_cls]
            try:
                rest_sorted = sorted(rest_keys)  # type: ignore[type-var]
            except TypeError:
                rest_sorted = sorted(rest_keys, key=str)
            return (str(labels_map[target_cls]),) + tuple(
                str(labels_map[k]) for k in rest_sorted
            )
        return tuple(str(v) for v in labels_map.values())

    def _sync_governance_context(self) -> None:
        eng = self.page_algorithm.selected_engine()
        self.page_governance.set_engine_context(
            eng,
            self.page_data.weight_col() is not None,
            descriptor=self._engine_descriptors.get(eng),
            class_labels=self._canonical_class_labels(),
            validation_scheme=self.page_validation.validation_scheme(),
        )

    def _on_validation_changed(self) -> None:
        self._sync_governance_context()
        self._refresh_governance_summary()

    def _on_engine_changed(self, engine: str) -> None:
        self.page_data.set_engine(engine)
        self.page_predictors.set_engine(engine)
        self._sync_governance_context()
        self._refresh_governance_summary()

    def _sync_downstream_pages(self) -> None:
        profiles = {
            col: self.page_data.column_profile(col)
            for col in self.page_data.columns()
        }
        self.page_predictors.merge_custom_intervals(self.page_data.custom_intervals())
        self.page_predictors.sync_from_step2(
            columns=self.page_data.columns(),
            effective_types=self.page_data.effective_types(),
            column_profiles=profiles,
            target=self.page_data.target(),
            target_level=self.page_data.target_level(),
            n_classes=self.page_data.n_classes(),
            weight_col=self.page_data.weight_col(),
            population_col=self.page_data.population_col(),
        )
        self.page_validation.set_dataset_context(
            n_rows=self.page_data.dataset_n_rows(),
            minority_class_count=self.page_data.minority_class_count(),
            has_weight_col=self.page_data.weight_col() is not None,
        )
        self._sync_governance_context()
        self._refresh_governance_summary()

    def _on_page_changed(self, page_id: int) -> None:
        if page_id == self._page_id_predictors:
            self.page_predictors.set_engine(self.page_algorithm.selected_engine())
            self._sync_downstream_pages()
        elif page_id == self._page_id_validation:
            self.page_validation.set_dataset_context(
                n_rows=self.page_data.dataset_n_rows(),
                minority_class_count=self.page_data.minority_class_count(),
                has_weight_col=self.page_data.weight_col() is not None,
            )
        elif page_id == self._page_id_governance:
            self._sync_governance_context()
            self._refresh_governance_summary()
        self._style_finish_button()

    def _style_finish_button(self) -> None:
        fin_btn = self.button(QWizard.WizardButton.FinishButton)
        if fin_btn is not None:
            fin_btn.setProperty("primary", True)
            if (st := fin_btn.style()) is not None:
                st.unpolish(fin_btn)
                st.polish(fin_btn)
            fin_btn.update()

    def _refresh_governance_summary(self) -> None:
        self.page_governance.update_summary(self.build_wizard_spec())

    # --- Public API --------------------------------------------------------

    def build_wizard_spec(self) -> dict[str, object]:
        """Build a plain dict ready for ``SessionCoordinator.run_wizard_pipeline``."""
        target = self.page_data.target()
        predictors = self.page_predictors.selected_predictors()
        eff_types = self.page_data.effective_types()
        spec = {
            col: eff_types[col]
            for col in predictors
            if col in eff_types
        }
        n_classes = self.page_data.n_classes()
        target_type = "CATEGORICAL" if n_classes > 2 else "BINARY"
        scheme = self.page_validation.validation_scheme()

        return {
            "engine": self.page_algorithm.selected_engine(),
            "target": target,
            "target_type": target_type,
            "spec": spec,
            "predictors": predictors,
            "target_class": self.page_data.target_class(),
            "class_labels": self.page_data.class_labels(),
            "weight_col": self.page_data.weight_col(),
            "population_col": self.page_data.population_col(),
            "population_ok_values": self.page_data.population_ok_values(),
            "intervals": self.page_predictors.custom_intervals(),
            "scheme": scheme,
            "train_frac": self.page_validation.train_frac(),
            "k": self.page_validation.cv_k(),
            "seed": self.page_validation.seed(),
            "stratify_by": self.page_validation.stratify_by(),
            "max_depth": self.page_governance.max_depth(),
            "min_parent_size": self.page_governance.min_parent_size(),
            "min_child_size": self.page_governance.min_child_size(),
            "min_child_weight": self.page_governance.min_child_weight(),
            "engine_params": self.page_governance.engine_params(),
            "cost_matrix": self.page_governance.cost_matrix(),
            "priors": self.page_governance.priors(),
            "priors_mode": self.page_governance.priors_mode(),
            "priors_vector": self.page_governance.priors_vector(),
            "adjust_priors_by_costs": self.page_governance.adjust_priors_by_costs(),
            "auto_prune": self.page_governance.auto_prune(),
            "se_multiplier": self.page_governance.se_multiplier(),
            "governance_mode": self.page_governance.governance_mode(),
            "apply_jeffreys": self.page_governance.apply_jeffreys(),
            "pd_floor": self.page_governance.pd_floor(),
            "relaxed_invariants": self.page_governance.relaxed_invariants(),
            "custom_confirmed": self.page_governance.custom_confirmed(),
        }

    def validate_selection(self) -> list[str]:
        """Run the single shared algorithm/target validator (DEC-02)."""
        return validate_algorithm_target(
            self.page_algorithm.selected_engine(),
            self.page_data.target(),
            self.page_data.target_level(),
            self.page_predictors.selected_predictors(),
            n_classes=self.page_data.n_classes(),
            weight_col=self.page_data.weight_col(),
            population_col=self.page_data.population_col(),
        )

    # --- Qt validation & lifecycle overrides -------------------------------

    def validateCurrentPage(self) -> bool:
        """Validate current page consistently on Next and Finish (DEC-02)."""
        cur_id = self.currentId()
        if cur_id == self._page_id_algorithm:
            if not self.page_algorithm.isComplete():
                return False
        elif cur_id == self._page_id_predictors:
            if not self.page_predictors.validatePage():
                return False
        elif cur_id == self._page_id_governance:
            errs = self.validate_selection()
            if errs:
                self.page_predictors.validatePage()
                self.page_governance.set_validation_error("\n".join(errs))
                return False
            self.page_governance.set_validation_error("")
            if not self.page_validation.validatePage():
                return False
            if not self.page_governance.validatePage():
                return False
        return super().validateCurrentPage()

    def accept(self) -> None:
        """Enforce shared validator and governance confirmation on Finish (DEC-02)."""
        errs = self.validate_selection()
        if errs:
            self.page_predictors.validatePage()
            self.page_governance.set_validation_error("\n".join(errs))
            return
        self.page_governance.set_validation_error("")
        if not self.page_validation.validatePage():
            return
        if not self.page_governance.validatePage():
            return
        spec = self.build_wizard_spec()
        self.finished_with_spec.emit(spec)
        super().accept()

    # --- Theme & i18n ------------------------------------------------------

    def _all_pages(self) -> tuple[object, ...]:
        return (
            self.page_algorithm,
            self.page_data,
            self.page_predictors,
            self.page_validation,
            self.page_governance,
        )

    def retheme(self, theme: str) -> None:
        """Reload all icons across the 5 steps and synchronize QPalette."""
        self._theme = theme
        self.setWindowIcon(load_brand_icon(theme=theme))
        app = QApplication.instance()
        if app is not None:
            self.setPalette(app.palette())
        for page in self._all_pages():
            page.retheme(theme)  # type: ignore[attr-defined]
        self._style_finish_button()

    def retranslate_ui(self) -> None:
        """Update wizard chrome and all 5 steps for the active language."""
        self.setWindowTitle(tr("wizard_title"))
        self.setButtonText(QWizard.WizardButton.NextButton, tr("wizard_next"))
        self.setButtonText(QWizard.WizardButton.BackButton, tr("wizard_back"))
        self.setButtonText(QWizard.WizardButton.FinishButton, tr("wizard_finish"))
        self.setButtonText(QWizard.WizardButton.CancelButton, tr("wizard_cancel"))
        self._style_finish_button()
        for page in self._all_pages():
            page.retranslate_ui()  # type: ignore[attr-defined]
        self._refresh_governance_summary()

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
