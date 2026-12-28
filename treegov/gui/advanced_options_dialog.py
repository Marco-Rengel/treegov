"""Dynamic EngineDescriptor-driven Advanced Options dialog (Layer L2, DEC-71).

Architectural contract (docs/9.0 section 5.6.2, DEC-37, DEC-47, DEC-71):
- Pure Layer L2 dialog: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hexadecimal colors, zero hardcoded light icons, zero asserts.
- Tab visibility driven exclusively by ``EngineDescriptorDTO.advanced_tabs``
  and capability booleans (``supports_pruning``, ``supports_priors``,
  ``supports_costs``), with automatic parameter-tab generation for future
  post-v1.0 registered white-box engines.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from treegov.gui._advanced_tabs import (
    ChaidTab,
    CostsTab,
    CrtTab,
    GenericEngineTab,
    PriorsTab,
    PruningTab,
    QuestTab,
    StoppingTab,
    builtin_engine_descriptor,
    is_uniform_cost_matrix,
)
from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import EngineDescriptorDTO

__all__ = [
    "AdvancedOptionsDialog",
    "ENGINE_DISPLAY_NAMES",
    "SUPPORTED_ENGINES",
    "format_engine_display_name",
]

_DEFAULT_THEME: str = available_themes()[0]

SUPPORTED_ENGINES: tuple[str, ...] = (
    "CHAID",
    "CHAID_EXHAUSTIVE",
    "CRT",
    "QUEST",
)

ENGINE_DISPLAY_NAMES: dict[str, str] = {
    "CHAID": "CHAID",
    "CHAID_EXHAUSTIVE": "Exhaustive CHAID",
    "CRT": "C&RT",
    "QUEST": "QUEST",
}


def format_engine_display_name(
    engine_id: str | None,
    *,
    escape_mnemonic: bool = False,
) -> str:
    """Return canonical visible engine display name (e.g. 'CRT' -> 'C&RT')."""
    raw = str(engine_id or "").strip()
    if not raw:
        return ""
    display = ENGINE_DISPLAY_NAMES.get(raw.upper(), raw)
    return display.replace("&", "&&") if escape_mnemonic else display

_TAB_TITLE_KEYS: dict[str, str] = {
    "stopping": "wiz2_adv_tab_stopping",
    "chaid": "wiz2_adv_tab_chaid",
    "crt": "wiz2_adv_tab_crt",
    "quest": "wiz2_adv_tab_quest",
    "engine": "wiz2_adv_tab_engine",
    "pruning": "wiz2_adv_tab_pruning",
    "priors": "wiz2_adv_tab_priors",
    "costs": "wiz2_adv_tab_costs",
}


class AdvancedOptionsDialog(QDialog):
    """Dynamic tabbed modal dialog driven by ``EngineDescriptorDTO`` (DEC-71)."""

    def __init__(
        self,
        engine: str | EngineDescriptorDTO,
        *,
        max_depth: int = 4,
        min_parent_size: int | None = None,
        min_child_size: int = 50,
        min_child_weight: float | None = None,
        has_weight_col: bool = True,
        engine_params: Mapping[str, object] | None = None,
        class_labels: Sequence[str] | None = None,
        cost_matrix: Sequence[Sequence[float]] | None = None,
        priors_mode: str = "training",
        priors_vector: Sequence[float] | None = None,
        adjust_priors_by_costs: bool = False,
        auto_prune: bool = False,
        se_multiplier: float = 1.0,
        validation_scheme: str = "holdout",
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if isinstance(engine, EngineDescriptorDTO):
            self._descriptor = engine
        else:
            self._descriptor = builtin_engine_descriptor(str(engine))

        self._engine: str = self._descriptor.engine_id
        self._has_weight_col: bool = bool(has_weight_col)
        self._theme: str = theme if theme in available_themes() else _DEFAULT_THEME
        self._initial_engine_params: dict[str, object] = (
            dict(engine_params) if engine_params is not None else {}
        )
        self._class_labels: tuple[str, ...] = (
            tuple(str(c) for c in class_labels)
            if class_labels and len(class_labels) >= 2
            else ("1", "0")
        )
        self._validation_scheme: str = (
            str(validation_scheme or "holdout").strip().lower()
        )
        self._bus_connected: bool = False

        self._tab_order: list[str] = []
        self._tab_widgets: dict[str, QWidget] = {}
        self._stopping_tab: StoppingTab | None = None
        self._engine_tab: ChaidTab | CrtTab | QuestTab | GenericEngineTab | None = None
        self._pruning_tab: PruningTab | None = None
        self._priors_tab: PriorsTab | None = None
        self._costs_tab: CostsTab | None = None

        self.setObjectName("advancedOptionsDialog")
        self.setModal(True)
        self.setMinimumSize(650, 360)
        self.resize(680, 410)

        self._build_ui(
            max_depth=max_depth,
            min_parent_size=min_parent_size,
            min_child_size=min_child_size,
            min_child_weight=min_child_weight,
            cost_matrix=cost_matrix,
            priors_mode=priors_mode,
            priors_vector=priors_vector,
            adjust_priors_by_costs=adjust_priors_by_costs,
            auto_prune=auto_prune,
            se_multiplier=se_multiplier,
        )
        self._refresh_icons()
        self.retranslate_ui()
        self._update_ok_enabled()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def descriptor(self) -> EngineDescriptorDTO:
        """Return the EngineDescriptorDTO governing this dialog."""
        return self._descriptor

    @property
    def tab_widget(self) -> QTabWidget:
        """Return the dynamic QTabWidget hosting engine-eligible tabs."""
        return self._tabs

    def tab_ids(self) -> tuple[str, ...]:
        """Return visible tab identifiers in display order."""
        return tuple(self._tab_order)

    def _build_ui(
        self,
        *,
        max_depth: int,
        min_parent_size: int | None,
        min_child_size: int,
        min_child_weight: float | None,
        cost_matrix: Sequence[Sequence[float]] | None,
        priors_mode: str,
        priors_vector: Sequence[float] | None,
        adjust_priors_by_costs: bool,
        auto_prune: bool,
        se_multiplier: float,
    ) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        self._tabs = QTabWidget(self)
        self._tabs.setObjectName("advancedOptionsTabs")
        layout.addWidget(self._tabs, 1)

        desc = self._descriptor
        ep = self._initial_engine_params
        cm_active = bool(cost_matrix) and not is_uniform_cost_matrix(cost_matrix)

        for tab_id in desc.advanced_tabs:
            if tab_id == "stopping":
                tab = StoppingTab(
                    max_depth=max_depth,
                    min_parent_size=min_parent_size,
                    min_child_size=min_child_size,
                    min_child_weight=min_child_weight,
                    has_weight_col=self._has_weight_col,
                    parent=self._tabs,
                )
                self._stopping_tab = tab
                self._add_tab(tab_id, tab)
            elif tab_id == "chaid":
                tab_ch = ChaidTab(desc, ep, parent=self._tabs)
                self._engine_tab = tab_ch
                self._add_tab(tab_id, tab_ch)
            elif tab_id == "crt":
                tab_crt = CrtTab(ep, parent=self._tabs)
                self._engine_tab = tab_crt
                self._add_tab(tab_id, tab_crt)
            elif tab_id == "quest":
                tab_q = QuestTab(ep, parent=self._tabs)
                self._engine_tab = tab_q
                self._add_tab(tab_id, tab_q)
            elif tab_id == "engine":
                tab_g = GenericEngineTab(desc, ep, parent=self._tabs)
                self._engine_tab = tab_g
                self._add_tab(tab_id, tab_g)
            elif tab_id == "pruning" and desc.supports_pruning:
                tab_p = PruningTab(
                    auto_prune=auto_prune,
                    se_multiplier=se_multiplier,
                    validation_scheme=self._validation_scheme,
                    parent=self._tabs,
                )
                self._pruning_tab = tab_p
                self._add_tab(tab_id, tab_p)
            elif tab_id == "priors" and desc.supports_priors:
                tab_pr = PriorsTab(
                    class_labels=self._class_labels,
                    priors_mode=priors_mode,
                    priors_vector=priors_vector,
                    adjust_priors_by_costs=adjust_priors_by_costs,
                    cost_matrix_active=cm_active,
                    parent=self._tabs,
                )
                self._priors_tab = tab_pr
                self._add_tab(tab_id, tab_pr)
            elif tab_id == "costs" and desc.supports_costs:
                tab_c = CostsTab(
                    class_labels=self._class_labels,
                    supports_cost_sensitive_growth=desc.supports_cost_sensitive_growth,
                    cost_matrix=cost_matrix,
                    parent=self._tabs,
                )
                self._costs_tab = tab_c
                self._add_tab(tab_id, tab_c)

        if self._costs_tab is not None:
            self._costs_tab.validation_changed.connect(
                lambda _ok: self._update_ok_enabled()
            )
            if self._priors_tab is not None:
                self._costs_tab.costs_changed.connect(
                    self._priors_tab.set_cost_matrix_active
                )
                self._costs_tab.costs_changed.connect(
                    lambda _act: self._update_ok_enabled()
                )
        if self._priors_tab is not None:
            self._priors_tab.validation_changed.connect(
                lambda _ok: self._update_ok_enabled()
            )
            self._priors_tab.chk_adjust_by_costs.toggled.connect(
                lambda _c: self._update_ok_enabled()
            )

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        layout.addWidget(self._buttons)

    def _add_tab(self, tab_id: str, widget: QWidget) -> None:
        self._tab_order.append(tab_id)
        self._tab_widgets[tab_id] = widget
        self._tabs.addTab(widget, "")

    def _update_ok_enabled(self) -> None:
        ok = True
        if self._priors_tab is not None and not self._priors_tab.is_valid():
            ok = False
        if self._costs_tab is not None and not self._costs_tab.is_valid():
            ok = False
        if (
            ok
            and self._priors_tab is not None
            and self._costs_tab is not None
            and self._priors_tab.chk_adjust_by_costs.isChecked()
        ):
            mat = self._costs_tab.cost_matrix_or_none()
            if mat is not None:
                for row in mat:
                    if math.fsum(row) <= 0.0:
                        ok = False
                        break
        btn_ok = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if btn_ok is not None:
            btn_ok.setEnabled(ok)

    def _refresh_icons(self) -> None:
        icon_name = self._descriptor.icon_name or "engine-crt"
        self.setWindowIcon(load_icon(icon_name, theme=self._theme))

    # --- Public parameter getters -----------------------------------------

    def common_params(self) -> dict[str, object]:
        """Return common TreeBuilder stopping parameters."""
        if self._stopping_tab is not None:
            return self._stopping_tab.values()
        return {
            "max_depth": 4,
            "min_parent_size": None,
            "min_child_size": 50,
            "min_child_weight": None,
        }

    def engine_params(self) -> dict[str, object]:
        """Return active engine hyperparameters validated against descriptor."""
        if self._engine_tab is not None:
            return self._engine_tab.engine_params()
        return {}

    def pruning_params(self) -> dict[str, object]:
        """Return automated pruning settings (auto_prune, se_multiplier)."""
        if self._pruning_tab is not None:
            return self._pruning_tab.values()
        return {"auto_prune": False, "se_multiplier": 1.0}

    def priors_params(self) -> dict[str, object]:
        """Return class priors settings (priors, priors_mode, priors_vector, adjust)."""
        if self._priors_tab is not None:
            return self._priors_tab.values()
        return {
            "priors": "training",
            "priors_mode": "training",
            "priors_vector": (),
            "adjust_priors_by_costs": False,
        }

    def cost_matrix(self) -> tuple[tuple[float, ...], ...] | None:
        """Return active non-uniform K x K cost matrix, or None if uniform."""
        if self._costs_tab is not None:
            return self._costs_tab.cost_matrix_or_none()
        return None

    def all_params(self) -> dict[str, object]:
        """Return complete parameter bundle ready for GovernanceStep / SessionCoordinator."""
        out: dict[str, object] = self.common_params()
        out["engine_params"] = self.engine_params()
        out.update(self.pruning_params())
        out.update(self.priors_params())
        out["cost_matrix"] = self.cost_matrix()
        return out

    # --- Theme & i18n -----------------------------------------------------

    def retheme(self, theme: str) -> None:
        """Reload dialog icon for the active theme."""
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all visible strings for the active language."""
        display = format_engine_display_name(
            self._descriptor.display_name or self._engine
        )
        self.setWindowTitle(tr("wiz2_adv_title").format(engine=display))
        for idx, tab_id in enumerate(self._tab_order):
            title_key = _TAB_TITLE_KEYS.get(tab_id, "wiz2_adv_tab_engine")
            title = display if tab_id == "engine" else tr(title_key)
            self._tabs.setTabText(idx, title.replace("&", "&&"))
            widget = self._tab_widgets[tab_id]
            if hasattr(widget, "retranslate_ui"):
                widget.retranslate_ui()  # type: ignore[attr-defined]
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
