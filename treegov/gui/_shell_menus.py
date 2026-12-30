"""Menu bar, scoped compact toolbars, and zoom selector controller for WorkbenchShell (Layer L3).

Architectural contract (docs/8.0.b sections 3-5, DEC-45, BR-04):
- Builds and manages the 7 live top-level menus (zero dead placeholders),
  dynamic ``Window`` 1..N tree switcher, sole global top toolbar
  (``QToolBar#projectToolbar`` in ``TopToolBarArea``), and contextual tree
  canvas toolbar (``QToolBar#treeCanvasToolbar``, hosted inside the Tree
  sub-tab of ``ShellWorkspace``).
- Hosts ``QComboBox#zoomCombo`` synchronized bidirectionally with zoom actions
  (``Zoom +``, ``Zoom -``, ``Zoom Fit``, ``100%``).
- Zero ``treegov.core`` / ``numpy`` / ``pandas`` / ``scipy`` imports, zero inline hex.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Protocol

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QUndoStack
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QMainWindow, QMenu, QSizePolicy, QToolBar, QWidget

from treegov.gui._shell_mrm_wiring import (
    open_batch_scoring_dialog, open_champion_challenger_dialog, open_ecl_dialog,
    open_grow_and_prune_dialog, open_load_oot_dialog, open_manual_override_dialog,
    open_prune_dialog, open_univariate_dialog,
)
from treegov.gui._shell_wiring import (
    close_all_trees, close_project, close_univariate_trees,
    open_about_dialog, open_academic_references_dialog,
    open_governance_guide_dialog, open_keyboard_shortcuts_dialog,
    open_node_colors_guide_dialog, open_user_manual_dialog,
)
from treegov.gui.action_registry import (
    ActionRegistry, EXPORT_ACTION_IDS, STANDARD_SHELL_SPECS, SUBTAB_ACTION_IDS,
)
from treegov.gui.i18n import get_language, tr, tr_term
from treegov.gui.view_models import ActionContext, ProjectTreeSummaryDTO, SampleLiteral

__all__ = ["ShellMenuController", "ZOOM_PRESETS", "_qt_label"]

ZOOM_PRESETS: tuple[int, ...] = (50, 75, 100, 125, 150, 200, 300)
_FIT_TAG: str = "fit"
_CUSTOM_TAG: str = "custom"

_PILL_KEY_BY_MODE: dict[str, str] = {
    "BANKING": "gov_pill_banking",
    "RESEARCH": "gov_pill_research",
    "CUSTOM": "gov_pill_custom",
}


class _ShellHost(Protocol):
    _workspace: Any
    _dock_left: Any
    _dock_right: Any
    @property
    def undo_stack(self) -> QUndoStack: ...
    def menuBar(self) -> object: ...
    def addAction(self, action: QAction) -> None: ...
    def addToolBar(self, area: Qt.ToolBarArea, toolbar: QToolBar) -> None: ...
    def close(self) -> bool: ...
    def set_active_sample(self, sample: SampleLiteral) -> None: ...
    def set_theme(self, theme: str) -> None: ...
    def set_language_code(self, lang: str) -> None: ...
    def focus_regions(self) -> tuple[QWidget, ...]: ...
    def _on_new_project(self) -> None: ...
    def _on_open_project_dialog(self) -> None: ...
    def _on_save_project(self) -> None: ...
    def _on_save_project_as(self) -> None: ...
    def _on_open_dataset_dialog(self) -> None: ...
    def _on_new_tree(self) -> None: ...
    def _on_revert_project(self) -> None: ...
    def _on_clear_selection(self) -> None: ...
    def _on_toggle_left_dock(self, checked: bool) -> None: ...
    def _on_toggle_right_dock(self, checked: bool) -> None: ...
    def _reset_layout(self) -> None: ...
    def _on_evaluate_oos(self) -> None: ...
    def _on_view_cv(self) -> None: ...
    def _on_define_variable(self) -> None: ...
    def _on_advanced_options(self) -> None: ...
    def _on_select_terminal_rule(self) -> None: ...
    def _on_close_active_tab(self) -> None: ...
    def _on_close_other_tabs(self) -> None: ...
    def _show_status_message(self, message: str, timeout_ms: int = 5000) -> None: ...


def _qt_label(text: str) -> str: return text.replace("&", "&&")

def _repolish(widget: QWidget) -> None:
    if (style := widget.style()) is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()

def _add_spacer(tb: QToolBar) -> None:
    sp = QWidget(tb); sp.setObjectName("toolbarSpacer"); sp.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred); tb.addWidget(sp)

def _populate_menu(menu: QMenu, registry: ActionRegistry, items: Sequence[str | None]) -> None:
    menu.setToolTipsVisible(True); menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.NoDropShadowWindowHint)
    for item in items: menu.addSeparator() if item is None else menu.addAction(registry[item])


class ShellMenuController:
    """Builds and synchronizes the 7 shell menus, 30px toolbar, and zoomCombo."""

    def __init__(
        self, shell: QMainWindow, registry: ActionRegistry,
        *, initial_theme: str, initial_mode: str,
    ) -> None:
        self._window = shell
        self._host: _ShellHost = shell  # type: ignore[assignment]
        self._registry = registry
        self._mode: str = initial_mode
        self._governance_active: bool = False
        self._orientation: str = "TD"
        self._zoom_pct: int = 100
        self._window_tree_actions: list[QAction] = []
        self._suppress_zoom_signal: bool = False
        self._suppress_sample_signal: bool = False

        self._register_actions(initial_theme)
        self._build_menus()
        self._build_toolbar(initial_mode)

    @property
    def toolbar(self) -> QToolBar: return self._project_toolbar
    @property
    def tree_toolbar(self) -> QToolBar: return self._tree_toolbar
    @property
    def toolbar_gov_pill_action(self) -> QAction: return self._toolbar_gov_pill_action
    @property
    def sample_combo(self) -> QComboBox: return self._sample_combo
    @property
    def zoom_combo(self) -> QComboBox: return self._zoom_combo
    @property
    def zoom_pct(self) -> int: return self._zoom_pct
    @property
    def top_level_menus(self) -> tuple[QMenu, ...]:
        return tuple(act.menu() for act in self._window.menuBar().actions() if act.menu() is not None)

    def _build_slots(self) -> dict[str, Callable[..., object]]:
        h = self._host
        notice = h._show_status_message
        slots: dict[str, Callable[..., object]] = {
            "act_new_project": h._on_new_project,
            "act_open_project": h._on_open_project_dialog,
            "act_save_project": h._on_save_project,
            "act_save_project_as": h._on_save_project_as,
            "act_open_dataset": h._on_open_dataset_dialog,
            "act_new_tree": h._on_new_tree,
            "act_revert_project": h._on_revert_project,
            "act_close_project": lambda _c=False: close_project(h),
            "act_exit": h.close,
            "act_undo": lambda _c=False: h.undo_stack.undo(),
            "act_redo": lambda _c=False: h.undo_stack.redo(),
            "act_copy": lambda _c=False: notice(tr("msg_copied_tsv" if h._workspace.copy_focused_table() else "msg_no_table_copy")),
            "act_copy_tree_image": lambda _c=False: h._copy_tree_image_to_clipboard(),
            "act_find_node": lambda _c=False: (h._workspace.select_subtab(0), h._workspace.tree_canvas.show_find_bar()),
            "act_select_terminal_all": lambda _c=False: (h._workspace.select_subtab(0), h._workspace.tree_canvas.selection.select_terminal_nodes()),
            "act_select_terminal_rule": lambda _c=False: h._on_select_terminal_rule(),
            "act_clear_selection": h._on_clear_selection,
            "act_node_table": lambda _c=False: h._workspace.tree_canvas.set_node_display_mode("table"),
            "act_node_chart": lambda _c=False: h._workspace.tree_canvas.set_node_display_mode("chart"),
            "act_node_both": lambda _c=False: h._workspace.tree_canvas.set_node_display_mode("both"),
            "act_sample_train": lambda _c=False: h.set_active_sample("Training"),
            "act_sample_test": lambda _c=False: h.set_active_sample("Testing"),
            "act_sample_oot": lambda _c=False: h.set_active_sample("OOT"),
            "act_orient_td": lambda _c=False: self.set_orientation("TD"),
            "act_orient_lr": lambda _c=False: self.set_orientation("LR"),
            "act_orient_rl": lambda _c=False: self.set_orientation("RL"),
            "act_zoom_in": lambda _c=False: self.step_zoom(1),
            "act_zoom_out": lambda _c=False: self.step_zoom(-1),
            "act_zoom_fit": lambda _c=False: h._workspace.tree_canvas.zoom_fit() if h._workspace.tree_canvas._snapshot is not None else self.set_zoom(100),
            "act_zoom_100": lambda _c=False: self.set_zoom(100),
            "act_toggle_dock_project": h._on_toggle_left_dock,
            "act_toggle_dock_hud": h._on_toggle_right_dock,
            "act_reset_layout": h._reset_layout,
            "act_format_active": lambda _c=False: h._workspace.gains_risks_panel.open_format_dialog() if h.active_subtab_index == 2 else notice(tr("menu_view_format_active")),
            "act_theme_light": lambda _c=False: h.set_theme("light"),
            "act_theme_dark": lambda _c=False: h.set_theme("dark"),
            "act_lang_en": lambda _c=False: h.set_language_code("en"),
            "act_lang_es": lambda _c=False: h.set_language_code("es"),
            "act_define_variable": lambda _c=False: h._on_define_variable(),
            "act_advanced_options": lambda _c=False: h._on_advanced_options(),
            "act_train_grow": h._on_launch_wizard,
            "act_evaluate_oos": h._on_evaluate_oos,
            "act_view_cv": h._on_view_cv,
            "act_prune_tree": lambda _c=False: open_prune_dialog(h),
            "act_grow_and_prune": lambda _c=False: open_grow_and_prune_dialog(h),
            "act_univariate": lambda _c=False: open_univariate_dialog(h),
            "act_load_oot": lambda _c=False: open_load_oot_dialog(h),
            "act_batch_scoring": lambda _c=False: open_batch_scoring_dialog(h),
            "act_champion_challenger": lambda _c=False: open_champion_challenger_dialog(h),
            "act_ecl": lambda _c=False: open_ecl_dialog(h),
            "act_view_audit_trail": lambda _c=False: open_manual_override_dialog(h),
            "act_window_close_tab": h._on_close_active_tab,
            "act_window_close_others": h._on_close_other_tabs,
            "act_close_univariate_trees": lambda _c=False: close_univariate_trees(h),
            "act_close_all_trees": lambda _c=False: close_all_trees(h),
            "act_window_next_tab": lambda _c=False: h._workspace.step_tree_tab(1),
            "act_window_prev_tab": lambda _c=False: h._workspace.step_tree_tab(-1),
            "act_user_manual": lambda _c=False: open_user_manual_dialog(self._window),
            "act_shortcuts_help": lambda _c=False: open_keyboard_shortcuts_dialog(self._window),
            "act_governance_guide": lambda _c=False: open_governance_guide_dialog(self._window),
            "act_node_colors_guide": lambda _c=False: open_node_colors_guide_dialog(self._window),
            "act_academic_refs": lambda _c=False: open_academic_references_dialog(self._window),
            "act_about": lambda _c=False: open_about_dialog(self._window),
            "act_cycle_focus": self._cycle_focus,
        }
        for aid in EXPORT_ACTION_IDS:
            slots[aid] = lambda _c=False, t=aid: h._on_export(t)
        for idx, aid in enumerate(SUBTAB_ACTION_IDS):
            slots[aid] = lambda _c=False, i=idx: h._workspace.select_subtab(i)
        return slots

    def _cycle_focus(self) -> None:
        regions = self._host.focus_regions()
        focused = QApplication.focusWidget()
        for idx, widget in enumerate(regions):
            if focused is widget or (focused is not None and widget.isAncestorOf(focused)):
                regions[(idx + 1) % len(regions)].setFocus()
                return
        regions[0].setFocus()

    def show_governance_guide(self, _checked: bool = False) -> None:
        open_governance_guide_dialog(self._window)

    def set_orientation(self, orient: str) -> None:
        self._orientation = orient
        if hasattr(self._host, "_workspace"):
            self._host._workspace.tree_canvas.set_orientation(orient)
        self._host._show_status_message(tr("msg_orientation_fmt").format(orient=orient))

    def step_zoom(self, direction: int) -> None:
        if direction > 0:
            higher = [p for p in ZOOM_PRESETS if p > self._zoom_pct]
            target = higher[0] if higher else min(500, self._zoom_pct + 25)
        else:
            lower = [p for p in ZOOM_PRESETS if p < self._zoom_pct]
            target = lower[-1] if lower else max(10, self._zoom_pct - 25)
        self.set_zoom(target)

    def set_zoom(self, pct: int) -> None:
        self._zoom_pct = max(10, min(500, int(pct)))
        self.sync_zoom_combo(self._zoom_pct)
        if hasattr(self._host, "_workspace"): self._host._workspace.tree_canvas.set_zoom_pct(self._zoom_pct)
        self._host._show_status_message(tr("msg_zoom_fmt").format(pct=self._zoom_pct))

    def _register_actions(self, initial_theme: str) -> None:
        reg = self._registry
        slots = self._build_slots()
        self._node_mode_group = QActionGroup(self._window)
        self._sample_group = QActionGroup(self._window)
        self._orient_group = QActionGroup(self._window)
        self._theme_group = QActionGroup(self._window)
        self._lang_group = QActionGroup(self._window)
        for grp in (
            self._node_mode_group, self._sample_group, self._orient_group,
            self._theme_group, self._lang_group,
        ):
            grp.setExclusive(True)

        groups = {
            "act_node_table": self._node_mode_group, "act_node_chart": self._node_mode_group,
            "act_node_both": self._node_mode_group, "act_sample_train": self._sample_group,
            "act_sample_test": self._sample_group, "act_sample_oot": self._sample_group,
            "act_orient_td": self._orient_group, "act_orient_lr": self._orient_group,
            "act_orient_rl": self._orient_group, "act_theme_light": self._theme_group,
            "act_theme_dark": self._theme_group, "act_lang_en": self._lang_group,
            "act_lang_es": self._lang_group,
        }
        window_bound = set(SUBTAB_ACTION_IDS) | {"act_cycle_focus"}
        for spec in STANDARD_SHELL_SPECS:
            act = reg.register(spec, slot=slots[spec.action_id], group=groups.get(spec.action_id))
            if spec.action_id in window_bound:
                self._window.addAction(act)

        reg["act_node_both"].setChecked(True)
        reg["act_sample_train"].setChecked(True)
        reg["act_orient_td"].setChecked(True)
        reg["act_theme_light"].setChecked(initial_theme == "light")
        reg["act_theme_dark"].setChecked(initial_theme == "dark")
        active_lang = get_language()
        reg["act_lang_en"].setChecked(active_lang == "en")
        reg["act_lang_es"].setChecked(active_lang == "es")

    def _build_menus(self) -> None:
        reg = self._registry
        mb = self._window.menuBar()

        self._menu_file = mb.addMenu(""); self._menu_file.setObjectName("menu_file")
        _populate_menu(self._menu_file, reg, (
            "act_new_project", "act_open_project", "act_save_project",
            "act_save_project_as", None, "act_open_dataset", "act_new_tree", None,
        ))
        self._menu_export = self._menu_file.addMenu("")
        self._menu_export.setObjectName("menu_export")
        _populate_menu(self._menu_export, reg, EXPORT_ACTION_IDS)
        _populate_menu(self._menu_file, reg, (None, "act_revert_project", "act_close_project", None, "act_exit"))

        self._menu_edit = mb.addMenu("")
        self._menu_edit.setObjectName("menu_edit")
        _populate_menu(self._menu_edit, reg, (
            "act_undo", "act_redo", None, "act_copy", "act_copy_tree_image", None, "act_find_node",
        ))
        self._menu_select_term = self._menu_edit.addMenu("")
        self._menu_select_term.setObjectName("menu_select_terminal")
        _populate_menu(self._menu_select_term, reg, ("act_select_terminal_all", "act_select_terminal_rule"))
        self._menu_edit.addAction(reg["act_clear_selection"])

        self._menu_view = mb.addMenu("")
        self._menu_view.setObjectName("menu_view"); self._menu_view.setToolTipsVisible(True); self._menu_view.setWindowFlags(self._menu_view.windowFlags() | Qt.WindowType.NoDropShadowWindowHint)
        self._menu_node = self._menu_view.addMenu("")
        self._menu_node.setObjectName("menu_node")
        _populate_menu(self._menu_node, reg, ("act_node_table", "act_node_chart", "act_node_both"))
        self._menu_sample = self._menu_view.addMenu("")
        self._menu_sample.setObjectName("menu_sample")
        _populate_menu(self._menu_sample, reg, ("act_sample_train", "act_sample_test", "act_sample_oot"))
        self._menu_orient = self._menu_view.addMenu("")
        self._menu_orient.setObjectName("menu_orientation")
        _populate_menu(self._menu_orient, reg, ("act_orient_td", "act_orient_lr", "act_orient_rl"))
        self._menu_zoom = self._menu_view.addMenu("")
        self._menu_zoom.setObjectName("menu_zoom")
        _populate_menu(self._menu_zoom, reg, ("act_zoom_in", "act_zoom_out", "act_zoom_fit", "act_zoom_100"))
        self._menu_view.addSeparator()
        self._menu_panels = self._menu_view.addMenu("")
        self._menu_panels.setObjectName("menu_panels")
        _populate_menu(self._menu_panels, reg, ("act_toggle_dock_project", "act_toggle_dock_hud", "act_reset_layout"))
        self._menu_view.addAction(reg["act_format_active"])
        self._menu_view.addSeparator()
        self._menu_theme = self._menu_view.addMenu("")
        self._menu_theme.setObjectName("menu_theme")
        _populate_menu(self._menu_theme, reg, ("act_theme_light", "act_theme_dark"))
        self._menu_lang = self._menu_view.addMenu("")
        self._menu_lang.setObjectName("menu_language")
        _populate_menu(self._menu_lang, reg, ("act_lang_en", "act_lang_es"))

        self._menu_tree = mb.addMenu(""); self._menu_tree.setObjectName("menu_tree")
        _populate_menu(self._menu_tree, reg, (
            "act_new_tree", None, "act_define_variable", "act_advanced_options", None,
            "act_train_grow", "act_univariate", None, "act_prune_tree", "act_grow_and_prune",
        ))
        self._menu_validation = mb.addMenu(""); self._menu_validation.setObjectName("menu_validation")
        _populate_menu(self._menu_validation, reg, (
            "act_evaluate_oos", "act_view_cv", None, "act_load_oot", "act_batch_scoring",
            "act_champion_challenger", None, "act_ecl", None, "act_view_audit_trail",
        ))
        self._menu_window = mb.addMenu(""); self._menu_window.setObjectName("menu_window")
        _populate_menu(self._menu_window, reg, (
            "act_window_close_tab", "act_window_close_others",
            "act_close_univariate_trees", "act_close_all_trees",
            "act_window_next_tab", "act_window_prev_tab", "act_reset_layout", None,
        ))
        self._menu_help = mb.addMenu(""); self._menu_help.setObjectName("menu_help")
        _populate_menu(self._menu_help, reg, (
            "act_user_manual", None, "act_shortcuts_help", "act_governance_guide", "act_node_colors_guide", "act_academic_refs", None, "act_about",
        ))

    def _make_toolbar(self, title: str, obj_name: str) -> QToolBar:
        tb = QToolBar(title, self._window)
        tb.setObjectName(obj_name); tb.setMovable(False); tb.setFloatable(False)
        tb.setFixedHeight(28); tb.setIconSize(QSize(16, 16)); tb.setContentsMargins(0, 0, 0, 0)
        if (lay := tb.layout()) is not None: lay.setContentsMargins(4, 4, 4, 4)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly); return tb

    def _build_toolbar(self, initial_mode: str) -> None:
        reg = self._registry
        tb1 = self._make_toolbar("Project", "projectToolbar")
        for item in (
            "act_new_project", "act_open_dataset", "act_open_project", "act_save_project", None,
            "act_undo", "act_redo", "act_copy", "act_export_tree_html", None,
            "act_new_tree", "act_train_grow", "act_prune_tree", "act_define_variable", "act_advanced_options", None,
        ):
            tb1.addSeparator() if item is None else tb1.addAction(reg[item])
        self._sample_combo = QComboBox(tb1)
        self._sample_combo.setObjectName("sampleToolbarCombo")
        self._sample_combo.setMinimumWidth(168); self._sample_combo.setMaxVisibleItems(10); self._sample_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self._sample_combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        for sample_val in ("Training", "Testing", "OOT"): self._sample_combo.addItem(sample_val, sample_val)
        self._sample_combo.currentIndexChanged.connect(self._on_sample_combo_changed)
        tb1.addWidget(self._sample_combo)
        for item in (
            "act_evaluate_oos", "act_load_oot", "act_ecl", "act_univariate", "act_view_audit_trail", None,
            "act_toggle_dock_project", "act_toggle_dock_hud",
        ):
            tb1.addSeparator() if item is None else tb1.addAction(reg[item])
        _add_spacer(tb1)
        self._toolbar_sample_chip = QLabel(tb1)
        self._toolbar_sample_chip.setObjectName("sampleLockChip")
        self._toolbar_sample_chip_action = tb1.addWidget(self._toolbar_sample_chip)
        self._toolbar_sample_chip_action.setVisible(False); self._toolbar_sample_chip.setVisible(False)
        self._toolbar_gov_pill = QLabel(tb1)
        self._toolbar_gov_pill.setObjectName("toolbarGovPill")
        self._toolbar_gov_pill.setProperty("governanceMode", initial_mode)
        self._toolbar_gov_pill_action = tb1.addWidget(self._toolbar_gov_pill)
        self._toolbar_gov_pill_action.setVisible(False); self._toolbar_gov_pill.setVisible(False)
        self._project_toolbar = tb1
        self._window.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb1)

        tb2 = self._make_toolbar("Tree", "treeCanvasToolbar")
        for item in (
            "act_node_table", "act_node_chart", "act_node_both", None,
            "act_orient_td", "act_orient_lr", "act_orient_rl", None,
            "act_select_terminal_all", "act_find_node", None, "act_zoom_out",
        ):
            tb2.addSeparator() if item is None else tb2.addAction(reg[item])
        self._zoom_combo = QComboBox(tb2)
        self._zoom_combo.setObjectName("zoomCombo")
        self._zoom_combo.setFixedWidth(84); self._zoom_combo.setMaxVisibleItems(10)
        self._zoom_combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._populate_zoom_combo(self._zoom_pct)
        self._zoom_combo.currentIndexChanged.connect(self._on_zoom_index_changed)
        tb2.addWidget(self._zoom_combo)
        for aid in ("act_zoom_in", "act_zoom_fit"): tb2.addAction(reg[aid])
        _add_spacer(tb2)
        self._tree_toolbar = tb2

    def _on_sample_combo_changed(self, index: int) -> None:
        if not self._suppress_sample_signal and index >= 0:
            if (data := self._sample_combo.itemData(index)) in ("Training", "Testing", "OOT"):
                self._host.set_active_sample(data)

    def _populate_zoom_combo(self, current_pct: int) -> None:
        self._suppress_zoom_signal = True
        try:
            self._zoom_combo.clear()
            for pct in ZOOM_PRESETS: self._zoom_combo.addItem(f"{pct}%", pct)
            self._zoom_combo.addItem(tr("zoom_combo_fit"), _FIT_TAG)
            self._zoom_combo.setToolTip(tr("zoom_combo_tooltip"))
            self._apply_zoom_combo_value(current_pct)
        finally:
            self._suppress_zoom_signal = False

    def _apply_zoom_combo_value(self, pct: int) -> None:
        custom_idx = self._zoom_combo.findData(_CUSTOM_TAG)
        preset_idx = self._zoom_combo.findData(pct)
        if preset_idx >= 0:
            if custom_idx >= 0:
                self._zoom_combo.removeItem(custom_idx)
                preset_idx = self._zoom_combo.findData(pct)
            self._zoom_combo.setCurrentIndex(preset_idx)
            return
        if custom_idx >= 0:
            self._zoom_combo.setItemText(custom_idx, f"{pct}%"); self._zoom_combo.setCurrentIndex(custom_idx)
        else:
            self._zoom_combo.insertItem(0, f"{pct}%", _CUSTOM_TAG); self._zoom_combo.setCurrentIndex(0)

    def sync_zoom_combo(self, pct: int) -> None:
        self._zoom_pct = max(10, min(500, int(pct)))
        self._suppress_zoom_signal = True
        try: self._apply_zoom_combo_value(self._zoom_pct)
        finally: self._suppress_zoom_signal = False

    def _on_zoom_index_changed(self, index: int) -> None:
        if self._suppress_zoom_signal or index < 0: return
        data = self._zoom_combo.itemData(index)
        if data == _FIT_TAG: self.set_zoom(100)
        elif isinstance(data, int): self.set_zoom(data)

    def rebuild_window_tree_menu(
        self, summaries: tuple[ProjectTreeSummaryDTO, ...], active_id: str | None,
        on_select_tree: Callable[[str], None],
    ) -> None:
        for act in self._window_tree_actions:
            self._menu_window.removeAction(act)
            act.deleteLater()
        self._window_tree_actions.clear()
        for idx, dto in enumerate(summaries, start=1):
            act = QAction(f"{idx}. {dto.name}", self._window)
            act.setCheckable(True); act.setChecked(dto.tree_id == active_id)
            act.triggered.connect(lambda _c=False, tid=dto.tree_id: on_select_tree(tid))
            self._menu_window.addAction(act)
            self._window_tree_actions.append(act)

    def set_governance_pill_visible(self, visible: bool) -> None:
        self._governance_active = bool(visible)
        self._toolbar_gov_pill_action.setVisible(visible)
        self._toolbar_gov_pill.setVisible(visible)
        self._menu_validation.setTitle(_qt_label(tr_term("menu_validation", self._mode)))

    def sync_context(self, ctx: ActionContext, *, tree_count: int) -> None:
        self._mode = ctx.governance_mode
        self._registry.refresh(ctx, tree_count=tree_count)
        self._menu_validation.setTitle(_qt_label(tr_term("menu_validation", self._mode)))
        self._toolbar_gov_pill.setText(tr(_PILL_KEY_BY_MODE.get(self._mode, "gov_pill_custom")))
        self._toolbar_gov_pill.setProperty("governanceMode", self._mode)
        _repolish(self._toolbar_gov_pill)

        sample_locked = ctx.active_sample in {"Testing", "OOT"}
        self._toolbar_sample_chip_action.setVisible(sample_locked)
        self._toolbar_sample_chip.setVisible(sample_locked)
        if sample_locked:
            self._toolbar_sample_chip.setText(
                tr("sample_lock_testing" if ctx.active_sample == "Testing" else "sample_lock_oot")
            )
        self._zoom_combo.setEnabled(not ctx.busy)
        is_trained = ctx.flow_state in {"TRAINED", "OOT_READY"}
        self._suppress_sample_signal = True
        try:
            model = self._sample_combo.model()
            if model is not None and hasattr(model, "item"):
                for idx, en in ((0, is_trained), (1, is_trained and ctx.has_oos), (2, ctx.flow_state == "OOT_READY" or ctx.has_oot)):
                    if (it := model.item(idx)) is not None: it.setEnabled(en)
            pos = self._sample_combo.findData(ctx.active_sample)
            if pos >= 0: self._sample_combo.setCurrentIndex(pos)
            self._sample_combo.setEnabled(is_trained and not ctx.busy)
        finally:
            self._suppress_sample_signal = False

    def retheme(self, theme: str) -> None:
        self._registry.retheme(theme)
        self._registry["act_theme_light"].setChecked(theme == "light")
        self._registry["act_theme_dark"].setChecked(theme == "dark")

    def retranslate(self, mode: str) -> None:
        self._mode = mode
        for menu, key in (
            (self._menu_file, "menu_file"), (self._menu_edit, "menu_edit"),
            (self._menu_view, "menu_view"), (self._menu_tree, "menu_tree"),
            (self._menu_window, "menu_window"), (self._menu_help, "menu_help"),
        ):
            menu.setTitle(f"&{_qt_label(tr(key))}")
        for sub, key in (
            (self._menu_export, "menu_file_export"), (self._menu_select_term, "menu_edit_select_terminal"),
            (self._menu_node, "menu_view_node"), (self._menu_sample, "menu_view_sample"),
            (self._menu_orient, "menu_view_orientation"), (self._menu_zoom, "menu_view_zoom"),
            (self._menu_panels, "menu_view_panels"), (self._menu_theme, "menu_view_theme"),
            (self._menu_lang, "menu_view_language"),
        ):
            sub.setTitle(_qt_label(tr(key)))
        self._suppress_sample_signal = True
        try:
            for idx, key in ((0, "menu_view_sample_train"), (1, "menu_view_sample_test"), (2, "menu_view_sample_oot")):
                self._sample_combo.setItemText(idx, tr(key))
            self._sample_combo.setToolTip(tr("sample_combo_tooltip"))
        finally:
            self._suppress_sample_signal = False
        self._menu_validation.setTitle(_qt_label(tr_term("menu_validation", mode)))
        self._populate_zoom_combo(self._zoom_pct)
        lang = get_language()
        self._registry["act_lang_en"].setChecked(lang == "en")
        self._registry["act_lang_es"].setChecked(lang == "es")
        self._registry.retranslate(mode)
