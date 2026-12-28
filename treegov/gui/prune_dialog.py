"""Layer L2 Cost-Complexity Pruning (CCP) dialog over SessionCoordinator.

Architectural contract (docs/8.0.c section 5.1, DEC-08, DEC-10, DEC-35, CB-S3-05):
- Pure Layer L2 modal QDialog: zero treegov.core, numpy, pandas, or scipy imports.
- Consumes pruning sequence dicts via SessionCoordinator.get_prune_sequence().
- Supports live preview of alpha / terminal nodes / R(T), tri-state governance
  framing (BANKING / RESEARCH / CUSTOM), Copy Table (TSV) via clipboard_utils,
  and reversible apply signaling for QUndoStack integration.
- Zero inline hex colors, zero hardcoded light icons, zero production asserts,
  and idempotent language_bus detachment on close/done (MAY-04).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.clipboard_utils import (
    copy_table_to_tsv,
    install_table_copy_shortcut,
)
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import GovernanceStamp

__all__ = ["PruneDialog", "PruneDialogV2"]

_DEFAULT_THEME: str = available_themes()[0]
_HEADERS: tuple[str, ...] = (
    "prune_col_alpha",
    "prune_col_terminal_nodes",
    "prune_col_error",
)


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after updating dynamic properties."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _format_real(value: object) -> str:
    """Format finite floating-point metrics to 4 decimals with dot separator."""
    if value is None or isinstance(value, bool):
        return "—"
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(num):
        return "—"
    if num == 0.0:
        num = 0.0
    return f"{num:.4f}"


def _format_int(value: object) -> str:
    """Format integer counts cleanly without trailing decimal zeros."""
    if value is None or isinstance(value, bool):
        return "—"
    try:
        return str(int(round(float(value))))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(value)


class PruneDialog(QDialog):
    """Modal Layer L2 Cost-Complexity Pruning dialog."""

    prune_alpha_requested = Signal(float)
    auto_prune_requested = Signal(float)
    unprune_requested = Signal()

    def __init__(
        self,
        coordinator: Any,
        *,
        tree_id: str | None = None,
        stamp: GovernanceStamp | None = None,
        sequence: Sequence[Mapping[str, object]] | None = None,
        base_step: Mapping[str, object] | None = None,
        apply_directly: bool = False,
        supports_pruning: bool | None = None,
        validation_scheme: str | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._tree_id = tree_id
        self._stamp = self._resolve_stamp(stamp)
        self._apply_directly = bool(apply_directly)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._selected_alpha: float | None = None
        self._bus_connected = False
        self._is_pruned: bool = bool(
            self._coordinator is not None
            and hasattr(self._coordinator, "is_pruned")
            and self._coordinator.is_pruned(self._tree_id)
        )
        self._supports_pruning, self._validation_scheme = self._resolve_auto_prune_caps(
            supports_pruning, validation_scheme
        )

        if sequence is not None:
            ccp_steps: list[dict[str, object]] = [dict(step) for step in sequence]
        elif coordinator is not None:
            ccp_steps = [
                dict(step) for step in coordinator.get_prune_sequence(tree_id)
            ]
        else:
            ccp_steps = []

        resolved_base: dict[str, object] | None = None
        if base_step is not None:
            resolved_base = {**dict(base_step), "is_base": True}
        elif (
            sequence is None
            and coordinator is not None
            and hasattr(coordinator, "get_unpruned_tree_stats")
            and ccp_steps
        ):
            try:
                raw_base = coordinator.get_unpruned_tree_stats(tree_id)
                if isinstance(raw_base, Mapping):
                    resolved_base = {**dict(raw_base), "is_base": True}
            except (KeyError, ValueError, RuntimeError):
                resolved_base = None

        rows: list[dict[str, object]] = []
        if resolved_base is not None:
            rows.append(resolved_base)
        rows.extend(ccp_steps)
        self._sequence: tuple[dict[str, object], ...] = tuple(rows)
        self._collapses_to_root_at_zero: bool = any(
            not bool(s.get("is_base"))
            and int(round(float(s.get("n_leaves", 0)))) == 1  # type: ignore[arg-type]
            and float(s.get("alpha", 1.0)) <= 1e-12  # type: ignore[arg-type]
            for s in ccp_steps
        )

        self.setObjectName("pruneDialogV2")
        self.setModal(True)
        self.resize(560, 460)

        self._build_ui()
        self._populate_table()
        self._refresh_icons()
        self.retranslate_ui()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _resolve_auto_prune_caps(
        self,
        supports_pruning: bool | None,
        validation_scheme: str | None,
    ) -> tuple[bool, str]:
        sup = supports_pruning
        scheme = validation_scheme
        if (sup is None or scheme is None) and self._coordinator is not None and hasattr(
            self._coordinator, "build_action_context"
        ):
            try:
                ctx = self._coordinator.build_action_context(self._tree_id)
                if sup is None:
                    sup = bool(getattr(ctx, "supports_pruning", False))
                if scheme is None:
                    scheme = str(getattr(ctx, "validation_scheme", "holdout"))
            except (KeyError, ValueError, RuntimeError):
                pass
        return (
            bool(sup) if sup is not None else False,
            str(scheme or "holdout").strip().lower(),
        )

    def _resolve_stamp(self, stamp: GovernanceStamp | None) -> GovernanceStamp:
        if stamp is not None:
            return stamp
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_governance_stamp"
        ):
            try:
                return self._coordinator.get_governance_stamp(self._tree_id)
            except (KeyError, ValueError, RuntimeError):
                pass
        return GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            params_fingerprint="",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )

    @property
    def selected_alpha(self) -> float | None:
        """Return the alpha selected by the analyst upon Apply, or None."""
        return self._selected_alpha

    @property
    def table(self) -> QTableWidget:
        """Return the pruning sequence QTableWidget."""
        return self._table

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # Governance framing banner (CB-S3-05)
        self._gov_banner = QFrame(self)
        self._gov_banner.setObjectName("pruneGovBanner")
        banner_lay = QHBoxLayout(self._gov_banner)
        banner_lay.setContentsMargins(8, 6, 8, 6)
        self._lbl_gov_pill = QLabel(self._gov_banner)
        self._lbl_gov_pill.setObjectName("pruneGovPill")
        self._lbl_gov_msg = QLabel(self._gov_banner)
        self._lbl_gov_msg.setWordWrap(True)
        banner_lay.addWidget(self._lbl_gov_pill, 0)
        banner_lay.addWidget(self._lbl_gov_msg, 1)
        layout.addWidget(self._gov_banner)

        self._lbl_empty = QLabel(self)
        self._lbl_empty.setObjectName("pruneEmptyLabel")
        self._lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_empty.setWordWrap(True)
        layout.addWidget(self._lbl_empty)

        self._table = QTableWidget(0, len(_HEADERS), self)
        self._table.setObjectName("pruneSequenceTable")
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        self._copy_shortcut = install_table_copy_shortcut(self._table)
        layout.addWidget(self._table, 1)

        self._lbl_collapse_note = QLabel(self)
        self._lbl_collapse_note.setObjectName("pruneImbalancedNote")
        self._lbl_collapse_note.setProperty("role", "info")
        self._lbl_collapse_note.setWordWrap(True)
        self._lbl_collapse_note.setVisible(self._collapses_to_root_at_zero)
        layout.addWidget(self._lbl_collapse_note)

        self._lbl_error = QLabel(self)
        self._lbl_error.setObjectName("pruneErrorLabel")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        # Zone A — Manual Subtree Pruning (DEC-78)
        self._manual_card = QFrame(self)
        self._manual_card.setObjectName("pruneManualCard")
        manual_lay = QVBoxLayout(self._manual_card)
        manual_lay.setContentsMargins(10, 8, 10, 8)
        manual_lay.setSpacing(6)
        self._lbl_manual_title = QLabel(self._manual_card)
        self._lbl_manual_title.setObjectName("pruneManualTitle")
        self._lbl_manual_title.setProperty("sectionHeading", True)
        manual_lay.addWidget(self._lbl_manual_title)

        self._lbl_preview = QLabel(self._manual_card)
        self._lbl_preview.setObjectName("prunePreviewLabel")
        self._lbl_preview.setProperty("numeric", True)
        self._lbl_preview.setWordWrap(True)
        manual_lay.addWidget(self._lbl_preview)

        manual_btn_row = QHBoxLayout()
        manual_btn_row.setContentsMargins(0, 0, 0, 0)
        self._btn_apply = QPushButton(self._manual_card)
        self._btn_apply.setObjectName("btnApplyPrune")
        self._btn_apply.setProperty("primary", True)
        self._btn_apply.setEnabled(False)
        self._btn_apply.clicked.connect(self._on_apply)
        self._btn_restore = QPushButton(self._manual_card)
        self._btn_restore.setObjectName("btnRestoreUnpruned")
        self._btn_restore.clicked.connect(self._on_restore_unpruned)
        self._btn_restore.setVisible(self._is_pruned)
        manual_btn_row.addWidget(self._btn_apply)
        manual_btn_row.addWidget(self._btn_restore)
        manual_btn_row.addStretch(1)
        manual_lay.addLayout(manual_btn_row)
        layout.addWidget(self._manual_card)

        # Zone B — Automated Breiman m-SE Pruning (DEC-69 / DEC-78)
        self._auto_card = QFrame(self)
        self._auto_card.setObjectName("pruneAutoCard")
        auto_lay = QVBoxLayout(self._auto_card)
        auto_lay.setContentsMargins(10, 8, 10, 8)
        auto_lay.setSpacing(6)
        self._lbl_auto_title = QLabel(self._auto_card)
        self._lbl_auto_title.setObjectName("pruneAutoTitle")
        self._lbl_auto_title.setProperty("sectionHeading", True)
        auto_lay.addWidget(self._lbl_auto_title)

        auto_row = QHBoxLayout()
        auto_row.setContentsMargins(0, 0, 0, 0)
        self._lbl_se_mult = QLabel(self._auto_card)
        self._spin_se_mult = QDoubleSpinBox(self._auto_card)
        self._spin_se_mult.setObjectName("spinPruneSeMultiplier")
        self._spin_se_mult.setLocale(QLocale.c())
        self._spin_se_mult.setDecimals(2)
        self._spin_se_mult.setRange(0.0, 2.5)
        self._spin_se_mult.setSingleStep(0.25)
        self._spin_se_mult.setValue(1.0)
        self._btn_auto_prune = QPushButton(self._auto_card)
        self._btn_auto_prune.setObjectName("btnAutoPruneSe")
        self._btn_auto_prune.clicked.connect(self._on_auto_prune)
        can_auto = self._supports_pruning and self._validation_scheme != "none"
        self._spin_se_mult.setEnabled(can_auto)
        self._btn_auto_prune.setEnabled(can_auto)
        auto_row.addWidget(self._lbl_se_mult)
        auto_row.addWidget(self._spin_se_mult)
        auto_row.addWidget(self._btn_auto_prune)
        auto_row.addStretch(1)
        auto_lay.addLayout(auto_row)
        layout.addWidget(self._auto_card)

        # Footer bar: [Copy Table (TSV)] left, [Close] right.
        btn_row = QHBoxLayout()
        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopyPruneTsv")
        self._btn_copy.clicked.connect(self._on_copy_tsv)
        btn_row.addWidget(self._btn_copy)
        btn_row.addStretch(1)
        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnClosePrune")
        self._btn_close.clicked.connect(self.reject)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

    def _alpha_cell_text(self, step: Mapping[str, object]) -> str:
        base_txt = _format_real(step.get("alpha"))
        if bool(step.get("is_base")):
            return f"{base_txt} ({tr('prune_unpruned_tag')})"
        return base_txt

    def _populate_table(self) -> None:
        self._table.setRowCount(len(self._sequence))
        for row_idx, step in enumerate(self._sequence):
            values = (
                self._alpha_cell_text(step),
                _format_int(step.get("n_leaves")),
                _format_real(step.get("r_subtree")),
            )
            for col_idx, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                self._table.setItem(row_idx, col_idx, item)
        has_rows = len(self._sequence) > 0
        self._table.setVisible(has_rows)
        self._lbl_empty.setVisible(not has_rows)
        self._btn_copy.setEnabled(has_rows)
        if has_rows:
            self._table.selectRow(0)
        self._on_selection_changed()

    def _on_selection_changed(self) -> None:
        row = self._table.currentRow()
        valid = 0 <= row < len(self._sequence)
        if valid:
            step = self._sequence[row]
            is_base = bool(step.get("is_base"))
            if is_base and not self._is_pruned:
                self._btn_apply.setText(tr("prune_btn_apply"))
                self._btn_apply.setEnabled(False)
            elif is_base:
                self._btn_apply.setText(tr("prune_btn_restore_unpruned"))
                self._btn_apply.setEnabled(True)
            else:
                self._btn_apply.setText(tr("prune_btn_apply"))
                self._btn_apply.setEnabled(True)
            self._lbl_preview.setText(
                tr("mrm2_prune_preview_fmt").format(
                    alpha=self._alpha_cell_text(step),
                    leaves=_format_int(step.get("n_leaves")),
                    err=_format_real(step.get("r_subtree")),
                )
            )
        else:
            self._btn_apply.setText(tr("prune_btn_apply"))
            self._btn_apply.setEnabled(False)
            self._lbl_preview.setText(tr("mrm2_prune_select_hint"))
        _repolish(self._btn_apply)

    def _on_copy_tsv(self) -> None:
        copy_table_to_tsv(self._table)

    def _on_auto_prune(self) -> None:
        if not (self._supports_pruning and self._validation_scheme != "none"):
            return
        se_val = float(self._spin_se_mult.value())
        self._lbl_error.setVisible(False)
        if self._apply_directly and self._coordinator is not None:
            try:
                dto = self._coordinator.auto_prune(self._tree_id, se_multiplier=se_val)
                self._selected_alpha = float(dto.selected_alpha)
            except (KeyError, ValueError, RuntimeError) as exc:
                self._lbl_error.setText(str(exc))
                self._lbl_error.setVisible(True)
                return
        self.auto_prune_requested.emit(se_val)
        self.accept()

    def _on_restore_unpruned(self) -> None:
        self._lbl_error.setVisible(False)
        if self._apply_directly and self._coordinator is not None:
            try:
                self._coordinator.unprune_tree(tree_id=self._tree_id)
            except (KeyError, ValueError, RuntimeError) as exc:
                self._lbl_error.setText(str(exc))
                self._lbl_error.setVisible(True)
                return
        self._selected_alpha = 0.0
        self.unprune_requested.emit()
        self.accept()

    def _on_apply(self) -> None:
        row = self._table.currentRow()
        if not (0 <= row < len(self._sequence)):
            return
        step = self._sequence[row]
        self._lbl_error.setVisible(False)
        if bool(step.get("is_base")):
            if self._apply_directly and self._coordinator is not None:
                try:
                    self._coordinator.unprune_tree(tree_id=self._tree_id)
                except (KeyError, ValueError, RuntimeError) as exc:
                    self._lbl_error.setText(str(exc))
                    self._lbl_error.setVisible(True)
                    return
            self._selected_alpha = 0.0
            self.unprune_requested.emit()
            self.accept()
            return
        raw_alpha = float(step["alpha"])  # type: ignore[arg-type]
        alpha = 0.0 if raw_alpha <= 0.0 else raw_alpha
        if self._apply_directly and self._coordinator is not None:
            try:
                self._coordinator.prune_tree(alpha, tree_id=self._tree_id)
            except (KeyError, ValueError, RuntimeError) as exc:
                self._lbl_error.setText(str(exc))
                self._lbl_error.setVisible(True)
                return
        self._selected_alpha = alpha
        self.prune_alpha_requested.emit(alpha)
        self.accept()

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("prune", theme=self._theme))
        self._btn_copy.setIcon(load_icon("copy-tsv", theme=self._theme))

    def retheme(self, theme: str) -> None:
        """Reload dialog icons for the active theme."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Refresh all visible dialog texts for the active language."""
        self.setWindowTitle(tr("prune_dialog_title"))
        self._lbl_empty.setText(tr("prune_no_sequence"))
        self._table.setHorizontalHeaderLabels([tr(key) for key in _HEADERS])
        for row_idx, step in enumerate(self._sequence):
            if bool(step.get("is_base")) and (it := self._table.item(row_idx, 0)) is not None:
                it.setText(self._alpha_cell_text(step))
        self._lbl_collapse_note.setText(tr("prune_imbalanced_collapse_note"))
        self._lbl_collapse_note.setVisible(self._collapses_to_root_at_zero)
        self._lbl_manual_title.setText(tr("prune_zone_manual_title"))
        self._lbl_auto_title.setText(tr("prune_zone_auto_title"))
        self._btn_copy.setText(tr("mrm2_btn_copy_tsv"))
        self._btn_apply.setText(tr("prune_btn_apply"))
        self._btn_restore.setText(tr("prune_btn_restore_unpruned"))
        self._btn_close.setText(tr("mrm2_btn_close"))
        self._lbl_se_mult.setText(tr("wiz2_adv_prune_se_mult"))
        self._btn_auto_prune.setText(tr("prune_btn_auto_se"))
        if not self._supports_pruning:
            auto_tip = tr("act_grow_prune_unsupported_engine_tip")
        elif self._validation_scheme == "none":
            auto_tip = tr("act_grow_prune_unvalidated_tip")
        else:
            auto_tip = tr("prune_btn_auto_se_tip")
        self._btn_auto_prune.setToolTip(auto_tip)
        self._spin_se_mult.setToolTip(auto_tip)

        mode = self._stamp.governance_mode
        pill_keys = {
            "BANKING": "gov_pill_banking",
            "RESEARCH": "gov_pill_research",
            "CUSTOM": "gov_pill_custom",
        }
        self._lbl_gov_pill.setText(tr(pill_keys.get(mode, "gov_pill_custom")))
        self._lbl_gov_pill.setProperty("governanceMode", mode)
        _repolish(self._lbl_gov_pill)

        if mode == "BANKING":
            self._gov_banner.setProperty("severity", "warn")
            self._lbl_gov_msg.setText(tr("mrm2_prune_banking_warn"))
        elif mode == "CUSTOM":
            self._gov_banner.setProperty("severity", "warn")
            self._lbl_gov_msg.setText(tr("mrm2_prune_custom_warn"))
        else:
            self._gov_banner.setProperty("severity", "unknown")
            self._lbl_gov_msg.setText(tr("mrm2_prune_research_hint"))
        _repolish(self._gov_banner)
        self._on_selection_changed()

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


PruneDialogV2 = PruneDialog
