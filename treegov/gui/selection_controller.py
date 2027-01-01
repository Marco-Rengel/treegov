"""Symmetric ancestor/descendant node selection controller (Layer L2, REM-14, REM-15).

Architectural contract (docs/8.0.c §3.2, REM-14, REM-15, MAY-04):
- Pure Layer L2 QObject: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors.
- Consumes ``TreeViewSnapshot`` (Layer L1) with cycle-safe ``visited`` guards
  (MAY-04) on all parent/child traversals.
- Enforces symmetric ancestor/descendant exclusion (REM-14):
  ``conflicts(a, b) := is_ancestor(a, b) or is_ancestor(b, a)``.
  Rejects conflicting additions regardless of click order (parent->child or
  child->parent) and emits ``selection_conflict(str)`` without corrupting
  the existing selection.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Literal

from PySide6.QtCore import QObject, Signal

from treegov.gui.i18n import tr
from treegov.gui.view_models import NodeViewDTO, TreeViewSnapshot

__all__ = ["SelectionController", "SelectionStateLiteral"]

SelectionStateLiteral = Literal[
    "NONE", "SINGLE_INTERNAL", "SINGLE_LEAF", "MULTI_DISJOINT"
]


class SelectionController(QObject):
    """Tree-scoped selection bus with symmetric ancestor/descendant guard."""

    selection_changed = Signal(tuple)
    selection_conflict = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._nodes: dict[int, NodeViewDTO] = {}
        self._parent_map: dict[int, int | None] = {}
        self._children_map: dict[int, tuple[int, ...]] = {}
        self._is_leaf_map: dict[int, bool] = {}
        self._selected: set[int] = set()

    # --- Topology loading --------------------------------------------------

    def load_snapshot(self, snapshot: TreeViewSnapshot | None) -> None:
        """Load tree topology from an immutable TreeViewSnapshot (cycle-safe)."""
        self._nodes.clear()
        self._parent_map.clear()
        self._children_map.clear()
        self._is_leaf_map.clear()

        if snapshot is None:
            if self._selected:
                self._selected.clear()
                self.selection_changed.emit(())
            return

        by_id: dict[int, NodeViewDTO] = {nd.node_id: nd for nd in snapshot.nodes}
        # Cycle-safe traversal from root_id plus any remaining entries.
        visited: set[int] = set()
        stack: list[int] = [snapshot.root_id] if snapshot.root_id in by_id else []
        while stack:
            nid = stack.pop()
            if nid in visited:
                continue
            visited.add(nid)
            nd = by_id[nid]
            self._register_node(nd)
            for cid in nd.child_ids:
                if cid in by_id and cid not in visited:
                    stack.append(cid)

        for nid, nd in by_id.items():
            if nid not in visited:
                self._register_node(nd)

        # Retain only still-existing node IDs in selection.
        prev = tuple(sorted(self._selected))
        self._selected = {nid for nid in self._selected if nid in self._nodes}
        curr = tuple(sorted(self._selected))
        if curr != prev:
            self.selection_changed.emit(curr)

    def _register_node(self, node: NodeViewDTO) -> None:
        nid = node.node_id
        self._nodes[nid] = node
        self._parent_map[nid] = node.parent_id
        self._children_map[nid] = node.child_ids
        self._is_leaf_map[nid] = bool(node.is_leaf)

    # --- Symmetric ancestor/descendant guard (REM-14, MAY-04) --------------

    def is_ancestor(self, a: int, b: int) -> bool:
        """Return True iff node ``a`` is a strict ancestor of node ``b``."""
        if a == b or b not in self._parent_map:
            return False
        visited: set[int] = {b}
        cur = self._parent_map.get(b)
        while cur is not None:
            if cur == a:
                return True
            if cur in visited:
                break  # cycle guard (MAY-04)
            visited.add(cur)
            cur = self._parent_map.get(cur)
        return False

    def conflicts(self, a: int, b: int) -> bool:
        """Symmetric ancestor/descendant conflict predicate (REM-14)."""
        return self.is_ancestor(a, b) or self.is_ancestor(b, a)

    # --- Selection mutations -----------------------------------------------

    def select_single(self, node_id: int) -> bool:
        """Replace selection with a single valid node ID."""
        if node_id not in self._nodes:
            return False
        self._selected = {node_id}
        self.selection_changed.emit((node_id,))
        return True

    def toggle_node(self, node_id: int) -> bool:
        """Toggle ``node_id`` in multi-selection honoring symmetric REM-14."""
        if node_id not in self._nodes:
            return False
        if node_id in self._selected:
            self._selected.remove(node_id)
            self.selection_changed.emit(tuple(sorted(self._selected)))
            return True

        for existing in sorted(self._selected):
            if self.conflicts(node_id, existing):
                msg = tr("canvas_sel_conflict_fmt").format(a=existing, b=node_id)
                self.selection_conflict.emit(msg)
                return False

        self._selected.add(node_id)
        self.selection_changed.emit(tuple(sorted(self._selected)))
        return True

    def select_terminal_nodes(self) -> tuple[int, ...]:
        """Select all terminal leaves (disjoint by tree definition, REM-15)."""
        leaves = tuple(
            sorted(nid for nid, is_leaf in self._is_leaf_map.items() if is_leaf)
        )
        self._selected = set(leaves)
        self.selection_changed.emit(leaves)
        return leaves

    def select_terminal_by_predicate(
        self, predicate: Callable[[NodeViewDTO], bool]
    ) -> tuple[int, ...]:
        """Select terminal leaves matching ``predicate`` (REM-15)."""
        matched = tuple(
            sorted(
                nid
                for nid, nd in self._nodes.items()
                if nd.is_leaf and bool(predicate(nd))
            )
        )
        self._selected = set(matched)
        self.selection_changed.emit(matched)
        return matched

    def set_selection(self, node_ids: Sequence[int]) -> tuple[int, ...]:
        """Atomically clear and replace selection, emitting selection_changed at most once."""
        prev = tuple(sorted(self._selected))
        accepted: set[int] = set()
        for raw_nid in node_ids:
            nid = int(raw_nid)
            if nid not in self._nodes or nid in accepted:
                continue
            if any(self.conflicts(nid, existing) for existing in accepted):
                continue
            accepted.add(nid)
        curr = tuple(sorted(accepted))
        self._selected = accepted
        if curr != prev:
            self.selection_changed.emit(curr)
        return curr

    def clear(self) -> None:
        """Clear all selected nodes."""
        if not self._selected:
            return
        self._selected.clear()
        self.selection_changed.emit(())

    # --- Queries -----------------------------------------------------------

    def selected_ids(self) -> tuple[int, ...]:
        """Return currently selected node IDs in ascending order."""
        return tuple(sorted(self._selected))

    def selection_state(self) -> SelectionStateLiteral:
        """Return declarative selection state for ActionContext / ActionPolicy."""
        if not self._selected:
            return "NONE"
        if len(self._selected) == 1:
            nid = next(iter(self._selected))
            return "SINGLE_LEAF" if self._is_leaf_map.get(nid, False) else "SINGLE_INTERNAL"
        return "MULTI_DISJOINT"

    def find_nodes(self, query: str) -> list[int]:
        """Find matching node IDs by ID, split_feature, edge label, or class."""
        needle = str(query).strip().lower()
        if not needle:
            return []
        matches: list[int] = []
        for nid in sorted(self._nodes):
            nd = self._nodes[nid]
            fields = (
                str(nid),
                f"node {nid}",
                nd.split_feature or "",
                nd.edge_label_from_parent or "",
                nd.predicted_class or "",
            )
            if any(needle in field.lower() for field in fields):
                matches.append(nid)
        return matches
