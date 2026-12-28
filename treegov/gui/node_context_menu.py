"""Node context menu and MRM Prune Branch reason dialog (Layer L2, DEC-21/31).

Architectural contract (docs/8.0.c §5.1-5.2, docs/8.0.e §4.2, DEC-21, DEC-31, BR-09):
- Pure Layer L2 module: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero hardcoded light icons.
- Zero-Simulation policy (BR-09): exposes ONLY 4 real actions
  (``Prune Branch...``, ``Inspect Cases (Data Viewer)``, ``View Rules (Subtree)``,
  ``Copy Node Summary``). Zero Grow / Select Predictor / Define Split actions.
- ``PruneBranchReasonDialog`` enforces DEC-31 / CB-S3-04:
  - In ``BANKING``: mandatory MRM category + justification ``>= 10`` chars.
  - In ``RESEARCH`` / ``CUSTOM``: optional category/reason; amber banner in ``CUSTOM``.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr, tr_term
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import NodeEditCapabilitiesDTO, NodeViewDTO

__all__ = [
    "MIN_BANKING_REASON_LEN",
    "MRM_PRUNE_CATEGORIES",
    "NodeContextMenu",
    "PruneBranchReasonDialog",
    "build_node_context_menu",
    "format_node_summary_tsv",
]

MIN_BANKING_REASON_LEN: int = 10

MRM_PRUNE_CATEGORIES: tuple[str, ...] = (
    "Business Policy",
    "Monotonicity",
    "Regulatory Alignment",
    "Low Sample Stability",
    "Other",
)

_DEFAULT_THEME: str = available_themes()[0]

_MRM_CATEGORY_I18N: dict[str, str] = {
    "Business Policy": "mrm_cat_business_policy",
    "Monotonicity": "mrm_cat_monotonicity",
    "Regulatory Alignment": "mrm_cat_regulatory_alignment",
    "Low Sample Stability": "mrm_cat_low_sample_stability",
    "Other": "mrm_cat_other",
}


def _category_label(cat: str) -> str:
    key = _MRM_CATEGORY_I18N.get(cat)
    return tr(key) if key else cat


def _normalize_mode(mode: str) -> str:
    norm = str(mode).strip().upper()
    return norm if norm in ("BANKING", "RESEARCH", "CUSTOM") else "BANKING"


def format_node_summary_tsv(node: NodeViewDTO, mode: str = "BANKING") -> str:
    """Format a clean TSV summary of a node for clipboard copy."""
    norm_mode = _normalize_mode(mode)
    idx = (
        node.target_class_index
        if 0 <= node.target_class_index < len(node.event_rates)
        else 0
    )
    rate = node.event_rates[idx] if node.event_rates else 0.0
    rate_label = tr_term("pd", norm_mode)
    rows = [
        ("Field", "Value"),
        ("Node ID", str(node.node_id)),
        ("Depth", str(node.depth)),
        ("Type", "Leaf" if node.is_leaf else "Internal"),
        ("N", str(node.n)),
        ("Pct Total", f"{node.pct_total * 100.0:.2f}%"),
        (rate_label, f"{rate * 100.0:.2f}%"),
        ("Predicted Class", str(node.predicted_class)),
        ("Impurity (I_G)", f"{node.gini_impurity:.4f}"),
    ]
    if not node.is_leaf and node.split_feature:
        rows.append(("Split Feature", str(node.split_feature)))
    if node.edge_label_from_parent:
        rows.append(("Incoming Rule", str(node.edge_label_from_parent)))
    return "\n".join(f"{k}\t{v}" for k, v in rows)


class PruneBranchReasonDialog(QDialog):
    """Modal MRM justification dialog for ``prune_branch`` (DEC-31 / CB-S3-04)."""

    def __init__(
        self,
        node_id: int,
        mode: str = "BANKING",
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._node_id: int = int(node_id)
        self._mode: str = _normalize_mode(mode)
        self._theme: str = theme
        self._bus_connected: bool = False

        self.setModal(True)
        self.setMinimumWidth(440)
        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()
        self._update_validation()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Amber non-regulatory banner in CUSTOM mode.
        self._custom_banner = QFrame()
        self._custom_banner.setObjectName("customGovernanceBanner")
        self._custom_banner.setVisible(self._mode == "CUSTOM")
        banner_row = QHBoxLayout(self._custom_banner)
        banner_row.setContentsMargins(8, 4, 8, 4)
        self._lbl_custom_icon = QLabel()
        self._lbl_custom_text = QLabel()
        self._lbl_custom_text.setWordWrap(True)
        banner_row.addWidget(self._lbl_custom_icon)
        banner_row.addWidget(self._lbl_custom_text, 1)
        layout.addWidget(self._custom_banner)

        form = QFormLayout()
        self._lbl_category = QLabel()
        self._combo_category = QComboBox()
        self._combo_category.setObjectName("comboPruneCategory")
        for cat in MRM_PRUNE_CATEGORIES:
            self._combo_category.addItem(_category_label(cat), userData=cat)
        form.addRow(self._lbl_category, self._combo_category)

        self._lbl_reason = QLabel()
        self._txt_reason = QPlainTextEdit()
        self._txt_reason.setObjectName("txtPruneReason")
        self._txt_reason.setMinimumHeight(80)
        self._txt_reason.textChanged.connect(self._update_validation)
        form.addRow(self._lbl_reason, self._txt_reason)
        layout.addLayout(form)

        self._lbl_counter = QLabel()
        self._lbl_counter.setObjectName("lblPruneReasonCounter")
        self._lbl_counter.setProperty("role", "secondary")
        self._lbl_counter.setVisible(self._mode == "BANKING")
        layout.addWidget(self._lbl_counter)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        if (ok_btn := self._buttons.button(QDialogButtonBox.StandardButton.Ok)) is not None:
            ok_btn.setProperty("primary", True)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        layout.addWidget(self._buttons)

    def _update_validation(self) -> None:
        reason_len = len(self._txt_reason.toPlainText().strip())
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if self._mode == "BANKING":
            valid = reason_len >= MIN_BANKING_REASON_LEN
            self._lbl_counter.setText(
                tr("prune_dlg_counter_fmt").format(
                    n=reason_len, min_n=MIN_BANKING_REASON_LEN
                )
            )
            if ok_btn is not None:
                ok_btn.setEnabled(valid)
        else:
            if ok_btn is not None:
                ok_btn.setEnabled(True)

    def result_payload(self) -> tuple[str, str]:
        """Return ``(category, reason)`` for SessionCoordinator.intervene_prune_branch."""
        cat = str(self._combo_category.currentData() or MRM_PRUNE_CATEGORIES[0])
        reason = self._txt_reason.toPlainText().strip()
        return cat, reason

    def accept(self) -> None:
        if self._mode == "BANKING":
            if len(self._txt_reason.toPlainText().strip()) < MIN_BANKING_REASON_LEN:
                self._update_validation()
                return
        super().accept()

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("prune", theme=self._theme))
        if self._mode == "CUSTOM":
            icon = load_icon("gov-custom", theme=self._theme)
            self._lbl_custom_icon.setPixmap(icon.pixmap(16, 16))

    def retheme(self, theme: str) -> None:
        """Reload dialog icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update visible labels for the active language."""
        self.setWindowTitle(tr("prune_dlg_title").format(node_id=self._node_id))
        self._lbl_category.setText(tr("prune_dlg_category"))
        for idx in range(self._combo_category.count()):
            canonical = str(self._combo_category.itemData(idx) or "")
            if canonical:
                self._combo_category.setItemText(idx, _category_label(canonical))
        self._lbl_reason.setText(tr("prune_dlg_reason"))
        self._txt_reason.setPlaceholderText(tr("prune_dlg_reason_hint"))
        self._lbl_custom_text.setText(tr("prune_dlg_custom_banner"))
        localize_button_box(self._buttons)
        self._update_validation()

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


def build_node_context_menu(
    node: NodeViewDTO,
    mode: str,
    sample_locked: bool,
    *,
    theme: str = _DEFAULT_THEME,
    on_prune: Callable[[], None] | None = None,
    on_inspect: Callable[[], None] | None = None,
    on_rules: Callable[[], None] | None = None,
    on_copy: Callable[[], None] | None = None,
    capabilities: NodeEditCapabilitiesDTO | None = None,
    on_grow_level: Callable[[], None] | None = None,
    on_grow_branch: Callable[[], None] | None = None,
    on_select_predictor: Callable[[], None] | None = None,
    on_select_surrogate: Callable[[], None] | None = None,
    on_define_split: Callable[[], None] | None = None,
    on_move_left: Callable[[], None] | None = None,
    on_move_right: Callable[[], None] | None = None,
    parent: QWidget | None = None,
) -> QMenu:
    """Build the 4-action Zero-Simulation node context menu (DEC-21 / BR-09)."""
    menu = QMenu(parent)
    menu.setObjectName("nodeContextMenu")
    menu.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
    menu.setToolTipsVisible(True)

    # 1. Prune Branch... (only enabled on internal nodes when Training sample is active).
    act_prune = QAction(tr("ctx_prune_branch"), menu)
    act_prune.setObjectName("actCtxPruneBranch")
    can_prune = (not node.is_leaf) and (not sample_locked)
    act_prune.setEnabled(can_prune)
    if sample_locked:
        act_prune.setIcon(load_icon("sample-lock", theme=theme))
        act_prune.setToolTip(tr("ctx_prune_locked_tip"))
    else:
        act_prune.setIcon(load_icon("prune", theme=theme))
        if node.is_leaf:
            act_prune.setToolTip(tr("ctx_prune_leaf_tip"))
    if on_prune is not None:
        act_prune.triggered.connect(on_prune)
    menu.addAction(act_prune)

    menu.addSeparator()

    # 2. Inspect Cases (Data Viewer).
    act_inspect = QAction(tr("ctx_inspect_cases"), menu)
    act_inspect.setObjectName("actCtxInspectCases")
    if on_inspect is not None:
        act_inspect.triggered.connect(on_inspect)
    menu.addAction(act_inspect)

    # 3. View Rules (Subtree).
    act_rules = QAction(tr("ctx_view_rules"), menu)
    act_rules.setObjectName("actCtxViewRules")
    if on_rules is not None:
        act_rules.triggered.connect(on_rules)
    menu.addAction(act_rules)

    # 4. Copy Node Summary (TSV to clipboard).
    act_copy = QAction(tr("ctx_copy_summary"), menu)
    act_copy.setObjectName("actCtxCopySummary")
    act_copy.setIcon(load_icon("copy-tsv", theme=theme))

    def _copy_summary() -> None:
        summary = format_node_summary_tsv(node, mode)
        clip = QApplication.clipboard()
        if clip is not None:
            clip.setText(summary)
        if on_copy is not None:
            on_copy()

    act_copy.triggered.connect(_copy_summary)
    menu.addAction(act_copy)

    # 5. Interactive structural editing actions (Phase 9.4, DEC-77).
    has_interactive = capabilities is not None or any(
        cb is not None
        for cb in (
            on_grow_level,
            on_grow_branch,
            on_select_predictor,
            on_select_surrogate,
            on_define_split,
            on_move_left,
            on_move_right,
        )
    )
    if has_interactive:
        reasons = dict(capabilities.disabled_reasons) if capabilities is not None else {}

        def _add_struct(
            obj_name: str,
            text_key: str,
            cap_ok: bool,
            action_id: str,
            cb: Callable[[], None] | None,
            icon_name: str | None = None,
        ) -> None:
            act = QAction(tr(text_key).replace("&", "&&"), menu)
            act.setObjectName(obj_name)
            if sample_locked:
                act.setEnabled(False)
                act.setIcon(load_icon("sample-lock", theme=theme))
                act.setToolTip(tr("ctx_edit_locked_tip"))
            else:
                act.setEnabled(bool(cap_ok))
                if icon_name:
                    act.setIcon(load_icon(icon_name, theme=theme))
                if not cap_ok and action_id in reasons:
                    act.setToolTip(tr(reasons[action_id]))
            if cb is not None:
                act.triggered.connect(cb)
            menu.addAction(act)

        c = capabilities
        menu.addSeparator()
        _add_struct(
            "actCtxGrowLevel",
            "ctx_grow_one_level",
            node.is_leaf if c is None else c.can_grow_one_level,
            "act_grow_tree_one_level",
            on_grow_level,
        )
        _add_struct(
            "actCtxGrowBranch",
            "ctx_grow_branch",
            node.is_leaf if c is None else c.can_grow_branch,
            "act_grow_branch",
            on_grow_branch,
        )
        menu.addSeparator()
        _add_struct(
            "actCtxSelectPredictor",
            "ctx_select_predictor",
            True if c is None else c.can_select_predictor,
            "act_select_predictor",
            on_select_predictor,
        )
        _add_struct(
            "actCtxSelectSurrogate",
            "ctx_select_surrogate",
            False if c is None else c.can_select_surrogate,
            "act_select_surrogate",
            on_select_surrogate,
        )
        _add_struct(
            "actCtxDefineSplit",
            "ctx_define_split",
            True if c is None else c.can_define_split,
            "act_define_split",
            on_define_split,
        )
        menu.addSeparator()
        _add_struct(
            "actCtxMoveLeft",
            "ctx_move_left",
            False if c is None else c.can_move_left,
            "act_move_node_left",
            on_move_left,
            icon_name="move-one-left",
        )
        _add_struct(
            "actCtxMoveRight",
            "ctx_move_right",
            False if c is None else c.can_move_right,
            "act_move_node_right",
            on_move_right,
            icon_name="move-one-right",
        )
    return menu


class NodeContextMenu:
    """Thin namespace wrapper exposing ``build`` and ``PruneBranchReasonDialog``."""

    build = staticmethod(build_node_context_menu)
    ReasonDialog = PruneBranchReasonDialog
