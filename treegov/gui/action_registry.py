"""Centralized fail-fast ActionRegistry and declarative ActionPolicy (Layer L3).

Architectural contract (docs/8.0.b sections 4-5, docs/8.0.e section 6):
- Fail-fast QKeySequence uniqueness validation per ShortcutContext (REM-01),
  with Ctrl+S reserved exclusively for ``act_save_project`` and Alt+1..5
  mapped to the five analytical sub-views.
- ``audit()`` / ``validate_all_connected()`` verifies zero orphan actions and
  validates toolbar icons/tooltips (REM-13, 3.11 section 3.2.1).
- Declarative ``refresh(ctx: ActionContext)`` enforces sample read-only locks
  on Testing/OOT, busy locks, tri-state IFRS 9 / ECL gating (CB-S2-04),
  progressive disclosure on OOT/Batch/C-C (CB-S2-05), reconciled Audit Trail
  visibility (DEC-31 / CB-S2-08), and Export / Select Terminal Nodes guards
  (REM-15).
- Zero treegov.core / numpy / pandas / scipy imports, zero inline hex colors.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, SIGNAL
from PySide6.QtGui import QAction, QActionGroup, QKeySequence

from treegov.gui.i18n import VALID_GOVERNANCE_MODES, tr, tr_term
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import ActionContext

__all__ = [
    "ActionPolicy",
    "ActionRegistry",
    "ActionSpec",
    "EXPORT_ACTION_IDS",
    "INTERACTIVE_EDIT_ACTION_IDS",
    "INTERACTIVE_EDIT_SPECS",
    "STANDARD_SHELL_SPECS",
    "SUBTAB_ACTION_IDS",
]

_DEFAULT_THEME: str = available_themes()[0]
_SAVE_SHORTCUT_PORTABLE: str = QKeySequence("Ctrl+S").toString(
    QKeySequence.SequenceFormat.PortableText
)
_SAVE_PROJECT_ACTION_ID: str = "act_save_project"

SUBTAB_ACTION_IDS: tuple[str, ...] = (
    "act_subtab_1",
    "act_subtab_2",
    "act_subtab_3",
    "act_subtab_4",
    "act_subtab_5",
)

EXPORT_ACTION_IDS: tuple[str, ...] = (
    "act_export_model",
    "act_export_tree_html",
    "act_export_gains",
    "act_export_chart",
    "act_export_risk",
    "act_export_rules",
    "act_export_summary",
)

_SAMPLE_LOCKED_ACTIONS: frozenset[str] = frozenset(
    {
        "act_define_variable",
        "act_advanced_options",
        "act_train_grow",
        "act_prune_tree",
        "act_grow_and_prune",
        "act_undo",
        "act_redo",
        "act_grow_tree_one_level",
        "act_remove_tree_one_level",
        "act_grow_branch",
        "act_remove_branch",
        "act_select_predictor",
        "act_select_surrogate",
        "act_define_split",
        "act_move_node_left",
        "act_move_node_right",
    }
)

INTERACTIVE_EDIT_ACTION_IDS: tuple[str, ...] = (
    "act_grow_tree_one_level",
    "act_remove_tree_one_level",
    "act_grow_branch",
    "act_remove_branch",
    "act_select_predictor",
    "act_select_surrogate",
    "act_define_split",
    "act_move_node_left",
    "act_move_node_right",
)


@dataclass(frozen=True, slots=True)
class ActionSpec:
    """Declarative metadata for a registered shell QAction."""

    action_id: str
    text_key: str | None = None
    term_concept: str | None = None
    fallback_text: str = ""
    tooltip_key: str | None = None
    fallback_tooltip: str = ""
    icon_name: str | None = None
    icon_token: str = "FG"
    shortcut: str | Sequence[str] | None = None
    shortcut_context: Qt.ShortcutContext = Qt.ShortcutContext.WindowShortcut
    checkable: bool = False
    in_toolbar: bool = False


class ActionPolicy:
    """Pure declarative evaluator for ActionContext -> (visible, enabled, tooltip)."""

    @staticmethod
    def evaluate(
        action_id: str,
        ctx: ActionContext,
        *,
        tree_count: int | None = None,
    ) -> tuple[bool, bool, str | None]:
        """Return ``(visible, enabled, tooltip_override)`` for ``action_id``."""
        is_loaded = ctx.flow_state in {"LOADED", "TRAINED", "OOT_READY"}
        is_trained = ctx.flow_state in {"TRAINED", "OOT_READY"}
        sample_locked = ctx.active_sample in {"Testing", "OOT"}
        busy = ctx.busy
        mode = ctx.governance_mode
        n_trees = tree_count if tree_count is not None else (1 if is_loaded else 0)

        # Always-on shell chrome actions
        if action_id in {
            "act_exit",
            "act_toggle_dock_project",
            "act_toggle_dock_hud",
            "act_reset_layout",
            "act_theme_light",
            "act_theme_dark",
            "act_lang_en",
            "act_lang_es",
            "act_user_manual",
            "act_shortcuts_help",
            "act_governance_guide",
            "act_node_colors_guide",
            "act_academic_refs",
            "act_about",
            "act_cycle_focus",
            *SUBTAB_ACTION_IDS,
        }:
            return True, True, None

        # File lifecycle
        if action_id in {"act_new_project", "act_open_project", "act_open_dataset"}:
            return True, not busy, None
        if action_id in {"act_save_project", "act_save_project_as", "act_new_tree"}:
            return True, is_loaded and not busy, None
        if action_id == "act_revert_project":
            can_revert = is_loaded and ctx.has_saved_path and ctx.is_dirty and not busy
            return True, can_revert, None
        if action_id == "act_close_project":
            return True, (is_loaded or n_trees >= 1) and not busy, None

        # Exports (6 active destinations + Model XML/JSON via EXT-05) (REM-15)
        if action_id in EXPORT_ACTION_IDS:
            return True, is_trained and not busy, None

        # Edit actions
        if action_id == "act_undo":
            if sample_locked:
                return True, False, _sample_lock_tip(ctx.active_sample)
            return True, is_loaded and ctx.can_undo and not busy, None
        if action_id == "act_redo":
            if sample_locked:
                return True, False, _sample_lock_tip(ctx.active_sample)
            return True, is_loaded and ctx.can_redo and not busy, None
        if action_id == "act_copy":
            return True, is_loaded or ctx.selection_state == "TABLE_CELLS", None
        if action_id in {
            "act_copy_tree_image",
            "act_find_node",
            "act_clear_selection",
        }:
            return True, is_trained, None
        if action_id in {"act_select_terminal_all", "act_select_terminal_rule"}:
            return True, is_trained and not busy, None

        # Structural modeling / tree editing (blocked on Testing/OOT or busy)
        if action_id in {"act_define_variable", "act_advanced_options", "act_train_grow"}:
            if sample_locked:
                return True, False, _sample_lock_tip(ctx.active_sample)
            return True, is_loaded and not busy, None
        if action_id == "act_prune_tree":
            if sample_locked:
                return True, False, _sample_lock_tip(ctx.active_sample)
            return True, is_trained and not busy, None
        if action_id == "act_grow_and_prune":
            if sample_locked:
                return True, False, _sample_lock_tip(ctx.active_sample)
            if not is_trained:
                return True, False, None
            if not ctx.supports_pruning:
                return True, False, tr("act_grow_prune_unsupported_engine_tip")
            if ctx.validation_scheme == "none":
                return True, False, tr("act_grow_prune_unvalidated_tip")
            return True, not busy, None

        # Interactive tree editing (Phase 9.4, DEC-77)
        if action_id in {"act_grow_tree_one_level", "act_remove_tree_one_level"}:
            if sample_locked:
                return True, False, _sample_lock_tip(ctx.active_sample)
            return True, is_trained and not busy, None
        if action_id in {
            "act_grow_branch",
            "act_remove_branch",
            "act_select_predictor",
            "act_select_surrogate",
            "act_define_split",
            "act_move_node_left",
            "act_move_node_right",
        }:
            if sample_locked:
                return True, False, _sample_lock_tip(ctx.active_sample)
            has_single = ctx.selection_state in {"SINGLE_INTERNAL", "SINGLE_LEAF"}
            return True, is_trained and not busy and has_single, None

        # Evaluation & diagnostics
        if action_id == "act_evaluate_oos":
            if ctx.validation_scheme == "none":
                return True, False, tr("act_evaluate_oos_unvalidated_tip")
            return True, is_trained and (ctx.has_oos or ctx.has_cv) and not busy, None
        if action_id == "act_view_cv":
            return True, is_trained and ctx.has_cv and not busy, None
        if action_id == "act_univariate":
            return True, is_loaded and not busy, None

        # Progressive disclosure validation actions (CB-S2-05 / DEC-12)
        if action_id in {"act_load_oot", "act_batch_scoring", "act_champion_challenger"}:
            return True, is_trained and not busy, _bimodal_disclosure_tip(action_id, mode)

        # Strict IFRS 9 / ECL gate (CB-S2-04 / DEC-12 / T6-01)
        if action_id == "act_ecl":
            if mode == "BANKING":
                if ctx.target_type == "multiclass":
                    return True, False, tr("ecl_disabled_custom_tooltip")
                return True, is_trained and not busy, None
            if mode == "RESEARCH":
                return False, False, tr("ecl_disabled_custom_tooltip")
            # CUSTOM: visible-disabled with mandatory regulatory tooltip
            return True, False, tr("ecl_disabled_custom_tooltip")

        # Reconciled Audit Trail visibility (DEC-31 / CB-S2-08)
        if action_id == "act_view_audit_trail":
            if mode == "RESEARCH":
                if ctx.manual_overrides_count <= 0:
                    return False, False, None
                return True, is_trained and not busy, None
            # Always visible in BANKING (even with 0 overrides) and CUSTOM
            return True, is_trained and not busy, None

        # View sample switcher & canvas controls
        if action_id == "act_sample_train":
            return True, is_trained, None
        if action_id == "act_sample_test":
            return True, is_trained and ctx.has_oos, None
        if action_id == "act_sample_oot":
            return True, ctx.flow_state == "OOT_READY" or ctx.has_oot, None
        if action_id in {"act_node_table", "act_node_chart", "act_node_both"}:
            return True, is_trained and not busy, None
        if action_id in {
            "act_orient_td",
            "act_orient_lr",
            "act_orient_rl",
            "act_zoom_in",
            "act_zoom_out",
            "act_zoom_fit",
            "act_zoom_100",
            "act_format_active",
        }:
            return True, is_trained, None

        # Multi-tree Window actions
        if action_id == "act_close_univariate_trees":
            return True, ctx.univariate_tree_count >= 1 and not busy, None
        if action_id in {
            "act_window_close_tab",
            "act_close_all_trees",
        }:
            return True, n_trees >= 1 and not busy, None
        if action_id in {
            "act_window_close_others",
            "act_window_next_tab",
            "act_window_prev_tab",
        }:
            return True, n_trees >= 2 and not busy, None

        return True, not busy, None


def _sample_lock_tip(active_sample: str) -> str:
    """Return read-only sample lock tooltip text."""
    return tr("sample_lock_banner").format(sample=active_sample)


def _bimodal_disclosure_tip(action_id: str, mode: str) -> str | None:
    """Return mode-specific progressive disclosure tooltip for validation tools."""
    concept_map = {
        "act_load_oot": "act_oot",
        "act_batch_scoring": "act_batch",
        "act_champion_challenger": "act_cc",
    }
    base = tr_term(concept_map[action_id], mode)
    if mode == "RESEARCH":
        return f"{base} — {tr('gov_pill_research')} ({tr('gov_non_prudential')})"
    if mode == "CUSTOM":
        return f"{base} — {tr('gov_pill_custom')}"
    return base


class ActionRegistry(QObject):
    """Typed registry of QActions with fail-fast shortcut and orphan audits."""

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        theme: str | None = None,
        mode: str = "BANKING",
    ) -> None:
        super().__init__(parent)
        resolved_theme = _DEFAULT_THEME if theme is None else theme
        if resolved_theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {resolved_theme!r} (available: {available_themes()})"
            )
        self._theme: str = resolved_theme
        self._mode: str = self._normalize_mode(mode)
        self._actions: dict[str, QAction] = {}
        self._specs: dict[str, ActionSpec] = {}
        self._shortcuts: dict[Qt.ShortcutContext, dict[str, str]] = {}
        self._connected_ids: set[str] = set()
        self._last_context: ActionContext | None = None
        self._last_tree_count: int | None = None

    @staticmethod
    def _normalize_mode(mode: str) -> str:
        norm = str(mode).strip().upper()
        if norm not in VALID_GOVERNANCE_MODES:
            raise ValueError(
                f"Unsupported governance mode: {mode!r} "
                f"(valid: {sorted(VALID_GOVERNANCE_MODES)})"
            )
        return norm

    @property
    def current_theme(self) -> str:
        """Return the active theme name used for icon rendering."""
        return self._theme

    @property
    def current_mode(self) -> str:
        """Return the active governance mode used for terminology resolution."""
        return self._mode

    @property
    def action_ids(self) -> tuple[str, ...]:
        """Return all registered action identifiers in insertion order."""
        return tuple(self._actions.keys())

    def get(self, action_id: str) -> QAction:
        """Return registered QAction for ``action_id``; fail-fast on missing."""
        if action_id not in self._actions:
            raise KeyError(f"Unknown action_id: {action_id!r}")
        return self._actions[action_id]

    def __getitem__(self, action_id: str) -> QAction:
        return self.get(action_id)

    def __contains__(self, action_id: object) -> bool:
        return action_id in self._actions

    def _normalize_shortcuts(
        self, shortcut: str | Sequence[str] | None
    ) -> tuple[QKeySequence, ...]:
        if shortcut is None:
            return ()
        raw_items: Sequence[str] = (
            (shortcut,) if isinstance(shortcut, str) else tuple(shortcut)
        )
        sequences: list[QKeySequence] = []
        for item in raw_items:
            seq = QKeySequence(item)
            portable = seq.toString(QKeySequence.SequenceFormat.PortableText)
            if not portable:
                raise ValueError(f"Invalid empty QKeySequence: {item!r}")
            sequences.append(seq)
        return tuple(sequences)

    def _validate_shortcuts(
        self,
        action_id: str,
        sequences: tuple[QKeySequence, ...],
        context: Qt.ShortcutContext,
    ) -> list[str]:
        """Enforce shortcut uniqueness per ShortcutContext and Ctrl+S exclusivity."""
        portables: list[str] = []
        app_ctx = Qt.ShortcutContext.ApplicationShortcut
        app_map = self._shortcuts.get(app_ctx, {})
        ctx_map = self._shortcuts.get(context, {})

        for seq in sequences:
            portable = seq.toString(QKeySequence.SequenceFormat.PortableText)
            if (
                portable == _SAVE_SHORTCUT_PORTABLE
                and action_id != _SAVE_PROJECT_ACTION_ID
            ):
                raise ValueError(
                    f"Shortcut {portable!r} is reserved exclusively for "
                    f"{_SAVE_PROJECT_ACTION_ID!r} (REM-01), cannot assign to {action_id!r}"
                )
            if portable in portables:
                raise ValueError(
                    f"Duplicate shortcut {portable!r} within action {action_id!r}"
                )
            if portable in ctx_map:
                owner = ctx_map[portable]
                raise ValueError(
                    f"Shortcut collision for {portable!r} in context {context.name}: "
                    f"already assigned to {owner!r}, cannot assign to {action_id!r}"
                )
            if portable in app_map:
                owner = app_map[portable]
                raise ValueError(
                    f"Shortcut collision for {portable!r} with ApplicationShortcut "
                    f"owner {owner!r}, cannot assign to {action_id!r}"
                )
            if context == app_ctx:
                for other_ctx, other_map in self._shortcuts.items():
                    if portable in other_map:
                        owner = other_map[portable]
                        raise ValueError(
                            f"ApplicationShortcut {portable!r} for {action_id!r} "
                            f"collides with {owner!r} in {other_ctx.name}"
                        )
            portables.append(portable)
        return portables

    def register(
        self,
        spec: ActionSpec,
        *,
        slot: Callable[..., object] | None = None,
        group: QActionGroup | None = None,
    ) -> QAction:
        """Register a typed QAction with fail-fast shortcut collision checks."""
        if not spec.action_id or not spec.action_id.strip():
            raise ValueError("action_id must be a non-empty string")
        if spec.action_id in self._actions:
            raise ValueError(f"Duplicate action_id: {spec.action_id!r}")

        sequences = self._normalize_shortcuts(spec.shortcut)
        portables = self._validate_shortcuts(
            spec.action_id, sequences, spec.shortcut_context
        )

        action = QAction(self.parent())
        action.setObjectName(spec.action_id)
        action.setCheckable(spec.checkable)
        action.setShortcutContext(spec.shortcut_context)
        if len(sequences) == 1:
            action.setShortcut(sequences[0])
        elif len(sequences) > 1:
            action.setShortcuts(list(sequences))

        if group is not None:
            group.addAction(action)

        self._actions[spec.action_id] = action
        self._specs[spec.action_id] = spec
        ctx_bucket = self._shortcuts.setdefault(spec.shortcut_context, {})
        for portable in portables:
            ctx_bucket[portable] = spec.action_id

        self._apply_text_and_tooltip(spec.action_id)
        self._apply_icon(spec.action_id)

        if slot is not None:
            self.connect(spec.action_id, slot)

        return action

    def connect(self, action_id: str, slot: Callable[..., object]) -> QAction:
        """Connect ``slot`` to the registered action's triggered signal."""
        action = self.get(action_id)
        action.triggered.connect(slot)
        self._connected_ids.add(action_id)
        return action

    def mark_group_connected(self, group: QActionGroup) -> None:
        """Mark all registered actions belonging to a connected QActionGroup."""
        for action in group.actions():
            aid = action.objectName()
            if aid in self._actions:
                self._connected_ids.add(aid)

    def _resolve_label(self, spec: ActionSpec) -> str:
        if spec.term_concept is not None:
            return tr_term(spec.term_concept, self._mode)
        if spec.text_key is not None:
            return tr(spec.text_key)
        return spec.fallback_text or spec.action_id

    def _resolve_tooltip(self, spec: ActionSpec, label: str) -> str:
        if spec.tooltip_key is not None:
            return tr(spec.tooltip_key)
        if spec.fallback_tooltip:
            return spec.fallback_tooltip
        seq = self._actions[spec.action_id].shortcut().toString(
            QKeySequence.SequenceFormat.NativeText
        )
        clean_label = label.replace("&&", "&")
        return f"{clean_label} ({seq})" if seq else clean_label

    def _apply_text_and_tooltip(self, action_id: str) -> None:
        spec = self._specs[action_id]
        action = self._actions[action_id]
        raw_label = self._resolve_label(spec)
        action.setText(raw_label.replace("&", "&&"))
        tip = self._resolve_tooltip(spec, raw_label)
        action.setToolTip(tip)
        action.setStatusTip(tip)

    def _apply_icon(self, action_id: str) -> None:
        spec = self._specs[action_id]
        if spec.icon_name is None:
            return
        icon = load_icon(
            spec.icon_name,
            theme=self._theme,
            color_token=spec.icon_token,
        )
        self._actions[action_id].setIcon(icon)

    def retheme(self, theme: str) -> None:
        """Recolor all registered SVG icons for ``theme``."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        for action_id in self._actions:
            self._apply_icon(action_id)

    def retranslate(self, mode: str | None = None) -> None:
        """Refresh all action labels and tooltips for current language and mode."""
        if mode is not None:
            self._mode = self._normalize_mode(mode)
        for action_id in self._actions:
            self._apply_text_and_tooltip(action_id)
        if self._last_context is not None:
            self.refresh(self._last_context, tree_count=self._last_tree_count)

    def refresh(
        self,
        ctx: ActionContext,
        *,
        tree_count: int | None = None,
    ) -> None:
        """Apply declarative ActionPolicy to every registered action (REM-15)."""
        self._mode = self._normalize_mode(ctx.governance_mode)
        self._last_context = ctx
        self._last_tree_count = tree_count

        for action_id, action in self._actions.items():
            spec = self._specs[action_id]
            # Refresh mode-dependent labels (CB-S2-05, DEC-31)
            raw_label = self._resolve_label(spec)
            if spec.term_concept is not None:
                action.setText(raw_label.replace("&", "&&"))

            visible, enabled, tip_override = ActionPolicy.evaluate(
                action_id,
                ctx,
                tree_count=tree_count,
            )
            action.setVisible(visible)
            action.setEnabled(enabled)
            if tip_override is not None:
                action.setToolTip(tip_override)
                action.setStatusTip(tip_override)
            else:
                default_tip = self._resolve_tooltip(spec, raw_label)
                action.setToolTip(default_tip)
                action.setStatusTip(default_tip)

        # Synchronize sample radio checkmarks if registered
        sample_map = {
            "Training": "act_sample_train",
            "Testing": "act_sample_test",
            "OOT": "act_sample_oot",
        }
        target_sample_id = sample_map.get(ctx.active_sample)
        if target_sample_id and target_sample_id in self._actions:
            act = self._actions[target_sample_id]
            if act.isCheckable() and not act.isChecked():
                act.setChecked(True)

    def _has_receiver(self, action_id: str, action: QAction) -> bool:
        if action_id in self._connected_ids:
            return True
        if action.menu() is not None:
            return True
        if action.receivers(SIGNAL("triggered(bool)")) > 0:
            return True
        if action.receivers(SIGNAL("toggled(bool)")) > 0:
            return True
        group = action.actionGroup()
        if action.isCheckable() and group is not None:
            if group.receivers(SIGNAL("triggered(QAction*)")) > 0:
                return True
        return False

    def audit(self) -> list[str]:
        """Verify zero orphan actions and valid toolbar icons/tooltips (REM-13)."""
        issues: list[str] = []
        for action_id, action in self._actions.items():
            if not self._has_receiver(action_id, action):
                issues.append(f"Orphan action with no receiver: {action_id}")
            spec = self._specs[action_id]
            if spec.in_toolbar:
                if action.icon().isNull():
                    issues.append(f"Toolbar action missing icon: {action_id}")
                if not action.toolTip().strip():
                    issues.append(f"Toolbar action missing tooltip: {action_id}")
        return issues

    def validate_all_connected(self) -> list[str]:
        """Alias for ``audit()`` verifying every registered action has a receiver."""
        return self.audit()


STANDARD_SHELL_SPECS: tuple[ActionSpec, ...] = (
    # File lifecycle
    ActionSpec("act_new_project", text_key="menu_file_new_project", icon_name="new-project", shortcut="Ctrl+Shift+N"),
    ActionSpec("act_open_project", text_key="menu_file_open_project", icon_name="open-project", shortcut="Ctrl+Shift+O"),
    ActionSpec("act_save_project", text_key="menu_file_save_project", icon_name="save-project", shortcut="Ctrl+S", in_toolbar=True),
    ActionSpec("act_save_project_as", text_key="menu_file_save_project_as", icon_name="save-project", shortcut="Ctrl+Shift+S"),
    ActionSpec("act_open_dataset", text_key="menu_file_open", icon_name="open-dataset", shortcut="Ctrl+O", in_toolbar=True),
    ActionSpec("act_new_tree", text_key="menu_file_new_tree", icon_name="new-model", shortcut="Ctrl+N", in_toolbar=True),
    ActionSpec("act_revert_project", text_key="menu_file_revert_project"),
    ActionSpec("act_close_project", text_key="menu_file_close_project"),
    ActionSpec("act_exit", text_key="menu_file_exit", shortcut="Ctrl+Q", shortcut_context=Qt.ShortcutContext.ApplicationShortcut),
    # 7 Export destinations (6 active + Model XML/JSON via EXT-05)
    ActionSpec("act_export_model", text_key="menu_export_model", icon_name="export"),
    ActionSpec("act_export_tree_html", text_key="menu_export_tree_html", icon_name="export"),
    ActionSpec("act_export_gains", text_key="menu_export_gains", icon_name="export"),
    ActionSpec("act_export_chart", text_key="menu_export_chart", icon_name="export"),
    ActionSpec("act_export_risk", text_key="menu_export_risk", icon_name="export"),
    ActionSpec("act_export_rules", text_key="menu_export_rules", icon_name="export"),
    ActionSpec("act_export_summary", text_key="menu_export_summary", icon_name="export"),
    # Edit
    ActionSpec("act_undo", text_key="menu_edit_undo", icon_name="undo", shortcut="Ctrl+Z"),
    ActionSpec("act_redo", text_key="menu_edit_redo", icon_name="redo", shortcut="Ctrl+Y"),
    ActionSpec("act_copy", text_key="menu_edit_copy", icon_name="copy-tsv", shortcut="Ctrl+C", shortcut_context=Qt.ShortcutContext.WidgetWithChildrenShortcut),
    ActionSpec("act_copy_tree_image", text_key="menu_edit_copy_tree_image", shortcut="Ctrl+Shift+C"),
    ActionSpec("act_find_node", text_key="menu_edit_find_node", icon_name="find-node", shortcut="Ctrl+F", in_toolbar=True),
    ActionSpec("act_select_terminal_all", text_key="menu_edit_select_terminal_all", icon_name="select-terminals", shortcut="Ctrl+Shift+T", in_toolbar=True),
    ActionSpec("act_select_terminal_rule", text_key="menu_edit_select_terminal_rule", shortcut="Ctrl+Shift+R"),
    ActionSpec("act_clear_selection", text_key="menu_edit_clear_selection", shortcut="Esc", shortcut_context=Qt.ShortcutContext.WidgetWithChildrenShortcut),
    # View: Node Display, Sample, Orientation, Zoom, Panels, Theme, Language
    ActionSpec("act_node_table", text_key="act_node_table", icon_name="node-table", checkable=True, in_toolbar=True),
    ActionSpec("act_node_chart", text_key="act_node_chart", icon_name="node-chart", checkable=True, in_toolbar=True),
    ActionSpec("act_node_both", text_key="act_node_both", icon_name="node-both", checkable=True, in_toolbar=True),
    ActionSpec("act_sample_train", text_key="menu_view_sample_train", checkable=True),
    ActionSpec("act_sample_test", text_key="menu_view_sample_test", checkable=True),
    ActionSpec("act_sample_oot", text_key="menu_view_sample_oot", checkable=True),
    ActionSpec("act_orient_td", text_key="menu_view_orient_td", icon_name="orient-td", checkable=True, in_toolbar=True),
    ActionSpec("act_orient_lr", text_key="menu_view_orient_lr", icon_name="orient-lr", checkable=True, in_toolbar=True),
    ActionSpec("act_orient_rl", text_key="menu_view_orient_rl", icon_name="orient-rl", checkable=True, in_toolbar=True),
    ActionSpec("act_zoom_in", text_key="tree_zoom_in", icon_name="zoom-in", shortcut=("Ctrl++", "Ctrl+="), in_toolbar=True),
    ActionSpec("act_zoom_out", text_key="tree_zoom_out", icon_name="zoom-out", shortcut="Ctrl+-", in_toolbar=True),
    ActionSpec("act_zoom_fit", text_key="tree_zoom_fit", icon_name="zoom-fit", shortcut="Ctrl+0", in_toolbar=True),
    ActionSpec("act_zoom_100", text_key="menu_view_zoom_100", shortcut="Ctrl+1"),
    ActionSpec("act_toggle_dock_project", text_key="menu_view_panel_project_map", icon_name="dock-left", shortcut="F7", checkable=True, in_toolbar=True),
    ActionSpec("act_toggle_dock_hud", text_key="menu_view_panel_hud", icon_name="dock-right", shortcut="F8", checkable=True, in_toolbar=True),
    ActionSpec("act_reset_layout", text_key="menu_view_reset_layout"),
    ActionSpec("act_format_active", text_key="menu_view_format_active"),
    ActionSpec("act_theme_light", text_key="menu_view_theme_light", checkable=True),
    ActionSpec("act_theme_dark", text_key="menu_view_theme_dark", checkable=True),
    ActionSpec("act_lang_en", text_key="menu_view_language_en", checkable=True),
    ActionSpec("act_lang_es", text_key="menu_view_language_es", checkable=True),
    # Tree
    ActionSpec("act_define_variable", text_key="menu_tree_define_variable", icon_name="define-variable", shortcut="Ctrl+Shift+V"),
    ActionSpec("act_advanced_options", text_key="menu_tree_advanced_options", icon_name="define-split", shortcut="Ctrl+Shift+A"),
    ActionSpec("act_train_grow", text_key="menu_model_train", icon_name="train", shortcut="F5", in_toolbar=True),
    ActionSpec("act_univariate", text_key="menu_analysis_univariate", icon_name="evaluate-oos"),
    ActionSpec("act_evaluate_oos", text_key="menu_model_evaluate_oos", icon_name="evaluate-oos", shortcut="Ctrl+Shift+E", in_toolbar=True),
    ActionSpec("act_view_cv", text_key="menu_model_view_cv"),
    ActionSpec("act_prune_tree", text_key="menu_model_prune", icon_name="prune", shortcut="Ctrl+Shift+P", in_toolbar=True),
    ActionSpec("act_grow_and_prune", text_key="menu_model_grow_and_prune", icon_name="prune"),
    # Validation & MRM / Analysis (dynamic CB-S2-06)
    ActionSpec("act_load_oot", term_concept="act_oot", icon_name="load-oot"),
    ActionSpec("act_batch_scoring", term_concept="act_batch"),
    ActionSpec("act_champion_challenger", term_concept="act_cc"),
    ActionSpec("act_ecl", text_key="menu_analysis_ecl", icon_name="gov-banking"),
    ActionSpec("act_view_audit_trail", term_concept="act_audit_trail", icon_name="audit-shield", shortcut="Ctrl+Shift+M"),
    # Window
    ActionSpec("act_window_close_tab", text_key="menu_window_close_active", shortcut="Ctrl+W"),
    ActionSpec("act_window_close_others", text_key="menu_window_close_others"),
    ActionSpec("act_close_univariate_trees", text_key="menu_window_close_univariate"),
    ActionSpec("act_close_all_trees", text_key="menu_window_close_all"),
    ActionSpec("act_window_next_tab", text_key="menu_window_next_tree", shortcut="Ctrl+Tab"),
    ActionSpec("act_window_prev_tab", text_key="menu_window_prev_tree", shortcut="Ctrl+Shift+Tab"),
    # Help
    ActionSpec("act_user_manual", text_key="menu_help_user_manual", shortcut="Shift+F1"),
    ActionSpec("act_shortcuts_help", text_key="menu_help_shortcuts", shortcut="F1"),
    ActionSpec("act_governance_guide", text_key="menu_help_governance_guide"),
    ActionSpec("act_node_colors_guide", text_key="menu_help_node_colors_guide"),
    ActionSpec("act_academic_refs", text_key="menu_help_academic_refs"),
    ActionSpec("act_about", text_key="menu_help_about"),
    # Analytical sub-views Alt+1..5 & F6 region focus cycling
    ActionSpec("act_subtab_1", text_key="tab_tree", shortcut="Alt+1"),
    ActionSpec("act_subtab_2", text_key="tab_summary", shortcut="Alt+2"),
    ActionSpec("act_subtab_3", text_key="tab_gains_risks", shortcut="Alt+3"),
    ActionSpec("act_subtab_4", text_key="tab_rules", shortcut="Alt+4"),
    ActionSpec("act_subtab_5", text_key="tab_data_viewer", shortcut="Alt+5"),
    ActionSpec("act_cycle_focus", text_key="menu_cycle_focus", shortcut="F6"),
)

INTERACTIVE_EDIT_SPECS: tuple[ActionSpec, ...] = (
    ActionSpec("act_grow_tree_one_level", text_key="menu_tree_grow_one_level"),
    ActionSpec("act_remove_tree_one_level", text_key="menu_tree_remove_one_level"),
    ActionSpec("act_grow_branch", text_key="menu_tree_grow_branch"),
    ActionSpec("act_remove_branch", text_key="menu_tree_remove_branch", icon_name="prune"),
    ActionSpec("act_select_predictor", text_key="menu_tree_select_predictor"),
    ActionSpec("act_select_surrogate", text_key="menu_tree_select_surrogate"),
    ActionSpec("act_define_split", text_key="menu_tree_define_split"),
    ActionSpec("act_move_node_left", text_key="menu_tree_move_left", icon_name="move-one-left"),
    ActionSpec("act_move_node_right", text_key="menu_tree_move_right", icon_name="move-one-right"),
)
