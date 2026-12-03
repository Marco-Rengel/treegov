"""Central multi-tree workspace, clean Empty States, and 5-slot StatusBar (Layer L3).

Architectural contract (docs/8.0.b sections 3.1-3.3, BR-04):
- Hosts contextual banners (``#customGovernanceBanner``, ``#sampleLockBanner``),
  North multi-tree tabs (``#treeWorkspaceTabs``), optional Split Side-by-Side
  pane (``#splitComparePane``), and 5 South analytical sub-views (``#analysisSubTabs``).
- Every South sub-view is a ``QStackedWidget`` with Page 0 = clean themed
  Empty State card (``#emptyStateCard``) and Page 1 = live content surface.
- Hosts the 5-slot ``QStatusBar#workbenchStatusBar`` with 100% localized EN/ES text.
- Zero ``backend_v3`` / ``numpy`` / ``pandas`` / ``scipy`` imports, zero inline hex.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QStackedWidget,
    QStatusBar, QTableView, QTableWidget, QTableWidgetItem, QTabWidget,
    QToolButton, QVBoxLayout, QWidget,
)

from frontend_v3._shell_menus import _qt_label
from frontend_v3.clipboard_utils import copy_table_to_tsv, install_table_copy_shortcut
from frontend_v3.i18n import get_language, tr, tr_term
from frontend_v3.icons import load_icon
from frontend_v3.view_models import (
    ActionContext, DataPageDTO, GainsRisksSnapshotDTO, GovernanceStamp,
    NodeViewDTO, ProjectTreeSummaryDTO, RulesViewDTO, SummaryDTO,
    TaskProgressDTO, TreeViewSnapshot,
)

__all__ = ["ShellWorkspace"]

_PILL_KEY_BY_MODE: dict[str, str] = {
    "BANKING": "gov_pill_banking",
    "RESEARCH": "gov_pill_research",
    "CUSTOM": "gov_pill_custom",
}

_EMPTY_SPEC_KEYS: tuple[tuple[str, str, str], ...] = (
    ("treeSubStack", "empty_tree_title", "empty_tree_hint"),
    ("summarySubStack", "empty_summary_title", "empty_summary_hint"),
    ("gainsSubStack", "empty_gains_title", "empty_gains_hint"),
    ("rulesSubStack", "empty_rules_title", "empty_rules_hint"),
    ("dataSubStack", "empty_data_title", "empty_data_hint"),
)


def _repolish(widget: QWidget) -> None:
    if (st := widget.style()) is not None:
        st.unpolish(widget)
        st.polish(widget)
    widget.update()


def _make_readonly_table(object_name: str, cols: int = 0) -> QTableWidget:
    tbl = QTableWidget(0, cols)
    tbl.setObjectName(object_name)
    tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    install_table_copy_shortcut(tbl)
    return tbl


def _populate_table(
    table: QTableWidget, headers: Sequence[str], rows: Sequence[Sequence[object]]
) -> None:
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(list(headers))
    table.setRowCount(len(rows))
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            table.setItem(r_idx, c_idx, QTableWidgetItem("" if val is None else str(val)))


def _make_banner(parent: QWidget, object_name: str) -> tuple[QFrame, QHBoxLayout, QLabel, QLabel]:
    frame = QFrame(parent)
    frame.setObjectName(object_name)
    lay = QHBoxLayout(frame)
    lay.setContentsMargins(8, 2, 8, 2)
    lay.setSpacing(6)
    icon_lbl, text_lbl = QLabel(), QLabel()
    text_lbl.setWordWrap(True)
    lay.addWidget(icon_lbl, 0)
    lay.addWidget(text_lbl, 1)
    frame.setVisible(False)
    return frame, lay, icon_lbl, text_lbl


def _named_label(object_name: str) -> QLabel:
    lbl = QLabel()
    lbl.setObjectName(object_name)
    return lbl


def _make_empty_page(title_key: str, hint_key: str, parent: QWidget) -> tuple[QWidget, Callable[[], None]]:
    page = QWidget(parent)
    outer = QVBoxLayout(page)
    outer.setContentsMargins(24, 24, 24, 24)
    outer.addStretch(1)
    row = QHBoxLayout()
    row.addStretch(1)
    card = QFrame(page)
    card.setObjectName("emptyStateCard")
    card.setMaximumWidth(460)
    card_lay = QVBoxLayout(card)
    card_lay.setContentsMargins(28, 22, 28, 22)
    card_lay.setSpacing(8)
    lbl_brand = _named_label("emptyStateBrand")
    lbl_title = _named_label("emptyStateTitle")
    lbl_hint = _named_label("emptyStateHint")
    for lbl in (lbl_brand, lbl_title, lbl_hint):
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setWordWrap(True)
        card_lay.addWidget(lbl)
    row.addWidget(card)
    row.addStretch(1)
    outer.addLayout(row)
    outer.addStretch(1)

    def _retranslate() -> None:
        lbl_brand.setText(tr("empty_brand_title"))
        lbl_title.setText(tr(title_key))
        lbl_hint.setText(tr(hint_key))

    return page, _retranslate


class ShellWorkspace:
    """Central multi-tree workspace, 5 stacked South sub-views, and StatusBar."""

    def __init__(
        self, window: QMainWindow, *, initial_mode: str,
        on_governance_guide: Callable[[], None],
        on_tree_selected: Callable[[str], None],
        on_tree_close_requested: Callable[[str], None],
        on_node_selected: Callable[[NodeViewDTO], None],
        on_cancel_task: Callable[[str], None],
    ) -> None:
        self._window = window
        self._on_tree_selected, self._on_tree_close_requested = on_tree_selected, on_tree_close_requested
        self._on_node_selected, self._on_cancel_task = on_node_selected, on_cancel_task
        self._active_task_id: str | None = None
        self._tab_tree_ids: list[str] = []
        self._suppress_tab_sync: bool = False
        self._node_map: dict[int, NodeViewDTO] = {}
        self._empty_retranslators: list[Callable[[], None]] = []
        self._stacks: list[QStackedWidget] = []
        self._build_central(on_governance_guide)
        self._build_statusbar(initial_mode)

    @property
    def analysis_subtabs(self) -> QTabWidget: return self._analysis_subtabs

    @property
    def tree_tabs(self) -> QTabWidget: return self._tree_tabs

    @property
    def split_pane(self) -> QFrame: return self._split_pane

    def _build_central(self, on_governance_guide: Callable[[], None]) -> None:
        central = QWidget(self._window)
        central.setObjectName("centralHost")
        root = QVBoxLayout(central)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        self._custom_banner, cb_lay, self._lbl_custom_icon, self._lbl_custom_text = _make_banner(
            central, "customGovernanceBanner"
        )
        self._btn_custom_details = QPushButton()
        self._btn_custom_details.setObjectName("btnCustomBannerDetails")
        self._btn_custom_details.clicked.connect(on_governance_guide)
        cb_lay.addWidget(self._btn_custom_details, 0)
        root.addWidget(self._custom_banner)

        self._sample_lock_banner, _, self._lbl_lock_icon, self._lbl_lock_text = _make_banner(
            central, "sampleLockBanner"
        )
        root.addWidget(self._sample_lock_banner)

        self._workspace_splitter = QSplitter(Qt.Orientation.Horizontal, central)
        self._workspace_splitter.setObjectName("workspaceSplitter")
        primary_pane = QWidget(self._workspace_splitter)
        primary_lay = QVBoxLayout(primary_pane)
        primary_lay.setContentsMargins(0, 0, 0, 0)
        primary_lay.setSpacing(0)

        self._tree_tabs = QTabWidget(primary_pane)
        self._tree_tabs.setObjectName("treeWorkspaceTabs")
        self._tree_tabs.setTabPosition(QTabWidget.TabPosition.North)
        self._tree_tabs.setTabsClosable(True)
        self._tree_tabs.setMovable(True)
        self._tree_tabs.setMaximumHeight(34)
        self._tree_tabs.currentChanged.connect(self._on_tree_tab_changed)
        self._tree_tabs.tabCloseRequested.connect(self._on_tree_tab_close)
        primary_lay.addWidget(self._tree_tabs, 0)

        self._analysis_subtabs = QTabWidget(primary_pane)
        self._analysis_subtabs.setObjectName("analysisSubTabs")
        self._analysis_subtabs.setTabPosition(QTabWidget.TabPosition.South)

        self._tree_surface = QWidget()
        ts_lay = QVBoxLayout(self._tree_surface)
        self._lbl_tree_header = QLabel()
        self._lbl_tree_header.setProperty("role", "secondary")
        ts_lay.addWidget(self._lbl_tree_header)
        self._tree_nodes_table = _make_readonly_table("treeNodesSurface", 5)
        self._tree_nodes_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tree_nodes_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tree_nodes_table.itemSelectionChanged.connect(self._on_node_row_selected)
        ts_lay.addWidget(self._tree_nodes_table, 1)

        self._summary_table = _make_readonly_table("summarySurface", 2)
        self._gains_table = _make_readonly_table("gainsRisksSurface", 0)
        self._rules_view = QPlainTextEdit()
        self._rules_view.setObjectName("rulesCodeView")
        self._rules_view.setReadOnly(True)
        self._data_table = _make_readonly_table("dataViewerSurface", 0)

        live_widgets = (
            self._tree_surface, self._summary_table, self._gains_table,
            self._rules_view, self._data_table,
        )
        for (sname, tkey, hkey), widget in zip(_EMPTY_SPEC_KEYS, live_widgets, strict=True):
            stack = QStackedWidget()
            stack.setObjectName(sname)
            page, retranslator = _make_empty_page(tkey, hkey, stack)
            stack.addWidget(page)
            stack.addWidget(widget)
            stack.setCurrentIndex(0)
            self._empty_retranslators.append(retranslator)
            self._stacks.append(stack)
            self._analysis_subtabs.addTab(stack, "")

        primary_lay.addWidget(self._analysis_subtabs, 1)
        self._workspace_splitter.addWidget(primary_pane)

        self._split_pane = QFrame(self._workspace_splitter)
        self._split_pane.setObjectName("splitComparePane")
        sp_lay = QVBoxLayout(self._split_pane)
        self._lbl_split_title = _named_label("panelTitle")
        self._lbl_split_body = QLabel()
        self._lbl_split_body.setWordWrap(True)
        sp_lay.addWidget(self._lbl_split_title)
        sp_lay.addWidget(self._lbl_split_body, 1)
        self._split_pane.setVisible(False)
        self._workspace_splitter.addWidget(self._split_pane)
        self._workspace_splitter.setStretchFactor(0, 3)
        self._workspace_splitter.setStretchFactor(1, 2)
        root.addWidget(self._workspace_splitter, 1)
        self._window.setCentralWidget(central)

    def _build_statusbar(self, initial_mode: str) -> None:
        sb = QStatusBar(self._window)
        sb.setObjectName("workbenchStatusBar")
        self._window.setStatusBar(sb)

        self._status_flow = _named_label("statusFlowLabel")
        sb.addWidget(self._status_flow, 1)
        self._status_sample = _named_label("statusSampleLabel")
        sb.addPermanentWidget(self._status_sample)

        self._status_progress_host = QWidget(sb)
        self._status_progress_host.setObjectName("statusProgressHost")
        prog_lay = QHBoxLayout(self._status_progress_host)
        prog_lay.setContentsMargins(4, 0, 4, 0)
        prog_lay.setSpacing(4)
        self._status_task_label = _named_label("statusTaskLabel")
        self._status_progress_bar = QProgressBar()
        self._status_progress_bar.setFixedSize(100, 12)
        self._status_progress_bar.setTextVisible(False)
        self._status_progress_bar.setVisible(False)
        self._btn_cancel_task = QToolButton()
        self._btn_cancel_task.setText("×")
        self._btn_cancel_task.setVisible(False)
        self._btn_cancel_task.clicked.connect(self._cancel_running_task)
        for w in (self._status_task_label, self._status_progress_bar, self._btn_cancel_task):
            prog_lay.addWidget(w)
        sb.addPermanentWidget(self._status_progress_host)

        self._status_gov_pill = _named_label("statusGovernancePill")
        self._status_gov_pill.setProperty("governanceMode", initial_mode)
        sb.addPermanentWidget(self._status_gov_pill)
        self._status_summary = _named_label("statusSummaryLabel")
        sb.addPermanentWidget(self._status_summary)

    def set_governance_pill_visible(self, visible: bool) -> None:
        self._status_gov_pill.setVisible(visible)

    def sync_context(
        self, ctx: ActionContext, *, stamp: GovernanceStamp | None, tree_count: int, theme: str
    ) -> None:
        mode = ctx.governance_mode
        is_custom = mode == "CUSTOM"
        if is_custom:
            inv = ", ".join(stamp.relaxed_invariants) if stamp and stamp.relaxed_invariants else "custom_parameters"
            self._lbl_custom_text.setText(tr("banner_custom_body").format(invariants=inv))
        self._custom_banner.setVisible(is_custom)

        sample_locked = ctx.active_sample in {"Testing", "OOT"}
        self._sample_lock_banner.setVisible(sample_locked)
        if sample_locked:
            sample_label = tr("sample_lock_testing" if ctx.active_sample == "Testing" else "sample_lock_oot")
            self._lbl_lock_text.setText(tr("sample_lock_banner").format(sample=sample_label))
            self._status_sample.setText(sample_label)
        else:
            self._status_sample.setText(tr("menu_view_sample_train"))

        self._status_gov_pill.setText(tr(_PILL_KEY_BY_MODE.get(mode, "gov_pill_custom")))
        self._status_gov_pill.setProperty("governanceMode", mode)
        _repolish(self._status_gov_pill)

        self._status_flow.setText(tr("status_session_fmt").format(state=ctx.flow_state))
        theme_label = tr("menu_view_theme_light" if theme == "light" else "menu_view_theme_dark")
        self._status_summary.setText(
            f"{tr('status_trees_count').format(n=tree_count)} | {get_language().upper()} · {theme_label}"
        )

    def rebuild_tree_tabs(
        self, summaries: tuple[ProjectTreeSummaryDTO, ...], active_id: str | None
    ) -> None:
        self._suppress_tab_sync = True
        try:
            self._tree_tabs.clear()
            self._tab_tree_ids.clear()
            bmap = {"BANKING": "gov_badge_banking", "RESEARCH": "gov_badge_research"}
            for dto in summaries:
                badge = tr(bmap.get(dto.governance_mode, "gov_badge_custom"))
                idx = self._tree_tabs.addTab(QWidget(), _qt_label(f"{dto.name} [{badge}]{' *' if dto.is_dirty else ''}"))
                self._tree_tabs.setTabToolTip(idx, f"{dto.name} ({dto.governance_mode})")
                self._tab_tree_ids.append(dto.tree_id)
            if active_id in self._tab_tree_ids:
                self._tree_tabs.setCurrentIndex(self._tab_tree_ids.index(active_id))
        finally:
            self._suppress_tab_sync = False

    def select_active_tree_tab(self, tree_id: str) -> None:
        if tree_id in self._tab_tree_ids:
            self._suppress_tab_sync = True
            try:
                self._tree_tabs.setCurrentIndex(self._tab_tree_ids.index(tree_id))
            finally:
                self._suppress_tab_sync = False

    def step_tree_tab(self, delta: int) -> None:
        if self._tree_tabs.count() >= 2:
            self._tree_tabs.setCurrentIndex((self._tree_tabs.currentIndex() + delta) % self._tree_tabs.count())

    def select_subtab(self, index: int) -> None:
        if 0 <= index < self._analysis_subtabs.count():
            self._analysis_subtabs.setCurrentIndex(index)

    def copy_focused_table(self) -> bool:
        f = QApplication.focusWidget()
        return isinstance(f, (QTableWidget, QTableView)) and copy_table_to_tsv(f)

    def refresh_split_pane(
        self, enabled: bool, summaries: tuple[ProjectTreeSummaryDTO, ...], active_id: str | None
    ) -> None:
        self._split_pane.setVisible(enabled)
        if not enabled:
            return
        others = [dto for dto in summaries if dto.tree_id != active_id]
        if not others:
            self._lbl_split_title.setText(tr("menu_window_split_side_by_side"))
            self._lbl_split_body.setText(tr("split_empty_hint"))
            return
        other = others[0]
        self._lbl_split_title.setText(f"{other.name} ({other.governance_mode})")
        self._lbl_split_body.setText(tr("split_summary_fmt").format(
            engine=other.engine or tr("explorer_status_draft"),
            state=other.flow_state, nodes=other.n_nodes, leaves=other.n_leaves,
            fp=other.params_fingerprint or tr("summary_none"),
        ))

    def clear_model_views(self) -> None:
        self._node_map.clear()
        for tbl in (self._tree_nodes_table, self._summary_table, self._gains_table):
            tbl.setRowCount(0)
        self._rules_view.clear()
        for idx in (0, 1, 2, 3):
            self._stacks[idx].setCurrentIndex(0)

    def clear_data_view(self) -> None:
        self._data_table.setRowCount(0)
        self._data_table.setColumnCount(0)
        self._stacks[4].setCurrentIndex(0)

    def clear_selection(self) -> None: self._tree_nodes_table.clearSelection()

    def render_tree_snapshot(self, snap: TreeViewSnapshot) -> NodeViewDTO | None:
        if not snap.nodes:
            self._stacks[0].setCurrentIndex(0)
            return None
        self._node_map = {node.node_id: node for node in snap.nodes}
        self._lbl_tree_header.setText(
            f"{snap.tree_name} · {snap.method} · {len(snap.nodes)} {tr('tree_hdr_nodes')} · "
            f"{snap.active_sample} · {snap.stamp.params_fingerprint}"
        )
        self._tree_nodes_table.setRowCount(len(snap.nodes))
        self._tree_nodes_table.setHorizontalHeaderLabels([
            tr("tree_col_node"), tr("tree_col_depth"), tr("tree_col_n"),
            tr_term("bad_rate", snap.stamp.governance_mode), tr("tree_col_split_leaf"),
        ])
        for row_idx, node in enumerate(snap.nodes):
            idx = node.target_class_index
            rate = node.event_rates[idx] if 0 <= idx < len(node.event_rates) else 0.0
            detail = node.split_feature or node.leaf_reason or tr("tree_leaf_default")
            vals = (str(node.node_id), str(node.depth), str(node.n), f"{rate * 100.0:.2f}%", detail)
            for col_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if col_idx == 0:
                    item.setData(Qt.ItemDataRole.UserRole, node.node_id)
                self._tree_nodes_table.setItem(row_idx, col_idx, item)
        self._stacks[0].setCurrentIndex(1)
        return snap.nodes[0]

    def render_summary(self, dto: SummaryDTO) -> None:
        rows = (
            list(dto.dataset_info) + list(dto.model_params)
            + list(dto.validation_info) + list(dto.governance_audit)
        )
        self._stacks[1].setCurrentIndex(1 if rows else 0)
        if rows:
            _populate_table(self._summary_table, [tr("summary_col_field"), tr("summary_col_value")], rows)

    def render_gains_risks(self, dto: GainsRisksSnapshotDTO) -> None:
        self._stacks[2].setCurrentIndex(1 if dto.gains_columns else 0)
        if dto.gains_columns:
            _populate_table(self._gains_table, dto.gains_columns, dto.gains_rows)

    def render_rules(self, dto: RulesViewDTO) -> None:
        has_code = bool(dto.raw_code.strip())
        self._stacks[3].setCurrentIndex(1 if has_code else 0)
        if has_code:
            self._rules_view.setPlainText(dto.raw_code)

    def render_data_page(self, page: DataPageDTO) -> None:
        self._stacks[4].setCurrentIndex(1 if page.columns else 0)
        if page.columns:
            _populate_table(self._data_table, page.columns, page.rows)

    def on_task_started(self, progress: object) -> None:
        if isinstance(progress, TaskProgressDTO):
            self._active_task_id = progress.task_id
            self._status_task_label.setText(progress.operation_key)
            self._status_progress_bar.setRange(0, 0)
            self._status_progress_bar.setVisible(True)
            self._btn_cancel_task.setVisible(progress.cancellable)

    def on_task_progress(self, progress: object) -> None:
        if isinstance(progress, TaskProgressDTO):
            self._status_task_label.setText(progress.phase_label)
            if progress.percent is not None:
                self._status_progress_bar.setRange(0, 100)
                self._status_progress_bar.setValue(progress.percent)

    def on_task_finished(self, *_args: object) -> None:
        self._active_task_id = None
        self._status_progress_bar.setVisible(False)
        self._btn_cancel_task.setVisible(False)
        self._status_task_label.setText(tr("status_ready"))

    def _cancel_running_task(self) -> None:
        if self._active_task_id is not None:
            self._on_cancel_task(self._active_task_id)

    def retheme(self, theme: str) -> None:
        self._lbl_custom_icon.setPixmap(load_icon("gov-custom", theme=theme, color_token="MODE_CUSTOM_FG").pixmap(16, 16))
        self._lbl_lock_icon.setPixmap(load_icon("sample-lock", theme=theme, color_token="SAMPLE_LOCK_FG").pixmap(16, 16))

    def retranslate(self, mode: str) -> None:
        self._btn_custom_details.setText(tr("banner_custom_details"))
        self._status_task_label.setText(tr("status_ready"))
        for fn in self._empty_retranslators:
            fn()
        self._tree_nodes_table.setHorizontalHeaderLabels([
            tr("tree_col_node"), tr("tree_col_depth"), tr("tree_col_n"),
            tr_term("bad_rate", mode), tr("tree_col_split_leaf"),
        ])
        self._summary_table.setHorizontalHeaderLabels([tr("summary_col_field"), tr("summary_col_value")])
        for idx, key in enumerate(("tab_tree", "tab_summary", "tab_gains_risks", "tab_rules", "tab_data_viewer")):
            self._analysis_subtabs.setTabText(idx, _qt_label(tr(key)))

    def _on_node_row_selected(self) -> None:
        items = self._tree_nodes_table.selectedItems()
        nid = items[0].data(Qt.ItemDataRole.UserRole) if items else None
        if isinstance(nid, int) and nid in self._node_map:
            self._on_node_selected(self._node_map[nid])

    def _on_tree_tab_changed(self, index: int) -> None:
        if not self._suppress_tab_sync and 0 <= index < len(self._tab_tree_ids):
            self._on_tree_selected(self._tab_tree_ids[index])

    def _on_tree_tab_close(self, index: int) -> None:
        if 0 <= index < len(self._tab_tree_ids):
            self._on_tree_close_requested(self._tab_tree_ids[index])
