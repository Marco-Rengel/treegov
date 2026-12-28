"""Automated headless GUI and AST tests for Ola 3D 5-step ModelWizard v2."""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QRadioButton,
    QTableWidgetItem,
    QWidget,
)

from treegov.gui.app import create_app
from treegov.gui.advanced_options_dialog import AdvancedOptionsDialog
from treegov.gui.define_variable_dialog import DefineVariableDialog
from treegov.gui.i18n import language_bus, set_language
from treegov.gui.intervals_dialog import (
    IntervalsDialog,
    MAX_INTERVALS,
    MIN_INTERVALS,
    validate_cutpoints,
)
from treegov.gui.model_wizard import ModelWizard
from treegov.gui.predictors_step import validate_algorithm_target
from treegov.gui.theme import apply_palette, apply_theme

REPO_ROOT = Path(__file__).resolve().parent.parent
WIZARD_V2_MODULES: tuple[str, ...] = (
    "define_variable_dialog.py",
    "intervals_dialog.py",
    "advanced_options_dialog.py",
    "algorithm_step.py",
    "data_variables_step.py",
    "predictors_step.py",
    "validation_step.py",
    "governance_step.py",
    "model_wizard.py",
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


def _sample_dataset_meta() -> dict[str, object]:
    return {
        "filename": "credit_sample.csv",
        "n_rows": 500,
        "n_cols": 6,
        "columns": ("bad_flag", "income", "segment_code", "region", "w_col", "pop_col"),
        "types": {
            "bad_flag": "NOMINAL",
            "income": "CONTINUOUS",
            "segment_code": "CONTINUOUS",
            "region": "NOMINAL",
            "w_col": "CONTINUOUS",
            "pop_col": "NOMINAL",
        },
        "column_profiles": {
            "bad_flag": {"n_unique": 2, "n_missing": 0, "is_integer": True},
            "income": {
                "n_unique": 250,
                "n_missing": 5,
                "is_integer": False,
                "min_val": 1000.0,
                "max_val": 95000.0,
            },
            "segment_code": {
                "n_unique": 5,
                "n_missing": 0,
                "is_integer": True,
                "min_val": 1,
                "max_val": 5,
            },
            "region": {"n_unique": 4, "n_missing": 1, "is_integer": False},
            "w_col": {"n_unique": 120, "n_missing": 0, "is_integer": False},
            "pop_col": {"n_unique": 2, "n_missing": 0, "is_integer": False},
        },
    }


def _sample_target_profiles() -> dict[str, dict[str, object]]:
    return {
        "bad_flag": {
            "classes": [0, 1],
            "counts": {0: 420, 1: 80},
            "default_interest": 1,
        },
        "income": {
            "classes": [],
            "counts": {},
            "default_interest": None,
        },
    }


def test_model_wizard_5_steps_light_dark_retheme_and_spec(qapp: QApplication) -> None:
    set_language("en")
    meta = _sample_dataset_meta()
    wiz = ModelWizard(
        meta,
        target_profiles=_sample_target_profiles(),
        theme="light",
    )
    emitted: list[dict[str, object]] = []
    wiz.finished_with_spec.connect(emitted.append)

    # Step 1 of 5: Growing algorithm (no default engine per DEC-80, then select CHAID).
    wiz.restart()
    assert wiz.currentPage() is wiz.page_algorithm
    assert wiz.page_algorithm.selected_engine() == ""
    assert wiz.page_algorithm.isComplete() is False
    wiz.page_algorithm.select_engine("CHAID")
    assert wiz.page_algorithm.isComplete() is True

    # Step 2 of 5: Select target -> pinned to Row 1 in variables table.
    wiz.next()
    assert wiz.currentPage() is wiz.page_data
    idx_tgt = wiz.page_data._combo_target.findData("bad_flag")
    wiz.page_data._combo_target.setCurrentIndex(idx_tgt)
    assert wiz.page_data._tbl_variables.item(0, 0).text() == "bad_flag"

    # Live retheme light -> dark -> light across all 5 steps.
    apply_palette("dark", qapp)
    apply_theme("dark", qapp)
    wiz.retheme("dark")
    apply_palette("light", qapp)
    apply_theme("light", qapp)
    wiz.retheme("light")

    # Step 3 of 5: Predictors default to "Custom" (all on left), then "All others", then Custom.
    wiz.next()
    assert wiz.currentPage() is wiz.page_predictors
    assert wiz.page_predictors.is_all_others_mode() is False
    assert wiz.page_predictors.selected_predictors() == []
    assert wiz.page_predictors._lst_available.count() == 5
    wiz.page_predictors._rb_all_others.setChecked(True)
    assert wiz.page_predictors.is_all_others_mode() is True
    assert len(wiz.page_predictors.selected_predictors()) == 5
    wiz.page_predictors.select_predictors(["income", "region"])
    assert wiz.page_predictors.is_all_others_mode() is False
    assert wiz.page_predictors.selected_predictors() == ["income", "region"]
    assert wiz.validateCurrentPage() is True

    # Double-click in Custom mode transfers an item immediately.
    avail_item = wiz.page_predictors._lst_available.item(0)
    assert avail_item is not None
    avail_name = avail_item.text()
    wiz.page_predictors._lst_available.itemDoubleClicked.emit(avail_item)
    assert avail_name in wiz.page_predictors.selected_predictors()

    # Multi-selection transfer via ExtendedSelection moves multiple items back.
    wiz.page_predictors._lst_selected.selectAll()
    wiz.page_predictors._move(to_available=True, all_items=False)
    assert wiz.page_predictors.selected_predictors() == []
    wiz.page_predictors.select_predictors(["income", "region"])

    # Step 4 of 5: Holdout default.
    wiz.next()
    assert wiz.currentPage() is wiz.page_validation
    assert wiz.page_validation.validation_scheme() == "holdout"
    assert wiz.page_validation.train_frac() == pytest.approx(0.70)

    # Step 5 of 5: Governance default BANKING + Advanced Options button and Finish.
    wiz.next()
    assert wiz.currentPage() is wiz.page_governance
    assert wiz.page_governance._btn_advanced.isEnabled()
    assert wiz.page_governance.max_depth() == 4
    assert wiz.page_governance.min_child_size() == 50
    assert wiz.page_governance.engine_params() == {
        "alpha_merge": 0.05,
        "alpha_split": 0.05,
        "chi2_method": "pearson",
        "allow_split_merged": False,
        "bonferroni_adjust": True,
    }
    wiz.accept()
    assert len(emitted) == 1
    spec = emitted[0]
    assert spec["engine"] == "CHAID"
    assert spec["target"] == "bad_flag"
    assert spec["predictors"] == ["income", "region"]
    assert spec["scheme"] == "holdout"
    assert spec["governance_mode"] == "BANKING"
    assert spec["apply_jeffreys"] is True
    assert spec["pd_floor"] == pytest.approx(0.0005)
    assert "engine_params" in spec
    wiz.close()


def test_dec02_quest_continuous_target_blocked_on_next_and_finish(
    qapp: QApplication,
) -> None:
    meta = _sample_dataset_meta()
    wiz = ModelWizard(meta, target_profiles=_sample_target_profiles(), theme="light")
    emitted: list[dict[str, object]] = []
    wiz.finished_with_spec.connect(emitted.append)

    # Step 1: choose QUEST.
    wiz.restart()
    wiz.page_algorithm.select_engine("QUEST")

    # Step 2: select a CONTINUOUS column as target.
    wiz.next()
    assert wiz.currentPage() is wiz.page_data
    idx_income = wiz.page_data._combo_target.findData("income")
    wiz.page_data._combo_target.setCurrentIndex(idx_income)
    assert not wiz.page_data._lbl_class_warning.isHidden()

    # Step 3: predictors.
    wiz.next()
    assert wiz.currentPage() is wiz.page_predictors
    wiz.page_predictors.select_predictors(["region"])

    # Blocked on Next (validateCurrentPage / validatePage).
    assert wiz.validateCurrentPage() is False
    assert wiz.page_predictors.validatePage() is False
    assert not wiz.page_predictors._lbl_error.isHidden()

    # Also blocked on Finish (accept) via the exact same shared validator.
    wiz.accept()
    assert emitted == []

    # Direct shared validator check.
    errs = validate_algorithm_target("QUEST", "income", "CONTINUOUS", ["region"], n_classes=0)
    assert errs
    wiz.close()


def test_dec02_define_variable_dialog_has_no_ghost_controls(qapp: QApplication) -> None:
    dlg = DefineVariableDialog(
        {
            "name": "income",
            "inferred_type": "CONTINUOUS",
            "n_unique": 120,
            "n_missing": 2,
            "n_total": 500,
            "is_integer": False,
        },
        theme="light",
    )
    # Zero hidden checkboxes or merge-category ghost controls.
    assert dlg.findChildren(QCheckBox) == []
    assert dlg.column_name() == "income"
    assert dlg.selected_level() == "CONTINUOUS"
    dlg.retheme("dark")
    dlg.close()


def test_dec17_weight_col_remains_enabled_with_quest(qapp: QApplication) -> None:
    meta = _sample_dataset_meta()
    wiz = ModelWizard(meta, target_profiles=_sample_target_profiles(), theme="light")
    wiz.restart()
    wiz.page_algorithm.select_engine("QUEST")
    wiz.next()
    idx_tgt = wiz.page_data._combo_target.findData("bad_flag")
    wiz.page_data._combo_target.setCurrentIndex(idx_tgt)
    idx_w = wiz.page_data._combo_weight.findData("w_col")
    wiz.page_data._combo_weight.setCurrentIndex(idx_w)

    assert wiz.page_data._combo_weight.isEnabled()
    wiz.next()
    wiz.page_predictors.select_predictors(["income"])
    assert wiz.page_data._combo_weight.isEnabled()
    spec = wiz.build_wizard_spec()
    assert spec["engine"] == "QUEST"
    assert spec["weight_col"] == "w_col"
    wiz.close()


def test_rem16_low_cardinality_integer_inline_alert(qapp: QApplication) -> None:
    meta = _sample_dataset_meta()
    wiz = ModelWizard(meta, target_profiles=_sample_target_profiles(), theme="light")

    # segment_code is integer with 5 unique values (<= 10) and CONTINUOUS.
    assert "segment_code" in wiz.page_data.low_cardinality_columns()
    assert not wiz.page_data._lbl_low_card_banner.isHidden()
    assert "segment_code" in wiz.page_data._lbl_low_card_banner.text()

    # DefineVariableDialog shows the inline alert and resolves when switched to ORDINAL.
    dlg = DefineVariableDialog(
        wiz.page_data.column_profile("segment_code"), theme="light"
    )
    assert not dlg._alert_container.isHidden()
    dlg._btn_set_ordinal.click()
    assert dlg.selected_level() == "ORDINAL"
    assert dlg._alert_container.isHidden()
    dlg.close()

    # Updating column level clears the Step 1 alert.
    wiz.page_data.set_column_level("segment_code", "ORDINAL")
    assert "segment_code" not in wiz.page_data.low_cardinality_columns()
    assert wiz.page_data._lbl_low_card_banner.isHidden()
    wiz.close()


def test_rem07_intervals_dialog_bounds_and_validation(qapp: QApplication) -> None:
    dlg = IntervalsDialog("income", n_distinct=500, theme="light")
    assert dlg._spin_count.minimum() == MIN_INTERVALS
    assert dlg._spin_count.maximum() == MAX_INTERVALS
    # Automatic mode returns None (EXT-03 compatible), table stays scrollable but read-only.
    assert dlg.cutpoints() is None
    assert dlg._tbl_intervals.isEnabled() is True
    assert dlg._tbl_intervals.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
    assert not dlg._btn_add.isEnabled()
    assert not dlg._btn_delete.isEnabled()
    assert not dlg._btn_reset.isEnabled()
    assert dlg._btn_add.toolTip() != ""

    # Switch to Custom mode and enter invalid non-increasing cutpoints.
    dlg._rb_custom.setChecked(True)
    assert dlg._tbl_intervals.isEnabled() is True
    assert dlg._tbl_intervals.editTriggers() != QAbstractItemView.EditTrigger.NoEditTriggers
    assert dlg._btn_add.isEnabled()
    assert dlg._btn_delete.isEnabled()
    assert dlg._btn_reset.isEnabled()
    dlg._tbl_intervals.setItem(0, 1, QTableWidgetItem("10.0"))
    dlg._tbl_intervals.setItem(1, 1, QTableWidgetItem("5.0"))
    ok_btn = dlg._buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok_btn is not None
    assert not ok_btn.isEnabled()
    assert not dlg._lbl_error.isHidden()
    dlg.accept()
    assert dlg.result() != QDialog.DialogCode.Accepted

    # NaN / comma decimal rejected.
    assert validate_cutpoints(["nan"])[1] == "wiz2_int_err_numeric"
    assert validate_cutpoints(["1,5"])[1] == "wiz2_int_err_numeric"
    assert validate_cutpoints([1.0, 1.0])[1] == "wiz2_int_err_monotonic"
    assert validate_cutpoints([float(i) for i in range(105)])[1] == "wiz2_int_err_range"

    # Valid strictly increasing cutpoints succeed.
    dlg._tbl_intervals.setItem(0, 1, QTableWidgetItem("10.0"))
    dlg._tbl_intervals.setItem(1, 1, QTableWidgetItem("25.5"))
    assert ok_btn.isEnabled()
    assert dlg.cutpoints() == [10.0, 25.5]
    dlg.close()


def test_ola3e_intervals_dialog_real_quantiles_live_refresh_and_reset(
    qapp: QApplication,
) -> None:
    from treegov.gui.session_coordinator import SessionCoordinator

    csv_path = REPO_ROOT / "data" / "credit_risk_dataset.csv"
    assert csv_path.is_file()
    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path), tree_name="Quantile Test")

    for col in ("edad", "ingreso_mensual"):
        profiles = coord.describe_column_profiles(tid)
        prof = profiles[col]
        min_v = float(prof["min_val"])
        max_v = float(prof["max_val"])
        dlg = IntervalsDialog(
            col,
            n_distinct=int(prof["n_unique"]),
            quantile_provider=lambda k, c=col: coord.compute_variable_intervals(
                c, k, tree_id=tid
            ),
            min_val=min_v,
            max_val=max_v,
            theme="light",
        )
        # Initial Automatic mode uses real deciles in observed range (not [0.0, 1.0]).
        init_raw = [float(x) for x in dlg._extract_raw_cutpoints()]
        assert init_raw != [0.0, 1.0]
        assert len(init_raw) >= 2
        assert all(min_v <= c <= max_v for c in init_raw)
        # Default count in Automatic mode returns None (ChaidEngine native default).
        assert dlg.cutpoints() is None

        # Changing spin_count updates table live and returns real cutpoints.
        dlg._spin_count.setValue(5)
        expected_5 = coord.compute_variable_intervals(col, 5, tree_id=tid)
        live_raw = [float(x) for x in dlg._extract_raw_cutpoints()]
        assert len(live_raw) == 4
        assert dlg._tbl_intervals.rowCount() == 5
        assert all(min_v <= c <= max_v for c in live_raw)
        assert dlg.cutpoints() == expected_5
        assert live_raw == pytest.approx(expected_5, rel=1e-4)

        # Switch to Custom, tamper with a cutpoint, then Reset -> restores real quantiles.
        dlg._rb_custom.setChecked(True)
        dlg._tbl_intervals.setItem(0, 1, QTableWidgetItem(f"{min_v - 10.0:g}"))
        dlg._on_reset_cutpoints()
        reset_raw = [float(x) for x in dlg._extract_raw_cutpoints()]
        assert reset_raw == live_raw
        dlg.close()


def test_dec20_advanced_options_zero_simulation_per_engine(qapp: QApplication) -> None:
    """Verify Zero Simulation: only real Phase 9.3 backend params and capability-gated tabs."""
    forbidden_terms = ("scorecard", "woe", "information value")

    for engine, expected_keys, expected_tabs in (
        (
            "CHAID",
            {"alpha_merge", "alpha_split", "chi2_method", "allow_split_merged", "bonferroni_adjust"},
            ("stopping", "chaid", "costs"),
        ),
        (
            "CHAID_EXHAUSTIVE",
            {"alpha_merge", "alpha_split", "chi2_method", "bonferroni_adjust"},
            ("stopping", "chaid", "costs"),
        ),
        (
            "CRT",
            {"criterion", "min_impurity_decrease", "max_surrogates"},
            ("stopping", "crt", "pruning", "priors", "costs"),
        ),
        (
            "QUEST",
            {"alpha", "bonferroni_family", "qda_root_restriction"},
            ("stopping", "quest", "pruning", "priors", "costs"),
        ),
    ):
        dlg = AdvancedOptionsDialog(engine, has_weight_col=True, theme="light")
        assert dlg.tab_ids() == expected_tabs
        assert set(dlg.engine_params().keys()) == expected_keys
        common = dlg.common_params()
        assert set(common.keys()) == {
            "max_depth",
            "min_parent_size",
            "min_child_size",
            "min_child_weight",
        }
        assert common["max_depth"] == 4
        assert common["min_parent_size"] is None
        assert common["min_child_size"] == 50
        assert common["min_child_weight"] is None

        all_texts = " ".join(
            lbl.text().lower() for lbl in dlg.findChildren(QLabel)
        )
        all_names = " ".join(
            w.objectName().lower()
            for w in dlg.findChildren(QWidget)
            if w.objectName()
        )
        for bad in forbidden_terms:
            assert bad not in all_texts
            assert bad not in all_names
        dlg.close()


def test_cb_s3_06_validation_step_mandatory_holdout_or_cv_only(
    qapp: QApplication,
) -> None:
    meta = _sample_dataset_meta()
    wiz = ModelWizard(meta, target_profiles=_sample_target_profiles(), theme="light")
    step3 = wiz.page_validation

    # Phase 9.1 DEC-55: 3 mutually exclusive options (Holdout, K-Fold CV, None with MRM warning).
    radios = step3.findChildren(QRadioButton)
    assert len(radios) == 3
    assert step3.validation_scheme() == "holdout"
    assert step3._none_warning_box.isHidden() is True

    # Holdout slider bounds [50, 90].
    assert step3._slider_train.minimum() == 50
    assert step3._slider_train.maximum() == 90

    # K-Fold CV validates minority class count >= k.
    step3.set_validation_scheme("cv")
    step3.set_dataset_context(n_rows=100, minority_class_count=3)
    step3._spin_cv_k.setValue(5)
    assert step3.validatePage() is False
    assert not step3._lbl_error.isHidden()

    step3._spin_cv_k.setValue(3)
    assert step3.validatePage() is True
    assert step3._lbl_error.isHidden()

    # DEC-55: selecting scheme='none' reveals amber warning and disables holdout & CV controls.
    step3.set_validation_scheme("none")
    assert step3.validation_scheme() == "none"
    assert step3.train_frac() == pytest.approx(1.0)
    assert step3._none_warning_box.isHidden() is False
    assert step3._holdout_box.isEnabled() is False
    assert step3._cv_box.isEnabled() is False
    assert step3.validatePage() is True
    wiz.close()


def test_dec11_governance_step_fail_closed_and_explicit_custom(
    qapp: QApplication,
) -> None:
    meta = _sample_dataset_meta()
    wiz = ModelWizard(meta, target_profiles=_sample_target_profiles(), theme="light")
    step4 = wiz.page_governance

    # Default BANKING: Jeffreys locked ON, configurable prudent pd_floor in [0.0005, 0.2000] (DEC-78).
    assert step4.governance_mode() == "BANKING"
    assert step4.apply_jeffreys() is True
    assert not step4._chk_banking_jeffreys.isEnabled()
    assert step4._spin_banking_floor.isEnabled()
    assert step4._spin_banking_floor.minimum() == pytest.approx(0.0005)
    assert step4._spin_banking_floor.maximum() == pytest.approx(0.2000)
    assert step4.pd_floor() == pytest.approx(0.0005)
    assert "." in step4._spin_banking_floor.text()
    assert "," not in step4._spin_banking_floor.text()
    assert step4.isComplete() is True

    # Raising pd_floor >= 0.0005 in BANKING keeps strict BANKING mode.
    step4._spin_banking_floor.setValue(0.0150)
    assert step4.governance_mode() == "BANKING"
    assert step4.pd_floor() == pytest.approx(0.0150)
    assert step4.relaxed_invariants() == ()

    # RESEARCH: clean exploratory mode, prudential controls hidden.
    step4._rb_research.setChecked(True)
    assert step4.governance_mode() == "RESEARCH"
    assert step4.apply_jeffreys() is False
    assert step4.pd_floor() is None
    assert step4._banking_controls.isHidden()

    # DEC-78: Two-Mode GUI alignment removes CUSTOM accordion from Step 5.
    assert not hasattr(step4, "_btn_custom_toggle")
    assert not hasattr(step4, "_custom_frame")
    assert step4.is_custom_enabled() is False
    assert step4.isComplete() is True
    wiz.close()


def test_ast_guardrails_and_bus_lifecycle(qapp: QApplication) -> None:
    hex_re = re.compile(r"#[0-9A-Fa-f]{6}\b")
    theme_light_re = re.compile(r'theme\s*=\s*["\']light["\']')

    for filename in WIZARD_V2_MODULES:
        path = REPO_ROOT / "treegov" / "gui" / filename
        raw_bytes = path.read_bytes()
        assert not raw_bytes.startswith(b"\xef\xbb\xbf"), f"BOM in {filename}"
        assert b"\r\n" not in raw_bytes, f"CRLF in {filename}"
        text = raw_bytes.decode("utf-8")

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

    # Verify _detach_bus() leaves no leaked language_bus handlers on close.
    wiz = ModelWizard(_sample_dataset_meta(), theme="light")
    assert wiz._bus_connected is True
    wiz.close()
    assert wiz._bus_connected is False
    # Calling _detach_bus again is idempotent and language_bus emission does not fail.
    wiz._detach_bus()
    language_bus.language_changed.emit("es")
    set_language("en")


def test_ola3o_mutually_exclusive_branch_disable_states(qapp: QApplication) -> None:
    """Ola 3O: strict visual disabling of inactive branches across Steps 3, 4, 5 and QSS."""
    from treegov.gui.theme import render_stylesheet

    meta = _sample_dataset_meta()
    wiz = ModelWizard(meta, target_profiles=_sample_target_profiles(), theme="light")

    # Step 4 (ValidationStep): Holdout <-> K-Fold CV mutual disabling.
    val_step = wiz.page_validation
    holdout_widgets = (
        val_step._holdout_box,
        val_step._lbl_train,
        val_step._slider_train,
        val_step._lbl_pct,
        val_step._bar_split,
        val_step._lbl_holdout_summary,
    )
    cv_widgets = (
        val_step._cv_box,
        val_step._lbl_cv_k,
        val_step._spin_cv_k,
        val_step._lbl_cv_summary,
    )

    assert val_step.validation_scheme() == "holdout"
    assert all(w.isEnabled() for w in holdout_widgets)
    assert all(not w.isEnabled() for w in cv_widgets)

    val_step.set_validation_scheme("cv")
    assert val_step.validation_scheme() == "cv"
    assert all(not w.isEnabled() for w in holdout_widgets)
    assert all(w.isEnabled() for w in cv_widgets)

    val_step.set_validation_scheme("holdout")
    assert all(w.isEnabled() for w in holdout_widgets)
    assert all(not w.isEnabled() for w in cv_widgets)

    # Step 3 (PredictorsStep): Custom <-> All others disables both lists and transfer buttons.
    pred_step = wiz.page_predictors
    pred_controls = (
        pred_step._lbl_available,
        pred_step._lst_available,
        pred_step._btn_add,
        pred_step._btn_add_all,
        pred_step._btn_remove,
        pred_step._btn_remove_all,
        pred_step._lbl_selected,
        pred_step._lst_selected,
    )
    assert pred_step.is_all_others_mode() is False
    assert all(w.isEnabled() for w in pred_controls)

    pred_step._rb_all_others.setChecked(True)
    assert pred_step.is_all_others_mode() is True
    assert all(not w.isEnabled() for w in pred_controls)

    pred_step._rb_custom.setChecked(True)
    assert all(w.isEnabled() for w in pred_controls)

    # Step 5 (GovernanceStep, DEC-78 two-mode alignment): Jeffreys locked ON in BANKING,
    # prudent pd_floor enabled in BANKING and disabled/hidden in RESEARCH.
    gov_step = wiz.page_governance
    assert gov_step.governance_mode() == "BANKING"
    assert not gov_step._chk_banking_jeffreys.isEnabled()
    assert gov_step._spin_banking_floor.isEnabled()

    gov_step._rb_research.setChecked(True)
    assert gov_step.governance_mode() == "RESEARCH"
    assert not gov_step._chk_banking_jeffreys.isEnabled()
    assert not gov_step._spin_banking_floor.isEnabled()
    assert gov_step._banking_controls.isHidden()

    gov_step._rb_banking.setChecked(True)
    assert gov_step.governance_mode() == "BANKING"
    assert gov_step._spin_banking_floor.isEnabled()

    # QSS contains explicit disabled styling selectors for both themes.
    for theme_name in ("light", "dark"):
        qss = render_stylesheet(theme_name)
        for selector in (
            "QSlider:disabled",
            "QSpinBox:disabled",
            "QDoubleSpinBox:disabled",
            "QComboBox:disabled",
            "QProgressBar:disabled",
            "QProgressBar::chunk:disabled",
        ):
            assert selector in qss

    wiz.close()


def test_dec65_wizard_step1_brand_rail_and_window_icon(qapp: QApplication) -> None:
    """DEC-65: Step 1 hosts #wizardBrandRail exclusively; Steps 2-5 remain uncluttered."""
    from PySide6.QtWidgets import QFrame

    set_language("en")
    wiz = ModelWizard(
        _sample_dataset_meta(),
        target_profiles=_sample_target_profiles(),
        theme="light",
    )
    try:
        assert not wiz.windowIcon().isNull()

        rail = wiz.page_algorithm.findChild(QFrame, "wizardBrandRail")
        assert rail is not None
        assert rail.width() == 175 or rail.minimumWidth() == 175
        mark = wiz.page_algorithm.findChild(QLabel, "wizardBrandMark")
        name = wiz.page_algorithm.findChild(QLabel, "wizardBrandName")
        subtitle = wiz.page_algorithm.findChild(QLabel, "wizardBrandSubtitle")
        assert mark is not None and not mark.pixmap().isNull()
        assert name is not None and name.text() == "TreeGov"
        assert subtitle is not None and subtitle.text() == "Risk Segmentation Workbench"

        # Steps 2-5 must NOT carry a brand rail.
        for page in (
            wiz.page_data,
            wiz.page_predictors,
            wiz.page_validation,
            wiz.page_governance,
        ):
            assert page.findChild(QFrame, "wizardBrandRail") is None

        # Retheme refreshes Step 1 brand mark and wizard window icon.
        wiz.retheme("dark")
        assert not wiz.windowIcon().isNull()
        assert not mark.pixmap().isNull()
    finally:
        wiz.close()



def test_dec81_step1_master_detail_catalog_family_headers_and_retranslate(
    qapp: QApplication,
) -> None:
    """DEC-81 Pass 1: Step 1 Master-Detail catalog starts unselected, ignores header
    clicks, populates live technical card on selection, and retranslates/rethemes cleanly.
    """
    from PySide6.QtWidgets import QFrame, QTreeWidget

    from treegov.gui.algorithm_step import AlgorithmStep
    from treegov.gui.i18n import get_language
    from treegov.gui.view_models import EngineDescriptorDTO

    prev_lang = get_language()
    try:
        set_language("es")
        step = AlgorithmStep(theme="light")
        try:
            tree = step.findChild(QTreeWidget, "algorithmCatalogTree")
            card = step.findChild(QFrame, "algorithmDetailCard")
            assert tree is not None and card is not None

            # Strict MRM discipline: starts unselected with empty-state prompt.
            assert step.selected_engine() == ""
            assert step.isComplete() is False
            assert step._detail_stack.currentIndex() == 0
            assert "catálogo" in step._lbl_empty.text().lower()

            # Clicking a family header toggles expansion without selecting an engine.
            header_item = tree.topLevelItem(0)
            assert header_item is not None
            assert header_item.text(0) == "Partición Recursiva Clásica"
            step._on_item_clicked(header_item, 0)
            assert step.selected_engine() == ""
            assert step.isComplete() is False
            assert step._detail_stack.currentIndex() == 0

            # Selecting CRT displays C&RT and populates detail metadata.
            emitted: list[str] = []
            step.engine_changed.connect(emitted.append)
            step.select_engine("CRT")
            assert step.selected_engine() == "CRT"
            assert step.isComplete() is True
            assert emitted == ["CRT"]
            assert step._detail_stack.currentIndex() == 1
            assert step._lbl_detail_name.text() == "C&RT"
            assert "Breiman" in step._meta_vals["citation"].text()
            assert step._meta_vals["arity"].text() == "Binaria"
            assert "SHA-256" in step._lbl_gov_text.text() or "SplitConfig" in step._lbl_gov_text.text()

            # Retranslate & retheme cleanly.
            set_language("en")
            step.retranslate()
            step.retheme("dark")
            assert header_item.text(0) == "Classical Recursive Partitioning"
            assert step._meta_vals["arity"].text() == "Binary"
            assert not step._lbl_detail_icon.pixmap().isNull()

            # Dynamic EngineDescriptorDTO injection supports extensible families cleanly.
            custom = EngineDescriptorDTO(
                engine_id="CUSTOM_DEMO",
                display_name="Demo Family Engine",
                family="specialized",
                supports_costs=True,
                supported_target_types=("BINARY",),
                citations=("Reference (2026)",),
            )
            step.set_engine_descriptors([custom])
            assert "CUSTOM_DEMO" in step._items
            assert step.selected_engine() == ""
            step.select_engine("CUSTOM_DEMO")
            assert step.selected_engine() == "CUSTOM_DEMO"
            assert step._lbl_detail_name.text() == "Demo Family Engine"
        finally:
            step.close()
    finally:
        set_language(prev_lang)
