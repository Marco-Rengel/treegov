"""Menu bar, 30px toolbar, and zoom selector controller for WorkbenchShell (Layer L3).

Architectural contract (docs/8.0.b sections 3-5, BR-04):
- Builds and manages the 7 live top-level menus (zero dead placeholders),
  dynamic ``Window`` 1..N tree switcher, and the single 30px ``QToolBar#mainToolbar``.
- Hosts ``QComboBox#zoomCombo`` synchronized bidirectionally with zoom actions
  (``Zoom +``, ``Zoom -``, ``Zoom Fit``, ``100%``).
- Zero ``backend_v3`` / ``numpy`` / ``pandas`` / ``scipy`` imports, zero inline hex.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Protocol

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QUndoStack
from PySide6.QtWidgets import (
    QApplication, QComboBox, QLabel, QMainWindow, QMenu, QSizePolicy, QToolBar, QWidget,
)

from frontend_v3.action_registry import (
    ActionRegistry, EXPORT_ACTION_IDS, STANDARD_SHELL_SPECS, SUBTAB_ACTION_IDS,
)
from frontend_v3.i18n import get_language, tr, tr_term
from frontend_v3.view_models import ActionContext, ProjectTreeSummaryDTO, SampleLiteral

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
    def _guarded_spec_action(self, title_key: str) -> None: ...
    def _on_evaluate_oos(self) -> None: ...
    def _on_toggle_split_view(self, checked: bool) -> None: ...
    def _on_close_active_tab(self) -> None: ...
    def _on_close_other_tabs(self) -> None: ...
    def _show_status_message(self, message: str, timeout_ms: int = 5000) -> None: ...


def _qt_label(text: str) -> str:
    return text.replace("&", "&&")


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _populate_menu(menu: QMenu, registry: ActionRegistry, items: Sequence[str | None]) -> None:
    for item in items:
        menu.addSeparator() if item is None else menu.addAction(registry[item])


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

        self._register_actions(initial_theme)
        self._build_menus()
        self._build_toolbar(initial_mode)

    @property
    def toolbar(self) -> QToolBar: return self._toolbar

    @property
    def toolbar_gov_pill_action(self) -> QAction: return self._toolbar_gov_pill_action

    @property
    def zoom_combo(self) -> QComboBox: return self._zoom_combo

    @property
    def zoom_pct(self) -> int: return self._zoom_pct

    @property
    def top_level_menus(self) -> tuple[QMenu, ...]:
        return tuple(
            act.menu() for act in self._window.menuBar().actions() if act.menu() is not None
        )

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
            "act_exit": h.close,
            "act_undo": h.undo_stack.undo,
            "act_redo": h.undo_stack.redo,
            "act_copy": lambda _c=False: notice(tr("msg_copied_tsv" if h._workspace.copy_focused_table() else "msg_no_table_copy")),
            "act_copy_tree_image": lambda _c=False: notice(tr("msg_copy_tree_image")),
            "act_find_node": lambda _c=False: (h._workspace.select_subtab(0), notice(tr("menu_edit_find_node"))),
            "act_select_terminal_all": lambda _c=False: notice(tr("menu_edit_select_terminal_all")),
            "act_select_terminal_rule": lambda _c=False: notice(tr("menu_edit_select_terminal_rule")),
            "act_clear_selection": h._on_clear_selection,
            "act_sample_train": lambda _c=False: h.set_active_sample("Training"),
            "act_sample_test": lambda _c=False: h.set_active_sample("Testing"),
            "act_sample_oot": lambda _c=False: h.set_active_sample("OOT"),
            "act_orient_td": lambda _c=False: self.set_orientation("TD"),
            "act_orient_lr": lambda _c=False: self.set_orientation("LR"),
            "act_orient_rl": lambda _c=False: self.set_orientation("RL"),
            "act_zoom_in": lambda _c=False: self.step_zoom(1),
            "act_zoom_out": lambda _c=False: self.step_zoom(-1),
            "act_zoom_fit": lambda _c=False: self.set_zoom(100),
            "act_zoom_100": lambda _c=False: self.set_zoom(100),
            "act_toggle_dock_project": h._on_toggle_left_dock,
            "act_toggle_dock_hud": h._on_toggle_right_dock,
            "act_reset_layout": h._reset_layout,
            "act_format_active": lambda _c=False: notice(tr("menu_view_format_active")),
            "act_theme_light": lambda _c=False: h.set_theme("light"),
            "act_theme_dark": lambda _c=False: h.set_theme("dark"),
            "act_lang_en": lambda _c=False: h.set_language_code("en"),
            "act_lang_es": lambda _c=False: h.set_language_code("es"),
            "act_define_variable": lambda _c=False: h._guarded_spec_action("menu_tree_define_variable"),
            "act_advanced_options": lambda _c=False: h._guarded_spec_action("menu_tree_advanced_options"),
            "act_train_grow": lambda _c=False: notice(tr("menu_model_train")),
            "act_evaluate_oos": h._on_evaluate_oos,
            "act_view_cv": lambda _c=False: (h._workspace.select_subtab(2), notice(tr("cv_report_title"))),
            "act_prune_tree": lambda _c=False: notice(tr("prune_dialog_title")),
            "act_univariate": lambda _c=False: notice(tr("univariate_title")),
            "act_load_oot": lambda _c=False: notice(tr_term("act_oot", self._mode)),
            "act_batch_scoring": lambda _c=False: notice(tr_term("act_batch", self._mode)),
            "act_champion_challenger": lambda _c=False: notice(tr_term("act_cc", self._mode)),
            "act_ecl": lambda _c=False: notice(
                tr("ecl_dlg_title" if self._mode == "BANKING" else "ecl_disabled_custom_tooltip")
            ),
            "act_view_audit_trail": lambda _c=False: notice(tr_term("act_audit_trail", self._mode)),
            "act_window_split": h._on_toggle_split_view,
            "act_window_close_tab": h._on_close_active_tab,
            "act_window_close_others": h._on_close_other_tabs,
            "act_window_next_tab": lambda _c=False: h._workspace.step_tree_tab(1),
            "act_window_prev_tab": lambda _c=False: h._workspace.step_tree_tab(-1),
            "act_shortcuts_help": lambda _c=False: notice(tr("msg_shortcuts_summary")),
            "act_governance_guide": self.show_governance_guide,
            "act_about": lambda _c=False: notice(tr("about_title")),
            "act_cycle_focus": self._cycle_focus,
        }
        for aid in EXPORT_ACTION_IDS:
            slots[aid] = lambda _c=False, t=aid: notice(self._registry[t].text())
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
        self._host._show_status_message(
            f"{tr('gov_pill_banking')} / {tr('gov_pill_research')} / {tr('gov_pill_custom')}"
        )

    def set_orientation(self, orient: str) -> None:
        self._orientation = orient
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
        self._host._show_status_message(tr("msg_zoom_fmt").format(pct=self._zoom_pct))

    def _register_actions(self, initial_theme: str) -> None:
        reg = self._registry
        slots = self._build_slots()
        self._sample_group = QActionGroup(self._window)
        self._orient_group = QActionGroup(self._window)
        self._theme_group = QActionGroup(self._window)
        self._lang_group = QActionGroup(self._window)
        for grp in (self._sample_group, self._orient_group, self._theme_group, self._lang_group):
            grp.setExclusive(True)

        groups = {
            "act_sample_train": self._sample_group, "act_sample_test": self._sample_group,
            "act_sample_oot": self._sample_group, "act_orient_td": self._orient_group,
            "act_orient_lr": self._orient_group, "act_orient_rl": self._orient_group,
            "act_theme_light": self._theme_group, "act_theme_dark": self._theme_group,
            "act_lang_en": self._lang_group, "act_lang_es": self._lang_group,
        }
        window_bound = set(SUBTAB_ACTION_IDS) | {"act_cycle_focus"}
        for spec in STANDARD_SHELL_SPECS:
            act = reg.register(spec, slot=slots[spec.action_id], group=groups.get(spec.action_id))
            if spec.action_id in window_bound:
                self._window.addAction(act)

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

        self._menu_file = mb.addMenu("")
        self._menu_file.setObjectName("menu_file")
        _populate_menu(self._menu_file, reg, (
            "act_new_project", "act_open_project", "act_save_project",
            "act_save_project_as", None, "act_open_dataset", "act_new_tree", None,
        ))
        self._menu_export = self._menu_file.addMenu("")
        self._menu_export.setObjectName("menu_export")
        _populate_menu(self._menu_export, reg, EXPORT_ACTION_IDS)
        _populate_menu(self._menu_file, reg, (None, "act_revert_project", None, "act_exit"))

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
        self._menu_view.setObjectName("menu_view")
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

        self._menu_tree = mb.addMenu("")
        self._menu_tree.setObjectName("menu_tree")
        _populate_menu(self._menu_tree, reg, (
            "act_define_variable", "act_advanced_options", None,
            "act_train_grow", "act_evaluate_oos", "act_view_cv", "act_prune_tree",
        ))
        self._menu_validation = mb.addMenu("")
        self._menu_validation.setObjectName("menu_validation")
        _populate_menu(self._menu_validation, reg, (
            "act_univariate", None, "act_load_oot", "act_batch_scoring",
            "act_champion_challenger", None, "act_ecl", None, "act_view_audit_trail",
        ))
        self._menu_window = mb.addMenu("")
        self._menu_window.setObjectName("menu_window")
        _populate_menu(self._menu_window, reg, (
            "act_window_split", "act_window_close_tab", "act_window_close_others",
            "act_window_next_tab", "act_window_prev_tab", "act_reset_layout", None,
        ))
        self._menu_help = mb.addMenu("")
        self._menu_help.setObjectName("menu_help")
        _populate_menu(self._menu_help, reg, (
            "act_shortcuts_help", "act_governance_guide", None, "act_about",
        ))

    def _build_toolbar(self, initial_mode: str) -> None:
        reg = self._registry
        tb = QToolBar("Main", self._window)
        tb.setObjectName("mainToolbar")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setFixedHeight(30)
        tb.setIconSize(QSize(16, 16))
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)

        _populate_menu_tb = (
            "act_open_dataset", "act_new_tree", "act_save_project", None,
            "act_train_grow", "act_evaluate_oos", "act_prune_tree", None,
        )
        for item in _populate_menu_tb:
            tb.addSeparator() if item is None else tb.addAction(reg[item])

        tb.addAction(reg["act_zoom_out"])
        self._zoom_combo = QComboBox(tb)
        self._zoom_combo.setObjectName("zoomCombo")
        self._zoom_combo.setFixedWidth(74)
        self._zoom_combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._populate_zoom_combo(self._zoom_pct)
        self._zoom_combo.currentIndexChanged.connect(self._on_zoom_index_changed)
        tb.addWidget(self._zoom_combo)
        for aid in ("act_zoom_in", "act_zoom_fit", "act_find_node"):
            tb.addAction(reg[aid])
        tb.addSeparator()
        for aid in ("act_toggle_dock_project", "act_toggle_dock_hud", "act_window_split"):
            tb.addAction(reg[aid])

        spacer = QWidget(tb)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)

        self._toolbar_sample_chip = QLabel(tb)
        self._toolbar_sample_chip.setObjectName("sampleLockChip")
        self._toolbar_sample_chip_action = tb.addWidget(self._toolbar_sample_chip)
        self._toolbar_sample_chip_action.setVisible(False)
        self._toolbar_sample_chip.setVisible(False)

        self._toolbar_gov_pill = QLabel(tb)
        self._toolbar_gov_pill.setObjectName("toolbarGovPill")
        self._toolbar_gov_pill.setProperty("governanceMode", initial_mode)
        self._toolbar_gov_pill_action = tb.addWidget(self._toolbar_gov_pill)
        self._toolbar_gov_pill_action.setVisible(False)
        self._toolbar_gov_pill.setVisible(False)
        self._toolbar = tb
        self._window.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)

    def _populate_zoom_combo(self, current_pct: int) -> None:
        self._suppress_zoom_signal = True
        try:
            self._zoom_combo.clear()
            for pct in ZOOM_PRESETS:
                self._zoom_combo.addItem(f"{pct}%", pct)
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
            self._zoom_combo.setItemText(custom_idx, f"{pct}%")
            self._zoom_combo.setCurrentIndex(custom_idx)
        else:
            self._zoom_combo.insertItem(0, f"{pct}%", _CUSTOM_TAG)
            self._zoom_combo.setCurrentIndex(0)

    def sync_zoom_combo(self, pct: int) -> None:
        self._suppress_zoom_signal = True
        try:
            self._apply_zoom_combo_value(pct)
        finally:
            self._suppress_zoom_signal = False

    def _on_zoom_index_changed(self, index: int) -> None:
        if self._suppress_zoom_signal or index < 0:
            return
        data = self._zoom_combo.itemData(index)
        if data == _FIT_TAG:
            self.set_zoom(100)
        elif isinstance(data, int):
            self.set_zoom(data)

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
            act.setCheckable(True)
            act.setChecked(dto.tree_id == active_id)
            act.triggered.connect(lambda _c=False, tid=dto.tree_id: on_select_tree(tid))
            self._menu_window.addAction(act)
            self._window_tree_actions.append(act)

    def set_governance_pill_visible(self, visible: bool) -> None:
        self._governance_active = bool(visible)
        self._toolbar_gov_pill_action.setVisible(visible)
        self._toolbar_gov_pill.setVisible(visible)
        eff_mode = self._mode if self._governance_active else "RESEARCH"
        self._menu_validation.setTitle(_qt_label(tr_term("menu_validation", eff_mode)))

    def sync_context(self, ctx: ActionContext, *, tree_count: int) -> None:
        self._mode = ctx.governance_mode
        self._registry.refresh(ctx, tree_count=tree_count)
        eff_mode = self._mode if self._governance_active else "RESEARCH"
        self._menu_validation.setTitle(_qt_label(tr_term("menu_validation", eff_mode)))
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
            (self._menu_export, "menu_file_export"),
            (self._menu_select_term, "menu_edit_select_terminal"),
            (self._menu_sample, "menu_view_sample"),
            (self._menu_orient, "menu_view_orientation"),
            (self._menu_zoom, "menu_view_zoom"),
            (self._menu_panels, "menu_view_panels"),
            (self._menu_theme, "menu_view_theme"),
            (self._menu_lang, "menu_view_language"),
        ):
            sub.setTitle(_qt_label(tr(key)))
        eff_mode = mode if self._governance_active else "RESEARCH"
        self._menu_validation.setTitle(_qt_label(tr_term("menu_validation", eff_mode)))
        self._populate_zoom_combo(self._zoom_pct)
        lang = get_language()
        self._registry["act_lang_en"].setChecked(lang == "en")
        self._registry["act_lang_es"].setChecked(lang == "es")
        self._registry.retranslate(mode)
