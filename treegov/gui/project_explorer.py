"""Multi-tree Project Explorer dock widget and inline rename validator (Layer L3).

Architectural contract (docs/8.0.b section 3.1-3.2, docs/8.0.c section 7.1):
- Consumes strictly ``tuple[ProjectTreeSummaryDTO, ...]`` from Layer L1.
- Enforces REM-03 inline rename validation via ``TreeNameValidatorDelegate``:
  rejects empty, whitespace-only, overly long (>120 chars), or case-insensitive
  duplicate names, reverting atomically and emitting ``validation_error(str)``.
- Renders a clean hierarchical view (hidden header bar by default):
  ``-- No Project`` / ``-- Sin proyecto`` when empty, or ``Project`` / ``Proyecto``
  root with ``Name [B|R|C⚠]`` child rows and concise localized status.
- Emits pure intent signals without mutating ``Session`` or importing ``treegov.core``.
- Detaches ``language_bus`` idempotently on close (MAY-04).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from PySide6.QtCore import QModelIndex, QPoint, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QKeySequence,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QStyledItemDelegate,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import ProjectTreeSummaryDTO

__all__ = [
    "GOV_MODE_ROLE",
    "ProjectExplorerWidget",
    "TREE_ID_ROLE",
    "TREE_NAME_ROLE",
    "TreeNameValidatorDelegate",
]

_DEFAULT_THEME: str = available_themes()[0]
_MAX_TREE_NAME_LEN: int = 120
_UNSET: object = object()
_DEFAULT_TREE_NAME_RE = re.compile(r"^(?:Tree|Árbol)\s+(\d+)$")


def _localize_default_tree_name(name: str) -> str:
    """Re-localize default generic tree titles (Tree N <-> Árbol N) to active language."""
    match = _DEFAULT_TREE_NAME_RE.match(name.strip())
    if match is None:
        return name
    return tr("default_tree_name_fmt").format(n=int(match.group(1)))

TREE_ID_ROLE: int = int(Qt.ItemDataRole.UserRole) + 1
TREE_NAME_ROLE: int = int(Qt.ItemDataRole.UserRole) + 2
GOV_MODE_ROLE: int = int(Qt.ItemDataRole.UserRole) + 3
TREE_ENGINE_ROLE: int = int(Qt.ItemDataRole.UserRole) + 4
TREE_TRAINED_ROLE: int = int(Qt.ItemDataRole.UserRole) + 5
PROJECT_ROOT_ROLE: int = int(Qt.ItemDataRole.UserRole) + 6

_UNTRAINED_FLOW_STATES: frozenset[str] = frozenset(
    {"EMPTY", "DATA_LOADED", "SPEC_FIXED", "PARTITIONED"}
)

_ENGINE_ICON_MAP: dict[str, str] = {
    "CRT": "engine-crt",
    "CHAID": "engine-chaid",
    "CHAID_EXHAUSTIVE": "engine-chaid-exhaustive",
    "QUEST": "engine-quest",
}

_ENGINE_TAG_MAP: dict[str, str] = {
    "CRT": "C&RT",
    "CHAID": "CHAID",
    "CHAID_EXHAUSTIVE": "Ex-CHAID",
    "QUEST": "QUEST",
}

_GOV_BADGE_KEYS: dict[str, str] = {
    "BANKING": "gov_badge_banking",
    "RESEARCH": "gov_badge_research",
    "CUSTOM": "gov_badge_custom",
}

_GOV_PILL_KEYS: dict[str, str] = {
    "BANKING": "gov_pill_banking",
    "RESEARCH": "gov_pill_research",
    "CUSTOM": "gov_pill_custom",
}


def _compact_engine_tag(engine: object) -> str:
    """Return compact inline engine tag (e.g., C&RT, CHAID, Ex-CHAID, QUEST) or ''."""
    if not isinstance(engine, str):
        return ""
    norm = engine.strip().upper()
    if not norm:
        return ""
    return _ENGINE_TAG_MAP.get(norm, engine.strip())


def _is_trained_summary(dto: ProjectTreeSummaryDTO) -> bool:
    """Return True when the tree summary represents a trained model."""
    return bool(
        _compact_engine_tag(dto.engine)
        and dto.flow_state not in _UNTRAINED_FLOW_STATES
    )


def _format_tree_display(
    name: str,
    mode: object,
    engine: object = "",
    *,
    is_trained: bool | None = None,
) -> str:
    """Format hierarchical tree label ``Name · Engine [B|R|C⚠]`` or ``Name (untrained)``."""
    tag = _compact_engine_tag(engine)
    trained = bool(tag) if is_trained is None else (bool(is_trained) and bool(tag))
    if not trained:
        return f"{name} ({tr('explorer_status_untrained')})"
    core = f"{name} · {tag}"
    if isinstance(mode, str) and mode:
        badge = tr(_GOV_BADGE_KEYS.get(mode, "gov_badge_custom"))
        return f"{core} [{badge}]"
    return core


class TreeNameValidatorDelegate(QStyledItemDelegate):
    """Inline rename delegate enforcing REM-03 uniqueness and non-empty rules."""

    validation_error = Signal(str)
    tree_renamed = Signal(str, str)

    def __init__(
        self,
        existing_names_provider: Callable[[str | None], Sequence[str]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._existing_names_provider = existing_names_provider

    def setEditorData(self, editor: QWidget, index: QModelIndex) -> None:
        """Populate editor with the pure tree name rather than decorated text."""
        raw_name = index.data(TREE_NAME_ROLE)
        if raw_name is None:
            raw_name = index.data(Qt.ItemDataRole.EditRole)
        if isinstance(editor, QLineEdit):
            editor.setText("" if raw_name is None else str(raw_name))
            editor.selectAll()
            return
        super().setEditorData(editor, index)

    def setModelData(
        self,
        editor: QWidget,
        model: QStandardItemModel,
        index: QModelIndex,
    ) -> None:
        """Validate edited name; revert atomically on empty/duplicate input."""
        if not isinstance(editor, QLineEdit):
            super().setModelData(editor, model, index)
            return

        tree_id = index.data(TREE_ID_ROLE)
        previous_raw = index.data(TREE_NAME_ROLE)
        previous_name = (
            str(previous_raw)
            if previous_raw is not None
            else str(index.data(Qt.ItemDataRole.EditRole) or "")
        )
        cleaned = editor.text().strip()

        if not cleaned:
            self._apply_name(model, index, previous_name)
            self.validation_error.emit(tr("explorer_err_empty_name"))
            return

        if len(cleaned) > _MAX_TREE_NAME_LEN:
            self._apply_name(model, index, previous_name)
            self.validation_error.emit(
                tr("explorer_err_max_len").format(max_len=_MAX_TREE_NAME_LEN)
            )
            return

        existing = self._existing_names_provider(
            None if tree_id is None else str(tree_id)
        )
        fold = cleaned.casefold()
        for other in existing:
            if str(other).strip().casefold() == fold:
                self._apply_name(model, index, previous_name)
                self.validation_error.emit(
                    tr("explorer_err_duplicate_name").format(name=cleaned)
                )
                return

        if cleaned == previous_name:
            self._apply_name(model, index, previous_name)
            return

        self._apply_name(model, index, cleaned)
        if tree_id is not None:
            self.tree_renamed.emit(str(tree_id), cleaned)

    @staticmethod
    def _apply_name(
        model: QStandardItemModel,
        index: QModelIndex,
        raw_name: str,
    ) -> None:
        mode = index.data(GOV_MODE_ROLE)
        engine = index.data(TREE_ENGINE_ROLE)
        trained_val = index.data(TREE_TRAINED_ROLE)
        display_text = _format_tree_display(
            raw_name,
            mode,
            engine,
            is_trained=None if trained_val is None else bool(trained_val),
        )
        model.setData(index, display_text, Qt.ItemDataRole.DisplayRole)
        model.setData(index, raw_name, TREE_NAME_ROLE)


class ProjectExplorerWidget(QWidget):
    """Multi-tree explorer widget backed by QTreeView#projectExplorer."""

    tree_selected = Signal(str)
    tree_rename_requested = Signal(str, str)
    tree_duplicate_requested = Signal(str)
    tree_delete_requested = Signal(str)
    new_tree_requested = Signal()
    project_rename_requested = Signal()
    project_save_as_requested = Signal()
    validation_error = Signal(str)

    def __init__(
        self,
        *,
        theme: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        resolved = _DEFAULT_THEME if theme is None else theme
        if resolved not in available_themes():
            raise ValueError(
                f"Unknown theme: {resolved!r} (available: {available_themes()})"
            )
        self._theme: str = resolved
        self._trees: tuple[ProjectTreeSummaryDTO, ...] = ()
        self._active_tree_id: str | None = None
        self._dataset_label: str | None = None
        self._suppress_selection: bool = False
        self._bus_connected: bool = False

        self._build_ui()
        self.retheme(self._theme)
        self.retranslate_ui()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        hdr_frame = QFrame(self)
        hdr_frame.setObjectName("explorerHeaderBar")
        hdr_frame.setFrameShape(QFrame.Shape.NoFrame)
        header = QHBoxLayout(hdr_frame)
        header.setContentsMargins(4, 2, 4, 2)
        header.setSpacing(2)

        self._lbl_title = QLabel(hdr_frame)
        self._lbl_title.setObjectName("panelTitle")
        header.addWidget(self._lbl_title, 1)

        self._btn_new = QToolButton(hdr_frame)
        self._btn_new.setObjectName("btnExplorerNewTree")
        self._btn_new.setAutoRaise(True)
        self._btn_new.setIconSize(QSize(14, 14))
        self._btn_new.setFixedSize(20, 20)
        self._btn_new.clicked.connect(self.new_tree_requested.emit)
        header.addWidget(self._btn_new)

        self._btn_duplicate = QToolButton(hdr_frame)
        self._btn_duplicate.setObjectName("btnExplorerDuplicateTree")
        self._btn_duplicate.setAutoRaise(True)
        self._btn_duplicate.setIconSize(QSize(14, 14))
        self._btn_duplicate.setFixedSize(20, 20)
        self._btn_duplicate.clicked.connect(self._on_duplicate_clicked)
        header.addWidget(self._btn_duplicate)

        self._btn_rename = QToolButton(hdr_frame)
        self._btn_rename.setObjectName("btnExplorerRenameTree")
        self._btn_rename.setAutoRaise(True)
        self._btn_rename.setIconSize(QSize(14, 14))
        self._btn_rename.setFixedSize(20, 20)
        self._btn_rename.clicked.connect(self._on_rename_clicked)
        header.addWidget(self._btn_rename)

        self._btn_delete = QToolButton(hdr_frame)
        self._btn_delete.setObjectName("btnExplorerDeleteTree")
        self._btn_delete.setAutoRaise(True)
        self._btn_delete.setIconSize(QSize(14, 14))
        self._btn_delete.setFixedSize(20, 20)
        self._btn_delete.clicked.connect(self._on_delete_clicked)
        header.addWidget(self._btn_delete)

        root.addWidget(hdr_frame)

        self._model = QStandardItemModel(self)
        self._model.setColumnCount(3)

        self._view = QTreeView(self)
        self._view.setObjectName("projectExplorer")
        self._view.setFrameShape(QFrame.Shape.NoFrame)
        self._view.setModel(self._model)
        self._view.setHeaderHidden(True)
        self._view.setRootIsDecorated(True)
        self._view.setUniformRowHeights(True)
        self._view.setAlternatingRowColors(False)
        self._view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._view.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed)
        self._view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._view.customContextMenuRequested.connect(self._open_context_menu)

        self._delegate = TreeNameValidatorDelegate(
            self._other_tree_names,
            parent=self._view,
        )
        self._delegate.validation_error.connect(self.validation_error.emit)
        self._delegate.tree_renamed.connect(self.tree_rename_requested.emit)
        self._view.setItemDelegateForColumn(0, self._delegate)

        hdr = self._view.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._view.setColumnHidden(1, True)
        self._view.setColumnHidden(2, True)

        self._view.selectionModel().currentChanged.connect(self._on_current_changed)
        root.addWidget(self._view, 1)

        self._act_rename_shortcut = QAction(self)
        self._act_rename_shortcut.setShortcut(QKeySequence("F2"))
        self._act_rename_shortcut.setShortcutContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
        self._act_rename_shortcut.triggered.connect(self._on_rename_clicked)
        self._view.addAction(self._act_rename_shortcut)

        self._update_header_buttons()

    def sizeHint(self) -> QSize:
        """Return compact preferred size to keep the left dock slender."""
        return QSize(180, 240)

    def minimumSizeHint(self) -> QSize:
        """Return compact minimum size hint for left dock layout."""
        return QSize(140, 120)

    @property
    def tree_view(self) -> QTreeView:
        """Return the underlying QTreeView#projectExplorer."""
        return self._view

    @property
    def item_model(self) -> QStandardItemModel:
        """Return the underlying QStandardItemModel."""
        return self._model

    @property
    def delegate(self) -> TreeNameValidatorDelegate:
        """Return the REM-03 TreeNameValidatorDelegate instance."""
        return self._delegate

    def _other_tree_names(self, exclude_tree_id: str | None) -> tuple[str, ...]:
        return tuple(
            dto.name for dto in self._trees if dto.tree_id != exclude_tree_id
        )

    def set_trees(
        self,
        trees: tuple[ProjectTreeSummaryDTO, ...],
        *,
        active_tree_id: str | None = None,
        dataset_label: object = _UNSET,
    ) -> None:
        """Replace displayed trees from immutable ProjectTreeSummaryDTO rows."""
        self._trees = tuple(trees)
        if active_tree_id is not None or not self._trees:
            self._active_tree_id = active_tree_id
        if dataset_label is not _UNSET:
            self._dataset_label = (
                None if dataset_label is None else str(dataset_label)
            )
        self._rebuild_model()

    def _badge_text(self, mode: str) -> str:
        key = _GOV_BADGE_KEYS.get(mode, "gov_badge_custom")
        return tr(key)

    def _mode_tooltip(self, mode: str) -> str:
        key = _GOV_PILL_KEYS.get(mode, "gov_pill_custom")
        return tr(key)

    def _engine_icon_name(self, engine: str) -> str:
        return _ENGINE_ICON_MAP.get(engine.strip().upper(), "new-model")

    def _status_text(self, dto: ProjectTreeSummaryDTO) -> str:
        parts: list[str] = []
        if dto.engine:
            parts.append(dto.engine)
        if dto.flow_state in {"TRAINED", "OOT_READY"} and dto.n_nodes > 0:
            parts.append(f"{dto.n_nodes}N/{dto.n_leaves}L")
        else:
            parts.append(tr("explorer_status_draft"))
        if dto.is_stale_eval:
            parts.append(tr("explorer_status_stale"))
        if dto.is_dirty:
            parts.append("*")
        return " · ".join(parts)

    def _rebuild_model(self) -> None:
        self._suppress_selection = True
        try:
            self._model.removeRows(0, self._model.rowCount())
            if not self._trees:
                empty_item = QStandardItem(tr("explorer_no_project"))
                empty_item.setEditable(False)
                empty_item.setSelectable(False)
                blank_1 = QStandardItem("")
                blank_1.setEditable(False)
                blank_1.setSelectable(False)
                blank_2 = QStandardItem("")
                blank_2.setEditable(False)
                blank_2.setSelectable(False)
                self._model.appendRow([empty_item, blank_1, blank_2])
                self._view.setColumnHidden(1, True)
                self._view.setColumnHidden(2, True)
                return

            proj_word = tr("explorer_root_project")
            root_label = (
                f"{proj_word} · {self._dataset_label}"
                if self._dataset_label
                else proj_word
            )
            root_item = QStandardItem(root_label)
            root_item.setEditable(False)
            root_item.setSelectable(False)
            root_item.setData(True, PROJECT_ROOT_ROLE)
            root_item.setIcon(load_icon("open-project", theme=self._theme))
            root_blank_1 = QStandardItem("")
            root_blank_1.setEditable(False)
            root_blank_1.setSelectable(False)
            root_blank_2 = QStandardItem("")
            root_blank_2.setEditable(False)
            root_blank_2.setSelectable(False)
            self._model.appendRow([root_item, root_blank_1, root_blank_2])

            active_index: QModelIndex | None = None
            for dto in self._trees:
                badge = self._badge_text(dto.governance_mode)
                is_trained = _is_trained_summary(dto)
                disp_name = _localize_default_tree_name(dto.name)
                display_label = _format_tree_display(
                    disp_name,
                    dto.governance_mode,
                    dto.engine,
                    is_trained=is_trained,
                )
                name_item = QStandardItem(display_label)
                name_item.setEditable(True)
                name_item.setData(dto.tree_id, TREE_ID_ROLE)
                name_item.setData(disp_name, TREE_NAME_ROLE)
                name_item.setData(dto.governance_mode, GOV_MODE_ROLE)
                name_item.setData(dto.engine, TREE_ENGINE_ROLE)
                name_item.setData(is_trained, TREE_TRAINED_ROLE)
                name_item.setIcon(
                    load_icon(self._engine_icon_name(dto.engine), theme=self._theme)
                )
                tip_detail = (
                    self._mode_tooltip(dto.governance_mode)
                    if is_trained
                    else tr("explorer_status_untrained")
                )
                name_item.setToolTip(f"{disp_name} ({tip_detail})")

                badge_item = QStandardItem(badge)
                badge_item.setEditable(False)
                badge_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                badge_item.setData(dto.tree_id, TREE_ID_ROLE)
                badge_item.setData(dto.governance_mode, GOV_MODE_ROLE)
                badge_item.setToolTip(self._mode_tooltip(dto.governance_mode))

                meta_item = QStandardItem(self._status_text(dto))
                meta_item.setEditable(False)
                meta_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                meta_item.setData(dto.tree_id, TREE_ID_ROLE)
                if dto.params_fingerprint:
                    meta_item.setToolTip(dto.params_fingerprint)

                root_item.appendRow([name_item, badge_item, meta_item])
                if dto.tree_id == self._active_tree_id:
                    active_index = name_item.index()

            self._view.setColumnHidden(1, True)
            self._view.setColumnHidden(2, True)
            self._view.expandAll()
            if active_index is not None and active_index.isValid():
                self._view.setCurrentIndex(active_index)
        finally:
            self._suppress_selection = False
        self._update_header_buttons()

    def selected_tree_id(self) -> str | None:
        """Return currently selected tree_id, or None."""
        idx = self._view.currentIndex()
        if not idx.isValid():
            return None
        tid = idx.siblingAtColumn(0).data(TREE_ID_ROLE)
        return None if tid is None else str(tid)

    def item_for_tree(self, tree_id: str) -> QStandardItem | None:
        """Return the column-0 QStandardItem for ``tree_id`` if present."""
        if self._model.rowCount() == 0:
            return None
        root_item = self._model.item(0, 0)
        if root_item is None:
            return None
        for row in range(root_item.rowCount()):
            child = root_item.child(row, 0)
            if child is not None and child.data(TREE_ID_ROLE) == tree_id:
                return child
        return None

    def badge_for_tree(self, tree_id: str) -> str:
        """Return the rendered tri-state badge text for ``tree_id``."""
        if self._model.rowCount() == 0:
            return ""
        root_item = self._model.item(0, 0)
        if root_item is None:
            return ""
        for row in range(root_item.rowCount()):
            name_item = root_item.child(row, 0)
            badge_item = root_item.child(row, 1)
            if (
                name_item is not None
                and badge_item is not None
                and name_item.data(TREE_ID_ROLE) == tree_id
            ):
                return badge_item.text()
        return ""

    def start_rename(self, tree_id: str | None = None) -> bool:
        """Begin inline rename for ``tree_id`` (or active selection)."""
        tid = self.selected_tree_id() if tree_id is None else tree_id
        if tid is None:
            return False
        item = self.item_for_tree(tid)
        if item is None:
            return False
        index = item.index()
        self._view.setCurrentIndex(index)
        self._view.edit(index)
        return True

    def _update_header_buttons(self) -> None:
        has_sel = self.selected_tree_id() is not None
        self._btn_duplicate.setEnabled(has_sel)
        self._btn_rename.setEnabled(has_sel)
        self._btn_delete.setEnabled(has_sel)

    def _on_current_changed(
        self, current: QModelIndex, _previous: QModelIndex
    ) -> None:
        self._update_header_buttons()
        if self._suppress_selection or not current.isValid():
            return
        tid = current.siblingAtColumn(0).data(TREE_ID_ROLE)
        if tid is not None:
            self._active_tree_id = str(tid)
            self.tree_selected.emit(str(tid))

    def _on_duplicate_clicked(self) -> None:
        tid = self.selected_tree_id()
        if tid is not None:
            self.tree_duplicate_requested.emit(tid)

    def _on_rename_clicked(self) -> None:
        self.start_rename()

    def _on_delete_clicked(self) -> None:
        tid = self.selected_tree_id()
        if tid is not None:
            self.tree_delete_requested.emit(tid)

    def build_context_menu(self, idx: QModelIndex) -> QMenu:
        """Build localized context menu for Project root, tree row, or empty area."""
        is_project_root = bool(
            idx.isValid() and idx.siblingAtColumn(0).data(PROJECT_ROOT_ROLE)
        )
        tid = (
            idx.siblingAtColumn(0).data(TREE_ID_ROLE)
            if idx.isValid()
            else None
        )
        menu = QMenu(self)
        menu.setObjectName("projectExplorerContextMenu")
        if is_project_root:
            act_ren_proj = menu.addAction(tr("explorer_ctx_rename_project"))
            act_ren_proj.setIcon(load_icon("define-variable", theme=self._theme))
            act_ren_proj.triggered.connect(self.project_rename_requested.emit)
            act_save_as = menu.addAction(tr("explorer_ctx_save_project_as"))
            act_save_as.setIcon(load_icon("save-project", theme=self._theme))
            act_save_as.triggered.connect(self.project_save_as_requested.emit)
            menu.addSeparator()

        act_new = menu.addAction(tr("menu_file_new_tree"))
        act_new.setIcon(load_icon("new-model", theme=self._theme))
        act_new.triggered.connect(self.new_tree_requested.emit)

        if tid is not None:
            tid_s = str(tid)
            menu.addSeparator()
            act_rename = menu.addAction(tr("explorer_ctx_rename"))
            act_rename.triggered.connect(lambda: self.start_rename(tid_s))
            act_dup = menu.addAction(tr("explorer_ctx_duplicate"))
            act_dup.triggered.connect(
                lambda: self.tree_duplicate_requested.emit(tid_s)
            )
            act_del = menu.addAction(tr("explorer_ctx_delete"))
            act_del.triggered.connect(
                lambda: self.tree_delete_requested.emit(tid_s)
            )
        return menu

    def _open_context_menu(self, pos: QPoint) -> None:
        idx = self._view.indexAt(pos)
        menu = self.build_context_menu(idx)
        menu.exec(self._view.viewport().mapToGlobal(pos))

    def retheme(self, theme: str) -> None:
        """Reload all SVG icons against the active palette theme."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self._btn_new.setIcon(load_icon("new-model", theme=self._theme))
        self._btn_duplicate.setIcon(load_icon("copy-tsv", theme=self._theme))
        self._btn_rename.setIcon(load_icon("define-variable", theme=self._theme))
        self._btn_delete.setIcon(load_icon("prune", theme=self._theme))
        self._rebuild_model()

    def retranslate_ui(self, _lang: str | None = None) -> None:
        """Refresh widget headers, tooltips, and tri-state badges."""
        self._lbl_title.setText(tr("panel_left_title"))
        self._model.setHorizontalHeaderLabels(
            [
                tr("explorer_col_tree"),
                tr("explorer_col_mode"),
                tr("explorer_col_status"),
            ]
        )
        self._view.setColumnHidden(1, True)
        self._view.setColumnHidden(2, True)
        self._btn_new.setToolTip(tr("explorer_tip_new_tree"))
        self._btn_duplicate.setToolTip(tr("explorer_tip_duplicate_tree"))
        self._btn_rename.setToolTip(tr("explorer_tip_rename_tree"))
        self._btn_delete.setToolTip(tr("explorer_tip_delete_tree"))
        self._rebuild_model()

    def _on_language_changed(self, lang: str) -> None:
        self.retranslate_ui(lang)

    def _detach_bus(self) -> None:
        """Idempotently detach from language_bus on widget close (MAY-04)."""
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)
