"""Decoupled QGraphicsView TreeMapV2Widget consuming TreeViewSnapshot (Layer L2).

Architectural contract (docs/8.0.c §3.5, docs/3.11.e, DEC-18, DEC-49, DEC-51, MAY-04):
- Pure Layer L2 QWidget: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors: all fills, strokes, and highlights come from
  ``PALETTES[theme]``.
- Consumes immutable ``TreeViewSnapshot`` (Layer L1) with deterministic
  Reingold-Tilford tidy layout supporting TD/LR/RL orientations and visual
  subtree collapse synchronized with ``TreeCanvas``.
- Readable miniature node boxes (``44x26``) with pixel-centered ``8pt`` ID
  labels using ``ItemIgnoresTransformations`` and local translation transform,
  clamped to ``[MIN_READABLE_SCALE=0.45, MAX_READABLE_SCALE=1.0]`` with
  automatic scrollbars when trees exceed the panel bounds.
- No invasive translucent blue viewport box (DEC-51): ``update_viewport``
  records canvas bounds for proportional pan mapping without painting an
  overlay rectangle over the nodes. Click on mini-node -> ``node_clicked(int)``,
  click/drag on background -> ``pan_requested(QPointF)``.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QCloseEvent,
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsTextItem,
    QGraphicsView,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.theme import PALETTES, available_themes
from treegov.gui.tree_canvas import ORIENTATIONS
from treegov.gui.view_models import NodeViewDTO, TreeViewSnapshot

__all__ = [
    "BOX_H",
    "BOX_W",
    "GAP_H",
    "GAP_V",
    "MAX_READABLE_SCALE",
    "MIN_READABLE_SCALE",
    "TreeMapV2Widget",
]

BOX_W: float = 44.0
BOX_H: float = 26.0
GAP_H: float = 14.0
GAP_V: float = 28.0
MIN_READABLE_SCALE: float = 0.45
MAX_READABLE_SCALE: float = 1.0

_SCENE_PAD: float = 16.0
_DEFAULT_THEME: str = available_themes()[0]


def _normalize_orientation(orientation: str) -> str:
    norm = str(orientation).strip().upper()
    if norm not in ORIENTATIONS:
        raise ValueError(
            f"Unknown minimap orientation: {orientation!r} "
            f"(expected one of {ORIENTATIONS})"
        )
    return norm


def _layout_minimap(
    snapshot: TreeViewSnapshot,
    *,
    orientation: str = "TD",
    collapsed_ids: Collection[int] = (),
) -> dict[int, tuple[float, float]]:
    """Compute tidy Reingold-Tilford box center coordinates for the minimap."""
    orient = _normalize_orientation(orientation)
    collapsed = frozenset(int(nid) for nid in collapsed_ids)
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
        step_x = BOX_W + GAP_H
        step_y = BOX_H + GAP_V
        for nid, (slot, depth) in slots.items():
            pos[nid] = (slot * step_x, float(depth) * step_y)
    elif orient == "LR":
        step_x = BOX_W + GAP_V
        step_y = BOX_H + GAP_H
        for nid, (slot, depth) in slots.items():
            pos[nid] = (float(depth) * step_x, slot * step_y)
    else:
        step_x = BOX_W + GAP_V
        step_y = BOX_H + GAP_H
        max_depth = max((depth for _slot, depth in slots.values()), default=0)
        for nid, (slot, depth) in slots.items():
            pos[nid] = (float(max_depth - depth) * step_x, slot * step_y)
    return pos


class _MiniNodeItem(QGraphicsRectItem):
    """Readable 44x26 node box with scale-invariant 8pt ID label."""

    def __init__(
        self,
        node_id: int,
        is_leaf: bool,
        palette: dict[str, str],
        *,
        is_collapsed: bool = False,
        parent: QGraphicsItem | None = None,
    ) -> None:
        super().__init__(QRectF(-BOX_W / 2.0, -BOX_H / 2.0, BOX_W, BOX_H), parent)
        self.node_id: int = int(node_id)
        self.is_leaf: bool = bool(is_leaf)
        self._is_collapsed: bool = bool(is_collapsed)
        self._palette: dict[str, str] = palette
        self._selected: bool = False
        self.setZValue(2.0)

        caption = f"{node_id}+" if self._is_collapsed else str(node_id)
        self._label = QGraphicsSimpleTextItem(caption, self)
        self._label.setFont(QFont("Segoe UI", 8))
        self._label.setFlag(
            QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True
        )
        self._label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        bounds = self._label.boundingRect()
        self._label.setPos(0.0, 0.0)
        self._label.setTransform(
            QTransform.fromTranslate(-bounds.width() / 2.0, -bounds.height() / 2.0)
        )
        self._apply_style()

    def _apply_style(self) -> None:
        pal = self._palette
        if self._selected:
            self.setBrush(QBrush(QColor(pal["ACCENT"])))
            self.setPen(QPen(QColor(pal["ACCENT"]), 1.8))
            self._label.setBrush(QBrush(QColor(pal["ACCENT_FG"])))
        else:
            fill_tok = "ACCENT_SUBTLE" if self._is_collapsed else "SURFACE_ELEVATED"
            self.setBrush(QBrush(QColor(pal[fill_tok])))
            border_tok = "STATUS_OK" if self.is_leaf else "ACCENT"
            self.setPen(QPen(QColor(pal[border_tok]), 1.1))
            self._label.setBrush(QBrush(QColor(pal["FG"])))

    def set_selected_state(self, selected: bool) -> None:
        flag = bool(selected)
        if self._selected != flag:
            self._selected = flag
            self._apply_style()


class _TreeMapGraphicsView(QGraphicsView):
    """Internal QGraphicsView with readable-scale clamping and auto-scrollbars."""

    node_clicked = Signal(int)
    scene_pan_requested = Signal(QPointF)

    def __init__(
        self,
        scene: QGraphicsScene,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(scene, parent)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
        )
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._dragging_pan: bool = False
        self._fitting: bool = False

    def _set_scroll_policies(self, policy: Qt.ScrollBarPolicy) -> None:
        if self.horizontalScrollBarPolicy() != policy:
            self.setHorizontalScrollBarPolicy(policy)
        if self.verticalScrollBarPolicy() != policy:
            self.setVerticalScrollBarPolicy(policy)

    def fit_scene(self) -> None:
        """Fit scene within [MIN_READABLE_SCALE, MAX_READABLE_SCALE] with auto-scroll."""
        if self._fitting:
            return
        scene = self.scene()
        if scene is None:
            return
        rect = scene.sceneRect()
        view = self.viewport().rect()
        if (
            rect.isNull()
            or rect.width() <= 0
            or rect.height() <= 0
            or view.width() <= 0
            or view.height() <= 0
        ):
            self._set_scroll_policies(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setTransform(QTransform())
            return

        self._fitting = True
        try:
            factor = min(view.width() / rect.width(), view.height() / rect.height())
            if factor < MIN_READABLE_SCALE:
                self._set_scroll_policies(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
                scale = MIN_READABLE_SCALE
            else:
                self._set_scroll_policies(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                scale = min(MAX_READABLE_SCALE, factor)
            self.setTransform(QTransform.fromScale(scale, scale))
            self.centerOn(rect.center())
        finally:
            self._fitting = False

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit_scene()

    def _node_at(self, pos) -> _MiniNodeItem | None:
        item = self.itemAt(pos)
        while item is not None and not isinstance(item, _MiniNodeItem):
            item = item.parentItem()
        return item if isinstance(item, _MiniNodeItem) else None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            vp_pt = event.position().toPoint()
            node_item = self._node_at(vp_pt)
            if node_item is not None:
                self._dragging_pan = False
                self.node_clicked.emit(node_item.node_id)
            else:
                self._dragging_pan = True
                self.scene_pan_requested.emit(self.mapToScene(vp_pt))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging_pan:
            self.scene_pan_requested.emit(self.mapToScene(event.position().toPoint()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._dragging_pan = False
        super().mouseReleaseEvent(event)


class TreeMapV2Widget(QWidget):
    """Decoupled QGraphicsView minimap synchronized with TreeCanvas by node_id."""

    node_clicked = Signal(int)
    pan_requested = Signal(QPointF)

    def __init__(
        self,
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._snapshot: TreeViewSnapshot | None = None
        self._orientation: str = "TD"
        self._collapsed_ids: frozenset[int] = frozenset()
        self._positions: dict[int, tuple[float, float]] = {}
        self._node_items: dict[int, _MiniNodeItem] = {}
        self._selected_ids: set[int] = set()
        self._canvas_scene_rect: QRectF = QRectF()
        self._canvas_visible_rect: QRectF | None = None
        self._viewport_item: QGraphicsRectItem | None = None
        self._bus_connected: bool = False

        self._scene = QGraphicsScene(self)
        self._view = _TreeMapGraphicsView(self._scene, self)
        self._view.node_clicked.connect(self.node_clicked.emit)
        self._view.scene_pan_requested.connect(self._on_map_pan)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._view)

        self.setMinimumSize(145, 120)
        self._rebuild()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def sizeHint(self) -> QSize:
        """Return compact preferred size to keep the left dock slender."""
        return QSize(180, 175)

    def minimumSizeHint(self) -> QSize:
        """Return compact minimum size hint for left dock layout."""
        return QSize(145, 120)

    # --- Public state updates ----------------------------------------------

    def orientation(self) -> str:
        """Return active minimap orientation ('TD', 'LR', or 'RL')."""
        return self._orientation

    def set_orientation(self, orientation: str) -> None:
        """Synchronize minimap orientation with TreeCanvas."""
        norm = _normalize_orientation(orientation)
        if self._orientation != norm:
            self._orientation = norm
            self._rebuild()

    def collapsed_node_ids(self) -> frozenset[int]:
        """Return currently collapsed node IDs synchronized from TreeCanvas."""
        return self._collapsed_ids

    def set_collapsed_nodes(self, collapsed_ids: Iterable[int]) -> None:
        """Synchronize collapsed subtrees with TreeCanvas."""
        new_set = frozenset(int(nid) for nid in collapsed_ids)
        if self._collapsed_ids != new_set:
            self._collapsed_ids = new_set
            self._rebuild()

    def current_scale(self) -> float:
        """Return the active QGraphicsView horizontal scale factor."""
        return float(self._view.transform().m11())

    def set_snapshot(self, snapshot: TreeViewSnapshot | None) -> None:
        """Load a TreeViewSnapshot and rebuild the minimap scene."""
        prev_tree_id = self._snapshot.tree_id if self._snapshot is not None else None
        self._snapshot = snapshot
        self._canvas_visible_rect = None
        self._canvas_scene_rect = QRectF()
        if snapshot is None or not snapshot.nodes:
            self._selected_ids.clear()
            self._collapsed_ids = frozenset()
            self._rebuild()
            return
        if prev_tree_id != snapshot.tree_id:
            self._collapsed_ids = frozenset()
        self._rebuild()

    def set_selected_nodes(self, node_ids: Iterable[int]) -> None:
        """Highlight the given node IDs in the minimap."""
        self._selected_ids = {int(nid) for nid in node_ids}
        for nid, item in self._node_items.items():
            item.set_selected_state(nid in self._selected_ids)

    def set_selected_node(self, node_id: int | None) -> None:
        """Single-node convenience wrapper for v1/v2 compatibility."""
        self.set_selected_nodes(() if node_id is None else (int(node_id),))

    def update_viewport(self, visible_rect: QRectF, scene_rect: QRectF) -> None:
        """Record canvas bounds for pan mapping without drawing a blocking overlay (DEC-51)."""
        if not scene_rect.isNull() and scene_rect.width() > 0 and scene_rect.height() > 0:
            self._canvas_scene_rect = QRectF(scene_rect)
        self._canvas_visible_rect = QRectF(visible_rect)
        self._update_viewport_overlay()

    # --- Scene rendering & proportional mapping ----------------------------

    def _rebuild(self) -> None:
        pal = PALETTES[self._theme]
        self._scene.clear()
        self._node_items.clear()
        self._positions.clear()
        self._viewport_item = None
        self._scene.setBackgroundBrush(QBrush(QColor(pal["BG"])))

        if self._snapshot is None or not self._snapshot.nodes:
            hint = QGraphicsTextItem(tr("treemap_empty_hint"))
            hint.setFont(QFont("Segoe UI", 9))
            hint.setDefaultTextColor(QColor(pal["FG_SECONDARY"]))
            self._scene.addItem(hint)
            self._scene.setSceneRect(hint.boundingRect().adjusted(-12.0, -12.0, 12.0, 12.0))
            self._view.fit_scene()
            return

        self._positions = _layout_minimap(
            self._snapshot,
            orientation=self._orientation,
            collapsed_ids=self._collapsed_ids,
        )
        if not self._positions:
            self._scene.setSceneRect(QRectF())
            self._view.fit_scene()
            return

        by_id = {nd.node_id: nd for nd in self._snapshot.nodes}
        edge_pen = QPen(QColor(pal["BORDER"]), 1.0)

        # 1. Orthogonal connectors (z=0).
        for nid, (px, py) in self._positions.items():
            parent_nd = by_id[nid]
            valid_children = [cid for cid in parent_nd.child_ids if cid in self._positions]
            if not valid_children:
                continue
            for cid in valid_children:
                cx, cy = self._positions[cid]
                if self._orientation == "TD":
                    p_out = QPointF(px, py + BOX_H / 2.0)
                    c_in = QPointF(cx, cy - BOX_H / 2.0)
                    mid_y = (p_out.y() + c_in.y()) / 2.0
                    path = QPainterPath(p_out)
                    path.lineTo(p_out.x(), mid_y)
                    path.lineTo(c_in.x(), mid_y)
                    path.lineTo(c_in)
                elif self._orientation == "LR":
                    p_out = QPointF(px + BOX_W / 2.0, py)
                    c_in = QPointF(cx - BOX_W / 2.0, cy)
                    mid_x = (p_out.x() + c_in.x()) / 2.0
                    path = QPainterPath(p_out)
                    path.lineTo(mid_x, p_out.y())
                    path.lineTo(mid_x, c_in.y())
                    path.lineTo(c_in)
                else:
                    p_out = QPointF(px - BOX_W / 2.0, py)
                    c_in = QPointF(cx + BOX_W / 2.0, cy)
                    mid_x = (p_out.x() + c_in.x()) / 2.0
                    path = QPainterPath(p_out)
                    path.lineTo(mid_x, p_out.y())
                    path.lineTo(mid_x, c_in.y())
                    path.lineTo(c_in)
                edge_item = QGraphicsPathItem(path)
                edge_item.setPen(edge_pen)
                edge_item.setZValue(0.0)
                self._scene.addItem(edge_item)

        # 2. Readable 44x26 node boxes (z=2).
        valid_ids = set(self._positions)
        self._selected_ids &= valid_ids
        for nid, (x, y) in self._positions.items():
            nd = by_id[nid]
            item = _MiniNodeItem(
                nid,
                nd.is_leaf,
                pal,
                is_collapsed=(nid in self._collapsed_ids and not nd.is_leaf),
            )
            item.setPos(x, y)
            item.set_selected_state(nid in self._selected_ids)
            self._scene.addItem(item)
            self._node_items[nid] = item

        bounds = self._scene.itemsBoundingRect().adjusted(
            -_SCENE_PAD, -_SCENE_PAD, _SCENE_PAD, _SCENE_PAD
        )
        self._scene.setSceneRect(bounds)
        self._view.fit_scene()
        self._update_viewport_overlay()

    def _update_viewport_overlay(self) -> None:
        """No-op overlay hook (DEC-51): never paint a translucent box over mini-nodes."""
        if self._viewport_item is not None:
            self._scene.removeItem(self._viewport_item)
            self._viewport_item = None

    def _on_map_pan(self, map_pt: QPointF) -> None:
        if not self._positions:
            return
        map_rect = self._scene.sceneRect()
        c_rect = self._canvas_scene_rect
        if (
            map_rect.width() > 0
            and map_rect.height() > 0
            and c_rect.width() > 0
            and c_rect.height() > 0
        ):
            fx = (map_pt.x() - map_rect.left()) / map_rect.width()
            fy = (map_pt.y() - map_rect.top()) / map_rect.height()
            target = QPointF(
                c_rect.left() + fx * c_rect.width(),
                c_rect.top() + fy * c_rect.height(),
            )
        else:
            target = map_pt
        self.pan_requested.emit(target)

    # --- Theme, i18n, and lifecycle (MAY-04) -------------------------------

    def retheme(self, theme: str) -> None:
        """Switch minimap palette to ``theme`` and rebuild scene items."""
        self._theme = theme
        self._rebuild()

    def retranslate_ui(self) -> None:
        """Refresh empty-state caption on language switch."""
        if self._snapshot is None or not self._snapshot.nodes:
            self._rebuild()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)
