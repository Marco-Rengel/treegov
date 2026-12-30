"""Automated tests for TreeGov v2 Multi-Tree Workbench Shell (Ola 2B).

Covers:
- REM-01: ActionRegistry fail-fast QKeySequence collisions, Ctrl+S exclusivity,
  and Alt+1..5 South sub-view switching.
- REM-13: ActionRegistry.audit() == [] (zero orphans) and 7 live menus.
- REM-15 / DEC-12 / DEC-31: ActionPolicy matrix (EMPTY/TRAINED, Testing/OOT
  sample lock, ECL tri-state gate, reconciled Audit Trail / Edit History).
- REM-03: ProjectExplorerWidget + TreeNameValidatorDelegate validation and
  tri-state badges (B / R / C⚠).
- REM-06: ConfirmDestructiveDialog default button is Cancel.
- Multi-tree + Ctrl+S .tgproj persistence via SessionCoordinator, live theme
  and language switches, CUSTOM banner, PropertiesHudWidget, app.run("--v2"),
  and MAY-04 language_bus cleanup on close.
- AST guardrails: 0 treegov/core/numpy/pandas/scipy imports, 0 inline hex colors,
  0 hardcoded light theme, 0 production asserts, 0 TODO(zona_gris), UTF-8 LF.
"""

from __future__ import annotations

import ast
import csv
import os
import re
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtGui import QKeySequence, QStandardItem  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QComboBox,
    QDockWidget,
    QFrame,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressBar,
    QStackedWidget,
    QTableWidget,
    QTabWidget,
    QToolBar,
    QToolButton,
)

from treegov.gui.action_registry import (  # noqa: E402
    ActionRegistry,
    ActionSpec,
    EXPORT_ACTION_IDS,
    SUBTAB_ACTION_IDS,
)
from treegov.gui.app import create_app, run  # noqa: E402
from treegov.gui.i18n import get_language, language_bus, set_language, tr  # noqa: E402
from treegov.gui.project_explorer import (  # noqa: E402
    ProjectExplorerWidget,
    TREE_ID_ROLE,
    TREE_NAME_ROLE,
)
from treegov.gui.properties_hud import PropertiesHudWidget  # noqa: E402
from treegov.gui.session_coordinator import SessionCoordinator  # noqa: E402
from treegov.gui.view_models import (  # noqa: E402
    ActionContext,
    GovernanceStamp,
    NodeViewDTO,
    ProjectTreeSummaryDTO,
)
from treegov.gui.workbench_shell import (  # noqa: E402
    ConfirmDestructiveDialog,
    WorkbenchShell,
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_L3_MODULES: tuple[Path, ...] = (
    _REPO_ROOT / "treegov" / "gui" / "action_registry.py",
    _REPO_ROOT / "treegov" / "gui" / "project_explorer.py",
    _REPO_ROOT / "treegov" / "gui" / "properties_hud.py",
    _REPO_ROOT / "treegov" / "gui" / "_shell_menus.py",
    _REPO_ROOT / "treegov" / "gui" / "_shell_workspace.py",
    _REPO_ROOT / "treegov" / "gui" / "workbench_shell.py",
)

_BLOCKED_ROOTS: frozenset[str] = frozenset(
    {
        "treegov.core",
        "numpy",
        "pandas",
        "scipy",
        "sklearn",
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
_HEX_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b")


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = create_app([])
    return app


def _make_settings(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "test_shell_v2.ini"), QSettings.Format.IniFormat)


def _make_ctx(
    *,
    flow_state: str = "TRAINED",
    active_sample: str = "Training",
    governance_mode: str = "BANKING",
    selection_state: str = "NONE",
    busy: bool = False,
    has_oos: bool = True,
    has_cv: bool = False,
    has_oot: bool = False,
    is_dirty: bool = True,
    has_saved_path: bool = False,
    can_undo: bool = False,
    can_redo: bool = False,
    manual_overrides_count: int = 0,
    target_type: str = "binary",
) -> ActionContext:
    return ActionContext(
        flow_state=flow_state,  # type: ignore[arg-type]
        active_sample=active_sample,  # type: ignore[arg-type]
        governance_mode=governance_mode,  # type: ignore[arg-type]
        selection_state=selection_state,  # type: ignore[arg-type]
        busy=busy,
        has_oos=has_oos,
        has_cv=has_cv,
        has_oot=has_oot,
        is_dirty=is_dirty,
        has_saved_path=has_saved_path,
        can_undo=can_undo,
        can_redo=can_redo,
        manual_overrides_count=manual_overrides_count,
        target_type=target_type,  # type: ignore[arg-type]
    )


def _write_sample_csv(tmp_path: Path) -> Path:
    csv_path = tmp_path / "credit_sample.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["age", "income", "default"])
        for i in range(60):
            age = 22 + (i % 40)
            income = 1500 + (i % 15) * 400
            default = 1 if (age < 32 and income < 3500) else 0
            writer.writerow([age, income, default])
    return csv_path


# ---------------------------------------------------------------------------
# 1. REM-01: ActionRegistry fail-fast collisions & Ctrl+S / Alt+1..5
# ---------------------------------------------------------------------------


def test_rem01_action_registry_collision_and_ctrl_s_exclusivity():
    """ActionRegistry fails fast on shortcut collisions and locks Ctrl+S."""
    _get_app()
    reg = ActionRegistry()

    reg.register(
        ActionSpec("act_save_project", fallback_text="Save", shortcut="Ctrl+S"),
        slot=lambda: None,
    )
    # Same shortcut in same context raises ValueError
    with pytest.raises(ValueError, match="reserved exclusively|collision"):
        reg.register(
            ActionSpec("act_summary_shortcut", fallback_text="Summary", shortcut="Ctrl+S"),
            slot=lambda: None,
        )

    # Generic collision in same ShortcutContext
    reg.register(
        ActionSpec("act_one", fallback_text="One", shortcut="Ctrl+K"),
        slot=lambda: None,
    )
    with pytest.raises(ValueError, match="Shortcut collision"):
        reg.register(
            ActionSpec("act_two", fallback_text="Two", shortcut="Ctrl+K"),
            slot=lambda: None,
        )

    # ApplicationShortcut collides across all contexts
    reg.register(
        ActionSpec(
            "act_global_exit",
            fallback_text="Quit",
            shortcut="Ctrl+Q",
            shortcut_context=Qt.ShortcutContext.ApplicationShortcut,
        ),
        slot=lambda: None,
    )
    with pytest.raises(ValueError, match="ApplicationShortcut"):
        reg.register(
            ActionSpec("act_other_q", fallback_text="Other", shortcut="Ctrl+Q"),
            slot=lambda: None,
        )


def test_rem01_ctrl_s_and_alt_1_to_5_in_shell(tmp_path: Path):
    """Ctrl+S belongs exclusively to act_save_project; Alt+1..5 switch South tabs."""
    _get_app()
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        save_act = shell.action_registry["act_save_project"]
        assert save_act.shortcut() == QKeySequence("Ctrl+S")

        # Verify no other action uses Ctrl+S
        ctrl_s_owners = [
            aid
            for aid in shell.action_registry.action_ids
            if shell.action_registry[aid].shortcut() == QKeySequence("Ctrl+S")
        ]
        assert ctrl_s_owners == ["act_save_project"]

        subtabs = shell.findChild(QTabWidget, "analysisSubTabs")
        assert subtabs is not None
        assert subtabs.tabPosition() == QTabWidget.TabPosition.South
        assert subtabs.count() == 5

        for expected_idx, aid in enumerate(SUBTAB_ACTION_IDS):
            act = shell.action_registry[aid]
            assert act.shortcut() == QKeySequence(f"Alt+{expected_idx + 1}")
            act.trigger()
            assert shell.active_subtab_index == expected_idx
    finally:
        shell.close()
        shell.deleteLater()


# ---------------------------------------------------------------------------
# 2. REM-13: Zero orphan actions & exactly 7 live menus
# ---------------------------------------------------------------------------


def test_rem13_zero_orphan_actions_and_seven_live_menus(tmp_path: Path):
    """ActionRegistry.audit() returns [] and WorkbenchShell exposes 7 live menus."""
    _get_app()
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        assert shell.action_registry.audit() == []
        assert shell.action_registry.validate_all_connected() == []

        top_menus = shell.top_level_menus
        assert len(top_menus) == 7
        assert [m.objectName() for m in top_menus] == [
            "menu_file",
            "menu_edit",
            "menu_view",
            "menu_tree",
            "menu_validation",
            "menu_window",
            "menu_help",
        ]
    finally:
        shell.close()
        shell.deleteLater()


def test_rem13_audit_detects_orphan_action():
    """ActionRegistry.audit() reports unregistered-slot orphan actions."""
    _get_app()
    reg = ActionRegistry()
    reg.register(ActionSpec("act_orphan", fallback_text="Orphan"))
    issues = reg.audit()
    assert len(issues) == 1
    assert "act_orphan" in issues[0]


# ---------------------------------------------------------------------------
# 3. REM-15 + DEC-12 + DEC-31: Declarative ActionPolicy matrix
# ---------------------------------------------------------------------------


def test_rem15_dec12_dec31_action_policy_matrix(tmp_path: Path):
    """Verify EMPTY/TRAINED, sample lock, ECL tri-state, Audit Trail, and exports."""
    _get_app()
    prev_lang = get_language()
    set_language("en")
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        reg = shell.action_registry
        lock_banner = shell.findChild(QFrame, "sampleLockBanner")
        assert lock_banner is not None

        # EMPTY state: exports & select terminal nodes disabled
        shell.apply_context(_make_ctx(flow_state="EMPTY", governance_mode="BANKING"))
        for aid in EXPORT_ACTION_IDS:
            assert not reg[aid].isEnabled(), f"{aid} should be disabled in EMPTY"
        assert not reg["act_select_terminal_all"].isEnabled()
        assert not reg["act_select_terminal_rule"].isEnabled()
        assert not reg["act_ecl"].isEnabled()
        assert lock_banner.isHidden()

        # TRAINED + BANKING + Training: ECL enabled, Audit Trail visible even with 0 overrides
        shell.apply_context(
            _make_ctx(
                flow_state="TRAINED",
                active_sample="Training",
                governance_mode="BANKING",
                manual_overrides_count=0,
            )
        )
        for aid in EXPORT_ACTION_IDS:
            assert reg[aid].isEnabled(), f"{aid} should be enabled in TRAINED"
        assert reg["act_select_terminal_all"].isEnabled()
        assert reg["act_select_terminal_rule"].isEnabled()
        assert reg["act_ecl"].isVisible() and reg["act_ecl"].isEnabled()
        assert reg["act_view_audit_trail"].isVisible()
        assert reg["act_view_audit_trail"].isEnabled()
        assert reg["act_train_grow"].isEnabled()
        assert reg["act_prune_tree"].isEnabled()
        assert lock_banner.isHidden()

        # Testing / OOT sample lock blocks structural edits and reveals #sampleLockBanner
        for locked_sample in ("Testing", "OOT"):
            shell.apply_context(
                _make_ctx(
                    flow_state="OOT_READY",
                    active_sample=locked_sample,
                    governance_mode="BANKING",
                    has_oot=True,
                )
            )
            assert not lock_banner.isHidden()
            assert not reg["act_train_grow"].isEnabled()
            assert not reg["act_prune_tree"].isEnabled()
            assert not reg["act_define_variable"].isEnabled()
            assert not reg["act_advanced_options"].isEnabled()

        # RESEARCH with 0 overrides: ECL hidden+disabled; Audit Trail hidden; OOT/Batch/CC active
        shell.apply_context(
            _make_ctx(
                flow_state="TRAINED",
                governance_mode="RESEARCH",
                manual_overrides_count=0,
            )
        )
        assert not reg["act_ecl"].isVisible()
        assert not reg["act_ecl"].isEnabled()
        assert not reg["act_view_audit_trail"].isVisible()
        assert not reg["act_view_audit_trail"].isEnabled()
        assert reg["act_load_oot"].isEnabled()
        assert reg["act_batch_scoring"].isEnabled()
        assert reg["act_champion_challenger"].isEnabled()
        assert reg["act_batch_scoring"].text() == "Batch Prediction"
        assert shell.top_level_menus[4].title() == "Analysis"

        # RESEARCH with >0 overrides (DEC-31): Audit Trail revealed as Edit History
        shell.apply_context(
            _make_ctx(
                flow_state="TRAINED",
                governance_mode="RESEARCH",
                manual_overrides_count=2,
            )
        )
        assert reg["act_view_audit_trail"].isVisible()
        assert reg["act_view_audit_trail"].isEnabled()
        assert reg["act_view_audit_trail"].text() == "Edit History (Manual Edits)"

        # CUSTOM (CB-S2-04): ECL visible-disabled with regulatory tooltip; Audit Trail visible
        custom_stamp = GovernanceStamp.from_summary_fields(
            governance_mode="CUSTOM",
            params_fingerprint="fp-custom-1",
            apply_jeffreys=True,
            pd_floor=0.0003,
            manual_overrides_count=0,
        )
        shell.apply_context(
            _make_ctx(
                flow_state="TRAINED",
                governance_mode="CUSTOM",
                manual_overrides_count=0,
            ),
            stamp=custom_stamp,
        )
        assert reg["act_ecl"].isVisible()
        assert not reg["act_ecl"].isEnabled()
        assert reg["act_ecl"].toolTip() == tr("ecl_disabled_custom_tooltip")
        assert reg["act_view_audit_trail"].isVisible()
        assert reg["act_view_audit_trail"].isEnabled()
        assert shell.top_level_menus[4].title() == "Analysis (Non-reg.)"

        # Busy lock disables exports and Select Terminal Nodes
        shell.apply_context(
            _make_ctx(flow_state="TRAINED", governance_mode="BANKING", busy=True)
        )
        for aid in EXPORT_ACTION_IDS:
            assert not reg[aid].isEnabled()
        assert not reg["act_select_terminal_all"].isEnabled()
    finally:
        set_language(prev_lang)
        shell.close()
        shell.deleteLater()


# ---------------------------------------------------------------------------
# 4. REM-03: ProjectExplorerWidget + TreeNameValidatorDelegate & badges
# ---------------------------------------------------------------------------


def test_rem03_project_explorer_delegate_and_tristate_badges():
    """Delegate rejects empty, whitespace, and duplicate names; badges match B/R/C⚠."""
    _get_app()
    prev_lang = get_language()
    set_language("en")
    explorer = ProjectExplorerWidget()
    try:
        assert explorer.tree_view.isHeaderHidden() is True
        assert explorer.item_model.item(0, 0).text() == "-- No Project"

        trees = (
            ProjectTreeSummaryDTO(
                tree_id="tree-1",
                name="BankingTree",
                engine="CRT",
                flow_state="TRAINED",
                governance_mode="BANKING",
                n_nodes=7,
                n_leaves=4,
                max_depth=3,
                params_fingerprint="fp1",
                is_dirty=False,
                is_stale_eval=False,
                manual_overrides_count=0,
            ),
            ProjectTreeSummaryDTO(
                tree_id="tree-2",
                name="ResearchTree",
                engine="CHAID",
                flow_state="TRAINED",
                governance_mode="RESEARCH",
                n_nodes=5,
                n_leaves=3,
                max_depth=2,
                params_fingerprint="fp2",
                is_dirty=True,
                is_stale_eval=False,
                manual_overrides_count=0,
            ),
            ProjectTreeSummaryDTO(
                tree_id="tree-3",
                name="CustomTree",
                engine="QUEST",
                flow_state="TRAINED",
                governance_mode="CUSTOM",
                n_nodes=3,
                n_leaves=2,
                max_depth=1,
                params_fingerprint="fp3",
                is_dirty=False,
                is_stale_eval=True,
                manual_overrides_count=1,
            ),
        )
        explorer.set_trees(trees, active_tree_id="tree-1", dataset_label="credit.csv")

        assert explorer.item_model.item(0, 0).text() == "Project · credit.csv"
        assert explorer.badge_for_tree("tree-1") == "B"
        assert explorer.badge_for_tree("tree-2") == "R"
        assert explorer.badge_for_tree("tree-3") == "C⚠"

        errors: list[str] = []
        renames: list[tuple[str, str]] = []
        explorer.validation_error.connect(errors.append)
        explorer.tree_rename_requested.connect(lambda tid, nm: renames.append((tid, nm)))

        item = explorer.item_for_tree("tree-1")
        assert isinstance(item, QStandardItem)
        assert item.text() == "BankingTree · C&RT [B]"
        idx = item.index()
        editor = QLineEdit()

        # Empty name rejected & reverted
        editor.setText("")
        explorer.delegate.setModelData(editor, explorer.item_model, idx)
        assert item.text() == "BankingTree · C&RT [B]"
        assert item.data(TREE_NAME_ROLE) == "BankingTree"
        assert len(errors) == 1

        # Whitespace-only rejected & reverted
        editor.setText("    ")
        explorer.delegate.setModelData(editor, explorer.item_model, idx)
        assert item.text() == "BankingTree · C&RT [B]"
        assert len(errors) == 2

        # Case-insensitive duplicate rejected & reverted
        editor.setText("researchtree")
        explorer.delegate.setModelData(editor, explorer.item_model, idx)
        assert item.text() == "BankingTree · C&RT [B]"
        assert len(errors) == 3

        # Valid rename accepted & emits signal while preserving inline engine tag
        editor.setText("  BankingTree_v2  ")
        explorer.delegate.setModelData(editor, explorer.item_model, idx)
        assert item.text() == "BankingTree_v2 · C&RT [B]"
        assert item.data(TREE_NAME_ROLE) == "BankingTree_v2"
        assert item.data(TREE_ID_ROLE) == "tree-1"
        assert renames == [("tree-1", "BankingTree_v2")]
    finally:
        set_language(prev_lang)
        explorer.close()
        explorer.deleteLater()


# ---------------------------------------------------------------------------
# 5. REM-06: ConfirmDestructiveDialog defaults to Cancel
# ---------------------------------------------------------------------------


def test_rem06_confirm_destructive_dialog_defaults_to_cancel():
    """ConfirmDestructiveDialog sets Cancel as both default and escape button."""
    _get_app()
    dlg = ConfirmDestructiveDialog("Delete Tree", "Delete trained model?")
    try:
        cancel_btn = dlg.button(QMessageBox.StandardButton.Cancel)
        assert cancel_btn is not None
        assert dlg.defaultButton() is cancel_btn
        assert dlg.escapeButton() is cancel_btn
    finally:
        dlg.close()
        dlg.deleteLater()


# ---------------------------------------------------------------------------
# 6. Multi-tree + Ctrl+S .tgproj, theme/i18n, CUSTOM banner, HUD, --v2, MAY-04
# ---------------------------------------------------------------------------


def test_multitree_tgproj_theme_language_custom_banner_and_bus_cleanup(tmp_path: Path):
    """Verify live multi-tree workflow, .tgproj save, theme/i18n, CUSTOM banner, MAY-04."""
    _get_app()
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_sample_csv(tmp_path)
    proj_path = tmp_path / "workspace.tgproj"

    coord = SessionCoordinator()
    shell = WorkbenchShell(coordinator=coord, settings=_make_settings(tmp_path))
    try:
        tid1 = coord.open_dataset(str(csv_path), tree_name="Tree Alpha")
        tid2 = coord.create_tree_session("Tree Beta")
        assert len(coord.list_tree_summaries()) == 2
        assert shell.findChild(QTabWidget, "treeWorkspaceTabs").count() == 2

        # Save .tgproj via coordinator helper and re-trigger Ctrl+S once saved_path set
        assert shell.save_project_to(proj_path) is True
        assert proj_path.is_file()
        shell.action_registry["act_save_project"].trigger()
        assert proj_path.is_file()

        # Re-open project into clean shell coordinator
        assert shell.open_project_from(proj_path) is True
        reloaded = coord.list_tree_summaries()
        assert {dto.name for dto in reloaded} == {"Tree Alpha", "Tree Beta"}
        assert tid1 != tid2

        # Live theme switch light <-> dark
        shell.set_theme("dark")
        assert shell.current_theme == "dark"
        shell.set_theme("light")
        assert shell.current_theme == "light"

        # Live language switch en <-> es
        shell.set_language_code("es")
        assert get_language() == "es"
        assert shell.top_level_menus[0].title() == "&Archivo"
        shell.set_language_code("en")
        assert shell.top_level_menus[0].title() == "&File"

        # CUSTOM banner visibility
        custom_banner = shell.findChild(QFrame, "customGovernanceBanner")
        assert custom_banner is not None
        assert custom_banner.isHidden()
        custom_stamp = GovernanceStamp.from_summary_fields(
            governance_mode="CUSTOM",
            params_fingerprint="fp-abc",
            apply_jeffreys=True,
            pd_floor=0.0002,
            manual_overrides_count=0,
        )
        shell.apply_context(
            _make_ctx(flow_state="TRAINED", governance_mode="CUSTOM"),
            stamp=custom_stamp,
        )
        assert not custom_banner.isHidden()

        # HUD cards & DEC-31 behavior + logical filename only (MAY-03)
        hud: PropertiesHudWidget = shell.properties_hud
        assert hud._scroll_area.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        hud.set_dataset_info(str(csv_path), 60, 3, "Training")
        hud_labels = [lbl.text() for lbl in hud.findChildren(QLabel)]
        assert "credit_sample.csv" in hud_labels
        assert str(csv_path) not in hud_labels

        sample_node = NodeViewDTO(
            node_id=1,
            parent_id=0,
            depth=1,
            child_ids=(),
            is_leaf=True,
            n=20,
            pct_total=0.333,
            n_events=(15, 5),
            w_events=(15.0, 5.0),
            event_rates=(0.75, 0.25),
            class_labels=("Good", "Bad"),
            target_class_index=1,
            predicted_class="Good",
            gini_impurity=0.375,
            split_feature="age",
            split_stat_label="chi2=12.4, p=0.0004",
            edge_label_from_parent="<= 31.5",
            leaf_reason="min_child_size",
            sample_n=None,
            sample_event_rate=None,
            is_pruned_override=False,
        )
        hud.set_node(sample_node)
        pd_bar = hud.findChild(QProgressBar, "hudPdBar")
        assert pd_bar is not None
        assert pd_bar.property("severity") == "crit"
        assert "(33.3%)" in hud._lbl_pop_val.text()

        # Root/leaf pct_total=1.0 displays (100.0%) and localizes leaf_reason (EN & ES)
        root_leaf = NodeViewDTO(
            node_id=0,
            parent_id=None,
            depth=0,
            child_ids=(),
            is_leaf=True,
            n=60,
            pct_total=1.0,
            n_events=(45, 15),
            w_events=(45.0, 15.0),
            event_rates=(0.75, 0.25),
            class_labels=("Good", "Bad"),
            target_class_index=1,
            predicted_class="Good",
            gini_impurity=0.375,
            split_feature=None,
            split_stat_label=None,
            edge_label_from_parent=None,
            leaf_reason="rama_insuficiente",
            sample_n=None,
            sample_event_rate=None,
            is_pruned_override=False,
        )
        hud.set_node(root_leaf)
        assert "(100.0%)" in hud._lbl_pop_val.text()
        assert hud._lbl_cond_val.text() == "Insufficient child size"
        set_language("es")
        hud.retranslate_ui()
        assert hud._lbl_cond_val.text() == "Tamaño de rama insuficiente"
        set_language("en")
        hud.retranslate_ui()

        # Research HUD with 0 overrides hides audit button; >0 reveals it
        res_zero = GovernanceStamp.from_summary_fields(
            governance_mode="RESEARCH",
            params_fingerprint="fp-res",
            apply_jeffreys=False,
            pd_floor=None,
            manual_overrides_count=0,
        )
        hud.set_governance(res_zero, has_model=True)
        assert hud.audit_button.isHidden()
        res_one = GovernanceStamp.from_summary_fields(
            governance_mode="RESEARCH",
            params_fingerprint="fp-res-i1",
            apply_jeffreys=False,
            pd_floor=None,
            manual_overrides_count=1,
        )
        hud.set_governance(res_one, has_model=True)
        assert not hud.audit_button.isHidden()
        assert hud.audit_button.text() == "Edit History (Manual Edits)"

        # Close and verify zero language_bus leaks (MAY-04)
        shell.close()
        assert shell._bus_connected is False
        assert shell.project_explorer._bus_connected is False
        assert shell.properties_hud._bus_connected is False
        # Emitting language_bus after close must not raise
        language_bus.language_changed.emit("es")
        language_bus.language_changed.emit("en")
    finally:
        set_language(prev_lang)
        shell.deleteLater()


def test_app_run_v2_selector_autoquit():
    """treegov.gui.app.run(['treegov_gui.py', '--v2']) starts and exits cleanly."""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["TREEGOV_GUI_AUTOQUIT_MS"] = "100"
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from treegov.gui.app import run; "
            "sys.exit(run(['treegov_gui.py', '--v2']))",
        ],
        cwd=str(_REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f"stderr={proc.stderr!r}\nstdout={proc.stdout!r}"


def test_app_run_v2_env_and_default_dispatch(monkeypatch):
    """Default launch (and benign --v2 / TREEGOV_UI_V2) always runs WorkbenchShell."""
    import treegov.gui.app as app_mod

    assert not hasattr(app_mod, "MainWindow")

    app = _get_app()
    created: list[type] = []
    real_v2_init = WorkbenchShell.__init__

    def _spy_v2(self, *args, **kwargs):
        created.append(WorkbenchShell)
        return real_v2_init(self, *args, **kwargs)

    monkeypatch.setattr(WorkbenchShell, "__init__", _spy_v2)
    monkeypatch.setattr(app, "exec", lambda: 0)
    monkeypatch.delenv("TREEGOV_GUI_AUTOQUIT_MS", raising=False)
    monkeypatch.delenv("TREEGOV_UI_V2", raising=False)

    # Default (no --v2, no TREEGOV_UI_V2) launches WorkbenchShell (v2) directly
    code_default = run(["treegov_gui.py"])
    assert code_default == 0
    assert created == [WorkbenchShell]

    # Passing --v2 is tolerated benignly and also launches WorkbenchShell
    created.clear()
    code_v2_flag = run(["treegov_gui.py", "--v2"])
    assert code_v2_flag == 0
    assert created == [WorkbenchShell]


# ---------------------------------------------------------------------------
# 7. Ola 2C: Empty states, zoomCombo sync, 100% ES i18n, and line-count gates
# ---------------------------------------------------------------------------


def test_ola2c_empty_states_no_phantom_table_and_live_transitions(tmp_path: Path):
    """In EMPTY state all 5 South sub-views show Page 0 and zero QTableWidgets are visible."""
    _get_app()
    csv_path = _write_sample_csv(tmp_path)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coordinator=coord, settings=_make_settings(tmp_path))
    shell.show()
    try:
        subtabs = shell.findChild(QTabWidget, "analysisSubTabs")
        assert subtabs is not None
        assert subtabs.count() == 5

        for idx in range(5):
            stack = subtabs.widget(idx)
            assert isinstance(stack, QStackedWidget)
            assert stack.currentIndex() == 0
            mark = stack.widget(0).findChild(QLabel, "emptyStateMark")
            assert mark is not None and mark.pixmap() is not None and not mark.pixmap().isNull()

        tree_stack = subtabs.widget(0)
        assert isinstance(tree_stack, QStackedWidget)
        for tbl in tree_stack.findChildren(QTableWidget):
            assert not tbl.isVisible(), "Phantom empty QTableWidget visible in Tree tab"

        # Loading dataset transitions Data Viewer (idx 4) to Page 1 while Tree stays Page 0
        tid = coord.open_dataset(str(csv_path), tree_name="Tree 1")
        assert subtabs.widget(4).currentIndex() == 1
        assert subtabs.widget(0).currentIndex() == 0

        # Training transitions Tree (idx 0) to Page 1
        coord.run_wizard_pipeline(
            tid,
            {
                "target": "default",
                "predictors": ["age", "income"],
                "target_class": 1,
                "class_labels": {0: "Good", 1: "Bad"},
                "engine": "CRT",
                "scheme": "holdout",
                "train_frac": 0.7,
                "seed": 42,
                "max_depth": 3,
                "min_child_size": 5,
                "pd_floor": 0.0005,
                "apply_jeffreys": True,
            },
        )
        assert subtabs.widget(0).currentIndex() == 1

        # Deleting the tree returns all 5 sub-views back to Page 0
        coord.delete_tree(tid)
        for idx in range(5):
            assert subtabs.widget(idx).currentIndex() == 0
    finally:
        shell.close()
        shell.deleteLater()


def test_ola2c_zoom_combo_bidirectional_sync(tmp_path: Path):
    """QComboBox#zoomCombo in treeCanvasToolbar starts at 100% and syncs bidirectionally."""
    _get_app()
    prev_lang = get_language()
    set_language("en")
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        tb = shell.findChild(QToolBar, "treeCanvasToolbar")
        assert tb is not None
        combo = tb.findChild(QComboBox, "zoomCombo")
        assert combo is not None
        assert combo is shell.zoom_combo
        assert combo.currentText() == "100%"
        assert shell.zoom_pct == 100

        # Enable zoom actions via TRAINED context
        shell.apply_context(_make_ctx(flow_state="TRAINED"))

        # Combo -> _zoom_pct
        idx_150 = combo.findText("150%")
        assert idx_150 >= 0
        combo.setCurrentIndex(idx_150)
        assert shell.zoom_pct == 150

        # Zoom + / Zoom - / Zoom Fit -> combo text & _zoom_pct
        shell.action_registry["act_zoom_in"].trigger()
        assert shell.zoom_pct == 200
        assert combo.currentText() == "200%"

        shell.action_registry["act_zoom_out"].trigger()
        assert shell.zoom_pct == 150
        assert combo.currentText() == "150%"

        shell.action_registry["act_zoom_fit"].trigger()
        assert shell.zoom_pct == 100
        assert combo.currentText() == "100%"

        # Selecting Fit in combo resets zoom to 100%
        combo.setCurrentIndex(combo.findText("300%"))
        assert shell.zoom_pct == 300
        fit_idx = combo.findText("Fit")
        assert fit_idx >= 0
        combo.setCurrentIndex(fit_idx)
        assert shell.zoom_pct == 100
        assert combo.currentText() == "100%"
    finally:
        set_language(prev_lang)
        shell.close()
        shell.deleteLater()


def test_ola2c_spanish_localization_explorer_statusbar_and_hud(tmp_path: Path):
    """Switching to ES localizes Explorer, tooltips, StatusBar Slot 5, zoomCombo, and HUD."""
    _get_app()
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_sample_csv(tmp_path)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coordinator=coord, settings=_make_settings(tmp_path))
    try:
        shell.set_language_code("es")
        exp = shell.project_explorer
        assert exp.tree_view.isHeaderHidden() is True
        assert exp.item_model.item(0, 0).text() == "-- Sin proyecto"

        expected_tips = {
            "btnExplorerNewTree": "Nuevo árbol",
            "btnExplorerDuplicateTree": "Duplicar árbol",
            "btnExplorerRenameTree": "Renombrar árbol (F2)",
            "btnExplorerDeleteTree": "Eliminar árbol",
        }
        for obj_name, expected_tip in expected_tips.items():
            btn = exp.findChild(QToolButton, obj_name)
            assert btn is not None
            assert btn.toolTip() == expected_tip

        slot5 = shell.findChild(QLabel, "statusSummaryLabel")
        slot1 = shell.findChild(QLabel, "statusFlowLabel")
        assert slot5 is not None and slot1 is not None
        assert "Árboles:" in slot5.text()
        assert "Trees:" not in slot5.text()
        assert "Project" not in slot5.text()
        assert slot1.text().startswith("Sesión:")

        # Open dataset in ES -> root node reads "Proyecto · credit_sample.csv"
        coord.open_dataset(str(csv_path), tree_name="Árbol 1")
        root_text = exp.item_model.item(0, 0).text()
        assert root_text == "Proyecto · credit_sample.csv"
        assert "Project" not in root_text
        assert "Árboles: 1" in slot5.text()
        assert shell.zoom_combo.findText("Ajustar") >= 0
        assert shell.zoom_combo.findText("Fit") == -1

        hud_texts = [lbl.text() for lbl in shell.properties_hud.findChildren(QLabel)]
        assert "Estimador de Jeffreys:" in hud_texts
        assert "Impureza (I_G):" in hud_texts
    finally:
        set_language(prev_lang)
        shell.close()
        shell.deleteLater()


# ---------------------------------------------------------------------------
# 8. Ola 2D: Declarative HUD / mode-pill visibility & Qt ampersand escaping
# ---------------------------------------------------------------------------


def test_ola2d_declarative_hud_and_mode_pills_visibility(tmp_path: Path):
    """CB-S2-07: HUD dock and mode pills stay hidden in EMPTY and reveal on mode/TRAINED."""
    _get_app()
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_sample_csv(tmp_path)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coordinator=coord, settings=_make_settings(tmp_path))
    try:
        toolbar_pill = shell.findChild(QLabel, "toolbarGovPill")
        status_pill = shell.findChild(QLabel, "statusGovernancePill")
        act_hud = shell.action_registry["act_toggle_dock_hud"]
        assert toolbar_pill is not None and status_pill is not None

        # Initial EMPTY state (Trees: 0): HUD dock hidden and toggle action disabled
        assert shell._dock_right.isHidden() is True
        assert shell._dock_right.isVisible() is False
        assert act_hud.isEnabled() is False
        assert act_hud.isChecked() is False
        assert "Inspector & Governance HUD" in act_hud.toolTip()
        assert "&&" not in act_hud.toolTip()
        assert "  " not in act_hud.toolTip()
        assert toolbar_pill.isHidden() is True
        assert status_pill.isHidden() is True
        assert shell._hud_user_override is None

        # Explicit mode selection enables toggle and reveals HUD dock and both governance pills
        shell.set_governance_mode("RESEARCH")
        assert shell.current_mode == "RESEARCH"
        assert act_hud.isEnabled() is True
        assert shell._dock_right.isHidden() is False
        assert shell._dock_right.isFloating() is False
        assert act_hud.isChecked() is True
        assert toolbar_pill.isHidden() is False
        assert status_pill.isHidden() is False

        # Manual user toggle hides HUD dock and records _hud_user_override = False
        act_hud.trigger()
        assert shell._hud_user_override is False
        assert shell._dock_right.isHidden() is True
        assert act_hud.isChecked() is False

        # Coordinator sync respects user override while active governance stays true
        shell._sync_from_coordinator()
        assert shell._hud_user_override is False
        assert shell._dock_right.isHidden() is True
        assert act_hud.isChecked() is False

        # Reset layout clears override and restores state-driven automatic visibility
        shell._reset_layout()
        assert shell._hud_user_override is None
        assert shell._dock_right.isHidden() is False
        assert act_hud.isChecked() is True

        # Starting a new empty project resets governance chrome back to hidden & disabled
        shell._on_new_project()
        assert shell._dock_right.isHidden() is True
        assert act_hud.isEnabled() is False
        assert act_hud.isChecked() is False
        assert toolbar_pill.isHidden() is True
        assert status_pill.isHidden() is True

        # Training a real tree transitions flow_state to TRAINED and auto-reveals HUD & pills
        tid = coord.open_dataset(str(csv_path), tree_name="Trained Tree")
        assert shell._dock_right.isHidden() is True
        assert act_hud.isEnabled() is False
        coord.run_wizard_pipeline(
            tid,
            {
                "target": "default",
                "predictors": ["age", "income"],
                "target_class": 1,
                "class_labels": {0: "Good", 1: "Bad"},
                "engine": "CRT",
                "scheme": "holdout",
                "train_frac": 0.7,
                "seed": 42,
                "max_depth": 3,
                "min_child_size": 5,
                "pd_floor": 0.0005,
                "apply_jeffreys": True,
            },
        )
        assert act_hud.isEnabled() is True
        assert shell._dock_right.isHidden() is False
        assert shell._dock_right.isFloating() is False
        assert act_hud.isChecked() is True
        assert toolbar_pill.isHidden() is False
        assert status_pill.isHidden() is False

        # User override persists through sync; reset_layout restores visible HUD in TRAINED
        act_hud.trigger()
        assert shell._hud_user_override is False
        assert shell._dock_right.isHidden() is True
        shell._sync_from_coordinator()
        assert shell._dock_right.isHidden() is True
        shell._reset_layout()
        assert shell._hud_user_override is None
        assert shell._dock_right.isHidden() is False
    finally:
        set_language(prev_lang)
        shell.close()
        shell.deleteLater()


def test_ola2d_qt_ampersand_escaping_in_menus_docks_and_tabs(tmp_path: Path):
    """Menus, docks, and South analysis tabs escape literal '&' as '&&' without touching i18n."""
    _get_app()
    prev_lang = get_language()
    set_language("en")
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        unescaped_amp = re.compile(r"(?<!&)&(?!&)")

        # Raw i18n strings remain unescaped single '&'
        assert tr("menu_view_panel_project_map") == "Project & Map"
        assert tr("menu_view_panel_hud") == "Inspector & Governance HUD"
        assert tr("tab_gains_risks") == "Gains & Risks"

        # Expected titles: menus/tabs escape '&' -> '&&', docks & tooltips keep clean single '&'
        assert shell.top_level_menus[4].title() == "Validation && MRM"
        shell.set_governance_mode("RESEARCH")
        assert shell.top_level_menus[4].title() == "Analysis"
        shell.set_governance_mode("BANKING")
        assert shell.top_level_menus[4].title() == "Validation && MRM"
        assert shell._dock_left.windowTitle() == "Project & Map"
        assert shell._dock_right.windowTitle() == "Inspector & Governance HUD"
        assert "&&" not in shell._dock_left.windowTitle()
        assert "&&" not in shell._dock_right.windowTitle()
        left_tb = shell._dock_left.titleBarWidget()
        right_tb = shell._dock_right.titleBarWidget()
        assert isinstance(left_tb, QLabel) and isinstance(right_tb, QLabel)
        assert left_tb.text() == "Project & Map"
        assert right_tb.text() == "Inspector & Governance HUD"
        assert left_tb.textFormat() == Qt.TextFormat.PlainText
        assert right_tb.textFormat() == Qt.TextFormat.PlainText

        # QAction menu texts escape '&' -> '&&', while tooltips preserve single '&'
        act_proj = shell.action_registry["act_toggle_dock_project"]
        act_hud = shell.action_registry["act_toggle_dock_hud"]
        assert act_proj.text() == "Project && Map"
        assert act_proj.toolTip() == "Project & Map (F7)"
        assert act_hud.text() == "Inspector && Governance HUD"
        assert act_hud.toolTip() == "Inspector & Governance HUD (F8)"
        assert "&&" not in act_hud.toolTip()
        assert "  " not in act_hud.toolTip()

        subtabs = shell.findChild(QTabWidget, "analysisSubTabs")
        assert subtabs is not None
        assert subtabs.tabText(2) == "Gains && Risks"

        # Exhaustive check: zero unescaped literal '&' in menus/tabs, zero '&&' in docks
        for menu in shell.findChildren(QMenu):
            title = menu.title()
            body = title[1:] if title.startswith("&") and not title.startswith("&&") else title
            assert not unescaped_amp.search(body), f"Unescaped '&' in menu {title!r}"

        for dock in shell.findChildren(QDockWidget):
            title = dock.windowTitle()
            assert "&&" not in title, f"Doubled '&&' in dock title {title!r}"

        for idx in range(subtabs.count()):
            tab_text = subtabs.tabText(idx)
            assert not unescaped_amp.search(tab_text), f"Unescaped '&' in tab {tab_text!r}"
    finally:
        set_language(prev_lang)
        shell.close()
        shell.deleteLater()


def test_ola2d1_real_show_hides_banking_chrome_in_empty_and_reveals_on_mode(tmp_path: Path):
    """After shell.show() in EMPTY, zero BANKING pills or MRM jargon are visible anywhere."""
    app = _get_app()
    prev_lang = get_language()
    set_language("en")
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        shell.show()
        app.processEvents()

        toolbar_pill = shell.findChild(QLabel, "toolbarGovPill")
        status_pill = shell.findChild(QLabel, "statusGovernancePill")
        hud_pill = shell.properties_hud.findChild(QLabel, "hudGovPill")
        assert toolbar_pill is not None and status_pill is not None and hud_pill is not None

        # QToolBar QAction + widget stay hidden after real show() in EMPTY,
        # while Menu 5 aligns with the active default BANKING mode (DEC-72 polish).
        assert shell.toolbar_gov_pill_action.isVisible() is False
        assert toolbar_pill.isVisible() is False
        assert status_pill.isVisible() is False
        assert shell.top_level_menus[4].title() == "Validation && MRM"

        # In EMPTY, act_toggle_dock_hud is disabled and cannot open an empty HUD dock
        act_hud = shell.action_registry["act_toggle_dock_hud"]
        assert act_hud.isEnabled() is False
        assert act_hud.isChecked() is False
        assert shell._dock_right.isVisible() is False
        act_hud.trigger()
        app.processEvents()
        assert shell._dock_right.isVisible() is False
        assert hud_pill.isVisible() is False
        assert shell.properties_hud.audit_button.isVisible() is False

        # Activating BANKING enables toggle, reveals toolbar QAction/pill, Menu 5 MRM title, and full HUD
        shell.set_governance_mode("BANKING")
        app.processEvents()
        assert act_hud.isEnabled() is True
        assert act_hud.isChecked() is True
        assert shell._dock_right.isVisible() is True
        assert shell.toolbar_gov_pill_action.isVisible() is True
        assert toolbar_pill.isVisible() is True
        assert status_pill.isVisible() is True
        assert shell.top_level_menus[4].title() == "Validation && MRM"
        assert hud_pill.isVisible() is True
        assert hud_pill.text() == "BANKING"
        assert shell.properties_hud.audit_button.isVisible() is True
        visible_banking_hud = [
            lbl.text() for lbl in shell.properties_hud.findChildren(QLabel) if lbl.isVisible()
        ]
        assert "Bad rate:" in visible_banking_hud
    finally:
        set_language(prev_lang)
        shell.close()
        shell.deleteLater()


def test_ola3g_left_dock_compact_size_hints_and_hidden_col1(tmp_path: Path):
    """ProjectExplorer and TreeMap report compact <=190px hints and hide col 1 while keeping data."""
    _get_app()
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_sample_csv(tmp_path)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coordinator=coord, settings=_make_settings(tmp_path))
    try:
        assert shell.project_explorer.sizeHint().width() <= 190
        assert shell.tree_map.sizeHint().width() <= 190
        assert shell.project_explorer.tree_view.isColumnHidden(1) is True

        tid = coord.open_dataset(str(csv_path), tree_name="Compact Tree")
        assert shell.project_explorer.tree_view.isColumnHidden(1) is True
        assert shell.project_explorer.badge_for_tree(tid) == "B"
        root_item = shell.project_explorer.item_model.item(0, 0)
        assert root_item is not None
        badge_item = root_item.child(0, 1)
        assert badge_item is not None
        assert badge_item.text() == "B"
    finally:
        set_language(prev_lang)
        shell.close()
        shell.deleteLater()


def test_ola3h_two_row_compact_toolbars(tmp_path: Path):
    """DEC-45: projectToolbar is sole TopToolBarArea bar; treeCanvasToolbar lives inside Tree sub-tab."""
    app = _get_app()
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        shell.show()
        app.processEvents()
        proj_tb = shell.findChild(QToolBar, "projectToolbar")
        tree_tb = shell.findChild(QToolBar, "treeCanvasToolbar")
        assert proj_tb is not None and tree_tb is not None
        top_bars = [
            tb
            for tb in shell.findChildren(QToolBar)
            if shell.toolBarArea(tb) == Qt.ToolBarArea.TopToolBarArea
        ]
        assert top_bars == [proj_tb]
        tree_subtab = shell.workspace.analysis_subtabs.widget(0)
        assert tree_subtab is not None
        assert tree_subtab.findChild(QToolBar, "treeCanvasToolbar") is tree_tb
        assert proj_tb.height() <= 28
        assert tree_tb.height() <= 28
        assert tree_tb.findChild(QComboBox, "zoomCombo") is shell.zoom_combo
        gov_pill = proj_tb.findChild(QLabel, "toolbarGovPill")
        assert gov_pill is not None
        assert gov_pill.isHidden() is True
        assert shell.toolbar_gov_pill_action.isVisible() is False
    finally:
        shell.close()
        shell.deleteLater()


def test_dec49_b6_toolbar_5_groups_orientation_display_mode_and_b7_b8(tmp_path: Path):
    """DEC-49/DEC-50: 5-group treeCanvasToolbar, B7 1-col explorer, B8 p_adj parser."""
    from treegov.gui.properties_hud import _parse_stat_and_pvalue

    # B8: p_adj= separated cleanly into p-value row.
    assert _parse_stat_and_pvalue("chi2=58.3, p_adj=1e-11") == ("chi2=58.3", "p_adj=1e-11")
    assert _parse_stat_and_pvalue("F=12.4, p=0.002") == ("F=12.4", "p=0.002")
    assert _parse_stat_and_pvalue("Chi-square=42.1, Adj. P-value=0.001") == (
        "Chi-square=42.1",
        "Adj. P-value=0.001",
    )

    app = _get_app()
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        shell.show()
        app.processEvents()

        # B7: ProjectExplorer hides columns 1 and 2 with no horizontal scrollbar.
        exp_view = shell.project_explorer.tree_view
        assert exp_view.isColumnHidden(1) is True
        assert exp_view.isColumnHidden(2) is True
        assert exp_view.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff

        # DEC-72: global projectToolbar holds sampleToolbarCombo + cross-view model/MRM actions;
        # treeCanvasToolbar stays dedicated strictly to tree canvas visualization controls.
        proj_tb = shell.findChild(QToolBar, "projectToolbar")
        tree_tb = shell.findChild(QToolBar, "treeCanvasToolbar")
        assert proj_tb is not None and tree_tb is not None
        proj_ids = {a.objectName() for a in proj_tb.actions() if a.objectName()}
        tree_ids = {a.objectName() for a in tree_tb.actions() if a.objectName()}
        for expected_proj in (
            "act_new_tree", "act_train_grow", "act_prune_tree",
            "act_define_variable", "act_advanced_options",
            "act_evaluate_oos", "act_load_oot", "act_ecl",
            "act_univariate", "act_view_audit_trail",
        ):
            assert expected_proj in proj_ids, f"Missing {expected_proj} in projectToolbar"
        # DEC-81 Pass 6: retired act_window_split placeholder; Champion-Challenger stays dedicated comparison workflow.
        assert "act_window_split" not in proj_ids
        assert "act_window_split" not in shell.action_registry
        assert "act_champion_challenger" in shell.action_registry
        assert not hasattr(shell.workspace, "split_pane")
        for expected_tree in (
            "act_node_table", "act_node_chart", "act_node_both",
            "act_orient_td", "act_orient_lr", "act_orient_rl",
            "act_select_terminal_all", "act_find_node",
            "act_zoom_out", "act_zoom_in", "act_zoom_fit",
        ):
            assert expected_tree in tree_ids, f"Missing {expected_tree} in treeCanvasToolbar"
        assert proj_tb.findChild(QComboBox, "sampleToolbarCombo") is not None
        assert tree_tb.findChild(QComboBox, "sampleToolbarCombo") is None
        assert tree_tb.findChild(QComboBox, "zoomCombo") is shell.zoom_combo

        # Triggering orientation & node display actions updates TreeCanvas and TreeMapV2.
        from dataclasses import replace

        shell.apply_context(
            replace(
                shell.coordinator.build_action_context(),
                flow_state="TRAINED",
                has_oos=True,
            )
        )
        reg = shell.action_registry
        reg["act_orient_lr"].trigger()
        assert shell.workspace.tree_canvas.orientation() == "LR"
        assert shell.tree_map.orientation() == "LR"
        reg["act_orient_td"].trigger()
        assert shell.workspace.tree_canvas.orientation() == "TD"

        reg["act_node_table"].trigger()
        assert shell.workspace.tree_canvas.node_display_mode() == "table"
        reg["act_node_chart"].trigger()
        assert shell.workspace.tree_canvas.node_display_mode() == "chart"
        reg["act_node_both"].trigger()
        assert shell.workspace.tree_canvas.node_display_mode() == "both"
    finally:
        shell.close()
        shell.deleteLater()


# ---------------------------------------------------------------------------
# 9. AST & Hygiene Guardrails for L3 modules
# ---------------------------------------------------------------------------


def test_l3_modules_ast_clean_room_no_hex_no_assert():
    """Verify strict DAG, line budgets, zero hex inline, zero hardcoded light, zero asserts."""
    line_budgets = {
        "workbench_shell.py": 550,
        "_shell_menus.py": 545,
        "_shell_workspace.py": 500,
    }
    for path in _L3_MODULES:
        raw_bytes = path.read_bytes()
        assert not raw_bytes.startswith(b"\xef\xbb\xbf"), f"BOM in {path.name}"
        assert b"\r\n" not in raw_bytes, f"CRLF in {path.name}"

        text = raw_bytes.decode("utf-8")
        n_lines = len(text.splitlines())
        if path.name in line_budgets:
            assert n_lines <= line_budgets[path.name], (
                f"{path.name} has {n_lines} lines (> {line_budgets[path.name]})"
            )
        assert not _HEX_COLOR_RE.findall(text), f"Inline hex color in {path.name}"
        assert 'theme="light"' not in text, f"Hardcoded light theme in {path.name}"
        assert "TODO(zona_gris)" not in text, f"TODO(zona_gris) in {path.name}"

        tree = ast.parse(text)
        for node in ast.walk(tree):
            assert not isinstance(node, ast.Assert), (
                f"Production assert statement in {path.name}:{node.lineno}"
            )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root not in _BLOCKED_ROOTS and not (
                        alias.name == "treegov.core" or alias.name.startswith("treegov.core.")
                    ), f"Forbidden import {alias.name!r} in {path.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                assert root not in _BLOCKED_ROOTS and not (
                    node.module == "treegov.core" or node.module.startswith("treegov.core.")
                ), f"Forbidden import from {node.module!r} in {path.name}"


def test_hotfix_about_dialog_executive_card_en_es():
    """Executive AboutTreeGovDialog renders institutional card & clickable links in EN and ES."""
    from PySide6.QtWidgets import QFrame, QPushButton

    from treegov.gui._shell_wiring import AboutTreeGovDialog

    app = _get_app()
    prev_lang = get_language()
    try:
        cases = (
            ("en", "light", "Author", "Contact", "Repository", "MRM Alignment", "Close"),
            ("es", "dark", "Autor", "Contacto", "Repositorio", "Marco MRM", "Cerrar"),
        )
        for lang, theme, k_author, k_contact, k_repo, k_mrm, close_txt in cases:
            set_language(lang)
            dlg = AboutTreeGovDialog(theme=theme)
            try:
                dlg.show()
                app.processEvents()
                assert dlg.width() == 480
                assert dlg.findChild(QFrame, "aboutBannerFrame") is not None
                assert dlg.findChild(QFrame, "aboutMetaCard") is not None
                logo = dlg.findChild(QLabel, "aboutLogoLabel")
                assert logo is not None and logo.pixmap() is not None and not logo.pixmap().isNull()

                val_contact = dlg.findChild(QLabel, "aboutValContact")
                val_repo = dlg.findChild(QLabel, "aboutValRepository")
                assert val_contact is not None and val_contact.openExternalLinks() is True
                assert val_repo is not None and val_repo.openExternalLinks() is True
                assert "mailto:marcrengel@gmail.com" in val_contact.text()
                assert "https://github.com/Marco-Rengel/treegov" in val_repo.text()

                close_btn = dlg.findChild(QPushButton, "btnAboutClose")
                assert close_btn is not None and close_btn.text() == close_txt

                import treegov

                all_text = " ".join(
                    lbl.text() for lbl in dlg.findChildren(QLabel) if lbl.text()
                )
                for expected in (
                    "Marco Rengel",
                    "marcrengel@gmail.com",
                    "https://github.com/Marco-Rengel/treegov",
                    treegov.__version__,
                    "Apache 2.0",
                    "SR 11-7",
                    "BCBS CRE 32.4",
                    "EBA/GL/2017/16",
                    "IFRS 9",
                    k_author,
                    k_contact,
                    k_repo,
                    k_mrm,
                ):
                    assert expected in all_text, f"Missing {expected!r} in {lang} AboutTreeGovDialog"
            finally:
                dlg.close()
                dlg.deleteLater()
                app.processEvents()
    finally:
        set_language(prev_lang)



def test_dec81_help_menu_suite_toolbar_spacers_and_canvas_noframe(tmp_path: Path):
    """DEC-81 Pass 1: Help menu includes Academic & Regulatory References above About,
    both toolbars host #toolbarSpacer, TreeCanvas view is NoFrame, and help_dialogs is
    strict Layer L2/L3 clean-room.
    """
    from PySide6.QtWidgets import QFrame, QMenu, QWidget

    from treegov.gui.advanced_options_dialog import AdvancedOptionsDialog

    app = _get_app()
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    try:
        shell.show()
        app.processEvents()

        # Help menu order (DEC-92A): user_manual, sep, shortcuts, governance_guide, node_colors_guide, academic_refs, sep, about.
        help_menu = shell.findChild(QMenu, "menu_help")
        assert help_menu is not None
        ids = [a.objectName() for a in help_menu.actions() if not a.isSeparator()]
        assert ids == [
            "act_user_manual",
            "act_shortcuts_help",
            "act_governance_guide",
            "act_node_colors_guide",
            "act_academic_refs",
            "act_about",
        ]
        assert shell.action_registry.audit() == []

        # Both toolbars host transparent #toolbarSpacer widgets.
        proj_tb = shell.findChild(QToolBar, "projectToolbar")
        tree_tb = shell.findChild(QToolBar, "treeCanvasToolbar")
        assert proj_tb is not None and tree_tb is not None
        assert proj_tb.findChild(QWidget, "toolbarSpacer") is not None
        assert tree_tb.findChild(QWidget, "toolbarSpacer") is not None

        # TreeCanvas graphics view is frameless with objectName="treeCanvas".
        view = shell.workspace.tree_canvas._view
        assert view.objectName() == "treeCanvas"
        assert view.frameShape() == QFrame.Shape.NoFrame

        # AdvancedOptionsDialog minimum width prevents ES/EN matrix button clipping.
        adv = AdvancedOptionsDialog("CRT", theme="light", parent=shell)
        try:
            assert adv.minimumWidth() >= 650
        finally:
            adv.close()

        # help_dialogs.py AST clean-room audit.
        help_path = _REPO_ROOT / "treegov" / "gui" / "help_dialogs.py"
        raw = help_path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf") and b"\r\n" not in raw
        src = raw.decode("utf-8")
        assert not _HEX_COLOR_RE.findall(src)
        tree = ast.parse(src)
        for node in ast.walk(tree):
            assert not isinstance(node, ast.Assert)
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in _BLOCKED_ROOTS
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in _BLOCKED_ROOTS
    finally:
        shell.close()
        shell.deleteLater()


def test_dec81_pass2_explorer_project_name_univariate_banner_and_tab_menu_guards(
    tmp_path: Path,
) -> None:
    """DEC-81 Pass 2: Project Explorer shows .tgproj project stem (not CSV filename),
    #inspectionModeBanner stays hidden on [U] univariate trees, act_close_univariate_trees
    is disabled when 0 [U] trees are open, and workspace keeps exactly 5 bottom subtabs.
    """
    app = _get_app()
    prev_lang = get_language()
    try:
        set_language("es")
        raw_csv = _write_sample_csv(tmp_path)
        csv_path = raw_csv.rename(tmp_path / "hmeq.csv")
        coord = SessionCoordinator()
        shell = WorkbenchShell(coordinator=coord, settings=_make_settings(tmp_path))
        try:
            # Workspace keeps exactly 5 bottom analytical tabs.
            assert shell.workspace.analysis_subtabs.count() == 5

            tid_mv = coord.open_dataset(str(csv_path), tree_name="Modelo 1")
            coord.run_wizard_pipeline(
                tid_mv,
                {
                    "target": "default",
                    "predictors": ["age", "income"],
                    "target_class": 1,
                    "class_labels": {0: "Bueno", 1: "Malo"},
                    "engine": "CRT",
                    "scheme": "holdout",
                    "train_frac": 0.7,
                    "seed": 42,
                    "max_depth": 2,
                    "min_child_size": 5,
                    "pd_floor": 0.0005,
                    "apply_jeffreys": True,
                },
            )
            app.processEvents()

            # Before saving .tgproj: Explorer shows dataset name; 0 [U] trees -> disabled.
            root_item = shell.project_explorer.item_model.item(0, 0)
            assert root_item is not None and root_item.text() == "Proyecto · hmeq.csv"
            assert shell.action_registry["act_close_univariate_trees"].isEnabled() is False

            # Promote 1 [U] tree -> act_close_univariate_trees becomes enabled; banner hidden on [U].
            tid_uni = coord.promote_univariate_trees(["age"], tree_id=tid_mv, max_depth=2)[0]
            app.processEvents()
            assert shell.action_registry["act_close_univariate_trees"].isEnabled() is True
            shell._select_tree(tid_uni)
            app.processEvents()
            assert shell.workspace._inspection_banner.isHidden() is True

            # Save as prueba_dec80.tgproj -> Explorer displays "Proyecto · prueba_dec80",
            # while HUD Dataset continues showing "hmeq.csv".
            proj_path = tmp_path / "prueba_dec80.tgproj"
            assert shell.save_project_to(proj_path) is True
            app.processEvents()
            root_saved = shell.project_explorer.item_model.item(0, 0)
            assert root_saved is not None and root_saved.text() == "Proyecto · prueba_dec80"
            assert shell.properties_hud._lbl_file_val.text() == "hmeq.csv"

            # Close [U] trees -> act_close_univariate_trees disabled again!
            from treegov.gui._shell_wiring import close_univariate_trees

            assert close_univariate_trees(shell, force=True) == 1
            app.processEvents()
            assert shell.action_registry["act_close_univariate_trees"].isEnabled() is False
        finally:
            shell.close()
            shell.deleteLater()

        # Reopen prueba_dec80.tgproj AFTER removing CSV -> Explorer shows "Project · prueba_dec80"
        # in EN, multivariate tree shows inspection banner (missing CSV), [U] hides banner!
        csv_path.unlink()
        coord2 = SessionCoordinator()
        shell2 = WorkbenchShell(coordinator=coord2, settings=_make_settings(tmp_path))
        try:
            set_language("en")
            shell2.retranslate_ui()
            assert shell2.open_project_from(proj_path) is True
            app.processEvents()
            root_reopen = shell2.project_explorer.item_model.item(0, 0)
            assert root_reopen is not None and root_reopen.text() == "Project · prueba_dec80"
            assert shell2.properties_hud._lbl_file_val.text() == "hmeq.csv"

            # Multivariate tree with missing CSV -> inspection banner visible.
            mv_ids = [
                s.tree_id for s in coord2.list_tree_summaries()
                if not coord2.is_univariate_tree(s.tree_id)
            ]
            uni_ids = [
                s.tree_id for s in coord2.list_tree_summaries()
                if coord2.is_univariate_tree(s.tree_id)
            ]
            assert mv_ids and uni_ids
            shell2._select_tree(mv_ids[0])
            app.processEvents()
            assert shell2.workspace._inspection_banner.isHidden() is False

            # Switching to [U] tree with missing CSV -> inspection banner stays HIDDEN!
            shell2._select_tree(uni_ids[0])
            app.processEvents()
            assert shell2.workspace._inspection_banner.isHidden() is True
            assert shell2.action_registry["act_close_univariate_trees"].isEnabled() is True

            # Close project resets project_display_name & Explorer cleanly.
            from treegov.gui._shell_wiring import close_project

            assert close_project(shell2, force=True) is True
            assert coord2.project_display_name is None
            root_closed = shell2.project_explorer.item_model.item(0, 0)
            assert root_closed is not None and root_closed.text() == tr("explorer_no_project")
        finally:
            shell2.close()
            shell2.deleteLater()
    finally:
        set_language(prev_lang)


def test_dec85_sample_toolbar_combo_popup_fits_all_items_without_clipping(
    tmp_path: Path,
) -> None:
    """DEC-85: sampleToolbarCombo and zoomCombo popups fit all items with no vertical scrollbar."""
    from treegov.gui.theme import apply_palette, apply_theme

    app = _get_app()
    for theme_name in ("light", "dark"):
        apply_theme(theme_name, app)
        apply_palette(theme_name, app)
        shell = WorkbenchShell(settings=_make_settings(tmp_path), theme=theme_name)
        try:
            shell.show()
            app.processEvents()
            sample_cb = shell._menus.sample_combo
            zoom_cb = shell._menus.zoom_combo
            assert sample_cb.count() == 3
            assert sample_cb.maxVisibleItems() >= 5
            assert zoom_cb.maxVisibleItems() >= 8
            assert zoom_cb.width() >= 84

            sample_cb.showPopup()
            app.processEvents()
            view = sample_cb.view()
            assert view is not None
            total_rows_h = sum(view.sizeHintForRow(i) for i in range(sample_cb.count()))
            assert view.height() >= total_rows_h
            assert not view.verticalScrollBar().isVisible()
            sample_cb.hidePopup()
        finally:
            shell.close()
            shell.deleteLater()
            app.processEvents()


def test_dec85_apply_wizard_spec_warning_dialog_interactive_vs_headless(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-85 addendum: interactive wizard failures show QMessageBox.warning; headless stays non-blocking."""
    from PySide6.QtWidgets import QMessageBox

    from treegov.gui._shell_wiring import apply_wizard_spec

    app = _get_app()
    shell = WorkbenchShell(settings=_make_settings(tmp_path))
    warnings_shown: list[tuple[str, str]] = []

    def _fake_warning(parent, title, text, *args, **kwargs):
        warnings_shown.append((str(title), str(text)))
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QMessageBox, "warning", staticmethod(_fake_warning))
    try:
        shell.show()
        app.processEvents()
        assert shell._menus.zoom_combo.width() >= 84

        def _boom(_tid, _spec):
            raise ValueError("synthetic wizard training failure")

        monkeypatch.setattr(shell.coordinator, "run_wizard_pipeline", _boom)

        # Headless / programmatic default (interactive=False) stays non-blocking.
        apply_wizard_spec(shell, "t1", {"scheme": "holdout"})
        assert warnings_shown == []
        assert "synthetic wizard training failure" in shell.statusBar().currentMessage()

        # Interactive wizard Finish (interactive=True) displays a localized warning dialog.
        apply_wizard_spec(shell, "t1", {"scheme": "holdout"}, interactive=True)
        assert len(warnings_shown) == 1
        title, body = warnings_shown[0]
        assert title == tr("wizard_train_error_title")
        assert "synthetic wizard training failure" in body
        assert body == tr("wizard_train_error_body").format(
            error="synthetic wizard training failure"
        )
    finally:
        shell.close()
        shell.deleteLater()
        app.processEvents()
