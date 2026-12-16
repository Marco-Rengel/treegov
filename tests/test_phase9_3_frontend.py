"""Offscreen GUI & architectural tests for Phase 9.3C (DEC-71).

Covers:
1. L1 frozen DTOs (EngineParameterSpecDTO, EngineDescriptorDTO, AutoPruneSummaryDTO)
   and L4 SessionCoordinator engine registry + auto_prune / grow_and_prune bridge.
2. Dynamic AdvancedOptionsDialog tab visibility & controls for CHAID,
   CHAID_EXHAUSTIVE, CRT, QUEST, and synthetic post-v1.0 EngineDescriptorDTOs.
3. ValidationStep stratify_by selector gating on weight_col and validation scheme.
4. E2E WorkbenchShell + SessionCoordinator pipeline with Twoing + cost_matrix +
   priors + adjust_priors_by_costs + min_parent_size + Grow & Prune (1-SE) +
   stratify_by='weight', verifying SHA-256 params_fingerprint change and
   SummaryPanelV2 rendering.
5. ActionPolicy & PruneDialog gating for Grow Tree and Prune (1-SE) across
   CHAID, scheme='none', CRT, and QUEST with reversible QUndoStack undo/redo.
6. Static AST isolation, zero hex, zero assert, line budgets, 47 SVGs, i18n parity.
"""

from __future__ import annotations

import ast
import csv
import dataclasses
import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFrame,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
)

from frontend_v3._shell_mrm_wiring import open_grow_and_prune_dialog
from frontend_v3.action_registry import ActionPolicy
from frontend_v3.advanced_options_dialog import AdvancedOptionsDialog
from frontend_v3.i18n import _STRINGS, get_language, set_language
from frontend_v3.model_wizard import ModelWizard
from frontend_v3.prune_dialog_v2 import PruneDialog
from frontend_v3.session_coordinator import SessionCoordinator
from frontend_v3.summary_panel_v2 import SummaryPanelV2
from frontend_v3.view_models import (
    ActionContext,
    AutoPruneSummaryDTO,
    EngineDescriptorDTO,
    EngineParameterSpecDTO,
)
from frontend_v3.workbench_shell import WorkbenchShell

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    return app


def _write_weighted_credit_csv(path: Path, *, n_rows: int = 240) -> Path:
    """Create a deterministic synthetic credit dataset with positive weights."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["bad", "income", "age", "score", "segment", "sample_w"])
        for i in range(n_rows):
            income = 20000.0 + (i % 30) * 2000.0
            age = 22 + (i % 45)
            score = 450.0 + (i % 40) * 10.0
            segment = ("A", "B", "C", "D")[i % 4]
            # Skewed positive weights for stratification & weighted surrogate checks
            weight = 10.0 if (i % 6 == 0) else 1.0
            risk_signal = (income < 42000.0) and (score < 640.0 or segment in ("A", "B"))
            bad = 1 if (risk_signal and (i % 3 != 0)) or (not risk_signal and (i % 13 == 0)) else 0
            writer.writerow([bad, income, age, score, segment, weight])
    return path


def _sample_wizard_meta() -> dict[str, object]:
    return {
        "filename": "credit.csv",
        "n_rows": 240,
        "n_cols": 6,
        "columns": ("bad", "income", "age", "score", "segment", "sample_w"),
        "types": {
            "bad": "NOMINAL",
            "income": "CONTINUOUS",
            "age": "CONTINUOUS",
            "score": "CONTINUOUS",
            "segment": "NOMINAL",
            "sample_w": "CONTINUOUS",
        },
    }


def _sample_target_profiles() -> dict[str, dict[str, object]]:
    return {
        "bad": {
            "classes": (0, 1),
            "counts": {0: 180, 1: 60},
            "default_interest": 1,
        }
    }


# ---------------------------------------------------------------------------
# 1. Layer L1 & L4 DTOs and Engine Registry Bridge
# ---------------------------------------------------------------------------


def test_l1_phase9_3_dtos_frozen_slotted_and_coordinator_registry(
    qapp: QApplication,
) -> None:
    for cls in (EngineParameterSpecDTO, EngineDescriptorDTO, AutoPruneSummaryDTO):
        assert dataclasses.is_dataclass(cls)
        assert cls.__dataclass_params__.frozen is True
        assert hasattr(cls, "__slots__")

    coord = SessionCoordinator()
    engines = coord.list_engines()
    assert len(engines) >= 4
    assert coord.list_engine_descriptors() == engines

    by_id = {d.engine_id: d for d in engines}
    assert set(by_id) >= {"CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST"}
    assert by_id["CHAID"].supports_pruning is False
    assert by_id["CHAID"].supports_priors is False
    assert by_id["CHAID"].advanced_tabs == ("stopping", "chaid", "costs")
    assert by_id["CHAID_EXHAUSTIVE"].supports_pruning is False
    assert by_id["CRT"].supports_pruning is True
    assert by_id["CRT"].supports_priors is True
    assert by_id["CRT"].supports_cost_sensitive_growth is True
    assert by_id["CRT"].advanced_tabs == ("stopping", "crt", "pruning", "priors", "costs")
    assert by_id["QUEST"].supports_pruning is True
    assert by_id["QUEST"].supports_priors is True
    assert by_id["QUEST"].advanced_tabs == ("stopping", "quest", "pruning", "priors", "costs")

    crt_single = coord.get_engine_descriptor("CRT")
    assert crt_single == by_id["CRT"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        crt_single.supports_pruning = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 2. Dynamic AdvancedOptionsDialog driven by EngineDescriptorDTO
# ---------------------------------------------------------------------------


def test_advanced_options_chaid_vs_exhaustive_dynamic_tabs_and_bonferroni_warn(
    qapp: QApplication,
) -> None:
    coord = SessionCoordinator()
    chaid_desc = coord.get_engine_descriptor("CHAID")
    ex_desc = coord.get_engine_descriptor("CHAID_EXHAUSTIVE")

    # Classic CHAID
    dlg = AdvancedOptionsDialog(
        chaid_desc,
        class_labels=("Default", "Non-Default"),
        has_weight_col=True,
        theme="light",
    )
    assert dlg.tab_ids() == ("stopping", "chaid", "costs")
    assert "pruning" not in dlg.tab_ids()
    assert "priors" not in dlg.tab_ids()

    chk_resplit = dlg.findChild(QCheckBox, "chkAllowSplitMerged")
    chk_bonf = dlg.findChild(QCheckBox, "chkBonferroniAdjust")
    bonf_warn = dlg.findChild(QFrame, "chaidBonferroniWarning")
    cmb_chi2 = dlg.findChild(QComboBox, "comboChaidChi2Method")
    assert chk_resplit is not None and chk_resplit.isEnabled() is True
    assert chk_bonf is not None and chk_bonf.isChecked() is True
    assert bonf_warn is not None and bonf_warn.isHidden() is True
    assert cmb_chi2 is not None

    # Toggle options and verify amber MRM warning appears
    cmb_chi2.setCurrentIndex(cmb_chi2.findData("likelihood_ratio"))
    chk_resplit.setChecked(True)
    chk_bonf.setChecked(False)
    assert bonf_warn.isHidden() is False
    assert bonf_warn.property("severity") == "warn"

    ep = dlg.engine_params()
    assert ep["chi2_method"] == "likelihood_ratio"
    assert ep["allow_split_merged"] is True
    assert ep["bonferroni_adjust"] is False

    # Enable min_parent_size
    chk_mp = dlg.findChild(QCheckBox, "chkMinParentEnabled")
    spin_mp = dlg.findChild(QSpinBox, "spinMinParentSize")
    assert chk_mp is not None and spin_mp is not None
    assert spin_mp.isEnabled() is False
    chk_mp.setChecked(True)
    assert spin_mp.isEnabled() is True
    spin_mp.setValue(120)
    assert dlg.common_params()["min_parent_size"] == 120
    dlg.close()
    dlg.deleteLater()

    # Exhaustive CHAID: allow_split_merged disabled with tooltip, omitted from engine_params
    dlg_ex = AdvancedOptionsDialog(ex_desc, has_weight_col=False, theme="light")
    assert dlg_ex.tab_ids() == ("stopping", "chaid", "costs")
    chk_resplit_ex = dlg_ex.findChild(QCheckBox, "chkAllowSplitMerged")
    assert chk_resplit_ex is not None
    assert chk_resplit_ex.isEnabled() is False
    assert chk_resplit_ex.toolTip().strip() != ""
    assert "allow_split_merged" not in dlg_ex.engine_params()
    spin_w = dlg_ex.findChild(QDoubleSpinBox, "spinMinChildWeight")
    assert spin_w is not None and spin_w.isEnabled() is False
    dlg_ex.close()
    dlg_ex.deleteLater()
    qapp.processEvents()


def test_advanced_options_crt_pruning_priors_costs_and_validation(
    qapp: QApplication,
) -> None:
    coord = SessionCoordinator()
    crt_desc = coord.get_engine_descriptor("CRT")

    dlg = AdvancedOptionsDialog(
        crt_desc,
        class_labels=("Bad", "Good"),
        has_weight_col=True,
        validation_scheme="holdout",
        theme="light",
    )
    assert dlg.tab_ids() == ("stopping", "crt", "pruning", "priors", "costs")

    # C&RT criterion choices
    cmb_crit = dlg.findChild(QComboBox, "comboCrtCriterion")
    assert cmb_crit is not None
    choices = [cmb_crit.itemData(i) for i in range(cmb_crit.count())]
    assert choices == ["gini", "twoing", "ordered_twoing"]
    cmb_crit.setCurrentIndex(cmb_crit.findData("ordered_twoing"))
    assert dlg.engine_params()["criterion"] == "ordered_twoing"

    # Pruning tab: Min Risk (0-SE) vs SE Rule
    chk_auto = dlg.findChild(QCheckBox, "chkAutoPrune")
    rb_min = dlg.findChild(QRadioButton, "rbPruneMinRisk")
    rb_se = dlg.findChild(QRadioButton, "rbPruneSeRule")
    spin_se = dlg.findChild(QDoubleSpinBox, "spinSeMultiplier")
    assert chk_auto is not None and rb_min is not None and rb_se is not None and spin_se is not None
    assert spin_se.isEnabled() is False
    chk_auto.setChecked(True)
    assert rb_se.isChecked() is True
    assert spin_se.isEnabled() is True
    assert "." in spin_se.text() and "," not in spin_se.text()
    rb_min.setChecked(True)
    assert spin_se.isEnabled() is False
    assert dlg.pruning_params() == {"auto_prune": True, "se_multiplier": 0.0}
    rb_se.setChecked(True)
    spin_se.setValue(1.5)
    assert dlg.pruning_params() == {"auto_prune": True, "se_multiplier": 1.5}

    # Costs tab: read-only zero diagonal, Symmetric mirror, Reset, enables Adjust Priors
    tbl_costs = dlg.findChild(QTableWidget, "tblCostMatrix")
    chk_sym = dlg.findChild(QCheckBox, "chkCostsSymmetric")
    btn_reset = dlg.findChild(QPushButton, "btnCostsReset")
    chk_adj = dlg.findChild(QCheckBox, "chkAdjustPriorsByCosts")
    assert tbl_costs is not None and chk_sym is not None and btn_reset is not None and chk_adj is not None
    diag0 = tbl_costs.item(0, 0)
    assert diag0 is not None
    assert not (diag0.flags() & Qt.ItemFlag.ItemIsEditable)
    assert diag0.text() == "0.0000"
    assert chk_adj.isEnabled() is False  # uniform costs initially

    # Symmetric mirror
    chk_sym.setChecked(True)
    tbl_costs.item(0, 1).setText("4.0000")
    assert tbl_costs.item(1, 0).text() == "4.0000"
    assert chk_adj.isEnabled() is True

    # Reset uniform disables adjust_priors_by_costs again
    btn_reset.click()
    assert dlg.cost_matrix() is None
    assert chk_adj.isEnabled() is False

    # Asymmetric cost matrix + Copy Upper -> Lower
    chk_sym.setChecked(False)
    tbl_costs.item(0, 1).setText("5.0000")
    tbl_costs.item(1, 0).setText("1.0000")
    assert dlg.cost_matrix() == ((0.0, 5.0), (1.0, 0.0))
    assert chk_adj.isEnabled() is True
    chk_adj.setChecked(True)

    # Priors tab: Custom validation blocks OK until Normalize to 1.0
    rb_custom = dlg.findChild(QRadioButton, "rbPriorsCustom")
    tbl_priors = dlg.findChild(QTableWidget, "tblCustomPriors")
    btn_norm = dlg.findChild(QPushButton, "btnNormalizePriors")
    btn_box = dlg.findChild(QDialogButtonBox)
    assert rb_custom is not None and tbl_priors is not None and btn_norm is not None and btn_box is not None
    ok_btn = btn_box.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_btn is not None
    assert tbl_priors.isEnabled() is False

    rb_custom.setChecked(True)
    assert tbl_priors.isEnabled() is True
    tbl_priors.item(0, 1).setText("0.80")
    tbl_priors.item(1, 1).setText("0.80")
    assert ok_btn.isEnabled() is False  # sum = 1.60 != 1.0

    btn_norm.click()
    assert ok_btn.isEnabled() is True
    priors_out = dlg.priors_params()
    assert priors_out["priors_mode"] == "custom"
    assert sum(priors_out["priors_vector"]) == pytest.approx(1.0, abs=1e-5)  # type: ignore[arg-type]
    assert priors_out["adjust_priors_by_costs"] is True
    dlg.close()
    dlg.deleteLater()

    # Pruning disabled when validation_scheme == 'none'
    dlg_none = AdvancedOptionsDialog(
        crt_desc, validation_scheme="none", auto_prune=True, theme="light"
    )
    chk_auto_none = dlg_none.findChild(QCheckBox, "chkAutoPrune")
    assert chk_auto_none is not None
    assert chk_auto_none.isEnabled() is False
    assert chk_auto_none.isChecked() is False
    assert chk_auto_none.toolTip().strip() != ""
    assert dlg_none.pruning_params()["auto_prune"] is False
    dlg_none.close()
    dlg_none.deleteLater()
    qapp.processEvents()


def test_advanced_options_quest_and_generic_registered_engine(
    qapp: QApplication,
) -> None:
    coord = SessionCoordinator()
    quest_desc = coord.get_engine_descriptor("QUEST")
    dlg_q = AdvancedOptionsDialog(quest_desc, theme="light")
    assert dlg_q.tab_ids() == ("stopping", "quest", "pruning", "priors", "costs")
    assert set(dlg_q.engine_params()) == {
        "alpha",
        "bonferroni_family",
        "qda_root_restriction",
    }
    dlg_q.close()
    dlg_q.deleteLater()

    # Synthetic post-v1.0 white-box engine descriptor with generic 'engine' tab
    custom_desc = EngineDescriptorDTO(
        engine_id="FUTURE_WB",
        display_name="Future White-Box",
        family="specialized",
        supports_pruning=False,
        supports_priors=False,
        supports_costs=True,
        advanced_tabs=("stopping", "engine", "costs"),
        parameters=(
            EngineParameterSpecDTO(
                name="min_gain", param_type="float", default=0.02,
                min_value=0.0, max_value=1.0, step=0.01, decimals=4,
            ),
            EngineParameterSpecDTO(
                name="mode", param_type="enum", default="fast",
                choices=("fast", "exact"),
            ),
            EngineParameterSpecDTO(
                name="strict_order", param_type="bool", default=True,
            ),
        ),
    )
    dlg_g = AdvancedOptionsDialog(custom_desc, theme="light")
    assert dlg_g.tab_ids() == ("stopping", "engine", "costs")
    assert dlg_g.engine_params() == {
        "min_gain": pytest.approx(0.02),
        "mode": "fast",
        "strict_order": True,
    }
    dlg_g.close()
    dlg_g.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 3. ValidationStep stratify_by gating
# ---------------------------------------------------------------------------


def test_validation_step_stratify_by_requires_weight_column(
    qapp: QApplication,
) -> None:
    wiz = ModelWizard(
        _sample_wizard_meta(),
        target_profiles=_sample_target_profiles(),
        weight_validator=lambda col: col == "sample_w",
        theme="light",
    )
    val_step = wiz.page_validation
    cmb_strat = val_step.findChild(QComboBox, "comboStratifyBy")
    assert cmb_strat is not None

    # Without weight column: disabled, defaults to 'count'
    assert cmb_strat.isEnabled() is False
    assert val_step.stratify_by() == "count"
    assert cmb_strat.toolTip().strip() != ""

    # Activate weight column via dataset context (Step 2 -> Step 4 sync)
    val_step.set_dataset_context(n_rows=240, minority_class_count=60, has_weight_col=True)
    assert cmb_strat.isEnabled() is True
    val_step.set_stratify_by("weight")
    assert val_step.stratify_by() == "weight"

    # Switching validation_scheme to 'none' disables stratify_by and resets to 'count'
    val_step.set_validation_scheme("none")
    assert cmb_strat.isEnabled() is False
    assert val_step.stratify_by() == "count"

    # Back to CV with weight: enabled again
    val_step.set_validation_scheme("cv")
    assert cmb_strat.isEnabled() is True
    val_step.set_stratify_by("weight")
    assert wiz.build_wizard_spec()["stratify_by"] == "weight"
    wiz.close()
    wiz.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 4. E2E WorkbenchShell + SessionCoordinator + SummaryPanelV2
# ---------------------------------------------------------------------------


def test_e2e_crt_twoing_costs_priors_grow_and_prune_and_summary(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_weighted_credit_csv(tmp_path / "weighted_credit.csv")
    settings = QSettings(str(tmp_path / "shell_p93.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        tid = coord.open_dataset(str(csv_path), tree_name="CRT Base")
        base_spec: dict[str, object] = {
            "engine": "CRT",
            "target": "bad",
            "target_type": "BINARY",
            "spec": {
                "income": "CONTINUOUS",
                "age": "CONTINUOUS",
                "score": "CONTINUOUS",
                "segment": "NOMINAL",
            },
            "predictors": ["income", "age", "score", "segment"],
            "target_class": 1,
            "class_labels": {1: "Bad", 0: "Good"},
            "weight_col": "sample_w",
            "scheme": "holdout",
            "train_frac": 0.70,
            "seed": 42,
            "stratify_by": "count",
            "max_depth": 4,
            "min_child_size": 10,
            "engine_params": {"criterion": "gini", "max_surrogates": 2},
            "apply_jeffreys": True,
            "pd_floor": 0.0005,
        }
        shell.run_wizard_spec(tid, base_spec)
        fp_base = coord.get_tree_snapshot(tid).stamp.params_fingerprint

        # Train Phase 9.3 full feature bundle: Twoing + cost_matrix + custom priors +
        # adjust_priors_by_costs + min_parent_size + stratify_by='weight' + Grow & Prune (1-SE)
        tid_adv = coord.create_tree_session("CRT Advanced 1-SE")
        adv_spec = {
            **base_spec,
            "stratify_by": "weight",
            "min_parent_size": 30,
            "cost_matrix": ((0.0, 5.0), (1.0, 0.0)),
            "priors": (0.30, 0.70),
            "priors_mode": "custom",
            "priors_vector": (0.30, 0.70),
            "adjust_priors_by_costs": True,
            "auto_prune": True,
            "se_multiplier": 1.0,
            "engine_params": {"criterion": "twoing", "max_surrogates": 2},
        }
        shell.run_wizard_spec(tid_adv, adv_spec)
        snap_adv = coord.get_tree_snapshot(tid_adv)
        assert snap_adv.stamp.params_fingerprint != fp_base

        # SummaryPanelV2 renders all Phase 9.3 fields cleanly
        sum_panel = shell.workspace.summary_panel
        assert isinstance(sum_panel, SummaryPanelV2)
        report_txt = sum_panel.report_text()
        assert "Twoing" in report_txt
        assert "Min Parent Size" in report_txt and "30" in report_txt
        assert "Class Priors" in report_txt and "adjusted by costs" in report_txt
        assert "Cost Matrix" in report_txt and "SHA-256" in report_txt
        assert "Auto-Prune Rule" in report_txt and "1-SE" in report_txt
        assert "Sample weight" in report_txt
        assert "Weight Balance" in report_txt

        # CHAID with Likelihood Ratio G2 + Bonferroni disabled renders MRM warning
        tid_ch = coord.create_tree_session("CHAID G2 NoBonf")
        ch_spec = {
            **base_spec,
            "engine": "CHAID",
            "engine_params": {
                "alpha_merge": 0.05,
                "alpha_split": 0.05,
                "chi2_method": "likelihood_ratio",
                "allow_split_merged": True,
                "bonferroni_adjust": False,
            },
        }
        shell.run_wizard_spec(tid_ch, ch_spec)
        ch_report = shell.workspace.summary_panel.report_text()
        assert "Likelihood Ratio" in ch_report
        assert "Bonferroni Warning" in ch_report
        assert "MRM Warnings" in ch_report
    finally:
        shell.undo_stack.clear()
        shell.close()
        shell.deleteLater()
        qapp.processEvents()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 5. Grow Tree and Prune (1-SE) ActionPolicy, PruneDialog & QUndoStack
# ---------------------------------------------------------------------------


def test_grow_and_prune_action_gating_and_reversible_execution(
    qapp: QApplication, tmp_path: Path
) -> None:
    prev_lang = get_language()
    set_language("en")
    csv_path = _write_weighted_credit_csv(tmp_path / "prune_gate.csv")
    settings = QSettings(str(tmp_path / "shell_prune.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        reg = shell.action_registry
        assert "act_grow_and_prune" in reg

        # Declarative policy checks
        base_ctx = ActionContext(
            flow_state="TRAINED",
            active_sample="Training",
            governance_mode="BANKING",
            selection_state="NONE",
            busy=False,
            has_oos=True,
            has_cv=False,
            has_oot=False,
            is_dirty=False,
            has_saved_path=False,
            can_undo=False,
            can_redo=False,
            manual_overrides_count=0,
            target_type="binary",
            validation_scheme="holdout",
            supports_pruning=False,
        )
        vis, en, tip = ActionPolicy.evaluate("act_grow_and_prune", base_ctx)
        assert vis is True and en is False and tip is not None

        ctx_crt_none = dataclasses.replace(
            base_ctx, supports_pruning=True, validation_scheme="none", has_oos=False
        )
        vis2, en2, tip2 = ActionPolicy.evaluate("act_grow_and_prune", ctx_crt_none)
        assert vis2 is True and en2 is False and tip2 is not None

        ctx_crt_ok = dataclasses.replace(base_ctx, supports_pruning=True)
        vis3, en3, _tip3 = ActionPolicy.evaluate("act_grow_and_prune", ctx_crt_ok)
        assert vis3 is True and en3 is True

        # Live shell: CHAID disables act_grow_and_prune and PruneDialog auto-prune button
        tid = coord.open_dataset(str(csv_path), tree_name="CHAID Tree")
        common_spec: dict[str, object] = {
            "engine": "CHAID",
            "target": "bad",
            "target_type": "BINARY",
            "spec": {"income": "CONTINUOUS", "score": "CONTINUOUS", "segment": "NOMINAL"},
            "predictors": ["income", "score", "segment"],
            "target_class": 1,
            "class_labels": {1: "Bad", 0: "Good"},
            "scheme": "holdout",
            "train_frac": 0.70,
            "seed": 42,
            "max_depth": 4,
            "min_child_size": 10,
            "apply_jeffreys": True,
            "pd_floor": 0.0005,
        }
        shell.run_wizard_spec(tid, common_spec)
        assert reg["act_grow_and_prune"].isEnabled() is False
        dlg_ch = PruneDialog(coord, tree_id=tid, theme="light")
        btn_auto_ch = dlg_ch.findChild(QPushButton, "btnAutoPruneSe")
        assert btn_auto_ch is not None and btn_auto_ch.isEnabled() is False
        dlg_ch.close()
        dlg_ch.deleteLater()

        # Live shell: CRT with scheme='none' disables act_grow_and_prune
        tid_none = coord.create_tree_session("CRT Unvalidated")
        shell.run_wizard_spec(tid_none, {**common_spec, "engine": "CRT", "scheme": "none"})
        coord.select_active_tree(tid_none)
        assert reg["act_grow_and_prune"].isEnabled() is False

        # Live shell: CRT with holdout enables act_grow_and_prune & runs reversibly
        tid_crt = coord.create_tree_session("CRT Holdout")
        shell.run_wizard_spec(tid_crt, {**common_spec, "engine": "CRT", "scheme": "holdout"})
        coord.select_active_tree(tid_crt)
        assert reg["act_grow_and_prune"].isEnabled() is True

        dlg_crt = PruneDialog(coord, tree_id=tid_crt, theme="light")
        btn_auto_crt = dlg_crt.findChild(QPushButton, "btnAutoPruneSe")
        assert btn_auto_crt is not None and btn_auto_crt.isEnabled() is True
        dlg_crt.close()
        dlg_crt.deleteLater()

        assert open_grow_and_prune_dialog(shell, se_multiplier=1.0, modal=False) is True
        assert shell.undo_stack.canUndo() is True
        assert "Auto-Prune Rule" in shell.workspace.summary_panel.report_text()
        shell.undo_stack.undo()
        assert coord.get_prune_alpha(tid_crt) == pytest.approx(0.0)
    finally:
        shell.undo_stack.clear()
        shell.close()
        shell.deleteLater()
        qapp.processEvents()
        set_language(prev_lang)


# ---------------------------------------------------------------------------
# 6. Static AST, Clean Room, Line Budgets, 47 SVGs & i18n Parity
# ---------------------------------------------------------------------------


def test_phase9_3_static_guardrails_budgets_and_i18n_parity() -> None:
    hex_re = re.compile(r"#[0-9A-Fa-f]{6}\b")
    theme_light_re = re.compile(r'theme\s*=\s*["\']light["\']')
    banned = {"backend_v3", "numpy", "pandas", "scipy"}

    for fname in (
        "_advanced_tabs.py",
        "advanced_options_dialog.py",
        "validation_step.py",
        "governance_step.py",
        "model_wizard.py",
        "prune_dialog_v2.py",
        "summary_panel_v2.py",
        "action_registry.py",
        "_shell_menus.py",
        "_shell_mrm_wiring.py",
        "_shell_wiring.py",
    ):
        path = REPO_ROOT / "frontend_v3" / fname
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM in {fname}"
        assert b"\r\n" not in raw, f"CRLF in {fname}"
        text = raw.decode("utf-8")
        assert not hex_re.search(text), f"Inline hex in {fname}"
        assert not theme_light_re.search(text), f"Hardcoded theme='light' in {fname}"

        tree = ast.parse(text, filename=fname)
        for node in ast.walk(tree):
            assert not isinstance(node, ast.Assert), f"Production assert in {fname}:{node.lineno}"
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in banned, f"Banned import {alias.name} in {fname}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in banned, f"Banned import {node.module} in {fname}"

    # Line budgets
    for fname, budget in (
        ("workbench_shell.py", 550),
        ("_shell_workspace.py", 500),
        ("_shell_menus.py", 545),
    ):
        n_lines = len((REPO_ROOT / "frontend_v3" / fname).read_text(encoding="utf-8").splitlines())
        assert n_lines <= budget, f"{fname} exceeded budget: {n_lines} > {budget}"

    # Exact 47 SVGs
    svgs = list((REPO_ROOT / "frontend_v3" / "resources" / "icons").glob("*.svg"))
    assert len(svgs) == 47

    # Exact EN == ES i18n parity
    assert set(_STRINGS["en"]) == set(_STRINGS["es"])
    assert len(_STRINGS["en"]) == len(_STRINGS["es"])
