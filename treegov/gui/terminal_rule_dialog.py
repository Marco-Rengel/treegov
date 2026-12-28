"""Rule-based terminal node selection dialog for TreeGov v2 (Layer L2, DEC-50).

Architectural contract (docs/8.0.c section 3.2, DEC-43, DEC-50, MAY-04):
- Pure Layer L2 modal QDialog: zero treegov.core, numpy, pandas, or scipy imports.
- Consumes immutable ``Sequence[NodeViewDTO]`` (Layer L1) only.
- Filters terminal (leaf) nodes by minimum population (``n >=``) and
  event-rate range (``min_rate <= rate_pct <= max_rate``) with tri-state
  terminology via ``tr_term("bad_rate", governance_mode)``.
- Live preview of matching terminal node count, ``QLocale.c()`` spinboxes,
  zero inline hex colors, and idempotent ``language_bus`` detachment.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QLocale
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr, tr_term
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import NodeViewDTO

__all__ = ["TerminalRuleSelectionDialog"]

_DEFAULT_THEME: str = available_themes()[0]


def _normalize_mode(mode: str) -> str:
    norm = str(mode).strip().upper()
    return norm if norm in ("BANKING", "RESEARCH", "CUSTOM") else "BANKING"


def _node_event_rate_pct(node: NodeViewDTO) -> float:
    idx = (
        node.target_class_index
        if 0 <= node.target_class_index < len(node.event_rates)
        else 0
    )
    rate = node.event_rates[idx] if node.event_rates else 0.0
    return float(rate) * 100.0


class TerminalRuleSelectionDialog(QDialog):
    """Modal dialog for filtering and selecting terminal nodes by rule criteria."""

    def __init__(
        self,
        nodes: Sequence[NodeViewDTO],
        *,
        governance_mode: str = "BANKING",
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._leaves: tuple[NodeViewDTO, ...] = tuple(nd for nd in nodes if nd.is_leaf)
        self._mode: str = _normalize_mode(governance_mode)
        self._theme: str = theme
        self._bus_connected: bool = False

        self.setObjectName("terminalRuleSelectionDialog")
        self.setModal(True)
        self.setMinimumWidth(360)
        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()
        self._update_preview()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._lbl_min_n = QLabel()
        self._spin_min_n = QSpinBox()
        self._spin_min_n.setObjectName("spinTermMinN")
        self._spin_min_n.setRange(0, 1_000_000)
        self._spin_min_n.setValue(0)
        self._spin_min_n.valueChanged.connect(self._update_preview)

        self._lbl_min_rate = QLabel()
        self._spin_min_rate = QDoubleSpinBox()
        self._spin_min_rate.setObjectName("spinTermMinRate")
        self._spin_min_rate.setLocale(QLocale.c())
        self._spin_min_rate.setRange(0.0, 100.0)
        self._spin_min_rate.setDecimals(2)
        self._spin_min_rate.setSingleStep(1.0)
        self._spin_min_rate.setValue(0.0)
        self._spin_min_rate.valueChanged.connect(self._update_preview)

        self._lbl_max_rate = QLabel()
        self._spin_max_rate = QDoubleSpinBox()
        self._spin_max_rate.setObjectName("spinTermMaxRate")
        self._spin_max_rate.setLocale(QLocale.c())
        self._spin_max_rate.setRange(0.0, 100.0)
        self._spin_max_rate.setDecimals(2)
        self._spin_max_rate.setSingleStep(1.0)
        self._spin_max_rate.setValue(100.0)
        self._spin_max_rate.valueChanged.connect(self._update_preview)

        form.addRow(self._lbl_min_n, self._spin_min_n)
        form.addRow(self._lbl_min_rate, self._spin_min_rate)
        form.addRow(self._lbl_max_rate, self._spin_max_rate)
        layout.addLayout(form)

        self._lbl_preview = QLabel()
        self._lbl_preview.setObjectName("lblTermRulePreview")
        self._lbl_preview.setProperty("role", "secondary")
        layout.addWidget(self._lbl_preview)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        layout.addWidget(self._buttons)

    def matching_node_ids(self) -> tuple[int, ...]:
        """Return leaf node IDs matching current population and rate thresholds."""
        min_n = int(self._spin_min_n.value())
        min_rate = float(self._spin_min_rate.value())
        max_rate = float(self._spin_max_rate.value())
        matched: list[int] = []
        for nd in self._leaves:
            if nd.n < min_n:
                continue
            rate_pct = _node_event_rate_pct(nd)
            if min_rate - 1e-9 <= rate_pct <= max_rate + 1e-9:
                matched.append(nd.node_id)
        return tuple(matched)

    def _update_preview(self) -> None:
        matched = self.matching_node_ids()
        self._lbl_preview.setText(
            tr("term_rule_preview").format(
                matched=len(matched), total=len(self._leaves)
            )
        )

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("select-terminals", theme=self._theme))

    def retheme(self, theme: str) -> None:
        """Reload dialog icon for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update all localized captions and tri-state metric labels."""
        metric = tr_term("bad_rate", self._mode)
        self.setWindowTitle(tr("term_rule_title"))
        self._lbl_min_n.setText(tr("term_rule_min_n"))
        self._lbl_min_rate.setText(tr("term_rule_min_rate").format(metric=metric))
        self._lbl_max_rate.setText(tr("term_rule_max_rate").format(metric=metric))
        localize_button_box(self._buttons)
        self._update_preview()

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
