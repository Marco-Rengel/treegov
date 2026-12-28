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

from treegov.gui._shell_mrm_wiring import open_grow_and_prune_dialog
from treegov.gui.action_registry import ActionPolicy
from treegov.gui.advanced_options_dialog import AdvancedOptionsDialog
from treegov.gui.i18n import _STRINGS, get_language, set_language
from treegov.gui.model_wizard import ModelWizard
from treegov.gui.prune_dialog import PruneDialog
from treegov.gui.session_coordinator import SessionCoordinator
from treegov.gui.summary_panel import SummaryPanelV2
from treegov.gui.view_models import (
    ActionContext,
    AutoPruneSummaryDTO,
    EngineDescriptorDTO,
    EngineParameterSpecDTO,
)
from treegov.gui.workbench_shell import WorkbenchShell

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
    banned = {"treegov.core", "numpy", "pandas", "scipy"}

    for fname in (
        "_advanced_tabs.py",
        "advanced_options_dialog.py",
        "validation_step.py",
        "governance_step.py",
        "model_wizard.py",
        "prune_dialog.py",
        "summary_panel.py",
        "action_registry.py",
        "_shell_menus.py",
        "_shell_mrm_wiring.py",
        "_shell_wiring.py",
    ):
        path = REPO_ROOT / "treegov" / "gui" / fname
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
                    assert alias.name.split(".")[0] not in banned and not (
                        alias.name == "treegov.core" or alias.name.startswith("treegov.core.")
                    ), f"Banned import {alias.name} in {fname}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in banned and not (
                    node.module == "treegov.core" or node.module.startswith("treegov.core.")
                ), f"Banned import {node.module} in {fname}"

    # Line budgets
    for fname, budget in (
        ("workbench_shell.py", 550),
        ("_shell_workspace.py", 500),
        ("_shell_menus.py", 545),
    ):
        n_lines = len((REPO_ROOT / "treegov" / "gui" / fname).read_text(encoding="utf-8").splitlines())
        assert n_lines <= budget, f"{fname} exceeded budget: {n_lines} > {budget}"

    # Exact 47 SVGs
    svgs = list((REPO_ROOT / "treegov" / "gui" / "resources" / "icons").glob("*.svg"))
    assert len(svgs) == 47

    # Exact EN == ES i18n parity
    assert set(_STRINGS["en"]) == set(_STRINGS["es"])
    assert len(_STRINGS["en"]) == len(_STRINGS["es"])


# ---------------------------------------------------------------------------
# 7. Phase 9.3D (DEC-72) — Live MRM Audit Hardening & Workbench Polish
# ---------------------------------------------------------------------------


def _write_imbalanced_credit_csv(path: Path, *, n_rows: int = 240) -> Path:
    """Create an imbalanced (<15% event rate) dataset where CCP alpha=0 collapses to 1 leaf."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["bad", "income", "score", "segment"])
        for i in range(n_rows):
            income = 20000.0 + (i % 25) * 2000.0
            score = 500.0 + (i % 30) * 10.0
            segment = ("A", "B", "C")[i % 3]
            bad = 1 if (income < 32000.0 and i % 4 == 0) else (1 if i % 29 == 0 else 0)
            writer.writerow([bad, income, score, segment])
    return path


def test_dec72_summary_section4_hydration_unprune_undo_and_status(
    qapp: QApplication, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QLabel

    from treegov.gui._shell_mrm_wiring import open_prune_dialog
    from treegov.gui.i18n import tr

    prev_lang = get_language()
    set_language("en")
    csv_path = _write_imbalanced_credit_csv(tmp_path / "imbal.csv")
    settings = QSettings(str(tmp_path / "shell_dec72_sum.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        tid = coord.open_dataset(str(csv_path), tree_name="Imbal CRT")
        base_spec: dict[str, object] = {
            "engine": "CRT",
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
            "min_parent_size": 24,
            "min_child_size": 10,
            "apply_jeffreys": True,
            "pd_floor": 0.0005,
        }
        shell.run_wizard_spec(tid, base_spec)
        full_nodes = len(coord.get_tree_snapshot(tid).nodes)
        assert full_nodes > 1

        # BUG-01: SummaryPanelV2 Section 4 displays live OOS metrics & Section 3 displays min_parent_size
        rep_after_train = shell.workspace.summary_panel.report_text()
        assert tr("v2p_sum_rpt_no_metrics") not in rep_after_train
        assert "Gini" in rep_after_train
        assert "Brier" in rep_after_train
        assert "Min Parent Size" in rep_after_train and "24" in rep_after_train

        # PruneDialog shows base T_0 row, imbalanced collapse banner, and never '-0.0000'
        dlg = open_prune_dialog(shell, modal=False)
        assert isinstance(dlg, PruneDialog)
        assert "Unpruned" in dlg.table.item(0, 0).text()
        for r in range(dlg.table.rowCount()):
            assert "-0.0000" not in dlg.table.item(r, 0).text()
        note_lbl = dlg.findChild(QLabel, "pruneImbalancedNote")
        assert note_lbl is not None and not note_lbl.isHidden()

        # Apply Auto-Prune from PruneDialog -> status bar reports real node count (never 0)
        dlg._btn_auto_prune.click()
        status_msg = shell.statusBar().currentMessage()
        assert "(0 nodes)" not in status_msg and "(0 nodos)" not in status_msg
        assert coord.is_stale_eval(tid) is False

        # Section 4 stays hydrated with fresh OOS metrics immediately after auto_prune
        rep_after_ap = shell.workspace.summary_panel.report_text()
        assert tr("v2p_sum_rpt_no_metrics") not in rep_after_ap
        assert "Brier" in rep_after_ap

        # Ctrl+Z undo restores exact full unpruned tree even when alpha_k == 0.0
        assert shell.undo_stack.canUndo() is True
        shell.undo_stack.undo()
        assert coord.is_pruned(tid) is False
        assert len(coord.get_tree_snapshot(tid).nodes) == full_nodes

        # Manual prune at alpha=0.0 then restore via base T_0 row in PruneDialog
        dlg2 = open_prune_dialog(shell, modal=False)
        assert isinstance(dlg2, PruneDialog)
        dlg2.table.selectRow(dlg2.table.rowCount() - 1)
        dlg2._btn_apply.click()
        assert coord.is_pruned(tid) is True
        assert len(coord.get_tree_snapshot(tid).nodes) < full_nodes

        dlg3 = open_prune_dialog(shell, modal=False)
        assert isinstance(dlg3, PruneDialog)
        dlg3.table.selectRow(0)  # base T_0 Unpruned row
        dlg3._btn_apply.click()
        assert coord.is_pruned(tid) is False
        assert len(coord.get_tree_snapshot(tid).nodes) == full_nodes

        # K-Fold CV summary Section 4 hydrates mean ± std metrics cleanly
        tid_cv = coord.create_tree_session("CV Tree")
        shell.run_wizard_spec(tid_cv, {**base_spec, "scheme": "cv", "k": 3})
        rep_cv = shell.workspace.summary_panel.report_text()
        assert tr("v2p_sum_rpt_no_metrics") not in rep_cv
        assert "±" in rep_cv
    finally:
        shell.undo_stack.clear()
        shell.close()
        shell.deleteLater()
        qapp.processEvents()
        set_language(prev_lang)


def test_dec72_new_tree_ghost_free_identity_and_global_sample_combo(
    qapp: QApplication, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QGraphicsTextItem, QLabel, QToolBar

    prev_lang = get_language()
    set_language("en")
    csv_path = _write_weighted_credit_csv(tmp_path / "identity.csv")
    settings = QSettings(str(tmp_path / "shell_dec72_id.ini"), QSettings.Format.IniFormat)
    coord = SessionCoordinator()
    shell = WorkbenchShell(coord, settings=settings, theme="light")
    try:
        shell.show()
        qapp.processEvents()

        # 1. act_new_tree is the first action of the Tree menu
        tree_menu = shell.top_level_menus[3]
        assert tree_menu.objectName() == "menu_tree"
        menu_actions = tree_menu.actions()
        assert menu_actions[0].objectName() == "act_new_tree"
        assert menu_actions[1].isSeparator() is True

        # 2. Compact tree tabs (documentMode + <=26px) & global sampleToolbarCombo
        assert shell.workspace.tree_tabs.documentMode() is True
        assert shell.workspace.tree_tabs.maximumHeight() <= 26
        proj_tb = shell.findChild(QToolBar, "projectToolbar")
        tree_tb = shell.findChild(QToolBar, "treeCanvasToolbar")
        assert proj_tb is not None and tree_tb is not None
        sample_cb = proj_tb.findChild(QComboBox, "sampleToolbarCombo")
        assert sample_cb is not None
        assert tree_tb.findChild(QComboBox, "sampleToolbarCombo") is None

        # 3. Train initial tree and verify ghost-free New Tree... Cancel & Finish
        tid1 = coord.open_dataset(str(csv_path), tree_name="Tree 1")
        spec_crt: dict[str, object] = {
            "engine": "CRT",
            "target": "bad",
            "target_type": "BINARY",
            "spec": {"income": "CONTINUOUS", "age": "CONTINUOUS", "score": "CONTINUOUS"},
            "predictors": ["income", "age", "score"],
            "target_class": 1,
            "class_labels": {1: "Bad", 0: "Good"},
            "scheme": "holdout",
            "train_frac": 0.70,
            "seed": 42,
            "max_depth": 3,
            "min_child_size": 10,
            "engine_params": {"criterion": "twoing"},
            "apply_jeffreys": True,
            "pd_floor": 0.0005,
        }
        shell.run_wizard_spec(tid1, spec_crt)
        assert len(coord.list_tree_summaries()) == 1

        # Trigger New Tree -> opens ModelWizard without creating a ghost tab
        shell._on_new_tree()
        assert len(coord.list_tree_summaries()) == 1
        wiz = shell._active_wizard
        assert isinstance(wiz, ModelWizard)
        # Cancel creates zero ghost tabs
        wiz.reject()
        qapp.processEvents()
        assert len(coord.list_tree_summaries()) == 1

        # Trigger New Tree -> Finish creates Tree 2 atomically and trains Ex-CHAID
        shell._on_new_tree()
        wiz2 = shell._active_wizard
        assert isinstance(wiz2, ModelWizard)
        wiz2.finished_with_spec.emit(
            {
                **spec_crt,
                "engine": "CHAID_EXHAUSTIVE",
                "engine_params": {"chi2_method": "likelihood_ratio"},
            }
        )
        wiz2.accept()
        qapp.processEvents()
        summaries = coord.list_tree_summaries()
        assert len(summaries) == 2

        # 4. Algorithm identity synchronized in ProjectExplorer, PropertiesHUD, and TreeCanvas
        exp_item_1 = shell.project_explorer.item_for_tree(tid1)
        tid2 = summaries[1].tree_id
        exp_item_2 = shell.project_explorer.item_for_tree(tid2)
        assert exp_item_1 is not None and "· C&RT [B]" in exp_item_1.text()
        assert exp_item_2 is not None and "· Ex-CHAID [B]" in exp_item_2.text()

        hud_eng = shell.properties_hud.findChild(QLabel, "hudEngineValue")
        assert hud_eng is not None
        assert "Ex-CHAID (G²)" in hud_eng.text()

        coord.select_active_tree(tid1)
        shell._sync_from_coordinator()
        assert "C&RT (Twoing)" in hud_eng.text()

        # TreeCanvas banner includes compact engine label
        canvas_texts = [
            it.toPlainText()
            for it in shell.workspace.tree_canvas._scene.items()
            if isinstance(it, QGraphicsTextItem)
        ]
        assert any("bad (Bad) · C&RT —" in txt for txt in canvas_texts)

        # Sample combo stays visible across all 5 analytical subtabs
        for sub_idx in range(5):
            shell.workspace.select_subtab(sub_idx)
            qapp.processEvents()
            assert sample_cb.isVisible() is True
    finally:
        shell.close()
        shell.deleteLater()
        qapp.processEvents()
        set_language(prev_lang)


def test_dec72_node_item_predicted_class_highlight_uniform_and_asymmetric(
    qapp: QApplication,
) -> None:
    from PySide6.QtGui import QImage, QPainter

    from treegov.gui.node_item import NODE_H, NODE_W, NodeItem
    from treegov.gui.view_models import NodeViewDTO

    def _render_row_colors(predicted: str, mode: str) -> tuple[str, str]:
        nd = NodeViewDTO(
            node_id=1, parent_id=0, depth=1, child_ids=(), is_leaf=True,
            n=100, pct_total=0.5, n_events=(20, 80), w_events=(20.0, 80.0),
            event_rates=(0.20, 0.80), class_labels=("Bad", "Good"),
            target_class_index=0, predicted_class=predicted,
            gini_impurity=0.32, split_feature=None, split_stat_label=None,
            edge_label_from_parent="<= 500", leaf_reason="max_depth",
            sample_n=None, sample_event_rate=None, is_pruned_override=False,
        )
        item = NodeItem(nd, governance_mode="BANKING", display_mode=mode, theme="light")
        img = QImage(int(NODE_W), int(NODE_H), QImage.Format.Format_ARGB32)
        p = QPainter(img)
        item.paint(p, None, None)
        p.end()
        if mode == "chart":
            # Chart rows start at HEADER_H + 6 = 28, step ~18: row 0 ~34, row 1 ~52 (x=212 is right margin)
            return img.pixelColor(212, 34).name().upper(), img.pixelColor(212, 52).name().upper()
        # Table / Both: body_top = 36, row_h = 13..15 -> row 0 at y=42, row 1 at y=55 (x=108 is blank between cols)
        return img.pixelColor(108, 42).name().upper(), img.pixelColor(108, 55).name().upper()

    for disp_mode in ("both", "table", "chart"):
        # Uniform costs -> modal class "Good" (row 1) highlighted, row 0 stays pure white
        r0_u, r1_u = _render_row_colors("Good", disp_mode)
        assert r0_u == "#FFFFFF" and r1_u != "#FFFFFF"
        # Asymmetric costs (DEC-68) -> Bayes predicted class "Bad" (row 0) highlighted, row 1 stays white
        r0_a, r1_a = _render_row_colors("Bad", disp_mode)
        assert r0_a != "#FFFFFF" and r1_a == "#FFFFFF"


def test_dec72_advanced_options_escaping_spinboxes_headers_and_step5_summary(
    qapp: QApplication,
) -> None:
    from PySide6.QtWidgets import QLabel

    from treegov.gui.i18n import tr

    prev_lang = get_language()
    set_language("en")
    coord = SessionCoordinator()
    crt_desc = coord.get_engine_descriptor("CRT")
    dlg = AdvancedOptionsDialog(
        crt_desc,
        class_labels=("Bad", "Good"),
        has_weight_col=True,
        validation_scheme="holdout",
        theme="light",
    )
    try:
        # 1. Qt mnemonic escaping for C&RT tab and Grow & Prune checkbox
        crt_idx = dlg.tab_ids().index("crt")
        assert dlg.tab_widget.tabText(crt_idx) == "C&&RT"
        chk_auto = dlg.findChild(QCheckBox, "chkAutoPrune")
        assert chk_auto is not None
        assert "Grow && Prune" in chk_auto.text()

        # Calm accurate MRM wording on dlg_edit_trained_body (EN & ES)
        assert "SHA-256" in tr("dlg_edit_trained_body", "en")
        assert "retrain" in tr("dlg_edit_trained_body", "en").lower()
        assert "SHA-256" in tr("dlg_edit_trained_body", "es")
        assert "reentrenar" in tr("dlg_edit_trained_body", "es").lower()

        # 2. CostsTab: explicit Actual/Predicted headers, example note, single-click QDoubleSpinBox
        tbl_costs = dlg.findChild(QTableWidget, "tblCostMatrix")
        lbl_ex = dlg.findChild(QLabel, "lblCostsExampleNote")
        assert tbl_costs is not None and lbl_ex is not None
        assert tbl_costs.verticalHeaderItem(0).text() == "Actual: Bad"
        assert tbl_costs.horizontalHeaderItem(1).text() == "Predicted: Good"
        assert "Bad" in lbl_ex.text() and "Good" in lbl_ex.text()
        assert tbl_costs.cellWidget(0, 0) is None
        sp_01 = tbl_costs.cellWidget(0, 1)
        sp_10 = tbl_costs.cellWidget(1, 0)
        assert isinstance(sp_01, QDoubleSpinBox) and isinstance(sp_10, QDoubleSpinBox)

        # 3. PriorsTab: single-click QDoubleSpinBox + conditional disabled hint
        tbl_priors = dlg.findChild(QTableWidget, "tblCustomPriors")
        lbl_hint = dlg.findChild(QLabel, "lblAdjustPriorsHint")
        rb_custom = dlg.findChild(QRadioButton, "rbPriorsCustom")
        assert tbl_priors is not None and lbl_hint is not None and rb_custom is not None
        sp_p0 = tbl_priors.cellWidget(0, 1)
        assert isinstance(sp_p0, QDoubleSpinBox)
        assert sp_p0.isEnabled() is False
        assert not lbl_hint.isHidden()  # visible when costs are uniform

        # Editing cost spinbox hides disabled hint & enables Adjust Priors
        sp_01.setValue(5.0)
        assert dlg.cost_matrix() == ((0.0, 5.0), (1.0, 0.0))
        assert lbl_hint.isHidden() is True

        rb_custom.setChecked(True)
        assert sp_p0.isEnabled() is True

        # Switch to Spanish and verify Real:/Predicho: headers & Crecer y Podar
        set_language("es")
        dlg.retranslate_ui()
        assert "Crecer y Podar" in chk_auto.text()
        assert tbl_costs.verticalHeaderItem(0).text() == "Real: Bad"
        assert tbl_costs.horizontalHeaderItem(1).text() == "Predicho: Good"

        # 4. Step 5 GovernanceStep summary separates Stopping & localized Advanced row
        set_language("en")
        wiz = ModelWizard(
            _sample_wizard_meta(),
            target_profiles=_sample_target_profiles(),
            theme="light",
        )
        gov = wiz.page_governance
        assert gov._sum_vals["advanced"].text() == "Default"
        gov._min_parent_size = 40
        gov._auto_prune = True
        gov._se_multiplier = 1.5
        gov._priors_mode = "equal"
        gov._cost_matrix = ((0.0, 5.0), (1.0, 0.0))
        gov._adjust_priors_by_costs = True
        gov._render_summary()
        stop_txt = gov._sum_vals["stopping"].text()
        adv_txt = gov._sum_vals["advanced"].text()
        assert "min_parent_size=40" in stop_txt
        assert "costs=" not in stop_txt and "auto_prune=" not in stop_txt
        assert "Auto-Prune (1.50-SE)" in adv_txt
        assert "Equal priors (1/K) + cost-adjusted" in adv_txt
        assert "Custom costs" in adv_txt

        # Switch to Spanish and verify 100% localization (zero raw English tokens)
        set_language("es")
        gov.retranslate_ui()
        assert gov._sum_caps["advanced"].text() == "Avanzado:"
        adv_es = gov._sum_vals["advanced"].text()
        assert "Auto-Poda (1.50-SE)" in adv_es
        assert "Priors iguales (1/K) + ajustados por costos" in adv_es
        assert "Costos personalizados" in adv_es
        assert "costs=custom" not in adv_es and "auto_prune" not in adv_es
        wiz.close()
        wiz.deleteLater()
    finally:
        dlg.close()
        dlg.deleteLater()
        qapp.processEvents()
        set_language(prev_lang)


def test_dec72_polish_four_ux_refinements(
    qapp: QApplication, tmp_path: Path
) -> None:
    """DEC-72 polish: Step 5 sizing, NoButtons tables, GainsRisks combo/subtab, untrained slot & menu."""
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import (
        QAbstractSpinBox,
        QComboBox,
        QLabel,
        QLineEdit,
        QSizePolicy,
    )

    from treegov.gui.gains_risks_panel import GainsRisksPanelV2
    from treegov.gui.workbench_shell import WorkbenchShell

    prev_lang = get_language()
    set_language("en")

    # 1. Step 5 summary card unconstrained Preferred vertical sizing & word wrap on all values
    wiz = ModelWizard(
        _sample_wizard_meta(),
        target_profiles=_sample_target_profiles(),
        theme="light",
    )
    gov = wiz.page_governance
    assert gov._summary_card.sizePolicy().verticalPolicy() == QSizePolicy.Policy.Preferred
    assert gov._summary_card.maximumHeight() > 100_000
    assert gov._summary_card.sizeHint().height() > 0
    for val_lbl in gov._sum_vals.values():
        assert val_lbl.wordWrap() is True
        assert val_lbl.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding
        assert val_lbl.sizePolicy().verticalPolicy() == QSizePolicy.Policy.Preferred
    wiz.close()
    wiz.deleteLater()

    # 2. CostsTab & PriorsTab: 34px rows, NoButtons framed right-aligned spinboxes, Prior col >= 150
    coord = SessionCoordinator()
    crt_desc = coord.get_engine_descriptor("CRT")
    dlg = AdvancedOptionsDialog(
        crt_desc,
        class_labels=("Bad", "Good"),
        has_weight_col=True,
        validation_scheme="holdout",
        theme="light",
    )
    tbl_costs = dlg.findChild(QTableWidget, "tblCostMatrix")
    tbl_priors = dlg.findChild(QTableWidget, "tblCustomPriors")
    assert tbl_costs is not None and tbl_priors is not None
    assert tbl_costs.verticalHeader().defaultSectionSize() == 34
    assert tbl_costs.verticalHeader().minimumSectionSize() == 32
    assert tbl_priors.verticalHeader().defaultSectionSize() == 34
    assert tbl_priors.verticalHeader().minimumSectionSize() == 32
    assert tbl_priors.columnWidth(1) >= 150

    sp_cost = tbl_costs.cellWidget(0, 1)
    sp_prior = tbl_priors.cellWidget(0, 1)
    assert isinstance(sp_cost, QDoubleSpinBox) and isinstance(sp_prior, QDoubleSpinBox)
    for sp in (sp_cost, sp_prior):
        assert sp.buttonSymbols() == QAbstractSpinBox.ButtonSymbols.NoButtons
        assert sp.hasFrame() is True
        assert bool(sp.alignment() & Qt.AlignmentFlag.AlignRight)
    dlg.close()
    dlg.deleteLater()

    # 3. GainsRisksPanelV2: concise non-truncating Charts subtab & AdjustToContents sort combo
    panel = GainsRisksPanelV2(theme="light")
    assert panel._combo_gains_sort.sizeAdjustPolicy() == QComboBox.SizeAdjustPolicy.AdjustToContents
    assert panel._sub_buttons[1].text() == "Charts (Lift · KS · ROC)"
    set_language("es")
    panel.retranslate_ui()
    assert panel._sub_buttons[1].text() == "Gráficos (Lift · KS · ROC)"
    panel.close()
    panel.deleteLater()

    # 4. ProjectExplorer (untrained)/(sin entrenar) on DATA_LOADED + consistent BANKING top menu
    csv_path = _write_weighted_credit_csv(tmp_path / "polish_credit.csv")
    settings = QSettings(str(tmp_path / "polish_shell.ini"), QSettings.Format.IniFormat)
    set_language("en")
    shell = WorkbenchShell(coordinator=coord, settings=settings, theme="light")
    try:
        # Startup in default BANKING mode shows Validation & MRM (never Analysis)
        assert shell.top_level_menus[4].title() == "Validation && MRM"

        tid = coord.open_dataset(str(csv_path), tree_name="Tree 1")
        qapp.processEvents()
        item = shell.project_explorer.item_for_tree(tid)
        assert item is not None
        assert item.text() == "Tree 1 (untrained)"
        assert shell.top_level_menus[4].title() == "Validation && MRM"

        # Inline rename on an untrained slot preserves (untrained)
        editor = QLineEdit("Credit Slot")
        shell.project_explorer.delegate.setModelData(
            editor, shell.project_explorer.item_model, item.index()
        )
        item_renamed = shell.project_explorer.item_for_tree(tid)
        assert item_renamed is not None
        assert item_renamed.text() == "Credit Slot (untrained)"

        # Spanish localization on DATA_LOADED slot and top menu
        shell.set_language_code("es")
        qapp.processEvents()
        item_es = shell.project_explorer.item_for_tree(tid)
        assert item_es is not None
        assert item_es.text() == "Credit Slot (sin entrenar)"
        assert shell.top_level_menus[4].title() == "Validación y MRM"

        # Switching to RESEARCH mode switches menu 5 to Análisis / Analysis
        shell.set_governance_mode("RESEARCH")
        assert shell.top_level_menus[4].title() == "Análisis"
        shell.set_language_code("en")
        assert shell.top_level_menus[4].title() == "Analysis"
    finally:
        shell.close()
        shell.deleteLater()
        qapp.processEvents()
        set_language(prev_lang)


def test_hotfix_costs_priors_spinbox_geometry_and_keyboard_typing(
    qapp: QApplication,
) -> None:
    """Qt6 Windows hotfix: zero-margin NoButtons QDoubleSpinBox preserves lineEdit rect & typing."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from treegov.gui.theme import apply_palette, apply_theme, clear_stylesheet_cache

    prev_lang = get_language()
    set_language("en")
    qapp.setStyle("Fusion")
    try:
        for theme in ("light", "dark"):
            clear_stylesheet_cache()
            apply_theme(theme, qapp)
            apply_palette(theme, qapp)
            dlg = AdvancedOptionsDialog(
                "CRT",
                class_labels=("Bad", "Good"),
                has_weight_col=True,
                validation_scheme="holdout",
                theme=theme,
            )
            try:
                dlg.show()
                qapp.processEvents()

                # Switch to Costs tab and inspect every off-diagonal QDoubleSpinBox
                costs_idx = dlg.tab_widget.count() - 1
                dlg.tab_widget.setCurrentIndex(costs_idx)
                qapp.processEvents()
                tbl_costs = dlg.findChild(QTableWidget, "tblCostMatrix")
                assert tbl_costs is not None
                for r, c in ((0, 1), (1, 0)):
                    item = tbl_costs.item(r, c)
                    assert item is not None
                    assert not (item.flags() & Qt.ItemFlag.ItemIsEditable)
                    assert item.foreground().color().alpha() == 0
                    spin = tbl_costs.cellWidget(r, c)
                    assert isinstance(spin, QDoubleSpinBox)
                    assert not spin.isReadOnly()
                    le = spin.lineEdit()
                    assert le is not None
                    assert not le.isReadOnly()
                    assert le.isVisible()
                    assert le.width() >= 50
                    assert le.height() >= 14

                sp_01 = tbl_costs.cellWidget(0, 1)
                assert isinstance(sp_01, QDoubleSpinBox)
                le_01 = sp_01.lineEdit()
                assert le_01 is not None
                sp_01.setFocus()
                sp_01.selectAll()
                QTest.keyClicks(le_01, "10")
                sp_01.interpretText()
                qapp.processEvents()
                assert dlg.cost_matrix() == ((0.0, 10.0), (1.0, 0.0))

                # Switch to Priors tab, select Custom, inspect geometry and type custom priors
                priors_idx = dlg.tab_widget.count() - 2
                dlg.tab_widget.setCurrentIndex(priors_idx)
                rb_custom = dlg.findChild(QRadioButton, "rbPriorsCustom")
                tbl_priors = dlg.findChild(QTableWidget, "tblCustomPriors")
                assert rb_custom is not None and tbl_priors is not None
                rb_custom.setChecked(True)
                qapp.processEvents()
                for row in range(tbl_priors.rowCount()):
                    item = tbl_priors.item(row, 1)
                    assert item is not None
                    assert not (item.flags() & Qt.ItemFlag.ItemIsEditable)
                    assert item.foreground().color().alpha() == 0
                    spin = tbl_priors.cellWidget(row, 1)
                    assert isinstance(spin, QDoubleSpinBox)
                    assert spin.isEnabled()
                    assert not spin.isReadOnly()
                    le = spin.lineEdit()
                    assert le is not None
                    assert not le.isReadOnly()
                    assert le.isVisible()
                    assert le.width() >= 50
                    assert le.height() >= 14

                for row, typed in ((0, "0.75"), (1, "0.25")):
                    sp = tbl_priors.cellWidget(row, 1)
                    assert isinstance(sp, QDoubleSpinBox)
                    le = sp.lineEdit()
                    assert le is not None
                    sp.setFocus()
                    sp.selectAll()
                    QTest.keyClicks(le, typed)
                    sp.interpretText()
                qapp.processEvents()
                priors_out = dlg.priors_params()
                assert priors_out["priors_mode"] == "custom"
                assert priors_out["priors_vector"] == (0.75, 0.25)
            finally:
                dlg.close()
                dlg.deleteLater()
                qapp.processEvents()
    finally:
        set_language(prev_lang)
