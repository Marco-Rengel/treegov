"""Interactive QGraphicsView tree canvas for TreeGov v2 (Layer L2, DEC-18).

Architectural contract (docs/3.11 §5.2, docs/8.0.c §3, DEC-18, MAY-04):
- Pure Layer L2 QWidget: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors (all scene, edge, and placeholder colors come from
  ``PALETTES[theme]``) and zero hardcoded light icons.
- Deterministic Reingold-Tilford tidy layout (254 px horizontal, 242 px vertical)
  with ``visited`` cycle guard (MAY-04) and orthogonal fork edges with centered
  split captions and edge labels.
- Zoom strictly clamped to [10%, 500%] (0.10..5.00, step x1.15, auto-fit floor
  0.50), emitting ``zoom_changed(int)`` and ``viewport_changed(QRectF, QRectF)``.
- Integrated ``SelectionController`` (symmetric REM-14), ``NodeContextMenu``
  (Zero Simulation BR-09), collapsible ``Find Node`` bar (Ctrl+F), non-truncating
  large-tree banner (>= 200 nodes), ``render_to_image(scale)``, and ``_detach_bus()``.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QCloseEvent,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QShortcut,
    QTextOption,
    QTransform,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.node_context_menu import PruneBranchReasonDialog, build_node_context_menu
from treegov.gui.node_item import NODE_DISPLAY_MODES, NODE_H, NODE_W, NodeItem
from treegov.gui.selection_controller import SelectionController
from treegov.gui.theme import PALETTES, available_themes
from treegov.gui.view_models import NodeViewDTO, TreeViewSnapshot

__all__ = [
    "H_GAP",
    "H_GAP_LR",
    "LARGE_TREE_THRESHOLD",
    "ORIENTATIONS",
    "SCENE_MARGIN",
    "TreeCanvas",
    "V_GAP",
    "V_GAP_LR",
    "ZOOM_FIT_MIN",
    "ZOOM_MAX",
    "ZOOM_MIN",
    "ZOOM_STEP",
    "_CanvasLabelItem",
    "layout_snapshot",
]

ORIENTATIONS: tuple[str, ...] = ("TD", "LR", "RL")
H_GAP: float = 34.0
V_GAP: float = 116.0
H_GAP_LR: float = 180.0
V_GAP_LR: float = 24.0
SCENE_MARGIN: float = 20.0
ZOOM_MIN: float = 0.10
ZOOM_MAX: float = 5.00
ZOOM_STEP: float = 1.15
ZOOM_FIT_MIN: float = 0.50
LARGE_TREE_THRESHOLD: int = 200

_DEFAULT_THEME: str = available_themes()[0]
_BIN_TOKEN_RE = re.compile(r"\bbin_\d+\b")


def _normalize_orientation(orientation: str) -> str:
    norm = str(orientation).strip().upper()
    if norm not in ORIENTATIONS:
        raise ValueError(
            f"Unknown tree orientation: {orientation!r} "
            f"(expected one of {ORIENTATIONS})"
        )
    return norm


_ENGINE_BANNER_MAP: dict[str, str] = {
    "CRT": "C&RT",
    "CHAID": "CHAID",
    "CHAID_EXHAUSTIVE": "Ex-CHAID",
    "QUEST": "QUEST",
}


def _compact_engine_label(method: str) -> str:
    norm = str(method or "").strip().upper()
    if not norm:
        return ""
    return _ENGINE_BANNER_MAP.get(norm, str(method).strip())


def _sample_display_label(active_sample: str) -> str:
    if active_sample == "Testing":
        return tr("sample_lock_testing")
    if active_sample == "OOT":
        return tr("sample_lock_oot")
    return tr("menu_view_sample_train")


def layout_snapshot(
    snapshot: TreeViewSnapshot,
    *,
    orientation: str = "TD",
    collapsed_ids: Collection[int] = (),
) -> dict[int, tuple[float, float]]:
    """Deterministic tidy Reingold-Tilford layout supporting TD/LR/RL and collapse."""
    orient = _normalize_orientation(orientation)
    collapsed: frozenset[int] = frozenset(int(nid) for nid in collapsed_ids)
    by_id: dict[int, NodeViewDTO] = {nd.node_id: nd for nd in snapshot.nodes}
    if snapshot.root_id not in by_id:
        return {}

    slots: dict[int, tuple[float, int]] = {}
    visited: set[int] = set()
    next_slot = 0.0

    def _visit(nid: int) -> float:
        nonlocal next_slot
        if nid in visited:
            return slots[nid][0] if nid in slots else next_slot
        visited.add(nid)
        nd = by_id[nid]
        if nid in collapsed:
            children: list[int] = []
        else:
            children = [cid for cid in nd.child_ids if cid in by_id and cid not in visited]
        if nd.is_leaf or not children:
            slot = next_slot
            next_slot += 1.0
        else:
            child_slots = [_visit(cid) for cid in children]
            slot = (child_slots[0] + child_slots[-1]) / 2.0
        slots[nid] = (slot, int(nd.depth))
        return slot

    _visit(snapshot.root_id)

    pos: dict[int, tuple[float, float]] = {}
    if orient == "TD":
        step_x = NODE_W + H_GAP
        step_y = NODE_H + V_GAP
        for nid, (slot, depth) in slots.items():
            pos[nid] = (slot * step_x, float(depth) * step_y)
    elif orient == "LR":
        step_x = NODE_W + H_GAP_LR
        step_y = NODE_H + V_GAP_LR
        for nid, (slot, depth) in slots.items():
            pos[nid] = (float(depth) * step_x, slot * step_y)
    else:
        step_x = NODE_W + H_GAP_LR
        step_y = NODE_H + V_GAP_LR
        max_depth = max((depth for _slot, depth in slots.values()), default=0)
        for nid, (slot, depth) in slots.items():
            pos[nid] = (float(max_depth - depth) * step_x, slot * step_y)
    return pos


def _lock_canvas_text_item(item: QGraphicsTextItem) -> None:
    """Prevent Qt6 click-selection/focus inversion on canvas text labels (DEC-79)."""
    item.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
    item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, False)
    item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)


class _CanvasLabelItem(QGraphicsTextItem):
    """Atomic canvas label painting opaque background and centered text in one paint() (DEC-80).

    Replaces separate stacked ``QGraphicsRectItem`` + ``QGraphicsTextItem`` pairs
    so clicking or panning (``ScrollHandDrag``) over split variable names or branch
    labels can never cover or blank out text.
    """

    def __init__(
        self,
        lines: Sequence[tuple[str, QFont, QColor]],
        bg_brush: QBrush,
        *,
        pad_x: float = 5.0,
        pad_y: float = 2.0,
        line_spacing: float = 1.5,
    ) -> None:
        super().__init__()
        self._bg_brush = bg_brush
        self._pad_x = float(pad_x)
        self._pad_y = float(pad_y)
        self._line_spacing = float(line_spacing)
        self._entries: list[tuple[str, QFont, QColor, float]] = []

        max_w = 0.0
        total_h = 0.0
        for idx, (text, font, color) in enumerate(lines):
            fm = QFontMetricsF(font)
            w = max(fm.horizontalAdvance(text), fm.boundingRect(text).width())
            h = fm.height()
            self._entries.append((text, font, color, h))
            if w > max_w:
                max_w = w
            total_h += h + (self._line_spacing if idx > 0 else 0.0)

        width = max_w + 2.0 * self._pad_x
        height = total_h + 2.0 * self._pad_y
        self._rect = QRectF(0.0, 0.0, width, height)

        _lock_canvas_text_item(self)
        self.setPlainText("\n".join(text for text, _f, _c, _h in self._entries))
        self.document().setDefaultTextOption(
            QTextOption(Qt.AlignmentFlag.AlignHCenter)
        )
        self.setTextWidth(width)

    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt override)
        return QRectF(self._rect)

    def shape(self) -> QPainterPath:  # noqa: N802 (Qt override)
        return QPainterPath()

    def paint(self, painter: QPainter, option, widget=None) -> None:  # noqa: N802
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._bg_brush)
        painter.drawRoundedRect(self._rect, 3.0, 3.0)
        y = self._pad_y
        w = self._rect.width()
        for idx, (text, font, color, line_h) in enumerate(self._entries):
            if idx > 0:
                y += self._line_spacing
            painter.setFont(font)
            painter.setPen(color)
            painter.drawText(
                QRectF(0.0, y, w, line_h),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                text,
            )
            y += line_h
        painter.restore()


def _sanitize_edge_label(raw: str | None) -> str:
    """Enforce 3.11 Rule 5.2.1 (never expose raw ``bin_N`` tokens on edges)."""
    if not raw:
        return ""
    return _BIN_TOKEN_RE.sub("interval", str(raw))


class _TreeGraphicsView(QGraphicsView):
    """Internal QGraphicsView handling Ctrl+Wheel zoom, node clicks, and context menu."""

    node_clicked = Signal(int, bool)  # (node_id, ctrl_pressed)
    node_context_requested = Signal(int, object)  # (node_id, QPoint global)
    wheel_zoom_requested = Signal(int)  # +1 zoom in, -1 zoom out
    view_changed = Signal()

    def __init__(self, scene: QGraphicsScene, parent: QWidget | None = None) -> None:
        super().__init__(scene, parent)
        self.setObjectName("treeCanvas")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.horizontalScrollBar().valueChanged.connect(lambda _v: self.view_changed.emit())
        self.verticalScrollBar().valueChanged.connect(lambda _v: self.view_changed.emit())

    def _node_at(self, pos) -> NodeItem | None:
        item = self.itemAt(pos)
        while item is not None and not isinstance(item, NodeItem):
            item = item.parentItem()
        return item if isinstance(item, NodeItem) else None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            vp_pt = event.position().toPoint()
            node_item = self._node_at(vp_pt)
            if node_item is not None:
                if node_item.has_collapse_button:
                    local_pt = node_item.mapFromScene(self.mapToScene(vp_pt))
                    if node_item.collapse_button_rect().contains(local_pt):
                        node_item.trigger_toggle_collapse()
                        event.accept()
                        return
                ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                self.node_clicked.emit(node_item.node_id, ctrl)
                event.accept()
                return
        super().mousePressEvent(event)

    def contextMenuEvent(self, event) -> None:
        node_item = self._node_at(event.pos())
        if node_item is not None:
            self.node_context_requested.emit(node_item.node_id, event.globalPos())
            event.accept()
            return
        super().contextMenuEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta != 0:
                self.wheel_zoom_requested.emit(1 if delta > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.view_changed.emit()


class TreeCanvas(QWidget):
    """Interactive tree visualization canvas consuming ``TreeViewSnapshot`` (L2)."""

    prune_branch_requested = Signal(int, str, str)
    node_edit_requested = Signal(str, int)
    inspect_cases_requested = Signal(tuple)
    view_rules_requested = Signal(tuple)
    node_selected = Signal(object)
    zoom_changed = Signal(int)
    viewport_changed = Signal(QRectF, QRectF)
    selection_conflict = Signal(str)
    orientation_changed = Signal(str)
    display_mode_changed = Signal(str)
    collapsed_changed = Signal(object)

    def __init__(
        self,
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._snapshot: TreeViewSnapshot | None = None
        self._node_items: dict[int, NodeItem] = {}
        self._positions: dict[int, tuple[float, float]] = {}
        self._zoom: float = 1.0
        self._orientation: str = "TD"
        self._display_mode: str = "both"
        self._collapsed_ids: frozenset[int] = frozenset()
        self._find_matches: list[int] = []
        self._find_index: int = -1
        self._bus_connected: bool = False

        self.selection = SelectionController(self)
        self.selection.selection_changed.connect(self._on_selection_changed)
        self.selection.selection_conflict.connect(self.selection_conflict.emit)

        self._scene = QGraphicsScene(self)
        self._view = _TreeGraphicsView(self._scene, self)
        self._view.node_clicked.connect(self._on_node_clicked)
        self._view.node_context_requested.connect(self._on_node_context_menu)
        self._view.wheel_zoom_requested.connect(self._on_wheel_zoom)
        self._view.view_changed.connect(self._emit_viewport)

        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()
        self._render_empty()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        # Non-truncating large-tree warning banner (>= 200 nodes).
        self._lbl_large_warn = QLabel()
        self._lbl_large_warn.setObjectName("treeLargeWarning")
        self._lbl_large_warn.setWordWrap(True)
        self._lbl_large_warn.setVisible(False)
        layout.addWidget(self._lbl_large_warn)

        # Collapsible Find Node bar (Ctrl+F).
        self._find_bar = QFrame()
        self._find_bar.setObjectName("findNodeBar")
        self._find_bar.setVisible(False)
        find_row = QHBoxLayout(self._find_bar)
        find_row.setContentsMargins(6, 4, 6, 4)
        self._edt_find = QLineEdit()
        self._edt_find.setObjectName("edtFindNode")
        self._edt_find.textChanged.connect(self._on_find_text_changed)
        self._edt_find.returnPressed.connect(self.find_next)
        self._lbl_find_count = QLabel()
        self._lbl_find_count.setProperty("role", "secondary")
        self._btn_find_prev = QPushButton()
        self._btn_find_prev.setObjectName("btnFindPrev")
        self._btn_find_prev.clicked.connect(self.find_prev)
        self._btn_find_next = QPushButton()
        self._btn_find_next.setObjectName("btnFindNext")
        self._btn_find_next.clicked.connect(self.find_next)
        self._btn_find_close = QPushButton()
        self._btn_find_close.setObjectName("btnFindClose")
        self._btn_find_close.clicked.connect(self.hide_find_bar)
        find_row.addWidget(self._edt_find, 1)
        find_row.addWidget(self._lbl_find_count)
        find_row.addWidget(self._btn_find_prev)
        find_row.addWidget(self._btn_find_next)
        find_row.addWidget(self._btn_find_close)
        layout.addWidget(self._find_bar)

        layout.addWidget(self._view, 1)

        self._sc_find = QShortcut(QKeySequence("Ctrl+F"), self)
        self._sc_find.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_find.activated.connect(self.show_find_bar)

        self._sc_esc = QShortcut(QKeySequence("Escape"), self._find_bar)
        self._sc_esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._sc_esc.activated.connect(self.hide_find_bar)

    # --- Orientation, display mode, and collapse API (DEC-49) --------------

    def orientation(self) -> str:
        """Return active tree orientation ('TD', 'LR', or 'RL')."""
        return self._orientation

    def set_orientation(self, orientation: str) -> None:
        """Switch layout orientation and re-render the active snapshot."""
        norm = _normalize_orientation(orientation)
        if self._orientation == norm:
            return
        self._orientation = norm
        if self._snapshot is not None and self._snapshot.nodes:
            self._render_snapshot(self._snapshot)
            self._apply_zoom(self._zoom)
        self.orientation_changed.emit(norm)

    def node_display_mode(self) -> str:
        """Return active node display mode ('both', 'table', or 'chart')."""
        return self._display_mode

    def set_node_display_mode(self, mode: str) -> None:
        """Switch node rendering mode and update all visible NodeItems."""
        norm = str(mode).strip().lower()
        if norm not in NODE_DISPLAY_MODES:
            raise ValueError(
                f"Unknown node display mode: {mode!r} "
                f"(expected one of {NODE_DISPLAY_MODES})"
            )
        if self._display_mode == norm:
            return
        self._display_mode = norm
        for item in self._node_items.values():
            item.set_display_mode(norm)
        self.display_mode_changed.emit(norm)

    def collapsed_node_ids(self) -> frozenset[int]:
        """Return the set of currently collapsed internal node IDs."""
        return self._collapsed_ids

    def toggle_node_collapsed(self, node_id: int) -> None:
        """Toggle visual collapse/expansion of a subtree rooted at ``node_id``."""
        nid = int(node_id)
        if nid in self._collapsed_ids:
            new_collapsed = self._collapsed_ids - {nid}
        else:
            if self._snapshot is not None:
                by_id = {nd.node_id: nd for nd in self._snapshot.nodes}
                nd = by_id.get(nid)
                if nd is None or nd.is_leaf or not nd.child_ids:
                    return
            new_collapsed = self._collapsed_ids | {nid}
        self._collapsed_ids = frozenset(new_collapsed)
        if self._snapshot is not None and self._snapshot.nodes:
            self._render_snapshot(self._snapshot)
            self._apply_zoom(self._zoom)
        self.collapsed_changed.emit(self._collapsed_ids)

    def expand_all(self) -> None:
        """Expand all visually collapsed subtrees."""
        if not self._collapsed_ids:
            return
        self._collapsed_ids = frozenset()
        if self._snapshot is not None and self._snapshot.nodes:
            self._render_snapshot(self._snapshot)
            self._apply_zoom(self._zoom)
        self.collapsed_changed.emit(self._collapsed_ids)

    # --- Snapshot rendering ------------------------------------------------

    def set_snapshot(self, snapshot: TreeViewSnapshot | None) -> None:
        """Render a complete immutable TreeViewSnapshot."""
        prev_tree_id = self._snapshot.tree_id if self._snapshot is not None else None
        self._snapshot = snapshot
        self.selection.load_snapshot(snapshot)
        if snapshot is None or not snapshot.nodes:
            if self._collapsed_ids:
                self._collapsed_ids = frozenset()
                self.collapsed_changed.emit(self._collapsed_ids)
            self._lbl_large_warn.setVisible(False)
            self._render_empty()
            return

        if prev_tree_id != snapshot.tree_id:
            if self._collapsed_ids:
                self._collapsed_ids = frozenset()
                self.collapsed_changed.emit(self._collapsed_ids)
        else:
            valid_internal = {
                nd.node_id for nd in snapshot.nodes if not nd.is_leaf and nd.child_ids
            }
            pruned = self._collapsed_ids & valid_internal
            if pruned != self._collapsed_ids:
                self._collapsed_ids = frozenset(pruned)
                self.collapsed_changed.emit(self._collapsed_ids)

        if len(snapshot.nodes) >= LARGE_TREE_THRESHOLD:
            self._lbl_large_warn.setText(
                tr("canvas_large_tree_warn").format(n=len(snapshot.nodes))
            )
            self._lbl_large_warn.setVisible(True)
        else:
            self._lbl_large_warn.setVisible(False)

        self._render_snapshot(snapshot)
        self._apply_zoom(1.0)
        self._emit_viewport()

    def _render_empty(self) -> None:
        pal = PALETTES[self._theme]
        self._scene.clear()
        self._node_items.clear()
        self._positions.clear()
        self._scene.setBackgroundBrush(QBrush(QColor(pal["SURFACE_ELEVATED"])))
        txt = QGraphicsTextItem()
        _lock_canvas_text_item(txt)
        txt.setHtml(
            f"<div style='text-align:center;'>"
            f"<h2 style='color:{pal['ACCENT']}; margin:0;'>TreeGov</h2>"
            f"<p style='color:{pal['DISABLED']};'>{tr('canvas_empty_hint')}</p>"
            f"</div>"
        )
        self._scene.addItem(txt)
        self._scene.setSceneRect(txt.boundingRect().adjusted(-40, -40, 40, 40))

    def _add_split_block(
        self,
        parent_nd: NodeViewDTO,
        center_x: float,
        center_y: float,
        pal: dict[str, str],
        bg_brush: QBrush,
    ) -> None:
        lines: list[tuple[str, QFont, QColor]] = []
        if parent_nd.split_feature:
            feat_font = QFont("Segoe UI")
            feat_font.setPointSizeF(8.5)
            feat_font.setWeight(QFont.Weight.Bold)
            lines.append((str(parent_nd.split_feature), feat_font, QColor(pal["FG"])))
        if parent_nd.split_stat_label:
            stat_font = QFont("Segoe UI")
            stat_font.setPointSizeF(8.0)
            lines.append(
                (str(parent_nd.split_stat_label), stat_font, QColor(pal["FG_SECONDARY"]))
            )
        if not lines:
            return
        split_item = _CanvasLabelItem(lines, bg_brush, pad_x=5.0, pad_y=2.0)
        bounds = split_item.boundingRect()
        split_item.setPos(
            center_x - bounds.width() / 2.0,
            center_y - bounds.height() / 2.0,
        )
        split_item.setZValue(0.6)
        self._scene.addItem(split_item)

    def _add_edge_label(
        self,
        raw_label: str | None,
        center_x: float,
        center_y: float,
        label_font: QFont,
        label_color: QColor,
        bg_brush: QBrush,
    ) -> None:
        lbl_text = _sanitize_edge_label(raw_label)
        if not lbl_text:
            return
        lbl_item = _CanvasLabelItem(
            [(lbl_text, label_font, label_color)],
            bg_brush,
            pad_x=5.0,
            pad_y=1.5,
        )
        bounds = lbl_item.boundingRect()
        lbl_item.setPos(
            center_x - bounds.width() / 2.0,
            center_y - bounds.height() / 2.0,
        )
        lbl_item.setZValue(0.6)
        self._scene.addItem(lbl_item)

    def _render_snapshot(self, snapshot: TreeViewSnapshot) -> None:
        pal = PALETTES[self._theme]
        self._scene.clear()
        self._node_items.clear()
        self._scene.setBackgroundBrush(QBrush(QColor(pal["SURFACE_ELEVATED"])))

        orient = self._orientation
        self._positions = layout_snapshot(
            snapshot,
            orientation=orient,
            collapsed_ids=self._collapsed_ids,
        )
        by_id = {nd.node_id: nd for nd in snapshot.nodes}
        mode = snapshot.stamp.governance_mode
        selected_set = set(self.selection.selected_ids())

        # Draw target + engine + active sample header above Node 0 (B9, DEC-72).
        if snapshot.root_id in self._positions:
            eng_tag = _compact_engine_label(snapshot.method)
            sample_lbl = _sample_display_label(snapshot.active_sample)
            if snapshot.target_name:
                if 0 <= snapshot.target_class_index < len(snapshot.class_labels):
                    target_caption = (
                        f"{snapshot.target_name} "
                        f"({snapshot.class_labels[snapshot.target_class_index]})"
                    )
                else:
                    target_caption = snapshot.target_name
                prefix = f"{target_caption} · {eng_tag}" if eng_tag else target_caption
                header_caption = f"{prefix} — {sample_lbl}"
            else:
                header_caption = f"{eng_tag} — {sample_lbl}" if eng_tag else sample_lbl
            title_item = QGraphicsTextItem(header_caption)
            _lock_canvas_text_item(title_item)
            title_font = QFont("Segoe UI")
            title_font.setPointSizeF(8.5)
            title_font.setWeight(QFont.Weight.Bold)
            title_item.setFont(title_font)
            title_item.setDefaultTextColor(QColor(pal["FG"]))
            root_x, root_y = self._positions[snapshot.root_id]
            t_bounds = title_item.boundingRect()
            if orient == "LR":
                title_x = root_x
            elif orient == "RL":
                title_x = root_x + NODE_W - t_bounds.width()
            else:
                title_x = root_x + NODE_W / 2.0 - t_bounds.width() / 2.0
            title_item.setPos(title_x, root_y - t_bounds.height() - 4.0)
            title_item.setZValue(0.6)
            self._scene.addItem(title_item)

        # Draw orthogonal fork edges (z=0), centered split blocks, and child edge labels.
        edge_pen = QPen(QColor(pal["FG_SECONDARY"]), 1.4)
        bg_brush = QBrush(QColor(pal["SURFACE_ELEVATED"]))
        label_font = QFont("Segoe UI", 8)
        label_color = QColor(pal["FG_SECONDARY"])

        for nid, (px, py) in self._positions.items():
            parent_nd = by_id[nid]
            valid_children = [cid for cid in parent_nd.child_ids if cid in self._positions]
            if not valid_children:
                continue

            if orient == "TD":
                p_bottom_x = px + NODE_W / 2.0
                p_bottom_y = py + NODE_H
                fork_y = p_bottom_y + 58.0
                child_xs = [self._positions[cid][0] + NODE_W / 2.0 for cid in valid_children]

                fork_path = QPainterPath(QPointF(p_bottom_x, p_bottom_y))
                fork_path.lineTo(p_bottom_x, fork_y)
                bar_left = min(min(child_xs), p_bottom_x)
                bar_right = max(max(child_xs), p_bottom_x)
                if bar_right > bar_left:
                    fork_path.moveTo(bar_left, fork_y)
                    fork_path.lineTo(bar_right, fork_y)
                for cid in valid_children:
                    cx, cy = self._positions[cid]
                    c_top_x = cx + NODE_W / 2.0
                    fork_path.moveTo(c_top_x, fork_y)
                    fork_path.lineTo(c_top_x, cy)
                edge_item = QGraphicsPathItem(fork_path)
                edge_item.setPen(edge_pen)
                edge_item.setZValue(0.0)
                self._scene.addItem(edge_item)

                self._add_split_block(
                    parent_nd,
                    p_bottom_x,
                    (p_bottom_y + fork_y) / 2.0,
                    pal,
                    bg_brush,
                )
                for cid in valid_children:
                    cx, cy = self._positions[cid]
                    self._add_edge_label(
                        by_id[cid].edge_label_from_parent,
                        cx + NODE_W / 2.0,
                        (fork_y + cy) / 2.0,
                        label_font,
                        label_color,
                        bg_brush,
                    )
            else:
                is_lr = orient == "LR"
                p_out_x = px + NODE_W if is_lr else px
                p_mid_y = py + NODE_H / 2.0
                fork_x = p_out_x + (H_GAP_LR * 0.48 if is_lr else -H_GAP_LR * 0.48)
                child_ys = [self._positions[cid][1] + NODE_H / 2.0 for cid in valid_children]

                fork_path = QPainterPath(QPointF(p_out_x, p_mid_y))
                fork_path.lineTo(fork_x, p_mid_y)
                bar_top = min(min(child_ys), p_mid_y)
                bar_bot = max(max(child_ys), p_mid_y)
                if bar_bot > bar_top:
                    fork_path.moveTo(fork_x, bar_top)
                    fork_path.lineTo(fork_x, bar_bot)
                for cid in valid_children:
                    cx, cy = self._positions[cid]
                    c_in_x = cx if is_lr else cx + NODE_W
                    c_mid_y = cy + NODE_H / 2.0
                    fork_path.moveTo(fork_x, c_mid_y)
                    fork_path.lineTo(c_in_x, c_mid_y)
                edge_item = QGraphicsPathItem(fork_path)
                edge_item.setPen(edge_pen)
                edge_item.setZValue(0.0)
                self._scene.addItem(edge_item)

                self._add_split_block(
                    parent_nd,
                    (p_out_x + fork_x) / 2.0,
                    p_mid_y,
                    pal,
                    bg_brush,
                )
                for cid in valid_children:
                    cx, cy = self._positions[cid]
                    c_in_x = cx if is_lr else cx + NODE_W
                    self._add_edge_label(
                        by_id[cid].edge_label_from_parent,
                        (fork_x + c_in_x) / 2.0,
                        cy + NODE_H / 2.0,
                        label_font,
                        label_color,
                        bg_brush,
                    )

        # Compute root event rate r_0 for relative-to-root risk coloring (DEC-62).
        root_node = by_id.get(snapshot.root_id)
        root_rate: float | None = None
        if root_node is not None and root_node.event_rates:
            r_idx = (
                root_node.target_class_index
                if 0 <= root_node.target_class_index < len(root_node.event_rates)
                else 0
            )
            root_rate = float(root_node.event_rates[r_idx])

        # Draw fixed 220x110 QPainter NodeItems (z=1).
        for nid, (x, y) in self._positions.items():
            item = NodeItem(
                by_id[nid],
                governance_mode=mode,
                active_sample=snapshot.active_sample,
                root_rate=root_rate,
                palette=pal,
                theme=self._theme,
                display_mode=self._display_mode,
                is_collapsed=nid in self._collapsed_ids,
                on_toggle_collapse=self.toggle_node_collapsed,
            )
            item.setPos(x, y)
            item.set_highlighted(nid in selected_set)
            self._scene.addItem(item)
            self._node_items[nid] = item

        bounds = self._scene.itemsBoundingRect().adjusted(
            -SCENE_MARGIN, -SCENE_MARGIN, SCENE_MARGIN, SCENE_MARGIN
        )
        self._scene.setSceneRect(bounds)

    # --- Zoom controls [10%, 500%] ----------------------------------------

    def zoom_pct(self) -> int:
        return int(round(self._zoom * 100.0))

    def _apply_zoom(self, factor: float) -> None:
        clamped = max(ZOOM_MIN, min(ZOOM_MAX, float(factor)))
        self._zoom = clamped
        self._view.setTransform(QTransform.fromScale(clamped, clamped))
        self.zoom_changed.emit(self.zoom_pct())
        self._emit_viewport()

    def set_zoom_pct(self, pct: int) -> None:
        """Set zoom level clamped strictly to [10%, 500%]."""
        self._apply_zoom(float(pct) / 100.0)

    def zoom_in(self) -> None:
        self._apply_zoom(self._zoom * ZOOM_STEP)

    def zoom_out(self) -> None:
        self._apply_zoom(self._zoom / ZOOM_STEP)

    def zoom_fit(self) -> None:
        rect = self._scene.sceneRect()
        vp = self._view.viewport().rect()
        if rect.width() <= 0 or rect.height() <= 0 or vp.width() <= 0 or vp.height() <= 0:
            self._apply_zoom(1.0)
            return
        factor = min(vp.width() / rect.width(), vp.height() / rect.height())
        self._apply_zoom(max(ZOOM_FIT_MIN, min(ZOOM_MAX, factor)))
        self._view.centerOn(rect.center())

    def _on_wheel_zoom(self, direction: int) -> None:
        if direction > 0:
            self.zoom_in()
        else:
            self.zoom_out()

    # --- Navigation, Find Node, and Export --------------------------------

    def center_on_node(self, node_id: int) -> bool:
        item = self._node_items.get(node_id)
        if item is None:
            return False
        self._view.centerOn(item)
        self._emit_viewport()
        return True

    def center_on_scene_point(self, point: QPointF) -> None:
        self._view.centerOn(point)
        self._emit_viewport()

    def _emit_viewport(self) -> None:
        scene_rect = self._scene.sceneRect()
        visible = self._view.mapToScene(self._view.viewport().rect()).boundingRect()
        self.viewport_changed.emit(visible, scene_rect)

    def show_find_bar(self) -> None:
        self._find_bar.setVisible(True)
        self._edt_find.setFocus()
        self._edt_find.selectAll()

    def hide_find_bar(self) -> None:
        self._find_bar.setVisible(False)
        self._view.setFocus()

    def _on_find_text_changed(self, text: str) -> None:
        self._find_matches = self.selection.find_nodes(text)
        self._find_index = 0 if self._find_matches else -1
        self._focus_current_match()

    def find_next(self) -> int | None:
        if not self._find_matches:
            return None
        self._find_index = (self._find_index + 1) % len(self._find_matches)
        return self._focus_current_match()

    def find_prev(self) -> int | None:
        if not self._find_matches:
            return None
        self._find_index = (self._find_index - 1) % len(self._find_matches)
        return self._focus_current_match()

    def _focus_current_match(self) -> int | None:
        if not self._find_matches or self._find_index < 0:
            self._lbl_find_count.setText(tr("canvas_find_no_match"))
            return None
        nid = self._find_matches[self._find_index]
        self._lbl_find_count.setText(
            tr("canvas_find_match_fmt").format(
                idx=self._find_index + 1, total=len(self._find_matches)
            )
        )
        self.selection.select_single(nid)
        self.center_on_node(nid)
        return nid

    def render_to_image(self, scale: float = 2.0) -> QImage:
        """Render the full tree scene to an ARGB32 QImage for PNG export."""
        rect = self._scene.sceneRect()
        eff_scale = max(0.5, min(4.0, float(scale)))
        width = max(1, int(round(rect.width() * eff_scale)))
        height = max(1, int(round(rect.height() * eff_scale)))
        img = QImage(width, height, QImage.Format.Format_ARGB32)
        img.fill(QColor(PALETTES[self._theme]["BG"]))
        painter = QPainter(img)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
        )
        self._scene.render(painter, QRectF(0.0, 0.0, float(width), float(height)), rect)
        painter.end()
        return img

    # --- Selection and Context Menu handlers -------------------------------

    def _on_node_clicked(self, node_id: int, ctrl_pressed: bool) -> None:
        if ctrl_pressed:
            self.selection.toggle_node(node_id)
        else:
            self.selection.select_single(node_id)

    def _on_selection_changed(self, ids: tuple[int, ...]) -> None:
        selected_set = set(ids)
        for nid, item in self._node_items.items():
            item.set_highlighted(nid in selected_set)
        if len(ids) == 1 and ids[0] in self._node_items:
            self.node_selected.emit(self._node_items[ids[0]].node_dto)
        else:
            self.node_selected.emit(None)

    def _on_node_context_menu(self, node_id: int, global_pos) -> None:
        if self._snapshot is None or node_id not in self._node_items:
            return
        node = self._node_items[node_id].node_dto
        mode = self._snapshot.stamp.governance_mode
        locked = bool(self._snapshot.sample_locked)

        def _do_prune() -> None:
            dlg = PruneBranchReasonDialog(
                node_id, mode, theme=self._theme, parent=self
            )
            if dlg.exec() == QDialog.DialogCode.Accepted:
                cat, reason = dlg.result_payload()
                self.prune_branch_requested.emit(node_id, cat, reason)

        target_ids = (
            self.selection.selected_ids()
            if node_id in self.selection.selected_ids()
            else (node_id,)
        )
        caps_provider = getattr(self, "_capabilities_provider", None)
        caps = caps_provider(node_id) if callable(caps_provider) else None
        menu = build_node_context_menu(
            node,
            mode,
            locked,
            theme=self._theme,
            on_prune=_do_prune,
            on_inspect=lambda: self.inspect_cases_requested.emit(target_ids),
            on_rules=lambda: self.view_rules_requested.emit(target_ids),
            capabilities=caps,
            on_grow_level=lambda: self.node_edit_requested.emit("grow_one_level", node_id),
            on_grow_branch=lambda: self.node_edit_requested.emit("grow_branch", node_id),
            on_select_predictor=lambda: self.node_edit_requested.emit("act_select_predictor", node_id),
            on_select_surrogate=lambda: self.node_edit_requested.emit("act_select_surrogate", node_id),
            on_define_split=lambda: self.node_edit_requested.emit("act_define_split", node_id),
            on_move_left=lambda: self.node_edit_requested.emit("act_move_node_left", node_id),
            on_move_right=lambda: self.node_edit_requested.emit("act_move_node_right", node_id),
            parent=self,
        )
        if caps is not None and not caps.can_remove_branch:
            reasons = dict(caps.disabled_reasons)
            for act in menu.actions():
                if act.objectName() == "actCtxPruneBranch":
                    act.setEnabled(False)
                    if "act_remove_branch" in reasons:
                        act.setToolTip(tr(reasons["act_remove_branch"]))
                    break
        menu.exec(global_pos)

    def set_capabilities_provider(self, provider: object | None) -> None:
        """Register an optional callback returning NodeEditCapabilitiesDTO for a node."""
        self._capabilities_provider = provider

    # --- Theme, i18n, and lifecycle (MAY-04) -------------------------------

    def _refresh_icons(self) -> None:
        self._btn_find_prev.setIcon(load_icon("move-one-left", theme=self._theme))
        self._btn_find_next.setIcon(load_icon("move-one-right", theme=self._theme))

    def retheme(self, theme: str) -> None:
        """Update palette colors and icons for the active theme."""
        self._theme = theme
        self._refresh_icons()
        if self._snapshot is not None and self._snapshot.nodes:
            self._render_snapshot(self._snapshot)
            self._apply_zoom(self._zoom)
        else:
            self._render_empty()

    def retranslate_ui(self) -> None:
        """Update visible labels for the active language."""
        self._edt_find.setPlaceholderText(tr("canvas_find_placeholder"))
        self._btn_find_prev.setText(tr("canvas_find_prev"))
        self._btn_find_next.setText(tr("canvas_find_next"))
        self._btn_find_close.setText(tr("canvas_find_close"))
        if self._snapshot is not None and self._snapshot.nodes:
            if len(self._snapshot.nodes) >= LARGE_TREE_THRESHOLD:
                self._lbl_large_warn.setText(
                    tr("canvas_large_tree_warn").format(n=len(self._snapshot.nodes))
                )
            self._render_snapshot(self._snapshot)
            self._apply_zoom(self._zoom)
        else:
            self._render_empty()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)
