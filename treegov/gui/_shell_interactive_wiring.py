"""Layer L3 interactive tree editing wiring and isomorphic QUndoStack (DEC-77).

Architectural contract (docs/9.0 section 6.5.5):
- Pure Layer L3 helper: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero production asserts.
- Keeps ``workbench_shell.py <= 550``, ``_shell_workspace.py <= 500``, and
  ``_shell_menus.py <= 545`` untouched (net +0 lines).
- Provides dialog launchers, ``run_quick_structural_edit`` (tri-state MRM:
  zero popup in RESEARCH, single ``QuickJustificationDialog`` in BANKING/CUSTOM),
  ``_StructuralEditCommand`` (1:1 isomorphic with Session undo/redo),
  ``install_interactive_editing(shell)``, and ``refresh_after_edit(shell, tree_id)``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from PySide6.QtGui import QAction, QUndoCommand
from PySide6.QtWidgets import QApplication, QDialog

from treegov.gui.action_registry import INTERACTIVE_EDIT_SPECS
from treegov.gui.define_split_dialog import DefineSplitDialog
from treegov.gui.i18n import tr
from treegov.gui.help_dialogs import show_info_message
from treegov.gui.manual_override_dialog import ManualOverrideDialog
from treegov.gui.mrm_justification_strip import QuickJustificationDialog
from treegov.gui.select_predictor_dialog import SelectPredictorDialog
from treegov.gui.select_surrogate_dialog import SelectSurrogateDialog
from treegov.gui.view_models import NodeEditCapabilitiesDTO

__all__ = [
    "_StructuralEditCommand", "_localize_grow_failure",
    "handle_node_edit_request", "install_interactive_editing",
    "open_define_split_dialog", "open_select_predictor_dialog",
    "open_select_surrogate_dialog", "push_structural_edit",
    "refresh_after_edit", "run_quick_structural_edit", "sync_interactive_actions",
]

_CAP_ATTR_BY_ACTION: dict[str, str] = {
    "act_grow_branch": "can_grow_branch", "act_remove_branch": "can_remove_branch",
    "act_select_predictor": "can_select_predictor", "act_select_surrogate": "can_select_surrogate",
    "act_define_split": "can_define_split",
    "act_move_node_left": "can_move_left", "act_move_node_right": "can_move_right",
}

_GROW_REASON_KEYS: tuple[tuple[str, str], ...] = (
    ("rama_insuficiente", "iedit_grow_reason_rama_insuficiente"),
    ("sin_split", "iedit_grow_reason_sin_split"), ("no_valid_split", "iedit_grow_reason_sin_split"),
    ("min_parent", "iedit_grow_reason_min_parent"), ("min_child", "iedit_grow_reason_min_child"),
    ("max_depth", "iedit_grow_reason_max_depth"), ("profundidad_maxima", "iedit_grow_reason_max_depth"),
    ("nodo_puro", "iedit_grow_reason_pure"), ("retrain", "inspection_mode_banner"),
)


def _localize_grow_failure(raw_error: str) -> str:
    """Map raw backend grow stopping reasons to clean localized prose (DEC-80)."""
    low = str(raw_error or "").lower()
    for token, key in _GROW_REASON_KEYS:
        if token in low:
            return tr(key)
    return tr("iedit_grow_reason_generic")


class _StructuralEditCommand(QUndoCommand):
    """Single QUndoCommand mirroring Session structural edit undo/redo 1:1."""

    def __init__(
        self,
        coordinator: Any,
        tree_id: str,
        action: str,
        node_id: int | None,
        category: str,
        reason: str,
        params: Mapping[str, object] | None = None,
        *,
        on_applied: Callable[[], None] | None = None,
        label: str = "",
        already_applied: bool = False,
    ) -> None:
        super().__init__(label or f"Edit: {action}")
        self._coord, self._tid, self._action, self._node_id = coordinator, str(tree_id), str(action), node_id
        self._category, self._reason = str(category), str(reason)
        self._params = dict(params) if isinstance(params, Mapping) else None
        self._on_applied = on_applied
        self._executed = self._skip_next_redo = bool(already_applied)

    def redo(self) -> None:
        if self._skip_next_redo:
            self._skip_next_redo = False
            if callable(self._on_applied):
                self._on_applied()
            return
        try:
            if not self._executed:
                self._coord.edit_node_structure(
                    self._action,
                    self._node_id,
                    category=self._category,
                    reason=self._reason,
                    params=self._params,
                    tree_id=self._tid,
                )
                self._executed = True
            else:
                self._coord.redo_intervention(self._tid)
        except (KeyError, ValueError, RuntimeError):
            return
        if callable(self._on_applied):
            self._on_applied()

    def undo(self) -> None:
        try:
            self._coord.undo_intervention(self._tid)
        except (KeyError, ValueError, RuntimeError):
            return
        if callable(self._on_applied):
            self._on_applied()


def _selected_single_node_id(shell: Any) -> int | None:
    tc = shell._workspace.tree_canvas
    ids = tc.selection.selected_ids()
    return int(ids[0]) if len(ids) == 1 else None


def _active_mode(shell: Any, tree_id: str) -> str:
    try:
        return str(shell.coordinator.get_governance_stamp(tree_id).governance_mode)
    except (KeyError, ValueError, RuntimeError):
        return str(getattr(shell, "current_mode", "BANKING"))


def _safe_capabilities(shell: Any, node_id: int) -> NodeEditCapabilitiesDTO | None:
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    try:
        return coord.get_node_edit_capabilities(node_id, tree_id=tid)
    except (KeyError, ValueError, RuntimeError):
        return None


def refresh_after_edit(shell: Any, tree_id: str | None = None) -> None:
    """Refresh panels, HUD, open ManualOverrideDialog, and clear selection."""
    from treegov.gui._shell_wiring import refresh_all_panels

    coord = shell.coordinator
    tid = coord.active_tree_id if tree_id is None else tree_id
    if tid is None:
        return
    shell._workspace.clear_selection()
    shell._sync_from_coordinator()
    refresh_all_panels(shell, tid)
    sync_interactive_actions(shell)

    open_dlg = getattr(shell, "_open_manual_override_dialog", None)
    if isinstance(open_dlg, ManualOverrideDialog) and open_dlg._tree_id == tid:
        try:
            open_dlg.set_override_rows(coord.get_override_rows(tid))
        except (KeyError, ValueError, RuntimeError):
            setattr(shell, "_open_manual_override_dialog", None)


def _notify_edit_info(shell: Any, title: str, message: str) -> None:
    """Display localized informational feedback without blocking offscreen tests (DEC-79)."""
    shell._show_status_message(message)
    app = QApplication.instance()
    if app is not None and app.platformName() != "offscreen" and shell.isVisible():
        show_info_message(shell, title, message)


def push_structural_edit(
    shell: Any, action: str, node_id: int | None, *, category: str, reason: str,
    params: Mapping[str, object] | None = None, tree_id: str | None = None, label: str = "",
) -> bool:
    """Validate-then-commit a structural edit onto ``shell.undo_stack``."""
    coord = shell.coordinator
    tid = coord.active_tree_id if tree_id is None else tree_id
    if tid is None:
        return False
    try:
        was_pruned = bool(coord.is_pruned(tid))
    except (KeyError, ValueError, RuntimeError):
        was_pruned = False
    try:
        coord.edit_node_structure(action, node_id, category=category, reason=reason, params=params, tree_id=tid)
    except ValueError as exc:
        if action in ("grow_one_level", "grow_tree_one_level", "grow_branch"):
            _notify_edit_info(shell, tr("iedit_grow_no_split_title"), tr("iedit_grow_no_split_body").format(detail=_localize_grow_failure(str(exc))))
        else:
            shell._show_status_message(str(exc))
        return False
    except (KeyError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return False
    stack = shell._stack_for_tree(tid) if hasattr(shell, "_stack_for_tree") else shell.undo_stack
    if was_pruned:
        stack.clear(); shell._show_status_message(tr("iedit_msg_ccp_committed"))
    cmd = _StructuralEditCommand(
        coord, tid, action, node_id, category, reason, params,
        on_applied=lambda: refresh_after_edit(shell, tid),
        label=label or action, already_applied=True,
    )
    stack.push(cmd)
    return True


def run_quick_structural_edit(
    shell: Any, action: str, node_id: int | None = None, *,
    title_key: str = "menu_tree_interactive_section",
    params: Mapping[str, object] | None = None, modal: bool = True,
) -> bool:
    """Execute a dialog-less edit (zero popup in RESEARCH; modal in BANKING/CUSTOM)."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return False
    mode = _active_mode(shell, tid)
    if mode == "RESEARCH":
        category, reason = "Other", ""
    else:
        if not modal:
            return False
        summary = (
            tr("iedit_quick_node_fmt").format(action=tr(title_key), node_id=node_id)
            if node_id is not None
            else tr(title_key)
        )
        dlg = QuickJustificationDialog(
            tr(title_key), mode, action_summary=summary, theme=shell.current_theme, parent=shell
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return False
        category, reason = dlg.payload()
    return push_structural_edit(
        shell, action, node_id, category=category, reason=reason,
        params=params, tree_id=tid, label=tr(title_key),
    )


def open_select_predictor_dialog(
    shell: Any, node_id: int | None = None, *, modal: bool = True
) -> SelectPredictorDialog | None:
    """Open SelectPredictorDialog for ``node_id`` and push edit on accept."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    nid = _selected_single_node_id(shell) if node_id is None else int(node_id)
    if tid is None or nid is None:
        return None
    try:
        snap = coord.get_node_candidates(nid, tree_id=tid)
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None
    dlg = SelectPredictorDialog(
        snap, _active_mode(shell, tid), theme=shell.current_theme, parent=shell
    )
    if modal and dlg.exec() == QDialog.DialogCode.Accepted:
        pred, cat, reason = dlg.payload()
        push_structural_edit(
            shell, "select_predictor", nid, category=cat, reason=reason,
            params={"predictor": pred}, tree_id=tid, label=tr("menu_tree_select_predictor"),
        )
    return dlg


def open_select_surrogate_dialog(
    shell: Any, node_id: int | None = None, *, modal: bool = True
) -> SelectSurrogateDialog | None:
    """Open SelectSurrogateDialog when engine supports surrogates and list is non-empty."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    nid = _selected_single_node_id(shell) if node_id is None else int(node_id)
    if tid is None or nid is None:
        return None
    try:
        snap = coord.get_node_candidates(nid, tree_id=tid)
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None
    if not snap.supports_surrogates or not snap.surrogates:
        shell._show_status_message(tr("iedit_err_no_surrogate_support" if not snap.supports_surrogates else "iedit_err_no_surrogates"))
        return None
    dlg = SelectSurrogateDialog(snap, _active_mode(shell, tid), theme=shell.current_theme, parent=shell)
    if modal and dlg.exec() == QDialog.DialogCode.Accepted:
        surr_idx, cat, reason = dlg.payload()
        push_structural_edit(
            shell, "select_surrogate", nid, category=cat, reason=reason,
            params={"surrogate_index": surr_idx}, tree_id=tid, label=tr("menu_tree_select_surrogate"),
        )
    return dlg


def open_define_split_dialog(
    shell: Any, node_id: int | None = None, *, modal: bool = True
) -> DefineSplitDialog | None:
    """Open DefineSplitDialog with live preview_callback and push edit on accept."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    nid = _selected_single_node_id(shell) if node_id is None else int(node_id)
    if tid is None or nid is None:
        return None
    try:
        snap = coord.get_node_candidates(nid, tree_id=tid)
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None
    dlg = DefineSplitDialog(
        snap,
        lambda pred, spec: coord.preview_split(nid, pred, spec, tree_id=tid),
        _active_mode(shell, tid),
        theme=shell.current_theme,
        parent=shell,
    )
    if modal and dlg.exec() == QDialog.DialogCode.Accepted:
        pred, spec, cat, reason = dlg.payload()
        push_structural_edit(
            shell, "define_split", nid, category=cat, reason=reason,
            params={"predictor": pred, "split_spec": spec}, tree_id=tid, label=tr("menu_tree_define_split"),
        )
    return dlg


def handle_node_edit_request(shell: Any, action_id: str, node_id: int) -> None:
    """Dispatch a context-menu or canvas ``node_edit_requested`` signal."""
    quick_map = {
        "grow_one_level": ("grow_one_level", "ctx_grow_one_level"),
        "act_grow_tree_one_level": ("grow_one_level", "ctx_grow_one_level"),
        "grow_branch": ("grow_branch", "menu_tree_grow_branch"),
        "act_grow_branch": ("grow_branch", "menu_tree_grow_branch"),
        "remove_branch": ("remove_branch", "menu_tree_remove_branch"),
        "act_remove_branch": ("remove_branch", "menu_tree_remove_branch"),
        "move_node_left": ("move_node_left", "menu_tree_move_left"),
        "act_move_node_left": ("move_node_left", "menu_tree_move_left"),
        "move_node_right": ("move_node_right", "menu_tree_move_right"),
        "act_move_node_right": ("move_node_right", "menu_tree_move_right"),
    }
    if action_id in quick_map:
        act, key = quick_map[action_id]
        run_quick_structural_edit(shell, act, node_id, title_key=key)
    elif action_id in ("select_predictor", "act_select_predictor"):
        open_select_predictor_dialog(shell, node_id)
    elif action_id in ("select_surrogate", "act_select_surrogate"):
        open_select_surrogate_dialog(shell, node_id)
    elif action_id in ("define_split", "act_define_split"):
        open_define_split_dialog(shell, node_id)


def sync_interactive_actions(shell: Any) -> None:
    """Refine the 7 node-scoped menu actions using NodeEditCapabilitiesDTO."""
    reg = shell.action_registry
    coord = shell.coordinator
    tid = coord.active_tree_id
    ctx = coord.build_action_context(tid) if tid is not None else coord.build_action_context()
    is_trained = ctx.flow_state in {"TRAINED", "OOT_READY"}
    sample_locked = ctx.active_sample in {"Testing", "OOT"}
    nid = _selected_single_node_id(shell)

    if sample_locked or not is_trained or ctx.busy or nid is None:
        for aid in _CAP_ATTR_BY_ACTION:
            if aid in reg:
                reg[aid].setEnabled(False)
        return

    caps = _safe_capabilities(shell, nid)
    if caps is None:
        return
    reasons = dict(caps.disabled_reasons)
    for aid, attr in _CAP_ATTR_BY_ACTION.items():
        if aid not in reg:
            continue
        act = reg[aid]
        ok = bool(getattr(caps, attr, False))
        act.setEnabled(ok)
        if not ok and aid in reasons:
            tip = tr(reasons[aid])
            act.setToolTip(tip)
            act.setStatusTip(tip)


def install_interactive_editing(shell: Any) -> tuple[QAction, ...]:
    """Register the 9 interactive actions, populate Tree menu, and wire canvas."""
    reg = shell.action_registry
    slots: dict[str, Callable[..., object]] = {
        "act_grow_tree_one_level": lambda _c=False: run_quick_structural_edit(
            shell, "grow_tree_one_level", None, title_key="menu_tree_grow_one_level"
        ),
        "act_remove_tree_one_level": lambda _c=False: run_quick_structural_edit(
            shell, "remove_one_level", None, title_key="menu_tree_remove_one_level"
        ),
        "act_grow_branch": lambda _c=False: run_quick_structural_edit(
            shell, "grow_branch", _selected_single_node_id(shell), title_key="menu_tree_grow_branch"
        ),
        "act_remove_branch": lambda _c=False: run_quick_structural_edit(
            shell, "remove_branch", _selected_single_node_id(shell), title_key="menu_tree_remove_branch"
        ),
        "act_select_predictor": lambda _c=False: open_select_predictor_dialog(shell),
        "act_select_surrogate": lambda _c=False: open_select_surrogate_dialog(shell),
        "act_define_split": lambda _c=False: open_define_split_dialog(shell),
        "act_move_node_left": lambda _c=False: run_quick_structural_edit(
            shell, "move_node_left", _selected_single_node_id(shell), title_key="menu_tree_move_left"
        ),
        "act_move_node_right": lambda _c=False: run_quick_structural_edit(
            shell, "move_node_right", _selected_single_node_id(shell), title_key="menu_tree_move_right"
        ),
    }
    registered: list[QAction] = []
    for spec in INTERACTIVE_EDIT_SPECS:
        if spec.action_id not in reg:
            registered.append(reg.register(spec, slot=slots[spec.action_id]))
        else:
            registered.append(reg[spec.action_id])

    menu_tree = shell._menus._menu_tree
    actions = menu_tree.actions()
    prune_act = reg["act_prune_tree"]
    before: QAction | None = None
    if prune_act in actions:
        idx = actions.index(prune_act)
        before = actions[idx + 1] if idx + 1 < len(actions) else None

    sec_act = menu_tree.insertSection(before, tr("menu_tree_interactive_section").replace("&", "&&"))
    setattr(shell, "_interactive_section_action", sec_act)
    layout_items: tuple[str | None, ...] = (
        "act_grow_tree_one_level", "act_remove_tree_one_level", "act_grow_branch",
        "act_remove_branch", None, "act_select_predictor", "act_select_surrogate",
        "act_define_split", None, "act_move_node_left", "act_move_node_right", None,
    )
    for item in layout_items:
        if item is None:
            menu_tree.insertSeparator(before)
        else:
            menu_tree.insertAction(before, reg[item])

    menu_tree.aboutToShow.connect(
        lambda: (sec_act.setText(tr("menu_tree_interactive_section").replace("&", "&&")), sync_interactive_actions(shell))
    )
    tc = shell._workspace.tree_canvas
    tc.set_capabilities_provider(lambda nid: _safe_capabilities(shell, nid))
    tc.node_edit_requested.connect(lambda aid, nid: handle_node_edit_request(shell, aid, nid))
    tc.selection.selection_changed.connect(lambda _ids: sync_interactive_actions(shell))
    shell.coordinator.session_changed.connect(lambda _ctx: sync_interactive_actions(shell))
    return tuple(registered)
