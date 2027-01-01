"""Multi-tree WorkbenchShell (QMainWindow) orchestrator for TreeGov v2 (Layer L3).

Architectural contract (docs/8.0.b sections 3-6, docs/8.0.e section 6, BR-04):
- Lean orchestrator (<= 550 L) delegating menus/toolbar/zoomCombo to
  ``_shell_menus.ShellMenuController`` and central workspace/Empty States/StatusBar
  to ``_shell_workspace.ShellWorkspace``.
- Wires exclusively to ``SessionCoordinator`` (Layer L4), ``ActionRegistry`` (L3),
  ``ProjectExplorerWidget``, ``PropertiesHudWidget``, and Layer L0/L1 modules.
  Zero ``treegov.core`` / ``numpy`` / ``pandas`` / ``scipy`` imports, zero inline hex.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QGuiApplication, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDockWidget, QFileDialog, QFrame, QLabel,
    QMainWindow, QMenu, QMessageBox, QSizePolicy, QSplitter, QVBoxLayout, QWidget,
)

from treegov.gui._shell_menus import ShellMenuController
from treegov.gui._shell_wiring import (
    apply_wizard_spec, close_all_auxiliary_windows, export_destination, launch_model_wizard, open_advanced_options_dialog, open_define_variable_dialog, open_manual_override_dialog, open_select_terminal_rule_dialog, refresh_all_panels, show_cv_results, wire_v2_panels,
)
from treegov.gui._shell_workspace import DockTitleLabel, ShellWorkspace
from treegov.gui.action_registry import ActionRegistry
from treegov.gui.i18n import disconnect_language_bus, language_bus, set_language, tr
from treegov.gui.icons import load_brand_icon
from treegov.gui.project_explorer import ProjectExplorerWidget
from treegov.gui.properties_hud import PropertiesHudWidget
from treegov.gui.session_coordinator import SessionCoordinator
from treegov.gui.theme import apply_palette, apply_theme, available_themes
from treegov.gui.tree_map import TreeMapV2Widget
from treegov.gui.view_models import ActionContext, DataPageDTO, GainsRisksSnapshotDTO, GovernanceStamp, ProjectTreeSummaryDTO, RulesViewDTO, SampleLiteral, SummaryDTO, TreeViewSnapshot

__all__ = ["ConfirmDestructiveDialog", "WorkbenchShell"]

_DEFAULT_THEME: str = available_themes()[0]
_LAYOUT_SCHEMA_VERSION: int = 7
_SETTINGS_ORG: str = "TreeGov"
_SETTINGS_APP: str = "TreeGovV2"


class _RenameTreeCommand(QUndoCommand):
    """Reversible QUndoCommand for ProjectExplorer inline tree renames."""

    def __init__(self, coordinator: SessionCoordinator, tree_id: str, old_name: str, new_name: str, on_applied: object) -> None:
        super().__init__(f"Rename tree {old_name!r} -> {new_name!r}")
        self._coord, self._tid, self._old, self._new, self._cb = coordinator, tree_id, old_name, new_name, on_applied
    def redo(self) -> None:
        self._coord.rename_tree(self._tid, self._new)
        if callable(self._cb): self._cb()
    def undo(self) -> None:
        self._coord.rename_tree(self._tid, self._old)
        if callable(self._cb): self._cb()


class ConfirmDestructiveDialog(QMessageBox):
    """Themed confirmation dialog with Cancel fixed as default button (REM-06)."""

    def __init__(self, title: str, body: str, parent: QWidget | None = None, *, confirm_label: str | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("confirmDestructiveDialog")
        self.setIcon(QMessageBox.Icon.Warning)
        self.setWindowTitle(title)
        self.setText(body)
        self.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        if (ok_btn := self.button(QMessageBox.StandardButton.Ok)) is not None: ok_btn.setText(confirm_label or tr("dlg_btn_continue"))
        if (cancel_btn := self.button(QMessageBox.StandardButton.Cancel)) is not None: cancel_btn.setText(tr("dlg_btn_cancel"))
        self.setDefaultButton(QMessageBox.StandardButton.Cancel)
        self.setEscapeButton(QMessageBox.StandardButton.Cancel)

    @classmethod
    def confirm(cls, parent: QWidget | None, title: str, body: str, *, confirm_label: str | None = None) -> bool:
        return cls(title, body, parent=parent, confirm_label=confirm_label).exec() == int(QMessageBox.StandardButton.Ok)


class WorkbenchShell(QMainWindow):
    """TreeGov v2 multi-tree workbench shell (4 regions + 5-slot StatusBar)."""

    def __init__(
        self, coordinator: SessionCoordinator | None = None, *,
        logger: logging.Logger | None = None, settings: QSettings | None = None,
        theme: str | None = None, parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        resolved_theme = _DEFAULT_THEME if theme is None else theme
        if resolved_theme not in available_themes():
            raise ValueError(f"Unknown theme: {resolved_theme!r} (available: {available_themes()})")
        self._logger = logger or logging.getLogger("treegov.gui.v2")
        self._settings = settings or QSettings(_SETTINGS_ORG, _SETTINGS_APP)
        self._coordinator = coordinator if coordinator is not None else SessionCoordinator(self)
        self._theme, self._mode, self._active_sample = resolved_theme, "BANKING", "Training"
        self._bus_connected = self._syncing_hud = self._governance_active = False
        self._hud_user_override: bool | None = None
        self._last_stamp: GovernanceStamp | None = None
        self._last_ctx: ActionContext | None = None
        self._active_wizard: object | None = None

        self._undo_stacks: dict[str, QUndoStack] = {}; self._fallback_undo_stack = QUndoStack(self)
        self._fallback_undo_stack.canUndoChanged.connect(lambda _f: self._sync_from_coordinator()); self._fallback_undo_stack.canRedoChanged.connect(lambda _f: self._sync_from_coordinator())
        self._registry = ActionRegistry(self, theme=self._theme, mode=self._mode)

        self.setObjectName("workbenchShell"); self.resize(1366, 768); self.setMinimumSize(1024, 640)

        self._menus = ShellMenuController(self, self._registry, initial_theme=self._theme, initial_mode=self._mode)
        self._workspace = ShellWorkspace(
            self, initial_mode=self._mode, initial_theme=self._theme,
            tree_toolbar=self._menus.tree_toolbar,
            on_governance_guide=self._menus.show_governance_guide,
            on_tree_selected=self._select_tree,
            on_tree_close_requested=self._on_explorer_tree_delete,
            on_node_selected=lambda node: self._properties_hud.set_node(node),
            on_cancel_task=self._coordinator.cancel_task,
        )
        self._build_docks()
        wire_v2_panels(self)
        self._wire_coordinator()
        self.retheme(self._theme)
        self.retranslate_ui()
        self._restore_layout_settings()
        self._sync_from_coordinator()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def coordinator(self) -> SessionCoordinator: return self._coordinator
    @property
    def action_registry(self) -> ActionRegistry: return self._registry
    @property
    def project_explorer(self) -> ProjectExplorerWidget: return self._project_explorer
    @property
    def properties_hud(self) -> PropertiesHudWidget: return self._properties_hud
    @property
    def tree_map(self) -> TreeMapV2Widget: return self._tree_map
    @property
    def workspace(self) -> ShellWorkspace: return self._workspace
    def _stack_for_tree(self, tree_id: str | None) -> QUndoStack:
        if tree_id is None: return self._fallback_undo_stack
        if (st := self._undo_stacks.get(tree_id)) is None:
            st = QUndoStack(self); st.canUndoChanged.connect(lambda _f: self._sync_from_coordinator()); st.canRedoChanged.connect(lambda _f: self._sync_from_coordinator()); self._undo_stacks[tree_id] = st
        return st
    def _clear_all_undo_stacks(self) -> None:
        for st in (*self._undo_stacks.values(), self._fallback_undo_stack):
            st.blockSignals(True); st.clear(); st.blockSignals(False)
        self._undo_stacks.clear()
    @property
    def _undo_stack(self) -> QUndoStack: return self._stack_for_tree(self._coordinator.active_tree_id)
    @property
    def undo_stack(self) -> QUndoStack: return self._undo_stack
    @property
    def current_theme(self) -> str: return self._theme
    @property
    def current_mode(self) -> str: return self._mode
    @property
    def zoom_pct(self) -> int: return self._menus.zoom_pct
    @property
    def zoom_combo(self) -> QComboBox: return self._menus.zoom_combo
    @property
    def active_subtab_index(self) -> int: return self._workspace.analysis_subtabs.currentIndex()
    @property
    def top_level_menus(self) -> tuple[QMenu, ...]: return self._menus.top_level_menus
    @property
    def toolbar_gov_pill_action(self) -> QAction: return self._menus.toolbar_gov_pill_action

    def focus_regions(self) -> tuple[QWidget, ...]:
        return (self._project_explorer.tree_view, self._workspace.analysis_subtabs, self._properties_hud, self.menuBar())

    def _make_dock_title(self, dock: QDockWidget) -> QLabel:
        lbl = DockTitleLabel(dock); lbl.setObjectName("dockHeaderTitle"); lbl.setTextFormat(Qt.TextFormat.PlainText)
        lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed); lbl.setMinimumWidth(0); dock.setTitleBarWidget(lbl); return lbl

    def _build_docks(self) -> None:
        areas = Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        feats = QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetClosable
        self._dock_left = QDockWidget(self); self._dock_left.setObjectName("dockProjectMap")
        self._dock_left.setAllowedAreas(areas); self._dock_left.setFeatures(feats); self._dock_left.setMinimumWidth(140)
        self._dock_left_title = self._make_dock_title(self._dock_left)
        left_splitter = QSplitter(Qt.Orientation.Vertical, self._dock_left)
        left_splitter.setObjectName("leftDockSplitter")

        exp = ProjectExplorerWidget(theme=self._theme, parent=left_splitter)
        exp.tree_selected.connect(self._select_tree); exp.tree_rename_requested.connect(self._on_explorer_tree_rename)
        exp.tree_duplicate_requested.connect(self._on_explorer_tree_duplicate); exp.tree_delete_requested.connect(self._on_explorer_tree_delete)
        exp.new_tree_requested.connect(self._on_new_tree); exp.validation_error.connect(self._show_status_message)
        self._project_explorer = exp; left_splitter.addWidget(exp)

        self._treemap_container = QFrame(left_splitter); self._treemap_container.setObjectName("treeMapContainer"); self._treemap_container.setFrameShape(QFrame.Shape.NoFrame)
        tm_lay = QVBoxLayout(self._treemap_container); tm_lay.setContentsMargins(0, 0, 0, 0); tm_lay.setSpacing(0)
        self._lbl_treemap_title = QLabel(); self._lbl_treemap_title.setObjectName("panelTitle")
        self._tree_map = TreeMapV2Widget(theme=self._theme, parent=self._treemap_container)
        tm_lay.addWidget(self._lbl_treemap_title); tm_lay.addWidget(self._tree_map, 1)
        left_splitter.addWidget(self._treemap_container); left_splitter.setSizes([280, 220])
        self._dock_left.setWidget(left_splitter); self._dock_left.visibilityChanged.connect(self._sync_dock_toggles)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self._dock_left)

        self._dock_right = QDockWidget(self); self._dock_right.setObjectName("dockPropertiesHud")
        self._dock_right.setAllowedAreas(areas); self._dock_right.setFeatures(feats); self._dock_right.setMinimumWidth(180)
        self._dock_right_title = self._make_dock_title(self._dock_right)
        self._properties_hud = PropertiesHudWidget(theme=self._theme, parent=self._dock_right)
        self._properties_hud.audit_trail_requested.connect(lambda: open_manual_override_dialog(self))
        self._dock_right.setWidget(self._properties_hud); self._dock_right.visibilityChanged.connect(self._on_right_dock_visibility_changed)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._dock_right)
        self.resizeDocks([self._dock_left, self._dock_right], [210, 250], Qt.Orientation.Horizontal)
        self._registry["act_toggle_dock_project"].setChecked(True); self._registry["act_toggle_dock_hud"].setChecked(False)

    def _wire_coordinator(self) -> None:
        c, ws = self._coordinator, self._workspace
        c.session_changed.connect(lambda _ctx: self._sync_from_coordinator())
        c.active_tree_changed.connect(ws.select_active_tree_tab)
        c.tree_snapshot_ready.connect(self._on_tree_snapshot_ready)
        c.data_page_ready.connect(lambda p: ws.render_data_page(p) if isinstance(p, DataPageDTO) else None)
        c.gains_risks_ready.connect(lambda d: ws.render_gains_risks(d) if isinstance(d, GainsRisksSnapshotDTO) else None)
        c.summary_ready.connect(lambda d: ws.render_summary(d) if isinstance(d, SummaryDTO) else None)
        c.rules_ready.connect(lambda d: ws.render_rules(d) if isinstance(d, RulesViewDTO) else None)
        c.task_started.connect(ws.on_task_started)
        c.task_progress.connect(ws.on_task_progress)
        c.task_finished.connect(ws.on_task_finished)
        c.error_occurred.connect(self._on_coordinator_error)

    def _sync_governance_chrome(self, ctx: ActionContext) -> None:
        has_gov = self._governance_active or ctx.flow_state in {"TRAINED", "OOT_READY"}
        self._menus.set_governance_pill_visible(has_gov)
        self._workspace.set_governance_pill_visible(has_gov)
        self._properties_hud.set_governance_active(has_gov)
        self._registry["act_toggle_dock_hud"].setEnabled(has_gov)
        if not has_gov: self._hud_user_override = None
        self._set_hud_dock_visible(has_gov and (True if self._hud_user_override is None else self._hud_user_override))

    def _set_hud_dock_visible(self, visible: bool) -> None:
        self._syncing_hud = True
        try:
            if visible and self._hud_user_override is None:
                self._dock_right.setFloating(False)
                self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._dock_right)
            self._dock_right.setVisible(visible)
        finally:
            self._syncing_hud = False
        self._sync_dock_toggles(visible)

    def set_governance_mode(self, mode: str, *, stamp: GovernanceStamp | None = None) -> None:
        if mode not in {"BANKING", "RESEARCH", "CUSTOM"}: raise ValueError(f"Unknown governance mode: {mode!r}")
        self._mode, self._governance_active = mode, True; self._coordinator.set_active_governance_mode(mode)
        ctx = replace(self._last_ctx or self._coordinator.build_action_context(), governance_mode=mode)  # type: ignore[arg-type]
        eff_stamp = stamp or GovernanceStamp.from_summary_fields(
            governance_mode=mode, params_fingerprint="",  # type: ignore[arg-type]
            apply_jeffreys=mode == "BANKING", pd_floor=0.0005 if mode == "BANKING" else None,
        )
        self.apply_context(ctx, stamp=eff_stamp)

    def apply_context(
        self, ctx: ActionContext, *, stamp: GovernanceStamp | None = None, tree_count: int | None = None
    ) -> None:
        self._last_ctx, self._mode, self._active_sample = ctx, ctx.governance_mode, ctx.active_sample
        eff = len(self._coordinator.list_tree_summaries()) if tree_count is None else tree_count
        self._menus.sync_context(ctx, tree_count=eff)
        self._workspace.sync_context(ctx, stamp=stamp, tree_count=eff, theme=self._theme)
        if stamp is not None:
            self._last_stamp = stamp
            self._properties_hud.set_governance(stamp, has_model=ctx.flow_state in {"TRAINED", "OOT_READY"}, validation_scheme=ctx.validation_scheme)
        self._sync_governance_chrome(ctx)

    def _sync_from_coordinator(self) -> None:
        summaries, active_id = self._coordinator.list_tree_summaries(), self._coordinator.active_tree_id
        dataset_name = self._logical_dataset_name()
        self._project_explorer.set_trees(summaries, active_tree_id=active_id, dataset_label=self._coordinator.project_display_name or dataset_name)
        self._workspace.rebuild_tree_tabs(summaries, active_id)
        self._menus.rebuild_window_tree_menu(summaries, active_id, self._select_tree)

        raw_ctx = self._coordinator.build_action_context(active_id)
        active_summary = next((s for s in summaries if s.tree_id == active_id), None)
        eff_mode = raw_ctx.governance_mode if active_summary is not None else self._mode
        can_edit_sample = (self._active_sample == "Training") and (active_id is not None)
        merged_ctx = replace(
            raw_ctx, governance_mode=eff_mode,  # type: ignore[arg-type]
            can_undo=can_edit_sample and (raw_ctx.can_undo or self._undo_stack.canUndo()),
            can_redo=can_edit_sample and (raw_ctx.can_redo or self._undo_stack.canRedo()),
        )
        if active_summary is None or active_summary.flow_state not in {"TRAINED", "OOT_READY"}:
            self._workspace.clear_model_views()
            self._tree_map.set_snapshot(None)
        if active_summary is None or active_summary.flow_state == "EMPTY":
            self._workspace.clear_data_view()

        stamp = self._resolve_active_stamp(active_id, active_summary)
        self.apply_context(merged_ctx, stamp=stamp, tree_count=len(summaries))
        rows, cols = self._dataset_dimensions(active_id)
        if active_summary is None:
            self._workspace.set_inspection_mode(False)
            if not self._governance_active: self._properties_hud.clear()
        else:
            self._properties_hud.set_dataset_info(dataset_name, rows, cols, self._active_sample)
            self._workspace.set_inspection_mode(active_summary.flow_state in {"TRAINED", "OOT_READY"} and not self._coordinator.is_univariate_tree(active_id) and not self._coordinator.has_live_training_cache(active_id))
            if stamp is not None:
                self._properties_hud.set_governance(stamp, is_stale_eval=active_summary.is_stale_eval, has_model=active_summary.flow_state in {"TRAINED", "OOT_READY"}, validation_scheme=active_summary.validation_scheme, engine_label=active_summary.engine_detail or active_summary.engine)

    def _resolve_active_stamp(self, active_id: str | None, summary: ProjectTreeSummaryDTO | None) -> GovernanceStamp | None:
        if active_id is None or summary is None: return None
        if summary.flow_state in {"TRAINED", "OOT_READY"}:
            try: return self._coordinator.get_tree_snapshot(active_id).stamp
            except (KeyError, ValueError): pass
        is_bank = summary.governance_mode == "BANKING"
        return GovernanceStamp.from_summary_fields(
            governance_mode=summary.governance_mode, params_fingerprint=summary.params_fingerprint,
            apply_jeffreys=is_bank, pd_floor=0.0005 if is_bank else None,
            manual_overrides_count=summary.manual_overrides_count,
        )

    def _logical_dataset_name(self) -> str | None:
        try:
            ref = self._coordinator.build_project_manifest().dataset_ref
            return Path(ref).name if ref else None
        except ValueError: return None

    def _dataset_dimensions(self, active_id: str | None) -> tuple[int | None, int | None]:
        if active_id is None: return None, None
        try:
            cols, _ = self._coordinator.describe_dataset(active_id)
            n_rows = self._coordinator.get_data_page(active_id, offset=0, limit=50).total_rows
            return (n_rows if n_rows > 0 else self._coordinator.get_dataset_row_count(active_id)), len(cols)
        except (KeyError, ValueError, RuntimeError):
            return self._coordinator.get_dataset_row_count(active_id), None

    def _on_tree_snapshot_ready(self, snap: object) -> None:
        if isinstance(snap, TreeViewSnapshot):
            if (first := self._workspace.render_tree_snapshot(snap)) is not None: self._properties_hud.set_node(first)
            self._tree_map.set_snapshot(snap)
    def _on_coordinator_error(self, _task_id: str, exc_type: str, message: str) -> None:
        self._workspace.on_task_finished()
        self._show_status_message(f"{exc_type}: {message}")
    def _show_status_message(self, message: str, timeout_ms: int = 5000) -> None: self.statusBar().showMessage(message, timeout_ms)
    def _select_tree(self, tree_id: str) -> None:
        try:
            self._coordinator.select_active_tree(tree_id)
            refresh_all_panels(self, tree_id)
        except KeyError as exc: self._show_status_message(str(exc))

    def _on_explorer_tree_rename(self, tree_id: str, new_name: str) -> None:
        old_name = {d.tree_id: d.name for d in self._coordinator.list_tree_summaries()}.get(tree_id, "")
        if old_name and old_name != new_name:
            try: self._stack_for_tree(tree_id).push(_RenameTreeCommand(self._coordinator, tree_id, old_name, new_name, self._sync_from_coordinator))
            except ValueError as exc: self._show_status_message(str(exc)); self._sync_from_coordinator()

    def _on_explorer_tree_duplicate(self, tree_id: str) -> None:
        try: self._coordinator.select_active_tree(self._coordinator.duplicate_tree(tree_id))
        except (KeyError, ValueError) as exc: self._show_status_message(str(exc))

    def _on_explorer_tree_delete(self, tree_id: str) -> None:
        name = {d.tree_id: d.name for d in self._coordinator.list_tree_summaries()}.get(tree_id, tree_id)
        if ConfirmDestructiveDialog.confirm(self, tr("dlg_delete_tree_title"), tr("dlg_delete_tree_body").format(name=name), confirm_label=tr("dlg_btn_delete")):
            try:
                self._coordinator.delete_tree(tree_id)
                if (st := self._undo_stacks.pop(tree_id, None)) is not None: st.clear()
                if not self._coordinator.list_tree_summaries(): self._governance_active = False; self._properties_hud.clear(); self._sync_from_coordinator()
            except KeyError as exc: self._show_status_message(str(exc))

    def _on_new_project(self) -> None:
        summaries = self._coordinator.list_tree_summaries()
        if any(s.flow_state in {"TRAINED", "OOT_READY"} for s in summaries):
            if not ConfirmDestructiveDialog.confirm(self, tr("menu_file_new_project"), tr("dlg_new_project_body"), confirm_label=tr("dlg_btn_continue")):
                return
        close_all_auxiliary_windows(self); self._coordinator.close_project()
        self._governance_active = False; self._clear_all_undo_stacks(); self._properties_hud.clear(); self._sync_from_coordinator()

    def save_project_to(self, path: str | Path) -> bool:
        try:
            self._coordinator.save_project(path); self._show_status_message(tr("msg_project_saved").format(name=Path(path).name)); return True
        except (ValueError, OSError) as exc: self._show_status_message(tr("msg_project_save_failed").format(error=exc)); return False

    def open_project_from(self, path: str | Path) -> bool:
        try:
            self._coordinator.open_project(path)
            close_all_auxiliary_windows(self)
            self._governance_active = any(s.flow_state in {"TRAINED", "OOT_READY"} for s in self._coordinator.list_tree_summaries())
            self._clear_all_undo_stacks(); self._sync_from_coordinator()
            self._show_status_message(tr("msg_project_opened").format(name=Path(path).name))
            return True
        except (ValueError, OSError, KeyError) as exc:
            self._show_status_message(tr("msg_project_open_failed").format(error=exc))
            return False

    def _on_save_project(self) -> None:
        saved = getattr(self._coordinator, "_saved_path", None)
        self.save_project_to(saved) if saved else self._on_save_project_as()

    def _on_save_project_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("menu_file_save_project_as"), self._coordinator.suggested_project_filename(), tr("file_filter_tgproj"))
        if path: self.save_project_to(path)

    def _on_open_project_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("menu_file_open_project"), "", tr("file_filter_tgproj"))
        if path: self.open_project_from(path)

    def _on_open_dataset_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("dlg_open_dataset_title"), "", tr("dlg_open_dataset_filter"))
        if path:
            try: self._coordinator.open_dataset(path, tree_name=self._next_default_tree_name())
            except (ValueError, OSError) as exc: self._show_status_message(str(exc))

    def _next_default_tree_name(self) -> str:
        existing = {d.name.casefold() for d in self._coordinator.list_tree_summaries()}
        idx = len(existing) + 1
        while tr("default_tree_name_fmt").format(n=idx).casefold() in existing: idx += 1
        return tr("default_tree_name_fmt").format(n=idx)

    def _on_new_tree(self) -> None:
        launch_model_wizard(self, new_tree=True)

    def _on_revert_project(self) -> None:
        saved = getattr(self._coordinator, "_saved_path", None)
        if saved and ConfirmDestructiveDialog.confirm(self, tr("menu_file_revert_project"), tr("dlg_revert_project_body"), confirm_label=tr("dlg_btn_revert")):
            self.open_project_from(saved)

    def _on_clear_selection(self) -> None:
        self._workspace.clear_selection()
        self._properties_hud.set_node(None)

    def set_active_sample(self, sample: SampleLiteral) -> None:
        self._coordinator.set_active_sample(sample)
        self._sync_from_coordinator()
        refresh_all_panels(self)

    def _on_toggle_left_dock(self, checked: bool) -> None:
        self._dock_left.setVisible(bool(checked))
        self._sync_dock_toggles(bool(checked))
    def _on_toggle_right_dock(self, checked: bool) -> None:
        if not self._registry["act_toggle_dock_hud"].isEnabled(): return self._set_hud_dock_visible(False)
        self._hud_user_override = bool(checked)
        self._set_hud_dock_visible(bool(checked))
    def _on_right_dock_visibility_changed(self, visible: bool) -> None:
        if not self._syncing_hud and self.isVisible() and self._dock_right.isHidden(): self._hud_user_override = False
        self._sync_dock_toggles(visible)
    def _sync_dock_toggles(self, _visible: bool) -> None:
        self._registry["act_toggle_dock_project"].setChecked(not self._dock_left.isHidden())
        self._registry["act_toggle_dock_hud"].setChecked(not self._dock_right.isHidden())
    def _reset_layout(self) -> None:
        self._hud_user_override = None
        for dock, area in ((self._dock_left, Qt.DockWidgetArea.LeftDockWidgetArea), (self._dock_right, Qt.DockWidgetArea.RightDockWidgetArea)):
            dock.setFloating(False)
            self.addDockWidget(area, dock)
        self.resizeDocks([self._dock_left, self._dock_right], [210, 250], Qt.Orientation.Horizontal)
        self._dock_left.setVisible(True)
        self._sync_governance_chrome(self._last_ctx or self._coordinator.build_action_context())
        self._sync_dock_toggles(True)

    def _confirm_destructive(self, title: str, body: str) -> bool: return ConfirmDestructiveDialog.confirm(self, title, body, confirm_label=tr("dlg_btn_continue"))
    def _on_define_variable(self) -> None: open_define_variable_dialog(self)
    def _on_advanced_options(self) -> None: open_advanced_options_dialog(self)
    def _on_select_terminal_rule(self) -> None: open_select_terminal_rule_dialog(self)

    def _on_evaluate_oos(self) -> None:
        try:
            self._coordinator.evaluate_oos()
            self._workspace.select_subtab(2)
            self._workspace.gains_risks_panel.select_subview("oos_oot")
        except (KeyError, ValueError, RuntimeError) as exc:
            self._show_status_message(str(exc))
    def _on_view_cv(self) -> None: show_cv_results(self)

    def open_model_wizard(self): return launch_model_wizard(self)
    def run_wizard_spec(self, tree_id: str, spec: dict[str, object]) -> None: apply_wizard_spec(self, tree_id, spec)
    def _on_launch_wizard(self, _checked: bool = False) -> None: launch_model_wizard(self)
    def _on_export(self, action_id: str, path: str | Path | None = None) -> Path | None: return export_destination(self, action_id, path=path)

    def _copy_tree_image_to_clipboard(self) -> None:
        if (clip := QApplication.clipboard()) is not None: clip.setImage(self._workspace.tree_canvas.render_to_image(scale=2.0))
        self._show_status_message(tr("msg_copy_tree_image"))

    def _on_close_active_tab(self) -> None:
        if self._coordinator.active_tree_id is not None: self._on_explorer_tree_delete(self._coordinator.active_tree_id)

    def _on_close_other_tabs(self) -> None:
        active_id = self._coordinator.active_tree_id
        others = [d.tree_id for d in self._coordinator.list_tree_summaries() if d.tree_id != active_id]
        if others and ConfirmDestructiveDialog.confirm(self, tr("menu_window_close_others"), tr("dlg_close_others_body").format(n=len(others)), confirm_label=tr("dlg_btn_close_tabs")):
            for tid in others:
                self._coordinator.delete_tree(tid)
                if (st := self._undo_stacks.pop(tid, None)) is not None: st.clear()

    def set_theme(self, theme: str) -> None:
        if theme not in available_themes(): raise ValueError(f"Unknown theme: {theme!r} (available: {available_themes()})")
        self._theme = theme
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(theme, app); apply_palette(theme, app); app.setWindowIcon(load_brand_icon(theme=theme))
        self.retheme(theme)
        if (uni := getattr(self, "_univariate_window", None)) is not None: uni.set_theme(theme)
        if (man := getattr(self, "_open_user_manual_dialog", None)) is not None: man.retheme(theme)
        self._settings.setValue("ui/v2/theme", theme)
        self._sync_from_coordinator()

    def retheme(self, theme: str) -> None:
        self._theme = theme
        self.setWindowIcon(load_brand_icon(theme=theme))
        self._menus.retheme(theme); self._workspace.retheme(theme); self._project_explorer.retheme(theme)
        self._tree_map.retheme(theme); self._properties_hud.retheme(theme)

    def set_language_code(self, lang: str) -> None:
        set_language(lang)
        self._settings.setValue("ui/v2/language", lang)
        language_bus.language_changed.emit(lang)

    def retranslate_ui(self, _lang: str | None = None) -> None:
        self.setWindowTitle(tr("window_title"))
        left_title, right_title = tr("menu_view_panel_project_map"), tr("menu_view_panel_hud")
        self._dock_left.setWindowTitle(left_title); self._dock_left_title.setText(left_title)
        self._dock_right.setWindowTitle(right_title); self._dock_right_title.setText(right_title)
        self._lbl_treemap_title.setText(tr("panel_tree_map"))
        self._coordinator.retranslate_default_tree_names()
        self._menus.retranslate(self._mode); self._workspace.retranslate(self._mode); self._sync_from_coordinator()

    def _on_language_changed(self, lang: str) -> None: self.retranslate_ui(lang)

    def _apply_default_dock_sizes(self) -> None: self.resizeDocks([self._dock_left, self._dock_right], [210, 250], Qt.Orientation.Horizontal)

    def _restore_layout_settings(self) -> None:
        restored = False
        if str(self._settings.value("ui/v2/layout_schema_version")) == str(_LAYOUT_SCHEMA_VERSION):
            if (geom := self._settings.value("ui/v2/geometry")) is not None:
                self.restoreGeometry(geom); self._ensure_visible_on_screen()
            if (state := self._settings.value("ui/v2/window_state")) is not None:
                restored = bool(self.restoreState(state, _LAYOUT_SCHEMA_VERSION))
        if not restored: QTimer.singleShot(0, self._apply_default_dock_sizes)

    def _ensure_visible_on_screen(self) -> None:
        screens = QGuiApplication.screens()
        if not screens or any(s.availableGeometry().intersects(self.frameGeometry()) for s in screens): return
        if (primary := QGuiApplication.primaryScreen()) is not None:
            avail = primary.availableGeometry()
            self.move(QPoint(avail.x() + max(0, (avail.width() - self.width()) // 2), avail.y() + max(0, (avail.height() - self.height()) // 2)))

    def _save_layout_settings(self) -> None:
        self._settings.setValue("ui/v2/layout_schema_version", _LAYOUT_SCHEMA_VERSION)
        self._settings.setValue("ui/v2/geometry", self.saveGeometry())
        self._settings.setValue("ui/v2/window_state", self.saveState(_LAYOUT_SCHEMA_VERSION))
    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False
        for w in (self._project_explorer, self._tree_map, self._properties_hud, self._workspace): w._detach_bus()
    def closeEvent(self, event: QCloseEvent) -> None:
        close_all_auxiliary_windows(self); self._clear_all_undo_stacks(); self._save_layout_settings(); self._detach_bus(); self._coordinator.wait_for_tasks(2000); super().closeEvent(event)
