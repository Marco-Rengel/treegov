"""Offscreen GUI and architecture tests for Phase 9.4B (DEC-77)."""

from __future__ import annotations

import ast
import os
import re
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QUndoStack  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialogButtonBox  # noqa: E402

from treegov.gui import view_models  # noqa: E402
from treegov.gui._shell_interactive_wiring import (  # noqa: E402
    _StructuralEditCommand,
    push_structural_edit,
    run_quick_structural_edit,
)
from treegov.gui._shell_mrm_wiring import open_manual_override_dialog  # noqa: E402
from treegov.gui.action_registry import (  # noqa: E402
    INTERACTIVE_EDIT_ACTION_IDS,
    ActionPolicy,
    _SAMPLE_LOCKED_ACTIONS,
)
from treegov.gui.define_split_dialog import DefineSplitDialog  # noqa: E402
from treegov.gui.i18n import get_language, set_language, tr  # noqa: E402
from treegov.gui.mrm_justification_strip import (  # noqa: E402
    MrmJustificationStrip,
    QuickJustificationDialog,
)
from treegov.gui.node_context_menu import build_node_context_menu  # noqa: E402
from treegov.gui.select_predictor_dialog import SelectPredictorDialog  # noqa: E402
from treegov.gui.select_surrogate_dialog import SelectSurrogateDialog  # noqa: E402
from treegov.gui.session_coordinator import SessionCoordinator  # noqa: E402
from treegov.gui.theme import render_stylesheet  # noqa: E402
from treegov.gui.view_models import (  # noqa: E402
    ActionContext,
    NodeCandidateDTO,
    NodeCandidatesSnapshotDTO,
    NodeEditCapabilitiesDTO,
    NodeViewDTO,
    SplitPreviewDTO,
    SurrogateCandidateDTO,
)
from treegov.gui.workbench_shell import WorkbenchShell  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = REPO_ROOT / "treegov" / "gui"
HEX_RE = re.compile(r"#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?\b")


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def _write_sample_csv(tmp_path: Path, n: int = 240) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    csv_path = tmp_path / "credit_94b.csv"
    lines = ["income,grade,region,default"]
    grades = ["A", "B", "C", "D"]
    regions = ["North", "South", "East", "West"]
    for i in range(n):
        inc = 20000 + (i % 60) * 1500
        g = grades[i % 4]
        r = regions[(i // 3) % 4]
        y = 1 if (inc < 45000 and g in ("C", "D")) or (r == "West" and i % 5 == 0) else 0
        lines.append(f"{inc},{g},{r},{y}")
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path


def _trained_coordinator(
    tmp_path: Path,
    *,
    engine: str = "CRT",
    mode: str = "BANKING",
    max_depth: int = 2,
    scheme: str = "holdout",
) -> tuple[SessionCoordinator, str]:
    csv_path = _write_sample_csv(tmp_path)
    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path), tree_name="Tree 1")
    is_bank = mode == "BANKING"
    spec = {
        "target": "default",
        "target_class": 1,
        "class_labels": {0: "Good", 1: "Bad"},
        "predictors": ["income", "grade", "region"],
        "spec": {"income": "CONTINUOUS", "grade": "ORDINAL", "region": "NOMINAL"},
        "engine": engine,
        "scheme": scheme,
        "test_size": 0.3,
        "seed": 42,
        "max_depth": max_depth,
        "min_parent_size": 20,
        "min_child_size": 10,
        "apply_jeffreys": is_bank,
        "pd_floor": 0.0005 if is_bank else None,
        "governance_mode": mode,
    }
    coord.run_wizard_pipeline(tid, spec)
    return coord, tid


def _make_node_dto(node_id: int = 1, *, is_leaf: bool = False) -> NodeViewDTO:
    return NodeViewDTO(
        node_id=node_id,
        parent_id=0 if node_id > 0 else None,
        depth=1 if node_id > 0 else 0,
        child_ids=() if is_leaf else (3, 4),
        is_leaf=is_leaf,
        n=100,
        pct_total=0.5,
        n_events=(20, 80),
        w_events=(20.0, 80.0),
        event_rates=(0.2, 0.8),
        class_labels=("1", "0"),
        target_class_index=0,
        predicted_class="0",
        gini_impurity=0.32,
        split_feature=None if is_leaf else "income",
        split_stat_label=None if is_leaf else "dI=0.05",
        edge_label_from_parent="<= 50000" if node_id > 0 else None,
        leaf_reason="max_depth" if is_leaf else None,
        sample_n=None,
        sample_event_rate=None,
        is_pruned_override=False,
    )


def _sample_candidates_snapshot(engine: str = "CHAID") -> NodeCandidatesSnapshotDTO:
    c_cont = NodeCandidateDTO(
        rank=1, predictor="income", predictor_type="CONTINUOUS", eligible=True,
        skip_reason=None, is_current=True, statistic_name="chi2", statistic=24.5,
        p_value_adjusted=0.0004, impurity_gain=0.08 if engine == "CRT" else None,
        n_branches=2, child_ns=(60, 40), split_preview="income <= 45000 | income > 45000",
        observed_kind="range", observed_min=20000.0, observed_max=100000.0,
        observed_deciles=(28000.0, 36000.0, 50000.0, 72000.0, 90000.0),
        observed_categories=(),
    )
    c_ord = NodeCandidateDTO(
        rank=2, predictor="grade", predictor_type="ORDINAL", eligible=True,
        skip_reason=None, is_current=False, statistic_name="chi2", statistic=15.2,
        p_value_adjusted=0.012, impurity_gain=0.04 if engine == "CRT" else None,
        n_branches=2, child_ns=(50, 50), split_preview="{A,B} | {C,D}",
        observed_kind="categories", observed_min=None, observed_max=None,
        observed_deciles=(),
        observed_categories=(("A", 25), ("B", 25), ("C", 25), ("D", 25)),
    )
    c_nom = NodeCandidateDTO(
        rank=None, predictor="region", predictor_type="NOMINAL", eligible=False,
        skip_reason="no_valid_split", is_current=False, statistic_name=None,
        statistic=None, p_value_adjusted=None, impurity_gain=None,
        n_branches=None, child_ns=(), split_preview="",
        observed_kind="categories", observed_min=None, observed_max=None,
        observed_deciles=(),
        observed_categories=(("North", 25), ("South", 25), ("East", 25), ("West", 25)),
    )
    surr = SurrogateCandidateDTO(
        index=0, rank=1, predictor="grade", agreement=0.82,
        majority_agreement=0.60, lambda_w=0.55, n_used=100,
        invert=False, split_preview="{A,B} | {C,D}",
    )
    rkey = "impurity_gain" if engine == "CRT" else ("p_value" if engine == "QUEST" else "p_value_adjusted")
    return NodeCandidatesSnapshotDTO(
        tree_id="t1", node_id=0, engine=engine, ranking_key=rkey,
        adjustment_family="single_predictor" if engine == "QUEST" else "spec",
        current_predictor="income", node_n=100, is_leaf=False,
        supports_surrogates=(engine == "CRT"),
        candidates=(c_cont, c_ord, c_nom),
        surrogates=(surr,) if engine == "CRT" else (),
    )


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
                if alias.name == "treegov.core" or alias.name.startswith("treegov.core."):
                    roots.add("treegov.core")
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
            if node.module == "treegov.core" or node.module.startswith("treegov.core."):
                roots.add("treegov.core")
    return roots


def test_l1_dtos_frozen_and_in_all() -> None:
    expected = {
        "NodeCandidateDTO",
        "SurrogateCandidateDTO",
        "NodeCandidatesSnapshotDTO",
        "SplitPreviewDTO",
        "NodeEditCapabilitiesDTO",
    }
    assert expected.issubset(set(view_models.__all__))
    prev = SplitPreviewDTO(valid=True, violations=(), child_ns=(10, 20), child_weights=(10.0, 20.0))
    assert hasattr(SplitPreviewDTO, "__slots__")
    with pytest.raises(FrozenInstanceError):
        prev.valid = False  # type: ignore[misc]


def test_ast_layer_isolation_l1_l2_l3() -> None:
    vm_roots = _imported_roots(FRONTEND_DIR / "view_models.py")
    assert not (vm_roots & {"PySide6", "PyQt5", "PyQt6", "treegov.core", "numpy", "pandas"})

    l2_files = [
        "mrm_justification_strip.py",
        "select_predictor_dialog.py",
        "select_surrogate_dialog.py",
        "define_split_dialog.py",
        "_define_split_editors.py",
        "node_context_menu.py",
    ]
    for name in l2_files:
        roots = _imported_roots(FRONTEND_DIR / name)
        assert not (roots & {"treegov.core", "numpy", "pandas", "scipy"}), f"Bad import in {name}: {roots}"

    l3_roots = _imported_roots(FRONTEND_DIR / "_shell_interactive_wiring.py")
    assert not (l3_roots & {"treegov.core", "numpy", "pandas", "scipy"})


def test_coordinator_sample_lock_blocks_mutations_allows_reads(tmp_path: Path) -> None:
    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="RESEARCH")
    coord.evaluate_oos(tid)
    for sample in ("Testing", "OOT"):
        coord.set_active_sample(sample)  # type: ignore[arg-type]
        with pytest.raises(RuntimeError, match="structural edits are blocked on Testing/OOT samples"):
            coord.edit_node_structure("grow_tree_one_level", None, category="Other", reason="", tree_id=tid)
        with pytest.raises(RuntimeError, match="structural edits are blocked on Testing/OOT samples"):
            coord.undo_intervention(tid)
        with pytest.raises(RuntimeError, match="structural edits are blocked on Testing/OOT samples"):
            coord.redo_intervention(tid)
        snap = coord.get_node_candidates(0, tree_id=tid)
        assert snap.node_id == 0
        prev = coord.preview_split(0, "income", {"thresholds": [50000.0]}, tree_id=tid)
        assert isinstance(prev, SplitPreviewDTO)


def test_coordinator_undo_redo_hydration_and_stale_eval(tmp_path: Path) -> None:
    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=1)
    ctx0 = coord.build_action_context(tid)
    assert ctx0.can_undo is False and ctx0.can_redo is False

    res = coord.edit_node_structure(
        "grow_tree_one_level", None,
        category="Business Policy", reason="Expand one level for risk granularity.", tree_id=tid,
    )
    assert res.fp_after.endswith("-i1")
    ctx1 = coord.build_action_context(tid)
    assert ctx1.can_undo is True and ctx1.can_redo is False
    assert ctx1.is_dirty is True
    assert coord.is_stale_eval(tid) is True

    coord.undo_intervention(tid)
    ctx2 = coord.build_action_context(tid)
    assert ctx2.can_undo is False and ctx2.can_redo is True

    coord.redo_intervention(tid)
    ctx3 = coord.build_action_context(tid)
    assert ctx3.can_undo is True and ctx3.can_redo is False
    assert len(coord.get_override_rows(tid)) == 3


def test_coordinator_node_edit_capabilities_threshold_vs_nominal(tmp_path: Path) -> None:
    coord_crt, tid_crt = _trained_coordinator(tmp_path / "crt", engine="CRT", mode="RESEARCH", max_depth=2)
    root_caps = coord_crt.get_node_edit_capabilities(0, tree_id=tid_crt)
    assert root_caps.can_move_left is False and root_caps.can_move_right is False
    assert dict(root_caps.disabled_reasons)["act_move_node_left"] == "iedit_err_root_no_move"

    # Force a threshold split on root and verify children cannot move.
    coord_crt.edit_node_structure(
        "define_split", 0, category="Other", reason="",
        params={"predictor": "income", "split_spec": {"thresholds": [50000.0]}}, tree_id=tid_crt,
    )
    child_caps = coord_crt.get_node_edit_capabilities(1, tree_id=tid_crt)
    assert child_caps.can_move_left is False and child_caps.can_move_right is False
    assert dict(child_caps.disabled_reasons)["act_move_node_left"] == "iedit_err_threshold_no_move"

    # Force a nominal split on root and verify child 1 can move right, child 2 can move left.
    coord_crt.edit_node_structure(
        "define_split", 0, category="Other", reason="",
        params={"predictor": "region", "split_spec": {"groups": [["North", "South"], ["East", "West"]]}},
        tree_id=tid_crt,
    )
    c1 = coord_crt.get_node_edit_capabilities(1, tree_id=tid_crt)
    c2 = coord_crt.get_node_edit_capabilities(2, tree_id=tid_crt)
    assert c1.can_move_left is False and c1.can_move_right is True
    assert c2.can_move_left is True and c2.can_move_right is False

    # CHAID does not support surrogates.
    coord_ch, tid_ch = _trained_coordinator(tmp_path / "chaid", engine="CHAID", mode="RESEARCH", max_depth=2)
    ch_caps = coord_ch.get_node_edit_capabilities(0, tree_id=tid_ch)
    assert ch_caps.can_select_surrogate is False
    assert dict(ch_caps.disabled_reasons)["act_select_surrogate"] == "iedit_err_no_surrogate_support"


def test_action_policy_lock_matrix_all_9_actions() -> None:
    set_language("en")
    assert len(INTERACTIVE_EDIT_ACTION_IDS) == 9
    assert set(INTERACTIVE_EDIT_ACTION_IDS).issubset(_SAMPLE_LOCKED_ACTIONS)

    for sample in ("Testing", "OOT"):
        ctx = ActionContext(
            flow_state="TRAINED", active_sample=sample, governance_mode="BANKING",  # type: ignore[arg-type]
            selection_state="SINGLE_INTERNAL", busy=False, has_oos=True, has_cv=False,
            has_oot=True, is_dirty=False, has_saved_path=False, can_undo=False,
            can_redo=False, manual_overrides_count=0, target_type="binary",
        )
        for aid in INTERACTIVE_EDIT_ACTION_IDS:
            vis, en, tip = ActionPolicy.evaluate(aid, ctx)
            assert vis is True and en is False
            assert tip == tr("sample_lock_banner").format(sample=sample)

    ctx_none = ActionContext(
        flow_state="TRAINED", active_sample="Training", governance_mode="BANKING",
        selection_state="NONE", busy=False, has_oos=True, has_cv=False,
        has_oot=False, is_dirty=False, has_saved_path=False, can_undo=False,
        can_redo=False, manual_overrides_count=0, target_type="binary",
    )
    assert ActionPolicy.evaluate("act_grow_tree_one_level", ctx_none)[1] is True
    assert ActionPolicy.evaluate("act_remove_tree_one_level", ctx_none)[1] is True
    assert ActionPolicy.evaluate("act_select_predictor", ctx_none)[1] is False

    ctx_sel = ActionContext(
        flow_state="TRAINED", active_sample="Training", governance_mode="BANKING",
        selection_state="SINGLE_LEAF", busy=False, has_oos=True, has_cv=False,
        has_oot=False, is_dirty=False, has_saved_path=False, can_undo=False,
        can_redo=False, manual_overrides_count=0, target_type="binary",
    )
    assert ActionPolicy.evaluate("act_select_predictor", ctx_sel)[1] is True


def test_context_menu_enablement_capabilities_and_sample_lock(qapp: QApplication) -> None:
    set_language("en")
    node = _make_node_dto(1, is_leaf=False)
    # Legacy call (no capabilities, no structural callbacks) keeps exact 4 actions.
    legacy = build_node_context_menu(node, "BANKING", sample_locked=False)
    assert [a.objectName() for a in legacy.actions() if not a.isSeparator()] == [
        "actCtxPruneBranch", "actCtxInspectCases", "actCtxViewRules", "actCtxCopySummary"
    ]

    caps = NodeEditCapabilitiesDTO(
        node_id=1, can_grow_one_level=False, can_grow_branch=False, can_remove_branch=True,
        can_select_predictor=True, can_select_surrogate=False, can_define_split=True,
        can_move_left=False, can_move_right=True,
        disabled_reasons=(("act_select_surrogate", "iedit_err_no_surrogate_support"),),
    )
    menu = build_node_context_menu(node, "BANKING", sample_locked=False, capabilities=caps)
    by_name = {a.objectName(): a for a in menu.actions() if not a.isSeparator()}
    assert by_name["actCtxSelectPredictor"].isEnabled() is True
    assert by_name["actCtxSelectSurrogate"].isEnabled() is False
    assert by_name["actCtxSelectSurrogate"].toolTip() == tr("iedit_err_no_surrogate_support")
    assert by_name["actCtxMoveRight"].isEnabled() is True
    assert by_name["actCtxMoveLeft"].isEnabled() is False

    locked_menu = build_node_context_menu(node, "BANKING", sample_locked=True, capabilities=caps)
    l_by = {a.objectName(): a for a in locked_menu.actions() if not a.isSeparator()}
    for struct_id in ("actCtxPruneBranch", "actCtxGrowLevel", "actCtxSelectPredictor", "actCtxDefineSplit", "actCtxMoveRight"):
        assert l_by[struct_id].isEnabled() is False
        assert not l_by[struct_id].icon().isNull()
    for ro_id in ("actCtxInspectCases", "actCtxViewRules", "actCtxCopySummary"):
        assert l_by[ro_id].isEnabled() is True


def test_mrm_justification_strip_tristate_matrix(qapp: QApplication) -> None:
    strip = MrmJustificationStrip("BANKING")
    assert strip.is_valid() is False
    assert strip.custom_banner.isHidden() is True
    strip.set_reason("   12345   ")
    assert strip.is_valid() is False  # only 5 non-whitespace chars
    strip.set_reason("Valid MRM justification text.")
    assert strip.is_valid() is True

    strip.set_mode("CUSTOM")
    assert strip.custom_banner.isHidden() is False
    strip.set_reason("short")
    assert strip.is_valid() is False
    strip.set_reason("TenNonSpace")
    assert strip.is_valid() is True

    strip.set_mode("RESEARCH")
    assert strip.custom_banner.isHidden() is True
    strip.set_reason("")
    assert strip.is_valid() is True
    assert strip.payload() == ("Other", "")

    qdlg = QuickJustificationDialog("Grow Branch", "BANKING")
    ok_btn = qdlg._buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_btn is not None and ok_btn.isEnabled() is False
    qdlg.strip.set_reason("Sufficient rationale for growth.")
    assert ok_btn.isEnabled() is True
    qdlg.close()


def test_select_predictor_dialog_sorting_headers_and_gating(qapp: QApplication) -> None:
    set_language("en")
    snap = _sample_candidates_snapshot("CRT")
    dlg = SelectPredictorDialog(snap, "BANKING")
    hdr_stat = dlg.table.model().headerData(2, Qt.Orientation.Horizontal)
    hdr_metric = dlg.table.model().headerData(3, Qt.Orientation.Horizontal)
    assert hdr_stat == tr("iedit_col_improvement")
    assert hdr_metric == tr("iedit_col_delta_i")

    ok_btn = dlg._buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_btn is not None and ok_btn.isEnabled() is False
    dlg.table.selectRow(0)
    assert dlg.selected_predictor() == "income"
    assert ok_btn.isEnabled() is False
    dlg.strip.set_reason("Valid predictor selection reason.")
    assert ok_btn.isEnabled() is True

    # Ineligible row is disabled.
    last_src_item = dlg._model.item(2, 0)
    assert last_src_item is not None and not last_src_item.isEnabled()
    dlg._btn_copy.click()
    assert "income" in QApplication.clipboard().text()
    dlg.close()


def test_select_surrogate_dialog_table_tooltips_and_gating(qapp: QApplication) -> None:
    set_language("en")
    snap = _sample_candidates_snapshot("CRT")
    dlg = SelectSurrogateDialog(snap, "BANKING")
    assert dlg.table.model().columnCount() == 4
    tip = dlg.table.model().data(dlg.table.model().index(0, 2), Qt.ItemDataRole.ToolTipRole)
    assert "0.8200" in str(tip) and "100" in str(tip)
    ok_btn = dlg._buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_btn is not None and ok_btn.isEnabled() is False
    dlg.table.selectRow(0)
    assert dlg.selected_surrogate_index() == 0
    dlg.strip.set_reason("Promoting top surrogate per MRM.")
    assert ok_btn.isEnabled() is True
    dlg._btn_copy.click()
    assert "grade" in QApplication.clipboard().text()
    dlg.close()


def test_define_split_continuous_binary_and_multiway(qapp: QApplication) -> None:
    ok_prev = lambda _p, _s: SplitPreviewDTO(valid=True, violations=(), child_ns=(50, 50), child_weights=(50.0, 50.0))
    dlg_bin = DefineSplitDialog(_sample_candidates_snapshot("CRT"), ok_prev, "RESEARCH", initial_predictor="income")
    assert dlg_bin.is_binary_engine is True
    assert dlg_bin.continuous_editor.btn_add.isEnabled() is False
    assert dlg_bin.continuous_editor.btn_remove.isEnabled() is False
    dlg_bin.close()

    dlg_mul = DefineSplitDialog(_sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="income")
    assert dlg_mul.continuous_editor.btn_add.isEnabled() is True
    dlg_mul.continuous_editor.btn_add.click()
    assert len(dlg_mul.continuous_editor.spins) == 2
    dlg_mul.continuous_editor.spins[1].setValue(dlg_mul.continuous_editor.spins[0].value())
    ok_btn = dlg_mul._buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_btn is not None and ok_btn.isEnabled() is False
    dlg_mul.close()


def test_define_split_ordinal_rem08_boundary_resync(qapp: QApplication) -> None:
    ok_prev = lambda _p, s: SplitPreviewDTO(
        valid=True, violations=(),
        child_ns=tuple(len(g) * 25 for g in s["groups"]),  # type: ignore[arg-type]
        child_weights=tuple(float(len(g) * 25) for g in s["groups"]),  # type: ignore[arg-type]
    )
    dlg = DefineSplitDialog(_sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="grade")
    ed = dlg.ordinal_editor
    # Select category row 0 (A, boundary 0 below it is initially inactive since default cut is at index 1)
    ed.table.selectRow(0)
    assert ed.btn_add_cut.isEnabled() is True
    ed.add_cut()
    assert len(ed.groups()) == 3
    assert ed.btn_remove_cut.isEnabled() is True
    ed.remove_cut()
    assert len(ed.groups()) == 2
    dlg.close()

    # Binary engine keeps exactly 1 active cut.
    dlg_b = DefineSplitDialog(_sample_candidates_snapshot("CRT"), ok_prev, "RESEARCH", initial_predictor="grade")
    edb = dlg_b.ordinal_editor
    edb.table.selectRow(0)
    edb.add_cut()
    assert len(edb.groups()) == 2
    assert edb.btn_remove_cut.isEnabled() is False
    dlg_b.close()


def test_define_split_nominal_rem09_coverage_and_moves(qapp: QApplication) -> None:
    ok_prev = lambda _p, s: SplitPreviewDTO(
        valid=True, violations=(),
        child_ns=tuple(len(g) * 25 for g in s["groups"]),  # type: ignore[arg-type]
        child_weights=tuple(float(len(g) * 25) for g in s["groups"]),  # type: ignore[arg-type]
    )
    dlg = DefineSplitDialog(_sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="region")
    ed = dlg.nominal_editor
    ok_btn = dlg._buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_btn is not None and ok_btn.isEnabled() is True
    assert "100%" in ed.lbl_coverage.text()

    ed.new_group()
    assert len(ed.group_lists) == 3
    assert ok_btn.isEnabled() is False  # empty 3rd group blocks Apply
    ed._on_list_focus(ed.group_lists[2])
    assert ed.btn_delete.isEnabled() is True
    ed.delete_group()
    assert len(ed.group_lists) == 2 and ok_btn.isEnabled() is True

    # Simulate missing category -> coverage blocks Apply.
    ed.group_lists[0].takeItem(0)
    ed._on_mutated()
    assert ok_btn.isEnabled() is False
    assert "1" in ed.lbl_coverage.text()
    dlg.close()


def test_define_split_live_preview_matches_backend(qapp: QApplication, tmp_path: Path) -> None:
    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="RESEARCH", max_depth=1)
    snap = coord.get_node_candidates(0, tree_id=tid)
    dlg = DefineSplitDialog(
        snap,
        lambda p, s: coord.preview_split(0, p, s, tree_id=tid),
        "RESEARCH",
        initial_predictor="income",
    )
    spec = dlg.build_split_spec()
    expected = coord.preview_split(0, "income", spec, tree_id=tid)
    assert dlg.preview_table.rowCount() == len(expected.child_ns)
    for r, n_val in enumerate(expected.child_ns):
        assert dlg.preview_table.item(r, 2).text() == str(n_val)
    dlg.close()


def test_structural_edit_command_qundostack_isomorphism(qapp: QApplication, tmp_path: Path) -> None:
    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="RESEARCH", max_depth=1)
    stack = QUndoStack()
    n_before = len(coord.get_tree_snapshot(tid).nodes)
    cmd = _StructuralEditCommand(coord, tid, "grow_tree_one_level", None, "Other", "")
    stack.push(cmd)
    n_after = len(coord.get_tree_snapshot(tid).nodes)
    assert n_after > n_before
    stack.undo()
    assert len(coord.get_tree_snapshot(tid).nodes) == n_before
    assert coord.build_action_context(tid).can_redo is True
    stack.redo()
    assert len(coord.get_tree_snapshot(tid).nodes) == n_after


def test_run_quick_structural_edit_research_zero_popup(qapp: QApplication, tmp_path: Path) -> None:
    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="RESEARCH", max_depth=1)
    shell = WorkbenchShell(coord)
    with patch("treegov.gui._shell_interactive_wiring.QuickJustificationDialog") as mock_dlg:
        ok = run_quick_structural_edit(shell, "grow_tree_one_level", None)
        assert ok is True
        mock_dlg.assert_not_called()
    rows = coord.get_override_rows(tid)
    assert rows[-1].category == "Other"
    shell.undo_stack.clear()
    shell.close()


def test_refresh_after_edit_updates_override_dialog_and_stale(qapp: QApplication, tmp_path: Path) -> None:
    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="RESEARCH", max_depth=1)
    shell = WorkbenchShell(coord)
    shell.workspace.tree_canvas.selection.select_single(0)
    dlg = open_manual_override_dialog(shell, modal=False)
    assert dlg is not None
    with patch.object(dlg, "set_override_rows", wraps=dlg.set_override_rows) as spy:
        ok = push_structural_edit(shell, "grow_tree_one_level", None, category="Other", reason="")
        assert ok is True
        assert spy.call_count >= 1
    assert coord.is_stale_eval(tid) is True
    assert shell.workspace.tree_canvas.selection.selected_ids() == ()
    dlg.close()
    shell.undo_stack.clear()
    shell.close()


def test_shell_tree_menu_has_interactive_editing_section(qapp: QApplication) -> None:
    shell = WorkbenchShell()
    assert shell.action_registry.audit() == []
    for aid in INTERACTIVE_EDIT_ACTION_IDS:
        assert aid in shell.action_registry
    tree_actions = [a.objectName() for a in shell._menus._menu_tree.actions() if a.objectName()]
    assert "act_prune_tree" in tree_actions
    assert tree_actions.index("act_grow_tree_one_level") > tree_actions.index("act_prune_tree")
    shell.close()


def test_i18n_en_es_exact_parity_and_zero_duplicates() -> None:
    src = (FRONTEND_DIR / "i18n.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    dicts: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        val_node = (
            node.value
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Dict)
            else None
        )
        if val_node is not None:
            for k, v in zip(val_node.keys, val_node.values):
                if isinstance(k, ast.Constant) and k.value in ("en", "es") and isinstance(v, ast.Dict):
                    keys = [
                        ck.value for ck in v.keys
                        if isinstance(ck, ast.Constant) and isinstance(ck.value, str)
                    ]
                    dicts[k.value] = keys
    assert "en" in dicts and "es" in dicts
    assert len(dicts["en"]) == len(set(dicts["en"])), "Duplicate EN keys in i18n.py"
    assert len(dicts["es"]) == len(set(dicts["es"])), "Duplicate ES keys in i18n.py"
    assert set(dicts["en"]) == set(dicts["es"]), (
        f"Mismatch EN-ES: {set(dicts['en']) - set(dicts['es'])}, "
        f"ES-EN: {set(dicts['es']) - set(dicts['en'])}"
    )


def test_qss_zero_inline_hex_and_valid_tokens() -> None:
    qss = (FRONTEND_DIR / "resources" / "styles.qss").read_text(encoding="utf-8")
    assert not HEX_RE.findall(qss), f"Inline hex in styles.qss: {HEX_RE.findall(qss)}"
    for theme in ("light", "dark"):
        compiled = render_stylesheet(theme)
        assert "$" not in compiled
    for name in (
        "mrm_justification_strip.py",
        "select_predictor_dialog.py",
        "select_surrogate_dialog.py",
        "define_split_dialog.py",
        "_define_split_editors.py",
        "_shell_interactive_wiring.py",
    ):
        text = (FRONTEND_DIR / name).read_text(encoding="utf-8")
        assert not HEX_RE.findall(text), f"Inline hex in {name}"


def test_47_exact_svg_icons_unchanged() -> None:
    svgs = list((FRONTEND_DIR / "resources" / "icons").glob("*.svg"))
    assert len(svgs) == 47


def test_hard_line_budgets_and_no_production_asserts() -> None:
    budgets = {
        "workbench_shell.py": 550,
        "_shell_workspace.py": 500,
        "_shell_menus.py": 545,
        "mrm_justification_strip.py": 450,
        "select_predictor_dialog.py": 450,
        "select_surrogate_dialog.py": 450,
        "define_split_dialog.py": 450,
        "_define_split_editors.py": 450,
        "_shell_interactive_wiring.py": 450,
    }
    for name, limit in budgets.items():
        path = FRONTEND_DIR / name
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM found in {name}"
        assert b"\r\n" not in raw, f"CRLF found in {name}"
        n_lines = len(raw.decode("utf-8").splitlines())
        assert n_lines <= limit, f"{name} has {n_lines} lines (budget <= {limit})"
        tree = ast.parse(raw.decode("utf-8"))
        assert not any(isinstance(n, ast.Assert) for n in ast.walk(tree)), f"assert in {name}"


# =========================================================================
# DEC-78 Pass 2A — Institutional Visual System v2.1 & Interactive QA Tests
# =========================================================================


def test_dec78_pass2a_two_mode_step5_and_governance_guide_dialog(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-78/81: Step 5 exposes BANKING + RESEARCH; show_governance_guide opens GovernanceGuideDialog."""
    from PySide6.QtWidgets import QDialog

    from treegov.gui import _shell_wiring
    from treegov.gui.governance_step import GovernanceStep
    from treegov.gui.help_dialogs import GovernanceGuideDialog

    assert not any("CustomGovernance" in sym for sym in dir(_shell_wiring))
    assert not any("custom_governance" in sym for sym in _shell_wiring.__all__)

    step = GovernanceStep(theme="light")
    assert step.governance_mode() == "BANKING"
    assert step._spin_banking_floor.isEnabled() is True
    assert step._spin_banking_floor.minimum() == pytest.approx(0.0005)
    assert step._spin_banking_floor.maximum() == pytest.approx(0.2000)
    step._spin_banking_floor.setValue(0.0250)
    assert step.governance_mode() == "BANKING"
    assert step.pd_floor() == pytest.approx(0.0250)
    assert not hasattr(step, "_btn_custom_toggle")
    assert not hasattr(step, "_custom_frame")
    step._rb_research.setChecked(True)
    assert step.governance_mode() == "RESEARCH"
    assert step.pd_floor() is None
    step.close()

    opened: list[GovernanceGuideDialog] = []

    def _capture_exec(self: GovernanceGuideDialog) -> int:
        opened.append(self)
        return int(QDialog.DialogCode.Accepted)

    monkeypatch.setattr(GovernanceGuideDialog, "exec", _capture_exec)
    shell = WorkbenchShell()
    try:
        shell._menus.show_governance_guide()
        assert len(opened) == 1
        dlg = opened[0]
        assert isinstance(dlg, GovernanceGuideDialog)
        assert dlg.objectName() == "governanceGuideDialog"
        assert dlg.parent() is shell
        dlg.close()
    finally:
        shell.close()


def test_dec78_pass2a_max_depth_1_and_hud_override_suffix(qapp: QApplication) -> None:
    """DEC-78: StoppingTab accepts max_depth=1; HUD keeps canonical -iN override suffix visible."""
    from PySide6.QtWidgets import QLabel

    from treegov.gui._advanced_tabs import StoppingTab
    from treegov.gui.properties_hud import PropertiesHudWidget
    from treegov.gui.view_models import GovernanceStamp

    tab = StoppingTab(max_depth=1)
    assert tab.spin_max_depth.minimum() == 0
    assert tab.spin_max_depth.maximum() == 20
    assert tab.spin_max_depth.value() == 1
    assert tab.values()["max_depth"] == 1
    tab.close()

    hud = PropertiesHudWidget(theme="dark")
    stamp = GovernanceStamp(
        governance_mode="BANKING",
        apply_jeffreys=True,
        pd_floor=0.0005,
        relaxed_invariants=(),
        params_fingerprint="4404b14905ac8dc4-i9",
        utc_timestamp="2026-12-21T00:00:00Z",
        manual_overrides_count=9,
    )
    hud.set_governance(stamp, has_model=True, engine_label="CRT")
    fp_lbl = hud.findChild(QLabel, "hudFingerprint")
    assert fp_lbl is not None
    assert "-i9" in fp_lbl.text()
    assert fp_lbl.toolTip() == "4404b14905ac8dc4-i9"
    hud.close()


def test_dec78_pass2a_menus_tooltips_scrollable_tabs_and_dark_about(qapp: QApplication) -> None:
    """DEC-78: QMenu.toolTipsVisible(), scrollable _tree_tabs, and transparent vector Dark About."""
    from PySide6.QtWidgets import QFrame, QLabel

    from treegov.gui._shell_wiring import AboutTreeGovDialog

    shell = WorkbenchShell(theme="dark")
    try:
        for menu in shell._menus.top_level_menus:
            assert menu.toolTipsVisible() is True, f"toolTipsVisible False on {menu.objectName()}"

        tabs = shell.workspace.tree_tabs
        assert tabs.usesScrollButtons() is True
        assert tabs.elideMode() == Qt.TextElideMode.ElideRight

        about = AboutTreeGovDialog(theme="dark", parent=shell)
        try:
            banner = about.findChild(QFrame, "aboutBannerFrame")
            assert banner is not None
            assert banner.styleSheet() == ""
            logo = about.findChild(QLabel, "aboutLogoLabel")
            assert logo is not None and logo.pixmap() is not None and not logo.pixmap().isNull()
            assert logo.pixmap().deviceIndependentSize().width() == pytest.approx(320.0)
        finally:
            about.close()
    finally:
        shell.close()


def test_dec78_pass2a_define_split_select_predictor_and_es_localization(qapp: QApplication) -> None:
    """DEC-78: Continuous strictly increasing Add Cutpoint, Ordinal category click, Nominal delete,
    localized ES violations without duplication, SelectPredictor auto-select, and localized MRM strip.
    """
    set_language("es")
    try:
        # 1. SelectPredictorDialog auto-selects first eligible non-current candidate & localizes Type.
        snap = _sample_candidates_snapshot("CRT")
        sel_dlg = SelectPredictorDialog(snap, "BANKING")
        # In _sample_candidates_snapshot, "income" is current, "grade" is first eligible non-current.
        assert sel_dlg.selected_predictor() == "grade"
        assert sel_dlg.strip.category_combo.itemText(0) == tr("mrm_cat_business_policy")
        assert sel_dlg.strip.payload()[0] == "Business Policy"
        sel_dlg.close()

        # 2. DefineSplitDialog Continuous: Add Cutpoint always strictly increasing (even when last == max).
        ok_prev = lambda _p, _s: SplitPreviewDTO(
            valid=True, violations=(), child_ns=(50, 50), child_weights=(50.0, 50.0)
        )
        dlg_c = DefineSplitDialog(_sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="income")
        ed_c = dlg_c.continuous_editor
        ed_c.spins[0].setValue(100.0)  # push to observed_max
        ed_c.btn_add.click()
        ts = ed_c.thresholds()
        assert len(ts) == 2 and ts[0] < ts[1]
        assert ed_c.validation_error() is None
        dlg_c.close()

        # 3. DefineSplitDialog Ordinal: clicking a category row enables Add/Remove Cut for boundary below it.
        dlg_o = DefineSplitDialog(_sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="grade")
        ed_o = dlg_o.ordinal_editor
        # Category A is row 0 (boundary 0 below it, initially inactive since default cut is at index 1).
        ed_o.table.selectRow(0)
        assert ed_o.selected_boundary() == 0
        assert ed_o.btn_add_cut.isEnabled() is True
        ed_o.btn_add_cut.click()
        assert len(ed_o.groups()) == 3
        dlg_o.close()

        # 4. DefineSplitDialog Nominal: Delete Group enabled whenever ANY empty group exists.
        dlg_n = DefineSplitDialog(_sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="region")
        ed_n = dlg_n.nominal_editor
        ed_n.btn_new.click()  # Group 3 is empty
        ed_n._active_idx = 0  # focus non-empty Group 1
        ed_n.sync_controls()
        assert ed_n.btn_delete.isEnabled() is True
        ed_n.btn_delete.click()
        assert len(ed_n.group_lists) == 2
        dlg_n.close()

        # 5. Localized ES preview violations (no raw English leakage or ES|EN duplicate concatenation).
        err_prev = lambda _p, _s: SplitPreviewDTO(
            valid=False,
            violations=("Thresholds must be strictly increasing.", "Branch falls below min_child_size."),
            child_ns=(10, 90),
            child_weights=(10.0, 90.0),
        )
        dlg_err = DefineSplitDialog(_sample_candidates_snapshot("CHAID"), err_prev, "RESEARCH", initial_predictor="income")
        err_txt = dlg_err._lbl_error.text()
        assert "strictly increasing" not in err_txt.lower()
        assert "min_child_size" not in err_txt.lower()
        assert " | " not in err_txt
        assert tr("iedit_def_non_increasing_err") in err_txt
        assert tr("iedit_def_err_min_child_size") in err_txt
        assert "Filas de Entrenamiento" in dlg_err._lbl_preview.text()
        assert "Continua" in dlg_err._combo_pred.itemText(0)
        dlg_err.close()
    finally:
        set_language("en")


# =========================================================================
# DEC-78 Pass 2B — MRM Dialogs, Non-Modal Windows, NodeItem & .tgproj v2
# =========================================================================


def test_dec78_pass2b_prune_dialog_two_zones_and_define_var_hint(qapp: QApplication) -> None:
    """DEC-78 Pass 2B: PruneDialog two-zone layout & DefineVariableDialog Intervals hint."""
    from PySide6.QtWidgets import QFrame, QLabel, QPushButton

    from treegov.gui.define_variable_dialog import DefineVariableDialog
    from treegov.gui.prune_dialog import PruneDialog
    from treegov.gui.view_models import VariableProfileDTO

    seq = (
        {"alpha": 0.0, "n_leaves": 4, "r_subtree": 0.12},
        {"alpha": 0.05, "n_leaves": 2, "r_subtree": 0.18},
    )
    dlg_p = PruneDialog(
        None,
        sequence=seq,
        supports_pruning=True,
        validation_scheme="holdout",
        theme="light",
    )
    assert dlg_p.findChild(QFrame, "pruneManualCard") is not None
    assert dlg_p.findChild(QFrame, "pruneAutoCard") is not None
    btn_apply = dlg_p.findChild(QPushButton, "btnApplyPrune")
    assert btn_apply is not None and btn_apply.property("primary") is True
    assert dlg_p.findChild(QPushButton, "btnRestoreUnpruned") is not None
    dlg_p.close()

    profs = (
        VariableProfileDTO(
            name="y", role="target", inferred_type="NOMINAL", current_level="NOMINAL",
            n_total=100, n_valid=100, n_missing=0, n_unique=2, is_integer=True,
            min_val=None, max_val=None,
        ),
        VariableProfileDTO(
            name="income", role="predictor", inferred_type="CONTINUOUS", current_level="CONTINUOUS",
            n_total=100, n_valid=100, n_missing=0, n_unique=50, is_integer=False,
            min_val=10.0, max_val=100.0,
        ),
        VariableProfileDTO(
            name="region", role="predictor", inferred_type="NOMINAL", current_level="NOMINAL",
            n_total=100, n_valid=100, n_missing=0, n_unique=4, is_integer=False,
            min_val=None, max_val=None,
        ),
    )
    # Non-CHAID engine -> Intervals disabled + hint visible
    dlg_crt = DefineVariableDialog(profs, selected_column="income", engine="CRT")
    hint_crt = dlg_crt.findChild(QLabel, "lblIntervalsHint")
    btn_crt = dlg_crt.findChild(QPushButton, "btnDefineIntervals")
    assert btn_crt is not None and btn_crt.isEnabled() is False
    assert hint_crt is not None and not hint_crt.isHidden() and hint_crt.text()
    assert btn_crt.toolTip() == hint_crt.text()
    dlg_crt.close()

    # CHAID engine: continuous predictor enabled (hint hidden), target/nominal disabled (hint visible)
    dlg_ch = DefineVariableDialog(profs, selected_column="income", engine="CHAID")
    hint_ch = dlg_ch.findChild(QLabel, "lblIntervalsHint")
    btn_ch = dlg_ch.findChild(QPushButton, "btnDefineIntervals")
    assert btn_ch is not None and btn_ch.isEnabled() is True
    assert hint_ch is not None and hint_ch.isHidden()
    dlg_ch._load_detail("region")
    assert btn_ch.isEnabled() is False and not hint_ch.isHidden()
    dlg_ch._load_detail("y")
    assert btn_ch.isEnabled() is False and not hint_ch.isHidden()
    dlg_ch.close()


def test_dec78_pass2b_batch_and_ecl_compact_banners_and_zero_overrides_msg(qapp: QApplication) -> None:
    """DEC-78 Pass 2B: Fixed compact banners (<= 80px) and clean ECL zero-override warning."""
    from PySide6.QtWidgets import QFrame, QLabel, QPushButton

    from treegov.gui.batch_scoring_dialog import BatchScoringDialog
    from treegov.gui.ecl_dialog import ECLDialog
    from treegov.gui.view_models import GovernanceStamp

    stamp_zero = GovernanceStamp(
        governance_mode="BANKING",
        apply_jeffreys=True,
        pd_floor=0.0005,
        relaxed_invariants=(),
        params_fingerprint="abcdef1234567890",
        utc_timestamp="2026-12-21T00:00:00Z",
        manual_overrides_count=0,
    )

    batch = BatchScoringDialog(None, stamp=stamp_zero, theme="light")
    batch.show()
    qapp.processEvents()
    b_banner = batch.findChild(QFrame, "batchGovBanner")
    b_run = batch.findChild(QPushButton, "btnRunBatchScoring")
    assert b_banner is not None and b_banner.height() <= 80
    assert b_run is not None and b_run.property("primary") is True
    batch.close()

    for lang in ("en", "es"):
        set_language(lang)
        ecl = ECLDialog(None, stamp=stamp_zero, is_stale_eval=True, theme="light")
        ecl.show()
        qapp.processEvents()
        s_card = ecl.findChild(QFrame, "eclGovStampCard")
        p_card = ecl.findChild(QFrame, "eclPrudentialFrame")
        w_card = ecl.findChild(QFrame, "eclStaleBanner")
        csv_hint = ecl.findChild(QLabel, "lblEclCsvHint")
        calc_btn = ecl.findChild(QPushButton, "btnCalculateEcl")
        assert s_card is not None and s_card.height() <= 80
        assert p_card is not None and p_card.height() <= 80
        assert w_card is not None and w_card.height() <= 80
        assert csv_hint is not None and bool(csv_hint.text().strip())
        assert calc_btn is not None and calc_btn.property("primary") is True
        stale_txt = ecl._lbl_stale.text()
        assert "0 intervención" not in stale_txt
        assert "0 manual override" not in stale_txt
        ecl.close()
    set_language("en")


def test_dec78_pass2b_non_modal_cc_and_override_windows_and_node_item_sample(qapp: QApplication) -> None:
    """DEC-78 Pass 2B: Non-modal CC & ManualOverride windows + NodeItem Testing/OOT paint."""
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QHeaderView, QLabel, QPushButton, QStyleOptionGraphicsItem

    from treegov.gui.champion_challenger_dialog import ChampionChallengerDialog
    from treegov.gui.manual_override_dialog import ManualOverrideDialog
    from treegov.gui.node_item import NODE_H, NODE_W, NodeItem

    cc = ChampionChallengerDialog(None, tree_summaries=(), theme="light")
    assert cc.isModal() is False
    assert bool(cc.windowFlags() & Qt.WindowType.Window) is True
    assert cc.findChild(QLabel, "ccEmptyResultsLabel") is not None
    run_btn = cc.findChild(QPushButton, "btnRunCcComparison")
    assert run_btn is not None and run_btn.property("primary") is True
    hh = cc.table.horizontalHeader()
    assert hh.stretchLastSection() is False
    assert hh.sectionResizeMode(0) == QHeaderView.ResizeMode.Stretch
    assert hh.sectionResizeMode(3) == QHeaderView.ResizeMode.Interactive
    cc.close()

    mo = ManualOverrideDialog(None, rows=(), theme="light")
    assert mo.isModal() is False
    assert bool(mo.windowFlags() & Qt.WindowType.Window) is True
    mo.close()

    dto_sample = NodeViewDTO(
        node_id=1,
        parent_id=0,
        depth=1,
        is_leaf=True,
        n=100,
        pct_total=0.5,
        event_rates=(0.12, 0.88),
        n_events=(12, 88),
        w_events=(12.0, 88.0),
        class_labels=("1", "0"),
        target_class_index=0,
        predicted_class="0",
        gini_impurity=0.2112,
        split_feature=None,
        split_stat_label=None,
        edge_label_from_parent="<= 50",
        leaf_reason="max_depth",
        is_pruned_override=False,
        child_ids=(),
        sample_n=38,
        sample_event_rate=0.105,
    )
    for sample in ("Testing", "OOT"):
        for dmode in ("both", "table", "chart"):
            item = NodeItem(
                dto_sample,
                governance_mode="BANKING",
                active_sample=sample,
                root_rate=0.10,
                display_mode=dmode,
                theme="light",
            )
            img = QImage(int(NODE_W), int(NODE_H), QImage.Format.Format_ARGB32)
            img.fill(Qt.GlobalColor.white)
            painter = QPainter(img)
            item.paint(painter, QStyleOptionGraphicsItem(), None)
            painter.end()
            assert item.boundingRect().width() == pytest.approx(NODE_W)
            assert item.boundingRect().height() == pytest.approx(NODE_H)


def test_dec78_pass2b_tgproj_v2_roundtrip_and_v1_backward_compat(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-78 Pass 2B: .tgproj v2 round-trip restores edited multivariate + [U] univariate trees,
    rehydrates WorkbenchShell into live TreeCanvas, and keeps legacy v1.0 loading intact.
    """
    import json

    coord, tid_multi = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
    # Apply a structural manual override so -i1 and manual_overrides persist cleanly.
    coord.edit_node_structure(
        "grow_tree_one_level",
        None,
        category="Business Policy",
        reason="Persist structural edit into .tgproj v2 manifest.",
        tree_id=tid_multi,
    )
    orig_fp = coord.get_governance_stamp(tid_multi).params_fingerprint
    assert "-i1" in orig_fp

    # Promote a univariate [U] tree into the same project.
    promoted_ids = coord.promote_univariate_trees(["income"], tree_id=tid_multi, max_depth=2)
    assert len(promoted_ids) == 1
    tid_uni = promoted_ids[0]
    assert coord.get_governance_stamp(tid_uni).model_scope == "UNIVARIATE"

    proj_v2 = tmp_path / "persisted_v2.tgproj"
    saved = coord.save_project(proj_v2)
    assert saved.schema_version == "2.0"

    # Rehydrate into a brand-new SessionCoordinator & WorkbenchShell.
    fresh_coord = SessionCoordinator()
    shell = WorkbenchShell(fresh_coord, theme="light")
    try:
        assert shell.open_project_from(proj_v2) is True
        summaries = {s.tree_id: s for s in fresh_coord.list_tree_summaries()}
        assert tid_multi in summaries and tid_uni in summaries
        assert summaries[tid_multi].flow_state == "TRAINED"
        assert summaries[tid_uni].flow_state == "TRAINED"
        assert fresh_coord.get_governance_stamp(tid_multi).params_fingerprint == orig_fp
        assert len(fresh_coord.get_override_rows(tid_multi)) == 1
        assert fresh_coord.get_governance_stamp(tid_uni).model_scope == "UNIVARIATE"
        assert fresh_coord.get_governance_stamp(tid_uni).univariate_predictor == "income"

        # Live TreeSnapshot + SQL rules export work immediately after rehydration.
        snap = fresh_coord.get_tree_snapshot(tid_multi)
        assert len(snap.nodes) >= 3
        rules = fresh_coord.get_rules(tid_multi, fmt="sql")
        assert rules.raw_code.strip()

        # WorkbenchShell renders live TreeCanvas (stack index 1, NOT empty state 0).
        tree_stack = shell.workspace.analysis_subtabs.widget(0)
        assert tree_stack.currentIndex() == 1
    finally:
        shell.close()

    # Legacy schema v1.0 backward compatibility.
    raw_v2 = json.loads(proj_v2.read_text(encoding="utf-8"))
    v1_trees = {}
    for k, entry in raw_v2["trees"].items():
        v1_trees[k] = {
            fld: entry[fld]
            for fld in (
                "name", "engine", "train_params", "seed",
                "governance_mode", "apply_jeffreys", "pd_floor",
                "params_fingerprint", "manual_overrides",
            )
        }
    proj_v1 = tmp_path / "legacy_v1.tgproj"
    proj_v1.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "dataset_ref": raw_v2["dataset_ref"],
                "dataset_sha256": None,
                "trees": v1_trees,
                "utc_timestamp": raw_v2["utc_timestamp"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    coord_v1 = SessionCoordinator()
    manifest_v1 = coord_v1.load_project(proj_v1)
    assert manifest_v1.schema_version == "1.0"
    assert len(coord_v1.list_tree_summaries()) == 2


# ---------------------------------------------------------------------------
# Amendment DEC-79 — Pass 2A Verification Tests
# ---------------------------------------------------------------------------


def test_dec79_pass2a_brand_lockups_transparent_and_theme_aware(
    qapp: QApplication,
) -> None:
    """DEC-79 Pass 2A: Vector brand lockups & HiDPI PNGs exist, are transparent RGBA,
    and render crisply in AboutTreeGovDialog and Empty Workbench Canvas Cards.
    """
    import xml.etree.ElementTree as ET

    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QLabel

    from treegov.gui._shell_wiring import AboutTreeGovDialog
    from treegov.gui.icons import BRAND_DIR, load_brand_lockup_pixmap

    repo_root = REPO_ROOT
    mark_svg = BRAND_DIR / "treegov_mark.svg"
    brand_light_png = BRAND_DIR / "treegov_logo.png"
    brand_dark_png = BRAND_DIR / "treegov_logo_dark.png"
    light_png = repo_root / "docs" / "assets" / "treegov_logo.png"
    dark_png = repo_root / "docs" / "assets" / "treegov_logo_dark.png"

    # DEC-81 Pass 6: obsolete Proposal-B lockup SVGs purged; official RGBA PNGs + 7-node mark remain.
    assert not (BRAND_DIR / "treegov_lockup_light.svg").exists()
    assert not (BRAND_DIR / "treegov_lockup_dark.svg").exists()

    for p in (mark_svg, brand_light_png, brand_dark_png, light_png, dark_png):
        assert p.is_file(), f"Missing brand asset: {p}"

    mark_root = ET.fromstring(mark_svg.read_text(encoding="utf-8"))
    mark_rects = [el for el in mark_root.iter() if el.tag.endswith("rect")]
    assert len(mark_rects) == 7 and all(r.attrib.get("fill") == "none" for r in mark_rects)

    for png_path in (brand_light_png, brand_dark_png, light_png, dark_png):
        img = QImage(str(png_path))
        assert not img.isNull()
        assert img.width() >= 1000 and img.height() > 0
        assert img.hasAlphaChannel()
        assert img.pixelColor(0, 0).alpha() == 0, f"Corner pixel not transparent in {png_path}"

    for theme in ("light", "dark"):
        pm = load_brand_lockup_pixmap(theme=theme, width=320, dpr=2.0)
        assert not pm.isNull()
        assert pm.deviceIndependentSize().width() == pytest.approx(320.0)

    shell = WorkbenchShell(theme="light")
    try:
        mark_lbl = shell.workspace.analysis_subtabs.widget(0).widget(0).findChild(QLabel, "emptyStateMark")
        assert mark_lbl is not None and not mark_lbl.pixmap().isNull()
        assert mark_lbl.pixmap().deviceIndependentSize().width() == pytest.approx(280.0)
        shell.retheme("dark")
        assert not mark_lbl.pixmap().isNull()

        for theme in ("light", "dark"):
            about = AboutTreeGovDialog(theme=theme, parent=shell)
            try:
                logo = about.findChild(QLabel, "aboutLogoLabel")
                assert logo is not None and not logo.pixmap().isNull()
                assert logo.pixmap().deviceIndependentSize().width() == pytest.approx(320.0)
            finally:
                about.close()
    finally:
        shell.close()


def test_dec79_pass2a_mrm_lifecycle_hud_clear_aux_windows_bulk_close_and_menus(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-79 Pass 2A: Full HUD clear, auxiliary window auto-close, bulk close actions,
    and Validation & MRM menu placement of Evaluate OOS and View CV.
    """
    from treegov.gui._shell_mrm_wiring import (
        open_champion_challenger_dialog,
        open_manual_override_dialog,
        open_univariate_dialog,
    )
    from treegov.gui._shell_wiring import (
        close_all_trees,
        close_project,
        close_univariate_trees,
    )

    coord, tid_multi = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
    uni_ids = coord.promote_univariate_trees(["income"], tree_id=tid_multi, max_depth=2)
    assert len(uni_ids) == 1

    shell = WorkbenchShell(coord, theme="light")
    try:
        # 1. Menu alignment: act_evaluate_oos and act_view_cv live in Validation & MRM menu.
        val_ids = [a.objectName() for a in shell._menus._menu_validation.actions() if a.objectName()]
        tree_ids = [a.objectName() for a in shell._menus._menu_tree.actions() if a.objectName()]
        assert "act_evaluate_oos" in val_ids
        assert "act_view_cv" in val_ids
        assert "act_evaluate_oos" not in tree_ids
        assert "act_view_cv" not in tree_ids
        assert val_ids.index("act_evaluate_oos") < val_ids.index("act_load_oot")

        # 2. Close All Univariate Trees [U] removes only [U] trees and preserves multivariate trees.
        closed_uni = close_univariate_trees(shell, force=True)
        assert closed_uni == 1
        remaining = [s.tree_id for s in coord.list_tree_summaries()]
        assert remaining == [tid_multi]

        # 3. Close All Trees removes all trees while keeping loaded dataset ref and clearing HUD.
        assert coord._dataset_path is not None
        closed_all = close_all_trees(shell, force=True)
        assert closed_all == 1
        assert len(coord.list_tree_summaries()) == 0
        assert coord._dataset_path is not None
        assert shell.properties_hud._lbl_fp_val.text() == "—"
        assert shell.properties_hud._lbl_file_val.text() == "—"
        assert shell.properties_hud._lbl_rows_val.text() == "—"

        # 4. Open auxiliary windows, then Close Project auto-closes all 3 and clears HUD.
        coord2, tid2 = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
        shell2 = WorkbenchShell(coord2, theme="light")
        try:
            u_dlg = open_univariate_dialog(shell2)
            cc_dlg = open_champion_challenger_dialog(shell2)
            mo_dlg = open_manual_override_dialog(shell2)
            assert u_dlg is not None and cc_dlg is not None and mo_dlg is not None
            assert close_project(shell2, force=True) is True
            assert getattr(shell2, "_univariate_window", None) is None
            assert getattr(shell2, "_open_champion_challenger_dialog", None) is None
            assert getattr(shell2, "_open_manual_override_dialog", None) is None
            assert len(coord2.list_tree_summaries()) == 0
            assert shell2.properties_hud._lbl_fp_val.text() == "—"
            assert shell2.properties_hud._lbl_file_val.text() == "—"
            assert shell2.properties_hud._lbl_rows_val.text() == "—"
        finally:
            shell2.close()
    finally:
        shell.close()


def test_dec79_pass2a_reopened_tgproj_rows_univariate_prune_and_inspection_banner(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-79/DEC-80 Pass 2A: Reopened .tgproj v2 restores dataset_n_rows > 0 in HUD,
    rehydrates live cache when CSV exists (hiding inspection banner on multivariate trees),
    disables Prune Branch on [U] univariate trees, and shows inspection banner on [U] / missing CSV.
    """
    coord, tid_multi = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
    tid_uni = coord.promote_univariate_trees(["income"], tree_id=tid_multi, max_depth=2)[0]
    proj_path = tmp_path / "pass2a_reopen.tgproj"
    coord.save_project(proj_path)

    fresh_coord = SessionCoordinator()
    shell = WorkbenchShell(fresh_coord, theme="light")
    try:
        assert shell.open_project_from(proj_path) is True
        # Real dataset_n_rows restored in HUD (not 0 or '—').
        rows_txt = shell.properties_hud._lbl_rows_val.text().replace(",", "").strip()
        assert rows_txt.isdigit() and int(rows_txt) > 0
        # Live cache rehydrated for multivariate tree -> inspection banner hidden (DEC-80).
        assert fresh_coord.has_live_training_cache(tid_multi) is True
        assert shell.workspace._inspection_banner.isHidden()

        # Switching to [U] univariate tree suppresses inspection banner (DEC-81 Pass 2)
        # while still blocking Prune Branch (can_remove_branch == False).
        shell._select_tree(tid_uni)
        assert fresh_coord.has_live_training_cache(tid_uni) is False
        assert shell.workspace._inspection_banner.isHidden()
        caps_uni = fresh_coord.get_node_edit_capabilities(0, tree_id=tid_uni)
        assert caps_uni.can_remove_branch is False
        assert dict(caps_uni.disabled_reasons).get("act_remove_branch") == "iedit_err_univariate"
    finally:
        shell.close()


def test_dec79_pass2a_node_item_option_a_counts_and_canvas_text_click_safety(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-79 Pass 2A: NodeItem under Testing populates true per-node sample_class_counts
    summing to sample_n, and TreeCanvas split/edge text items disallow click selection.
    """
    from PySide6.QtWidgets import QGraphicsTextItem

    from treegov.gui.node_item import NodeItem

    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
    coord.evaluate_oos(tid)
    snap_test = coord.get_tree_snapshot(tid, sample="Testing")

    assert snap_test.nodes
    for nd in snap_test.nodes:
        assert nd.sample_n is not None
        assert len(nd.sample_class_counts) == len(nd.class_labels)
        assert sum(nd.sample_class_counts) == nd.sample_n
        item = NodeItem(nd, governance_mode="BANKING", active_sample="Testing", theme="light")
        eff_counts, _eff_rates = item._effective_counts_and_rates()
        assert eff_counts == nd.sample_class_counts
        _pct, tot_n = item._painted_total_row_values()
        assert tot_n == nd.sample_n == sum(eff_counts)

    shell = WorkbenchShell(coord, theme="light")
    try:
        shell.workspace.render_tree_snapshot(snap_test)
        text_items = [
            it for it in shell.workspace.tree_canvas._scene.items()
            if isinstance(it, QGraphicsTextItem)
        ]
        assert len(text_items) >= 2
        for ti in text_items:
            assert ti.textInteractionFlags() == Qt.TextInteractionFlag.NoTextInteraction
            assert not bool(ti.flags() & ti.GraphicsItemFlag.ItemIsSelectable)
            assert not bool(ti.flags() & ti.GraphicsItemFlag.ItemIsFocusable)
    finally:
        shell.close()


# =========================================================================
# DEC-79 Pass 2B — Wizard Steps 2/4/5, Ordinal 4-Col, MRM Dialogs & Chrome
# =========================================================================


def test_dec79_pass2b_step2_population_modal_localized_levels_and_zero_hover_focus(
    qapp: QApplication,
) -> None:
    """DEC-79 Pass 2B: Step 2 modal PopulationValuesDialog, ES levels, zero hover focus-steal."""
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QAbstractItemView, QLineEdit, QPushButton

    from treegov.gui.data_variables_step import DataVariablesStep, PopulationValuesDialog

    prev_lang = get_language()
    set_language("es")
    try:
        meta = {
            "filename": "credit.csv",
            "n_rows": 200,
            "columns": ["bad", "income", "grade", "pop_flag"],
            "types": {
                "bad": "NOMINAL",
                "income": "CONTINUOUS",
                "grade": "ORDINAL",
                "pop_flag": "NOMINAL",
            },
        }
        target_profiles = {"bad": {0: 160, 1: 40}}
        pop_profiles = {"pop_flag": {"values": ["OK", "EXCL", "OTHER"], "counts": {"OK": 150, "EXCL": 30, "OTHER": 20}}}
        step = DataVariablesStep(
            meta, target_profiles=target_profiles, population_profiles=pop_profiles
        )
        step.show()
        qapp.processEvents()
        try:
            # 1. Localized measurement levels in tblVariables Col 2 while preserving canonical UserRole.
            levels_shown = {
                step._tbl_variables.item(r, 0).text(): (
                    step._tbl_variables.item(r, 2).text(),
                    step._tbl_variables.item(r, 2).data(Qt.ItemDataRole.UserRole),
                )
                for r in range(step._tbl_variables.rowCount())
            }
            assert levels_shown["income"] == ("Continua", "CONTINUOUS")
            assert levels_shown["grade"] == ("Ordinal", "ORDINAL")
            assert levels_shown["bad"] == ("Nominal", "NOMINAL")

            # 2. Population button disabled until population_col selected; modal updates OK values.
            btn_pop = step.findChild(QPushButton, "btnConfigurePopulationOk")
            assert btn_pop is not None
            assert btn_pop.isEnabled() is False
            step._combo_population.setCurrentIndex(step._combo_population.findData("pop_flag"))
            assert btn_pop.isEnabled() is True
            assert "(3/3)" in btn_pop.text()
            assert step.selected_ok_values() == ("OK", "EXCL", "OTHER")

            dlg = PopulationValuesDialog(
                "pop_flag",
                [("OK", 150), ("EXCL", 30), ("OTHER", 20)],
                ["OK", "EXCL", "OTHER"],
                parent=step,
            )
            dlg._tbl.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
            assert dlg.selected_values() == ("OK", "OTHER")
            dlg.close()

            # 3. Real QTest.mouseMove hover over tblClasses row 0 & row 1 NEVER steals focus or opens editor.
            step._combo_target.setCurrentIndex(step._combo_target.findData("bad"))
            qapp.processEvents()
            assert step._tbl_classes.rowCount() == 2
            assert step._tbl_classes.findChildren(QLineEdit) == []
            step.setFocus()
            qapp.processEvents()
            for r in (0, 1):
                rect = step._tbl_classes.visualItemRect(step._tbl_classes.item(r, 2))
                QTest.mouseMove(step._tbl_classes.viewport(), rect.center())
                qapp.processEvents()
                assert step._tbl_classes.state() != QAbstractItemView.State.EditingState
                assert not isinstance(QApplication.focusWidget(), QLineEdit)
            assert step.class_labels() == {0: "0", 1: "1"}
        finally:
            step.close()
    finally:
        set_language(prev_lang)


def test_dec79_pass2b_wizard_cards_max_depth_0_and_primary_ctas(
    qapp: QApplication,
) -> None:
    """DEC-79 Pass 2B: GovernanceStep two cards, StoppingTab max_depth=0..20, primary CTAs."""
    from PySide6.QtWidgets import QDialogButtonBox, QFrame, QWizard

    from treegov.gui._advanced_tabs import StoppingTab
    from treegov.gui.governance_step import GovernanceStep
    from treegov.gui.model_wizard import ModelWizard

    prev_lang = get_language()
    set_language("es")
    try:
        # 1. GovernanceStep two separated cards
        gov = GovernanceStep()
        card_b = gov.findChild(QFrame, "govCardBanking")
        card_r = gov.findChild(QFrame, "govCardResearch")
        assert card_b is not None and card_r is not None
        assert card_b.isAncestorOf(gov._banking_controls) is True
        assert card_r.isAncestorOf(gov._banking_controls) is False
        assert card_b.property("selected") is True
        assert card_r.property("selected") is False
        gov._rb_research.setChecked(True)
        assert card_b.property("selected") is False
        assert card_r.property("selected") is True
        gov.close()

        # 2. StoppingTab accepts max_depth=0 with localized tooltip
        tab = StoppingTab(max_depth=0)
        tab.retranslate_ui()
        assert tab.spin_max_depth.minimum() == 0
        assert tab.spin_max_depth.maximum() == 20
        assert tab.spin_max_depth.value() == 0
        assert tab.values()["max_depth"] == 0
        assert "0 =" in tab.spin_max_depth.toolTip()
        tab.close()

        # 3. ModelWizard FinishButton & QuickJustificationDialog Apply carry primary=True
        wiz = ModelWizard(
            {"filename": "d.csv", "n_rows": 100, "columns": ["bad", "x"], "types": {"bad": "NOMINAL", "x": "CONTINUOUS"}},
            target_profiles={"bad": {0: 80, 1: 20}},
        )
        fin = wiz.button(QWizard.WizardButton.FinishButton)
        assert fin is not None and fin.property("primary") is True
        wiz.close()

        qjd = QuickJustificationDialog("Test", mode="RESEARCH")
        ok_btn = qjd._buttons.button(QDialogButtonBox.StandardButton.Ok)
        assert ok_btn is not None and ok_btn.property("primary") is True
        assert ok_btn.isEnabled() is True
        qjd.close()
    finally:
        set_language(prev_lang)


def test_dec79_pass2b_ordinal_4col_table_and_nominal_single_error(
    qapp: QApplication,
) -> None:
    """DEC-79 Pass 2B: Ordinal 4-column table live badges + Nominal single non-duplicated error."""
    from PySide6.QtWidgets import QLabel, QTableWidget

    prev_lang = get_language()
    set_language("es")
    try:
        ok_prev = lambda _p, s: SplitPreviewDTO(
            valid=True,
            violations=(),
            child_ns=tuple(len(g) * 25 for g in s["groups"]),  # type: ignore[arg-type]
            child_weights=tuple(float(len(g) * 25) for g in s["groups"]),  # type: ignore[arg-type]
        )
        dlg = DefineSplitDialog(
            _sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="grade"
        )
        tbl = dlg.findChild(QTableWidget, "ordinalSplitTable")
        assert tbl is not None
        assert tbl.columnCount() == 4
        assert tbl.rowCount() == 4  # A, B, C, D — zero fake separator rows
        for r in range(tbl.rowCount()):
            assert "sin corte" not in tbl.item(r, 0).text().lower()
        # Initially default cut is at index 1 -> A,B in B1; C,D in B2
        assert [tbl.item(r, 2).text() for r in range(4)] == ["B1", "B1", "B2", "B2"]
        # Toggle checkbox on row 0 -> adds cut below A -> A in B1; B in B2; C,D in B3
        tbl.item(0, 3).setCheckState(Qt.CheckState.Checked)
        assert [tbl.item(r, 2).text() for r in range(4)] == ["B1", "B2", "B3", "B3"]
        assert len(dlg.ordinal_editor.groups()) == 3
        assert dlg.preview_table.rowCount() == 3
        dlg.close()

        # Nominal empty-group shows ONLY ONE non-duplicated Spanish error
        empty_prev = lambda _p, _s: SplitPreviewDTO(
            valid=False,
            violations=("Each branch must contain at least 1 training observation (empty branch)",),
            child_ns=(100, 0),
            child_weights=(100.0, 0.0),
        )
        dlg_n = DefineSplitDialog(
            _sample_candidates_snapshot("CHAID"), empty_prev, "RESEARCH", initial_predictor="region"
        )
        dlg_n.nominal_editor.btn_new.click()  # Group 3 is empty
        err_lbl = dlg_n.findChild(QLabel, "lblDefineSplitError")
        assert err_lbl is not None
        assert err_lbl.text() == tr("iedit_nom_empty_group_err")
        assert tr("iedit_def_err_empty_branch") not in err_lbl.text()
        dlg_n.close()
    finally:
        set_language(prev_lang)


def test_dec79_pass2b_prune_override_defvar_cc_export_and_univariate_fresh_start(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-79 Pass 2B: Prune unpruned Row 0 disabled, Override ES category, DefVar ES inferred,
    ChampionChallenger CSV/MD export, and UnivariateDialog fresh-start blank target.
    """
    from PySide6.QtWidgets import QLabel, QPushButton

    from treegov.gui.champion_challenger_dialog import ChampionChallengerDialog
    from treegov.gui.define_variable_dialog import DefineVariableDialog
    from treegov.gui.manual_override_dialog import ManualOverrideDialog
    from treegov.gui.prune_dialog import PruneDialog
    from treegov.gui.univariate_dialog import UnivariateDialog
    from treegov.gui.view_models import (
        ChampionChallengerDTO,
        OverrideRowDTO,
        VariableProfileDTO,
    )

    prev_lang = get_language()
    set_language("es")
    try:
        # 1. PruneDialog Row 0 (Sin podar) keeps Apply disabled when unpruned
        dlg_p = PruneDialog(
            None,
            sequence=[{"alpha": 0.02, "n_leaves": 3, "r_subtree": 0.14}],
            base_step={"alpha": 0.0, "n_leaves": 6, "r_subtree": 0.10},
        )
        btn_apply = dlg_p.findChild(QPushButton, "btnApplyPrune")
        assert btn_apply is not None
        assert dlg_p.table.currentRow() == 0
        assert btn_apply.isEnabled() is False
        assert btn_apply.text() == tr("prune_btn_apply")
        dlg_p.table.selectRow(1)
        assert btn_apply.isEnabled() is True
        dlg_p.close()

        # 2. ManualOverrideDialog localizes [Política de negocio] in ES and switches to EN
        ov_row = OverrideRowDTO(
            index=0,
            utc_timestamp="2026-12-25T00:00:00Z",
            node_id=2,
            action="define_split",
            fp_before="aaaa",
            fp_after="bbbb",
            category="Business Policy",
            justification="Umbral regulatorio aprobado por comité.",
            raw_params="",
        )
        dlg_ov = ManualOverrideDialog(rows=[ov_row])
        assert dlg_ov.table.item(0, 5).text().startswith("[Política de negocio]")
        set_language("en")
        dlg_ov.retranslate_ui()
        assert dlg_ov.table.item(0, 5).text().startswith("[Business Policy]")
        dlg_ov.close()
        set_language("es")

        # 3. DefineVariableDialog localizes Tipo inferido in ES
        prof = VariableProfileDTO(
            name="income", role="predictor", inferred_type="CONTINUOUS",
            current_level="CONTINUOUS", n_total=100, n_valid=100, n_missing=0,
            n_unique=50, is_integer=False, min_val=10.0, max_val=90.0,
        )
        dlg_dv = DefineVariableDialog([prof])
        lbl_inf = dlg_dv.findChild(QLabel, "lblInferredType")
        assert lbl_inf is not None and lbl_inf.text() == "Continua"
        dlg_dv.close()

        # 4. ChampionChallengerDialog exports valid CSV and Markdown reports
        from treegov.gui.view_models import GovernanceStamp

        cc_stamp = GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            params_fingerprint="fp_champ_1234",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )
        cc_dto = ChampionChallengerDTO(
            stamp=cc_stamp,
            champion_fingerprint="fp_champ_1234",
            challenger_fingerprint="fp_chall_5678",
            champion_mode="BANKING",
            challenger_mode="BANKING",
            mixed_governance_warning=False,
            n_common_routed=180,
            n_total=200,
            champion_coverage=0.95,
            challenger_coverage=0.92,
            metrics=(("Gini", 0.4512, 0.4789, 0.0277), ("KS", 0.3100, 0.3350, 0.0250)),
        )
        dlg_cc = ChampionChallengerDialog(None)
        btn_exp = dlg_cc.findChild(QPushButton, "btnExportCcReport")
        assert btn_exp is not None and btn_exp.isEnabled() is False
        dlg_cc.render_result(cc_dto)
        assert btn_exp.isEnabled() is True
        csv_path = dlg_cc.export_report_to_path(tmp_path / "cc_report.csv")
        md_path = dlg_cc.export_report_to_path(tmp_path / "cc_report.md")
        csv_txt = csv_path.read_text(encoding="utf-8")
        md_txt = md_path.read_text(encoding="utf-8")
        assert "fp_champ_1234" in csv_txt and "0.4512" in csv_txt
        assert "fp_chall_5678" in md_txt and "| Gini |" in md_txt
        dlg_cc.close()

        # 5. UnivariateDialog fresh open starts blank (never inheriting multivariate target)
        coord, _tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
        dlg_u = UnivariateDialog(coord)
        assert dlg_u._combo_target.currentIndex() == 0
        assert dlg_u._combo_target.currentData() is None
        assert dlg_u._btn_refresh.isEnabled() is False
        assert dlg_u.table.rowCount() == 0
        dlg_u.close()
    finally:
        set_language(prev_lang)


# =========================================================================
# DEC-80 Pass 2A — Proposal 2 Brand Lockup, Atomic Canvas Labels, HUD Sync,
# Live .tgproj Rehydration, Vector Checkmark, 2+1 Charts & Localized Grow
# =========================================================================


def test_dec80_pass2a_proposal2_brand_svgs_and_transparent_pngs(
    qapp: QApplication,
) -> None:
    """DEC-81 Pass 6: Official transparent RGBA HiDPI PNGs + tokenized 7-hollow-node
    treegov_mark.svg exist across docs/assets and resources/brand, while obsolete
    Proposal-B lockup SVGs & generator script remain purged.
    """
    import xml.etree.ElementTree as ET

    from PySide6.QtGui import QImage

    brand_dir = FRONTEND_DIR / "resources" / "brand"
    assert not (brand_dir / "treegov_lockup_light.svg").exists()
    assert not (brand_dir / "treegov_lockup_dark.svg").exists()
    assert not (REPO_ROOT / "scripts" / "generate_brand_assets.py").exists()

    mark_path = brand_dir / "treegov_mark.svg"
    assert mark_path.is_file(), "Missing treegov_mark.svg"
    raw = mark_path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw
    svg_txt = raw.decode("utf-8")
    assert not HEX_RE.findall(svg_txt)
    root = ET.fromstring(svg_txt)
    rects = [el for el in root.iter() if el.tag.endswith("rect")]
    assert len(rects) == 7, f"treegov_mark.svg expected 7 node rects, got {len(rects)}"
    for rect in rects:
        assert rect.attrib.get("fill") == "none", (
            f"treegov_mark.svg rect must have fill='none', got {rect.attrib!r}"
        )
    circles = [el for el in root.iter() if el.tag.endswith("circle")]
    assert len(circles) == 4, f"treegov_mark.svg expected 4 junction dots, got {len(circles)}"
    texts = [el for el in root.iter() if el.tag.endswith("text")]
    assert texts == []

    for png_path in (
        REPO_ROOT / "docs" / "assets" / "treegov_logo.png",
        REPO_ROOT / "docs" / "assets" / "treegov_logo_dark.png",
        brand_dir / "treegov_logo.png",
        brand_dir / "treegov_logo_dark.png",
    ):
        assert png_path.is_file(), f"Missing {png_path}"
        img = QImage(str(png_path))
        assert not img.isNull()
        assert img.hasAlphaChannel() is True
        assert 1000 <= img.width() <= 1250 and img.height() > 0
        # All four corners must be transparent (alpha == 0).
        for cx, cy in (
            (0, 0),
            (img.width() - 1, 0),
            (0, img.height() - 1),
            (img.width() - 1, img.height() - 1),
        ):
            assert img.pixelColor(cx, cy).alpha() == 0


def test_dec80_pass2a_atomic_canvas_label_item_no_stacked_rects(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-80 Pass 2A: TreeCanvas split & edge labels use atomic _CanvasLabelItem
    with zero separate QGraphicsRectItem background boxes.
    """
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QGraphicsRectItem

    from treegov.gui.tree_canvas import TreeCanvas, _CanvasLabelItem

    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
    snap = coord.get_tree_snapshot(tid)
    canvas = TreeCanvas(theme="light")
    try:
        canvas.set_snapshot(snap)
        rect_items = [
            it for it in canvas._scene.items() if isinstance(it, QGraphicsRectItem)
        ]
        assert rect_items == [], "Stacked QGraphicsRectItem labels must not exist"
        atomic_items = [
            it for it in canvas._scene.items() if isinstance(it, _CanvasLabelItem)
        ]
        assert len(atomic_items) >= 3
        for item in atomic_items:
            assert not bool(item.flags() & item.GraphicsItemFlag.ItemIsSelectable)
            assert not bool(item.flags() & item.GraphicsItemFlag.ItemIsFocusable)
            assert item.acceptedMouseButtons() == Qt.MouseButton.NoButton
            img = QImage(200, 60, QImage.Format.Format_ARGB32)
            painter = QPainter(img)
            item.paint(painter, None, None)
            painter.end()
            assert not img.isNull()
    finally:
        canvas.close()


def test_dec80_pass2a_hud_testing_sample_events_sync(qapp: QApplication) -> None:
    """DEC-80 Pass 2A: PropertiesHudWidget displays active Testing sample Events (357)
    and Bad rate matching NodeItem (never Training's 832).
    """
    from treegov.gui.properties_hud import PropertiesHudWidget

    hud = PropertiesHudWidget(theme="light")
    try:
        hud.set_dataset_info("credit.csv", 5960, 13, "Testing")
        node_test = NodeViewDTO(
            node_id=0,
            parent_id=None,
            depth=0,
            child_ids=(1, 2),
            is_leaf=False,
            n=4172,
            pct_total=1.0,
            n_events=(832, 3340),
            w_events=(832.0, 3340.0),
            event_rates=(832 / 4172, 3340 / 4172),
            class_labels=("Bad", "Good"),
            target_class_index=0,
            predicted_class="Good",
            gini_impurity=0.319,
            split_feature="DEBTINC",
            split_stat_label="dI=0.05",
            edge_label_from_parent=None,
            leaf_reason=None,
            sample_n=1788,
            sample_event_rate=357 / 1788,
            is_pruned_override=False,
            sample_class_counts=(357, 1431),
            sample_class_rates=(357 / 1788, 1431 / 1788),
            sample_pct_pop=100.0,
        )
        hud.set_node(node_test)
        assert hud._lbl_pop_val.text() == "1,788 (100.0%)"
        assert hud._lbl_events_val.text() == "357"
        assert "832" not in hud._lbl_events_val.text()
        assert hud._lbl_rate_val.text() == f"{(357 / 1788) * 100.0:.2f}%"
    finally:
        hud.close()


def test_dec80_pass2a_tgproj_v2_live_rehydration_and_missing_csv_fallback(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-80 Pass 2A: Reopening .tgproj v2 with existing CSV rehydrates live cache
    (banner hidden, grow_one_level works without altering saved fingerprint beforehand);
    missing CSV falls back cleanly to inspection mode.
    """
    coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="RESEARCH", max_depth=1)
    fp_saved = coord.get_tree_snapshot(tid).stamp.params_fingerprint
    proj_path = tmp_path / "live_rehydrate.tgproj"
    coord.save_project(proj_path)

    # 1. Reopen while CSV still exists -> live cache rehydrated, banner hidden, grow works!
    fresh_coord = SessionCoordinator()
    shell = WorkbenchShell(fresh_coord, theme="light")
    try:
        assert shell.open_project_from(proj_path) is True
        assert fresh_coord.has_live_training_cache(tid) is True
        assert shell.workspace._inspection_banner.isHidden() is True
        assert fresh_coord.get_tree_snapshot(tid).stamp.params_fingerprint == fp_saved
        n_before = len(fresh_coord.get_tree_snapshot(tid).nodes)
        res = fresh_coord.edit_node_structure(
            "grow_tree_one_level", None, category="Other", reason="", tree_id=tid
        )
        assert len(fresh_coord.get_tree_snapshot(tid).nodes) > n_before
        assert res.fp_after.endswith("-i1")
    finally:
        shell.close()

    # 2. Remove CSV and reopen -> clean inspection mode fallback with banner visible.
    csv_path = tmp_path / "credit_94b.csv"
    csv_path.unlink()
    fallback_coord = SessionCoordinator()
    shell2 = WorkbenchShell(fallback_coord, theme="light")
    try:
        assert shell2.open_project_from(proj_path) is True
        assert fallback_coord.has_live_training_cache(tid) is False
        assert shell2.workspace._inspection_banner.isHidden() is False
    finally:
        shell2.close()


def test_dec80_pass2a_check_icon_menu_shadow_and_47_svgs(qapp: QApplication) -> None:
    """DEC-80 Pass 2A: check_white.svg in brand/, $CHECK_ICON resolved in QSS,
    NoDropShadowWindowHint on top menus, and icons/ stays at exact 47 SVGs.
    """
    check_svg = FRONTEND_DIR / "resources" / "brand" / "check_white.svg"
    assert check_svg.is_file()
    assert len(list((FRONTEND_DIR / "resources" / "icons").glob("*.svg"))) == 47

    for theme in ("light", "dark"):
        qss = render_stylesheet(theme, use_cache=False)
        assert "$CHECK_ICON" not in qss
        assert "check_white.svg" in qss

    shell = WorkbenchShell(theme="light")
    try:
        for menu in shell.top_level_menus:
            assert bool(menu.windowFlags() & Qt.WindowType.NoDropShadowWindowHint)
    finally:
        shell.close()


def test_dec80_pass2a_gains_2plus1_grid_subtabs_and_treemap_highlight(
    qapp: QApplication,
) -> None:
    """DEC-80 Pass 2A: GainsRisksPanelV2 uses 2+1 QGridLayout, non-clipped sub-tabs,
    and highlight_node(leaf_id) highlights Gains Table row and all 3 Chart points.
    """
    from PySide6.QtWidgets import QGridLayout, QSizePolicy

    from treegov.gui.gains_risks_panel import GainsRisksPanelV2
    from treegov.gui.view_models import GainsRisksSnapshotDTO, GovernanceStamp

    prev_lang = get_language()
    try:
        set_language("es")
        panel = GainsRisksPanelV2(theme="light")
        assert [b.text() for b in panel._sub_buttons] == [
            "Ganancias",
            "Gráficos (Lift · KS · ROC)",
            "Riesgos",
            "Validación y Estabilidad",
        ]
        for btn in panel._sub_buttons:
            assert btn.focusPolicy() == Qt.FocusPolicy.NoFocus
            assert btn.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Minimum

        set_language("en")
        panel.retranslate_ui()
        assert [b.text() for b in panel._sub_buttons] == [
            "Gains",
            "Charts (Lift · KS · ROC)",
            "Risks",
            "Validation && Stability",
        ]

        # 3 + 2 balanced QGridLayout on GainsCharts (KPI strip row 0, 3 curves row 1, 2 curves row 2).
        grid = panel.gains_charts.layout()
        assert isinstance(grid, QGridLayout)
        cum_pos = grid.getItemPosition(grid.indexOf(panel.gains_charts._charts["cumulative"]))
        ks_pos = grid.getItemPosition(grid.indexOf(panel.gains_charts._charts["ks"]))
        roc_pos = grid.getItemPosition(grid.indexOf(panel.gains_charts._charts["roc"]))
        resp_pos = grid.getItemPosition(grid.indexOf(panel.gains_charts._charts["response"]))
        lift_pos = grid.getItemPosition(grid.indexOf(panel.gains_charts._charts["lift"]))
        assert cum_pos[:2] == (1, 0)
        assert ks_pos[:2] == (1, 2)
        assert roc_pos[:2] == (1, 4)
        assert resp_pos[:2] == (2, 0)
        assert lift_pos[:2] == (2, 3)

        # Populate Gains snapshot and highlight leaf L2.
        stamp = GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            params_fingerprint="fp_hl",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )
        dto = GainsRisksSnapshotDTO(
            tree_id="t_hl",
            active_sample="Training",
            gains_by="leaf",
            gains_columns=(
                "label", "pd", "n", "n_good", "n_bad", "bad_rate",
                "n_cum", "n_bad_cum", "bad_rate_cum", "lift_cum",
                "pop_cum_pct", "bad_cum_pct",
            ),
            gains_rows=(
                ("L2", 0.35, 100, 65, 35, 0.35, 100, 35, 0.35, 2.0, 0.25, 0.50),
                ("L5", 0.12, 300, 265, 35, 0.1167, 400, 70, 0.175, 1.0, 1.0, 1.0),
            ),
            roc_points=(), gains_curve=(), lift_curve=(),
            confusion_labels=("Good", "Bad"), confusion_matrix=((330.0, 0.0), (0.0, 70.0)),
            risk_estimate=0.0, risk_se=0.0,
            oos_metrics=(), cv_folds_summary=(), oot_stability=(),
            stale_eval=False, stamp=stamp,
        )
        panel.set_snapshot(dto)
        assert panel.highlight_node(5) is True
        selected_rows = {idx.row() for idx in panel._tbl_gains.selectedIndexes()}
        assert selected_rows == {1}
        assert panel.gains_charts.active_index() == 1
        assert panel.highlight_node(None) is False
        assert panel.gains_charts.active_index() == -1
        panel.close()
    finally:
        set_language(prev_lang)


def test_dec80_pass2a_localized_grow_failure_mapping() -> None:
    """DEC-80 Pass 2A: _localize_grow_failure maps backend codes cleanly with zero [session]."""
    from treegov.gui._shell_interactive_wiring import _localize_grow_failure

    prev_lang = get_language()
    try:
        for lang in ("es", "en"):
            set_language(lang)
            for raw_exc, expected_key in (
                ("[session] grow_one_level could not split node 4 (rama_insuficiente)", "iedit_grow_reason_rama_insuficiente"),
                ("[session] grow_branch: sin_split_significativo", "iedit_grow_reason_sin_split"),
                ("[session] min_parent_size violated", "iedit_grow_reason_min_parent"),
                ("[session] min_child_size violated", "iedit_grow_reason_min_child"),
                ("[session] profundidad_maxima reached", "iedit_grow_reason_max_depth"),
                ("[session] max_depth reached", "iedit_grow_reason_max_depth"),
                ("[session] unknown internal reason", "iedit_grow_reason_generic"),
            ):
                msg = _localize_grow_failure(raw_exc)
                assert msg == tr(expected_key)
                assert "[session]" not in msg
    finally:
        set_language(prev_lang)


# =========================================================================
# DEC-80 Pass 2B — Final Pre-v1.0 Frontend Ergonomics Verification Tests
# =========================================================================


def test_dec80_pass2b_step1_2x2_grid_no_default_and_initial_engine(
    qapp: QApplication,
) -> None:
    """DEC-80 Pass 2B: Step 1 uses a 2x2 engine card grid, starts with no engine
    selected (isComplete() False, Next disabled), enables Next upon selection,
    displays escaped C&&RT, and honors explicit initial_engine.
    """
    from PySide6.QtWidgets import QFrame, QGridLayout, QWizard

    from treegov.gui.model_wizard import ModelWizard

    meta = {
        "filename": "credit.csv",
        "n_rows": 120,
        "columns": ["bad", "income", "grade"],
        "types": {"bad": "NOMINAL", "income": "CONTINUOUS", "grade": "ORDINAL"},
    }
    wiz = ModelWizard(meta, target_profiles={"bad": {0: 96, 1: 24}}, theme="light")
    try:
        wiz.restart()
        step1 = wiz.page_algorithm
        from PySide6.QtWidgets import QTreeWidget

        tree = step1.findChild(QTreeWidget, "algorithmCatalogTree")
        detail = step1.findChild(QFrame, "algorithmDetailCard")
        assert tree is not None and detail is not None
        assert len(step1._items) == 4
        assert step1._detail_stack.currentIndex() == 0
        assert step1.selected_engine() == ""
        assert step1.isComplete() is False
        next_btn = wiz.button(QWizard.WizardButton.NextButton)
        assert next_btn is not None and next_btn.isEnabled() is False

        assert step1._items["CRT"].text(0) == "C&RT"

        step1.select_engine("CRT")
        qapp.processEvents()
        assert step1.selected_engine() == "CRT"
        assert step1.isComplete() is True
        assert next_btn.isEnabled() is True
        assert step1._detail_stack.currentIndex() == 1
        assert step1._lbl_detail_name.text() == "C&RT"
    finally:
        wiz.close()

    # Re-opening with explicit initial_engine pre-selects cleanly.
    wiz_init = ModelWizard(
        meta,
        target_profiles={"bad": {0: 96, 1: 24}},
        initial_engine="QUEST",
        theme="light",
    )
    try:
        wiz_init.restart()
        assert wiz_init.page_algorithm.selected_engine() == "QUEST"
        assert wiz_init.page_algorithm.isComplete() is True
        assert wiz_init.page_algorithm._detail_stack.currentIndex() == 1
    finally:
        wiz_init.close()


def test_dec80_pass2b_step2_pop_btn_step4_centered_bar_and_compact_options(
    qapp: QApplication,
) -> None:
    """DEC-80 Pass 2B: Step 2 non-clipped OK Values button on row 2, Step 4 centered
    split bar, compact AdvancedOptionsDialog, and unified dialogHeader typography.
    """
    from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy

    from treegov.gui.advanced_options_dialog import AdvancedOptionsDialog
    from treegov.gui.algorithm_step import AlgorithmStep
    from treegov.gui.data_variables_step import DataVariablesStep
    from treegov.gui.validation_step import ValidationStep

    prev_lang = get_language()
    try:
        meta = {
            "filename": "credit.csv",
            "n_rows": 200,
            "columns": ["bad", "income", "pop_flag"],
            "types": {"bad": "NOMINAL", "income": "CONTINUOUS", "pop_flag": "NOMINAL"},
        }
        pop_profiles = {
            "pop_flag": {"values": ["OK", "EXCL", "OTHER"], "counts": {"OK": 150, "EXCL": 30, "OTHER": 20}}
        }
        set_language("es")
        step2 = DataVariablesStep(meta, population_profiles=pop_profiles, theme="light")
        try:
            btn = step2.findChild(QPushButton, "btnConfigurePopulationOk")
            assert btn is not None
            assert btn.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Minimum
            assert btn.text() == "Categorías incluidas"
            step2._combo_population.setCurrentIndex(step2._combo_population.findData("pop_flag"))
            assert btn.text() == "Categorías incluidas (3/3)"
            set_language("en")
            step2.retranslate_ui()
            assert btn.text() == "Included Categories (3/3)"
        finally:
            step2.close()

        # Step 4 centered split bar & QSS rule
        step4 = ValidationStep(theme="light")
        try:
            assert step4._bar_split.alignment() == Qt.AlignmentFlag.AlignCenter
        finally:
            step4.close()
        qss_light = render_stylesheet("light", use_cache=False)
        assert "QProgressBar#barTrainTestSplit" in qss_light
        assert "text-align: center;" in qss_light
        assert 'QLabel[dialogHeader="true"]' in qss_light

        # Unclipped AdvancedOptionsDialog width (DEC-81: >= 650px for ES/EN matrix actions)
        adv = AdvancedOptionsDialog("CRT", theme="light")
        try:
            assert adv.minimumWidth() >= 650
            assert adv.height() <= 450
        finally:
            adv.close()

        # Unified dialogHeader typography across dialogs & Step 1
        step1 = AlgorithmStep(theme="light")
        hdr1 = step1.findChild(QLabel, "lblAlgorithmHeader")
        assert hdr1 is not None and hdr1.property("dialogHeader") is True
        step1.close()

        qjd = QuickJustificationDialog("Grow", "RESEARCH", action_summary="Grow Node — Node 0")
        assert qjd._lbl_summary.property("dialogHeader") is True
        qjd.close()

        snap = _sample_candidates_snapshot("CRT")
        sp_dlg = SelectPredictorDialog(snap, "RESEARCH")
        assert sp_dlg._lbl_header.property("dialogHeader") is True
        sp_dlg.close()

        ss_dlg = SelectSurrogateDialog(snap, "RESEARCH")
        assert ss_dlg._lbl_header.property("dialogHeader") is True
        ss_dlg.close()

        ok_prev = lambda _p, _s: SplitPreviewDTO(
            valid=True, violations=(), child_ns=(50, 50), child_weights=(50.0, 50.0)
        )
        ds_dlg = DefineSplitDialog(snap, ok_prev, "RESEARCH", initial_predictor="income")
        assert ds_dlg._lbl_node.property("dialogHeader") is True
        ds_dlg.close()
    finally:
        set_language(prev_lang)


def test_dec80_pass2b_define_split_ordinal_height_and_nominal_exclusive_selection(
    qapp: QApplication,
) -> None:
    """DEC-80 Pass 2B: Ordinal table >= 185px with 28px rows; Nominal editor keeps
    strictly exclusive selection across group lists.
    """
    from PySide6.QtWidgets import QTableWidget

    ok_prev = lambda _p, s: SplitPreviewDTO(
        valid=True,
        violations=(),
        child_ns=tuple(len(g) * 25 for g in s["groups"]),  # type: ignore[arg-type]
        child_weights=tuple(float(len(g) * 25) for g in s["groups"]),  # type: ignore[arg-type]
    )
    dlg = DefineSplitDialog(
        _sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="grade"
    )
    try:
        assert dlg.height() >= 620
        tbl = dlg.findChild(QTableWidget, "ordinalSplitTable")
        assert tbl is not None
        assert tbl.minimumHeight() >= 180
        assert tbl.verticalHeader().defaultSectionSize() == 28

        # Switch to nominal predictor and verify exclusive selection across group lists.
        dlg.select_predictor("region")
        ed_nom = dlg.nominal_editor
        assert len(ed_nom.group_lists) == 2
        g0, g1 = ed_nom.group_lists[0], ed_nom.group_lists[1]
        g0.setCurrentRow(0)
        g0.item(0).setSelected(True)
        qapp.processEvents()
        assert len(g0.selectedItems()) == 1
        assert len(g1.selectedItems()) == 0

        # Selecting an item in group 1 clears selection in group 0 cleanly.
        g1.setCurrentRow(0)
        g1.item(0).setSelected(True)
        qapp.processEvents()
        assert len(g1.selectedItems()) == 1
        assert len(g0.selectedItems()) == 0

        # Selecting back in group 0 clears selection in group 1.
        g0.setCurrentRow(0)
        g0.item(0).setSelected(True)
        qapp.processEvents()
        assert len(g0.selectedItems()) == 1
        assert len(g1.selectedItems()) == 0
    finally:
        dlg.close()


def test_dec80_pass2b_univariate_metric_selector_and_disabled_candidates_until_target(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-80 Pass 2B: UnivariateDialog disables candidate predictors until target is
    selected, switches active metric cleanly between Gini and KS, updates KPI header,
    and ranks Top N & threshold filtering by active metric.
    """
    from PySide6.QtWidgets import QComboBox

    from treegov.gui.univariate_dialog import UnivariateDialog
    from treegov.gui.view_models import UnivariateRowDTO

    prev_lang = get_language()
    try:
        coord, _tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
        dlg = UnivariateDialog(coord, theme="light")
        try:
            # 1. Blank target placeholder disables candidate checklist & All/None buttons.
            assert dlg._combo_target.currentData() is None
            assert dlg.candidate_list.isEnabled() is False
            assert dlg.candidate_list.count() == 0
            assert dlg._btn_cand_all.isEnabled() is False
            assert dlg._btn_cand_none.isEnabled() is False

            # Selecting target enables candidate checklist and excludes target.
            idx_tgt = dlg._combo_target.findData("default")
            assert idx_tgt > 0
            dlg._combo_target.setCurrentIndex(idx_tgt)
            qapp.processEvents()
            assert dlg.candidate_list.isEnabled() is True
            assert dlg._btn_cand_all.isEnabled() is True
            assert dlg._btn_cand_none.isEnabled() is True
            cands = dlg.all_candidate_predictors()
            assert "default" not in cands
            assert set(cands) == {"income", "grade", "region"}

            # 2. Metric selector (#comboUniMetric) switches Gini <-> KS for KPI, filter, and Top N.
            combo_m = dlg.findChild(QComboBox, "comboUniMetric")
            assert combo_m is not None
            assert combo_m.count() == 2
            assert combo_m.itemData(0) == "gini" and combo_m.itemData(1) == "ks"

            row_high_gini = UnivariateRowDTO(
                predictor="p_high_gini",
                predictor_type="CONTINUOUS",
                gini=0.60,
                ks=0.20,
                auc=0.80,
                gini_std=None,
                ks_std=None,
                n_leaves=3,
                max_depth_actual=2,
                cut_points=(("p_high_gini", 10.0),),
                split_summary="<= 10 | > 10",
                monotonicity_flag="MONOTONIC_INC",
                eval_basis="oos",
                is_unvalidated=False,
                validation_warning=None,
                governance_mode="BANKING",
                params_fingerprint="fp1",
                status="ok",
                error_detail=None,
            )
            row_high_ks = UnivariateRowDTO(
                predictor="p_high_ks",
                predictor_type="CONTINUOUS",
                gini=0.25,
                ks=0.55,
                auc=0.625,
                gini_std=None,
                ks_std=None,
                n_leaves=3,
                max_depth_actual=2,
                cut_points=(("p_high_ks", 5.0),),
                split_summary="<= 5 | > 5",
                monotonicity_flag="MONOTONIC_DEC",
                eval_basis="oos",
                is_unvalidated=False,
                validation_warning=None,
                governance_mode="BANKING",
                params_fingerprint="fp2",
                status="ok",
                error_detail=None,
            )

            set_language("en")
            dlg.retranslate_ui()
            dlg.set_data([row_high_gini, row_high_ks])

            # Active metric = Gini
            assert dlg.active_metric() == "gini"
            assert dlg._lbl_kpi_gini_cap.text() == "Best Gini:"
            assert dlg._lbl_kpi_gini_val.text() == "0.6000"
            dlg.select_top_n(1)
            assert dlg.selected_predictors() == ("p_high_gini",)
            dlg._spin_min_gini.setValue(0.40)
            assert dlg.visible_predictors() == ("p_high_gini",)

            # Switch active metric to KS
            dlg._spin_min_gini.setValue(0.0)
            combo_m.setCurrentIndex(combo_m.findData("ks"))
            qapp.processEvents()
            assert dlg.active_metric() == "ks"
            assert dlg._lbl_kpi_gini_cap.text() == "Best KS:"
            assert dlg._lbl_kpi_gini_val.text() == "0.5500"
            dlg.select_top_n(1)
            assert dlg.selected_predictors() == ("p_high_ks",)
            dlg._spin_min_gini.setValue(0.40)
            assert dlg.visible_predictors() == ("p_high_ks",)

            # Verify Spanish KPI caption too
            set_language("es")
            dlg.retranslate_ui()
            assert dlg._lbl_kpi_gini_cap.text() == "Mejor KS:"
        finally:
            dlg.close()
    finally:
        set_language(prev_lang)


def test_dec80_pass2b_unified_crt_display_and_clearer_tab_close_labels(
    qapp: QApplication,
) -> None:
    """DEC-80 Pass 2B: Consistent C&RT display everywhere (internal ID 'CRT' untouched),
    clearer EN/ES tab-close labels, and zero English 'Training' leak in ES lock tooltips.
    """
    from treegov.gui.advanced_options_dialog import format_engine_display_name
    from treegov.gui.champion_challenger_dialog import ChampionChallengerDialog
    from treegov.gui.governance_step import GovernanceStep
    from treegov.gui.summary_panel import (
        SummaryPanelV2,
        format_summary_markdown,
    )
    from treegov.gui.view_models import (
        GovernanceStamp,
        ProjectTreeSummaryDTO,
        SummaryDTO,
    )

    prev_lang = get_language()
    try:
        assert format_engine_display_name("CRT") == "C&RT"
        assert format_engine_display_name("CRT", escape_mnemonic=True) == "C&&RT"
        assert format_engine_display_name("CHAID_EXHAUSTIVE") == "Exhaustive CHAID"

        # 1. GovernanceStep Summary Card
        gov = GovernanceStep(theme="light")
        gov.set_engine_context("CRT", False)
        gov.update_summary({"engine": "CRT", "target": "bad", "predictors": ["x"]})
        assert gov._sum_vals["engine"].text() == "C&RT"
        gov.close()

        # 2. ChampionChallengerDialog combo labels
        tree_dto = ProjectTreeSummaryDTO(
            tree_id="t1",
            name="Model 1",
            engine="CRT",
            flow_state="TRAINED",
            governance_mode="BANKING",
            params_fingerprint="fp1",
            n_nodes=5,
            n_leaves=3,
            max_depth=2,
            is_dirty=False,
            is_stale_eval=False,
            manual_overrides_count=0,
        )
        cc = ChampionChallengerDialog(None, tree_summaries=(tree_dto,), theme="light")
        assert "(C&RT)" in cc._champ_combo.itemText(0)
        cc.close()

        # 3. Interactive editing dialogs (SelectPredictor, SelectSurrogate, DefineSplit)
        snap = _sample_candidates_snapshot("CRT")
        sp_dlg = SelectPredictorDialog(snap, "RESEARCH")
        assert "C&RT" in sp_dlg._lbl_header.text()
        sp_dlg.close()

        ss_dlg = SelectSurrogateDialog(snap, "RESEARCH")
        assert "C&RT" in ss_dlg._lbl_header.text()
        ss_dlg.close()

        ok_prev = lambda _p, _s: SplitPreviewDTO(
            valid=True, violations=(), child_ns=(50, 50), child_weights=(50.0, 50.0)
        )
        ds_dlg = DefineSplitDialog(snap, ok_prev, "RESEARCH", initial_predictor="income")
        assert "C&RT" in ds_dlg._lbl_arity.text()
        ds_dlg.close()

        # 4. SummaryPanelV2 plain text, HTML, and Markdown
        stamp = GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            params_fingerprint="fp_crt",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )
        sum_dto = SummaryDTO(
            tree_id="t1",
            tree_name="Tree CRT",
            stamp=stamp,
            dataset_info=(("target", "bad"),),
            model_params=(("method", "CRT"),),
            validation_info=(("scheme", "holdout"),),
            governance_audit=(),
            prudential_disclaimer=None,
        )
        sp_v2 = SummaryPanelV2(theme="light")
        sp_v2.set_summary(sum_dto)
        assert "C&RT" in sp_v2.report_text()
        assert "C&amp;RT" in sp_v2.report_html()
        assert "| method | C&RT |" in format_summary_markdown(sum_dto)
        sp_v2.close()

        # 5. Clearer EN/ES tab-close labels & zero 'Training' leak in ES lock tooltips
        set_language("es")
        assert tr("menu_window_close_active") == "Cerrar esta pestaña"
        assert tr("menu_window_close_others") == "Cerrar todas menos esta"
        assert tr("menu_window_close_univariate") == "Cerrar solo árboles univariados [U]"
        assert tr("menu_window_close_all") == "Cerrar todos los árboles del proyecto"
        assert "Training" not in tr("ctx_edit_locked_tip")
        assert "Entrenamiento" in tr("ctx_edit_locked_tip")
        assert "Training" not in tr("ctx_prune_locked_tip")
        assert "Entrenamiento" in tr("ctx_prune_locked_tip")

        set_language("en")
        assert tr("menu_window_close_active") == "Close This Tab"
        assert tr("menu_window_close_others") == "Close All Except This"
        assert tr("menu_window_close_univariate") == "Close Only Univariate Trees [U]"
        assert tr("menu_window_close_all") == "Close All Project Trees"
    finally:
        set_language(prev_lang)


def test_dec80_polish_proposal2_brand_mark_and_es_cc_hint(qapp: QApplication) -> None:
    """DEC-80 polish: treegov_mark.svg matches Proposal 2 transparent 6-node mark
    and Spanish mrm2_cc_empty_hint has zero residual English words.
    """
    import xml.etree.ElementTree as ET

    from treegov.gui.icons import (
        BRAND_DIR,
        clear_icon_cache,
        load_brand_icon,
        load_brand_pixmap,
    )

    mark_path = BRAND_DIR / "treegov_mark.svg"
    raw = mark_path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw
    svg_text = raw.decode("utf-8")
    assert not HEX_RE.findall(svg_text)
    assert "currentColor" in svg_text
    assert "$STATUS_OK" in svg_text
    assert "$STATUS_WARN" in svg_text

    root = ET.fromstring(svg_text)
    assert root.attrib.get("viewBox") == "0 0 64 64"
    ns = {"svg": "http://www.w3.org/2000/svg"}
    rects = root.findall(".//svg:rect", ns)
    circles = root.findall(".//svg:circle", ns)
    assert len(rects) == 7
    assert all(r.attrib.get("fill") == "none" for r in rects)
    assert len(circles) == 4

    clear_icon_cache()
    for theme in ("light", "dark"):
        assert not load_brand_icon(theme=theme).isNull()
        pm = load_brand_pixmap("mark", size=64, theme=theme)
        assert not pm.isNull()
    img_l = load_brand_pixmap("mark", size=32, theme="light", dpr=1.0).toImage()
    img_d = load_brand_pixmap("mark", size=32, theme="dark", dpr=1.0).toImage()
    assert any(
        img_l.pixelColor(x, y) != img_d.pixelColor(x, y)
        for x in range(img_l.width())
        for y in range(img_l.height())
    )

    prev_lang = get_language()
    try:
        set_language("es")
        hint_es = tr("mrm2_cc_empty_hint")
        assert hint_es == (
            "Configure Campeón, Retador y el conjunto de evaluación arriba y haga clic en "
            "Ejecutar para calcular las métricas comparativas."
        )
        assert "Champion" not in hint_es and "Challenger" not in hint_es
    finally:
        set_language(prev_lang)


def test_dec80_polish_node_tooltip_localization_and_sample_sync(
    qapp: QApplication,
) -> None:
    """DEC-80 polish: NodeItem hover tooltip localizes cleanly in EN/ES and displays
    active Testing/OOT n and rate without conflicting with Training Total.
    """
    from treegov.gui.node_item import NodeItem, node_tooltip_text

    node_test = NodeViewDTO(
        node_id=0,
        parent_id=None,
        depth=0,
        child_ids=(1, 2),
        is_leaf=False,
        n=4172,
        pct_total=1.0,
        n_events=(832, 3340),
        w_events=(832.0, 3340.0),
        event_rates=(832 / 4172, 3340 / 4172),
        class_labels=("Bad", "Good"),
        target_class_index=0,
        predicted_class="Good",
        gini_impurity=0.319,
        split_feature="DEBTINC",
        split_stat_label="dI=0.05",
        edge_label_from_parent=None,
        leaf_reason=None,
        sample_n=1788,
        sample_event_rate=357 / 1788,
        is_pruned_override=False,
        sample_class_counts=(357, 1431),
        sample_class_rates=(357 / 1788, 1431 / 1788),
        sample_pct_pop=100.0,
    )

    prev_lang = get_language()
    try:
        set_language("es")
        tip_es_test = NodeItem(
            node_test, governance_mode="BANKING", active_sample="Testing"
        ).toolTip()
        assert "Nodo 0 (Profundidad 0)" in tip_es_test
        assert f"Muestra: {tr('sample_lock_testing')}" in tip_es_test
        assert "Total: 1,788 (100.00%)" in tip_es_test
        assert "4,172" not in tip_es_test
        assert f"PD: {(357 / 1788) * 100.0:.2f}%" in tip_es_test
        assert "Predicho: Good" in tip_es_test
        assert "Impureza (I_G): 0.319" in tip_es_test
        assert "División: DEBTINC" in tip_es_test

        tip_es_oot = node_tooltip_text(node_test, "RESEARCH", "OOT")
        assert f"Muestra: {tr('sample_lock_oot')}" in tip_es_oot
        assert "Probabilidad:" in tip_es_oot

        set_language("en")
        item_en = NodeItem(
            node_test, governance_mode="BANKING", active_sample="Training"
        )
        tip_en = item_en.toolTip()
        assert "Node 0 (Depth 0)" in tip_en
        assert "Sample: Training" in tip_en
        assert "Total: 4,172 (100.00%)" in tip_en
        assert "Predicted: Good" in tip_en
        assert "Impurity (I_G): 0.319" in tip_en
        assert "Split: DEBTINC" in tip_en
        assert item_en.total_row_text() == "Total (100.00) 4,172"
        assert item_en.footer_text() == "Impurity (I_G): 0.319"
    finally:
        set_language(prev_lang)


# =========================================================================
# DEC-81 Pass 1 — Help Suite, Institutional Population Filter & Localized OK
# =========================================================================


def test_dec81_pass1_help_dialogs_en_es_and_references(qapp: QApplication) -> None:
    """DEC-81 Pass 1: All 3 Help dialogs render cleanly in EN & ES with 26 academic
    references + 4 regulatory frameworks and clickable external links.
    """
    from PySide6.QtWidgets import QLineEdit, QTableWidget, QTextBrowser

    from treegov.gui.help_dialogs import (
        ACADEMIC_REFERENCES,
        REGULATORY_REFERENCES,
        AcademicReferencesDialog,
        GovernanceGuideDialog,
        KeyboardShortcutsDialog,
    )

    assert len(ACADEMIC_REFERENCES) >= 26
    assert len(REGULATORY_REFERENCES) == 4
    assert all(ref.url.startswith("https://") for ref in ACADEMIC_REFERENCES)
    assert all(reg.url.startswith("https://") for reg in REGULATORY_REFERENCES)

    prev_lang = get_language()
    try:
        for lang in ("en", "es"):
            set_language(lang)

            sc = KeyboardShortcutsDialog(theme="light")
            try:
                assert sc.objectName() == "keyboardShortcutsDialog"
                tbl = sc.findChild(QTableWidget, "tblKeyboardShortcuts")
                assert tbl is not None and tbl.rowCount() >= 25
                assert len(sc.shortcut_rows()) >= 20
            finally:
                sc.close()

            gg = GovernanceGuideDialog(theme="dark")
            try:
                assert gg.objectName() == "governanceGuideDialog"
                tbl = gg.findChild(QTableWidget, "tblGovernanceGuide")
                assert tbl is not None and tbl.rowCount() == 6 and tbl.columnCount() == 3
                all_cells = " ".join(
                    tbl.item(r, c).text()
                    for r in range(tbl.rowCount())
                    for c in range(tbl.columnCount())
                    if tbl.item(r, c) is not None
                )
                assert "0.0005" in all_cells
                assert "SHA-256" in all_cells
                assert "SplitConfig" in all_cells
            finally:
                gg.close()

            ar = AcademicReferencesDialog(theme="light")
            try:
                assert ar.objectName() == "academicReferencesDialog"
                assert ar.academic_count == 26
                assert ar.regulatory_count == 4
                assert ar.visible_count == 30
                browser = ar.findChild(QTextBrowser, "academicReferencesBrowser")
                assert browser is not None and browser.openExternalLinks() is True
                html_out = browser.toHtml()
                assert "https://doi.org/" in html_out
                for reg_name in ("SR 11-7", "BCBS CRE 32.4", "EBA/GL/2017/16", "IFRS 9"):
                    assert reg_name in html_out
                edt = ar.findChild(QLineEdit, "edtReferenceFilter")
                assert edt is not None
                edt.setText("Kass 1980")
                assert ar.visible_count == 1
                edt.clear()
                assert ar.visible_count == 30
            finally:
                ar.close()
    finally:
        set_language(prev_lang)


def test_dec81_pass1_population_filter_naming_and_localized_accept_button(
    qapp: QApplication,
) -> None:
    """DEC-81 Pass 1: Institutional Population Filter naming in EN/ES and localized
    QMessageBox Accept/OK button helper.
    """
    from PySide6.QtWidgets import QMessageBox

    from treegov.gui.help_dialogs import localize_message_box

    prev_lang = get_language()
    try:
        set_language("es")
        assert tr("wizard_population_ok_title") == "Filtro de población"
        assert tr("wiz2_pop_dlg_title") == "Filtro de población — Categorías incluidas"
        assert tr("wiz2_s1_btn_configure_pop_ok_fmt").format(sel=2, total=4) == (
            "Categorías incluidas (2/4)"
        )
        assert tr("btn_accept") == "Aceptar"
        box_es = QMessageBox(
            QMessageBox.Icon.Information, "Aviso", "Sin división", QMessageBox.StandardButton.Ok
        )
        localize_message_box(box_es)
        ok_es = box_es.button(QMessageBox.StandardButton.Ok)
        assert ok_es is not None and ok_es.text() == "Aceptar"
        box_es.close()

        set_language("en")
        assert tr("wizard_population_ok_title") == "Population Filter"
        assert tr("wiz2_pop_dlg_title") == "Population Filter — Included Categories"
        assert tr("wiz2_s1_btn_configure_pop_ok_fmt").format(sel=2, total=4) == (
            "Included Categories (2/4)"
        )
        assert tr("btn_accept") == "OK"
        box_en = QMessageBox(
            QMessageBox.Icon.Information, "Notice", "No split", QMessageBox.StandardButton.Ok
        )
        localize_message_box(box_en)
        ok_en = box_en.button(QMessageBox.StandardButton.Ok)
        assert ok_en is not None and ok_en.text() == "OK"
        box_en.close()
    finally:
        set_language(prev_lang)


def test_dec81_pass2_define_split_live_mrm_hint_and_shell_gains_bidirectional_sync(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-81 Pass 2: DefineSplitDialog displays live MRM counter cue (0/10 -> valid)
    beside Apply, and WorkbenchShell synchronizes Gains/Charts <-> TreeMap/Canvas/HUD.
    """
    from PySide6.QtWidgets import QDialogButtonBox, QLabel

    prev_lang = get_language()
    try:
        # 1. DefineSplitDialog live MRM justification counter cue in ES & EN.
        set_language("es")
        ok_prev = lambda _p, _s: SplitPreviewDTO(
            valid=True, violations=(), child_ns=(50, 50), child_weights=(50.0, 50.0)
        )
        dlg = DefineSplitDialog(
            _sample_candidates_snapshot("CHAID"), ok_prev, "BANKING", initial_predictor="region"
        )
        try:
            hint = dlg.findChild(QLabel, "lblDefineSplitMrmHint")
            ok_btn = dlg._buttons.button(QDialogButtonBox.StandardButton.Ok)
            assert hint is not None and ok_btn is not None
            assert ok_btn.isEnabled() is False
            # Pass 3: no duplicate MRM counter text when only justification length is pending;
            # single live counter lives in MrmJustificationStrip and tooltip explains Apply lock.
            assert hint.isHidden() is True
            assert "10" in ok_btn.toolTip()

            dlg.strip.set_reason("12345")
            assert ok_btn.isEnabled() is False
            assert hint.isHidden() is True
            assert "5/10" in ok_btn.toolTip()

            dlg.strip.set_reason("Justificación válida de política")
            assert ok_btn.isEnabled() is True
            assert hint.isHidden() is True
            assert ok_btn.toolTip() == ""

            set_language("en")
            dlg.retranslate_ui()
            assert ok_btn.isEnabled() is True and hint.isHidden() is True
        finally:
            dlg.close()

        # RESEARCH mode hides the mandatory MRM warning cue.
        dlg_res = DefineSplitDialog(
            _sample_candidates_snapshot("CHAID"), ok_prev, "RESEARCH", initial_predictor="region"
        )
        try:
            hint_r = dlg_res.findChild(QLabel, "lblDefineSplitMrmHint")
            assert hint_r is not None and hint_r.isHidden() is True
        finally:
            dlg_res.close()

        # 2. Full WorkbenchShell round-trip: TreeMap <-> TreeCanvas <-> HUD <-> Gains/Charts.
        coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
        shell = WorkbenchShell(coord, theme="light")
        try:
            from treegov.gui._shell_wiring import refresh_all_panels

            refresh_all_panels(shell, tid)
            snap = coord.get_tree_snapshot(tid)
            leaves = [nd.node_id for nd in snap.nodes if nd.is_leaf]
            assert len(leaves) >= 2
            leaf_a, leaf_b = leaves[0], leaves[1]

            # Direction A: TreeMap -> TreeCanvas + HUD + Gains Table + GainsCharts
            shell.tree_map.node_clicked.emit(leaf_a)
            qapp.processEvents()
            assert shell.workspace.tree_canvas.selection.selected_ids() == (leaf_a,)
            assert shell.workspace.gains_risks_panel._highlighted_node_id == leaf_a
            assert shell.workspace.gains_risks_panel.gains_charts.active_index() >= 0

            # Direction B: GainsRisksPanelV2 -> TreeCanvas + TreeMap + HUD
            shell.workspace.gains_risks_panel.node_selected.emit(leaf_b)
            qapp.processEvents()
            assert shell.workspace.tree_canvas.selection.selected_ids() == (leaf_b,)
            assert shell.tree_map._selected_ids == {leaf_b}
            assert shell.properties_hud._node is not None
            assert shell.properties_hud._node.node_id == leaf_b
        finally:
            shell.close()
    finally:
        set_language(prev_lang)


def test_dec81_pass3_brand_assets_and_round5_ux_closure(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-81 Pass 3: Verify official transparent brand PNGs, synced 7-hollow-node
    mark, QMessageBox spacing, spinbox chevron SVGs, localized QDialogButtonBox,
    algorithmCatalogTree QSS, Gains sub-tab metrics & per-chart copy/context menu,
    skewed ordinal initial cut, inline Univariate validation params, and Explorer
    project rename / Save As wiring.
    """
    import xml.etree.ElementTree as ET
    from PySide6.QtGui import QFont, QFontMetrics, QImage
    from PySide6.QtWidgets import (
        QDialogButtonBox,
        QLabel,
        QLineEdit,
        QMessageBox,
        QSpinBox,
    )

    from treegov.gui._define_split_editors import OrdinalSplitEditor
    from treegov.gui._shell_wiring import open_rename_project_dialog, refresh_all_panels
    from treegov.gui.advanced_options_dialog import AdvancedOptionsDialog
    from treegov.gui.data_variables_step import PopulationValuesDialog
    from treegov.gui.define_split_dialog import DefineSplitDialog
    from treegov.gui.define_variable_dialog import DefineVariableDialog
    from treegov.gui.gains_risks_panel import GainsRisksPanelV2
    from treegov.gui.help_dialogs import localize_button_box
    from treegov.gui.icons import (
        BRAND_DIR,
        clear_icon_cache,
        load_brand_lockup_pixmap,
        load_brand_pixmap,
    )
    from treegov.gui.intervals_dialog import IntervalsDialog
    from treegov.gui.node_context_menu import PruneBranchReasonDialog
    from treegov.gui.terminal_rule_dialog import TerminalRuleSelectionDialog
    from treegov.gui.theme import apply_theme, render_stylesheet
    from treegov.gui.univariate_dialog import UnivariateDialog
    from treegov.gui.view_models import (
        NodeCandidateDTO,
        NodeViewDTO,
        SplitPreviewDTO,
        VariableProfileDTO,
    )

    repo_root = REPO_ROOT
    docs_assets = repo_root / "docs" / "assets"

    # 0. Official transparent lockup PNGs (corners alpha == 0) + banners intact + tmp deleted.
    assert (docs_assets / "treegov_banner_light.jpg").is_file()
    assert (docs_assets / "treegov_banner_dark.jpg").is_file()
    assert not (docs_assets / "_tmp_lockup_pair.jpg").exists()
    assert not (docs_assets / "_tmp_mark_pair.jpg").exists()

    for base_dir in (BRAND_DIR, docs_assets):
        for fname in ("treegov_logo.png", "treegov_logo_dark.png"):
            p = base_dir / fname
            assert p.is_file(), f"Missing {p}"
            img = QImage(str(p))
            assert not img.isNull() and img.hasAlphaChannel()
            assert 1000 <= img.width() <= 1250
            for cx, cy in (
                (0, 0),
                (img.width() - 1, 0),
                (0, img.height() - 1),
                (img.width() - 1, img.height() - 1),
            ):
                assert img.pixelColor(cx, cy).alpha() == 0, f"Non-transparent corner in {p}"

    clear_icon_cache()
    pm_l = load_brand_pixmap("lockup", size=320, theme="light", dpr=2.0)
    pm_d = load_brand_pixmap("lockup", size=320, theme="dark", dpr=2.0)
    assert not pm_l.isNull() and not pm_d.isNull()
    assert pm_l.deviceIndependentSize().width() == pytest.approx(320.0)
    assert load_brand_lockup_pixmap("dark", width=280).deviceIndependentSize().width() == pytest.approx(280.0)

    # Synced 7-hollow-node treegov_mark.svg with forked root silhouette & zero hex.
    mark_raw = (BRAND_DIR / "treegov_mark.svg").read_bytes()
    assert not mark_raw.startswith(b"\xef\xbb\xbf") and b"\r\n" not in mark_raw
    mark_txt = mark_raw.decode("utf-8")
    assert not HEX_RE.findall(mark_txt)
    root_el = ET.fromstring(mark_txt)
    ns = {"svg": "http://www.w3.org/2000/svg"}
    rects = root_el.findall(".//svg:rect", ns)
    assert len(rects) == 7 and all(r.attrib.get("fill") == "none" for r in rects)
    assert len(root_el.findall(".//svg:circle", ns)) == 4

    # 1 & 2 & 4 & 6. QSS tokens (spinbox arrows, QMessageBox icon, algorithmCatalogTree, toolbars).
    for svg_name in (
        "spin_up_light.svg",
        "spin_down_light.svg",
        "spin_up_dark.svg",
        "spin_down_dark.svg",
    ):
        assert (BRAND_DIR / svg_name).is_file()
    for theme in ("light", "dark"):
        qss = render_stylesheet(theme, use_cache=False)
        assert f"spin_up_{theme}.svg" in qss
        assert f"spin_down_{theme}.svg" in qss
        assert "QMessageBox QLabel#qt_msgbox_label" in qss
        assert "QMessageBox QLabel#qt_msgboxex_icon_label" in qss
        assert "show-decoration-selected: 1;" in qss
        assert "QTreeWidget#algorithmCatalogTree::branch:selected" in qss

    # QMessageBox icon-to-text gap verification (no 280px canyon, icon not clipped).
    apply_theme("light", qapp)
    box = QMessageBox(
        QMessageBox.Icon.Information,
        "Aviso",
        "Mensaje corto de prueba.",
        QMessageBox.StandardButton.Ok,
    )
    box.show()
    qapp.processEvents()
    try:
        icon_lbl = box.findChild(QLabel, "qt_msgboxex_icon_label")
        text_lbl = box.findChild(QLabel, "qt_msgbox_label")
        assert icon_lbl is not None and text_lbl is not None
        assert 24 <= icon_lbl.width() <= 68
        assert (text_lbl.x() - (icon_lbl.x() + icon_lbl.width())) <= 40
    finally:
        box.close()

    prev_lang = get_language()
    try:
        # 3. Localized QDialogButtonBox across frontend dialogs in ES (zero "OK"/"Cancel").
        set_language("es")
        bb = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Close
            | QDialogButtonBox.StandardButton.Reset
        )
        localize_button_box(bb)
        assert bb.button(QDialogButtonBox.StandardButton.Ok).text() == "Aceptar"
        assert bb.button(QDialogButtonBox.StandardButton.Cancel).text() == "Cancelar"
        assert bb.button(QDialogButtonBox.StandardButton.Close).text() == "Cerrar"
        assert bb.button(QDialogButtonBox.StandardButton.Reset).text() == "Restablecer"

        prof = VariableProfileDTO(
            name="x1",
            role="predictor",
            inferred_type="CONTINUOUS",
            current_level="CONTINUOUS",
            n_total=100,
            n_valid=100,
            n_missing=0,
            n_unique=20,
            is_integer=False,
            min_val=0.0,
            max_val=10.0,
        )
        coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
        snap_nodes = coord.get_tree_snapshot(tid).nodes
        dialogs = [
            AdvancedOptionsDialog("CHAID"),
            PopulationValuesDialog("pop", (("A", 10), ("B", 20)), ("A",)),
            DefineVariableDialog((prof,)),
            IntervalsDialog("x1", min_val=0.0, max_val=10.0),
            PruneBranchReasonDialog(1, "BANKING"),
            TerminalRuleSelectionDialog(snap_nodes),
        ]
        for d in dialogs:
            try:
                ok_b = d._buttons.button(QDialogButtonBox.StandardButton.Ok)
                cn_b = d._buttons.button(QDialogButtonBox.StandardButton.Cancel)
                assert ok_b is not None and ok_b.text() == "Aceptar"
                assert cn_b is not None and cn_b.text() == "Cancelar"
            finally:
                d.close()

        # 5 & 8. GainsRisksPanelV2 sub-tabs bold width + per-chart copy dropdown & context menu.
        shell = WorkbenchShell(coord, theme="light")
        try:
            refresh_all_panels(shell, tid)
            panel: GainsRisksPanelV2 = shell.workspace.gains_risks_panel
            bold_f = QFont(panel.font())
            bold_f.setWeight(QFont.Weight.Bold)
            fm = QFontMetrics(bold_f)
            for btn in panel._sub_buttons:
                assert btn.minimumWidth() >= fm.horizontalAdvance(btn.text().replace("&&", "&")) + 32

            panel.select_subview("charts")
            menu = panel._btn_copy_charts.menu()
            assert menu is not None
            actions = [a for a in menu.actions() if not a.isSeparator()]
            assert len(actions) == 6
            assert panel.gains_charts.copy_chart_image("ks") is True
            assert not qapp.clipboard().pixmap().isNull()
            ctx_menu = panel.gains_charts.build_chart_context_menu("lift")
            assert len(ctx_menu.actions()) == 2
            assert "Copiar este gráfico" in ctx_menu.actions()[0].text()

            # 7. OrdinalSplitEditor balanced 50% cumulative initial cut for skewed ordinals.
            skewed = NodeCandidateDTO(
                rank=1,
                predictor="DELINQ",
                predictor_type="ORDINAL",
                eligible=True,
                is_current=False,
                statistic=None,
                statistic_name=None,
                p_value_adjusted=None,
                impurity_gain=None,
                n_branches=2,
                child_ns=(4800, 1200),
                split_preview="",
                skip_reason=None,
                observed_kind="ORDINAL",
                observed_min=None,
                observed_max=None,
                observed_deciles=(),
                observed_categories=(
                    ("0.0", 4800),
                    ("1.0", 600),
                    ("2.0", 300),
                    ("3.0", 150),
                    ("4.0", 150),
                ),
            )
            ord_ed = OrdinalSplitEditor(is_binary=True)
            ord_ed.load(skewed)
            assert ord_ed.groups() == [["0.0"], ["1.0", "2.0", "3.0", "4.0"]]
            ord_ed.close()

            # DefineSplitDialog inline hint shown ONLY on split-structure errors.
            bad_prev = lambda _p, _s: SplitPreviewDTO(
                valid=False, violations=("empty branch",), child_ns=(100, 0), child_weights=(100.0, 0.0)
            )
            ds_dlg = DefineSplitDialog(
                _sample_candidates_snapshot("CHAID"), bad_prev, "BANKING", initial_predictor="region"
            )
            try:
                ds_dlg.strip.set_reason("Justificación regulatoria suficiente")
                hint_bad = ds_dlg.findChild(QLabel, "lblDefineSplitMrmHint")
                assert hint_bad is not None and hint_bad.isHidden() is False
            finally:
                ds_dlg.close()

            # 9. UnivariateDialogV2 inline Holdout % (50..90) and CV Folds (3..10).
            uni = UnivariateDialog(coord, tree_id=tid, theme="light")
            try:
                sp_train = uni.findChild(QSpinBox, "spinUniTrainPct")
                sp_folds = uni.findChild(QSpinBox, "spinUniCvFolds")
                assert sp_train is not None and sp_folds is not None
                assert sp_train.minimum() == 50 and sp_train.maximum() == 90
                assert sp_folds.minimum() == 3 and sp_folds.maximum() == 10
                assert uni._combo_validation.currentData() == "holdout"
                assert sp_train.isHidden() is False and sp_folds.isHidden() is True
                sp_train.setValue(80)
                assert "80% / 20%" in uni._combo_validation.currentText()
                assert uni.current_study_config()["train_frac"] == pytest.approx(0.80)

                uni._combo_validation.setCurrentIndex(uni._combo_validation.findData("cv"))
                assert sp_train.isHidden() is True and sp_folds.isHidden() is False
                sp_folds.setValue(7)
                assert "7-fold" in uni._combo_validation.currentText()
                assert uni.current_study_config()["cv_k"] == 7
            finally:
                uni.close()

            # 10. ProjectExplorerWidget root context menu + rename project + HUD dataset intact.
            root_idx = shell.project_explorer.item_model.index(0, 0)
            p_menu = shell.project_explorer.build_context_menu(root_idx)
            p_texts = [a.text() for a in p_menu.actions() if not a.isSeparator()]
            assert "Renombrar proyecto" in p_texts
            assert "Guardar proyecto como" in p_texts

            ren_dlg = open_rename_project_dialog(shell, modal=False)
            assert ren_dlg is not None
            try:
                edt = ren_dlg.findChild(QLineEdit, "edtProjectName")
                assert edt is not None
                btns = ren_dlg.findChild(QDialogButtonBox)
                assert btns is not None
                assert btns.button(QDialogButtonBox.StandardButton.Ok).text() == "Aceptar"
                assert btns.button(QDialogButtonBox.StandardButton.Cancel).text() == "Cancelar"
                edt.setText("   ")
                assert btns.button(QDialogButtonBox.StandardButton.Ok).isEnabled() is False
                edt.setText("x" * 121)
                assert btns.button(QDialogButtonBox.StandardButton.Ok).isEnabled() is False
                edt.setText("HMEQ_Banking_2026")
                assert btns.button(QDialogButtonBox.StandardButton.Ok).isEnabled() is True
            finally:
                ren_dlg.close()

            coord.set_project_display_name("HMEQ_Banking_2026")
            shell._sync_from_coordinator()
            assert "HMEQ_Banking_2026" in shell.project_explorer.item_model.item(0, 0).text()
            assert coord.suggested_project_filename() == "HMEQ_Banking_2026.tgproj"
            assert shell._logical_dataset_name() is not None
            assert shell.properties_hud._dataset_name == shell._logical_dataset_name()
        finally:
            shell.close()
    finally:
        set_language(prev_lang)


def test_dec81_pass4_final_gui_polish_all_6_items(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-81 Pass 4: Offscreen verification of all 6 Round-6 GUI polish items."""
    from PySide6.QtWidgets import (
        QComboBox,
        QDialog,
        QLabel,
        QTabWidget,
        QToolButton,
    )

    from treegov.gui.gains_charts import GainsCharts
    from treegov.gui.predictors_step import PredictorsStep
    from treegov.gui.theme import apply_palette, apply_theme
    from treegov.gui.univariate_dialog import UnivariateDialog
    from treegov.gui.validation_step import ValidationStep
    from treegov.gui.workbench_shell import ConfirmDestructiveDialog

    prev_lang = get_language()
    try:
        # 1. #projectToolbar & #treeCanvasToolbar vertical symmetry (abs(top_gap - bot_gap) <= 1px)
        apply_theme("light", qapp)
        apply_palette("light", qapp)
        shell = WorkbenchShell(theme="light")
        try:
            shell._menus.set_governance_pill_visible(True)
            shell.workspace.analysis_subtabs.widget(0).setCurrentIndex(1)
            shell.show()
            qapp.processEvents()
            for tb in (shell._menus.toolbar, shell._menus.tree_toolbar):
                tb_h = tb.rect().height()
                assert tb_h <= 28
                checked_any = False
                for child in tb.children():
                    if isinstance(child, (QToolButton, QComboBox, QLabel)) and not child.isHidden():
                        g = child.geometry()
                        top_gap = g.y()
                        bot_gap = tb_h - (g.y() + g.height())
                        assert abs(top_gap - bot_gap) <= 1, (
                            f"{tb.objectName()} child {type(child).__name__}({child.objectName()!r}) "
                            f"top_gap={top_gap}, bot_gap={bot_gap}"
                        )
                        checked_any = True
                assert checked_any is True
        finally:
            shell.close()

        # 2. Wizard Step 3: Intervalos label (no ellipsis), active on BOTH lists, [Intervalos] marker, raw UserRole
        set_language("es")
        step3 = PredictorsStep(theme="light")
        try:
            step3.set_engine("CHAID")
            step3.sync_from_step2(
                columns=("bad", "MORTDUE", "REASON"),
                effective_types={"bad": "NOMINAL", "MORTDUE": "CONTINUOUS", "REASON": "NOMINAL"},
                column_profiles={"MORTDUE": {"n_unique": 50, "min_val": 100.0, "max_val": 900.0}},
                target="bad",
                target_level="NOMINAL",
                n_classes=2,
                weight_col=None,
                population_col=None,
            )
            assert step3._btn_intervals.text() == "Intervalos"
            assert "..." not in step3._btn_intervals.text()

            # Select continuous MORTDUE on LEFT list -> enabled
            step3._lst_available.setCurrentRow(0)
            step3._lst_available.item(0).setSelected(True)
            assert step3._btn_intervals.isEnabled() is True

            # Move MORTDUE to RIGHT list -> stays enabled and clears left selection
            step3._btn_add.click()
            assert step3.selected_predictors() == ["MORTDUE"]
            assert step3._lst_available.selectedItems() == []
            assert step3._btn_intervals.isEnabled() is True

            # Click nominal REASON on LEFT -> clears right selection & disables Intervals
            step3._lst_available.setCurrentRow(0)
            step3._lst_available.item(0).setSelected(True)
            assert step3._lst_selected.selectedItems() == []
            assert step3._btn_intervals.isEnabled() is False

            # Click MORTDUE on RIGHT -> clears left selection & re-enables Intervals
            step3._lst_selected.setCurrentRow(0)
            step3._lst_selected.item(0).setSelected(True)
            assert step3._lst_available.selectedItems() == []
            assert step3._btn_intervals.isEnabled() is True

            # Save custom intervals -> visual marker shown while raw column name returned
            class _FakeIntervalsDlg:
                def __init__(self, *args, **kwargs):
                    self._cuts = kwargs.get("initial_cutpoints")
                def exec(self) -> int:
                    return int(QDialog.DialogCode.Accepted)
                def cutpoints(self):
                    return [250.0, 500.0]

            with patch("treegov.gui.predictors_step.IntervalsDialog", _FakeIntervalsDlg):
                step3._btn_intervals.click()

            assert step3._lst_selected.item(0).text() == "MORTDUE · [Intervalos]"
            assert step3.selected_predictors() == ["MORTDUE"]
            assert step3.custom_intervals() == {"MORTDUE": [250.0, 500.0]}

            # Switch to EN -> label updates cleanly without ellipsis & badge translates
            set_language("en")
            step3.retranslate_ui()
            assert step3._btn_intervals.text() == "Intervals"
            assert step3._lst_selected.item(0).text() == "MORTDUE · [Intervals]"
            assert step3.selected_predictors() == ["MORTDUE"]

            # Reset custom intervals -> marker removed cleanly
            class _ResetIntervalsDlg(_FakeIntervalsDlg):
                def cutpoints(self):
                    return None

            with patch("treegov.gui.predictors_step.IntervalsDialog", _ResetIntervalsDlg):
                step3._btn_intervals.click()
            assert step3._lst_selected.item(0).text() == "MORTDUE"
            assert step3.custom_intervals() is None
        finally:
            step3.close()

        # 3. Wizard Step 4: Stratify-by explanatory hint visible without weight col, hidden when active
        set_language("es")
        step4 = ValidationStep(theme="light")
        try:
            hint = step4.findChild(QLabel, "lblStratifyHint")
            assert hint is not None
            step4.set_dataset_context(n_rows=200, minority_class_count=40, has_weight_col=False)
            assert step4._combo_stratify_by.isEnabled() is False
            assert hint.isHidden() is False
            assert "Paso 2" in hint.text()

            set_language("en")
            step4.retranslate_ui()
            assert "Step 2" in hint.text()

            step4.set_dataset_context(n_rows=200, minority_class_count=40, has_weight_col=True)
            assert step4._combo_stratify_by.isEnabled() is True
            assert hint.isHidden() is True
        finally:
            step4.close()

        # 4. GainsCharts Dark Mode luminous primary curve contrast (lightness >= 155 on dark canvas)
        apply_theme("dark", qapp)
        apply_palette("dark", qapp)
        charts = GainsCharts()
        try:
            charts.set_data(
                {
                    "n_total": 100,
                    "n_bad": 20,
                    "bad_rate_global": 0.20,
                    "rows": [
                        {"label": "L1", "n_cum": 25, "n_bad_cum": 12, "bad_rate": 0.48, "lift_cum": 2.4},
                        {"label": "L2", "n_cum": 60, "n_bad_cum": 17, "bad_rate": 0.14, "lift_cum": 1.42},
                        {"label": "L3", "n_cum": 100, "n_bad_cum": 20, "bad_rate": 0.075, "lift_cum": 1.0},
                    ],
                }
            )
            charts.resize(900, 560)
            charts.show()
            qapp.processEvents()
            for kind, view in charts._charts.items():
                _txt, _axis, grid_c, curve, base, sec_a, ref_a, _area_a = view._resolve_theme_colors()
                assert base.lightness() < 60, f"{kind} dark base lightness={base.lightness()}"
                assert grid_c.lightness() >= 140, f"{kind} dark grid lightness={grid_c.lightness()}"
                assert 42 <= grid_c.alpha() <= 50, f"{kind} dark grid alpha={grid_c.alpha()}"
                assert curve.lightness() >= 155, f"{kind} dark curve lightness={curve.lightness()}"
                assert sec_a >= 210 and ref_a >= 210
            pm = charts.grab_chart_pixmap("ks")
            assert not pm.isNull()
        finally:
            charts.close()

        # 5. UnivariateDialogV2: 2-tab #uniConfigTabs, 28px class-label rows, quiet #lblUniRunHint
        apply_theme("light", qapp)
        apply_palette("light", qapp)
        set_language("es")
        coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
        uni = UnivariateDialog(coord, tree_id=tid, theme="light")
        try:
            tabs = uni.findChild(QTabWidget, "uniConfigTabs")
            run_hint = uni.findChild(QLabel, "lblUniRunHint")
            assert tabs is not None and tabs.count() == 2
            assert tabs.tabText(0) == "Variables"
            assert tabs.tabText(1) == "Parámetros"
            assert uni.class_labels_table.verticalHeader().defaultSectionSize() == 28
            assert run_hint is not None and run_hint.isHidden() is False
            uni._combo_target.setCurrentIndex(uni._combo_target.findData("default"))
            assert run_hint.isHidden() is False
            assert "Parámetros" in run_hint.text()
            assert uni.select_engine("CHAID") is True
            assert run_hint.isHidden() is True
            assert uni._btn_refresh.isEnabled() is True
        finally:
            uni.close()

        # 6. QMessageBox ("Cerrar proyecto") renders full wrapped text without horizontal clipping
        dlg = ConfirmDestructiveDialog(
            tr("menu_file_close_project"), tr("dlg_close_project_body")
        )
        dlg.show()
        qapp.processEvents()
        try:
            text_lbl = dlg.findChild(QLabel, "qt_msgbox_label")
            assert text_lbl is not None
            if text_lbl.wordWrap():
                assert text_lbl.height() >= text_lbl.heightForWidth(text_lbl.width())
            else:
                assert text_lbl.sizeHint().width() <= text_lbl.width()
        finally:
            dlg.close()
    finally:
        set_language(prev_lang)


def test_dec81_pass5_chart_shading_dark_grid_and_univariate_inspector_tabs(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-81 Pass 5: Dark-mode grid contrast, per-kind statistical area shading,
    and clean 2-tab right inspector in UnivariateDialogV2.
    """
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QTabWidget

    from treegov.gui.gains_charts import GainsCharts
    from treegov.gui.theme import apply_palette, apply_theme
    from treegov.gui.univariate_dialog import UnivariateDialog

    sample_dto = {
        "n_total": 100,
        "n_bad": 20,
        "bad_rate_global": 0.20,
        "rows": [
            {"label": "L1", "n_cum": 25, "n_bad_cum": 12, "bad_rate": 0.48, "lift_cum": 2.4},
            {"label": "L2", "n_cum": 60, "n_bad_cum": 17, "bad_rate": 0.14, "lift_cum": 1.42},
            {"label": "L3", "n_cum": 100, "n_bad_cum": 20, "bad_rate": 0.075, "lift_cum": 1.0},
        ],
    }

    prev_lang = get_language()
    try:
        # 1A. GainsCharts Dark Mode: WindowText-derived subtle grid (lightness >= 140, alpha 42..50)
        apply_theme("dark", qapp)
        apply_palette("dark", qapp)
        charts = GainsCharts()
        try:
            charts.set_data(sample_dto)
            charts.resize(900, 560)
            charts.show()
            qapp.processEvents()
            for kind, view in charts._charts.items():
                txt_c, _axis_c, grid_c, _curve_c, base_c, _sec_a, _ref_a, _area_a = (
                    view._resolve_theme_colors()
                )
                assert base_c.lightness() < 128
                assert grid_c.lightness() >= 140
                assert (grid_c.red(), grid_c.green(), grid_c.blue()) == (
                    txt_c.red(),
                    txt_c.green(),
                    txt_c.blue(),
                )
                assert 42 <= grid_c.alpha() <= 50
                assert not charts.grab_chart_pixmap(kind).isNull()

            # 1B. Per-kind statistically accurate shading policy
            for kind, view in charts._charts.items():
                _w, _h, left, right, top, bottom = view._plot_bounds()
                y_max = view._compute_y_max()
                pts = view._curve_points_for_paint()
                mapped = [
                    view._map_xy(
                        x, y, left=left, right=right, top=top, bottom=bottom, y_max=y_max
                    )
                    for x, y in pts
                ]
                poly = view._build_area_polygon(
                    pts,
                    mapped,
                    left=left,
                    right=right,
                    top=top,
                    bottom=bottom,
                    y_max=y_max,
                )
                if kind == "cumulative":
                    assert poly is not None
                    # Strictly wedge between curve and random diagonal (never down to y=0 at x=1)
                    bottom_right = QPointF(right, bottom)
                    assert not any(
                        abs(poly.at(i).x() - bottom_right.x()) < 1e-6
                        and abs(poly.at(i).y() - bottom_right.y()) < 1e-6
                        for i in range(poly.count())
                    )
                    in_wedge = view._map_xy(
                        0.25, 0.45, left=left, right=right, top=top, bottom=bottom, y_max=y_max
                    )
                    below_diag = view._map_xy(
                        0.80, 0.20, left=left, right=right, top=top, bottom=bottom, y_max=y_max
                    )
                    assert poly.containsPoint(in_wedge, Qt.FillRule.OddEvenFill) is True
                    assert poly.containsPoint(below_diag, Qt.FillRule.OddEvenFill) is False
                elif kind == "roc":
                    assert poly is not None
                    # Full AUC area down to y = 0 (bottom axis)
                    below_diag = view._map_xy(
                        0.80, 0.20, left=left, right=right, top=top, bottom=bottom, y_max=y_max
                    )
                    assert poly.containsPoint(below_diag, Qt.FillRule.OddEvenFill) is True
                    assert any(
                        abs(poly.at(i).x() - right) < 1e-6 and abs(poly.at(i).y() - bottom) < 1e-6
                        for i in range(poly.count())
                    )
                else:
                    # ks, response, lift: NO area fill
                    assert poly is None, f"Unexpected area fill on {kind}"

            # Light Mode grid remains QPalette.Mid with alpha 55
            apply_theme("light", qapp)
            apply_palette("light", qapp)
            qapp.processEvents()
            _txt_l, axis_l, grid_l, _curve_l, base_l, _s, _r, _a = (
                charts._charts["cumulative"]._resolve_theme_colors()
            )
            assert base_l.lightness() >= 128
            assert (grid_l.red(), grid_l.green(), grid_l.blue()) == (
                axis_l.red(),
                axis_l.green(),
                axis_l.blue(),
            )
            assert grid_l.alpha() == 55
        finally:
            charts.close()

        # 2. UnivariateDialogV2: 2-tab #uniInspectorTabs (ES & EN) + intact widgets & retheme
        apply_theme("light", qapp)
        apply_palette("light", qapp)
        set_language("es")
        coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
        uni = UnivariateDialog(coord, tree_id=tid, theme="light")
        try:
            cfg_tabs = uni.findChild(QTabWidget, "uniConfigTabs")
            insp_tabs = uni.findChild(QTabWidget, "uniInspectorTabs")
            assert cfg_tabs is not None and cfg_tabs.count() == 2
            assert insp_tabs is not None and insp_tabs is uni.inspector_tabs
            assert insp_tabs.count() == 2
            assert insp_tabs.tabText(0) == "Tramos / Hojas"
            assert insp_tabs.tabText(1) == "Vista previa de regla"
            assert insp_tabs.currentIndex() == 0

            # Tab 0 holds _bins_table; Tab 1 holds _rule_preview & rule toolbar controls
            assert insp_tabs.widget(0).isAncestorOf(uni._bins_table) is True
            assert insp_tabs.widget(1).isAncestorOf(uni._rule_preview) is True
            assert insp_tabs.widget(1).isAncestorOf(uni._combo_rule_fmt) is True
            assert insp_tabs.widget(1).isAncestorOf(uni._btn_rule_clean) is True
            assert insp_tabs.widget(1).isAncestorOf(uni._btn_rule_mrm) is True
            assert insp_tabs.widget(1).isAncestorOf(uni._btn_copy_rule) is True

            # Live screening populates both tabs cleanly
            uni._combo_target.setCurrentIndex(uni._combo_target.findData("default"))
            assert uni.select_engine("CHAID") is True
            uni._btn_refresh.click()
            assert uni.wait_for_screening() is True
            assert uni.inspector_bins_table.rowCount() >= 1
            insp_tabs.setCurrentIndex(1)
            assert uni.inspector_rule_preview.toPlainText().strip() != ""

            # Retranslate EN & Retheme Dark keep inspector tabs and wiring intact
            set_language("en")
            uni.retranslate_ui()
            assert insp_tabs.tabText(0) == "Bins / Leaves"
            assert insp_tabs.tabText(1) == "Rule Preview"
            uni.retheme("dark")
            uni.retheme("light")
        finally:
            uni.close()
    finally:
        set_language(prev_lang)


# =========================================================================
# DEC-81 Pass 6: Retire Split Placeholder, Polish UnivariateExportDialog & Purge Brand Files
# =========================================================================


def test_dec81_pass6_retire_split_polish_univariate_export_and_purge_brand_files(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-81 Pass 6:
    1. act_window_split & #splitComparePane retired cleanly; ChampionChallengerDialog + 47 SVGs intact.
    2. UnivariateExportDialog >= 680x540 (default 740x620) with tightened EN/ES labels & zero clipping at 680px.
    3. Obsolete Proposal-B brand files purged while 4 official docs/assets files & 7-node mark remain intact.
    """
    from PySide6.QtCore import QSize
    from PySide6.QtWidgets import QFrame, QSplitter

    from treegov.gui.champion_challenger_dialog import ChampionChallengerDialog
    from treegov.gui.help_dialogs import KeyboardShortcutsDialog
    from treegov.gui.icons import ICONS_DIR
    from treegov.gui.univariate_export_dialog import UnivariateExportDialog
    from treegov.gui.view_models import GovernanceStamp

    prev_lang = get_language()
    try:
        # 1. Split placeholder retired; ChampionChallengerDialog & split-view.svg preserved.
        assert (ICONS_DIR / "split-view.svg").is_file()
        assert len(list(ICONS_DIR.glob("*.svg"))) == 47

        coord, tid = _trained_coordinator(tmp_path, engine="CRT", mode="BANKING", max_depth=2)
        shell = WorkbenchShell(coord, theme="light")
        try:
            assert "act_window_split" not in shell.action_registry
            assert shell.action_registry.audit() == []
            assert "act_champion_challenger" in shell.action_registry
            assert not hasattr(shell, "_split_enabled")
            assert not hasattr(shell, "_on_toggle_split_view")
            assert not hasattr(shell.workspace, "split_pane")
            assert not hasattr(shell.workspace, "refresh_split_pane")
            assert shell.findChild(QFrame, "splitComparePane") is None
            assert shell.findChild(QSplitter, "workspaceSplitter") is None
            assert shell.centralWidget().findChild(QFrame, "splitComparePane") is None

            proj_ids = {a.objectName() for a in shell._menus.toolbar.actions() if a.objectName()}
            assert "act_window_split" not in proj_ids
            win_ids = {a.objectName() for a in shell._menus._menu_window.actions() if a.objectName()}
            assert "act_window_split" not in win_ids

            sc = KeyboardShortcutsDialog(theme="light", parent=shell)
            try:
                assert all("Ctrl+\\" not in keys for _, _, keys in sc.shortcut_rows())
            finally:
                sc.close()

            cc_dlg = ChampionChallengerDialog(coord, theme="light", parent=shell)
            try:
                assert not cc_dlg.windowIcon().isNull()
            finally:
                cc_dlg.close()
        finally:
            shell.close()

        # 2. UnivariateExportDialog dimensions, EN/ES BANKING/RESEARCH wording, and zero clipping at 680px.
        expected_labels = {
            ("en", "BANKING"): (
                "Segment PD (prefix pd)",
                "Terminal Node ID (prefix node)",
                "Segment Label (prefix bin)",
                "PD Logit — ln(p / (1 - p)) (prefix logit_pd)",
            ),
            ("en", "RESEARCH"): (
                "Raw Leaf Probability (prefix pd)",
                "Terminal Node ID (prefix node)",
                "Segment Label (prefix bin)",
                "Logit — ln(p / (1 - p)) (prefix logit_pd)",
            ),
            ("es", "BANKING"): (
                "PD por segmento (prefijo pd)",
                "ID de nodo terminal (prefijo node)",
                "Etiqueta de tramo (prefijo bin)",
                "Logit de PD — ln(p / (1 - p)) (prefijo logit_pd)",
            ),
            ("es", "RESEARCH"): (
                "Probabilidad de hoja cruda (prefijo pd)",
                "ID de nodo terminal (prefijo node)",
                "Etiqueta de tramo (prefijo bin)",
                "Logit — ln(p / (1 - p)) (prefijo logit_pd)",
            ),
        }
        for (lang, mode), (exp_pd, exp_node, exp_bin, exp_logit) in expected_labels.items():
            set_language(lang)
            stamp = GovernanceStamp.from_summary_fields(
                governance_mode=mode,  # type: ignore[arg-type]
                params_fingerprint="fp-pass6",
                apply_jeffreys=mode == "BANKING",
                pd_floor=0.0005 if mode == "BANKING" else None,
            )
            dlg = UnivariateExportDialog(
                coord, predictors=("income", "age"), tree_id=tid, stamp=stamp, theme="light"
            )
            try:
                assert dlg.minimumSize() == QSize(680, 540)
                assert dlg.size() == QSize(740, 620)
                assert dlg._chk_pd.text() == exp_pd
                assert dlg._chk_node.text() == exp_node
                assert dlg._chk_bin.text() == exp_bin
                assert dlg._chk_logit_pd.text() == exp_logit

                # Resize to exact minimum 680x540 and verify balanced grid & zero clipping.
                cols_grid = dlg._grp_columns.layout()
                assert cols_grid.columnStretch(0) >= 1 and cols_grid.columnStretch(1) >= 1
                assert cols_grid.horizontalSpacing() >= 12
                dlg.resize(680, 540)
                dlg.show()
                qapp.processEvents()
                fm = dlg._chk_logit_pd.fontMetrics()
                is_real_proportional_font = fm.horizontalAdvance("i") < fm.horizontalAdvance("W")
                for chk in (dlg._chk_pd, dlg._chk_node, dlg._chk_bin, dlg._chk_logit_pd):
                    assert len(chk.text()) <= 52, f"Checkbox label too wide: {chk.text()!r}"
                    assert chk.width() >= 290, (
                        f"Insufficient checkbox width ({lang}/{mode}) at 680px: "
                        f"{chk.text()!r} width={chk.width()}"
                    )
                    if is_real_proportional_font:
                        assert chk.width() >= chk.sizeHint().width(), (
                            f"Clipped checkbox ({lang}/{mode}): {chk.text()!r} "
                            f"width={chk.width()} < sizeHint={chk.sizeHint().width()}"
                        )
            finally:
                dlg.close()

        # 3. Obsolete Proposal-B brand files purged; 4 official docs/assets files intact.
        assert not (REPO_ROOT / "scripts" / "generate_brand_assets.py").exists()
        assert not (FRONTEND_DIR / "resources" / "brand" / "treegov_lockup_light.svg").exists()
        assert not (FRONTEND_DIR / "resources" / "brand" / "treegov_lockup_dark.svg").exists()
        docs_assets = REPO_ROOT / "docs" / "assets"
        for asset in (
            "treegov_banner_light.jpg",
            "treegov_banner_dark.jpg",
            "treegov_logo.png",
            "treegov_logo_dark.png",
        ):
            assert (docs_assets / asset).is_file(), f"Missing official asset: {asset}"
    finally:
        set_language(prev_lang)


def test_dec82_gui_act_export_model_json_and_xml_wiring(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-82 Finding #1: File > Export > Model writes real TreeGovModel XML and full JSON."""
    import json
    import xml.etree.ElementTree as ET

    from treegov.gui._shell_wiring import export_destination

    # 1. Untrained SessionCoordinator raises clean ValueError
    empty_coord = SessionCoordinator()
    csv_path = _write_sample_csv(tmp_path)
    empty_tid = empty_coord.open_dataset(str(csv_path))
    with pytest.raises(ValueError, match="no trained model available to export"):
        empty_coord.export_model_json(empty_tid)
    with pytest.raises(ValueError, match="no trained model available to export"):
        empty_coord.export_model_xml(empty_tid)

    # 2. Trained shell exports real XML (<TreeGovModel>) and full JSON via act_export_model
    coord, tid = _trained_coordinator(tmp_path, engine="CRT", max_depth=2)
    shell = WorkbenchShell(coordinator=coord)
    try:
        xml_path = tmp_path / "exported_model.xml"
        json_path = tmp_path / "exported_model.json"

        out_xml = export_destination(shell, "act_export_model", xml_path)
        assert out_xml == xml_path
        assert xml_path.is_file()
        assert xml_path.read_bytes()[:3] != b"\xef\xbb\xbf"
        root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
        assert root.tag == "TreeGovModel"
        assert root.attrib["method"] == "CRT"
        assert root.attrib["params_fingerprint"]
        gov_el = root.find("Governance")
        assert gov_el is not None and len(gov_el.findall("Entry")) >= 1
        nodes_el = root.find("Nodes")
        assert nodes_el is not None
        xml_nodes = nodes_el.findall("Node")
        assert len(xml_nodes) >= 1
        assert all(
            (cs := nd.find("ClassStats")) is not None
            and any("pd_final" in cls.attrib for cls in cs.findall("Class"))
            for nd in xml_nodes
        )
        assert any(nd.find("Split") is not None for nd in xml_nodes)

        out_json = export_destination(shell, "act_export_model", json_path)
        assert out_json == json_path
        assert json_path.is_file()
        assert json_path.read_bytes()[:3] != b"\xef\xbb\xbf"
        parsed = json.loads(json_path.read_text(encoding="utf-8"))
        assert parsed["method"] == "CRT"
        assert parsed["params_fingerprint"] == root.attrib["params_fingerprint"]
        assert len(parsed["nodes"]) == len(xml_nodes)
        assert "governance" in parsed
        assert parsed["governance"]["governance_mode"] in ("BANKING", "RESEARCH", "CUSTOM")
    finally:
        shell.close()


def test_block2b_binary_confusion_labels_stability_scopes_and_tree_name_retranslation(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Block 2B: real binary class_labels in confusion matrix, descriptive OOS/CV/OOT
    stability scopes, and Tree N <-> Arbol N auto-retranslation on language switch.
    """
    from treegov.gui._coordinator_dto_mappers import build_gains_risks_dto
    from treegov.gui.gains_risks_panel import GainsRisksPanelV2
    from treegov.gui.view_models import GovernanceStamp

    prev_lang = get_language()
    try:
        # 1. Binary model with Spanish labels ("MALO", "BUENO") -> displays BUENO / MALO.
        set_language("es")
        csv_path = _write_sample_csv(tmp_path)
        coord = SessionCoordinator()
        tid = coord.open_dataset(str(csv_path), tree_name="Tree 1")
        coord.run_wizard_pipeline(
            tid,
            {
                "engine": "CRT",
                "target": "default",
                "target_class": 1,
                "class_labels": {1: "MALO", 0: "BUENO"},
                "predictors": ["income", "grade", "region"],
                "scheme": "holdout",
                "train_frac": 0.7,
                "seed": 42,
                "max_depth": 2,
                "min_child_size": 10,
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
            },
        )
        coord.evaluate_oos(tid)
        dto_real = coord.get_gains_risks(tid, sample="Testing")
        assert dto_real.confusion_labels == ("BUENO", "MALO")

        panel = GainsRisksPanelV2(theme="light")
        try:
            panel.set_snapshot(dto_real)
            panel.select_subview("risks")
            cm_tbl = panel._tbl_confusion
            assert cm_tbl.horizontalHeaderItem(1).text() == "BUENO"
            assert cm_tbl.horizontalHeaderItem(2).text() == "MALO"
            assert cm_tbl.item(0, 0).text() == "BUENO"
            assert cm_tbl.item(1, 0).text() == "MALO"

            # Fallback labels when class_labels are absent respect active language & retranslate.
            stamp = GovernanceStamp.from_summary_fields(
                governance_mode="RESEARCH",
                params_fingerprint="fp_block2b_fallback",
                apply_jeffreys=False,
                pd_floor=None,
            )
            dto_fallback = build_gains_risks_dto(
                tree_id="t_fb",
                eff_sample="Testing",
                gains_by="leaf",
                gains_raw=None,
                cm_raw={"tn": 40, "fp": 5, "fn": 3, "tp": 12},
                oos_oot={
                    "oos": {"n_test": 60, "gini": 0.52},
                    "oot": {
                        "n_oot": 100,
                        "metrics_oot": {"n_test": 95, "gini": 0.48},
                    },
                },
                cv_raw={"scheme": "cv", "k": 5, "metrics_mean": {"gini": 0.50}},
                stale_eval=False,
                stamp=stamp,
                class_labels=None,
            )
            assert dto_fallback.confusion_labels == ()

            panel.set_snapshot(dto_fallback)
            assert cm_tbl.horizontalHeaderItem(1).text() == "No evento"
            assert cm_tbl.horizontalHeaderItem(2).text() == "Evento"
            assert cm_tbl.item(0, 0).text() == "No evento"
            assert cm_tbl.item(1, 0).text() == "Evento"

            # Stability scopes & OOT evaluated count label in ES.
            panel.select_subview("oos_oot")
            st_tbl = panel._tbl_stability
            es_rows = [
                (st_tbl.item(r, 0).text(), st_tbl.item(r, 1).text(), st_tbl.item(r, 2).text())
                for r in range(st_tbl.rowCount())
            ]
            assert any(sc == "Prueba (OOS)" for sc, _m, _v in es_rows)
            assert any(sc == "Validación cruzada (CV)" for sc, _m, _v in es_rows)
            assert any(
                sc == "Fuera de tiempo (OOT)" and m == "Observaciones evaluadas (N)" and v == "95"
                for sc, m, v in es_rows
            )
            assert not any(
                sc == "Fuera de tiempo (OOT)" and m == "Observaciones de Prueba (N)"
                for sc, m, _v in es_rows
            )

            # Switch to EN -> fallback confusion labels & stability scopes retranslate cleanly.
            set_language("en")
            panel.retranslate_ui()
            assert cm_tbl.horizontalHeaderItem(1).text() == "Non-event"
            assert cm_tbl.horizontalHeaderItem(2).text() == "Event"
            en_rows = [
                (st_tbl.item(r, 0).text(), st_tbl.item(r, 1).text(), st_tbl.item(r, 2).text())
                for r in range(st_tbl.rowCount())
            ]
            assert any(sc == "Out-of-Sample (OOS)" for sc, _m, _v in en_rows)
            assert any(sc == "Cross-Validation (CV)" for sc, _m, _v in en_rows)
            assert any(
                sc == "Out-of-Time (OOT)" and m == "Evaluated Observations (N)" and v == "95"
                for sc, m, v in en_rows
            )
        finally:
            panel.close()

        # 2. Default Tree N <-> Arbol N retranslation leaves custom user-renamed titles intact.
        set_language("en")
        tid_custom = coord.create_tree_session("Credit Champion")
        shell = WorkbenchShell(coordinator=coord, theme="light")
        try:
            assert shell._menus.sample_combo.minimumWidth() >= 168
            shell.set_language_code("es")
            names_es = {d.tree_id: d.name for d in coord.list_tree_summaries()}
            assert names_es[tid] == "Árbol 1"
            assert names_es[tid_custom] == "Credit Champion"
            assert "Árbol 1" in shell.workspace.tree_tabs.tabText(0)
            assert "Credit Champion" in shell.workspace.tree_tabs.tabText(1)

            shell.set_language_code("en")
            names_en = {d.tree_id: d.name for d in coord.list_tree_summaries()}
            assert names_en[tid] == "Tree 1"
            assert names_en[tid_custom] == "Credit Champion"
            assert "Tree 1" in shell.workspace.tree_tabs.tabText(0)
            assert "Credit Champion" in shell.workspace.tree_tabs.tabText(1)
        finally:
            shell.close()
    finally:
        set_language(prev_lang)

