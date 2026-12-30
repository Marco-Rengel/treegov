"""Automated headless GUI and AST tests for Ola 3B TreeCanvas and TreeMapV2."""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QGraphicsTextItem,
    QGraphicsView,
)

from treegov.gui.app import create_app
from treegov.gui.i18n import language_bus, set_language
from treegov.gui.node_context_menu import (
    MIN_BANKING_REASON_LEN,
    PruneBranchReasonDialog,
    build_node_context_menu,
)
from treegov.gui.node_item import NODE_DISPLAY_MODES, NODE_H, NODE_W, NodeItem
from treegov.gui.selection_controller import SelectionController
from treegov.gui.theme import apply_palette, apply_theme
from treegov.gui.tree_canvas import (
    LARGE_TREE_THRESHOLD,
    ORIENTATIONS,
    TreeCanvas,
    layout_snapshot,
)
from treegov.gui.tree_map import (
    MAX_READABLE_SCALE,
    MIN_READABLE_SCALE,
    TreeMapV2Widget,
)
from treegov.gui.view_models import GovernanceStamp, NodeViewDTO, TreeViewSnapshot

REPO_ROOT = Path(__file__).resolve().parent.parent

OLA3B_MODULES: tuple[str, ...] = (
    "node_item.py",
    "selection_controller.py",
    "node_context_menu.py",
    "tree_canvas.py",
    "tree_map.py",
)

NO_HEX_MODULES: tuple[str, ...] = (
    "selection_controller.py",
    "node_context_menu.py",
    "tree_canvas.py",
    "tree_map.py",
)

FORBIDDEN_IMPORTS: frozenset[str] = frozenset(
    {
        "treegov.core",
        "numpy",
        "pandas",
        "scipy",
        "sklearn",
        "scikit-learn",
        "scikit_learn",
        "statsmodels",
        "xgboost",
        "lightgbm",
        "catboost",
        "torch",
        "optbinning",
        "scorecardpy",
        "tensorflow",
        "keras",
    }
)


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = create_app([])
    apply_palette("light", app)
    apply_theme("light", app)
    return app


def _make_snapshot(
    *,
    mode: str = "BANKING",
    sample: str = "Training",
    sample_locked: bool = False,
) -> TreeViewSnapshot:
    apply_j = mode != "RESEARCH"
    floor = 0.0005 if mode == "BANKING" else (0.0003 if mode == "CUSTOM" else None)
    stamp = GovernanceStamp.from_summary_fields(
        governance_mode=mode,
        params_fingerprint="fp_test_01",
        apply_jeffreys=apply_j,
        pd_floor=floor,
        manual_overrides_count=0,
    )
    n0 = NodeViewDTO(
        node_id=0,
        parent_id=None,
        depth=0,
        child_ids=(1, 2),
        is_leaf=False,
        n=1000,
        pct_total=1.0,
        n_events=(100, 900),
        w_events=(100.0, 900.0),
        event_rates=(0.10, 0.90),
        class_labels=("Bad", "Good"),
        target_class_index=0,
        predicted_class="Good",
        gini_impurity=0.180,
        split_feature="income",
        split_stat_label="Adj. P-value: 0.001 | Chi-square: 42.1",
        edge_label_from_parent=None,
        leaf_reason=None,
        sample_n=300 if sample != "Training" else None,
        sample_event_rate=0.11 if sample != "Training" else None,
        is_pruned_override=False,
    )
    n1 = NodeViewDTO(
        node_id=1,
        parent_id=0,
        depth=1,
        child_ids=(3, 4),
        is_leaf=False,
        n=400,
        pct_total=0.40,
        n_events=(80, 320),
        w_events=(80.0, 320.0),
        event_rates=(0.20, 0.80),
        class_labels=("Bad", "Good"),
        target_class_index=0,
        predicted_class="Good",
        gini_impurity=0.320,
        split_feature="region",
        split_stat_label="Adj. P-value: 0.01 | Chi-square: 12.5",
        edge_label_from_parent="<= 35000",
        leaf_reason=None,
        sample_n=120 if sample != "Training" else None,
        sample_event_rate=0.22 if sample != "Training" else None,
        is_pruned_override=False,
    )
    n2 = NodeViewDTO(
        node_id=2,
        parent_id=0,
        depth=1,
        child_ids=(),
        is_leaf=True,
        n=600,
        pct_total=0.60,
        n_events=(20, 580),
        w_events=(20.0, 580.0),
        event_rates=(0.033, 0.967),
        class_labels=("Bad", "Good"),
        target_class_index=0,
        predicted_class="Good",
        gini_impurity=0.064,
        split_feature=None,
        split_stat_label=None,
        edge_label_from_parent="> 35000",
        leaf_reason="min_child_size",
        sample_n=180 if sample != "Training" else None,
        sample_event_rate=0.04 if sample != "Training" else None,
        is_pruned_override=True,
    )
    n3 = NodeViewDTO(
        node_id=3,
        parent_id=1,
        depth=2,
        child_ids=(),
        is_leaf=True,
        n=150,
        pct_total=0.15,
        n_events=(45, 105),
        w_events=(45.0, 105.0),
        event_rates=(0.30, 0.70),
        class_labels=("Bad", "Good"),
        target_class_index=0,
        predicted_class="Bad",
        gini_impurity=0.420,
        split_feature=None,
        split_stat_label=None,
        edge_label_from_parent="{North}",
        leaf_reason="max_depth",
        sample_n=50 if sample != "Training" else None,
        sample_event_rate=0.28 if sample != "Training" else None,
        is_pruned_override=False,
    )
    n4 = NodeViewDTO(
        node_id=4,
        parent_id=1,
        depth=2,
        child_ids=(),
        is_leaf=True,
        n=250,
        pct_total=0.25,
        n_events=(35, 215),
        w_events=(35.0, 215.0),
        event_rates=(0.14, 0.86),
        class_labels=("Bad", "Good"),
        target_class_index=0,
        predicted_class="Good",
        gini_impurity=0.241,
        split_feature=None,
        split_stat_label=None,
        edge_label_from_parent="{South}",
        leaf_reason="max_depth",
        sample_n=70 if sample != "Training" else None,
        sample_event_rate=0.12 if sample != "Training" else None,
        is_pruned_override=False,
    )
    return TreeViewSnapshot(
        tree_id="tree-1",
        tree_name="Tree 1",
        active_sample=sample,  # type: ignore[arg-type]
        sample_locked=sample_locked,
        root_id=0,
        nodes=(n0, n1, n2, n3, n4),
        target_name="bad_flag",
        target_type="binary",
        class_labels=("Bad", "Good"),
        target_class_index=0,
        method="CHAID",
        stamp=stamp,
        sample_projection_available=True,
    )


def test_node_item_geometry_white_sheet_tristate_and_projection(
    qapp: QApplication,
) -> None:
    snap_bank = _make_snapshot(mode="BANKING", sample="Training")
    leaf_low = snap_bank.nodes[2]   # rate=0.033 (<0.05) + is_pruned_override=True
    leaf_high = snap_bank.nodes[3]  # rate=0.30 (>=0.15)

    item_bank = NodeItem(leaf_low, governance_mode="BANKING", theme="dark")
    assert item_bank.boundingRect() == QRectF(0.0, 0.0, NODE_W, NODE_H)
    assert NODE_W == 220.0 and NODE_H == 110.0
    assert item_bank.header_color_token() == "STATUS_OK"
    assert "[P]" in item_bank.header_text()
    assert item_bank.total_row_text() == "Total (60.00) 600"
    assert item_bank.footer_text() == "Impurity (I_G): 0.064"
    assert "Impurity (I_G): 0.064" in item_bank.toolTip()
    assert "Gini:" not in item_bank.footer_text()

    item_crit = NodeItem(leaf_high, governance_mode="BANKING", theme="light")
    assert item_crit.header_color_token() == "STATUS_CRIT"

    # RESEARCH: neutral header, zero Basel traffic lights.
    item_res = NodeItem(leaf_high, governance_mode="RESEARCH", theme="light")
    assert item_res.header_color_token() == "MODE_RESEARCH_FG"

    # CUSTOM: relative-to-root risk coloring + warning symbol on leaves (DEC-62).
    item_cust = NodeItem(
        leaf_high, governance_mode="CUSTOM", root_rate=0.10, theme="light"
    )
    assert item_cust.header_color_token() == "STATUS_CRIT"
    assert "⚠" in item_cust.header_text()

    # Testing/OOT projection (EXT-01) paints cleanly on white sheet even in dark theme.
    snap_test = _make_snapshot(mode="BANKING", sample="Testing", sample_locked=True)
    item_proj = NodeItem(
        snap_test.nodes[2],
        governance_mode="BANKING",
        active_sample="Testing",
        theme="dark",
    )
    assert item_proj.total_row_text() == "Total (60.00) 180"
    img = QImage(int(NODE_W), int(NODE_H), QImage.Format.Format_ARGB32)
    painter = QPainter(img)
    item_proj.paint(painter, None, None)
    painter.end()
    # Non-predicted row background stays fixed white sheet (#FFFFFF) even under dark theme,
    # while the predicted-class row (row 1 = Good at y=55) carries a subtle highlight band (DEC-72).
    assert img.pixelColor(int(NODE_W // 2), 42).name().upper() == "#FFFFFF"
    assert img.pixelColor(int(NODE_W // 2), 55).name().upper() != "#FFFFFF"


def test_selection_controller_symmetric_rem14_find_and_cycle_guard(
    qapp: QApplication,
) -> None:
    set_language("en")
    ctrl = SelectionController()
    snap = _make_snapshot()
    ctrl.load_snapshot(snap)
    conflicts: list[str] = []
    ctrl.selection_conflict.connect(conflicts.append)

    # Symmetric REM-14: parent -> child rejected.
    ctrl.select_single(1)
    assert ctrl.selection_state() == "SINGLE_INTERNAL"
    assert ctrl.toggle_node(3) is False
    assert ctrl.selected_ids() == (1,)
    assert len(conflicts) == 1

    # Symmetric REM-14: child -> parent rejected.
    ctrl.select_single(3)
    assert ctrl.selection_state() == "SINGLE_LEAF"
    assert ctrl.toggle_node(1) is False
    assert ctrl.toggle_node(0) is False
    assert ctrl.selected_ids() == (3,)
    assert len(conflicts) == 3

    # Disjoint sibling/cousin allowed.
    assert ctrl.toggle_node(2) is True
    assert ctrl.selected_ids() == (2, 3)
    assert ctrl.selection_state() == "MULTI_DISJOINT"

    # Terminal nodes selection (REM-15).
    leaves = ctrl.select_terminal_nodes()
    assert leaves == (2, 3, 4)

    # Find nodes by id, split_feature, edge label, and class.
    assert 0 in ctrl.find_nodes("income")
    assert 3 in ctrl.find_nodes("North")
    assert 2 in ctrl.find_nodes("node 2")

    # Cycle guard (MAY-04): artificially cyclic parent_map does not infinite-loop.
    ctrl._parent_map[0] = 1
    assert ctrl.is_ancestor(999, 0) is False


def test_node_context_menu_zero_simulation_and_banking_reason_dialog(
    qapp: QApplication,
) -> None:
    set_language("en")
    snap = _make_snapshot(mode="BANKING", sample="Training", sample_locked=False)
    internal = snap.nodes[1]
    leaf = snap.nodes[2]

    menu = build_node_context_menu(internal, "BANKING", sample_locked=False, theme="light")
    real_actions = [a for a in menu.actions() if not a.isSeparator()]
    assert len(real_actions) == 4
    texts_lower = " ".join(a.text().lower() for a in real_actions)
    for forbidden in ("grow", "select predictor", "surrogate", "define split"):
        assert forbidden not in texts_lower
    assert real_actions[0].isEnabled() is True

    # Locked in Testing/OOT.
    menu_locked = build_node_context_menu(internal, "BANKING", sample_locked=True, theme="dark")
    assert [a for a in menu_locked.actions() if not a.isSeparator()][0].isEnabled() is False

    # Disabled on leaf.
    menu_leaf = build_node_context_menu(leaf, "BANKING", sample_locked=False, theme="light")
    assert [a for a in menu_leaf.actions() if not a.isSeparator()][0].isEnabled() is False

    # BANKING PruneBranchReasonDialog requires >= 10 chars (DEC-31).
    dlg = PruneBranchReasonDialog(1, "BANKING", theme="light")
    ok_btn = dlg._buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_btn is not None
    assert not ok_btn.isEnabled()
    dlg._txt_reason.setPlainText("short")
    assert not ok_btn.isEnabled()
    dlg.accept()
    assert dlg.result() != QDialog.DialogCode.Accepted

    dlg._txt_reason.setPlainText("Monotonicity alignment with risk policy.")
    assert len("Monotonicity alignment with risk policy.") >= MIN_BANKING_REASON_LEN
    assert ok_btn.isEnabled()
    cat, reason = dlg.result_payload()
    assert cat == "Business Policy"
    assert "Monotonicity" in reason
    dlg.close()

    # CUSTOM shows amber banner and allows optional reason.
    dlg_c = PruneBranchReasonDialog(1, "CUSTOM", theme="light")
    assert not dlg_c._custom_banner.isHidden()
    assert dlg_c._buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
    dlg_c.close()


def test_tree_canvas_layout_zoom_find_export_retheme_and_detach(
    qapp: QApplication,
) -> None:
    snap = _make_snapshot()
    # Deterministic layout check.
    assert layout_snapshot(snap) == layout_snapshot(snap)

    canvas = TreeCanvas(theme="light")
    zooms: list[int] = []
    canvas.zoom_changed.connect(zooms.append)
    canvas.set_snapshot(snap)
    assert len(canvas._node_items) == 5

    # Zoom clamped strictly to [10%, 500%].
    canvas.set_zoom_pct(5)
    assert canvas.zoom_pct() == 10
    canvas.set_zoom_pct(900)
    assert canvas.zoom_pct() == 500
    assert 10 in zooms and 500 in zooms

    # Find Node bar selects and centers matching node.
    canvas.show_find_bar()
    canvas._edt_find.setText("region")
    assert canvas.selection.selected_ids() == (1,)
    canvas.hide_find_bar()

    # Export image & live retheme.
    img = canvas.render_to_image(scale=1.0)
    assert not img.isNull() and img.width() > 0 and img.height() > 0
    canvas.retheme("dark")
    canvas.retheme("light")

    # Clean bus detachment (MAY-04).
    assert canvas._bus_connected is True
    canvas.close()
    assert canvas._bus_connected is False
    language_bus.language_changed.emit("es")
    set_language("en")


def test_ola3h_node_header_and_centered_split_blocks(qapp: QApplication) -> None:
    snap = _make_snapshot()
    internal_root = snap.nodes[0]
    root_item = NodeItem(internal_root, governance_mode="BANKING", theme="light")
    assert root_item.header_text() == "Node 0"
    assert internal_root.split_feature not in root_item.header_text()
    assert root_item.footer_text() == "Impurity (I_G): 0.180"
    assert "Impurity (I_G): 0.180" in root_item.toolTip()

    canvas = TreeCanvas(theme="light")
    try:
        canvas.set_snapshot(snap)
        text_items = [
            it for it in canvas._scene.items() if isinstance(it, QGraphicsTextItem)
        ]

        # Target + active sample title centered above Node 0 (B9).
        root_x, root_y = canvas._positions[0]
        root_cx = root_x + NODE_W / 2.0
        target_items = [
            it
            for it in text_items
            if "bad_flag (Bad)" in it.toPlainText()
            and "Training" in it.toPlainText()
        ]
        assert len(target_items) == 1
        t_item = target_items[0]
        t_cx = t_item.pos().x() + t_item.boundingRect().width() / 2.0
        assert abs(t_cx - root_cx) < 1.0
        assert t_item.pos().y() + t_item.boundingRect().height() <= root_y

        # Centered split blocks below every internal node (Node 0 and Node 1).
        for nd in (snap.nodes[0], snap.nodes[1]):
            px, py = canvas._positions[nd.node_id]
            p_bottom_x = px + NODE_W / 2.0
            p_bottom_y = py + NODE_H
            matches = [
                it
                for it in text_items
                if nd.split_feature in it.toPlainText()
                and nd.split_stat_label in it.toPlainText()
            ]
            assert len(matches) == 1
            sp_item = matches[0]
            sp_cx = sp_item.pos().x() + sp_item.boundingRect().width() / 2.0
            assert abs(sp_cx - p_bottom_x) < 1.0
            assert sp_item.pos().y() >= p_bottom_y
    finally:
        canvas.close()


def _make_wide_snapshot(n_leaves: int = 16) -> TreeViewSnapshot:
    """Build a balanced binary tree snapshot with ``n_leaves`` leaves for minimap tests."""
    stamp = GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint="fp_wide_01",
        apply_jeffreys=True,
        pd_floor=0.0005,
        manual_overrides_count=0,
    )
    nodes: list[NodeViewDTO] = []
    next_id = 0
    # Build complete binary tree with depth = log2(n_leaves).
    depth_levels: list[list[int]] = []
    width = 1
    while width <= n_leaves:
        lvl = list(range(next_id, next_id + width))
        next_id += width
        depth_levels.append(lvl)
        width *= 2
    max_d = len(depth_levels) - 1
    for d, lvl in enumerate(depth_levels):
        for idx, nid in enumerate(lvl):
            parent_id = None if d == 0 else depth_levels[d - 1][idx // 2]
            is_leaf = d == max_d
            child_ids = () if is_leaf else (
                depth_levels[d + 1][2 * idx],
                depth_levels[d + 1][2 * idx + 1],
            )
            nodes.append(
                NodeViewDTO(
                    node_id=nid,
                    parent_id=parent_id,
                    depth=d,
                    child_ids=child_ids,
                    is_leaf=is_leaf,
                    n=100,
                    pct_total=1.0 / max(1, len(lvl)),
                    n_events=(10, 90),
                    w_events=(10.0, 90.0),
                    event_rates=(0.10, 0.90),
                    class_labels=("Bad", "Good"),
                    target_class_index=0,
                    predicted_class="Good",
                    gini_impurity=0.18,
                    split_feature=None if is_leaf else f"f{d}",
                    split_stat_label=None if is_leaf else "p=0.01",
                    edge_label_from_parent=None if d == 0 else (f"<= {idx}" if idx % 2 == 0 else f"> {idx}"),
                    leaf_reason="max_depth" if is_leaf else None,
                    sample_n=None,
                    sample_event_rate=None,
                    is_pruned_override=False,
                )
            )
    return TreeViewSnapshot(
        tree_id="tree-wide",
        tree_name="Wide Tree",
        active_sample="Training",
        sample_locked=False,
        root_id=0,
        nodes=tuple(nodes),
        target_name="bad_flag",
        target_type="binary",
        class_labels=("Bad", "Good"),
        target_class_index=0,
        method="CHAID",
        stamp=stamp,
        sample_projection_available=False,
    )


def test_tree_map_v2_snapshot_viewport_click_and_retheme(qapp: QApplication) -> None:
    snap = _make_snapshot()
    tmap = TreeMapV2Widget(theme="light")
    assert isinstance(tmap._view, QGraphicsView)
    tmap.resize(240, 180)
    tmap.show()
    qapp.processEvents()
    tmap.set_snapshot(snap)
    tmap.set_selected_nodes({2})
    tmap.update_viewport(QRectF(0.0, 0.0, 300.0, 200.0), QRectF(-20.0, -20.0, 800.0, 600.0))

    assert 0 in tmap._node_items
    assert tmap._viewport_item is None
    assert MIN_READABLE_SCALE <= tmap.current_scale() <= MAX_READABLE_SCALE

    # Every node ID label is pixel-centered at (0.0, 0.0) with QTransform offset (DEC-51).
    for item in tmap._node_items.values():
        bounds = item._label.boundingRect()
        assert item._label.pos() == QPointF(0.0, 0.0)
        xform = item._label.transform()
        assert abs(xform.dx() - (-bounds.width() / 2.0)) < 1e-6
        assert abs(xform.dy() - (-bounds.height() / 2.0)) < 1e-6

    # Click directly on Node 0 and Node 2 in the QGraphicsView -> emits node_clicked(nid).
    clicked: list[int] = []
    tmap.node_clicked.connect(clicked.append)
    for target_nid in (0, 2):
        pt_vp = QPointF(tmap._view.mapFromScene(tmap._node_items[target_nid].scenePos()))
        ev = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            pt_vp,
            pt_vp,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        tmap._view.mousePressEvent(ev)
    assert clicked == [0, 2]

    tmap.retheme("dark")
    tmap.close()
    assert tmap._bus_connected is False

    # Wide 16-leaf tree keeps scale >= MIN_READABLE_SCALE (0.45) and enables scrollbars.
    wide_snap = _make_wide_snapshot(16)
    tmap_wide = TreeMapV2Widget(theme="light")
    tmap_wide.resize(180, 160)
    tmap_wide.show()
    qapp.processEvents()
    tmap_wide.set_snapshot(wide_snap)
    assert tmap_wide.current_scale() >= MIN_READABLE_SCALE - 1e-6
    assert (
        tmap_wide._view.horizontalScrollBarPolicy()
        == Qt.ScrollBarPolicy.ScrollBarAsNeeded
    )
    tmap_wide.close()


def test_dec49_orientations_display_modes_collapse_and_sample_header(
    qapp: QApplication,
) -> None:
    set_language("en")
    snap = _make_snapshot()

    # 1. Orientations TD, LR, RL preserve node IDs with axis-appropriate geometry.
    assert ORIENTATIONS == ("TD", "LR", "RL")
    pos_td = layout_snapshot(snap, orientation="TD")
    pos_lr = layout_snapshot(snap, orientation="LR")
    pos_rl = layout_snapshot(snap, orientation="RL")
    assert set(pos_td) == set(pos_lr) == set(pos_rl) == {0, 1, 2, 3, 4}
    assert pos_td[0][1] < pos_td[1][1] < pos_td[3][1]
    assert pos_lr[0][0] < pos_lr[1][0] < pos_lr[3][0]
    assert pos_rl[0][0] > pos_rl[1][0] > pos_rl[3][0]

    # 2. NodeItem display modes ("both", "table", "chart") paint cleanly.
    assert NODE_DISPLAY_MODES == ("both", "table", "chart")
    for mode in NODE_DISPLAY_MODES:
        item = NodeItem(snap.nodes[0], display_mode=mode, theme="light")
        assert item.display_mode == mode
        assert item.has_collapse_button is True
        img = QImage(int(NODE_W), int(NODE_H), QImage.Format.Format_ARGB32)
        painter = QPainter(img)
        item.paint(painter, None, None)
        painter.end()
        assert not img.isNull()

    # 3. TreeCanvas orientation, display_mode, collapse/expand, and TreeMapV2 sync.
    canvas = TreeCanvas(theme="light")
    tmap = TreeMapV2Widget(theme="light")
    canvas.orientation_changed.connect(tmap.set_orientation)
    canvas.collapsed_changed.connect(tmap.set_collapsed_nodes)
    try:
        canvas.set_snapshot(snap)
        tmap.set_snapshot(snap)

        for orient in ("LR", "RL", "TD"):
            canvas.set_orientation(orient)
            assert canvas.orientation() == orient
            assert tmap.orientation() == orient

        for dmode in ("table", "chart", "both"):
            canvas.set_node_display_mode(dmode)
            assert canvas.node_display_mode() == dmode
            assert all(it.display_mode == dmode for it in canvas._node_items.values())

        # Collapse Node 1 -> hides children 3 and 4 in both TreeCanvas and TreeMapV2.
        canvas.toggle_node_collapsed(1)
        assert 1 in canvas.collapsed_node_ids()
        assert set(canvas._node_items) == {0, 1, 2}
        assert set(tmap._node_items) == {0, 1, 2}
        assert canvas._node_items[1].is_collapsed is True

        # Toggle again -> restores children 3 and 4.
        canvas.toggle_node_collapsed(1)
        assert canvas.collapsed_node_ids() == frozenset()
        assert set(canvas._node_items) == {0, 1, 2, 3, 4}
        assert set(tmap._node_items) == {0, 1, 2, 3, 4}

        # 4. Target + active sample header above Node 0 for Training, Testing, OOT.
        for sample_name, expected_token in (
            ("Training", "Training"),
            ("Testing", "Testing"),
            ("OOT", "OOT"),
        ):
            s_snap = _make_snapshot(
                sample=sample_name, sample_locked=(sample_name != "Training")
            )
            canvas.set_snapshot(s_snap)
            texts = [
                it.toPlainText()
                for it in canvas._scene.items()
                if isinstance(it, QGraphicsTextItem)
            ]
            assert any(
                "bad_flag (Bad)" in txt and expected_token in txt for txt in texts
            ), f"Missing sample header for {sample_name}: {texts}"
    finally:
        canvas.close()
        tmap.close()


def test_dec62_relative_to_root_risk_coloring_research_neutral_and_crisp_edges(
    qapp: QApplication,
) -> None:
    """Verify DEC-62: RESEARCH uniform neutral, BANKING/CUSTOM relative to r_0, crisp 1.4px edges."""
    from PySide6.QtWidgets import QGraphicsPathItem
    from treegov.gui.theme import PALETTES

    # High-default portfolio: root_rate = 0.25 -> green < 0.175, amber [0.175, 0.325], red > 0.325
    stamp_bank = GovernanceStamp.from_summary_fields(
        governance_mode="BANKING",
        params_fingerprint="fp_dec62_bank",
        apply_jeffreys=True,
        pd_floor=0.0005,
        manual_overrides_count=0,
    )
    n0 = NodeViewDTO(
        node_id=0, parent_id=None, depth=0, child_ids=(1, 2, 3), is_leaf=False,
        n=1000, pct_total=1.0, n_events=(250, 750), w_events=(250.0, 750.0),
        event_rates=(0.25, 0.75), class_labels=("1", "0"), target_class_index=0,
        predicted_class="0", gini_impurity=0.375, split_feature="score",
        split_stat_label=None, edge_label_from_parent=None, leaf_reason=None,
        sample_n=None, sample_event_rate=None, is_pruned_override=False,
    )
    # 0.15 < 0.7 * 0.25 (0.175) -> green (STATUS_OK) even though >= 0.15 old fixed cutoff
    n1 = NodeViewDTO(
        node_id=1, parent_id=0, depth=1, child_ids=(), is_leaf=True,
        n=400, pct_total=0.4, n_events=(60, 340), w_events=(60.0, 340.0),
        event_rates=(0.15, 0.85), class_labels=("1", "0"), target_class_index=0,
        predicted_class="0", gini_impurity=0.255, split_feature=None,
        split_stat_label=None, edge_label_from_parent="<= 10", leaf_reason="max_depth",
        sample_n=None, sample_event_rate=None, is_pruned_override=False,
    )
    # 0.25 in [0.175, 0.325] -> amber (STATUS_WARN)
    n2 = NodeViewDTO(
        node_id=2, parent_id=0, depth=1, child_ids=(), is_leaf=True,
        n=300, pct_total=0.3, n_events=(75, 225), w_events=(75.0, 225.0),
        event_rates=(0.25, 0.75), class_labels=("1", "0"), target_class_index=0,
        predicted_class="0", gini_impurity=0.375, split_feature=None,
        split_stat_label=None, edge_label_from_parent="(10, 20]", leaf_reason="max_depth",
        sample_n=None, sample_event_rate=None, is_pruned_override=False,
    )
    # 0.35 > 1.3 * 0.25 (0.325) -> red (STATUS_CRIT)
    n3 = NodeViewDTO(
        node_id=3, parent_id=0, depth=1, child_ids=(), is_leaf=True,
        n=300, pct_total=0.3, n_events=(105, 195), w_events=(105.0, 195.0),
        event_rates=(0.35, 0.65), class_labels=("1", "0"), target_class_index=0,
        predicted_class="0", gini_impurity=0.455, split_feature=None,
        split_stat_label=None, edge_label_from_parent="> 20", leaf_reason="max_depth",
        sample_n=None, sample_event_rate=None, is_pruned_override=False,
    )
    snap_high_pd = TreeViewSnapshot(
        tree_id="t-high-pd", tree_name="High PD", active_sample="Training",
        sample_locked=False, root_id=0, nodes=(n0, n1, n2, n3),
        target_name="y", target_type="binary", class_labels=("1", "0"),
        target_class_index=0, method="CRT", stamp=stamp_bank,
        sample_projection_available=False,
    )

    canvas = TreeCanvas(theme="light")
    try:
        canvas.set_snapshot(snap_high_pd)
        assert canvas._node_items[0].header_color_token() == "ACCENT"
        assert canvas._node_items[0].root_rate == pytest.approx(0.25)
        assert canvas._node_items[1].header_color_token() == "STATUS_OK"
        assert canvas._node_items[2].header_color_token() == "STATUS_WARN"
        assert canvas._node_items[3].header_color_token() == "STATUS_CRIT"

        # Crisp orthogonal connectors using FG_SECONDARY and 1.4px width
        path_items = [
            it for it in canvas._scene.items() if isinstance(it, QGraphicsPathItem)
        ]
        assert len(path_items) >= 1
        pen = path_items[0].pen()
        assert pen.widthF() == pytest.approx(1.4)
        assert pen.color().name().upper() == PALETTES["light"]["FG_SECONDARY"].upper()

        # RESEARCH mode: uniform neutral header on root and ALL descendants
        snap_res = _make_snapshot(mode="RESEARCH", sample="Training")
        canvas.set_snapshot(snap_res)
        for nid, item in canvas._node_items.items():
            assert item.header_color_token() == "MODE_RESEARCH_FG", f"node {nid}"

        # CUSTOM mode: root stays ACCENT, descendants use relative-to-root risk coloring
        snap_cust = _make_snapshot(mode="CUSTOM", sample="Training")
        canvas.set_snapshot(snap_cust)
        assert canvas._node_items[0].header_color_token() == "ACCENT"
        assert canvas._node_items[2].header_color_token() == "STATUS_OK"   # 0.033 < 0.07
        assert canvas._node_items[3].header_color_token() == "STATUS_CRIT"  # 0.30 > 0.13

        # r_0 <= 0 edge case -> green/neutral STATUS_OK
        item_zero_r0 = NodeItem(n1, governance_mode="BANKING", root_rate=0.0, theme="light")
        assert item_zero_r0.header_color_token() == "STATUS_OK"
    finally:
        canvas.close()
        canvas.deleteLater()


def test_phase9_2i_split_block_centering_and_collapse_bar_clearance(
    qapp: QApplication,
) -> None:
    """Verify split block textWidth/AlignHCenter across TD/LR/RL and 18px bar clearance."""
    from treegov.gui.node_item import BAR_H
    from treegov.gui.tree_canvas import H_GAP_LR

    snap = _make_snapshot()
    canvas = TreeCanvas(theme="light")
    try:
        canvas.set_snapshot(snap)
        for orient in ("TD", "LR", "RL"):
            canvas.set_orientation(orient)
            text_items = [
                it for it in canvas._scene.items() if isinstance(it, QGraphicsTextItem)
            ]
            for nd in (snap.nodes[0], snap.nodes[1]):
                px, py = canvas._positions[nd.node_id]
                matches = [
                    it
                    for it in text_items
                    if nd.split_feature in it.toPlainText()
                    and nd.split_stat_label in it.toPlainText()
                ]
                assert len(matches) == 1
                sp_item = matches[0]
                assert sp_item.textWidth() > 0.0
                align = sp_item.document().defaultTextOption().alignment()
                assert bool(align & Qt.AlignmentFlag.AlignHCenter)

                sp_cx = sp_item.pos().x() + sp_item.boundingRect().width() / 2.0
                if orient == "TD":
                    expected_cx = px + NODE_W / 2.0
                elif orient == "LR":
                    p_out_x = px + NODE_W
                    fork_x = p_out_x + H_GAP_LR * 0.48
                    expected_cx = (p_out_x + fork_x) / 2.0
                else:
                    p_out_x = px
                    fork_x = p_out_x - H_GAP_LR * 0.48
                    expected_cx = (p_out_x + fork_x) / 2.0
                assert abs(sp_cx - expected_cx) < 1.0
    finally:
        canvas.close()
        canvas.deleteLater()

    # Internal node stacked proportion bar reserves 18px on the right for [-]/[+] button.
    internal_item = NodeItem(snap.nodes[0], display_mode="both", theme="light")
    assert internal_item.has_collapse_button is True
    img = QImage(int(NODE_W), int(NODE_H), QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    internal_item.paint(painter, None, None)
    painter.end()

    bar_mid_y = int(NODE_H - BAR_H / 2.0 - 5.0)
    btn_left = int(internal_item.collapse_button_rect().left())
    # Gap between bar right edge (195) and collapse button left (205) stays pure white.
    for probe_x in range(197, btn_left - 1):
        assert img.pixelColor(probe_x, bar_mid_y).name().upper() == "#FFFFFF"


def test_dec86_node_cards_localized_en_es_and_live_switch(
    qapp: QApplication,
) -> None:
    """DEC-86: Tree node cards localize Node {id} / Category in EN and ES."""
    from treegov.gui.i18n import get_language, language_bus, set_language, tr

    prev_lang = get_language()
    snap = _make_snapshot()
    canvas = TreeCanvas(theme="light")
    try:
        set_language("en")
        language_bus.language_changed.emit("en")
        canvas.set_snapshot(snap)
        assert canvas._node_items[0].header_text() == "Node 0"
        assert tr("node_card_col_category") == "Category"

        set_language("es")
        language_bus.language_changed.emit("es")
        qapp.processEvents()
        assert canvas._node_items[0].header_text() == "Nodo 0"
        assert tr("node_card_col_category") == "Categoría"

        # Painting in Spanish succeeds cleanly with zero exceptions.
        img = QImage(int(NODE_W), int(NODE_H), QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        canvas._node_items[0].paint(painter, None, None)
        painter.end()

        set_language("en")
        language_bus.language_changed.emit("en")
        qapp.processEvents()
        assert canvas._node_items[0].header_text() == "Node 0"
    finally:
        canvas.close()
        canvas.deleteLater()
        set_language(prev_lang)
        language_bus.language_changed.emit(prev_lang)


def test_ola3b_ast_guardrails() -> None:
    hex_re = re.compile(r"#[0-9A-Fa-f]{6}\b")
    theme_light_re = re.compile(r'theme\s*=\s*["\']light["\']')

    for filename in OLA3B_MODULES:
        path = REPO_ROOT / "treegov" / "gui" / filename
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM in {filename}"
        assert b"\r\n" not in raw, f"CRLF in {filename}"
        text = raw.decode("utf-8")

        if filename in NO_HEX_MODULES:
            assert not hex_re.search(text), f"Inline hex color in {filename}"
        assert not theme_light_re.search(text), f"Hardcoded theme='light' in {filename}"
        assert "TODO(zona_gris)" not in text, f"TODO(zona_gris) in {filename}"

        tree = ast.parse(text, filename=filename)
        for node in ast.walk(tree):
            assert not isinstance(node, ast.Assert), f"Production assert in {filename}"
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root not in FORBIDDEN_IMPORTS and not (
                        alias.name == "treegov.core" or alias.name.startswith("treegov.core.")
                    ), f"Forbidden import {alias.name} in {filename}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                assert root not in FORBIDDEN_IMPORTS and not (
                    node.module == "treegov.core" or node.module.startswith("treegov.core.")
                ), f"Forbidden import {node.module} in {filename}"
