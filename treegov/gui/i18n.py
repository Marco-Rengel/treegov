"""Centralized bilingual strings for the TreeGov GUI (EN / ES).

Design notes (Phase 2.0, approved):
  - Plain-Python dictionaries (auditable white-box), NOT Qt Linguist
    (.ts / lrelease / .qm). That workflow is overkill for two locales.
  - A module-level singleton holds the active language.
  - Persistence across sessions is the caller's job (QSettings key
    "language"); this module stays free of settings side effects.
  - Fail-fast: unknown key -> KeyError, unsupported language -> ValueError.
    A silent fallback would hide gaps an auditor must see.

tr() performs no formatting; composed strings are assembled by the caller
(f"{tr('status_theme')}: {name}"). Sole exception: about_body carries a
{version} placeholder (the version sits mid-sentence, not composable).
"""

from __future__ import annotations

import warnings
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QLocale, Signal

_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "window_title": "TreeGov — Risk Segmentation Workbench",
        "menu_file": "File",
        "menu_edit": "Edit",
        "menu_view": "View",
        "menu_format": "Format",
        "menu_analysis": "Analysis",
        "menu_tree": "Tree",
        "menu_window": "Window",
        "menu_help": "Help",
        "menu_file_new_wizard": "New Model Wizard",
        "menu_file_open": "Open Dataset",
        "menu_file_exit": "Exit",
        "menu_edit_undo": "Undo",
        "menu_format_node_display": "Node Display",
        "menu_analysis_var_types": "Define Variable Types",
        "menu_window_tile": "Tile",
        "menu_model_train": "Train",
        "menu_model_evaluate_oos": "Evaluate Out-of-Sample (OOS)",
        "menu_model_view_cv": "View Cross-Validation (CV)",
        "cv_report_title": "Cross-validation report",
        "cv_report_fold_header": "Per-fold metrics",
        "menu_model_load_oot": "Load Out-of-Time Cohort (OOT)",
        "menu_model_prune": "Prune Tree",
        "prune_dialog_title": "Prune Tree (Cost-Complexity)",
        "prune_col_alpha": "Alpha",
        "prune_col_terminal_nodes": "Terminal nodes",
        "prune_col_error": "Error (R)",
        "prune_btn_apply": "Apply pruning",
        "prune_btn_close": "Close",
        "prune_no_sequence": "Tree cannot be pruned further.",
        "msg_model_pruned": "Pruned at alpha={alpha} ({n} nodes)",
        "menu_view_theme": "Theme",
        "menu_view_theme_light": "Light",
        "menu_view_theme_dark": "Dark",
        "menu_view_language": "Language",
        "menu_view_language_en": "English",
        "menu_view_language_es": "Español",
        "menu_view_toggle_left": "Left Panel",
        "menu_view_toggle_right": "Properties Panel",
        "menu_help_about": "About TreeGov",
        "panel_left_title": "Project Explorer",
        "panel_tree_map": "Tree Map",
        "panel_data_viewer": "Data Viewer",
        "data_viewer_empty": "Load a dataset to preview it.",
        "data_viewer_truncated": "Showing {shown} of {total} rows.",
        "panel_center_title": "Workspace",
        "panel_right_title": "Properties",
        "tab_welcome_title": "Welcome",
        "status_ready": "Ready",
        "status_session": "Session",
        "status_theme": "Theme",
        "status_mode": "Mode",
        "about_title": "About TreeGov",
        "about_body": (
            "Risk segmentation workbench with native MRM/IFRS 9 governance.\n"
            "Version {version} · Apache 2.0 License"
        ),
        "about_description": (
            "Risk segmentation workbench with native MRM/IFRS 9 governance."
        ),
        "about_version_license": "Version {version} · Apache 2.0 License",
        "about_mrm_refs": (
            "MRM & Regulatory Alignment: "
            "SR 11-7 · BCBS CRE 32.4 · EBA/GL/2017/16 · IFRS 9"
        ),
        "about_meta_author": "Author",
        "about_meta_contact": "Contact",
        "about_meta_repository": "Repository",
        "about_meta_mrm": "MRM Alignment",
        "about_mrm_frameworks": "SR 11-7 · BCBS CRE 32.4 · EBA/GL/2017/16 · IFRS 9",
        "about_copyright": "© 2026 Marco Rengel · Apache 2.0",
        "brand_subtitle": "Risk Segmentation Workbench",
        # --- Phase 2.1: transactional wizard ---
        "wizard_title": "New Model Wizard",
        "wizard_next": "Next",
        "wizard_back": "Back",
        "wizard_finish": "Finish",
        "wizard_cancel": "Cancel",
        "step1_title": "Step 1 — Engine selection",
        "step1_subtitle": "Choose the splitting algorithm.",
        "step1_desc_chaid": (
            "CHAID — multiway category merging with Bonferroni correction "
            "(Kass, 1980)"
        ),
        "step1_desc_chaid_exhaustive": (
            "Exhaustive CHAID — merging until exhaustion "
            "(Biggs, de Ville & Suen, 1991)"
        ),
        "step1_desc_crt": (
            "C&RT — binary Gini/variance partitioning with surrogate splits "
            "(Breiman et al., 1984)"
        ),
        "step1_desc_quest": (
            "QUEST — unbiased variable selection with univariate QDA split "
            "(Loh & Shih, 1997)"
        ),
        "step2_title": "Step 2 — Predictors and target",
        "step2_subtitle": "Pick the binary target and at least one predictor.",
        "step2_subtitle_no_target": "Select a target",
        "step2_subtitle_multiclass": (
            "Pick a multiclass target and at least one predictor."
        ),
        "step2_target_label": "Target variable:",
        "step2_target_placeholder": "— Select target column —",
        "step2_available": "Available predictors",
        "step2_selected": "Selected predictors",
        "step2_hint_min_one": "Select at least one predictor to continue.",
        "step2_class_group_title": "Class of interest and labels",
        "step2_class_hint": (
            "Edit the human-readable label of each class and pick the "
            "class of interest."
        ),
        "step2_class_col_label": "Label",
        "step2_class_col_value": "Value",
        "step2_class_col_count": "Rows",
        "step2_class_col_interest": "Interest",
        "step2_class_warning_majority": (
            "Warning: the selected class of interest is the majority class."
        ),
        # Humanized default labels for a binary 0/1 target (step 2 class
        # table): value 0 = Good, value 1 = Bad (class of interest).
        "class_label_good": "Good",
        "class_label_bad": "Bad",
        # --- Phase 3.2.h: sample weighting in wizard ---
        "wizard_weight_label": "Weight column:",
        "wizard_weight_none": "(no weights)",
        "wizard_weight_warning": (
            "Warning: the selected column has zero, negative or missing "
            "values. All weights must be strictly positive and non-null."
        ),
        "wizard_weight_hint": (
            "Sample weights adjust the model to the target population. "
            "Rows with zero weight should be excluded before loading."
        ),
        "wizard_population_label": "Population column:",
        "wizard_population_none": "(no population filter)",
        "wizard_population_hint": (
            "Rows whose population value is not in the OK list below are "
            "excluded from training and evaluation, and reported separately."
        ),
        "wizard_population_warning": (
            "Warning: the selected column has missing values (NaN). "
            "Encode them as a string in the CSV before proceeding."
        ),
        "wizard_population_ok_title": "Population Filter",
        "wizard_population_ok_hint": (
            "Check every category that should be included in the population. "
            "Every unchecked category becomes an exclusion reason."
        ),
        "wizard_population_ok_col_value": "Value",
        "wizard_population_ok_col_count": "Rows",
        "wizard_population_ok_col_ok": "Included",
        "wizard_train_error_title": "Model Training Failed",
        "wizard_train_error_body": (
            "Could not train the decision tree with the selected configuration:\n\n{error}"
        ),
        "step3_title": "Step 3 — Validation scheme",
        "step3_subtitle": "Stratified holdout partition (Hamilton-Hare).",
        "step3_scheme_none": "No validation (100% training)",
        "step3_scheme_partition": "Partition (Holdout)",
        "step3_scheme_cv": "Cross-validation",
        "step3_cv_notice": (
            "Cross-validation is active. The final model will be trained "
            "on 100% of the data. Evaluation reports mean ± standard "
            "deviation over k folds."
        ),
        "step3_cv_k_label": "Folds (k):",
        "step3_none_notice": (
            "Disabled under MRM governance (SR 11-7): out-of-sample "
            "validation (Holdout or Cross-validation) is mandatory."
        ),
        "step3_seed_label": "Random seed",
        "step3_train_label": "Train",
        "step3_test_label": "Test",
        "step3_split_title": "Train / Test Split",
        "reports_warning_recall_zero": "Warning: the current threshold classifies all records as good. Adjust the threshold to obtain recall > 0.",
        "step4_title": "Step 4 — MRM governance",
        "step4_subtitle": "Regularisation and regulatory controls.",
        "step4_govmode_title": "Governance mode",
        "step4_govmode_banking": "Banking (MRM / IFRS 9)",
        "step4_govmode_banking_desc": (
            "Jeffreys estimator ON · PD Floor 0.0005 (BCBS CRE 32.4, non-sovereign)"
        ),
        "step4_govmode_research": "Research (raw)",
        "step4_govmode_research_desc": "Jeffreys estimator OFF · no PD Floor",
        "step4_apply_jeffreys": "Apply Jeffreys correction",
        "step4_max_depth": "Max depth",
        "step4_min_child": "Min child size",
        "step4_pd_floor": "PD floor",
        "step4_summary_label": "Summary",
        "step4_summary_engine": "Engine",
        "step4_advanced_options": "Advanced Options",
        "adv_dialog_title": "Advanced Options",
        "adv_tab_stopping": "Stopping Rules",
        "adv_tab_chaid": "CHAID",
        "adv_tab_costs": "Costs",
        "adv_costs_hint": (
            "Misclassification costs (rows: actual class; columns: "
            "predicted class). The diagonal is fixed at 0 and values must "
            "be >= 0. Binary targets only in this phase."
        ),
        "adv_costs_invalid": (
            "Invalid cost matrix cell ({row}, {col}): enter a finite "
            "non-negative number."
        ),
        "adv_chaid_alpha_merge": "Alpha merge",
        "adv_chaid_alpha_split": "Alpha split",
        "adv_chaid_pending": (
            "CHAID alphas will be wired to the backend in Phase 3.11.c/d; "
            "the engine defaults (0.05) currently apply."
        ),
        "step4_govmode_banking_short": "Banking",
        "step4_govmode_research_short": "Research",
        "security_warning_title": "Security Notice",
        "security_warning_body": "This application processes data locally. The DEBUG logs (logs/) and exported HTML reports contain sensitive model information (column names, PDs, segment counts). Do not share these files. Clean up the logs directory when your analysis is complete.",
        "step4_min_child_weight": "Minimum child weight (weighted mass)",
        "step4_min_child_weight_hint": "Set to 0 to disable. Only meaningful when a sample weight column is declared in Step 2.",
        "dlg_open_dataset_title": "Open dataset",
        "dlg_open_dataset_filter": (
            "Tabular Data Files (*.csv *.csv.gz *.tsv *.txt *.xlsx *.parquet *.feather);;"
            "CSV / Text (*.csv *.csv.gz *.tsv *.txt);;"
            "Excel (*.xlsx);;"
            "Parquet / Feather (*.parquet *.feather)"
        ),
        "msg_model_trained": "Model trained: {method} ({n} nodes)",
        "msg_error_title": "TreeGov — Error",
        # --- Phase 2.2: interactive tree viewer ---
        "tab_tree": "Tree",
        "tree_empty": "Train a model to display the tree (Ctrl+N).",
        "tree_hdr_nodes": "nodes",
        "tree_hdr_nodes_terminal": "terminal nodes",
        "tree_hdr_fp": "Fingerprint",
        "tree_large_warning": (
            "Large tree ({n} nodes). Consider reducing max_depth or "
            "applying cost-complexity pruning."
        ),
        "tree_zoom_in": "Zoom in (Ctrl++)",
        "tree_zoom_out": "Zoom out (Ctrl+-)",
        "tree_zoom_fit": "Fit (Ctrl+0)",
        "tree_node_terminal": "Terminal",
        "tree_node_total": "Total",
        "tree_terminal_reason_max_depth": "max depth reached",
        "tree_terminal_reason_min_child": "min child size",
        "tree_terminal_reason_podado": "pruned",
        "tree_terminal_reason_sin_split": "no valid split",
        "tree_terminal_reason_rama_insuficiente": "child branch too small",
        "tree_groups": "groups",
        "tree_node_events": "events",
        "tree_node_pd": "PD",
        "tree_prop_node": "Node",
        "tree_prop_depth": "Depth",
        "tree_prop_pd_jeffreys": "PD (Jeffreys)",
        "tree_prop_pd_final": "PD (final, operational on terminal nodes)",
        "tree_prop_floor_note": "PD floor binding (BCBS CRE 32.4)",
        "tree_prop_terminal_reason": "Terminal node reason",
        "tree_prop_predictor": "Predictor",
        "tree_prop_statistic": "Statistic",
        "tree_prop_gain": "Impurity gain",
        "tree_prop_branch": "Branch",
        "tree_prop_method": "Method",
        "hud_group_dataset": "Dataset",
        "hud_group_node": "Selected Node",
        "hud_group_rule": "Partition Rule",
        "hud_lbl_file": "File:",
        "hud_lbl_rows": "Rows:",
        "hud_lbl_cols": "Cols:",
        "hud_lbl_pop": "Population:",
        "hud_lbl_events": "Events:",
        "hud_lbl_bad_rate": "Bad Rate:",
        "hud_lbl_rule_var": "Variable:",
        "hud_lbl_rule_cond": "Condition:",
        "hud_lbl_rule_stat": "Statistic:",
        "hud_lbl_rule_p": "p-value:",
        "leaf_reason_rama_insuficiente": "Insufficient child size",
        "leaf_reason_profundidad_maxima": "Maximum depth reached",
        "leaf_reason_nodo_puro": "Pure node",
        "leaf_reason_sin_split_significativo": "No significant split",
        "leaf_reason_sin_predictores": "No eligible predictors",
        "leaf_reason_podado": "Pruned branch",
        "leaf_reason_min_child_size": "Minimum child size reached",
        "leaf_reason_min_child_weight": "Minimum child weight reached",
        "tree_prop_empty": (
            "Train a model and select a node to see its properties."
        ),
        "tab_oos_oot_title": "OOS / OOT",
        "oos_section_title": "Out-of-Sample validation",
        "oos_label_sample": "Sample",
        "oos_label_auc": "AUC",
        "oos_label_ks": "KS",
        "oos_label_gini": "Gini (2·AUC-1)",
        "oos_label_pr_auc": "PR-AUC",
        "oos_label_brier": "Brier",
        "oos_label_brier_skill": "Brier skill",
        "oos_label_hl": "Hosmer-Lemeshow",
        "oos_label_pd_mean": "Mean PD",
        "oos_roc_title": "ROC curve points",
        "oot_section_title": "Out-of-Time monitoring",
        "oot_label_psi": "PSI",
        "oot_label_csi": "CSI",
        "oot_label_gini_drop": "Gini drop",
        "oot_gini_alert_msg": "Critical degradation",
        "inversion_badge_title": "Negative Gini detected",
        "inversion_badge_message": "The model ranks the classes in the opposite direction; check whether the class of interest is inverted.",
        "inversion_button_label": "Invert class of interest and retrain",
        "inversion_confirm_title": "Invert class of interest?",
        "inversion_confirm_message": "The class of interest will be inverted and the model will be retrained with the same predictors, engine and parameters. Do you want to continue?",
        "inversion_log_narrative": "Class of interest inverted: {from_class} -> {to_class}. Model retrained with identical configuration after negative out-of-sample Gini.",
        "status_stable": "STABLE",
        "status_moderate": "MODERATE",
        "status_unstable": "UNSTABLE",
        "status_undetermined": "UNDETERMINED",
        "status_critical": "CRITICAL",
        "status_warning": "WARNING",
        "status_none": "NONE",
        "oos_oot_no_model": "Train a model to compute OOS/OOT metrics.",
        "oos_oot_no_oos": "No OOS sample (partition is not enabled).",
        "oos_oot_no_oot": "No OOT cohort loaded.",
        "tab_reports_title": "Reports",
        # --- Phase 2.4.c: reports panel ---
        "reports_partition_label": "Partition:",
        "reports_view_label": "View:",
        "reports_view_terminal": "By terminal node",
        "reports_view_bucket": "By bucket",
        "reports_buckets_label": "Buckets:",
        "reports_threshold_label": "Threshold:",
        "reports_refresh": "Refresh",
        "reports_export_html": "Export HTML",
        "reports_col_label": "Label",
        "reports_col_pd": "PD",
        "reports_col_n": "N",
        "reports_col_good": "Good",
        "reports_col_bad": "Bad",
        "reports_col_bad_rate": "Bad rate",
        "reports_col_n_cum": "N cum",
        "reports_col_bad_cum": "Bad cum",
        "reports_col_bad_rate_cum": "Bad rate cum",
        "reports_col_lift_cum": "Lift cum",
        "reports_col_n_decum": "N decum",
        "reports_col_bad_decum": "Bad decum",
        "reports_col_bad_rate_decum": "Bad rate decum",
        "reports_matrix_title": "Classification matrix",
        "reports_matrix_pred_bad": "Predicted bad",
        "reports_matrix_pred_good": "Predicted good",
        "reports_matrix_tp": "TP",
        "reports_matrix_tn": "TN",
        "reports_matrix_fp": "FP",
        "reports_matrix_fn": "FN",
        "reports_matrix_precision": "Precision",
        "reports_matrix_recall": "Recall",
        "reports_matrix_f1": "F1",
                "reports_matrix_bad_capture_rate": "Bad capture rate",
        "reports_summary_title": "Summary",
        "reports_export_title": "Export HTML",
        "reports_partition_train": "Train",
        "reports_partition_oos": "OOS",
        "reports_partition_oot": "OOT",
        "reports_col_n_good": "Good",
        "reports_col_n_bad": "Bad",
        "reports_col_n_bad_cum": "Bad cum",
        "reports_col_n_bad_decum": "Bad decum",
        "reports_matrix_corner": "",
        "reports_matrix_actual_good": "Real good",
        "reports_matrix_actual_bad": "Real bad",
        "reports_sum_n_total": "Total",
        "reports_sum_n_good": "Good",
        "reports_sum_n_bad": "Bad",
        "reports_sum_bad_rate_global": "Bad rate",
        "reports_sum_ks": "KS",
        "reports_sum_auc": "AUC",
        "reports_sum_gini": "Gini",
        # --- Phase 2.4.c.2.c: HTML export ---
        "reports_export_save": "Save as",
        "reports_export_close": "Close",
        "reports_export_saved_title": "Export successful",
        "reports_export_saved_body": "HTML saved to:\n{path}",
        "reports_export_error_title": "Export error",
        "reports_export_error_body": "Could not save file:\n{error}",
        "reports_export_file_filter": "HTML files (*.html)",
        "reports_export_default_filename": "treegov_report.html",
        "reports_export_hint": "Preview below. Use 'Save as' to save the file.",
        "reports_export_empty": "Nothing to export. Train a model first.",
        "reports_export_doc_title": "TreeGov Report",
        "reports_matrix_accuracy": "Accuracy",
        "reports_sum_n_per_class": "N per class",
        "reports_matrix_title_multiclass": (
            "Classification matrix (class of interest vs rest)"
        ),
        "reports_matrix_pred_prefix": "Pred:",
        "reports_matrix_actual_prefix": "Actual:",
        "tab_gains": "Gains",
        "tab_risks": "Risks",
        "tab_rules": "Rules",
        "tab_summary": "Summary",
        "panel_governance": "Governance",
        "governance_fingerprint": "Fingerprint",
        "governance_mode": "Mode",
        "governance_view_audit": "View Audit Log",
        "step2_btn_move_one": "Move selected",
        "step2_btn_move_back_one": "Move back selected",
        "step2_btn_move_all": "Move all",
        "step2_btn_move_back_all": "Move back all",
        # --- Phase 6: batch scoring and Champion-Challenger ---
        "menu_analysis_batch": "Batch Scoring",
        "menu_analysis_cc": "Champion-Challenger Comparison",
        # --- Phase 7: IFRS 9 / ECL ---
        "menu_analysis_ecl": "Expected Credit Loss (IFRS 9 / ECL)",
        "ecl_dlg_title": "IFRS 9 / ECL Calculation",
        "ecl_input_csv": "Scored portfolio file:",
        "ecl_input_dialog_title": "Select scored portfolio file",
        "ecl_pd_col": "PD Column:",
        "ecl_eir": "EIR (%):",
        "ecl_apply_eir": "Apply discounting",
        "ecl_btn_calculate": "Calculate",
        "ecl_col_metric": "Metric",
        "ecl_col_value": "Value",
        "ecl_stage_1": "Stage 1 (12m)",
        "ecl_stage_2": "Stage 2 (Lifetime)",
        "ecl_stage_3": "Stage 3 (Lifetime)",
        "ecl_total_staged": "Total ECL (IFRS 9 Staged)",
        "ecl_total_12m": "Total ECL 12m",
        "ecl_total_lifetime": "Total ECL Lifetime",
        "batch_dlg_title": "Batch Scoring",
        "cc_dlg_title": "Champion-Challenger",
        "dlg_input_csv": "Input CSV:",
        "dlg_output_csv": "Output CSV:",
        "dlg_eval_csv": "Evaluation CSV:",
        "dlg_challenger_engine": "Challenger Engine:",
        "dlg_target": "Target column:",
        "dlg_weight_col": "Weight column:",
        "dlg_unseen_policy": "Unseen policy:",
        "dlg_chunksize": "Chunk size:",
        "dlg_include_rules": "Include decision rules",
        "dlg_btn_browse": "Browse",
        "dlg_btn_run": "Run",
        "dlg_btn_cancel": "Cancel",
        "dlg_col_metric": "Metric",
        "dlg_col_champion": "Champion",
        "dlg_col_challenger": "Challenger",
        "dlg_col_delta": "Delta",
        # Aliases consumed by scoring_dialogs.py (kept separate from the
        # menu contract above so both public naming schemes remain stable).
        "scoring_btn_browse": "Browse",
        "scoring_btn_execute": "Run",
        "scoring_csv_filter": (
            "Tabular Data Files (*.csv *.csv.gz *.tsv *.txt *.xlsx *.parquet *.feather);;"
            "CSV / Text (*.csv *.csv.gz *.tsv *.txt);;"
            "Excel (*.xlsx);;"
            "Parquet / Feather (*.parquet *.feather)"
        ),
        "scoring_policy_label": "Unseen policy:",
        "unseen_policy_exclude": "Exclude unseen categories",
        "unseen_policy_error": "Raise an error for unseen categories",
        "unseen_policy_majority": "Use majority fallback",
        "batch_dialog_title": "Batch Scoring",
        "batch_input_label": "Input file:",
        "batch_output_label": "Output file:",
        "batch_chunksize_label": "Chunk size:",
        "batch_include_rules_label": "Include decision rules",
        "batch_input_dialog_title": "Select input file",
        "batch_output_dialog_title": "Select output file",
        "batch_success_title": "Batch scoring completed",
        "batch_success_body": (
            "Output: {output}\nTotal: {total}\nScored: {scored}\n"
            "Excluded: {excluded}\nMajority fallbacks: {fallbacks}"
        ),
        "cc_dialog_title": "Champion-Challenger",
        "cc_eval_label": "Evaluation file:",
        "cc_eval_dialog_title": "Select evaluation file",
        "cc_engine_label": "Challenger Engine:",
        "cc_target_label": "Target column:",
        "cc_weight_label": "Weight column:",
        "cc_n_groups_label": "Number of groups:",
        "cc_params_label": "Challenger parameters:",
        "cc_params_invalid": (
            "Invalid challenger parameters. Use comma-separated key=value pairs."
        ),
        "cc_col_metric": "Metric",
        "cc_col_champion": "Champion",
        "cc_col_challenger": "Challenger",
        "cc_col_delta": "Delta (Challenger − Champion)",
        "cc_result_summary": (
            "Champion: {champion}\nChallenger: {challenger}\n"
            "Common routed rows: {common}"
        ),
        "menu_analysis_univariate": "Univariate Screening Study",
        "univariate_title": "Univariate Trees",
        "univariate_col_predictor": "Predictor",
        "univariate_col_gini": "Gini",
        "univariate_col_ks": "KS",
        "univariate_col_cuts": "Cuts",
        "univariate_btn_copy": "Copy TSV",
        "univariate_btn_export": "Export CSV",
        "univariate_empty": (
            "Select Target and study parameters, then click Compute to screen "
            "all candidate predictors."
        ),
        # --- Phase 3.11.d: context menu + Manual Override Log ---
        "menu_tree_grow": "Grow Tree",
        "menu_tree_prune_branch": "Prune Branch",
        "menu_tree_prune_confirm_title": "Prune Branch",
        "menu_tree_prune_confirm_body": (
            "Pruning node {node_id} will log a manual override in the Manual "
            "Override Log and change the model fingerprint. Continue?"
        ),
        "menu_tree_select_predictor": "Select Predictor",
        "menu_tree_define_split": "Define Split",
        "override_title": "Manual Override Log",
        "override_empty": "No manual overrides have been applied.",
        "override_col_time": "Time",
        "override_col_node": "Node",
        "override_col_action": "Action",
        "override_col_fp_before": "Fingerprint Before",
        "override_col_fp_after": "Fingerprint After",
        # --- Phase 3.6.e.1 + Phase 8.0 (DEC-33): tri-state governance terms ---
        "term_banking_pd": "PD",
        "term_research_pd": "Probability",
        "term_custom_pd": "Probability (Non-reg.)",
        "term_banking_bad_rate": "Bad rate",
        "term_research_bad_rate": "Event rate",
        "term_custom_bad_rate": "Event rate (Non-reg.)",
        "term_banking_capture_rate": "Bad capture rate",
        "term_research_capture_rate": "Capture rate",
        "term_custom_capture_rate": "Capture rate",
        "term_banking_event": "Bad",
        "term_research_event": "Event",
        "term_custom_event": "Event",
        "term_banking_no_event": "Good",
        "term_research_no_event": "Non-event",
        "term_custom_no_event": "Non-event",
        "term_banking_class_interest": "Class of interest",
        "term_research_class_interest": "Class of interest",
        "term_custom_class_interest": "Class of interest",
        "term_banking_default": "Default",
        "term_research_default": "Outcome",
        "term_custom_default": "Outcome",
        "term_banking_menu_validation": "Validation & MRM",
        "term_research_menu_validation": "Analysis",
        "term_custom_menu_validation": "Analysis (Non-reg.)",
        "term_banking_act_oot": "Load Out-of-Time Cohort (OOT)",
        "term_research_act_oot": "Out-of-Time Evaluation",
        "term_custom_act_oot": "Out-of-Time Evaluation (Non-reg.)",
        "term_banking_act_batch": "Batch Scoring",
        "term_research_act_batch": "Batch Prediction",
        "term_custom_act_batch": "Batch Prediction (Non-reg.)",
        "term_banking_act_cc": "Champion-Challenger Comparison",
        "term_research_act_cc": "Model Comparison",
        "term_custom_act_cc": "Model Comparison (Non-reg.)",
        "term_banking_act_audit_trail": "View Audit Trail",
        "term_research_act_audit_trail": "Edit History (Manual Edits)",
        "term_custom_act_audit_trail": "Audit Trail (Non-reg.)",
        "term_banking_stab_low": "STABLE",
        "term_research_stab_low": "Low shift",
        "term_custom_stab_low": "Low shift (Non-reg.)",
        "term_banking_stab_mod": "MODERATE",
        "term_research_stab_mod": "Moderate shift",
        "term_custom_stab_mod": "Moderate shift (Non-reg.)",
        "term_banking_stab_high": "UNSTABLE",
        "term_research_stab_high": "High shift",
        "term_custom_stab_high": "High shift (Non-reg.)",
        "term_banking_stab_undet": "UNDETERMINED",
        "term_research_stab_undet": "Undetermined",
        "term_custom_stab_undet": "Undetermined",
        "term_banking_gains_resp_n": "Bad: n",
        "term_research_gains_resp_n": "Events: n",
        "term_custom_gains_resp_n": "Events: n",
        "term_banking_gains_resp_pct": "PD (%)",
        "term_research_gains_resp_pct": "Event Rate (%)",
        "term_custom_gains_resp_pct": "Rate (Custom) %",
        "menu_view_explorer": "Project Explorer",
        "menu_view_treemap": "Tree Map",
        "menu_view_dataviewer": "Data Viewer",
        "menu_file_export_sql": "Export SQL",
        "menu_file_export_python": "Export Python",
        "menu_file_export_markdown": "Export Markdown",
        "export_sql_dialog_title": "Export SQL",
        "export_python_dialog_title": "Export Python",
        "export_markdown_dialog_title": "Export Markdown",
        "export_sql_filter": "SQL files (*.sql)",
        "export_python_filter": "Python files (*.py)",
        "export_markdown_filter": "Markdown files (*.md)",
        "export_sql_default_filename": "treegov_model.sql",
        "export_python_default_filename": "treegov_model.py",
        "export_markdown_default_filename": "treegov_model.md",
        "reports_no_model": "Train a model to view reports.",
        # --- Phase 3.12.d: Rules tab (RulesPanel) ---
        "rules_title": "Classification rules",
        "rules_format_label": "Format:",
        "rules_format_markdown": "Markdown",
        "rules_format_sql": "SQL",
        "rules_format_python": "Python",
        "rules_node_filter": "Selected node:",
        "rules_node_all": "(whole tree)",
        "rules_empty": "Train a model to see the rules.",
        "rules_btn_refresh": "Refresh",
        "rules_btn_copy": "Copy",
        "rules_btn_export": "Export",
        "rules_export_title": "Export rules",
        "rules_export_saved": "Rules saved to:\n{path}",
        "rules_export_error": "Could not save file:\n{error}",
        # --- Phase 3.12.e: Summary tab (SummaryPanel) ---
        "summary_title": "Model summary",
        "summary_section_model": "Model",
        "summary_section_dataset": "Dataset",
        "summary_section_partition": "Partition",
        "summary_section_governance": "Governance",
        "summary_section_validation": "Validation",
        "summary_section_overrides": "Manual overrides",
        "summary_section_event_log": "Session log",
        "summary_field_method": "Method:",
        "summary_field_fingerprint": "Fingerprint:",
        "summary_field_nodes": "Nodes:",
        "summary_field_terminal": "Terminal nodes:",
        "summary_field_max_depth": "Max depth:",
        "summary_field_classes": "Classes:",
        "summary_field_target": "Target:",
        "summary_field_predictors": "Predictors:",
        "summary_field_weights": "Weight column:",
        "summary_field_population": "Population column:",
        "summary_field_cost_matrix": "Cost matrix:",
        "summary_field_scheme": "Scheme:",
        "summary_field_train_frac": "Train fraction:",
        "summary_field_seed": "Seed:",
        "summary_field_cv_k": "Cross-validation folds (CV):",
        "summary_field_n_train": "Training rows:",
        "summary_field_n_test": "Test rows:",
        "summary_field_n_oot": "Out-of-Time rows (OOT):",
        "summary_field_n_excluded_population": (
            "Rows excluded by population:"
        ),
        "summary_field_apply_jeffreys": "Jeffreys estimator:",
        "summary_field_pd_floor": "PD floor:",
        "summary_field_min_child_size": "Min child size:",
        "summary_field_min_child_weight": "Min child weight:",
        "summary_field_max_depth_param": "Max depth (parameter):",
        "summary_yes": "Yes",
        "summary_no": "No",
        "summary_none": "—",
        "summary_empty": "Train a model to see the summary.",
        "summary_btn_refresh": "Refresh",
        "summary_btn_copy": "Copy",
        "summary_btn_export": "Export",
        "summary_export_title": "Export summary",
        "summary_export_saved": "Summary saved to:\n{path}",
        "summary_export_error": "Could not save file:\n{error}",
        # --- Phase 3.12.f: Node-filtered DataViewer ---
        "data_viewer_partition_label": "Partition:",
        "data_viewer_partition_train": "Training",
        "data_viewer_partition_oos": "Testing (OOS)",
        "data_viewer_partition_oot": "Out-of-Time (OOT)",
        "data_viewer_partition_all": "All rows",
        "data_viewer_node_hint": "Rows of node {node_id}",
        "data_viewer_node_empty": (
            "No cases for the selected node and partition."
        ),
        # --- Phase 3.12.g / DEC-81: Gains, KS & ROC diagnostic curves ---
        "gains_chart_title_cumulative": "Cumulative gains",
        "gains_chart_title_response": "Response rate",
        "gains_chart_title_lift": "Lift",
        "gains_chart_title_ks": "KS curve",
        "gains_chart_title_roc": "ROC curve",
        "gains_chart_axis_percentile": "Percentile",
        "gains_chart_axis_fpr": "Non-Events % (FPR)",
        "gains_chart_empty": "No gains table to plot.",
        "gains_chart_ref_random": "Random",
        "gains_chart_ref_mean_fmt": "Mean: {pct}",
        "gains_chart_ref_base": "Base (1.0x)",
        "gains_chart_legend_events": "Events (TPR)",
        "gains_chart_legend_non_events": "Non-Events (FPR)",
        "gains_chart_ks_annot_fmt": "KS = {ks:.1f}%",
        "gains_chart_roc_annot_fmt": "AUC = {auc:.3f} · Gini = {gini:.3f}",
        "gains_chart_kpi_gini": "Gini",
        "gains_chart_kpi_ks": "KS",
        "gains_chart_kpi_ks_val_fmt": "{ks:.1f}% (@ {pop:.0f}% pop)",
        "gains_chart_kpi_auc": "AUC",
        "gains_chart_kpi_max_lift": "Max Lift",
        "gains_chart_tooltip_fmt": "{node}\nCum. Population: {pop}\n{metric}: {val}",
        "gains_chart_tooltip_ks_fmt": "{node}\nCum. Population: {pop}\nEvents (TPR): {tpr}\nNon-Events (FPR): {fpr}\nKS: {ks}",
        "gains_chart_tooltip_roc_fmt": "{node}\nFPR: {fpr}\nTPR: {tpr}",
        # --- Phase 8.0 (Ola 2A): Shell v2 menus, banners, locks, and badges ---
        "menu_file_new_project": "New Project",
        "menu_file_open_project": "Open Project",
        "menu_file_save_project": "Save Project",
        "menu_file_save_project_as": "Save Project As",
        "menu_file_new_tree": "New Tree",
        "menu_file_export": "Export",
        "menu_file_revert_project": "Revert to Saved",
        "menu_edit_redo": "Redo",
        "menu_edit_copy": "Copy",
        "menu_edit_copy_tree_image": "Copy Tree Image",
        "menu_edit_find_node": "Find Node",
        "menu_edit_select_terminal": "Select Terminal Nodes",
        "menu_edit_select_terminal_all": "All Terminal Nodes",
        "menu_edit_select_terminal_rule": "Rule-Based / Top-N",
        "menu_edit_clear_selection": "Clear Selection",
        "menu_view_node": "Node",
        "act_node_table": "Table Only",
        "act_node_chart": "Chart Only",
        "act_node_both": "Table & Chart",
        "sample_combo_tooltip": "Active sample view",
        "term_rule_title": "Select Terminal Nodes (Rule-Based)",
        "term_rule_min_n": "Min population (n >=):",
        "term_rule_min_rate": "Min {metric} (%):",
        "term_rule_max_rate": "Max {metric} (%):",
        "term_rule_preview": "Matching terminal nodes: {matched} of {total}",
        "defvar_pick_title": "Select Variable to Define",
        "defvar_pick_label": "Variable:",
        "menu_view_sample": "Sample",
        "menu_view_sample_train": "Training",
        "menu_view_sample_test": "Testing (OOS)",
        "menu_view_sample_oot": "Out-of-Time (OOT)",
        "menu_view_orientation": "Orientation",
        "menu_view_orient_td": "Top-Down",
        "menu_view_orient_lr": "Left-to-Right",
        "menu_view_orient_rl": "Right-to-Left",
        "menu_view_zoom": "Zoom",
        "menu_view_zoom_100": "100%",
        "menu_view_panels": "Panels",
        "menu_view_panel_project_map": "Project & Map",
        "menu_view_panel_hud": "Inspector & Governance HUD",
        "menu_view_reset_layout": "Reset Layout",
        "menu_view_format_active": "Format Active View",
        "menu_tree_define_variable": "Define Variable",
        "menu_tree_advanced_options": "Advanced Options",
        "menu_window_close_active": "Close This Tab",
        "menu_window_close_others": "Close All Except This",
        "menu_window_next_tree": "Next Tree",
        "menu_window_prev_tree": "Previous Tree",
        "menu_help_shortcuts": "Keyboard Shortcuts Reference",
        "menu_help_governance_guide": "Governance Modes Guide",
        "menu_help_node_colors_guide": "Node Colors Guide",
        "uni_export_err_no_coordinator": "Session context unavailable: OOS/OOT and logit options are disabled.",
        "dec92_nc_title": "Node Colors Guide",
        "dec92_nc_intro": (
            "TreeGov encodes the active governance mode directly into every node card header "
            "so risk analysts and reviewers can distinguish regulatory credit-risk traffic lights "
            "from neutral exploratory trees at a glance."
        ),
        "dec92_nc_section_banking": "BANKING Mode — Relative Risk Traffic Lights (relative to root rate r0)",
        "dec92_nc_col_color": "Header Color",
        "dec92_nc_col_band": "Rule / Band",
        "dec92_nc_col_meaning": "Interpretation & Thresholds",
        "dec92_nc_blue_label": "Blue",
        "dec92_nc_blue_band": "Root node (r0)",
        "dec92_nc_blue_meaning": (
            "Portfolio baseline rate r0. All descendant node colors are calibrated dynamically "
            "against this root reference rate."
        ),
        "dec92_nc_green_label": "Green",
        "dec92_nc_green_band": "Low relative risk (r < 0.7 · r0)",
        "dec92_nc_green_meaning": (
            "Materially below portfolio average risk (below 70% of r0)."
        ),
        "dec92_nc_amber_label": "Amber",
        "dec92_nc_amber_band": "Moderate / reference band (0.7 · r0 ≤ r ≤ 1.3 · r0)",
        "dec92_nc_amber_meaning": (
            "Within ±30% of the portfolio reference rate r0."
        ),
        "dec92_nc_red_label": "Red",
        "dec92_nc_red_band": "Elevated relative risk (r > 1.3 · r0)",
        "dec92_nc_red_meaning": (
            "Materially above portfolio average risk (above 130% of r0)."
        ),
        "dec92_nc_examples": (
            "Concrete examples: Low-default corporate portfolio (r0 = 1.50%): "
            "Green < 1.05%, Amber 1.05%–1.95%, Red > 1.95%. "
            "Retail portfolio (r0 = 30.0%): "
            "Green < 21.0%, Amber 21.0%–39.0%, Red > 39.0%."
        ),
        "dec92_nc_section_research": "RESEARCH Mode — Uniform Neutral Headers",
        "dec92_nc_neutral_label": "Neutral",
        "dec92_nc_neutral_band": "Root & all descendants",
        "dec92_nc_neutral_meaning": (
            "Uniform neutral slate header across the entire tree with zero credit-risk "
            "traffic-light encoding."
        ),
        "tab_gains_risks": "Gains & Risks",
        "tab_data_viewer": "Data Viewer",
        "banner_custom_title": "CUSTOM Mode (Non-regulatory)",
        "banner_custom_body": (
            "CUSTOM — Non-regulatory mode: prudential invariants relaxed "
            "({invariants}). Not suitable for BCBS / IFRS 9 reporting."
        ),
        "banner_custom_details": "View details",
        "sample_lock_testing": "Testing (OOS) — Read-only",
        "sample_lock_oot": "Out-of-Time (OOT) — Read-only",
        "sample_lock_banner": (
            "Read-only sample active ({sample}): structural tree edits are locked."
        ),
        "gov_badge_banking": "B",
        "gov_badge_research": "R",
        "gov_badge_custom": "C⚠",
        "gov_pill_banking": "BANKING",
        "gov_pill_research": "RESEARCH",
        "gov_pill_custom": "CUSTOM — Non-reg.",
        "step4_govmode_custom": "Custom (Non-regulatory)",
        "step4_govmode_custom_short": "Custom",
        "stab_neutral_low": "Low shift",
        "stab_neutral_moderate": "Moderate shift",
        "stab_neutral_high": "High shift",
        "stab_neutral_undetermined": "Undetermined",
        "ecl_disabled_custom_tooltip": (
            "IFRS 9 / ECL requires BANKING mode with Jeffreys enabled and "
            "PD floor >= 0.05% (BCBS CRE 32.4)."
        ),
        # --- Phase 8.0 (Ola 2C): Explorer hierarchy, empty states, zoom, dialogs ---
        "explorer_root_project": "Project",
        "explorer_no_project": "-- No Project",
        "explorer_col_tree": "Tree",
        "explorer_col_mode": "Mode",
        "explorer_col_status": "Status",
        "explorer_tip_new_tree": "New Tree",
        "explorer_tip_duplicate_tree": "Duplicate Tree",
        "explorer_tip_rename_tree": "Rename Tree (F2)",
        "explorer_tip_delete_tree": "Delete Tree",
        "explorer_ctx_rename": "Rename",
        "explorer_ctx_duplicate": "Duplicate",
        "explorer_ctx_delete": "Delete",
        "explorer_status_draft": "Draft",
        "explorer_status_untrained": "untrained",
        "explorer_status_stale": "Stale",
        "explorer_err_empty_name": "Tree name cannot be empty or whitespace.",
        "explorer_err_max_len": (
            "Tree name exceeds maximum length ({max_len} characters)."
        ),
        "explorer_err_duplicate_name": (
            "Duplicate tree name '{name}' already exists in the project."
        ),
        "status_trees_count": "Trees: {n}",
        "status_session_fmt": "Session: {state}",
        "empty_brand_title": "TreeGov",
        "empty_tree_title": "No Active Decision Tree",
        "empty_tree_hint": (
            "Open a dataset (Ctrl+O) or create a new tree (Ctrl+N) to start modeling."
        ),
        "empty_summary_title": "No Model Summary Available",
        "empty_summary_hint": (
            "Open a dataset (Ctrl+O) and train a tree (Ctrl+N) to inspect "
            "parameters and governance."
        ),
        "empty_gains_title": "No Gains or Risk Metrics Yet",
        "empty_gains_hint": (
            "Train a decision tree (Ctrl+N) to compute gains tables, lift, "
            "and risk matrices."
        ),
        "empty_rules_title": "No Classification Rules Generated",
        "empty_rules_hint": (
            "Train a decision tree (Ctrl+N) to inspect and export SQL, Python, "
            "or Markdown rules."
        ),
        "empty_data_title": "No Dataset Loaded",
        "empty_data_hint": (
            "Open a CSV dataset (Ctrl+O) to preview records and variable values."
        ),
        "zoom_combo_fit": "Fit",
        "zoom_combo_tooltip": "Zoom level",
        "hud_stale_badge": "Stale",
        "hud_lbl_impurity": "Impurity (I_G):",
        "hud_research_chip": "Exploratory — Non-prudential",
        "gov_non_prudential": "Non-prudential",
        "dlg_btn_revert": "Revert",
        "dlg_btn_continue": "Continue",
        "dlg_btn_delete": "Delete",
        "dlg_btn_close_tabs": "Close",
        "dlg_delete_tree_title": "Delete Tree",
        "dlg_delete_tree_body": (
            "Delete tree '{name}' from the current project? This cannot be undone."
        ),
        "dlg_new_project_body": (
            "Start a new project? Unsaved trees in the active workspace will be cleared."
        ),
        "dlg_revert_project_body": (
            "Revert workspace to the last saved .tgproj file? Unsaved edits will be lost."
        ),
        "dlg_edit_trained_body": (
            "Applying these changes will retrain the active tree and generate a "
            "new SHA-256 params_fingerprint. Do you want to continue?"
        ),
        "dlg_close_others_body": "Close {n} other tree(s) from the project?",
        "file_filter_tgproj": "TreeGov Project (*.tgproj)",
        "menu_export_model": "Model (XML/JSON)",
        "menu_export_tree_html": "Tree (HTML5)",
        "menu_export_gains": "Gains Table (CSV/TSV)",
        "menu_export_chart": "Gains Chart (PNG/SVG)",
        "menu_export_risk": "Risk Table",
        "menu_export_rules": "Rules (SQL/Python/Decision)",
        "menu_export_summary": "Summary (Markdown/HTML)",
        "menu_cycle_focus": "Cycle Focus",
        "tree_col_node": "Node",
        "tree_col_depth": "Depth",
        "tree_col_n": "N",
        "tree_col_split_leaf": "Split / Leaf",
        "tree_leaf_default": "Leaf",
        "summary_col_field": "Field",
        "summary_col_value": "Value",
        "treemap_ready_fmt": "{name}: {n} nodes",
        "default_tree_name_fmt": "Tree {n}",
        "msg_project_saved": "Saved project: {name}",
        "msg_project_save_failed": "Save failed: {error}",
        "msg_project_opened": "Opened project: {name}",
        "msg_project_open_failed": "Open project failed: {error}",
        "msg_copied_tsv": "Copied table to clipboard (TSV).",
        "msg_no_table_copy": "No active table selection to copy.",
        "msg_copy_tree_image": "Tree image copy routed to active Tree canvas.",
        "msg_orientation_fmt": "Orientation: {orient}",
        "msg_zoom_fmt": "Zoom: {pct}%",
        "msg_shortcuts_summary": (
            "Ctrl+S: Save Project | Alt+1..5: Sub-views | F7/F8: Docks"
        ),
        # --- Phase 8.0 Ola 3A: Modular ModelWizard v2 ---
        "wiz2_defvar_title": "Define Variable",
        "wiz2_defvar_name": "Column name:",
        "wiz2_defvar_inferred": "Inferred type:",
        "wiz2_defvar_level": "Measurement level:",
        "wiz2_defvar_summary_group": "Column Summary",
        "wiz2_defvar_cardinality": "Unique values:",
        "wiz2_defvar_missing": "Missing values:",
        "wiz2_defvar_range": "Observed range:",
        "wiz2_defvar_level_continuous": "Continuous",
        "wiz2_defvar_level_ordinal": "Ordinal",
        "wiz2_defvar_level_nominal": "Nominal",
        "wiz2_defvar_level_ignore": "Ignore",
        "wiz2_defvar_low_card_alert": (
            "Low-cardinality integer ({n} unique values). "
            "Consider setting Nominal or Ordinal."
        ),
        "wiz2_defvar_btn_set_ordinal": "Set Ordinal",
        "wiz2_defvar_btn_set_nominal": "Set Nominal",
        "wiz2_int_title": "Continuous Intervals (CHAID)",
        "wiz2_int_column_fmt": "Predictor: {col}",
        "wiz2_int_mode_auto": "Automatic (equal quantiles)",
        "wiz2_int_mode_custom": "Custom cutpoints (Start | End)",
        "wiz2_int_count_label": "Number of intervals (2-{max}):",
        "wiz2_int_col_start": "Start",
        "wiz2_int_col_end": "End",
        "wiz2_int_btn_add": "Add Cutpoint",
        "wiz2_int_btn_delete": "Delete Cutpoint",
        "wiz2_int_btn_reset": "Reset",
        "wiz2_int_custom_only_tip": (
            "Select Custom cutpoints to add, delete, or reset intervals."
        ),
        "wiz2_int_err_empty": "Enter at least one finite cutpoint.",
        "wiz2_int_err_range": "Interval count must be between 2 and {max}.",
        "wiz2_int_err_numeric": (
            "Cutpoints must be valid finite numbers using '.' as decimal separator."
        ),
        "wiz2_int_err_monotonic": "Cutpoints must be strictly increasing.",
        "wiz2_adv_title": "Advanced Options — {engine}",
        "wiz2_adv_group_stopping": "Stopping Rules (TreeBuilder)",
        "wiz2_adv_group_engine": "Engine Parameters ({engine})",
        "wiz2_adv_alpha_merge": "Alpha merge:",
        "wiz2_adv_alpha_split": "Alpha split:",
        "wiz2_adv_min_impurity": "Min impurity decrease:",
        "wiz2_adv_max_surrogates": "Max surrogates:",
        "wiz2_adv_quest_alpha": "Alpha (significance):",
        "wiz2_adv_bonferroni_family": "Bonferroni family:",
        "wiz2_adv_qda_root": "QDA root restriction",
        "wiz2_adv_weight_disabled_tip": (
            "Select a weight column in Step 2 to enable minimum child weight."
        ),
        "wiz2_s1_algo_title": "Step 1 of 5 — Growing Algorithm",
        "wiz2_s1_title": "Step 2 of 5 — Target & Variables",
        "wiz2_s1_subtitle": (
            "Inspect dataset metadata, define the target, and review measurement levels."
        ),
        "wiz2_s1_dataset_fmt": "Dataset: {name} · {rows} rows · {cols} columns",
        "wiz2_s1_col_name": "Column",
        "wiz2_s1_col_role": "Role",
        "wiz2_s1_col_level": "Level",
        "wiz2_s1_col_info": "Cardinality / Alert",
        "wiz2_s1_role_target": "Target",
        "wiz2_s1_role_weight": "Weight",
        "wiz2_s1_role_population": "Population",
        "wiz2_s1_role_predictor": "Predictor",
        "wiz2_s1_role_ignored": "Ignored",
        "wiz2_s1_btn_define": "Define Variable",
        "wiz2_s1_low_card_banner": (
            "Review suggested (REM-16): {cols} — low-cardinality integer column(s) "
            "(<= 10 unique). Use Define Variable to switch to Ordinal/Nominal."
        ),
        "wiz2_s1_low_card_badge": "{n} unique (review)",
        "wiz2_s1_target_too_many_classes": (
            "Target column is continuous or has more than 20 distinct classes. "
            "Select a categorical/binary target or change its measurement level "
            "with Define Variable."
        ),
        "wiz2_s2_title": "Step 2 — Algorithm & Predictors",
        "wiz2_s2_subtitle": (
            "Select the tree engine, choose predictors, and configure options."
        ),
        "wiz2_s2_group_engine": "Tree Algorithm",
        "wiz2_s2_btn_intervals": "Intervals",
        "wiz2_s3_intervals_marker_fmt": "{col} · [Intervals]",
        "wiz2_s2_intervals_tip": (
            "Available for CHAID / Exhaustive CHAID when a Continuous predictor is selected."
        ),
        "wiz2_s2_err_no_target": "Select a valid target column in Step 2.",
        "wiz2_s2_err_quest_cont": (
            "QUEST requires a nominal or binary target (continuous targets are not supported)."
        ),
        "wiz2_s2_err_cont_target": (
            "Selected engine requires a categorical or binary target with at least 2 classes."
        ),
        "wiz2_s2_err_no_pred": "Select at least one predictor.",
        "wiz2_s2_err_overlap": (
            "Predictors cannot overlap with target, weight, or population columns."
        ),
        "wiz2_s3_pred_title": "Step 3 of 5 — Predictors & Intervals",
        "wiz2_s3_pred_subtitle": (
            "Choose predictors (All others or Custom) and optional CHAID intervals."
        ),
        "wiz2_s3_pred_mode_label": "Predictors:",
        "wiz2_s3_pred_all_others": "All others",
        "wiz2_s3_pred_custom": "Custom",
        "wiz2_s3_title": "Step 4 of 5 — Validation Scheme",
        "wiz2_s3_subtitle": (
            "Select Stratified Holdout, Stratified K-Fold CV, or No validation (100% training)."
        ),
        "wiz2_s3_holdout_fmt": (
            "Train: {train_pct}% (~{train_n} rows) | Test: {test_pct}% (~{test_n} rows)"
        ),
        "wiz2_s3_cv_err_minority": (
            "Minority class count ({min_n}) must be at least k ({k}) for stratified K-Fold CV."
        ),
        "wiz2_s5_title": "Step 5 of 5 — Governance & Advanced Options",
        "wiz2_s4_custom_toggle": "Custom (Non-regulatory) calibration options",
        "wiz2_s4_custom_enable": "Enable custom parameters (Non-regulatory)",
        "wiz2_s4_custom_floor_enable": "Apply PD floor:",
        "wiz2_s4_custom_banner": (
            "CUSTOM — Non-regulatory mode: relaxed invariants ({invariants}). "
            "Not suitable for BCBS / IFRS 9 regulatory reporting."
        ),
        "wiz2_s4_custom_confirm": (
            "I confirm that this configuration relaxes prudential invariants "
            "(BCBS CRE 32.4 / Jeffreys) and is not suitable for regulatory reporting."
        ),
        "wiz2_s4_banking_lock_tip": (
            "Locked in BANKING mode (BCBS CRE 32.4 fail-closed policy)."
        ),
        "wiz2_s4_summary_validation": "Validation:",
        "wiz2_s4_summary_stopping": "Stopping:",
        "wiz2_s4_summary_advanced": "Advanced:",
        "wiz2_s4_sum_adv_default": "Default",
        "wiz2_s4_sum_autoprune_0se": "Auto-Prune (0-SE)",
        "wiz2_s4_sum_autoprune_se_fmt": "Auto-Prune ({se}-SE)",
        "wiz2_s4_sum_priors_equal": "Equal priors (1/K)",
        "wiz2_s4_sum_priors_custom": "Custom priors",
        "wiz2_s4_sum_priors_training": "Empirical priors",
        "wiz2_s4_sum_priors_cost_adj_fmt": "{base} + cost-adjusted",
        "wiz2_s4_sum_costs_custom": "Custom costs",
        # --- Phase 8.0 Ola 3B: TreeCanvas, SelectionController, ContextMenu, TreeMap ---
        "canvas_sel_conflict_fmt": (
            "Cannot select Node {a} and related Node {b} simultaneously (ancestor/descendant conflict)."
        ),
        "canvas_find_placeholder": "Find node ID, split variable, or rule...",
        "canvas_find_prev": "Prev",
        "canvas_find_next": "Next",
        "canvas_find_close": "Close",
        "canvas_find_no_match": "0 matches",
        "canvas_find_match_fmt": "{idx}/{total}",
        "canvas_large_tree_warn": (
            "Large tree ({n} nodes): full model rendered without truncation for auditability."
        ),
        "canvas_empty_hint": "Train or open a decision tree to inspect its structure here.",
        "ctx_prune_branch": "Prune Branch",
        "ctx_prune_locked_tip": "Switch to Training sample to prune branches.",
        "ctx_prune_leaf_tip": "Terminal leaves cannot be pruned.",
        "ctx_inspect_cases": "Inspect Cases (Data Viewer)",
        "ctx_view_rules": "View Rules (Subtree)",
        "ctx_copy_summary": "Copy Node Summary",
        "prune_dlg_title": "Prune Branch — Node {node_id}",
        "prune_dlg_category": "MRM Category:",
        "prune_dlg_reason": "Justification:",
        "prune_dlg_reason_hint": "Explain the business or risk rationale for pruning this branch...",
        "prune_dlg_counter_fmt": "{n}/{min_n} characters minimum (BANKING MRM)",
        "prune_dlg_custom_banner": (
            "CUSTOM — Non-regulatory mode: pruning will be recorded in the override audit log."
        ),
        "treemap_empty_hint": "No active tree",
        # --- Phase 8.0 Ola 3C: Analytical Panels V2 & Safe Exports ---
        "v2p_data_sample_fmt": "Sample: {sample} · Scope: {scope} · {total} rows",
        "v2p_data_scope_all": "All rows",
        "v2p_data_scope_nodes": "Nodes {ids}",
        "v2p_data_page_fmt": "Page {page} of {pages} (rows {start}-{end})",
        "v2p_data_prev": "Previous",
        "v2p_data_next": "Next",
        "v2p_data_copy_tsv": "Copy TSV",
        "v2p_gains_sub_table": "Gains",
        "v2p_gains_sub_charts": "Charts (Lift · KS · ROC)",
        "v2p_gains_sub_risks": "Risks",
        "v2p_gains_sub_stability": "Validation & Stability",
        "v2p_gains_btn_format": "Format",
        "v2p_gains_fmt_title": "Format Gains Table",
        "v2p_gains_fmt_nodes": "Nodes (terminal leaves)",
        "v2p_gains_fmt_percentiles": "Percentiles (equal buckets)",
        "v2p_gains_fmt_increment": "Increment:",
        "v2p_gains_fmt_cumulative": "Cumulative Statistics",
        "v2p_gains_fmt_display_chart": "Display Chart",
        "v2p_gains_fmt_target_pct": "Show Target Event % / Category",
        "v2p_gains_research_banner": (
            "RESEARCH — Exploratory (Non-prudential): descriptive stability metrics without Basel regulatory verdicts."
        ),
        "v2p_gains_custom_banner": (
            "CUSTOM — Non-regulatory: relaxed invariants ({invariants}). Not suitable for BCBS / IFRS 9 reporting."
        ),
        "v2p_gains_risk_est_fmt": "Risk estimate: {est} · Standard error: {se}",
        "v2p_gains_no_oos_oot": "Run Evaluate Out-of-Sample (OOS) or Load Out-of-Time Cohort (OOT) to populate validation stability metrics.",
        "v2p_gains_col_node": "Node",
        "v2p_gains_col_node_n": "Node: n",
        "v2p_gains_col_node_pct": "Node: %",
        "v2p_gains_col_gain_n": "Gain: n",
        "v2p_gains_col_gain_pct": "Gain (%)",
        "v2p_gains_col_index_pct": "Index (%)",
        "v2p_gains_col_cum_pop_pct": "Cum. Pop (%)",
        "v2p_gains_btn_copy_tsv": "Copy Table (TSV)",
        "v2p_gains_copy_charts": "Copy Charts (PNG)",
        "v2p_gains_btn_copy": "Copy",
        "v2p_gains_sort_desc": "PD / Rate (%) — Descending (↓)",
        "v2p_gains_sort_asc": "PD / Rate (%) — Ascending (↑)",
        "v2p_gains_sort_gain_desc": "Gain (%) — Descending (↓)",
        "v2p_gains_sort_gain_asc": "Gain (%) — Ascending (↑)",
        "v2p_gains_sort_lift_desc": "Index / Lift (%) — Descending (↓)",
        "v2p_gains_sort_size_desc": "Node Size (n) — Descending (↓)",
        "v2p_gains_sort_node_asc": "Node ID (A–Z)",
        "v2p_gains_risks_title": "Misclassification Matrix",
        "v2p_gains_risks_corner": "Actual \\ Predicted",
        "v2p_gains_risk_summary_fmt": (
            "Risk Estimate: {est}  ·  SE of Risk Estimate: {se}  ·  Accuracy: {acc}"
        ),
        "v2p_gains_stab_title": "Out-of-Sample (OOS) & Out-of-Time (OOT) Validation",
        "v2p_gains_stab_col_scope": "Scope",
        "v2p_gains_stab_col_metric": "Metric",
        "v2p_gains_stab_col_value": "Value",
        "v2p_stab_scope_oos": "Out-of-Sample (OOS)",
        "v2p_stab_scope_cv": "Cross-Validation (CV)",
        "v2p_stab_scope_oot": "Out-of-Time (OOT)",
        "v2p_metric_n_test": "Test Observations (N)",
        "v2p_metric_n_eval_oot": "Evaluated Observations (N)",
        "v2p_metric_n_events": "Observed Events",
        "v2p_metric_auc": "ROC AUC",
        "v2p_metric_gini": "Gini Coefficient",
        "v2p_metric_ks": "KS Statistic",
        "v2p_metric_pr_auc": "PR-AUC",
        "v2p_metric_hl_stat": "Hosmer-Lemeshow Statistic",
        "v2p_metric_hl_df": "Hosmer-Lemeshow Degrees of Freedom",
        "v2p_metric_hl_p": "Hosmer-Lemeshow p-value",
        "v2p_metric_hl_groups": "Hosmer-Lemeshow Groups",
        "v2p_metric_brier": "Brier Score",
        "v2p_metric_brier_ref": "Brier Reference Score",
        "v2p_metric_brier_skill": "Brier Skill Score",
        "v2p_metric_psi": "Population Stability Index (PSI)",
        "v2p_metric_psi_flag": "PSI Stability Status",
        "v2p_metric_csi": "Characteristic Stability Index (CSI)",
        "v2p_metric_csi_worst_flag": "Worst CSI Status",
        "v2p_metric_gini_train": "Training Gini",
        "v2p_metric_gini_oos": "Testing Gini (OOS)",
        "v2p_metric_gini_oot": "Out-of-Time Gini (OOT)",
        "v2p_metric_gini_drop": "Gini Drop",
        "v2p_metric_drop_oos": "Gini Drop in Testing (OOS)",
        "v2p_metric_drop_oot": "Gini Drop Out-of-Time (OOT)",
        "v2p_metric_alert_oos": "Testing Degradation Alert (OOS)",
        "v2p_metric_alert_oot": "Out-of-Time Degradation Alert (OOT)",
        "v2p_metric_temporal_verified": "Temporal Split Verified",
        "v2p_metric_n_oot": "Out-of-Time Observations (N)",
        "v2p_metric_n_excluded": "Excluded Observations",
        "v2p_metric_n_excluded_routing": "Excluded (Unseen / Routing)",
        "v2p_metric_n_excluded_population": "Excluded (Population Filter)",
        "v2p_metric_accuracy": "Accuracy",
        "v2p_metric_precision": "Precision",
        "v2p_metric_recall": "Recall",
        "v2p_metric_f1": "F1 Score",
        "v2p_metric_n_folds": "Cross-Validation Folds (k)",
        "v2p_metric_cv_mean_fmt": "{metric} (Mean)",
        "v2p_metric_cv_std_fmt": "{metric} (Std Dev)",
        "v2p_sum_header_banking": "MRM MODEL RECORD — BANKING (SR 11-7 / BCBS CRE 32.4 / IFRS 9)",
        "v2p_sum_header_research": "MODEL SUMMARY — RESEARCH (Exploratory / Non-prudential)",
        "v2p_sum_header_custom": "MODEL SUMMARY — CUSTOM (Non-regulatory)",
        "v2p_sum_prudential_note": (
            "Prudential vs. Accounting Separation: BCBS CRE 32.4 PD floor and Jeffreys smoothing apply to prudential PD estimation only and must not contaminate IFRS 9 Point-in-Time (PIT) accounting PD."
        ),
        "v2p_sum_copy_md": "Copy Markdown",
        "v2p_sum_copy_tsv": "Copy TSV",
        "v2p_sum_copy_report": "Copy Report",
        "v2p_sum_sec_dataset": "Dataset",
        "v2p_sum_sec_model": "Model Parameters",
        "v2p_sum_sec_validation": "Validation",
        "v2p_sum_sec_governance": "Governance & Audit",
        "v2p_sum_rpt_sec_model": "1. MODEL & PROJECT",
        "v2p_sum_rpt_sec_validation": "2. VALIDATION & PARTITION",
        "v2p_sum_rpt_sec_governance": "3. GOVERNANCE & CALIBRATION",
        "v2p_sum_rpt_sec_metrics": "4. PERFORMANCE METRICS",
        "v2p_sum_rpt_tree": "Tree",
        "v2p_sum_rpt_method": "Method / Engine",
        "v2p_sum_rpt_target": "Target",
        "v2p_sum_rpt_structure": "Nodes / Leaves / Max Depth",
        "v2p_sum_rpt_active_sample": "Active Sample",
        "v2p_sum_rpt_fingerprint": "Params Fingerprint",
        "v2p_sum_rpt_utc": "Generated UTC",
        "v2p_sum_rpt_dataset_rows": "Dataset Rows",
        "v2p_sum_rpt_dataset_cols": "Dataset Columns",
        "v2p_sum_rpt_predictors": "Predictors",
        "v2p_sum_rpt_weights": "Weight Column",
        "v2p_sum_rpt_population": "Population Filter",
        "v2p_sum_rpt_scheme": "Validation Scheme",
        "v2p_sum_rpt_train_frac": "Train Fraction",
        "v2p_sum_rpt_cv_k": "Cross-Validation Folds (CV)",
        "v2p_sum_rpt_seed": "Random Seed",
        "v2p_sum_rpt_counts": "Training / Testing (OOS) / Out-of-Time (OOT)",
        "v2p_sum_rpt_excluded_pop": "Excluded by Population",
        "v2p_sum_rpt_gov_mode": "Governance Mode",
        "v2p_sum_rpt_jeffreys": "Jeffreys Estimator",
        "v2p_sum_rpt_pd_floor": "PD Floor",
        "v2p_sum_rpt_relaxed": "Relaxed Invariants",
        "v2p_sum_rpt_overrides": "Manual Overrides",
        "v2p_sum_rpt_manual_edits": "Manual Edits",
        "v2p_sum_rpt_min_child_size": "Min Child Size",
        "v2p_sum_rpt_min_child_weight": "Min Child Weight",
        "v2p_sum_rpt_max_depth_param": "Max Depth (Parameter)",
        "v2p_sum_rpt_note": "Regulatory Note",
        "v2p_sum_rpt_no_metrics": "No out-of-sample evaluation metrics recorded yet.",
        "v2p_rules_format": "Format:",
        "v2p_rules_unseen": "Unseen policy:",
        "v2p_rules_include_audit": "Include Governance Audit Block",
        "v2p_rules_copy": "Copy Rules",
        "v2p_rules_export": "Export",
        "v2p_rules_scope_full": "All nodes",
        "v2p_rules_scope_nodes": "Selected nodes: {ids}",
        "v2p_rules_hdr_format": "Format",
        "v2p_rules_hdr_fp": "Fingerprint",
        "v2p_rules_hdr_scope": "Scope",
        "v2p_export_saved": "Exported: {name}",
        "v2p_export_failed": "Export failed: {error}",
        # --- Phase 8.0 Ola 4A: 7 MRM Dialogs V2 (DEC-31, DEC-34) ---
        "mrm2_btn_copy_tsv": "Copy Table (TSV)",
        "mrm2_btn_close": "Close",
        "mrm2_prune_preview_fmt": (
            "Selected alpha: {alpha} · Terminal nodes: {leaves} · R(T): {err}"
        ),
        "mrm2_prune_select_hint": (
            "Select a cost-complexity step to preview terminal nodes and apply pruning."
        ),
        "mrm2_prune_banking_warn": (
            "BANKING MRM: Applying CCP pruning updates the model fingerprint (-p) "
            "and invalidates OOS/OOT metrics until re-evaluated."
        ),
        "mrm2_prune_custom_warn": (
            "CUSTOM — Non-regulatory mode: pruning updates the model fingerprint "
            "and marks evaluations stale."
        ),
        "mrm2_prune_research_hint": (
            "RESEARCH — Exploratory pruning: select any alpha step to simplify "
            "the tree (reversible via Undo)."
        ),
        "mrm2_uni_depth_label": "Max depth:",
        "mrm2_uni_btn_refresh": "Recompute",
        "mrm2_uni_summary_fmt": "{n} predictor(s) evaluated · Governance: {mode}",
        "mrm2_uni_no_cuts": "—",
        "mrm2_oot_dialog_title": "Select Out-of-Time (OOT) Cohort File",
        "mrm2_oot_file_filter": (
            "Tabular Data Files (*.csv *.csv.gz *.tsv *.txt *.xlsx *.parquet *.feather);;"
            "CSV / Text (*.csv *.csv.gz *.tsv *.txt);;"
            "Excel (*.xlsx);;"
            "Parquet / Feather (*.parquet *.feather)"
        ),
        "mrm2_oot_error_title": "Out-of-Time (OOT) Cohort Load Failed",
        "mrm2_oot_error_body": (
            "Could not load the selected Out-of-Time (OOT) cohort file:\n\n{error}"
        ),
        "mrm2_oot_loaded_fmt": (
            "OOT cohort loaded ({n} rows, PSI={psi}, status={status})."
        ),
        "mrm2_oot_unverified_warn": (
            "Temporal separation not verified (no time column provided)."
        ),
        "mrm2_batch_file_filter": (
            "CSV / Parquet (*.csv *.parquet);;CSV (*.csv);;Parquet (*.parquet)"
        ),
        "mrm2_batch_same_path_err": (
            "Output file path must differ from the input dataset path."
        ),
        "mrm2_batch_research_banner": (
            "RESEARCH — Non-prudential batch prediction (raw empirical rates k/n, "
            "no Jeffreys smoothing or BCBS floor)."
        ),
        "mrm2_batch_custom_banner": (
            "CUSTOM — Non-regulatory: relaxed invariants ({invariants}). "
            "Not suitable for BCBS / IFRS 9 reporting."
        ),
        "mrm2_batch_summary_group": "Batch Scoring Summary",
        "mrm2_batch_col_field": "Field",
        "mrm2_batch_col_value": "Value",
        "mrm2_batch_row_output": "Output File",
        "mrm2_batch_row_scored": "Scored Records",
        "mrm2_batch_row_unseen": "Excluded / Unseen Records",
        "mrm2_batch_row_coverage": "Coverage (%)",
        "mrm2_batch_row_policy": "Unseen Policy",
        "mrm2_batch_row_pd_col": "Score / Segment Columns",
        "mrm2_batch_pd_col_val": "treegov_leaf_id, treegov_pd, treegov_pd_vector",
        "mrm2_batch_row_fp": "Model Fingerprint",
        "mrm2_cc_champion_tree": "Champion Tree:",
        "mrm2_cc_challenger_tree": "Challenger Tree:",
        "mrm2_cc_on_the_fly": "Train new challenger on-the-fly",
        "mrm2_cc_mixed_gov_warn": (
            "WARNING (Mixed Governance): Comparing Champion ({champ_mode}) against "
            "Challenger ({chall_mode}). Calibration metrics (PD, Brier, Hosmer-Lemeshow) "
            "are not prudentially comparable when Jeffreys or PD floor settings differ."
        ),
        "mrm2_cc_research_banner": (
            "RESEARCH — Non-prudential model comparison (no Basel regulatory verdicts)."
        ),
        "mrm2_cc_custom_banner": (
            "CUSTOM — Non-regulatory comparison: relaxed invariants ({invariants})."
        ),
        "mrm2_cc_col_model_a": "Model A (Baseline)",
        "mrm2_cc_col_model_b": "Model B (Candidate)",
        "mrm2_cc_same_tree_err": (
            "Select two different trained trees or choose on-the-fly challenger mode."
        ),
        "mrm2_cc_summary_fmt": (
            "Champion: {champ_fp} ({champ_mode}, cov {champ_cov}) · "
            "Challenger: {chall_fp} ({chall_mode}, cov {chall_cov}) · "
            "Common routed: {common}/{total}"
        ),
        "mrm2_ecl_blocked_banner": (
            "IFRS 9 / ECL Blocked: Active tree is in {mode} mode. ECL calculation is "
            "strictly restricted to BANKING governance mode (Jeffreys ON, PD Floor >= 0.05%, "
            "BCBS CRE 32.4)."
        ),
        "mrm2_ecl_prudential_notice": (
            "Prudential vs. IFRS 9 Point-in-Time (PIT) Separation: Accounting PD in the "
            "selected PD column is consumed directly without applying the BCBS CRE 32.4 "
            "prudential floor. Single-scenario simplified ECL (PD x LGD x EAD); external "
            "PIT calibration and staging triggers (DPD > 30 / 90, PD > 2x) are documented "
            "operational conventions."
        ),
        "mrm2_ecl_stamp_fmt": "Governance: {mode} · Fingerprint: {fp} · UTC: {utc}",
        "mrm2_ecl_stale_warn": (
            "MRM Notice: Active model has {overrides} manual override(s) or stale "
            "OOS/OOT evaluation metrics."
        ),
        "mrm2_ecl_lgd_ead_label": "LGD / EAD Columns:",
        "mrm2_ecl_lgd_ead_value": (
            "lgd, ead (plus exposure_id, days_past_due, pd_initial in portfolio file)"
        ),
        "mrm2_ecl_col_segment": "IFRS 9 Segment / Metric",
        "mrm2_ecl_row_accounts": "Total Portfolio Accounts",
        "override_col_justification": "Justification / Details",
        "mrm2_override_title_research": "Edit History (Manual Edits)",
        "mrm2_override_title_custom": "Audit Trail — CUSTOM (Non-regulatory)",
        "mrm2_override_stamp_fmt": (
            "Governance: {mode} · Fingerprint: {fp} · Overrides: {count}"
        ),
        "mrm2_override_empty_banking": (
            "No manual overrides recorded. Tree matches algorithmic training output."
        ),
        # --- Phase 9.1B: DEC-52, DEC-53, DEC-54, DEC-55 ---
        "defvar_list_title": "Variables",
        "defvar_role_label": "Role:",
        "defvar_tag_target": "[Target]",
        "defvar_tag_weight": "[Weight]",
        "defvar_tag_population": "[Population]",
        "defvar_tag_ignored": "[Ignored]",
        "defvar_values_group": "Observed Values",
        "defvar_valid_header": "Valid Values",
        "defvar_col_value": "Value",
        "defvar_col_count": "Count",
        "defvar_col_pct": "%",
        "defvar_observed_range_fmt": "Observed: {min_val} to {max_val}",
        "defvar_observed_empty": "Observed: —",
        "defvar_valid_count_fmt": "Valid: {n_valid} ({pct:.1f}%) · Distinct: {n_unique}",
        "defvar_missing_panel_fmt": "Missing (<NaN>): {n_missing} ({pct:.1f}%)",
        "defvar_truncated_fmt": "Showing top {shown} of {total} distinct values.",
        "defvar_target_no_ignore": "Target column cannot be set to Ignore.",
        "defvar_metadata_locked": (
            "Measurement level is locked for active Weight / Population role columns."
        ),
        "defvar_btn_intervals": "Intervals",
        "defvar_intervals_enabled_tip": (
            "Configure custom CHAID continuous binning cutpoints."
        ),
        "defvar_intervals_disabled_tip": (
            "Available only for CHAID / Exhaustive CHAID on Continuous predictor variables."
        ),
        "defvar_intervals_badge_auto": "Intervals: Automatic",
        "defvar_intervals_badge_custom": "Intervals: {n} custom cutpoint(s)",
        "v2p_rules_fmt_sql": "SQL (CASE WHEN)",
        "v2p_rules_fmt_sql_select": "SQL — Selecting cases",
        "v2p_rules_fmt_sql_assign": "SQL — Assigning values",
        "v2p_rules_fmt_python": "Python",
        "v2p_rules_fmt_decision": "Decision (IF…THEN)",
        "v2p_rules_fmt_markdown": "Markdown",
        "v2p_rules_use_labels": "Use labels",
        "v2p_rules_use_labels_tip": (
            "Display human-readable variable and class labels (available only in Decision format)."
        ),
        "v2p_rules_include_surrogates": "Include surrogates",
        "v2p_rules_surrogates_enabled_tip": (
            "Emit surrogate split fallback cascade when primary predictors are missing."
        ),
        "v2p_rules_surrogates_no_model_tip": (
            "Surrogate splits are not available for this engine or trained tree."
        ),
        "v2p_rules_surrogates_fmt_tip": (
            "Include surrogates is available only for SQL and Python formats."
        ),
        "v2p_rules_table_name": "Table:",
        "v2p_gains_fmt_hold_training": "Hold sort order constant based on Training Data",
        "v2p_gains_fmt_hold_training_tip": (
            "Lock Testing and OOT rows and charts to the Training ranking to expose "
            "rank-order reversals without re-sorting."
        ),
        "v2p_gains_order_locked_chip": "Training order held",
        "v2p_gains_sort_locked_tip": (
            "Disabled while 'Hold sort order constant based on Training Data' is active "
            "on Testing or OOT."
        ),
        "wiz2_s3_none_warning": (
            "UNVALIDATED — 100% Training: No internal OOS or CV split will be created "
            "(n_test = 0). Evaluate Out-of-Sample (OOS) will be disabled; load an external OOT cohort "
            "for independent MRM validation."
        ),
        "unvalidated_badge": "UNVALIDATED — 100% Training",
        "unvalidated_hud_tip": (
            "Model trained on 100% Training (n_test = 0). Evaluate Out-of-Sample (OOS) is disabled; "
            "Load Out-of-Time Cohort (OOT) remains available for external validation."
        ),
        "unvalidated_summary_banner": (
            "UNVALIDATED — 100% Training (n_test = 0): No internal OOS/CV validation "
            "split was performed. Load an external OOT cohort before regulatory sign-off."
        ),
        "unvalidated_summary_status_lbl": "Validation Status",
        "unvalidated_summary_status_val": "UNVALIDATED — 100% Training (n_test = 0)",
        "unvalidated_stability_banner": (
            "UNVALIDATED — 100% Training: No internal OOS or CV split is available. "
            "You can still load an external OOT cohort to evaluate stability and discrimination."
        ),
        "act_evaluate_oos_unvalidated_tip": (
            "Disabled: model trained without internal validation (100% Training). "
            "Use Load Out-of-Time Cohort (OOT) for external validation."
        ),
        # --- Phase 9.2B: DEC-56, DEC-57, DEC-58 ---
        "univariate_col_select": "Select",
        "univariate_col_type": "Type",
        "univariate_col_auc": "AUC",
        "univariate_col_leaves": "Leaves",
        "univariate_col_monotonicity": "Monotonicity",
        "univariate_col_splits": "Splits",
        "uni_type_continuous": "Continuous",
        "uni_type_ordinal": "Ordinal",
        "uni_type_nominal": "Nominal",
        "uni_mono_inc": "Monotonic ↑",
        "uni_mono_dec": "Monotonic ↓",
        "uni_mono_flat": "Flat",
        "uni_mono_non": "Non-Monotonic",
        "uni_mono_single": "Single Leaf",
        "uni_mono_na": "N/A",
        "uni_btn_compute": "Run Screening",
        "uni_quick_select_label": "Select:",
        "uni_btn_select_all": "All",
        "uni_btn_select_none": "None",
        "uni_btn_select_top_n": "Top N",
        "uni_btn_open_selected": "Open Selected Tree(s) in Workbench",
        "uni_btn_export_features": "Export Features",
        "uni_selected_count_fmt": "{n} selected",
        "uni_banner_oos": (
            "Evaluation basis: OOS Holdout — metrics computed on the out-of-sample test partition."
        ),
        "uni_banner_cv": (
            "Evaluation basis: K-Fold CV — leak-free out-of-fold mean discrimination across folds."
        ),
        "uni_banner_cv_k_fmt": (
            "Evaluation basis: {k}-Fold CV — leak-free out-of-fold mean discrimination across {k} folds."
        ),
        "uni_banner_in_sample": (
            "UNVALIDATED — In-Sample: metrics are evaluated on 100% Training data "
            "(scheme='none'). Load an external OOT cohort for independent validation."
        ),
        "uni_bulk_open_title": "Open Multiple Univariate Trees",
        "uni_bulk_open_body": (
            "You are about to open {n} univariate tree tabs in the Workbench. "
            "Do you want to continue?"
        ),
        "uni_promoted_status_fmt": "Opened {n} univariate tree tab(s) in Workbench.",
        "uni_exp_status_done_fmt": "Exported univariate features to {name} ({n} rows).",
        "uni_exp_title": "Export Univariate Features",
        "uni_exp_banking_notice": (
            "Prudential vs. PIT Separation (BANKING): the exported columns (prefixes pd and logit_pd) embed "
            "Jeffreys smoothing and the BCBS CRE 32.4 prudential PD floor (>= 0.0005), "
            "suitable for rank-ordering and scorecard features — distinct from unfloored "
            "IFRS 9 Point-in-Time (PIT) PDs."
        ),
        "uni_exp_research_notice": (
            "RESEARCH — Exploratory (Non-prudential): raw empirical event rates "
            "without Jeffreys smoothing or regulatory floor. Boundary 0/1 rates yield "
            "NULL logit unless epsilon clipping is enabled."
        ),
        "uni_exp_custom_notice": (
            "CUSTOM — Non-regulatory governance ({invariants}): confirm MRM sign-off "
            "before using exported features in production scoring."
        ),
        "uni_exp_pred_summary_fmt": "{n} predictor(s) selected: {names}",
        "uni_exp_grp_columns": "Columns to Export (Training-fitted, zero leakage)",
        "uni_exp_col_pd": "Segment PD (prefix pd)",
        "uni_exp_col_node": "Terminal Node ID (prefix node)",
        "uni_exp_col_bin": "Segment Label (prefix bin)",
        "uni_exp_col_logit_pd": "PD Logit — ln(p / (1 - p)) (prefix logit_pd)",
        "uni_exp_col_logit_pd_tip": (
            "Computes finite log-odds ln(p / (1 - p)) for binary logistic regression "
            "without emitting +/-inf."
        ),
        "uni_exp_logit_binary_only_tip": "Available only for binary classification targets.",
        "uni_exp_logit_clip_label": "Clip 0/1 extremes with epsilon:",
        "uni_exp_logit_clip_tip": (
            "When unchecked, exact 0 or 1 probabilities are exported as empty/NULL; "
            "when checked, probabilities are clipped to [eps, 1 - eps]."
        ),
        "uni_exp_col_target": "Include target column",
        "uni_exp_grp_scope": "Row Scope",
        "uni_exp_scope_train": "Training",
        "uni_exp_scope_test": "Testing (OOS)",
        "uni_exp_scope_oot": "Out-of-Time (OOT)",
        "uni_exp_scope_all": "All (with partition_split)",
        "uni_exp_include_oot_in_all": "Include loaded OOT rows in All",
        "uni_exp_scope_test_disabled_tip": "Testing is available only under Holdout validation.",
        "uni_exp_scope_oot_disabled_tip": "Load an external OOT cohort first to export OOT rows.",
        "uni_exp_format_label": "Format:",
        "uni_exp_fmt_csv": "CSV (.csv)",
        "uni_exp_fmt_parquet": "Parquet (.parquet)",
        "uni_exp_output_path_label": "Output file:",
        "uni_exp_also_sql": "Also export unified ANSI SQL script",
        "uni_exp_sql_path_label": "SQL file:",
        "uni_exp_table_name_label": "SQL table name:",
        "uni_exp_overwrite_label": "Overwrite existing output file(s)",
        "uni_exp_browse_output_title": "Save Univariate Features",
        "uni_exp_browse_sql_title": "Save Unified ANSI SQL Script",
        "uni_exp_filter_csv": "CSV Files (*.csv)",
        "uni_exp_filter_parquet": "Parquet Files (*.parquet)",
        "uni_exp_filter_sql": "SQL Scripts (*.sql)",
        "uni_exp_btn_export": "Export",
        "uni_exp_err_no_predictors": "Select at least one predictor to export.",
        "uni_exp_err_no_columns": (
            "Select at least one feature column (pd, node, bin, or logit_pd)."
        ),
        "uni_exp_err_same_sql_path": (
            "SQL output file path must differ from the dataset output file path."
        ),
        "uni_exp_row_output": "Output File",
        "uni_exp_row_sql": "SQL Script",
        "uni_exp_row_format": "Format",
        "uni_exp_row_scope": "Row Scope",
        "uni_exp_row_n_rows": "Exported Rows",
        "uni_exp_row_n_preds": "Predictors",
        "uni_exp_row_columns": "Generated Columns",
        "uni_exp_row_policy": "Unseen Policy",
        "uni_exp_row_governance": "Governance & Fingerprint",
        "uni_exp_row_excluded": "Excluded Rows (Unseen)",
        "uni_exp_row_logit_undef": "Undefined Logit Cells",
        # --- Phase 9.2C-2: Master-Detail Univariate Studio & Scope Provenance (DEC-59..60) ---
        "uni_cfg_target": "Target:",
        "uni_cfg_engine": "Engine:",
        "uni_engine_placeholder": "-- Select engine --",
        "uni_engine_required_tip": "Select a modeling engine before running univariate screening.",
        "uni_cfg_validation": "Validation:",
        "uni_cfg_governance": "Governance:",
        "uni_val_holdout": "Holdout (70% / 30%)",
        "uni_val_holdout_fmt": "Holdout ({train}% / {test}%)",
        "uni_val_cv": "Cross-Validation (5-fold)",
        "uni_val_cv_fmt": "Cross-Validation ({k}-fold)",
        "uni_val_none": "None",
        "uni_filter_search_ph": "Filter results...",
        "uni_filter_leaves_ge2": "Leaves ≥ 2",
        "uni_filter_min_gini": "Gini ≥",
        "uni_filter_type_label": "Type:",
        "uni_filter_type_all": "All",
        "uni_filter_monotonic_only": "Monotonic only",
        "uni_showing_selected_fmt": "Showing {shown} of {total} · {selected} selected",
        "uni_insp_empty": "Select a predictor to inspect bins and rules.",
        "uni_insp_bins_title": "Bins / Leaves",
        "uni_bin_col_node": "Node",
        "uni_bin_col_split": "Split Rule",
        "uni_bin_col_n": "n",
        "uni_bin_col_pct_pop": "% Pop",
        "uni_bin_col_events": "Events",
        "uni_bin_col_pd": "PD (%)",
        "uni_bin_col_logit": "Logit",
        "uni_insp_rule_title": "Rule Preview",
        "uni_rule_fmt_sql": "SQL",
        "uni_rule_fmt_python": "Python",
        "uni_rule_fmt_decision": "Decision",
        "uni_rule_fmt_markdown": "Markdown",
        "uni_btn_copy_rule": "Copy Rule",
        "uni_btn_export_bins": "Export Bins (CSV)",
        "uni_btn_bulk_rules": "Bulk Rules",
        "uni_bulk_copy_fmt": "Copy {fmt} Bundle",
        "uni_bulk_save_fmt": "Save {fmt} Bundle",
        "uni_export_bins_title": "Export Univariate Bins (CSV)",
        "uni_save_bulk_rules_title": "Save Univariate Rules Bundle",
        "uni_filter_python": "Python Scripts (*.py)",
        "uni_filter_decision": "Decision Rulebooks (*.txt)",
        "uni_filter_markdown": "Markdown Documents (*.md)",
        "uni_status_rule_copied": "Copied predictor rule to clipboard.",
        "uni_status_bins_exported_fmt": "Exported {n} bin row(s) to {name}.",
        "uni_status_bulk_rules_copied_fmt": (
            "Copied {fmt} rules bundle ({n} predictor(s)) to clipboard."
        ),
        "uni_status_bulk_rules_saved_fmt": (
            "Saved rules bundle ({n} predictor(s)) to {name}."
        ),
        "scope_univariate_chip_fmt": "UNIVARIATE · {predictor}",
        "scope_univariate_chip_tip": (
            "Single-predictor univariate screening tree (isolated from multivariate models)."
        ),
        "v2p_sum_rpt_model_scope": "Model Scope",
        "scope_multivariate_val": "MULTIVARIATE",
        "scope_univariate_val_fmt": "UNIVARIATE ({predictor})",
        # --- Phase 9.2D: Standalone Univariate Studio Window (DEC-61) ---
        "uni_dock_config_title": "Configuration",
        "uni_btn_toggle_config": "Configuration",
        "uni_tab_variables": "Variables",
        "uni_tab_parameters": "Parameters",
        "uni_run_hint_target_engine": "Select a target and an engine in Parameters",
        "uni_run_hint_target": "Select a target variable",
        "uni_run_hint_engine": "Select an engine in Parameters",
        "uni_run_hint_candidates": "Select at least one predictor",
        "uni_sec_target": "1. Target & Event of Interest",
        "uni_cfg_target_class": "Event / Interest class:",
        "uni_cfg_target_label": "Event label:",
        "uni_cfg_target_label_ph": "e.g. BAD / DEFAULT / EVENT",
        "uni_cfg_class_labels": "Class labels:",
        "uni_cls_col_value": "Value",
        "uni_cls_col_label": "Label",
        "uni_default_lbl_event_banking": "BAD",
        "uni_default_lbl_comp_banking": "GOOD",
        "uni_majority_warning_fmt": (
            "MRM Warning: Selected class ({pct:.1f}%) is a majority class (> 50%). "
            "Verify the event of interest before screening."
        ),
        "uni_sec_candidates": "2. Candidate Predictors",
        "uni_cand_search_ph": "Search candidates...",
        "uni_cand_count_fmt": "{selected} of {total} selected",
        "uni_cand_none_selected_tip": (
            "Select at least one candidate predictor to run screening."
        ),
        "uni_sec_params": "3. Study Parameters",
        "uni_kpi_evaluated": "Evaluated",
        "uni_kpi_with_splits": "With splits (≥2)",
        "uni_kpi_monotonic": "Monotonic",
        "uni_kpi_best_gini": "Best Gini",
        "uni_kpi_best_ks": "Best KS",
        "uni_rule_mode_clean": "Clean rule",
        "uni_rule_mode_mrm": "MRM header",
        "uni_rule_mode_clean_tip": (
            "Preview clean rule body immediately (Copy Rule and Bulk Rules always keep the full MRM header)."
        ),
        "uni_rule_mode_mrm_tip": (
            "Preview full MRM-governed rule including GovernanceStamp audit header."
        ),
        "uni_btn_select_all_results": "All",
        "uni_btn_clear_results": "None",
        "uni_status_running_fmt": "Running univariate screening on {n} candidate predictor(s)...",
        "uni_status_completed_fmt": (
            "Screening completed: {n} predictor(s) evaluated ({splits} with splits ≥ 2)."
        ),
        "uni_study_summary_fmt": "Target: {target} · Event: {label} · {engine} · {validation}",
        "uni_empty_ready": (
            "Select target, event class, and candidate predictors on the left, then click Run Screening."
        ),
        # --- Phase 9.2G: Async Screening & Explicit MRM Parameters (DEC-63) ---
        "uni_btn_more_params_collapsed": "▸ More parameters",
        "uni_btn_more_params_expanded": "▾ More parameters",
        "uni_param_train_pct": "Train split %:",
        "uni_param_cv_k": "Folds (k):",
        "uni_param_seed": "Random seed:",
        "uni_param_min_child_size": "Min. child size:",
        "uni_btn_cancel": "Cancel",
        "uni_status_progress_fmt": "Processing {done} / {total}: {predictor}...",
        "uni_status_cancelling": "Cancelling screening...",
        "uni_status_cancelled": "Screening cancelled. Previous results preserved.",
        "uni_status_failed": "Screening failed.",
        # --- Phase 9.2H: Explicit target, K>=3 modal guard, RESEARCH parity & 2-row bar (DEC-64) ---
        "uni_target_placeholder": "-- Select target --",
        "uni_target_required_tip": "Select a target variable first to run screening.",
        "uni_modal_warning_fmt": (
            "MRM Warning: Selected class ({pct:.1f}%) is the most frequent (modal) "
            "category in this multiclass target. Verify the event of interest before screening."
        ),
        "uni_modal_majority_warning_fmt": (
            "MRM Warning: Selected class ({pct:.1f}%) is the most frequent (modal) "
            "and majority (> 50%) category in this multiclass target. Verify the event of interest before screening."
        ),
        "uni_bar_filter_label": "Filter:",
        "uni_bar_select_label": "Select:",
        "uni_checked_count_fmt": "{selected} / {shown} checked",
        "term_banking_uni_bin_events_col": "Events",
        "term_research_uni_bin_events_col": "Events",
        "term_custom_uni_bin_events_col": "Events",
        "term_banking_uni_bin_rate_col": "PD (%)",
        "term_research_uni_bin_rate_col": "Rate (%)",
        "term_custom_uni_bin_rate_col": "Rate (%)",
        "term_banking_uni_gov_tooltip": (
            "BANKING (BCBS CRE 32.4): Jeffreys smoothing + prudential PD floor (>= 0.0005), "
            "distinct from unfloored IFRS 9 Point-in-Time (PIT) PDs."
        ),
        "term_research_uni_gov_tooltip": (
            "RESEARCH (Exploratory): raw empirical event rates without Jeffreys smoothing "
            "or regulatory probability floor."
        ),
        "term_custom_uni_gov_tooltip": (
            "CUSTOM (Non-regulatory): custom smoothing or floor settings."
        ),
        "term_banking_uni_exp_col_pd": "Segment PD (prefix pd)",
        "term_research_uni_exp_col_pd": "Raw Leaf Probability (prefix pd)",
        "term_custom_uni_exp_col_pd": "Leaf Probability (prefix pd)",
        "term_banking_uni_exp_col_logit": "PD Logit — ln(p / (1 - p)) (prefix logit_pd)",
        "term_research_uni_exp_col_logit": "Logit — ln(p / (1 - p)) (prefix logit_pd)",
        "term_custom_uni_exp_col_logit": "Logit — ln(p / (1 - p)) (prefix logit_pd)",
        # Phase 9.3 (DEC-66..71) — Dynamic Advanced Options, 1-SE Pruning & Weight Stratification
        "wiz2_adv_tab_stopping": "Stopping Rules",
        "wiz2_adv_tab_chaid": "CHAID",
        "wiz2_adv_tab_crt": "C&RT",
        "wiz2_adv_tab_quest": "QUEST",
        "wiz2_adv_tab_engine": "Engine",
        "wiz2_adv_tab_pruning": "Pruning",
        "wiz2_adv_tab_priors": "Priors",
        "wiz2_adv_tab_costs": "Costs",
        "wiz2_adv_min_parent_size": "Min. parent node size:",
        "wiz2_adv_min_parent_tip": "Minimum physical observations required in a parent node before attempting a split (>= 2).",
        "wiz2_adv_chi2_method": "Chi-Square test method:",
        "wiz2_adv_chi2_pearson": "Pearson chi-square",
        "wiz2_adv_chi2_lr": "Likelihood Ratio (G²)",
        "wiz2_adv_allow_split_merged": "Allow re-splitting of merged categories (Kass 1980 §3.4)",
        "wiz2_adv_allow_split_merged_tip": "Evaluate binary re-splits of merged compound groups with >= 3 categories in classic CHAID.",
        "wiz2_adv_allow_split_merged_disabled_tip": "Unavailable in Exhaustive CHAID: the exhaustive merge trajectory already explores all merges down to 2 groups.",
        "wiz2_adv_bonferroni_adjust": "Apply Bonferroni multiplicity adjustment (recommended)",
        "wiz2_adv_bonferroni_warn": "MRM Warning: Disabling Kass Bonferroni adjustment inflates family-wise Type I error risk and is recorded in the model fingerprint.",
        "wiz2_adv_crt_criterion": "Splitting criterion:",
        "wiz2_adv_crt_gini": "Gini",
        "wiz2_adv_crt_twoing": "Twoing",
        "wiz2_adv_crt_ordered_twoing": "Ordered Twoing",
        "wiz2_adv_prune_auto_chk": "Automatically prune when growing (Grow && Prune)",
        "wiz2_adv_prune_auto_tip": "Grow a maximal tree and select the optimal cost-complexity subtree using validation risk.",
        "wiz2_adv_prune_unvalidated_tip": "Unavailable when Validation Scheme is 'No validation (100% Training)': Holdout or K-Fold CV is required to estimate risk and SE.",
        "wiz2_adv_prune_min_risk": "Minimum risk (0-SE)",
        "wiz2_adv_prune_se_rule": "Standard-error rule",
        "wiz2_adv_prune_se_mult": "SE multiplier:",
        "wiz2_adv_prune_se_hint": "0.00 = Minimum Risk · 1.00 = Classic Breiman 1-SE rule (smallest subtree within R_min + m·SE).",
        "wiz2_adv_priors_training": "From training data (empirical)",
        "wiz2_adv_priors_equal": "Equal across all classes (1 / K)",
        "wiz2_adv_priors_custom": "Custom class priors",
        "wiz2_adv_priors_col_class": "Class",
        "wiz2_adv_priors_col_prior": "Prior",
        "wiz2_adv_priors_normalize": "Normalize to 1.0",
        "wiz2_adv_priors_sum_fmt": "Sum = {total} (must equal 1.000000)",
        "wiz2_adv_priors_sum_invalid": "Invalid priors: every entry must be finite and > 0.0",
        "wiz2_adv_priors_adj_costs": "Adjust priors using misclassification costs (altered priors)",
        "wiz2_adv_priors_adj_costs_tip": "Compute Breiman altered priors pi'(j) proportional to C(j) * pi(j) from the active cost matrix.",
        "wiz2_adv_priors_adj_costs_disabled_tip": "Configure a non-uniform misclassification cost matrix in the Costs tab to enable altered priors.",
        "wiz2_adv_costs_scope_growth": "Observed (rows) × Predicted (columns). Active in split growth, pruning, and terminal assignment. Non-uniform costs are hashed into the SHA-256 fingerprint.",
        "wiz2_adv_costs_scope_terminal": "Observed (rows) × Predicted (columns). Applied to minimum-expected-cost terminal assignment (does not alter CHAID split statistics). Non-uniform costs are hashed into the SHA-256 fingerprint.",
        "wiz2_adv_costs_symmetric": "Symmetric",
        "wiz2_adv_costs_copy_upper": "Copy Upper → Lower",
        "wiz2_adv_costs_copy_lower": "Copy Lower → Upper",
        "wiz2_adv_costs_reset": "Reset Uniform (1.0)",
        "wiz2_adv_costs_invalid": "Invalid cost matrix: off-diagonal entries must be finite numbers >= 0.0.",
        "wiz2_s3_stratify_label": "Stratify by:",
        "wiz2_s3_stratify_count": "Row count",
        "wiz2_s3_stratify_weight": "Sample weight",
        "wiz2_s3_stratify_hint_no_weight": "Requires a weight column in Step 2",
        "wiz2_s3_stratify_disabled_no_weight_tip": "Select a sample weight column in Step 2 to enable weighted mass stratification.",
        "wiz2_s3_stratify_disabled_none_tip": "Stratification is not applicable when Validation Scheme is 'No validation (100% Training)'.",
        "wiz2_s3_stratify_active_tip": "Balance train/test or CV folds by physical row count or by cumulative sample weight mass.",
        "menu_model_grow_and_prune": "Grow Tree and Prune (1-SE)",
        "act_grow_prune_unsupported_engine_tip": "Automated 1-SE pruning is available only for C&RT and QUEST engines.",
        "act_grow_prune_unvalidated_tip": "Automated 1-SE pruning requires Holdout or K-Fold CV validation (disabled for 100% Training).",
        "prune_btn_auto_se": "Auto-Prune (m-SE)",
        "prune_btn_auto_se_tip": "Select and apply the smallest subtree within R_min + m·SE using independent validation risk.",
        "msg_model_auto_pruned": "Auto-pruned ({se}-SE): alpha={alpha}, terminal leaves={leaves}.",
        "v2p_sum_rpt_criterion": "Splitting Criterion",
        "v2p_sum_rpt_chi2_method": "Chi-Square Method",
        "v2p_sum_rpt_min_parent_size": "Min Parent Size",
        "v2p_sum_rpt_bonferroni_warn": "Bonferroni Warning",
        "v2p_sum_rpt_priors": "Class Priors",
        "v2p_sum_rpt_priors_adj_costs": "adjusted by costs",
        "v2p_sum_rpt_cost_matrix": "Cost Matrix",
        "v2p_sum_rpt_cost_matrix_active": "Active (non-uniform, SHA-256 tracked)",
        "v2p_sum_rpt_auto_prune": "Auto-Prune Rule",
        "v2p_sum_rpt_mrm_warnings": "MRM Warnings",
        "v2p_sum_rpt_stratify_by": "Stratify By",
        "v2p_sum_rpt_weight_balance": "Weight Balance",
        "v2p_sum_rpt_weight_drift_fmt": "Max mass drift: {pct}%",
        # Phase 9.3D (DEC-72) — Live MRM Audit Hardening
        "prune_unpruned_tag": "Unpruned",
        "prune_btn_restore_unpruned": "Restore Unpruned",
        "msg_model_unpruned": "Restored unpruned tree ({n} nodes).",
        "prune_imbalanced_collapse_note": (
            "MRM Note: Under uniform 0-1 misclassification costs on an imbalanced portfolio, "
            "all splits collapse to 1 leaf at alpha = 0.0000 because majority-class prediction "
            "minimizes unweighted 0-1 error. To retain risk-differentiating subtrees during pruning, "
            "configure asymmetric Costs or Equal (1/K) Priors in Advanced Options."
        ),
        "hud_lbl_engine": "Engine:",
        "wiz2_adv_costs_hdr_actual": "Actual: {label}",
        "wiz2_adv_costs_hdr_predicted": "Predicted: {label}",
        "wiz2_adv_costs_example_fmt": (
            "Example: to penalize missing an event {event} predicted as {other}, "
            "increase cell row Actual: {event} × column Predicted: {other}."
        ),
        "wiz2_adv_priors_adj_costs_inline_hint": "Requires non-uniform costs in the Costs tab.",
        # --- Phase 9.4 Interactive Tree Editing (DEC-77) ---
        "menu_tree_interactive_section": "Interactive Editing",
        "menu_tree_grow_one_level": "Grow Tree One Level",
        "menu_tree_remove_one_level": "Remove Tree One Level",
        "menu_tree_grow_branch": "Grow Branch",
        "menu_tree_remove_branch": "Remove Branch",
        "menu_tree_select_surrogate": "Select Surrogate",
        "menu_tree_move_left": "Move Node Left",
        "menu_tree_move_right": "Move Node Right",
        "ctx_grow_one_level": "Grow Node One Level",
        "ctx_grow_branch": "Grow Branch",
        "ctx_select_predictor": "Select Predictor",
        "ctx_select_surrogate": "Select Surrogate",
        "ctx_define_split": "Define Split",
        "ctx_move_left": "Move Node Left",
        "ctx_move_right": "Move Node Right",
        "ctx_edit_locked_tip": "Switch to Training sample to perform structural edits.",
        "mrm_strip_reason_hint": "Document the business, risk, or analytical rationale for this edit...",
        "mrm_strip_custom_banner": (
            "CUSTOM governance mode — non-regulatory parameters active. "
            "A structured MRM justification is still required for audit traceability."
        ),
        "mrm_strip_counter_fmt": "{n}/{min_n} non-whitespace characters minimum ({mode} MRM)",
        "mrm_strip_research_optional": "Optional in RESEARCH mode (recorded in the audit trail if provided).",
        "iedit_def_mrm_hint_warn_fmt": "MRM justification: {n} / {min_n} min characters",
        "iedit_def_mrm_hint_ok_fmt": "✓ Valid MRM justification ({n})",
        "iedit_def_apply_tip_mrm_fmt": "Enter at least {min_n} non-whitespace characters in the MRM justification to enable Apply ({n}/{min_n}).",
        "iedit_def_apply_tip_split_invalid": "Resolve the split specification errors above to enable Apply.",
        "iedit_btn_apply": "Apply",
        "iedit_quick_node_fmt": "{action} — Node {node_id}",
        "iedit_msg_ccp_committed": "Active CCP prune committed as base; earlier undo entries cleared.",
        "iedit_err_univariate": "Structural edits are only available for multivariate trees.",
        "iedit_err_requires_leaf": "This action requires a terminal leaf node.",
        "iedit_err_requires_internal": "This action requires an internal split node.",
        "iedit_err_no_cache": "Retrain the model to enable interactive re-fitting.",
        "iedit_err_no_score_split": "The active engine does not support scoring manual splits.",
        "iedit_err_no_surrogate_support": "The active engine has no surrogate split capability.",
        "iedit_err_no_surrogates": "No surrogate splits are available for this node.",
        "iedit_err_root_no_move": "The root node has no siblings to reorder.",
        "iedit_err_threshold_no_move": "Threshold splits have a fixed left (<=) / right (>) order.",
        "iedit_err_already_leftmost": "This node is already the leftmost sibling.",
        "iedit_err_already_rightmost": "This node is already the rightmost sibling.",
        "iedit_skip_constant": "Constant at node",
        "iedit_skip_no_split": "No valid split",
        "iedit_skip_min_child": "Violates minimum child size/weight",
        "iedit_badge_current": "Current",
        "iedit_ineligible_tip_fmt": "Ineligible predictor: {reason}",
        "iedit_col_improvement": "Improvement",
        "iedit_col_delta_i": "ΔI",
        "iedit_col_stat_quest": "F (QUEST)",
        "iedit_col_p_value": "p-value",
        "iedit_col_g2": "G²",
        "iedit_col_f_stat": "F",
        "iedit_col_chi2": "Chi-square",
        "iedit_col_adj_p": "Adj. p",
        "iedit_col_predictor": "Predictor",
        "iedit_col_type": "Type",
        "iedit_col_branches": "Branches",
        "iedit_col_split_preview": "Split Preview",
        "iedit_col_rank": "Rank",
        "iedit_col_lambda_w": "Agreement λ_w",
        "iedit_sel_pred_title": "Select Predictor — Node {node_id}",
        "iedit_sel_pred_header_fmt": "Node {node_id} (n = {n}) · Engine: {engine} · Current: {current}",
        "iedit_none_leaf": "None (leaf)",
        "iedit_quest_single_pred_note": (
            "Note: QUEST p-values reflect single-predictor forced evaluation "
            "and are not directly comparable to training-time Bonferroni adjustments."
        ),
        "iedit_btn_copy_tsv": "Copy TSV",
        "iedit_btn_apply_split": "Apply Split",
        "iedit_sel_surr_title": "Select Surrogate — Node {node_id}",
        "iedit_sel_surr_header_fmt": "Node {node_id} · Engine: {engine} · Primary: {current}",
        "iedit_surr_tooltip_fmt": "Raw agreement: {agreement} | Majority: {majority} | n_used: {n_used} | invert: {invert}",
        "iedit_btn_promote_surrogate": "Promote Surrogate",
        "iedit_def_title": "Define Split — Node {node_id}",
        "iedit_def_node_fmt": "Node {node_id} (n = {n})",
        "iedit_def_arity_binary": "{engine} · Binary (2 branches)",
        "iedit_def_arity_multi": "{engine} · Multiway (≥ 2 branches)",
        "iedit_def_predictor_lbl": "Predictor:",
        "iedit_def_preview_title": "Live Split Preview (Training rows)",
        "menu_file_close_project": "Close Project",
        "dlg_close_project_body": (
            "Close the current project and clear all open trees? "
            "Unsaved changes will be lost."
        ),
        "menu_window_close_univariate": "Close Only Univariate Trees [U]",
        "menu_window_close_all": "Close All Project Trees",
        "dlg_close_univariate_body": (
            "Close {n} univariate tree(s) [U]? "
            "Multivariate trees will be preserved."
        ),
        "dlg_close_all_trees_body": (
            "Close all {n} open tree(s)? "
            "The loaded dataset will remain available."
        ),
        "msg_no_univariate_trees": "No univariate trees [U] are currently open.",
        "inspection_mode_banner": (
            "Project loaded in inspection mode — retrain the model to enable "
            "interactive tree growth or split editing."
        ),
        "iedit_grow_no_split_title": "Unable to Expand Node",
        "iedit_grow_no_split_body": (
            "The node could not be split automatically under the current "
            "stopping criteria ({detail}).\n\n"
            "Use 'Select Predictor' or 'Define Split' to force an "
            "analytical split manually."
        ),
        "iedit_grow_reason_rama_insuficiente": "insufficient observations to meet minimum branch size",
        "iedit_grow_reason_sin_split": "no statistically valid split was found",
        "iedit_grow_reason_min_parent": "node size is below the minimum parent size",
        "iedit_grow_reason_min_child": "child branches would be below the minimum child size",
        "iedit_grow_reason_max_depth": "maximum allowed tree depth was reached",
        "iedit_grow_reason_pure": "the node is already pure (single class)",
        "iedit_grow_reason_generic": "stopping rules prevented further automatic splitting",
        "iedit_col_node": "Branch",
        "iedit_col_range_cats": "Range / Categories",
        "iedit_col_n": "n",
        "iedit_def_deciles_fmt": "Observed range: [{lo}, {hi}] · Deciles: {deciles}",
        "iedit_def_cutpoint_fmt": "Cutpoint {n}:",
        "iedit_def_non_increasing_err": "Cutpoints must be strictly increasing.",
        "iedit_btn_add_cutpoint": "Add Cutpoint",
        "iedit_btn_remove_cutpoint": "Remove Cutpoint",
        "iedit_btn_add_cut": "Add Cut",
        "iedit_btn_remove_cut": "Remove Cut",
        "iedit_ord_cut_active": "── [CUT] ──",
        "iedit_ord_cut_inactive": "· · · (no cut) · · ·",
        "iedit_btn_new_group": "New Group",
        "iedit_btn_delete_group": "Delete Group",
        "iedit_btn_move_left": "Move Left",
        "iedit_btn_move_right": "Move Right",
        "iedit_nom_group_fmt": "Group {n}",
        "iedit_nom_cov_complete": "100% categories assigned",
        "iedit_nom_unassigned_fmt": "{n} unassigned",
        "iedit_nom_duplicate_err": "Duplicate category assignment detected.",
        "iedit_nom_empty_group_err": "Every group must contain at least one category.",
        "iedit_nom_arity_binary_err": "Binary engine requires exactly 2 groups.",
        "iedit_nom_arity_multi_err": "At least 2 groups are required.",
        "wiz2_s4_banking_floor_tip": (
            "Prudential PD floor (BCBS CRE 32.4 minimum 0.0005). Any value >= 0.0005 "
            "with Jeffreys Bayesian smoothing active remains strictly BANKING."
        ),
        "about_brand_subtitle": "RISK SEGMENTATION WORKBENCH",
        "gov_details_title": "Governance Configuration Diagnostics",
        "gov_details_custom_intro": (
            "This project uses a non-regulatory CUSTOM governance configuration "
            "(loaded from an external, scripted, or legacy artifact) that relaxes "
            "one or more prudential BANKING invariants."
        ),
        "gov_details_std_intro": (
            "Active governance configuration for the selected model tree."
        ),
        "gov_details_mode_lbl": "Active mode:",
        "gov_details_invariants_lbl": "Relaxed invariants:",
        "gov_details_guidance": (
            "To restore full regulatory compliance (SR 11-7 / BCBS CRE 32.4), "
            "retrain the model in BANKING mode with Jeffreys smoothing enabled "
            "and a PD floor >= 0.0005."
        ),
        "mrm_cat_business_policy": "Business Policy",
        "mrm_cat_monotonicity": "Monotonicity",
        "mrm_cat_regulatory_alignment": "Regulatory Alignment",
        "mrm_cat_low_sample_stability": "Low Sample Stability",
        "mrm_cat_other": "Other",
        "pred_type_continuous": "Continuous",
        "pred_type_ordinal": "Ordinal",
        "pred_type_nominal": "Nominal",
        "iedit_sel_pred_hint_none": (
            "Select an eligible candidate predictor row to enable Apply Split."
        ),
        "iedit_sel_pred_hint_no_eligible": (
            "No eligible candidate predictors are available to split this node."
        ),
        "iedit_def_err_min_child_size": (
            "One or more branches fall below the minimum child node size."
        ),
        "iedit_def_err_min_child_weight": (
            "One or more branches fall below the minimum child node weight."
        ),
        "iedit_def_err_empty_branch": (
            "Every branch must contain at least one training observation."
        ),
        "iedit_def_err_binary_required": (
            "This engine requires a strictly binary split (2 branches)."
        ),
        "iedit_def_err_out_of_bounds": (
            "Cutpoints must lie strictly within the observed predictor range."
        ),
        "iedit_def_err_invalid_spec": (
            "The proposed split specification is not valid for this node."
        ),
        "prune_zone_manual_title": "Manual Subtree Pruning",
        "prune_zone_auto_title": "Automated Breiman m-SE Pruning",
        "defvar_intervals_reason_engine": (
            "CHAID intervals apply only when using a CHAID or Exhaustive CHAID engine."
        ),
        "defvar_intervals_reason_role": (
            "CHAID intervals apply only to predictor variables (not Target, Weight, or Population)."
        ),
        "defvar_intervals_reason_non_cont": (
            "CHAID intervals apply only to Continuous predictor variables."
        ),
        "mrm2_ecl_warn_both": (
            "MRM notice: this model has {overrides} manual override(s) and pending or stale "
            "OOS/OOT validation metrics. Re-evaluate validation before regulatory reporting."
        ),
        "mrm2_ecl_warn_overrides_only": (
            "MRM notice: this model has {overrides} manual override(s) recorded in the audit trail."
        ),
        "mrm2_ecl_warn_stale_only": (
            "MRM notice: OOS/OOT validation metrics are pending or stale. Re-evaluate validation "
            "before regulatory reporting."
        ),
        "mrm2_ecl_csv_hint": (
            "Select a scored portfolio tabular file containing pd_current, lgd, ead, exposure_id, "
            "days_past_due, and pd_initial to enable Calculate."
        ),
        "mrm2_cc_empty_hint": (
            "Configure Champion, Challenger, and evaluation dataset above, then click Execute "
            "to compute comparative discrimination and calibration metrics."
        ),
        "wiz2_s1_btn_configure_pop_ok": "Included Categories",
        "wiz2_s1_btn_configure_pop_ok_fmt": "Included Categories ({sel}/{total})",
        "wiz2_pop_dlg_title": "Population Filter — Included Categories",
        "wiz2_pop_dlg_search_placeholder": "Search values...",
        "wiz2_pop_dlg_select_all": "Select All",
        "wiz2_pop_dlg_clear_all": "Clear All",
        "wiz2_pop_dlg_counter_fmt": "{sel} of {total} categories included",
        "wiz2_adv_max_depth_tip": (
            "0 = root node only (interactive construction from Node 0); "
            "1–20 = automatic tree depth."
        ),
        "iedit_ord_col_category": "Category",
        "iedit_ord_col_n": "n",
        "iedit_ord_col_group": "Group",
        "iedit_ord_col_cut_below": "Cut Below",
        "mrm2_cc_btn_export_report": "Export Report",
        "mrm2_cc_export_dialog_title": "Export Comparison Report",
        "mrm2_cc_export_filter": "CSV Report (*.csv);;Markdown Report (*.md)",
        "node_tip_predicted": "Predicted",
        "node_tip_impurity": "Impurity (I_G)",
        "node_tip_reason": "Reason",
        "node_tip_split": "Split",
        "node_tip_pruned_override": "Manual override: Pruned [P]",
        # --- DEC-81: Institutional finish (Pass 1) ---
        "dec81_algo_family_classical": "Classical Recursive Partitioning",
        "dec81_algo_family_specialized": "Specialized Engines",
        "dec81_algo_catalog_label": "Algorithm catalog",
        "dec81_algo_empty_prompt": "Select an algorithm in the catalog to inspect its technical specification and MRM requirements.",
        "dec81_algo_lbl_family": "Family",
        "dec81_algo_lbl_arity": "Split arity",
        "dec81_algo_arity_multi": "Multi-way",
        "dec81_algo_arity_binary": "Binary",
        "dec81_algo_lbl_targets": "Supported target types",
        "dec81_algo_tgt_binary": "Binary",
        "dec81_algo_tgt_categorical": "Categorical (multiclass)",
        "dec81_algo_tgt_continuous": "Continuous",
        "dec81_algo_lbl_caps": "Active capabilities",
        "dec81_algo_cap_pruning": "Cost-Complexity Pruning",
        "dec81_algo_cap_surrogates": "Surrogate Splits",
        "dec81_algo_cap_costs": "Misclassification Costs & Priors",
        "dec81_algo_cap_merging": "Multi-way Category Merging",
        "dec81_algo_lbl_citation": "Primary reference",
        "dec81_algo_lbl_governance": "MRM governance note",
        "dec81_algo_desc_chaid": "Chi-square automatic interaction detection. Grows multi-way trees by merging predictor categories that are statistically indistinguishable and splitting on the most significant predictor.",
        "dec81_algo_desc_chaid_exhaustive": "Exhaustive variant of CHAID. Keeps merging categories until only two groups remain and then selects the best-supported partition, which reduces the sensitivity to the merging threshold.",
        "dec81_algo_desc_crt": "Classification and Regression Trees. Grows strictly binary trees by searching the split with the largest impurity reduction, with cost-complexity pruning and surrogate splits for missing values.",
        "dec81_algo_desc_quest": "Quick, Unbiased, Efficient Statistical Tree. Chooses the split variable with significance tests before selecting the cut point, removing the bias toward predictors with many levels. Splits are binary.",
        "dec81_algo_gov_chaid": "Bonferroni multiplicity adjustment limits spurious splits. Every run is exactly reproducible from its immutable SplitConfig and SHA-256 params_fingerprint.",
        "dec81_algo_gov_chaid_exhaustive": "Bonferroni-adjusted p-values govern every split. The frozen SplitConfig and its SHA-256 params_fingerprint guarantee exact reproducibility of the merge path.",
        "dec81_algo_gov_crt": "Cost-complexity pruning limits overfitting. Priors and misclassification costs are part of the SplitConfig fingerprint, so results reproduce exactly.",
        "dec81_algo_gov_quest": "Unbiased variable selection avoids favouring high-cardinality predictors. The configuration is frozen in SplitConfig and fingerprinted with SHA-256 for exact reproducibility.",
        "btn_accept": "OK",
        "dec81_sc_title": "Keyboard Shortcuts Reference",
        "dec81_sc_col_action": "Action",
        "dec81_sc_col_shortcut": "Shortcut",
        "dec81_sc_cat_file": "File",
        "dec81_sc_cat_edit": "Edit",
        "dec81_sc_cat_tree": "Tree & Canvas",
        "dec81_sc_cat_mrm": "Validation & MRM",
        "dec81_sc_cat_window": "Window & Help",
        "dec81_sc_wheel_action": "Zoom the tree canvas",
        "dec81_sc_wheel_keys": "Ctrl + Mouse Wheel",
        "dec81_gg_title": "Governance Modes Guide",
        "dec81_gg_intro": "TreeGov provides two official governance modes in the GUI. The mode is chosen in the wizard, stamped on the tree and enforced consistently by every downstream dialog and export.",
        "dec81_gg_col_topic": "Control",
        "dec81_gg_mode_banking": "BANKING — MRM / IFRS 9",
        "dec81_gg_mode_research": "RESEARCH — Raw",
        "dec81_gg_row_purpose": "Intended use",
        "dec81_gg_row_estimator": "Probability estimator",
        "dec81_gg_row_floor": "PD floor",
        "dec81_gg_row_immutable": "Configuration immutability",
        "dec81_gg_row_fingerprint": "Reproducibility stamp",
        "dec81_gg_row_interventions": "Manual interventions",
        "dec81_gg_banking_purpose": "Regulated credit-risk models validated under MRM and IFRS 9 expectations.",
        "dec81_gg_research_purpose": "Exploratory and academic analysis on raw empirical rates.",
        "dec81_gg_banking_estimator": "Jeffreys estimator (Beta(½, ½) prior) smooths every node probability.",
        "dec81_gg_research_estimator": "Raw empirical frequencies, no smoothing.",
        "dec81_gg_banking_floor": "0.0005 (BCBS CRE 32.4, non-sovereign exposures); it can only be raised.",
        "dec81_gg_research_floor": "No PD floor is applied.",
        "dec81_gg_both_immutable": "SplitConfig is a frozen configuration: a trained tree cannot be silently altered.",
        "dec81_gg_both_fingerprint": "A SHA-256 params_fingerprint stamps the full configuration.",
        "dec81_gg_banking_interventions": "MRM justification is mandatory (category plus a reason of at least 10 characters) and is stored in the audit trail.",
        "dec81_gg_research_interventions": "Justification is optional (category defaults to Other); interventions are still recorded.",
        "dec81_gg_footer": "Models loaded from external or legacy artifacts that relax BANKING invariants are shown as CUSTOM (non-regulatory) and flagged with an amber banner.",
        "menu_help_academic_refs": "Academic & Regulatory References",
        "dec81_ar_title": "Academic & Regulatory References",
        "dec81_ar_intro": "Primary sources behind the algorithms, statistics and governance controls. Links open the official DOI or publisher page in your browser.",
        "dec81_ar_search_placeholder": "Filter references (author, year, topic)...",
        "dec81_ar_counter_fmt": "{shown} of {total} references shown",
        "dec81_ar_no_match": "No references match the filter.",
        "dec81_ar_cat_chaid": "CHAID & Exhaustive CHAID",
        "dec81_ar_cat_crt": "C&RT & Pruning",
        "dec81_ar_cat_quest": "QUEST",
        "dec81_ar_cat_stats": "Validation, Inference & MRM Statistics",
        "dec81_ar_cat_regulatory": "Regulatory Frameworks",
        "dec81_ar_open_source": "Open source",
        "dec81_ar_reg_sr117": "Supervisory guidance on model risk management: development, validation, governance and use of models.",
        "dec81_ar_reg_bcbs": "Basel Framework, IRB approach risk components: probability of default estimation and floors.",
        "dec81_ar_reg_eba": "EBA guidelines on PD estimation, LGD estimation and the treatment of defaulted exposures.",
        "dec81_ar_reg_ifrs9": "Financial Instruments: classification, measurement and the expected credit loss impairment model.",
        "btn_reset": "Reset",
        "gains_copy_full_panel": "Copy full panel (KPIs + 5 charts)",
        "gains_copy_this_chart": "Copy this chart (PNG)",
        "gains_copy_full_panel_ctx": "Copy full panel (PNG)",
        "gains_copy_chart_cumulative": "Cumulative Gains",
        "gains_copy_chart_ks": "KS Curve",
        "gains_copy_chart_roc": "ROC Curve",
        "gains_copy_chart_response": "Response Rate",
        "gains_copy_chart_lift": "Lift",
        "explorer_ctx_rename_project": "Rename Project",
        "explorer_ctx_save_project_as": "Save Project As",
        "dlg_rename_project_title": "Rename Project",
        "dlg_rename_project_label": "Project name:",
        "dlg_rename_project_err_empty": "Project name cannot be empty.",
        "dlg_rename_project_err_max_len": "Project name must be at most {max_len} characters.",
        "node_card_title_fmt": "Node {id}",
        "node_card_col_category": "Category",
        "uni_no_split_1_leaf": "No split (1 leaf)",
        "v2p_alert_none": "None",
        "v2p_alert_warning": "Warning",
        "v2p_alert_critical": "Critical",
        "v2p_sum_rpt_target_class_fmt": "{target} (class={cls})",
        "v2p_sum_scheme_holdout": "Holdout",
        "v2p_sum_scheme_cv": "Cross-validation (CV)",
        "v2p_sum_scheme_none": "No validation",
        "v2p_gov_label_banking": "BANKING — MRM Validated",
        "v2p_gov_label_research": "RESEARCH — Exploratory (Non-prudential)",
        "v2p_gov_label_custom_fmt": "CUSTOM — Non-regulatory ({details})",
        "menu_help_user_manual": "User Manual",
        "dec87_manual_title": "TreeGov User Manual",
        "dec87_manual_search_placeholder": "Search manual (e.g. Gini, PSI, CHAID, MCP)...",
        "dec87_manual_btn_prev": "Previous",
        "dec87_manual_btn_next": "Next",
        "dec87_manual_matches_fmt": "{n} matches",
        "dec87_manual_matches_none": "No matches",
        "dec87_manual_btn_open_browser": "Open in Browser",
        "dec87_manual_toc_header": "Contents",
        "dec87_manual_browser_fallback_title": "Offline User Manual",
        "dec87_manual_browser_fallback_body": "The system could not open the browser automatically. The offline HTML5 manual was saved to:\n{path}",
        "dec87_manual_doc_link_notice": "Reference document '{name}' is available in the TreeGov documentation repository.",
    },
    "es": {
        "window_title": "TreeGov — Risk Segmentation Workbench",
        "menu_file": "Archivo",
        "menu_edit": "Editar",
        "menu_view": "Ver",
        "menu_format": "Formato",
        "menu_analysis": "Análisis",
        "menu_tree": "Árbol",
        "menu_window": "Ventana",
        "menu_help": "Ayuda",
        "menu_file_new_wizard": "Asistente de nuevo modelo",
        "menu_file_open": "Abrir dataset",
        "menu_file_exit": "Salir",
        "menu_edit_undo": "Deshacer",
        "menu_format_node_display": "Presentación de nodos",
        "menu_analysis_var_types": "Definir tipos de variable",
        "menu_window_tile": "Mosaico",
        "menu_model_train": "Entrenar",
        "menu_model_evaluate_oos": "Evaluar muestra de prueba (OOS)",
        "menu_model_view_cv": "Ver validación cruzada (CV)",
        "cv_report_title": "Reporte de validación cruzada",
        "cv_report_fold_header": "Métricas por fold",
        "menu_model_load_oot": "Cargar cohorte fuera de tiempo (OOT)",
        "menu_model_prune": "Podar Árbol",
        "prune_dialog_title": "Podar Árbol (Coste-Complejidad)",
        "prune_col_alpha": "Alpha",
        "prune_col_terminal_nodes": "Nodos terminales",
        "prune_col_error": "Error (R)",
        "prune_btn_apply": "Aplicar poda",
        "prune_btn_close": "Cerrar",
        "prune_no_sequence": "El árbol no se puede podar más.",
        "msg_model_pruned": "Poda aplicada: alpha={alpha} ({n} nodos)",
        "menu_view_theme": "Tema",
        "menu_view_theme_light": "Claro",
        "menu_view_theme_dark": "Oscuro",
        "menu_view_language": "Idioma",
        "menu_view_language_en": "English",
        "menu_view_language_es": "Español",
        "menu_view_toggle_left": "Panel izquierdo",
        "menu_view_toggle_right": "Panel de propiedades",
        "menu_help_about": "Acerca de TreeGov",
        "panel_left_title": "Explorador de proyecto",
        "panel_tree_map": "Mapa del árbol",
        "panel_data_viewer": "Visor de datos",
        "data_viewer_empty": "Cargue un dataset para previsualizarlo.",
        "data_viewer_truncated": "Mostrando {shown} de {total} filas.",
        "panel_center_title": "Espacio de trabajo",
        "panel_right_title": "Propiedades",
        "tab_welcome_title": "Bienvenido",
        "status_ready": "Listo",
        "status_session": "Sesión",
        "status_theme": "Tema",
        "status_mode": "Modo",
        "about_title": "Acerca de TreeGov",
        "about_body": (
            "Herramienta de segmentación de riesgo con gobernanza MRM/IFRS 9 "
            "nativa.\nVersión {version} · Licencia Apache 2.0"
        ),
        "about_description": (
            "Herramienta de segmentación de riesgo con gobernanza MRM/IFRS 9 nativa."
        ),
        "about_version_license": "Versión {version} · Licencia Apache 2.0",
        "about_mrm_refs": (
            "Alineación MRM y Regulatoria: "
            "SR 11-7 · BCBS CRE 32.4 · EBA/GL/2017/16 · IFRS 9"
        ),
        "about_meta_author": "Autor",
        "about_meta_contact": "Contacto",
        "about_meta_repository": "Repositorio",
        "about_meta_mrm": "Marco MRM",
        "about_mrm_frameworks": "SR 11-7 · BCBS CRE 32.4 · EBA/GL/2017/16 · IFRS 9",
        "about_copyright": "© 2026 Marco Rengel · Apache 2.0",
        "brand_subtitle": "Risk Segmentation Workbench",
        # --- Phase 2.1: transactional wizard ---
        "wizard_title": "Asistente de nuevo modelo",
        "wizard_next": "Siguiente",
        "wizard_back": "Atrás",
        "wizard_finish": "Finalizar",
        "wizard_cancel": "Cancelar",
        "step1_title": "Paso 1 — Selección del motor",
        "step1_subtitle": "Elija el algoritmo de partición.",
        "step1_desc_chaid": (
            "CHAID — fusión multirrama de categorías con corrección de "
            "Bonferroni (Kass, 1980)"
        ),
        "step1_desc_chaid_exhaustive": (
            "CHAID exhaustivo — fusión hasta el agotamiento "
            "(Biggs, de Ville y Suen, 1991)"
        ),
        "step1_desc_crt": (
            "C&RT — partición binaria por Gini/varianza con splits surrogate "
            "(Breiman et al., 1984)"
        ),
        "step1_desc_quest": (
            "QUEST — selección insesgada de variable con corte QDA "
            "univariante (Loh y Shih, 1997)"
        ),
        "step2_title": "Paso 2 — Predictores y objetivo",
        "step2_subtitle": "Elija el objetivo binario y al menos un predictor.",
        "step2_subtitle_no_target": "Seleccione un objetivo",
        "step2_subtitle_multiclass": (
            "Elija un objetivo multiclase y al menos un predictor."
        ),
        "step2_target_label": "Variable objetivo:",
        "step2_target_placeholder": "— Seleccione columna target —",
        "step2_available": "Predictores disponibles",
        "step2_selected": "Predictores seleccionados",
        "step2_hint_min_one": "Seleccione al menos un predictor para continuar.",
        "step2_class_group_title": "Clase de interés y etiquetas",
        "step2_class_hint": (
            "Edite la etiqueta legible de cada clase y elija la clase "
            "de interés."
        ),
        "step2_class_col_label": "Etiqueta",
        "step2_class_col_value": "Valor",
        "step2_class_col_count": "Filas",
        "step2_class_col_interest": "Interés",
        "step2_class_warning_majority": (
            "Aviso: la clase de interés seleccionada es la clase mayoritaria."
        ),
        # Humanized default labels for a binary 0/1 target (step 2 class
        # table): value 0 = Bueno, value 1 = Malo (class of interest).
        "class_label_good": "Bueno",
        "class_label_bad": "Malo",
        # --- Phase 3.2.h: sample weighting in wizard ---
        "wizard_weight_label": "Columna de pesos:",
        "wizard_weight_none": "(sin pesos)",
        "wizard_weight_warning": (
            "Aviso: la columna seleccionada tiene valores cero, negativos "
            "o faltantes. Todos los pesos deben ser estrictamente positivos "
            "y sin nulos."
        ),
        "wizard_weight_hint": (
            "Los pesos por muestra ajustan el modelo a la población "
            "objetivo. Las filas con peso cero deben excluirse antes de "
            "cargar."
        ),
        "wizard_population_label": "Columna de población:",
        "wizard_population_none": "(sin filtro de población)",
        "wizard_population_hint": (
            "Las filas cuyo valor de población no esté en la lista de OK "
            "se excluyen del entrenamiento y la evaluación, y se reportan "
            "por separado."
        ),
        "wizard_population_warning": (
            "Aviso: la columna seleccionada tiene valores faltantes (NaN). "
            "Codifíquelos como string en el CSV antes de continuar."
        ),
        "wizard_population_ok_title": "Filtro de población",
        "wizard_population_ok_hint": (
            "Marque todas las categorías que deban incluirse en la población. "
            "Cada categoría no marcada se convierte en un motivo de exclusión."
        ),
        "wizard_population_ok_col_value": "Valor",
        "wizard_population_ok_col_count": "Filas",
        "wizard_population_ok_col_ok": "Incluida",
        "wizard_train_error_title": "Error al entrenar el modelo",
        "wizard_train_error_body": (
            "No se pudo entrenar el árbol de decisión con la configuración seleccionada:\n\n{error}"
        ),
        "step3_title": "Paso 3 — Esquema de validación",
        "step3_subtitle": "Partición holdout estratificada (Hamilton-Hare).",
        "step3_scheme_none": "Sin validación (100% entrenamiento)",
        "step3_scheme_partition": "Partición (Holdout)",
        "step3_scheme_cv": "Validación cruzada",
        "step3_cv_notice": (
            "La validación cruzada está activa. El modelo final se entrenará "
            "con el 100% de los datos. La evaluación reporta media ± "
            "desviación estándar sobre k folds."
        ),
        "step3_cv_k_label": "Folds (k):",
        "step3_none_notice": (
            "Deshabilitado bajo gobernanza MRM (SR 11-7): la validación "
            "fuera de muestra (Holdout o Validación cruzada) es obligatoria."
        ),
        "step3_seed_label": "Semilla aleatoria",
        "step3_train_label": "Entrenamiento",
        "step3_test_label": "Prueba",
        "step3_split_title": "Partición Entrenamiento / Prueba",
        "reports_warning_recall_zero": "Aviso: el umbral actual clasifica todos los registros como buenos. Ajuste el umbral para obtener recall > 0.",
        "step4_title": "Paso 4 — Gobernanza MRM",
        "step4_subtitle": "Regularización y controles regulatorios.",
        "step4_govmode_title": "Modo de gobernanza",
        "step4_govmode_banking": "Banca (MRM / IFRS 9)",
        "step4_govmode_banking_desc": (
            "Estimador de Jeffreys ON · PD Floor 0.0005 (BCBS CRE 32.4, no soberano)"
        ),
        "step4_govmode_research": "Investigación (crudo)",
        "step4_govmode_research_desc": (
            "Estimador de Jeffreys OFF · sin PD Floor"
        ),
        "step4_apply_jeffreys": "Aplicar corrección de Jeffreys",
        "step4_max_depth": "Profundidad máxima",
        "step4_min_child": "Tamaño mínimo de hijo",
        "step4_pd_floor": "PD floor",
        "step4_summary_label": "Resumen",
        "step4_summary_engine": "Motor",
        "step4_advanced_options": "Opciones avanzadas",
        "adv_dialog_title": "Opciones avanzadas",
        "adv_tab_stopping": "Reglas de parada",
        "adv_tab_chaid": "CHAID",
        "adv_tab_costs": "Costes",
        "adv_costs_hint": (
            "Costes de clasificación errónea (filas: clase real; "
            "columnas: clase predicha). La diagonal se fija a 0 y los "
            "valores deben ser ≥ 0. Solo targets binarios en esta fase."
        ),
        "adv_costs_invalid": (
            "Celda inválida en la matriz de costos ({row}, {col}): ingresa "
            "un número finito mayor o igual que 0."
        ),
        "adv_chaid_alpha_merge": "Alfa de fusión",
        "adv_chaid_alpha_split": "Alfa de partición",
        "adv_chaid_pending": (
            "Los alfa de CHAID se conectarán al backend en la Fase "
            "3.11.c/d; por ahora aplican los defaults del motor (0.05)."
        ),
        "step4_govmode_banking_short": "Bancario",
        "step4_govmode_research_short": "Investigación",
        "security_warning_title": "Aviso de seguridad",
        "security_warning_body": "Esta aplicación procesa datos localmente. Los logs DEBUG (logs/) y los reportes HTML exportados contienen información sensible del modelo (nombres de columnas, PDs, conteos por segmento). No comparta estos archivos. Limpie el directorio de logs cuando termine su análisis.",
        "step4_min_child_weight": "Peso mínimo por rama (masa ponderada)",
        "step4_min_child_weight_hint": "Poner 0 para desactivar. Solo aplica si se declara una columna de pesos en el Paso 2.",
        "dlg_open_dataset_title": "Abrir dataset",
        "dlg_open_dataset_filter": (
            "Archivos de datos tabulares (*.csv *.csv.gz *.tsv *.txt *.xlsx *.parquet *.feather);;"
            "CSV / Texto (*.csv *.csv.gz *.tsv *.txt);;"
            "Excel (*.xlsx);;"
            "Parquet / Feather (*.parquet *.feather)"
        ),
        "msg_model_trained": "Modelo entrenado: {method} ({n} nodos)",
        "msg_error_title": "TreeGov — Error",
        # --- Phase 2.2: interactive tree viewer ---
        "tab_tree": "Árbol",
        "tree_empty": "Entrene un modelo para visualizar el árbol (Ctrl+N).",
        "tree_hdr_nodes": "nodos",
        "tree_hdr_nodes_terminal": "nodos terminales",
        "tree_hdr_fp": "Huella",
        "tree_large_warning": (
            "Árbol grande ({n} nodos). Considere reducir max_depth o "
            "aplicar poda coste-complejidad."
        ),
        "tree_zoom_in": "Acercar (Ctrl++)",
        "tree_zoom_out": "Alejar (Ctrl+-)",
        "tree_zoom_fit": "Ajustar (Ctrl+0)",
        "tree_node_terminal": "Terminal",
        "tree_node_total": "Total",
        "tree_terminal_reason_max_depth": "profundidad máxima alcanzada",
        "tree_terminal_reason_min_child": "tamaño mínimo de hijo",
        "tree_terminal_reason_podado": "podado",
        "tree_terminal_reason_sin_split": "sin split válido",
        "tree_terminal_reason_rama_insuficiente": "rama hija insuficiente",
        "tree_groups": "grupos",
        "tree_node_events": "eventos",
        "tree_node_pd": "PD",
        "tree_prop_node": "Nodo",
        "tree_prop_depth": "Profundidad",
        "tree_prop_pd_jeffreys": "PD (Jeffreys)",
        "tree_prop_pd_final": "PD (final, operativa en nodos terminales)",
        "tree_prop_floor_note": "PD floor activo (BCBS CRE 32.4)",
        "tree_prop_terminal_reason": "Motivo de nodo terminal",
        "tree_prop_predictor": "Predictor",
        "tree_prop_statistic": "Estadístico",
        "tree_prop_gain": "Ganancia de impureza",
        "tree_prop_branch": "Rama",
        "tree_prop_method": "Método",
        "hud_group_dataset": "Dataset",
        "hud_group_node": "Nodo Seleccionado",
        "hud_group_rule": "Regla de Partición",
        "hud_lbl_file": "Archivo:",
        "hud_lbl_rows": "Registros:",
        "hud_lbl_cols": "Variables:",
        "hud_lbl_pop": "Población:",
        "hud_lbl_events": "Eventos:",
        "hud_lbl_bad_rate": "Tasa de malos:",
        "hud_lbl_rule_var": "Variable:",
        "hud_lbl_rule_cond": "Condición:",
        "hud_lbl_rule_stat": "Estadístico:",
        "hud_lbl_rule_p": "Valor p:",
        "leaf_reason_rama_insuficiente": "Tamaño de rama insuficiente",
        "leaf_reason_profundidad_maxima": "Profundidad máxima alcanzada",
        "leaf_reason_nodo_puro": "Nodo puro",
        "leaf_reason_sin_split_significativo": "Sin división significativa",
        "leaf_reason_sin_predictores": "Sin predictores elegibles",
        "leaf_reason_podado": "Rama podada",
        "leaf_reason_min_child_size": "Tamaño mínimo de hijo alcanzado",
        "leaf_reason_min_child_weight": "Peso mínimo de hijo alcanzado",
        "tree_prop_empty": (
            "Entrene un modelo y seleccione un nodo para ver sus propiedades."
        ),
        "tab_oos_oot_title": "OOS / OOT",
        "oos_section_title": "Validación fuera de muestra",
        "oos_label_sample": "Muestra",
        "oos_label_auc": "AUC",
        "oos_label_ks": "KS",
        "oos_label_gini": "Gini (2·AUC-1)",
        "oos_label_pr_auc": "PR-AUC",
        "oos_label_brier": "Brier",
        "oos_label_brier_skill": "Habilidad de Brier",
        "oos_label_hl": "Hosmer-Lemeshow",
        "oos_label_pd_mean": "PD media",
        "oos_roc_title": "Puntos de la curva ROC",
        "oot_section_title": "Monitoreo fuera de tiempo",
        "oot_label_psi": "PSI",
        "oot_label_csi": "CSI",
        "oot_label_gini_drop": "Caída de Gini",
        "oot_gini_alert_msg": "Degradación crítica",
        "inversion_badge_title": "Gini negativo detectado",
        "inversion_badge_message": "El modelo ordena las clases en dirección opuesta; verifique si la clase de interés está invertida.",
        "inversion_button_label": "Invertir clase de interés y reentrenar",
        "inversion_confirm_title": "¿Invertir la clase de interés?",
        "inversion_confirm_message": "Se invertirá la clase de interés y se reentrenará el modelo con los mismos predictores, motor y parámetros. ¿Desea continuar?",
        "inversion_log_narrative": "Clase de interés invertida: {from_class} -> {to_class}. Modelo reentrenado con configuración idéntica tras Gini negativo fuera de muestra.",
        "status_stable": "ESTABLE",
        "status_moderate": "MODERADO",
        "status_unstable": "INESTABLE",
        "status_undetermined": "INDETERMINADO",
        "status_critical": "CRÍTICO",
        "status_warning": "PREVENTIVO",
        "status_none": "SIN ALERTA",
        "oos_oot_no_model": "Entrene un modelo para calcular las métricas OOS/OOT.",
        "oos_oot_no_oos": "Sin muestra OOS (partición no habilitada).",
        "oos_oot_no_oot": "Sin cohorte OOT cargada.",
        "tab_reports_title": "Reportes",
        # --- Phase 2.4.c: reports panel ---
        "reports_partition_label": "Partición:",
        "reports_view_label": "Vista:",
        "reports_view_terminal": "Por nodo terminal",
        "reports_view_bucket": "Por bucket",
        "reports_buckets_label": "Buckets:",
        "reports_threshold_label": "Umbral:",
        "reports_refresh": "Actualizar",
        "reports_export_html": "Exportar HTML",
        "reports_col_label": "Etiqueta",
        "reports_col_pd": "PD",
        "reports_col_n": "N",
        "reports_col_good": "Buenos",
        "reports_col_bad": "Malos",
        "reports_col_bad_rate": "Tasa malos",
        "reports_col_n_cum": "N acum",
        "reports_col_bad_cum": "Malos acum",
        "reports_col_bad_rate_cum": "Tasa malos acum",
        "reports_col_lift_cum": "Lift acum",
        "reports_col_n_decum": "N desacum",
        "reports_col_bad_decum": "Malos desacum",
        "reports_col_bad_rate_decum": "Tasa malos desacum",
        "reports_matrix_title": "Matriz de clasificación",
        "reports_matrix_pred_bad": "Predicho malo",
        "reports_matrix_pred_good": "Predicho bueno",
        "reports_matrix_tp": "TP",
        "reports_matrix_tn": "TN",
        "reports_matrix_fp": "FP",
        "reports_matrix_fn": "FN",
        "reports_matrix_precision": "Precisión",
        "reports_matrix_recall": "Recall",
        "reports_matrix_f1": "F1",
                "reports_matrix_bad_capture_rate": "Tasa captura malos",
        "reports_summary_title": "Resumen",
        "reports_export_title": "Exportar HTML",
        "reports_partition_train": "Entrenamiento",
        "reports_partition_oos": "OOS",
        "reports_partition_oot": "OOT",
        "reports_col_n_good": "Buenos",
        "reports_col_n_bad": "Malos",
        "reports_col_n_bad_cum": "Malos acum",
        "reports_col_n_bad_decum": "Malos desacum",
        "reports_matrix_corner": "",
        "reports_matrix_actual_good": "Real bueno",
        "reports_matrix_actual_bad": "Real malo",
        "reports_sum_n_total": "Total",
        "reports_sum_n_good": "Buenos",
        "reports_sum_n_bad": "Malos",
        "reports_sum_bad_rate_global": "Tasa malos",
        "reports_sum_ks": "KS",
        "reports_sum_auc": "AUC",
        "reports_sum_gini": "Gini",
        # --- Phase 2.4.c.2.c: HTML export ---
        "reports_export_save": "Guardar como",
        "reports_export_close": "Cerrar",
        "reports_export_saved_title": "Exportación exitosa",
        "reports_export_saved_body": "HTML guardado en:\n{path}",
        "reports_export_error_title": "Error al exportar",
        "reports_export_error_body": "No se pudo guardar el archivo:\n{error}",
        "reports_export_file_filter": "Archivos HTML (*.html)",
        "reports_export_default_filename": "treegov_report.html",
        "reports_export_hint": "Vista previa abajo. Use 'Guardar como' para guardar el archivo.",
        "reports_export_empty": "Nada que exportar. Entrene un modelo primero.",
        "reports_export_doc_title": "Reporte TreeGov",
        "reports_matrix_accuracy": "Exactitud",
        "reports_sum_n_per_class": "N por clase",
        "reports_matrix_title_multiclass": (
            "Matriz de clasificación (clase de interés vs resto)"
        ),
        "reports_matrix_pred_prefix": "Pred:",
        "reports_matrix_actual_prefix": "Real:",
        "tab_gains": "Ganancias",
        "tab_risks": "Riesgos",
        "tab_rules": "Reglas",
        "tab_summary": "Resumen",
        "panel_governance": "Gobernanza",
        "governance_fingerprint": "Huella",
        "governance_mode": "Modo",
        "governance_view_audit": "Ver Auditoría",
        "step2_btn_move_one": "Mover seleccionado",
        "step2_btn_move_back_one": "Devolver seleccionado",
        "step2_btn_move_all": "Mover todos",
        "step2_btn_move_back_all": "Devolver todos",
        # --- Phase 6: batch scoring and Champion-Challenger ---
        "menu_analysis_batch": "Puntuación por lotes",
        "menu_analysis_cc": "Comparación Campeón-Retador",
        # --- Phase 7: IFRS 9 / ECL ---
        "menu_analysis_ecl": "Pérdida Crediticia Esperada (IFRS 9 / ECL)",
        "ecl_dlg_title": "Cálculo IFRS 9 / ECL",
        "ecl_input_csv": "Archivo de cartera puntuada:",
        "ecl_input_dialog_title": "Seleccionar archivo de cartera puntuada",
        "ecl_pd_col": "Columna de PD:",
        "ecl_eir": "Tasa EIR (%):",
        "ecl_apply_eir": "Aplicar descuento",
        "ecl_btn_calculate": "Calcular",
        "ecl_col_metric": "Métrica",
        "ecl_col_value": "Valor",
        "ecl_stage_1": "Etapa 1 (12m)",
        "ecl_stage_2": "Etapa 2 (Vida)",
        "ecl_stage_3": "Etapa 3 (Vida)",
        "ecl_total_staged": "ECL Total (IFRS 9 por Etapa)",
        "ecl_total_12m": "ECL Total 12m",
        "ecl_total_lifetime": "ECL Total Vida",
        "batch_dlg_title": "Puntuación por Lotes",
        "cc_dlg_title": "Campeón-Retador",
        "dlg_input_csv": "CSV de entrada:",
        "dlg_output_csv": "CSV de salida:",
        "dlg_eval_csv": "CSV de evaluación:",
        "dlg_challenger_engine": "Motor del retador:",
        "dlg_target": "Columna objetivo:",
        "dlg_weight_col": "Columna de pesos:",
        "dlg_unseen_policy": "Política de no vistos:",
        "dlg_chunksize": "Tamaño de lote:",
        "dlg_include_rules": "Incluir reglas de decisión",
        "dlg_btn_browse": "Examinar",
        "dlg_btn_run": "Ejecutar",
        "dlg_btn_cancel": "Cancelar",
        "dlg_col_metric": "Métrica",
        "dlg_col_champion": "Campeón",
        "dlg_col_challenger": "Retador",
        "dlg_col_delta": "Delta",
        # Aliases consumed by scoring_dialogs.py (kept separate from the
        # menu contract above so both public naming schemes remain stable).
        "scoring_btn_browse": "Examinar",
        "scoring_btn_execute": "Ejecutar",
        "scoring_csv_filter": (
            "Archivos de datos tabulares (*.csv *.csv.gz *.tsv *.txt *.xlsx *.parquet *.feather);;"
            "CSV / Texto (*.csv *.csv.gz *.tsv *.txt);;"
            "Excel (*.xlsx);;"
            "Parquet / Feather (*.parquet *.feather)"
        ),
        "scoring_policy_label": "Política de no vistos:",
        "unseen_policy_exclude": "Excluir categorías no vistas",
        "unseen_policy_error": "Lanzar error con categorías no vistas",
        "unseen_policy_majority": "Usar fallback de mayoría",
        "batch_dialog_title": "Puntuación por Lotes",
        "batch_input_label": "Archivo de entrada:",
        "batch_output_label": "Archivo de salida:",
        "batch_chunksize_label": "Tamaño de lote:",
        "batch_include_rules_label": "Incluir reglas de decisión",
        "batch_input_dialog_title": "Seleccionar archivo de entrada",
        "batch_output_dialog_title": "Seleccionar archivo de salida",
        "batch_success_title": "Puntuación por lotes completada",
        "batch_success_body": (
            "Salida: {output}\nTotal: {total}\nPuntuadas: {scored}\n"
            "Excluidas: {excluded}\nFallbacks a mayoría: {fallbacks}"
        ),
        "cc_dialog_title": "Campeón-Retador",
        "cc_eval_label": "Archivo de evaluación:",
        "cc_eval_dialog_title": "Seleccionar archivo de evaluación",
        "cc_engine_label": "Motor del retador:",
        "cc_target_label": "Columna objetivo:",
        "cc_weight_label": "Columna de pesos:",
        "cc_n_groups_label": "Número de grupos:",
        "cc_params_label": "Parámetros del retador:",
        "cc_params_invalid": (
            "Parámetros del retador no válidos. Use pares clave=valor "
            "separados por comas."
        ),
        "cc_col_metric": "Métrica",
        "cc_col_champion": "Campeón",
        "cc_col_challenger": "Retador",
        "cc_col_delta": "Delta (Retador − Campeón)",
        "cc_result_summary": (
            "Campeón: {champion}\nRetador: {challenger}\n"
            "Filas enrutables comunes: {common}"
        ),
        "menu_analysis_univariate": "Estudio Univariado (Cribado masivo)",
        "univariate_title": "Árboles Univariados",
        "univariate_col_predictor": "Predictor",
        "univariate_col_gini": "Gini",
        "univariate_col_ks": "KS",
        "univariate_col_cuts": "Cortes",
        "univariate_btn_copy": "Copiar TSV",
        "univariate_btn_export": "Exportar CSV",
        "univariate_empty": (
            "Seleccione el Objetivo y parámetros del estudio y haga clic en "
            "Calcular para cribar todos los predictores candidatos."
        ),
        # --- Phase 3.11.d: context menu + Manual Override Log ---
        "menu_tree_grow": "Crecer Árbol",
        "menu_tree_prune_branch": "Podar Rama",
        "menu_tree_prune_confirm_title": "Podar Rama",
        "menu_tree_prune_confirm_body": (
            "Podar el nodo {node_id} registrará una intervención manual en "
            "el Manual Override Log y alterará el fingerprint del modelo. "
            "¿Continuar?"
        ),
        "menu_tree_select_predictor": "Seleccionar Predictor",
        "menu_tree_define_split": "Definir División",
        "override_title": "Registro de Intervenciones Manuales",
        "override_empty": "No se han aplicado intervenciones manuales.",
        "override_col_time": "Hora",
        "override_col_node": "Nodo",
        "override_col_action": "Acción",
        "override_col_fp_before": "Huella Antes",
        "override_col_fp_after": "Huella Después",
        # --- Phase 3.6.e.1 + Phase 8.0 (DEC-33): tri-state governance terms ---
        "term_banking_pd": "PD",
        "term_research_pd": "Probabilidad",
        "term_custom_pd": "Probabilidad (No reg.)",
        "term_banking_bad_rate": "Tasa de malos",
        "term_research_bad_rate": "Tasa de evento",
        "term_custom_bad_rate": "Tasa de evento (No reg.)",
        "term_banking_capture_rate": "Tasa de captura de malos",
        "term_research_capture_rate": "Tasa de captura",
        "term_custom_capture_rate": "Tasa de captura",
        "term_banking_event": "Malo",
        "term_research_event": "Evento",
        "term_custom_event": "Evento",
        "term_banking_no_event": "Bueno",
        "term_research_no_event": "No evento",
        "term_custom_no_event": "No evento",
        "term_banking_class_interest": "Clase de interés",
        "term_research_class_interest": "Clase de interés",
        "term_custom_class_interest": "Clase de interés",
        "term_banking_default": "Default",
        "term_research_default": "Resultado",
        "term_custom_default": "Resultado",
        "term_banking_menu_validation": "Validación y MRM",
        "term_research_menu_validation": "Análisis",
        "term_custom_menu_validation": "Análisis (No reg.)",
        "term_banking_act_oot": "Cargar cohorte fuera de tiempo (OOT)",
        "term_research_act_oot": "Evaluación fuera de tiempo",
        "term_custom_act_oot": "Evaluación OOT (No reg.)",
        "term_banking_act_batch": "Puntuación por lotes",
        "term_research_act_batch": "Predicción por lotes",
        "term_custom_act_batch": "Predicción por lotes (No reg.)",
        "term_banking_act_cc": "Comparación Campeón-Retador",
        "term_research_act_cc": "Comparación de modelos",
        "term_custom_act_cc": "Comparación de modelos (No reg.)",
        "term_banking_act_audit_trail": "Ver bitácora de auditoría",
        "term_research_act_audit_trail": "Historial de ediciones manuales",
        "term_custom_act_audit_trail": "Bitácora de ediciones (No reg.)",
        "term_banking_stab_low": "ESTABLE",
        "term_research_stab_low": "Cambio bajo",
        "term_custom_stab_low": "Cambio bajo (No reg.)",
        "term_banking_stab_mod": "MODERADO",
        "term_research_stab_mod": "Cambio moderado",
        "term_custom_stab_mod": "Cambio moderado (No reg.)",
        "term_banking_stab_high": "INESTABLE",
        "term_research_stab_high": "Cambio alto",
        "term_custom_stab_high": "Cambio alto (No reg.)",
        "term_banking_stab_undet": "INDETERMINADO",
        "term_research_stab_undet": "Indeterminado",
        "term_custom_stab_undet": "Indeterminado",
        "term_banking_gains_resp_n": "Malos: n",
        "term_research_gains_resp_n": "Eventos: n",
        "term_custom_gains_resp_n": "Eventos: n",
        "term_banking_gains_resp_pct": "PD (%)",
        "term_research_gains_resp_pct": "Tasa evento (%)",
        "term_custom_gains_resp_pct": "Tasa (Custom) %",
        "menu_view_explorer": "Explorador del Proyecto",
        "menu_view_treemap": "Mapa del Árbol",
        "menu_view_dataviewer": "Visor de Datos",
        "menu_file_export_sql": "Exportar SQL",
        "menu_file_export_python": "Exportar Python",
        "menu_file_export_markdown": "Exportar Markdown",
        "export_sql_dialog_title": "Exportar SQL",
        "export_python_dialog_title": "Exportar Python",
        "export_markdown_dialog_title": "Exportar Markdown",
        "export_sql_filter": "Archivos SQL (*.sql)",
        "export_python_filter": "Archivos Python (*.py)",
        "export_markdown_filter": "Archivos Markdown (*.md)",
        "export_sql_default_filename": "treegov_model.sql",
        "export_python_default_filename": "treegov_model.py",
        "export_markdown_default_filename": "treegov_model.md",
        "reports_no_model": "Entrene un modelo para ver los reportes.",
        # --- Phase 3.12.d: Rules tab (RulesPanel) ---
        "rules_title": "Reglas de clasificación",
        "rules_format_label": "Formato:",
        "rules_format_markdown": "Markdown",
        "rules_format_sql": "SQL",
        "rules_format_python": "Python",
        "rules_node_filter": "Nodo seleccionado:",
        "rules_node_all": "(árbol completo)",
        "rules_empty": "Entrene un modelo para ver las reglas.",
        "rules_btn_refresh": "Actualizar",
        "rules_btn_copy": "Copiar",
        "rules_btn_export": "Exportar",
        "rules_export_title": "Exportar reglas",
        "rules_export_saved": "Reglas guardadas en:\n{path}",
        "rules_export_error": "No se pudo guardar el archivo:\n{error}",
        # --- Phase 3.12.e: Summary tab (SummaryPanel) ---
        "summary_title": "Resumen del modelo",
        "summary_section_model": "Modelo",
        "summary_section_dataset": "Dataset",
        "summary_section_partition": "Partición",
        "summary_section_governance": "Gobernanza",
        "summary_section_validation": "Validación",
        "summary_section_overrides": "Intervenciones manuales",
        "summary_section_event_log": "Bitácora de la sesión",
        "summary_field_method": "Método:",
        "summary_field_fingerprint": "Huella:",
        "summary_field_nodes": "Nodos:",
        "summary_field_terminal": "Nodos terminales:",
        "summary_field_max_depth": "Profundidad máxima:",
        "summary_field_classes": "Clases:",
        "summary_field_target": "Objetivo:",
        "summary_field_predictors": "Predictores:",
        "summary_field_weights": "Columna de pesos:",
        "summary_field_population": "Columna de población:",
        "summary_field_cost_matrix": "Matriz de costos:",
        "summary_field_scheme": "Esquema:",
        "summary_field_train_frac": "Fracción de entrenamiento:",
        "summary_field_seed": "Semilla:",
        "summary_field_cv_k": "Pliegues de validación cruzada (CV):",
        "summary_field_n_train": "Filas de entrenamiento:",
        "summary_field_n_test": "Filas de prueba:",
        "summary_field_n_oot": "Filas fuera de tiempo (OOT):",
        "summary_field_n_excluded_population": (
            "Filas excluidas por población:"
        ),
        "summary_field_apply_jeffreys": "Estimador de Jeffreys:",
        "summary_field_pd_floor": "Piso de PD:",
        "summary_field_min_child_size": "Tamaño mínimo de hijo:",
        "summary_field_min_child_weight": "Peso mínimo de hijo:",
        "summary_field_max_depth_param": "Profundidad máxima (parámetro):",
        "summary_yes": "Sí",
        "summary_no": "No",
        "summary_none": "—",
        "summary_empty": "Entrene un modelo para ver el resumen.",
        "summary_btn_refresh": "Actualizar",
        "summary_btn_copy": "Copiar",
        "summary_btn_export": "Exportar",
        "summary_export_title": "Exportar resumen",
        "summary_export_saved": "Resumen guardado en:\n{path}",
        "summary_export_error": "No se pudo guardar el archivo:\n{error}",
        # --- Phase 3.12.f: Node-filtered DataViewer ---
        "data_viewer_partition_label": "Partición:",
        "data_viewer_partition_train": "Entrenamiento",
        "data_viewer_partition_oos": "Prueba (OOS)",
        "data_viewer_partition_oot": "Fuera de tiempo (OOT)",
        "data_viewer_partition_all": "Todas las filas",
        "data_viewer_node_hint": "Filas del nodo {node_id}",
        "data_viewer_node_empty": (
            "No hay casos para el nodo y la partición seleccionados."
        ),
        # --- Phase 3.12.g / DEC-81: Gains, KS & ROC diagnostic curves ---
        "gains_chart_title_cumulative": "Ganancias acumuladas",
        "gains_chart_title_response": "Tasa de respuesta",
        "gains_chart_title_lift": "Elevación",
        "gains_chart_title_ks": "Curva KS",
        "gains_chart_title_roc": "Curva ROC",
        "gains_chart_axis_percentile": "Percentil",
        "gains_chart_axis_fpr": "No Eventos % (FPR)",
        "gains_chart_empty": "No hay tabla de ganancias que dibujar.",
        "gains_chart_ref_random": "Azar",
        "gains_chart_ref_mean_fmt": "Media: {pct}",
        "gains_chart_ref_base": "Base (1.0x)",
        "gains_chart_legend_events": "Eventos (TPR)",
        "gains_chart_legend_non_events": "No Eventos (FPR)",
        "gains_chart_ks_annot_fmt": "KS = {ks:.1f}%",
        "gains_chart_roc_annot_fmt": "AUC = {auc:.3f} · Gini = {gini:.3f}",
        "gains_chart_kpi_gini": "Gini",
        "gains_chart_kpi_ks": "KS",
        "gains_chart_kpi_ks_val_fmt": "{ks:.1f}% (@ {pop:.0f}% pob.)",
        "gains_chart_kpi_auc": "AUC",
        "gains_chart_kpi_max_lift": "Lift Máx.",
        "gains_chart_tooltip_fmt": "{node}\nPob. Acumulada: {pop}\n{metric}: {val}",
        "gains_chart_tooltip_ks_fmt": "{node}\nPob. Acumulada: {pop}\nEventos (TPR): {tpr}\nNo Eventos (FPR): {fpr}\nKS: {ks}",
        "gains_chart_tooltip_roc_fmt": "{node}\nFPR: {fpr}\nTPR: {tpr}",
        # --- Phase 8.0 (Ola 2A): Shell v2 menus, banners, locks, and badges ---
        "menu_file_new_project": "Nuevo proyecto",
        "menu_file_open_project": "Abrir proyecto",
        "menu_file_save_project": "Guardar proyecto",
        "menu_file_save_project_as": "Guardar proyecto como",
        "menu_file_new_tree": "Nuevo árbol",
        "menu_file_export": "Exportar",
        "menu_file_revert_project": "Revertir a lo guardado",
        "menu_edit_redo": "Rehacer",
        "menu_edit_copy": "Copiar",
        "menu_edit_copy_tree_image": "Copiar imagen del árbol",
        "menu_edit_find_node": "Buscar nodo",
        "menu_edit_select_terminal": "Seleccionar nodos terminales",
        "menu_edit_select_terminal_all": "Todos los nodos terminales",
        "menu_edit_select_terminal_rule": "Por regla / Top-N",
        "menu_edit_clear_selection": "Limpiar selección",
        "menu_view_node": "Nodo",
        "act_node_table": "Solo tabla",
        "act_node_chart": "Solo gráfico",
        "act_node_both": "Tabla y gráfico",
        "sample_combo_tooltip": "Vista de muestra activa",
        "term_rule_title": "Seleccionar nodos terminales (por regla)",
        "term_rule_min_n": "Población mín. (n >=):",
        "term_rule_min_rate": "{metric} mín. (%):",
        "term_rule_max_rate": "{metric} máx. (%):",
        "term_rule_preview": "Nodos terminales coincidentes: {matched} de {total}",
        "defvar_pick_title": "Seleccionar variable a definir",
        "defvar_pick_label": "Variable:",
        "menu_view_sample": "Muestra",
        "menu_view_sample_train": "Entrenamiento",
        "menu_view_sample_test": "Prueba (OOS)",
        "menu_view_sample_oot": "Fuera de tiempo (OOT)",
        "menu_view_orientation": "Orientación",
        "menu_view_orient_td": "Arriba hacia abajo",
        "menu_view_orient_lr": "Izquierda a derecha",
        "menu_view_orient_rl": "Derecha a izquierda",
        "menu_view_zoom": "Zoom",
        "menu_view_zoom_100": "100%",
        "menu_view_panels": "Paneles",
        "menu_view_panel_project_map": "Proyecto y mapa",
        "menu_view_panel_hud": "Inspector y HUD de gobernanza",
        "menu_view_reset_layout": "Restablecer diseño",
        "menu_view_format_active": "Formato de vista activa",
        "menu_tree_define_variable": "Definir variable",
        "menu_tree_advanced_options": "Opciones avanzadas",
        "menu_window_close_active": "Cerrar esta pestaña",
        "menu_window_close_others": "Cerrar todas menos esta",
        "menu_window_next_tree": "Árbol siguiente",
        "menu_window_prev_tree": "Árbol anterior",
        "menu_help_shortcuts": "Referencia de atajos de teclado",
        "menu_help_governance_guide": "Guía de modos de gobernanza",
        "menu_help_node_colors_guide": "Guía de colores de nodos",
        "uni_export_err_no_coordinator": "Contexto de sesión no disponible: las opciones OOS/OOT y logit están deshabilitadas.",
        "dec92_nc_title": "Guía de colores de nodos",
        "dec92_nc_intro": (
            "TreeGov codifica el modo de gobernanza activo directamente en el encabezado de cada "
            "tarjeta de nodo para distinguir de un vistazo los semáforos de riesgo crediticio "
            "regulatorio de los árboles exploratorios neutros."
        ),
        "dec92_nc_section_banking": "Modo BANKING — Semáforos de riesgo relativo (respecto a la tasa raíz r0)",
        "dec92_nc_col_color": "Color del encabezado",
        "dec92_nc_col_band": "Regla / banda",
        "dec92_nc_col_meaning": "Interpretación y umbrales",
        "dec92_nc_blue_label": "Azul",
        "dec92_nc_blue_band": "Nodo raíz (r0)",
        "dec92_nc_blue_meaning": (
            "Tasa de referencia del portafolio r0. Los colores de todos los nodos descendientes "
            "se calibran dinámicamente respecto a esta tasa raíz."
        ),
        "dec92_nc_green_label": "Verde",
        "dec92_nc_green_band": "Riesgo relativo bajo (r < 0,7 · r0)",
        "dec92_nc_green_meaning": (
            "Materialmente por debajo del riesgo promedio del portafolio (menos del 70 % de r0)."
        ),
        "dec92_nc_amber_label": "Ámbar",
        "dec92_nc_amber_band": "Banda moderada / referencia (0,7 · r0 ≤ r ≤ 1,3 · r0)",
        "dec92_nc_amber_meaning": (
            "Dentro de ±30 % de la tasa de referencia del portafolio r0."
        ),
        "dec92_nc_red_label": "Rojo",
        "dec92_nc_red_band": "Riesgo relativo elevado (r > 1,3 · r0)",
        "dec92_nc_red_meaning": (
            "Materialmente por encima del riesgo promedio del portafolio (más del 130 % de r0)."
        ),
        "dec92_nc_examples": (
            "Ejemplos concretos: Portafolio corporativo de bajo incumplimiento (r0 = 1,50 %): "
            "Verde < 1,05 %, Ámbar 1,05 %–1,95 %, Rojo > 1,95 %. "
            "Portafolio minorista (r0 = 30,0 %): "
            "Verde < 21,0 %, Ámbar 21,0 %–39,0 %, Rojo > 39,0 %."
        ),
        "dec92_nc_section_research": "Modo RESEARCH — Encabezados neutros uniformes",
        "dec92_nc_neutral_label": "Neutro",
        "dec92_nc_neutral_band": "Raíz y todos los descendientes",
        "dec92_nc_neutral_meaning": (
            "Encabezado neutro uniforme en todo el árbol, sin semáforos de riesgo crediticio."
        ),
        "tab_gains_risks": "Ganancias y Riesgos",
        "tab_data_viewer": "Visor de Datos",
        "banner_custom_title": "Modo CUSTOM (No regulatorio)",
        "banner_custom_body": (
            "Modo CUSTOM — No regulatorio: invariantes prudenciales relajadas "
            "({invariants}). No apto para reporte BCBS / IFRS 9."
        ),
        "banner_custom_details": "Ver detalles",
        "sample_lock_testing": "Prueba (OOS) — Solo lectura",
        "sample_lock_oot": "Fuera de tiempo (OOT) — Solo lectura",
        "sample_lock_banner": (
            "Muestra de solo lectura activa ({sample}): las ediciones "
            "estructurales del árbol están bloqueadas."
        ),
        "gov_badge_banking": "B",
        "gov_badge_research": "R",
        "gov_badge_custom": "C⚠",
        "gov_pill_banking": "BANKING",
        "gov_pill_research": "RESEARCH",
        "gov_pill_custom": "CUSTOM — No reg.",
        "step4_govmode_custom": "Personalizado (No regulatorio)",
        "step4_govmode_custom_short": "Personalizado",
        "stab_neutral_low": "Cambio bajo",
        "stab_neutral_moderate": "Cambio moderado",
        "stab_neutral_high": "Cambio alto",
        "stab_neutral_undetermined": "Indeterminado",
        "ecl_disabled_custom_tooltip": (
            "IFRS 9 / ECL requiere modo BANKING con Jeffreys activo y "
            "PD Floor >= 0.05% (BCBS CRE 32.4)."
        ),
        # --- Phase 8.0 (Ola 2C): Explorer hierarchy, empty states, zoom, dialogs ---
        "explorer_root_project": "Proyecto",
        "explorer_no_project": "-- Sin proyecto",
        "explorer_col_tree": "Árbol",
        "explorer_col_mode": "Modo",
        "explorer_col_status": "Estado",
        "explorer_tip_new_tree": "Nuevo árbol",
        "explorer_tip_duplicate_tree": "Duplicar árbol",
        "explorer_tip_rename_tree": "Renombrar árbol (F2)",
        "explorer_tip_delete_tree": "Eliminar árbol",
        "explorer_ctx_rename": "Renombrar",
        "explorer_ctx_duplicate": "Duplicar",
        "explorer_ctx_delete": "Eliminar",
        "explorer_status_draft": "Borrador",
        "explorer_status_untrained": "sin entrenar",
        "explorer_status_stale": "Desactualizado",
        "explorer_err_empty_name": "El nombre del árbol no puede estar vacío.",
        "explorer_err_max_len": (
            "El nombre del árbol supera la longitud máxima ({max_len} caracteres)."
        ),
        "explorer_err_duplicate_name": (
            "Ya existe un árbol con el nombre '{name}' en el proyecto."
        ),
        "status_trees_count": "Árboles: {n}",
        "status_session_fmt": "Sesión: {state}",
        "empty_brand_title": "TreeGov",
        "empty_tree_title": "Sin árbol de decisión activo",
        "empty_tree_hint": (
            "Abra un dataset (Ctrl+O) o cree un nuevo árbol (Ctrl+N) para "
            "iniciar el modelado."
        ),
        "empty_summary_title": "Sin resumen de modelo disponible",
        "empty_summary_hint": (
            "Abra un dataset (Ctrl+O) y entrene un árbol (Ctrl+N) para "
            "inspeccionar parámetros y gobernanza."
        ),
        "empty_gains_title": "Sin métricas de ganancias y riesgos",
        "empty_gains_hint": (
            "Entrene un árbol de decisión (Ctrl+N) para calcular tablas de "
            "ganancias, lift y matrices de riesgo."
        ),
        "empty_rules_title": "Sin reglas de clasificación generadas",
        "empty_rules_hint": (
            "Entrene un árbol de decisión (Ctrl+N) para inspeccionar y exportar "
            "reglas en SQL, Python o Markdown."
        ),
        "empty_data_title": "Sin dataset cargado",
        "empty_data_hint": (
            "Abra un dataset CSV (Ctrl+O) para previsualizar registros y "
            "valores de variables."
        ),
        "zoom_combo_fit": "Ajustar",
        "zoom_combo_tooltip": "Nivel de zoom",
        "hud_stale_badge": "Desactualizado",
        "hud_lbl_impurity": "Impureza (I_G):",
        "hud_research_chip": "Exploratorio — No prudencial",
        "gov_non_prudential": "No prudencial",
        "dlg_btn_revert": "Revertir",
        "dlg_btn_continue": "Continuar",
        "dlg_btn_delete": "Eliminar",
        "dlg_btn_close_tabs": "Cerrar",
        "dlg_delete_tree_title": "Eliminar árbol",
        "dlg_delete_tree_body": (
            "¿Eliminar el árbol '{name}' del proyecto actual? Esta acción no se "
            "puede deshacer."
        ),
        "dlg_new_project_body": (
            "¿Iniciar un nuevo proyecto? Los árboles no guardados del espacio "
            "activo se descartarán."
        ),
        "dlg_revert_project_body": (
            "¿Revertir el espacio de trabajo al último archivo .tgproj guardado? "
            "Se perderán los cambios no guardados."
        ),
        "dlg_edit_trained_body": (
            "Al aplicar estos cambios se reentrenará el árbol activo y se generará "
            "una nueva huella SHA-256 (params_fingerprint). ¿Desea continuar?"
        ),
        "dlg_close_others_body": "¿Cerrar los otros {n} árboles del proyecto?",
        "file_filter_tgproj": "Proyecto TreeGov (*.tgproj)",
        "menu_export_model": "Modelo (XML/JSON)",
        "menu_export_tree_html": "Árbol (HTML5)",
        "menu_export_gains": "Tabla de ganancias (CSV/TSV)",
        "menu_export_chart": "Gráfico de ganancias (PNG/SVG)",
        "menu_export_risk": "Tabla de riesgos",
        "menu_export_rules": "Reglas (SQL/Python/Decisión)",
        "menu_export_summary": "Resumen (Markdown/HTML)",
        "menu_cycle_focus": "Alternar foco",
        "tree_col_node": "Nodo",
        "tree_col_depth": "Profundidad",
        "tree_col_n": "N",
        "tree_col_split_leaf": "Corte / Hoja",
        "tree_leaf_default": "Hoja",
        "summary_col_field": "Campo",
        "summary_col_value": "Valor",
        "treemap_ready_fmt": "{name}: {n} nodos",
        "default_tree_name_fmt": "Árbol {n}",
        "msg_project_saved": "Proyecto guardado: {name}",
        "msg_project_save_failed": "Error al guardar: {error}",
        "msg_project_opened": "Proyecto abierto: {name}",
        "msg_project_open_failed": "Error al abrir proyecto: {error}",
        "msg_copied_tsv": "Tabla copiada al portapapeles (TSV).",
        "msg_no_table_copy": "No hay tabla activa para copiar.",
        "msg_copy_tree_image": "Copia de imagen dirigida al lienzo activo del árbol.",
        "msg_orientation_fmt": "Orientación: {orient}",
        "msg_zoom_fmt": "Zoom: {pct}%",
        "msg_shortcuts_summary": (
            "Ctrl+S: Guardar proyecto | Alt+1..5: Sub-vistas | F7/F8: Paneles"
        ),
        # --- Phase 8.0 Ola 3A: Modular ModelWizard v2 ---
        "wiz2_defvar_title": "Definir Variable",
        "wiz2_defvar_name": "Nombre de columna:",
        "wiz2_defvar_inferred": "Tipo inferido:",
        "wiz2_defvar_level": "Nivel de medición:",
        "wiz2_defvar_summary_group": "Resumen de columna",
        "wiz2_defvar_cardinality": "Valores únicos:",
        "wiz2_defvar_missing": "Valores faltantes:",
        "wiz2_defvar_range": "Rango observado:",
        "wiz2_defvar_level_continuous": "Continua",
        "wiz2_defvar_level_ordinal": "Ordinal",
        "wiz2_defvar_level_nominal": "Nominal",
        "wiz2_defvar_level_ignore": "Ignorar",
        "wiz2_defvar_low_card_alert": (
            "Entero de baja cardinalidad ({n} valores únicos). "
            "Considere asignar Nominal u Ordinal."
        ),
        "wiz2_defvar_btn_set_ordinal": "Usar Ordinal",
        "wiz2_defvar_btn_set_nominal": "Usar Nominal",
        "wiz2_int_title": "Intervalos Continuos (CHAID)",
        "wiz2_int_column_fmt": "Predictor: {col}",
        "wiz2_int_mode_auto": "Automático (cuantiles iguales)",
        "wiz2_int_mode_custom": "Cortes personalizados (Inicio | Fin)",
        "wiz2_int_count_label": "Número de intervalos (2-{max}):",
        "wiz2_int_col_start": "Inicio",
        "wiz2_int_col_end": "Fin",
        "wiz2_int_btn_add": "Añadir corte",
        "wiz2_int_btn_delete": "Eliminar corte",
        "wiz2_int_btn_reset": "Restablecer",
        "wiz2_int_custom_only_tip": (
            "Seleccione Cortes personalizados para agregar, eliminar o restablecer intervalos."
        ),
        "wiz2_int_err_empty": "Ingrese al menos un corte finito.",
        "wiz2_int_err_range": "El número de intervalos debe estar entre 2 y {max}.",
        "wiz2_int_err_numeric": (
            "Los cortes deben ser números finitos válidos usando '.' como separador decimal."
        ),
        "wiz2_int_err_monotonic": "Los cortes deben ser estrictamente crecientes.",
        "wiz2_adv_title": "Opciones Avanzadas — {engine}",
        "wiz2_adv_group_stopping": "Reglas de Parada (TreeBuilder)",
        "wiz2_adv_group_engine": "Parámetros del Motor ({engine})",
        "wiz2_adv_alpha_merge": "Alpha de fusión:",
        "wiz2_adv_alpha_split": "Alpha de división:",
        "wiz2_adv_min_impurity": "Reducción mínima de impureza:",
        "wiz2_adv_max_surrogates": "Máximo de sustitutos:",
        "wiz2_adv_quest_alpha": "Alpha (significancia):",
        "wiz2_adv_bonferroni_family": "Familia Bonferroni:",
        "wiz2_adv_qda_root": "Restricción de raíz QDA",
        "wiz2_adv_weight_disabled_tip": (
            "Seleccione una columna de pesos en el Paso 2 para habilitar el peso mínimo de hijo."
        ),
        "wiz2_s1_algo_title": "Paso 1 de 5 — Algoritmo de crecimiento",
        "wiz2_s1_title": "Paso 2 de 5 — Objetivo y Variables",
        "wiz2_s1_subtitle": (
            "Inspeccione metadatos del dataset, defina el objetivo y revise niveles de medición."
        ),
        "wiz2_s1_dataset_fmt": "Dataset: {name} · {rows} filas · {cols} columnas",
        "wiz2_s1_col_name": "Columna",
        "wiz2_s1_col_role": "Rol",
        "wiz2_s1_col_level": "Nivel",
        "wiz2_s1_col_info": "Cardinalidad / Alerta",
        "wiz2_s1_role_target": "Objetivo",
        "wiz2_s1_role_weight": "Peso",
        "wiz2_s1_role_population": "Población",
        "wiz2_s1_role_predictor": "Predictor",
        "wiz2_s1_role_ignored": "Ignorada",
        "wiz2_s1_btn_define": "Definir Variable",
        "wiz2_s1_low_card_banner": (
            "Revisión sugerida (REM-16): {cols} — columna(s) entera(s) de baja cardinalidad "
            "(<= 10 únicos). Use Definir Variable para cambiar a Ordinal/Nominal."
        ),
        "wiz2_s1_low_card_badge": "{n} únicos (revisar)",
        "wiz2_s1_target_too_many_classes": (
            "La columna objetivo es continua o tiene más de 20 clases distintas. "
            "Seleccione un objetivo categórico/binario o cambie su nivel de medición "
            "con Definir Variable."
        ),
        "wiz2_s2_title": "Paso 2 — Algoritmo y Predictores",
        "wiz2_s2_subtitle": (
            "Seleccione el motor del árbol, elija predictores y configure opciones."
        ),
        "wiz2_s2_group_engine": "Algoritmo del Árbol",
        "wiz2_s2_btn_intervals": "Intervalos",
        "wiz2_s3_intervals_marker_fmt": "{col} · [Intervalos]",
        "wiz2_s2_intervals_tip": (
            "Disponible para CHAID / CHAID Exhaustivo cuando se selecciona un predictor Continuo."
        ),
        "wiz2_s2_err_no_target": "Seleccione una columna objetivo válida en el Paso 2.",
        "wiz2_s2_err_quest_cont": (
            "QUEST requiere un objetivo nominal o binario (no se admiten objetivos continuos)."
        ),
        "wiz2_s2_err_cont_target": (
            "El motor seleccionado requiere un objetivo categórico o binario con al menos 2 clases."
        ),
        "wiz2_s2_err_no_pred": "Seleccione al menos un predictor.",
        "wiz2_s2_err_overlap": (
            "Los predictores no pueden coincidir con las columnas objetivo, peso o población."
        ),
        "wiz2_s3_pred_title": "Paso 3 de 5 — Predictores e Intervalos",
        "wiz2_s3_pred_subtitle": (
            "Elija predictores (Todos los demás o Personalizado) e intervalos opcionales para CHAID."
        ),
        "wiz2_s3_pred_mode_label": "Predictores:",
        "wiz2_s3_pred_all_others": "Todos los demás",
        "wiz2_s3_pred_custom": "Personalizado",
        "wiz2_s3_title": "Paso 4 de 5 — Esquema de validación",
        "wiz2_s3_subtitle": (
            "Seleccione Holdout estratificado, K-Fold CV estratificado o Sin validación (100% entrenamiento)."
        ),
        "wiz2_s3_holdout_fmt": (
            "Entrenamiento: {train_pct}% (~{train_n} filas) | Prueba: {test_pct}% (~{test_n} filas)"
        ),
        "wiz2_s3_cv_err_minority": (
            "La clase minoritaria ({min_n}) debe tener al menos k ({k}) observaciones para K-Fold CV estratificado."
        ),
        "wiz2_s5_title": "Paso 5 de 5 — Gobernanza y Opciones Avanzadas",
        "wiz2_s4_custom_toggle": "Opciones de calibración Personalizado (No regulatorio)",
        "wiz2_s4_custom_enable": "Habilitar parámetros personalizados (No regulatorio)",
        "wiz2_s4_custom_floor_enable": "Aplicar piso PD:",
        "wiz2_s4_custom_banner": (
            "CUSTOM — Modo no regulatorio: invariantes relajadas ({invariants}). "
            "No apto para reporte regulatorio BCBS / IFRS 9."
        ),
        "wiz2_s4_custom_confirm": (
            "Confirmo que esta configuración relaja invariantes prudenciales "
            "(BCBS CRE 32.4 / Jeffreys) y no es apta para reporte regulatorio."
        ),
        "wiz2_s4_banking_lock_tip": (
            "Bloqueado en modo BANKING (política fail-closed BCBS CRE 32.4)."
        ),
        "wiz2_s4_summary_validation": "Validación:",
        "wiz2_s4_summary_stopping": "Parada:",
        "wiz2_s4_summary_advanced": "Avanzado:",
        "wiz2_s4_sum_adv_default": "Estándar",
        "wiz2_s4_sum_autoprune_0se": "Auto-Poda (0-SE)",
        "wiz2_s4_sum_autoprune_se_fmt": "Auto-Poda ({se}-SE)",
        "wiz2_s4_sum_priors_equal": "Priors iguales (1/K)",
        "wiz2_s4_sum_priors_custom": "Priors personalizados",
        "wiz2_s4_sum_priors_training": "Priors empíricos",
        "wiz2_s4_sum_priors_cost_adj_fmt": "{base} + ajustados por costos",
        "wiz2_s4_sum_costs_custom": "Costos personalizados",
        # --- Phase 8.0 Ola 3B: TreeCanvas, SelectionController, ContextMenu, TreeMap ---
        "canvas_sel_conflict_fmt": (
            "No se puede seleccionar simultáneamente el Nodo {a} y el Nodo relacionado {b} (conflicto ancestro/descendiente)."
        ),
        "canvas_find_placeholder": "Buscar ID de nodo, variable de corte o regla...",
        "canvas_find_prev": "Ant.",
        "canvas_find_next": "Sig.",
        "canvas_find_close": "Cerrar",
        "canvas_find_no_match": "0 coincidencias",
        "canvas_find_match_fmt": "{idx}/{total}",
        "canvas_large_tree_warn": (
            "Árbol grande ({n} nodos): modelo completo renderizado sin truncamiento por auditabilidad."
        ),
        "canvas_empty_hint": "Entrene o abra un árbol de decisión para inspeccionar su estructura aquí.",
        "ctx_prune_branch": "Podar Rama",
        "ctx_prune_locked_tip": "Cambie a la muestra Entrenamiento para podar ramas.",
        "ctx_prune_leaf_tip": "Las hojas terminales no se pueden podar.",
        "ctx_inspect_cases": "Inspeccionar Casos (Visor de Datos)",
        "ctx_view_rules": "Ver Reglas (Subárbol)",
        "ctx_copy_summary": "Copiar Resumen del Nodo",
        "prune_dlg_title": "Podar Rama — Nodo {node_id}",
        "prune_dlg_category": "Categoría MRM:",
        "prune_dlg_reason": "Justificación:",
        "prune_dlg_reason_hint": "Explique el motivo de negocio o riesgo para podar esta rama...",
        "prune_dlg_counter_fmt": "{n}/{min_n} caracteres mínimo (MRM BANKING)",
        "prune_dlg_custom_banner": (
            "CUSTOM — Modo no regulatorio: la poda quedará registrada en la bitácora de overrides."
        ),
        "treemap_empty_hint": "Sin árbol activo",
        # --- Phase 8.0 Ola 3C: Analytical Panels V2 & Safe Exports ---
        "v2p_data_sample_fmt": "Muestra: {sample} · Alcance: {scope} · {total} filas",
        "v2p_data_scope_all": "Todas las filas",
        "v2p_data_scope_nodes": "Nodos {ids}",
        "v2p_data_page_fmt": "Página {page} de {pages} (filas {start}-{end})",
        "v2p_data_prev": "Anterior",
        "v2p_data_next": "Siguiente",
        "v2p_data_copy_tsv": "Copiar TSV",
        "v2p_gains_sub_table": "Ganancias",
        "v2p_gains_sub_charts": "Gráficos (Lift · KS · ROC)",
        "v2p_gains_sub_risks": "Riesgos",
        "v2p_gains_sub_stability": "Validación y Estabilidad",
        "v2p_gains_btn_format": "Formato",
        "v2p_gains_fmt_title": "Formato de Tabla de Ganancias",
        "v2p_gains_fmt_nodes": "Nodos (hojas terminales)",
        "v2p_gains_fmt_percentiles": "Percentiles (cubetas iguales)",
        "v2p_gains_fmt_increment": "Incremento:",
        "v2p_gains_fmt_cumulative": "Estadísticas acumuladas",
        "v2p_gains_fmt_display_chart": "Mostrar gráfico",
        "v2p_gains_fmt_target_pct": "Mostrar % de evento / categoría objetivo",
        "v2p_gains_research_banner": (
            "RESEARCH — Exploratorio (No prudencial): métricas descriptivas de estabilidad sin veredictos regulatorios Basilea."
        ),
        "v2p_gains_custom_banner": (
            "CUSTOM — No regulatorio: invariantes relajadas ({invariants}). No apto para reporte BCBS / IFRS 9."
        ),
        "v2p_gains_risk_est_fmt": "Riesgo estimado: {est} · Error estándar: {se}",
        "v2p_gains_no_oos_oot": "Ejecute Evaluar muestra de prueba (OOS) o Cargar cohorte fuera de tiempo (OOT) para poblar métricas de estabilidad.",
        "v2p_gains_col_node": "Nodo",
        "v2p_gains_col_node_n": "Nodo: n",
        "v2p_gains_col_node_pct": "Nodo: %",
        "v2p_gains_col_gain_n": "Ganancia: n",
        "v2p_gains_col_gain_pct": "Ganancia (%)",
        "v2p_gains_col_index_pct": "Índice (%)",
        "v2p_gains_col_cum_pop_pct": "Pob. acum. (%)",
        "v2p_gains_btn_copy_tsv": "Copiar Tabla (TSV)",
        "v2p_gains_copy_charts": "Copiar Gráficos (PNG)",
        "v2p_gains_btn_copy": "Copiar",
        "v2p_gains_sort_desc": "PD / Tasa (%) — Descendente (↓)",
        "v2p_gains_sort_asc": "PD / Tasa (%) — Ascendente (↑)",
        "v2p_gains_sort_gain_desc": "Ganancia (%) — Descendente (↓)",
        "v2p_gains_sort_gain_asc": "Ganancia (%) — Ascendente (↑)",
        "v2p_gains_sort_lift_desc": "Índice / Lift (%) — Descendente (↓)",
        "v2p_gains_sort_size_desc": "Tamaño de Nodo (n) — Descendente (↓)",
        "v2p_gains_sort_node_asc": "ID de Nodo (A–Z)",
        "v2p_gains_risks_title": "Matriz de Clasificación Errónea",
        "v2p_gains_risks_corner": "Real \\ Predicho",
        "v2p_gains_risk_summary_fmt": (
            "Riesgo Estimado: {est}  ·  Error Estándar (SE): {se}  ·  Exactitud: {acc}"
        ),
        "v2p_gains_stab_title": "Validación Fuera de Muestra (OOS) y Fuera de Tiempo (OOT)",
        "v2p_gains_stab_col_scope": "Alcance",
        "v2p_gains_stab_col_metric": "Métrica",
        "v2p_gains_stab_col_value": "Valor",
        "v2p_stab_scope_oos": "Prueba (OOS)",
        "v2p_stab_scope_cv": "Validación cruzada (CV)",
        "v2p_stab_scope_oot": "Fuera de tiempo (OOT)",
        "v2p_metric_n_test": "Observaciones de Prueba (N)",
        "v2p_metric_n_eval_oot": "Observaciones evaluadas (N)",
        "v2p_metric_n_events": "Eventos Observados",
        "v2p_metric_auc": "ROC AUC",
        "v2p_metric_gini": "Coeficiente de Gini",
        "v2p_metric_ks": "Estadístico KS",
        "v2p_metric_pr_auc": "PR-AUC",
        "v2p_metric_hl_stat": "Estadístico Hosmer-Lemeshow",
        "v2p_metric_hl_df": "Grados de Libertad (Hosmer-Lemeshow)",
        "v2p_metric_hl_p": "Valor p Hosmer-Lemeshow",
        "v2p_metric_hl_groups": "Grupos (Hosmer-Lemeshow)",
        "v2p_metric_brier": "Puntaje Brier",
        "v2p_metric_brier_ref": "Puntaje Brier de Referencia",
        "v2p_metric_brier_skill": "Índice de Habilidad Brier",
        "v2p_metric_psi": "Índice de Estabilidad Poblacional (PSI)",
        "v2p_metric_psi_flag": "Estado de Estabilidad PSI",
        "v2p_metric_csi": "Índice de Estabilidad de Características (CSI)",
        "v2p_metric_csi_worst_flag": "Peor Estado CSI",
        "v2p_metric_gini_train": "Gini de Entrenamiento",
        "v2p_metric_gini_oos": "Gini en Prueba (OOS)",
        "v2p_metric_gini_oot": "Gini Fuera de tiempo (OOT)",
        "v2p_metric_gini_drop": "Caída de Gini",
        "v2p_metric_drop_oos": "Caída de Gini en Prueba (OOS)",
        "v2p_metric_drop_oot": "Caída de Gini Fuera de tiempo (OOT)",
        "v2p_metric_alert_oos": "Alerta de Degradación en Prueba (OOS)",
        "v2p_metric_alert_oot": "Alerta de Degradación Fuera de tiempo (OOT)",
        "v2p_metric_temporal_verified": "Separación Temporal Verificada",
        "v2p_metric_n_oot": "Observaciones Fuera de tiempo (N)",
        "v2p_metric_n_excluded": "Observaciones Excluidas",
        "v2p_metric_n_excluded_routing": "Excluidas (No Vistas / Enrutamiento)",
        "v2p_metric_n_excluded_population": "Excluidas (Filtro de Población)",
        "v2p_metric_accuracy": "Exactitud",
        "v2p_metric_precision": "Precisión",
        "v2p_metric_recall": "Sensibilidad (Recall)",
        "v2p_metric_f1": "Puntaje F1",
        "v2p_metric_n_folds": "Folds de Validación Cruzada (k)",
        "v2p_metric_cv_mean_fmt": "{metric} (Media)",
        "v2p_metric_cv_std_fmt": "{metric} (Desv. Est.)",
        "v2p_sum_header_banking": "ACTA DE MODELO MRM — BANKING (SR 11-7 / BCBS CRE 32.4 / IFRS 9)",
        "v2p_sum_header_research": "RESUMEN DEL MODELO — RESEARCH (Exploratorio / No prudencial)",
        "v2p_sum_header_custom": "RESUMEN DEL MODELO — CUSTOM (No regulatorio)",
        "v2p_sum_prudential_note": (
            "Separación Prudencial vs. Contable: el piso PD BCBS CRE 32.4 y el suavizado de Jeffreys aplican solo a PD prudencial y no deben contaminar la PD contable Point-in-Time (PIT) IFRS 9."
        ),
        "v2p_sum_copy_md": "Copiar Markdown",
        "v2p_sum_copy_tsv": "Copiar TSV",
        "v2p_sum_copy_report": "Copiar Reporte",
        "v2p_sum_sec_dataset": "Dataset",
        "v2p_sum_sec_model": "Parámetros del Modelo",
        "v2p_sum_sec_validation": "Validación",
        "v2p_sum_sec_governance": "Gobernanza y Auditoría",
        "v2p_sum_rpt_sec_model": "1. MODELO Y PROYECTO",
        "v2p_sum_rpt_sec_validation": "2. VALIDACIÓN Y PARTICIÓN",
        "v2p_sum_rpt_sec_governance": "3. GOBERNANZA Y CALIBRACIÓN",
        "v2p_sum_rpt_sec_metrics": "4. MÉTRICAS DE DESEMPEÑO",
        "v2p_sum_rpt_tree": "Árbol",
        "v2p_sum_rpt_method": "Método / Motor",
        "v2p_sum_rpt_target": "Objetivo",
        "v2p_sum_rpt_structure": "Nodos / Hojas / Profundidad máx.",
        "v2p_sum_rpt_active_sample": "Muestra activa",
        "v2p_sum_rpt_fingerprint": "Huella de parámetros",
        "v2p_sum_rpt_utc": "Generado UTC",
        "v2p_sum_rpt_dataset_rows": "Filas del dataset",
        "v2p_sum_rpt_dataset_cols": "Columnas del dataset",
        "v2p_sum_rpt_predictors": "Predictores",
        "v2p_sum_rpt_weights": "Columna de pesos",
        "v2p_sum_rpt_population": "Filtro de población",
        "v2p_sum_rpt_scheme": "Esquema de validación",
        "v2p_sum_rpt_train_frac": "Fracción de entrenamiento",
        "v2p_sum_rpt_cv_k": "Pliegues de Validación Cruzada (CV)",
        "v2p_sum_rpt_seed": "Semilla aleatoria",
        "v2p_sum_rpt_counts": "Entrenamiento / Prueba (OOS) / Fuera de tiempo (OOT)",
        "v2p_sum_rpt_excluded_pop": "Excluidos por población",
        "v2p_sum_rpt_gov_mode": "Modo de gobernanza",
        "v2p_sum_rpt_jeffreys": "Estimador de Jeffreys",
        "v2p_sum_rpt_pd_floor": "Piso PD",
        "v2p_sum_rpt_relaxed": "Invariantes relajadas",
        "v2p_sum_rpt_overrides": "Intervenciones manuales",
        "v2p_sum_rpt_manual_edits": "Ediciones manuales",
        "v2p_sum_rpt_min_child_size": "Tamaño mín. de hijo",
        "v2p_sum_rpt_min_child_weight": "Peso mín. de hijo",
        "v2p_sum_rpt_max_depth_param": "Profundidad máx. (Parámetro)",
        "v2p_sum_rpt_note": "Nota regulatoria",
        "v2p_sum_rpt_no_metrics": "Sin métricas de evaluación fuera de muestra registradas aún.",
        "v2p_rules_format": "Formato:",
        "v2p_rules_unseen": "Política no vistos:",
        "v2p_rules_include_audit": "Incluir Bloque de Auditoría de Gobernanza",
        "v2p_rules_copy": "Copiar Reglas",
        "v2p_rules_export": "Exportar",
        "v2p_rules_scope_full": "Todos los nodos",
        "v2p_rules_scope_nodes": "Nodos seleccionados: {ids}",
        "v2p_rules_hdr_format": "Formato",
        "v2p_rules_hdr_fp": "Huella",
        "v2p_rules_hdr_scope": "Alcance",
        "v2p_export_saved": "Exportado: {name}",
        "v2p_export_failed": "Error al exportar: {error}",
        # --- Phase 8.0 Ola 4A: 7 MRM Dialogs V2 (DEC-31, DEC-34) ---
        "mrm2_btn_copy_tsv": "Copiar Tabla (TSV)",
        "mrm2_btn_close": "Cerrar",
        "mrm2_prune_preview_fmt": (
            "Alpha seleccionado: {alpha} · Nodos terminales: {leaves} · R(T): {err}"
        ),
        "mrm2_prune_select_hint": (
            "Seleccione un paso de coste-complejidad para previsualizar nodos terminales y aplicar poda."
        ),
        "mrm2_prune_banking_warn": (
            "MRM BANKING: Aplicar poda CCP actualiza la huella del modelo (-p) "
            "e invalida métricas OOS/OOT hasta reevaluar."
        ),
        "mrm2_prune_custom_warn": (
            "CUSTOM — Modo no regulatorio: la poda actualiza la huella del modelo "
            "y marca las evaluaciones como desactualizadas."
        ),
        "mrm2_prune_research_hint": (
            "RESEARCH — Poda exploratoria: seleccione cualquier paso alpha para "
            "simplificar el árbol (reversible con Deshacer)."
        ),
        "mrm2_uni_depth_label": "Profundidad máx.:",
        "mrm2_uni_btn_refresh": "Recalcular",
        "mrm2_uni_summary_fmt": "{n} predictor(es) evaluado(s) · Gobernanza: {mode}",
        "mrm2_uni_no_cuts": "—",
        "mrm2_oot_dialog_title": "Seleccionar archivo de cohorte Out-of-Time (OOT)",
        "mrm2_oot_file_filter": (
            "Archivos de datos tabulares (*.csv *.csv.gz *.tsv *.txt *.xlsx *.parquet *.feather);;"
            "CSV / Texto (*.csv *.csv.gz *.tsv *.txt);;"
            "Excel (*.xlsx);;"
            "Parquet / Feather (*.parquet *.feather)"
        ),
        "mrm2_oot_error_title": "Error al cargar la cohorte fuera de tiempo (OOT)",
        "mrm2_oot_error_body": (
            "No se pudo cargar el archivo de cohorte fuera de tiempo (OOT) seleccionado:\n\n{error}"
        ),
        "mrm2_oot_loaded_fmt": (
            "Cohorte OOT cargada ({n} filas, PSI={psi}, estado={status})."
        ),
        "mrm2_oot_unverified_warn": (
            "Separación temporal no verificada (sin columna temporal)."
        ),
        "mrm2_batch_file_filter": (
            "CSV / Parquet (*.csv *.parquet);;CSV (*.csv);;Parquet (*.parquet)"
        ),
        "mrm2_batch_same_path_err": (
            "La ruta del archivo de salida debe ser distinta del dataset de entrada."
        ),
        "mrm2_batch_research_banner": (
            "RESEARCH — Predicción por lotes no prudencial (tasas empíricas k/n, "
            "sin suavizado Jeffreys ni piso BCBS)."
        ),
        "mrm2_batch_custom_banner": (
            "CUSTOM — No regulatorio: invariantes relajadas ({invariants}). "
            "No apto para reporte BCBS / IFRS 9."
        ),
        "mrm2_batch_summary_group": "Resumen de Puntuación por Lotes",
        "mrm2_batch_col_field": "Campo",
        "mrm2_batch_col_value": "Valor",
        "mrm2_batch_row_output": "Archivo de Salida",
        "mrm2_batch_row_scored": "Registros Puntuados",
        "mrm2_batch_row_unseen": "Registros Excluidos / No Vistos",
        "mrm2_batch_row_coverage": "Cobertura (%)",
        "mrm2_batch_row_policy": "Política de No Vistos",
        "mrm2_batch_row_pd_col": "Columnas PD / Segmento",
        "mrm2_batch_pd_col_val": "treegov_leaf_id, treegov_pd, treegov_pd_vector",
        "mrm2_batch_row_fp": "Huella del Modelo",
        "mrm2_cc_champion_tree": "Árbol Campeón:",
        "mrm2_cc_challenger_tree": "Árbol Retador:",
        "mrm2_cc_on_the_fly": "Entrenar nuevo retador al vuelo",
        "mrm2_cc_mixed_gov_warn": (
            "ADVERTENCIA (Gobernanza Mixta): Comparando Campeón ({champ_mode}) contra "
            "Retador ({chall_mode}). Las métricas de calibración (PD, Brier, Hosmer-Lemeshow) "
            "no son comparables prudencialmente cuando difieren Jeffreys o el piso PD."
        ),
        "mrm2_cc_research_banner": (
            "RESEARCH — Comparación de modelos no prudencial (sin veredictos regulatorios Basilea)."
        ),
        "mrm2_cc_custom_banner": (
            "CUSTOM — Comparación no regulatoria: invariantes relajadas ({invariants})."
        ),
        "mrm2_cc_col_model_a": "Modelo A (Base)",
        "mrm2_cc_col_model_b": "Modelo B (Candidato)",
        "mrm2_cc_same_tree_err": (
            "Seleccione dos árboles entrenados distintos o el modo de retador al vuelo."
        ),
        "mrm2_cc_summary_fmt": (
            "Campeón: {champ_fp} ({champ_mode}, cob {champ_cov}) · "
            "Retador: {chall_fp} ({chall_mode}, cob {chall_cov}) · "
            "Enrutados comunes: {common}/{total}"
        ),
        "mrm2_ecl_blocked_banner": (
            "IFRS 9 / ECL Bloqueado: El árbol activo está en modo {mode}. El cálculo ECL "
            "está restringido estrictamente al modo de gobernanza BANKING (Jeffreys ON, "
            "Piso PD >= 0.05%, BCBS CRE 32.4)."
        ),
        "mrm2_ecl_prudential_notice": (
            "Separación Prudencial vs. IFRS 9 Point-in-Time (PIT): La PD contable en la "
            "columna seleccionada se consume directamente sin aplicar el piso prudencial "
            "BCBS CRE 32.4. Cálculo ECL simplificado de escenario único (PD x LGD x EAD); "
            "la calibración PIT externa y gatillos de staging (DPD > 30 / 90, PD > 2x) son "
            "convenciones operativas documentadas."
        ),
        "mrm2_ecl_stamp_fmt": "Gobernanza: {mode} · Huella: {fp} · UTC: {utc}",
        "mrm2_ecl_stale_warn": (
            "Aviso MRM: El modelo activo tiene {overrides} intervención(es) manual(es) "
            "o métricas de evaluación OOS/OOT desactualizadas."
        ),
        "mrm2_ecl_lgd_ead_label": "Columnas LGD / EAD:",
        "mrm2_ecl_lgd_ead_value": (
            "lgd, ead (más exposure_id, days_past_due, pd_initial en archivo de cartera)"
        ),
        "mrm2_ecl_col_segment": "Segmento / Métrica IFRS 9",
        "mrm2_ecl_row_accounts": "Total de Cuentas de Cartera",
        "override_col_justification": "Justificación / Detalles",
        "mrm2_override_title_research": "Historial de Ediciones Manuales",
        "mrm2_override_title_custom": "Bitácora de Auditoría — CUSTOM (No reg.)",
        "mrm2_override_stamp_fmt": (
            "Gobernanza: {mode} · Huella: {fp} · Intervenciones: {count}"
        ),
        "mrm2_override_empty_banking": (
            "Sin intervenciones manuales registradas. El árbol coincide con la salida algorítmica."
        ),
        # --- Phase 9.1B: DEC-52, DEC-53, DEC-54, DEC-55 ---
        "defvar_list_title": "Variables",
        "defvar_role_label": "Rol:",
        "defvar_tag_target": "[Objetivo]",
        "defvar_tag_weight": "[Peso]",
        "defvar_tag_population": "[Población]",
        "defvar_tag_ignored": "[Ignorada]",
        "defvar_values_group": "Valores observados",
        "defvar_valid_header": "Valores válidos",
        "defvar_col_value": "Valor",
        "defvar_col_count": "Conteo",
        "defvar_col_pct": "%",
        "defvar_observed_range_fmt": "Observado: {min_val} a {max_val}",
        "defvar_observed_empty": "Observado: —",
        "defvar_valid_count_fmt": "Válidos: {n_valid} ({pct:.1f}%) · Únicos: {n_unique}",
        "defvar_missing_panel_fmt": "Faltantes (<NaN>): {n_missing} ({pct:.1f}%)",
        "defvar_truncated_fmt": "Mostrando los {shown} valores principales de {total} distintos.",
        "defvar_target_no_ignore": "La columna objetivo no puede marcarse como Ignorar.",
        "defvar_metadata_locked": (
            "El nivel de medición está bloqueado para columnas activas de Peso / Población."
        ),
        "defvar_btn_intervals": "Intervalos",
        "defvar_intervals_enabled_tip": (
            "Configurar cortes personalizados de discretización continua para CHAID."
        ),
        "defvar_intervals_disabled_tip": (
            "Disponible solo para CHAID / CHAID Exhaustivo en variables predictoras Continuas."
        ),
        "defvar_intervals_badge_auto": "Intervalos: Automáticos",
        "defvar_intervals_badge_custom": "Intervalos: {n} corte(s) personalizado(s)",
        "v2p_rules_fmt_sql": "SQL (CASE WHEN)",
        "v2p_rules_fmt_sql_select": "SQL — Seleccionar casos",
        "v2p_rules_fmt_sql_assign": "SQL — Asignar valores",
        "v2p_rules_fmt_python": "Python",
        "v2p_rules_fmt_decision": "Decisión (IF…THEN)",
        "v2p_rules_fmt_markdown": "Markdown",
        "v2p_rules_use_labels": "Usar etiquetas",
        "v2p_rules_use_labels_tip": (
            "Mostrar etiquetas legibles de variables y clases (disponible solo en formato Decisión)."
        ),
        "v2p_rules_include_surrogates": "Incluir subrogados",
        "v2p_rules_surrogates_enabled_tip": (
            "Emitir cascada de cortes subrogados cuando faltan predictores primarios."
        ),
        "v2p_rules_surrogates_no_model_tip": (
            "Los cortes subrogados no están disponibles para este motor o árbol entrenado."
        ),
        "v2p_rules_surrogates_fmt_tip": (
            "Incluir subrogados está disponible solo para formatos SQL y Python."
        ),
        "v2p_rules_table_name": "Tabla:",
        "v2p_gains_fmt_hold_training": "Mantener orden constante según Datos de Entrenamiento",
        "v2p_gains_fmt_hold_training_tip": (
            "Fija el orden de filas y gráficos en Prueba y OOT al ranking de Entrenamiento "
            "para exponer inversiones de orden sin reordenar."
        ),
        "v2p_gains_order_locked_chip": "Orden de Entrenamiento fijado",
        "v2p_gains_sort_locked_tip": (
            "Deshabilitado mientras 'Mantener orden constante según Datos de Entrenamiento' "
            "está activo en Prueba u OOT."
        ),
        "wiz2_s3_none_warning": (
            "SIN VALIDAR — 100% Entrenamiento: No se creará partición interna OOS ni CV "
            "(n_test = 0). Evaluar muestra de prueba (OOS) quedará deshabilitado; cargue una cohorte OOT "
            "externa para validación MRM independiente."
        ),
        "unvalidated_badge": "SIN VALIDAR — 100% Entrenamiento",
        "unvalidated_hud_tip": (
            "Modelo entrenado con 100% Entrenamiento (n_test = 0). Evaluar muestra de prueba (OOS) está "
            "deshabilitado; Cargar cohorte fuera de tiempo (OOT) permanece disponible para validación externa."
        ),
        "unvalidated_summary_banner": (
            "SIN VALIDAR — 100% Entrenamiento (n_test = 0): No se realizó partición interna "
            "OOS/CV. Cargue una cohorte OOT externa antes de la aprobación regulatoria."
        ),
        "unvalidated_summary_status_lbl": "Estado de Validación",
        "unvalidated_summary_status_val": "SIN VALIDAR — 100% Entrenamiento (n_test = 0)",
        "unvalidated_stability_banner": (
            "SIN VALIDAR — 100% Entrenamiento: No existe partición interna OOS ni CV. "
            "Aún puede cargar una cohorte OOT externa para evaluar estabilidad y discriminación."
        ),
        "act_evaluate_oos_unvalidated_tip": (
            "Deshabilitado: modelo entrenado sin validación interna (100% Entrenamiento). "
            "Use Cargar cohorte fuera de tiempo (OOT) para validación externa."
        ),
        # --- Phase 9.2B: DEC-56, DEC-57, DEC-58 ---
        "univariate_col_select": "Sel.",
        "univariate_col_type": "Tipo",
        "univariate_col_auc": "AUC",
        "univariate_col_leaves": "Hojas",
        "univariate_col_monotonicity": "Monotonicidad",
        "univariate_col_splits": "Cortes",
        "uni_type_continuous": "Continua",
        "uni_type_ordinal": "Ordinal",
        "uni_type_nominal": "Nominal",
        "uni_mono_inc": "Monótona ↑",
        "uni_mono_dec": "Monótona ↓",
        "uni_mono_flat": "Plana",
        "uni_mono_non": "No monótona",
        "uni_mono_single": "Una hoja",
        "uni_mono_na": "N/A",
        "uni_btn_compute": "Ejecutar cribado",
        "uni_quick_select_label": "Selección:",
        "uni_btn_select_all": "Todos",
        "uni_btn_select_none": "Ninguno",
        "uni_btn_select_top_n": "Top N",
        "uni_btn_open_selected": "Abrir árbol(es) seleccionado(s) en la estación",
        "uni_btn_export_features": "Exportar variables",
        "uni_selected_count_fmt": "{n} seleccionado(s)",
        "uni_banner_oos": (
            "Base de evaluación: Prueba fuera de muestra (Holdout) — métricas calculadas sobre la partición de prueba fuera de muestra."
        ),
        "uni_banner_cv": (
            "Base de evaluación: K-Fold CV — discriminación promedio fuera de fold sin fuga de datos."
        ),
        "uni_banner_cv_k_fmt": (
            "Base de evaluación: {k}-Fold CV — discriminación promedio fuera de fold sin fuga en {k} folds."
        ),
        "uni_banner_in_sample": (
            "SIN VALIDAR — In-Sample: las métricas se evalúan sobre el 100% de Entrenamiento "
            "(scheme='none'). Cargue una cohorte OOT externa para validación independiente."
        ),
        "uni_bulk_open_title": "Abrir múltiples árboles univariados",
        "uni_bulk_open_body": (
            "Está a punto de abrir {n} pestañas de árboles univariados en la estación. "
            "¿Desea continuar?"
        ),
        "uni_promoted_status_fmt": "Se abrieron {n} pestaña(s) de árbol univariado en la estación.",
        "uni_exp_status_done_fmt": "Variables univariadas exportadas a {name} ({n} filas).",
        "uni_exp_title": "Exportar variables univariadas",
        "uni_exp_banking_notice": (
            "Separación Prudencial vs. PIT (BANKING): las columnas exportadas (prefijos pd y logit_pd) incorporan "
            "suavizamiento de Jeffreys y piso prudencial BCBS CRE 32.4 (>= 0.0005), aptos "
            "para ordenamiento y scorecard — distintos de PD contables Point-in-Time (PIT) bajo IFRS 9."
        ),
        "uni_exp_research_notice": (
            "RESEARCH — Exploratorio (No prudencial): tasas de evento empíricas crudas "
            "sin suavizamiento de Jeffreys ni piso regulatorio. Tasas extremas 0/1 "
            "producen logit NULL salvo que active el recorte épsilon."
        ),
        "uni_exp_custom_notice": (
            "CUSTOM — Gobernanza no regulatoria ({invariants}): confirme aprobación MRM "
            "antes de usar las variables exportadas en producción."
        ),
        "uni_exp_pred_summary_fmt": "{n} predictor(es) seleccionado(s): {names}",
        "uni_exp_grp_columns": "Columnas a exportar (ajustadas en Entrenamiento, sin fuga)",
        "uni_exp_col_pd": "PD por segmento (prefijo pd)",
        "uni_exp_col_node": "ID de nodo terminal (prefijo node)",
        "uni_exp_col_bin": "Etiqueta de tramo (prefijo bin)",
        "uni_exp_col_logit_pd": "Logit de PD — ln(p / (1 - p)) (prefijo logit_pd)",
        "uni_exp_col_logit_pd_tip": (
            "Calcula log-odds finitos ln(p / (1 - p)) para regresión logística binaria "
            "sin emitir +/-inf."
        ),
        "uni_exp_logit_binary_only_tip": "Disponible solo para objetivos de clasificación binaria.",
        "uni_exp_logit_clip_label": "Recortar extremos 0/1 con épsilon:",
        "uni_exp_logit_clip_tip": (
            "Desmarcado, las probabilidades 0 o 1 se exportan como vacío/NULL; "
            "marcado, se recortan a [eps, 1 - eps]."
        ),
        "uni_exp_col_target": "Incluir columna objetivo",
        "uni_exp_grp_scope": "Alcance de filas",
        "uni_exp_scope_train": "Entrenamiento",
        "uni_exp_scope_test": "Prueba (OOS)",
        "uni_exp_scope_oot": "Fuera de tiempo (OOT)",
        "uni_exp_scope_all": "Todos (con partition_split)",
        "uni_exp_include_oot_in_all": "Incluir filas OOT cargadas en Todos",
        "uni_exp_scope_test_disabled_tip": "Prueba está disponible solo bajo validación Holdout.",
        "uni_exp_scope_oot_disabled_tip": "Cargue primero una cohorte OOT externa para exportar filas OOT.",
        "uni_exp_format_label": "Formato:",
        "uni_exp_fmt_csv": "CSV (.csv)",
        "uni_exp_fmt_parquet": "Parquet (.parquet)",
        "uni_exp_output_path_label": "Archivo de salida:",
        "uni_exp_also_sql": "Exportar también script ANSI SQL unificado",
        "uni_exp_sql_path_label": "Archivo SQL:",
        "uni_exp_table_name_label": "Tabla SQL:",
        "uni_exp_overwrite_label": "Sobrescribir archivo(s) existente(s)",
        "uni_exp_browse_output_title": "Guardar variables univariadas",
        "uni_exp_browse_sql_title": "Guardar script ANSI SQL unificado",
        "uni_exp_filter_csv": "Archivos CSV (*.csv)",
        "uni_exp_filter_parquet": "Archivos Parquet (*.parquet)",
        "uni_exp_filter_sql": "Scripts SQL (*.sql)",
        "uni_exp_btn_export": "Exportar",
        "uni_exp_err_no_predictors": "Seleccione al menos un predictor para exportar.",
        "uni_exp_err_no_columns": (
            "Seleccione al menos una columna de variable (pd, node, bin o logit_pd)."
        ),
        "uni_exp_err_same_sql_path": (
            "La ruta del archivo SQL debe ser distinta a la ruta del archivo de datos."
        ),
        "uni_exp_row_output": "Archivo de salida",
        "uni_exp_row_sql": "Script SQL",
        "uni_exp_row_format": "Formato",
        "uni_exp_row_scope": "Alcance de filas",
        "uni_exp_row_n_rows": "Filas exportadas",
        "uni_exp_row_n_preds": "Predictores",
        "uni_exp_row_columns": "Columnas generadas",
        "uni_exp_row_policy": "Política no vistas",
        "uni_exp_row_governance": "Gobernanza y huella",
        "uni_exp_row_excluded": "Filas excluidas (no vistas)",
        "uni_exp_row_logit_undef": "Celdas logit indefinidas",
        # --- Phase 9.2C-2: Master-Detail Univariate Studio & Scope Provenance (DEC-59..60) ---
        "uni_cfg_target": "Objetivo:",
        "uni_cfg_engine": "Motor:",
        "uni_engine_placeholder": "-- Seleccione motor --",
        "uni_engine_required_tip": "Seleccione un motor de modelado antes de ejecutar el cribado univariado.",
        "uni_cfg_validation": "Validación:",
        "uni_cfg_governance": "Gobernanza:",
        "uni_val_holdout": "Partición (70% / 30%)",
        "uni_val_holdout_fmt": "Partición ({train}% / {test}%)",
        "uni_val_cv": "Validación Cruzada (5-fold)",
        "uni_val_cv_fmt": "Validación Cruzada ({k}-fold)",
        "uni_val_none": "Ninguna",
        "uni_filter_search_ph": "Filtrar resultados...",
        "uni_filter_leaves_ge2": "Hojas ≥ 2",
        "uni_filter_min_gini": "Gini ≥",
        "uni_filter_type_label": "Tipo:",
        "uni_filter_type_all": "Todos",
        "uni_filter_monotonic_only": "Solo monótonas",
        "uni_showing_selected_fmt": "Mostrando {shown} de {total} · {selected} seleccionados",
        "uni_insp_empty": "Seleccione un predictor para inspeccionar tramos y reglas.",
        "uni_insp_bins_title": "Tramos / Hojas",
        "uni_bin_col_node": "Nodo",
        "uni_bin_col_split": "Regla de corte",
        "uni_bin_col_n": "n",
        "uni_bin_col_pct_pop": "% Pob",
        "uni_bin_col_events": "Eventos",
        "uni_bin_col_pd": "PD (%)",
        "uni_bin_col_logit": "Logit",
        "uni_insp_rule_title": "Vista previa de regla",
        "uni_rule_fmt_sql": "SQL",
        "uni_rule_fmt_python": "Python",
        "uni_rule_fmt_decision": "Decisión",
        "uni_rule_fmt_markdown": "Markdown",
        "uni_btn_copy_rule": "Copiar regla",
        "uni_btn_export_bins": "Exportar tramos (CSV)",
        "uni_btn_bulk_rules": "Reglas masivas",
        "uni_bulk_copy_fmt": "Copiar paquete {fmt}",
        "uni_bulk_save_fmt": "Guardar paquete {fmt}",
        "uni_export_bins_title": "Exportar tramos univariados (CSV)",
        "uni_save_bulk_rules_title": "Guardar paquete de reglas univariadas",
        "uni_filter_python": "Scripts Python (*.py)",
        "uni_filter_decision": "Reglas de decisión (*.txt)",
        "uni_filter_markdown": "Documentos Markdown (*.md)",
        "uni_status_rule_copied": "Regla del predictor copiada al portapapeles.",
        "uni_status_bins_exported_fmt": "Exportadas {n} fila(s) de tramos a {name}.",
        "uni_status_bulk_rules_copied_fmt": (
            "Paquete de reglas {fmt} ({n} predictor(es)) copiado al portapapeles."
        ),
        "uni_status_bulk_rules_saved_fmt": (
            "Paquete de reglas ({n} predictor(es)) guardado en {name}."
        ),
        "scope_univariate_chip_fmt": "UNIVARIADO · {predictor}",
        "scope_univariate_chip_tip": (
            "Árbol univariado de un solo predictor (aislado de modelos multivariados)."
        ),
        "v2p_sum_rpt_model_scope": "Alcance del modelo",
        "scope_multivariate_val": "MULTIVARIADO",
        "scope_univariate_val_fmt": "UNIVARIADO ({predictor})",
        # --- Phase 9.2D: Standalone Univariate Studio Window (DEC-61) ---
        "uni_dock_config_title": "Configuración",
        "uni_btn_toggle_config": "Configuración",
        "uni_tab_variables": "Variables",
        "uni_tab_parameters": "Parámetros",
        "uni_run_hint_target_engine": "Seleccione un objetivo y un motor en Parámetros",
        "uni_run_hint_target": "Seleccione una variable objetivo",
        "uni_run_hint_engine": "Seleccione un motor en Parámetros",
        "uni_run_hint_candidates": "Seleccione al menos un predictor",
        "uni_sec_target": "1. Objetivo y evento de interés",
        "uni_cfg_target_class": "Clase de interés:",
        "uni_cfg_target_label": "Etiqueta del evento:",
        "uni_cfg_target_label_ph": "ej. MALO / INCUMPLIMIENTO / EVENTO",
        "uni_cfg_class_labels": "Etiquetas de clase:",
        "uni_cls_col_value": "Valor",
        "uni_cls_col_label": "Etiqueta",
        "uni_default_lbl_event_banking": "MALO",
        "uni_default_lbl_comp_banking": "BUENO",
        "uni_majority_warning_fmt": (
            "Aviso MRM: La clase seleccionada ({pct:.1f}%) es mayoritaria (> 50%). "
            "Verifique el evento de interés antes del cribado."
        ),
        "uni_sec_candidates": "2. Predictores candidatos",
        "uni_cand_search_ph": "Buscar candidatos...",
        "uni_cand_count_fmt": "{selected} de {total} seleccionados",
        "uni_cand_none_selected_tip": (
            "Seleccione al menos un predictor candidato para ejecutar el cribado."
        ),
        "uni_sec_params": "3. Parámetros del estudio",
        "uni_kpi_evaluated": "Evaluados",
        "uni_kpi_with_splits": "Con cortes (≥2)",
        "uni_kpi_monotonic": "Monotónicos",
        "uni_kpi_best_gini": "Mejor Gini",
        "uni_kpi_best_ks": "Mejor KS",
        "uni_rule_mode_clean": "Regla limpia",
        "uni_rule_mode_mrm": "Cabecera MRM",
        "uni_rule_mode_clean_tip": (
            "Previsualiza la regla limpia de inmediato (Copiar regla y Reglas masivas conservan siempre la cabecera MRM completa)."
        ),
        "uni_rule_mode_mrm_tip": (
            "Previsualiza la regla completa con cabecera de auditoría GovernanceStamp MRM."
        ),
        "uni_btn_select_all_results": "Todas",
        "uni_btn_clear_results": "Ninguna",
        "uni_status_running_fmt": "Ejecutando cribado univariado en {n} predictor(es) candidato(s)...",
        "uni_status_completed_fmt": (
            "Cribado completado: {n} predictor(es) evaluado(s) ({splits} con cortes ≥ 2)."
        ),
        "uni_study_summary_fmt": "Objetivo: {target} · Evento: {label} · {engine} · {validation}",
        "uni_empty_ready": (
            "Seleccione objetivo, clase de interés y predictores candidatos a la izquierda, y pulse Ejecutar cribado."
        ),
        # --- Phase 9.2G: Async Screening & Explicit MRM Parameters (DEC-63) ---
        "uni_btn_more_params_collapsed": "▸ Más parámetros",
        "uni_btn_more_params_expanded": "▾ Más parámetros",
        "uni_param_train_pct": "Partición Train %:",
        "uni_param_cv_k": "Folds (k):",
        "uni_param_seed": "Semilla aleatoria:",
        "uni_param_min_child_size": "Tamaño mín. hijo:",
        "uni_btn_cancel": "Cancelar",
        "uni_status_progress_fmt": "Procesando {done} / {total}: {predictor}...",
        "uni_status_cancelling": "Cancelando cribado...",
        "uni_status_cancelled": "Cribado cancelado. Se conservaron los resultados previos.",
        "uni_status_failed": "Error en el cribado.",
        # --- Phase 9.2H: Explicit target, K>=3 modal guard, RESEARCH parity & 2-row bar (DEC-64) ---
        "uni_target_placeholder": "-- Seleccione objetivo --",
        "uni_target_required_tip": "Seleccione primero una variable objetivo para ejecutar el cribado.",
        "uni_modal_warning_fmt": (
            "Aviso MRM: La clase seleccionada ({pct:.1f}%) es la categoría modal más frecuente "
            "en este objetivo multiclase. Verifique el evento de interés antes del cribado."
        ),
        "uni_modal_majority_warning_fmt": (
            "Aviso MRM: La clase seleccionada ({pct:.1f}%) es la categoría modal más frecuente "
            "y mayoritaria (> 50%) en este objetivo multiclase. Verifique el evento de interés antes del cribado."
        ),
        "uni_bar_filter_label": "Filtrar:",
        "uni_bar_select_label": "Marcar:",
        "uni_checked_count_fmt": "{selected} / {shown} marcadas",
        "term_banking_uni_bin_events_col": "Eventos",
        "term_research_uni_bin_events_col": "Eventos",
        "term_custom_uni_bin_events_col": "Eventos",
        "term_banking_uni_bin_rate_col": "PD (%)",
        "term_research_uni_bin_rate_col": "Tasa (%)",
        "term_custom_uni_bin_rate_col": "Tasa (%)",
        "term_banking_uni_gov_tooltip": (
            "BANKING (BCBS CRE 32.4): suavizamiento de Jeffreys + piso prudencial PD (>= 0.0005), "
            "distinto de PD contables Point-in-Time (PIT) bajo IFRS 9."
        ),
        "term_research_uni_gov_tooltip": (
            "RESEARCH (Exploratorio): tasas de evento empíricas crudas sin suavizamiento "
            "de Jeffreys ni piso regulatorio."
        ),
        "term_custom_uni_gov_tooltip": (
            "CUSTOM (No regulatorio): parámetros personalizados de suavizamiento o piso."
        ),
        "term_banking_uni_exp_col_pd": "PD por segmento (prefijo pd)",
        "term_research_uni_exp_col_pd": "Probabilidad de hoja cruda (prefijo pd)",
        "term_custom_uni_exp_col_pd": "Probabilidad de hoja (prefijo pd)",
        "term_banking_uni_exp_col_logit": "Logit de PD — ln(p / (1 - p)) (prefijo logit_pd)",
        "term_research_uni_exp_col_logit": "Logit — ln(p / (1 - p)) (prefijo logit_pd)",
        "term_custom_uni_exp_col_logit": "Logit — ln(p / (1 - p)) (prefijo logit_pd)",
        # Phase 9.3 (DEC-66..71) — Opciones Avanzadas Dinámicas, Poda 1-SE y Estratificación por Peso
        "wiz2_adv_tab_stopping": "Reglas de Parada",
        "wiz2_adv_tab_chaid": "CHAID",
        "wiz2_adv_tab_crt": "C&RT",
        "wiz2_adv_tab_quest": "QUEST",
        "wiz2_adv_tab_engine": "Motor",
        "wiz2_adv_tab_pruning": "Poda",
        "wiz2_adv_tab_priors": "Prob. a priori",
        "wiz2_adv_tab_costs": "Costos",
        "wiz2_adv_min_parent_size": "Tamaño mínimo nodo padre:",
        "wiz2_adv_min_parent_tip": "Número mínimo de observaciones físicas requeridas en un nodo padre antes de intentar una división (>= 2).",
        "wiz2_adv_chi2_method": "Método de Chi-Cuadrado:",
        "wiz2_adv_chi2_pearson": "Chi-cuadrado de Pearson",
        "wiz2_adv_chi2_lr": "Razón de Verosimilitud (G²)",
        "wiz2_adv_allow_split_merged": "Permitir re-dividir categorías fusionadas (Kass 1980 §3.4)",
        "wiz2_adv_allow_split_merged_tip": "Evalúa re-divisiones binarias de grupos compuestos con >= 3 categorías en CHAID clásico.",
        "wiz2_adv_allow_split_merged_disabled_tip": "No disponible en Exhaustive CHAID: la trayectoria exhaustiva ya evalúa todas las fusiones hasta 2 grupos.",
        "wiz2_adv_bonferroni_adjust": "Aplicar ajuste de multiplicidad Bonferroni (recomendado)",
        "wiz2_adv_bonferroni_warn": "Advertencia MRM: Desactivar el ajuste Bonferroni de Kass infla el riesgo de error Tipo I y queda registrado en la huella del modelo.",
        "wiz2_adv_crt_criterion": "Criterio de división:",
        "wiz2_adv_crt_gini": "Gini",
        "wiz2_adv_crt_twoing": "Twoing",
        "wiz2_adv_crt_ordered_twoing": "Ordered Twoing",
        "wiz2_adv_prune_auto_chk": "Podar automáticamente al crecer (Crecer y Podar)",
        "wiz2_adv_prune_auto_tip": "Crece un árbol maximal y selecciona el subárbol óptimo de costo-complejidad según riesgo de validación.",
        "wiz2_adv_prune_unvalidated_tip": "No disponible con esquema 'Sin validación (100% Entrenamiento)': requiere Holdout o CV K-Fold para estimar riesgo y EE.",
        "wiz2_adv_prune_min_risk": "Riesgo mínimo (0-SE)",
        "wiz2_adv_prune_se_rule": "Regla de error estándar",
        "wiz2_adv_prune_se_mult": "Multiplicador SE:",
        "wiz2_adv_prune_se_hint": "0.00 = Riesgo Mínimo · 1.00 = Regla clásica 1-SE de Breiman (subárbol más pequeño dentro de R_min + m·SE).",
        "wiz2_adv_priors_training": "Desde datos de entrenamiento (empíricos)",
        "wiz2_adv_priors_equal": "Iguales para todas las clases (1 / K)",
        "wiz2_adv_priors_custom": "Priors personalizados por clase",
        "wiz2_adv_priors_col_class": "Clase",
        "wiz2_adv_priors_col_prior": "Prior",
        "wiz2_adv_priors_normalize": "Normalizar a 1.0",
        "wiz2_adv_priors_sum_fmt": "Suma = {total} (debe ser igual a 1.000000)",
        "wiz2_adv_priors_sum_invalid": "Priors inválidos: cada valor debe ser finito y > 0.0",
        "wiz2_adv_priors_adj_costs": "Ajustar priors usando costos de mala clasificación (priors alterados)",
        "wiz2_adv_priors_adj_costs_tip": "Calcula priors alterados de Breiman pi'(j) proporcionales a C(j) * pi(j) usando la matriz de costos activa.",
        "wiz2_adv_priors_adj_costs_disabled_tip": "Configure una matriz de costos no uniforme en la pestaña Costos para habilitar priors alterados.",
        "wiz2_adv_costs_scope_growth": "Observado (filas) × Predicho (columnas). Activa en crecimiento, poda y asignación terminal. Los costos no uniformes se registran en la huella criptográfica SHA-256.",
        "wiz2_adv_costs_scope_terminal": "Observado (filas) × Predicho (columnas). Aplicada a asignación terminal por mínimo costo esperado (no altera estadísticos CHAID). Los costos no uniformes se registran en la huella criptográfica SHA-256.",
        "wiz2_adv_costs_symmetric": "Simétrica",
        "wiz2_adv_costs_copy_upper": "Copiar Superior → Inferior",
        "wiz2_adv_costs_copy_lower": "Copiar Inferior → Superior",
        "wiz2_adv_costs_reset": "Restablecer Uniforme (1.0)",
        "wiz2_adv_costs_invalid": "Matriz de costos inválida: las entradas fuera de la diagonal deben ser números finitos >= 0.0.",
        "wiz2_s3_stratify_label": "Estratificar por:",
        "wiz2_s3_stratify_count": "Conteo de filas",
        "wiz2_s3_stratify_weight": "Peso muestral",
        "wiz2_s3_stratify_hint_no_weight": "Requiere columna de pesos en Paso 2",
        "wiz2_s3_stratify_disabled_no_weight_tip": "Seleccione una columna de peso en el Paso 2 para habilitar la estratificación por masa ponderada.",
        "wiz2_s3_stratify_disabled_none_tip": "La estratificación no aplica cuando el esquema es 'Sin validación (100% Entrenamiento)'.",
        "wiz2_s3_stratify_active_tip": "Equilibra train/test o pliegues CV por conteo físico de filas o por masa acumulada de pesos.",
        "menu_model_grow_and_prune": "Crecer Árbol y Podar (1-SE)",
        "act_grow_prune_unsupported_engine_tip": "La poda automática 1-SE está disponible únicamente para los motores C&RT y QUEST.",
        "act_grow_prune_unvalidated_tip": "La poda automática 1-SE requiere validación Holdout o CV K-Fold (deshabilitada para 100% Entrenamiento).",
        "prune_btn_auto_se": "Auto-Podar (m-SE)",
        "prune_btn_auto_se_tip": "Selecciona y aplica el subárbol más pequeño dentro de R_min + m·SE según el riesgo de validación independiente.",
        "msg_model_auto_pruned": "Auto-poda ({se}-SE): alpha={alpha}, hojas terminales={leaves}.",
        "v2p_sum_rpt_criterion": "Criterio de División",
        "v2p_sum_rpt_chi2_method": "Método Chi-Cuadrado",
        "v2p_sum_rpt_min_parent_size": "Tamaño Mín. Nodo Padre",
        "v2p_sum_rpt_bonferroni_warn": "Advertencia Bonferroni",
        "v2p_sum_rpt_priors": "Priors de Clase",
        "v2p_sum_rpt_priors_adj_costs": "ajustados por costos",
        "v2p_sum_rpt_cost_matrix": "Matriz de Costos",
        "v2p_sum_rpt_cost_matrix_active": "Activa (no uniforme, trazada en SHA-256)",
        "v2p_sum_rpt_auto_prune": "Regla de Auto-Poda",
        "v2p_sum_rpt_mrm_warnings": "Advertencias MRM",
        "v2p_sum_rpt_stratify_by": "Estratificar Por",
        "v2p_sum_rpt_weight_balance": "Balance de Pesos",
        "v2p_sum_rpt_weight_drift_fmt": "Deriva máx. de masa: {pct}%",
        # Phase 9.3D (DEC-72) — Endurecimiento MRM en Vivo
        "prune_unpruned_tag": "Sin podar",
        "prune_btn_restore_unpruned": "Restaurar sin podar",
        "msg_model_unpruned": "Árbol sin podar restaurado ({n} nodos).",
        "prune_imbalanced_collapse_note": (
            "Nota MRM: Con costos de mala clasificación 0-1 uniformes en una cartera desbalanceada, "
            "todas las divisiones colapsan a 1 hoja en alpha = 0.0000 porque predecir la clase mayoritaria "
            "minimiza el error 0-1 sin ponderar. Para conservar subárboles discriminantes al podar, "
            "configure Costos asimétricos o Priors Iguales (1/K) en Opciones Avanzadas."
        ),
        "hud_lbl_engine": "Motor:",
        "wiz2_adv_costs_hdr_actual": "Real: {label}",
        "wiz2_adv_costs_hdr_predicted": "Predicho: {label}",
        "wiz2_adv_costs_example_fmt": (
            "Ej.: para penalizar dejar pasar un evento {event} predicho como {other}, "
            "suba la celda fila Real: {event} × columna Predicho: {other}."
        ),
        "wiz2_adv_priors_adj_costs_inline_hint": "Requiere costos no uniformes en la pestaña Costos.",
        # --- Phase 9.4 Interactive Tree Editing (DEC-77) ---
        "menu_tree_interactive_section": "Edición Interactiva",
        "menu_tree_grow_one_level": "Crecer Árbol Un Nivel",
        "menu_tree_remove_one_level": "Quitar Un Nivel del Árbol",
        "menu_tree_grow_branch": "Crecer Rama",
        "menu_tree_remove_branch": "Quitar Rama",
        "menu_tree_select_surrogate": "Seleccionar Subrogado",
        "menu_tree_move_left": "Mover Nodo a la Izquierda",
        "menu_tree_move_right": "Mover Nodo a la Derecha",
        "ctx_grow_one_level": "Crecer Nodo Un Nivel",
        "ctx_grow_branch": "Crecer Rama",
        "ctx_select_predictor": "Seleccionar Predictor",
        "ctx_select_surrogate": "Seleccionar Subrogado",
        "ctx_define_split": "Definir División",
        "ctx_move_left": "Mover Nodo a la Izquierda",
        "ctx_move_right": "Mover Nodo a la Derecha",
        "ctx_edit_locked_tip": "Cambie a la muestra Entrenamiento para realizar ediciones estructurales.",
        "mrm_strip_reason_hint": "Documente el fundamento de negocio, riesgo o analítico de esta edición...",
        "mrm_strip_custom_banner": (
            "Modo de gobernanza CUSTOM — parámetros no regulatorios activos. "
            "Se requiere una justificación MRM estructurada para la trazabilidad de auditoría."
        ),
        "mrm_strip_counter_fmt": "{n}/{min_n} caracteres visibles mínimo (MRM {mode})",
        "mrm_strip_research_optional": "Opcional en modo RESEARCH (se registra en la pista de auditoría si se ingresa).",
        "iedit_def_mrm_hint_warn_fmt": "Justificación MRM: {n} / {min_n} caracteres mínimos",
        "iedit_def_mrm_hint_ok_fmt": "✓ Justificación MRM válida ({n})",
        "iedit_def_apply_tip_mrm_fmt": "Ingrese al menos {min_n} caracteres visibles en la justificación MRM para habilitar Aplicar ({n}/{min_n}).",
        "iedit_def_apply_tip_split_invalid": "Resuelva los errores de definición de división para habilitar Aplicar.",
        "iedit_btn_apply": "Aplicar",
        "iedit_quick_node_fmt": "{action} — Nodo {node_id}",
        "iedit_msg_ccp_committed": "Poda CCP activa confirmada como base; se limpió el historial previo de deshacer.",
        "iedit_err_univariate": "Las ediciones estructurales solo están disponibles para árboles multivariados.",
        "iedit_err_requires_leaf": "Esta acción requiere un nodo hoja terminal.",
        "iedit_err_requires_internal": "Esta acción requiere un nodo interno con división.",
        "iedit_err_no_cache": "Reentrene el modelo para habilitar el reajuste interactivo.",
        "iedit_err_no_score_split": "El motor activo no admite puntuar divisiones manuales.",
        "iedit_err_no_surrogate_support": "El motor activo no dispone de divisiones subrogadas.",
        "iedit_err_no_surrogates": "No hay divisiones subrogadas disponibles para este nodo.",
        "iedit_err_root_no_move": "El nodo raíz no tiene hermanos para reordenar.",
        "iedit_err_threshold_no_move": "Las divisiones por umbral tienen orden fijo izquierda (<=) / derecha (>).",
        "iedit_err_already_leftmost": "Este nodo ya es el hermano situado más a la izquierda.",
        "iedit_err_already_rightmost": "Este nodo ya es el hermano situado más a la derecha.",
        "iedit_skip_constant": "Constante en el nodo",
        "iedit_skip_no_split": "Sin división válida",
        "iedit_skip_min_child": "Incumple tamaño/peso mínimo de hijo",
        "iedit_badge_current": "Actual",
        "iedit_ineligible_tip_fmt": "Predictor no elegible: {reason}",
        "iedit_col_improvement": "Mejora",
        "iedit_col_delta_i": "ΔI",
        "iedit_col_stat_quest": "F (QUEST)",
        "iedit_col_p_value": "Valor p",
        "iedit_col_g2": "G²",
        "iedit_col_f_stat": "F",
        "iedit_col_chi2": "Chi-cuadrado",
        "iedit_col_adj_p": "p aj.",
        "iedit_col_predictor": "Predictor",
        "iedit_col_type": "Tipo",
        "iedit_col_branches": "Ramas",
        "iedit_col_split_preview": "Vista Previa de División",
        "iedit_col_rank": "Rango",
        "iedit_col_lambda_w": "Concordancia λ_w",
        "iedit_sel_pred_title": "Seleccionar Predictor — Nodo {node_id}",
        "iedit_sel_pred_header_fmt": "Nodo {node_id} (n = {n}) · Motor: {engine} · Actual: {current}",
        "iedit_none_leaf": "Ninguno (hoja)",
        "iedit_quest_single_pred_note": (
            "Nota: los valores p de QUEST reflejan evaluación forzada de un solo predictor "
            "y no son comparables directamente con los ajustes de Bonferroni del entrenamiento."
        ),
        "iedit_btn_copy_tsv": "Copiar TSV",
        "iedit_btn_apply_split": "Aplicar División",
        "iedit_sel_surr_title": "Seleccionar Subrogado — Nodo {node_id}",
        "iedit_sel_surr_header_fmt": "Nodo {node_id} · Motor: {engine} · Principal: {current}",
        "iedit_surr_tooltip_fmt": "Concordancia bruta: {agreement} | Mayoría: {majority} | n_used: {n_used} | invert: {invert}",
        "iedit_btn_promote_surrogate": "Promover Subrogado",
        "iedit_def_title": "Definir División — Nodo {node_id}",
        "iedit_def_node_fmt": "Nodo {node_id} (n = {n})",
        "iedit_def_arity_binary": "{engine} · Binario (2 ramas)",
        "iedit_def_arity_multi": "{engine} · Multivía (≥ 2 ramas)",
        "iedit_def_predictor_lbl": "Predictor:",
        "iedit_def_preview_title": "Vista Previa en Vivo (Filas de Entrenamiento)",
        "menu_file_close_project": "Cerrar proyecto",
        "dlg_close_project_body": (
            "¿Cerrar el proyecto actual y limpiar todos los árboles abiertos? "
            "Se perderán los cambios sin guardar."
        ),
        "menu_window_close_univariate": "Cerrar solo árboles univariados [U]",
        "menu_window_close_all": "Cerrar todos los árboles del proyecto",
        "dlg_close_univariate_body": (
            "¿Cerrar {n} árbol(es) univariado(s) [U]? "
            "Los árboles multivariados se conservarán."
        ),
        "dlg_close_all_trees_body": (
            "¿Cerrar los {n} árbol(es) abiertos? "
            "El conjunto de datos cargado permanecerá disponible."
        ),
        "msg_no_univariate_trees": "No hay árboles univariados [U] abiertos actualmente.",
        "inspection_mode_banner": (
            "Proyecto cargado en modo inspección — reentrene el modelo para "
            "habilitar crecimiento o edición de cortes."
        ),
        "iedit_grow_no_split_title": "No fue posible expandir el nodo",
        "iedit_grow_no_split_body": (
            "No se pudo dividir el nodo automáticamente bajo los criterios de "
            "parada actuales ({detail}).\n\n"
            "Utilice «Seleccionar predictor» o «Definir división» para "
            "aplicar un corte analítico manualmente."
        ),
        "iedit_grow_reason_rama_insuficiente": "observaciones insuficientes para cumplir el tamaño mínimo de rama",
        "iedit_grow_reason_sin_split": "no se encontró una división estadísticamente válida",
        "iedit_grow_reason_min_parent": "el tamaño del nodo es inferior al tamaño mínimo de nodo padre",
        "iedit_grow_reason_min_child": "las ramas hijas quedarían por debajo del tamaño mínimo de hijo",
        "iedit_grow_reason_max_depth": "se alcanzó la profundidad máxima permitida del árbol",
        "iedit_grow_reason_pure": "el nodo ya es puro (una sola clase)",
        "iedit_grow_reason_generic": "las reglas de parada impidieron una división automática adicional",
        "iedit_col_node": "Rama",
        "iedit_col_range_cats": "Rango / Categorías",
        "iedit_col_n": "n",
        "iedit_def_deciles_fmt": "Rango observado: [{lo}, {hi}] · Deciles: {deciles}",
        "iedit_def_cutpoint_fmt": "Punto de corte {n}:",
        "iedit_def_non_increasing_err": "Los puntos de corte deben ser estrictamente crecientes.",
        "iedit_btn_add_cutpoint": "Agregar Corte",
        "iedit_btn_remove_cutpoint": "Quitar Corte",
        "iedit_btn_add_cut": "Agregar Corte",
        "iedit_btn_remove_cut": "Quitar Corte",
        "iedit_ord_cut_active": "── [CORTE] ──",
        "iedit_ord_cut_inactive": "· · · (sin corte) · · ·",
        "iedit_btn_new_group": "Nuevo Grupo",
        "iedit_btn_delete_group": "Eliminar Grupo",
        "iedit_btn_move_left": "Mover Izquierda",
        "iedit_btn_move_right": "Mover Derecha",
        "iedit_nom_group_fmt": "Grupo {n}",
        "iedit_nom_cov_complete": "100% categorías asignadas",
        "iedit_nom_unassigned_fmt": "{n} sin asignar",
        "iedit_nom_duplicate_err": "Se detectó una categoría asignada por duplicado.",
        "iedit_nom_empty_group_err": "Cada grupo debe contener al menos una categoría.",
        "iedit_nom_arity_binary_err": "El motor binario requiere exactamente 2 grupos.",
        "iedit_nom_arity_multi_err": "Se requieren al menos 2 grupos.",
        "wiz2_s4_banking_floor_tip": (
            "Piso prudencial de PD (mínimo BCBS CRE 32.4 de 0.0005). Cualquier valor "
            ">= 0.0005 con suavizado bayesiano de Jeffreys activo permanece estrictamente en BANKING."
        ),
        "about_brand_subtitle": "ENTORNO DE SEGMENTACIÓN DE RIESGOS",
        "gov_details_title": "Diagnóstico de Configuración de Gobernanza",
        "gov_details_custom_intro": (
            "Este proyecto utiliza una configuración de gobernanza CUSTOM no regulatoria "
            "(cargada desde un artefacto externo, automatizado o heredado) que relaja "
            "uno o más invariantes prudenciales del modo BANKING."
        ),
        "gov_details_std_intro": (
            "Configuración de gobernanza activa para el árbol seleccionado."
        ),
        "gov_details_mode_lbl": "Modo activo:",
        "gov_details_invariants_lbl": "Invariantes relajados:",
        "gov_details_guidance": (
            "Para restablecer el cumplimiento regulatorio pleno (SR 11-7 / BCBS CRE 32.4), "
            "reentrene el modelo en modo BANKING con suavizado de Jeffreys activo y "
            "piso de PD >= 0.0005."
        ),
        "mrm_cat_business_policy": "Política de negocio",
        "mrm_cat_monotonicity": "Monotonicidad",
        "mrm_cat_regulatory_alignment": "Requerimiento regulatorio",
        "mrm_cat_low_sample_stability": "Estabilidad de muestra",
        "mrm_cat_other": "Otro",
        "pred_type_continuous": "Continua",
        "pred_type_ordinal": "Ordinal",
        "pred_type_nominal": "Nominal",
        "iedit_sel_pred_hint_none": (
            "Seleccione una fila de predictor candidato elegible para habilitar Aplicar División."
        ),
        "iedit_sel_pred_hint_no_eligible": (
            "No existen predictores candidatos elegibles para dividir este nodo."
        ),
        "iedit_def_err_min_child_size": (
            "Una o más ramas quedan por debajo del tamaño mínimo de nodo hijo."
        ),
        "iedit_def_err_min_child_weight": (
            "Una o más ramas quedan por debajo del peso mínimo de nodo hijo."
        ),
        "iedit_def_err_empty_branch": (
            "Cada rama debe contener al menos una observación de entrenamiento."
        ),
        "iedit_def_err_binary_required": (
            "Este motor requiere una división estrictamente binaria (2 ramas)."
        ),
        "iedit_def_err_out_of_bounds": (
            "Los puntos de corte deben situarse dentro del rango observado del predictor."
        ),
        "iedit_def_err_invalid_spec": (
            "La especificación de división propuesta no es válida para este nodo."
        ),
        "prune_zone_manual_title": "Poda Manual de Subárbol",
        "prune_zone_auto_title": "Poda Automática Breiman m-SE",
        "defvar_intervals_reason_engine": (
            "Los intervalos CHAID aplican únicamente con un motor CHAID o Exhaustive CHAID."
        ),
        "defvar_intervals_reason_role": (
            "Los intervalos CHAID aplican únicamente a variables predictoras (no a Objetivo, Peso o Población)."
        ),
        "defvar_intervals_reason_non_cont": (
            "Los intervalos CHAID aplican únicamente a predictores con nivel de medición Continuo."
        ),
        "mrm2_ecl_warn_both": (
            "Aviso MRM: este modelo registra {overrides} intervención(es) manual(es) y presenta "
            "métricas OOS/OOT pendientes o desactualizadas. Reevalúe la validación antes de reportar."
        ),
        "mrm2_ecl_warn_overrides_only": (
            "Aviso MRM: este modelo registra {overrides} intervención(es) manual(es) en la pista de auditoría."
        ),
        "mrm2_ecl_warn_stale_only": (
            "Aviso MRM: las métricas de validación OOS/OOT están pendientes o desactualizadas. "
            "Reevalúe la validación antes de reportar."
        ),
        "mrm2_ecl_csv_hint": (
            "Seleccione un archivo tabular de cartera puntuada con las columnas pd_current, lgd, ead, "
            "exposure_id, days_past_due y pd_initial para habilitar Calcular."
        ),
        "mrm2_cc_empty_hint": (
            "Configure Campeón, Retador y el conjunto de evaluación arriba y haga clic en "
            "Ejecutar para calcular las métricas comparativas."
        ),
        "wiz2_s1_btn_configure_pop_ok": "Categorías incluidas",
        "wiz2_s1_btn_configure_pop_ok_fmt": "Categorías incluidas ({sel}/{total})",
        "wiz2_pop_dlg_title": "Filtro de población — Categorías incluidas",
        "wiz2_pop_dlg_search_placeholder": "Buscar valores...",
        "wiz2_pop_dlg_select_all": "Seleccionar todo",
        "wiz2_pop_dlg_clear_all": "Limpiar todo",
        "wiz2_pop_dlg_counter_fmt": "{sel} de {total} categorías incluidas",
        "wiz2_adv_max_depth_tip": (
            "0 = solo nodo raíz (construcción interactiva desde Nodo 0); "
            "1–20 = profundidad automática del árbol."
        ),
        "iedit_ord_col_category": "Categoría",
        "iedit_ord_col_n": "n",
        "iedit_ord_col_group": "Grupo",
        "iedit_ord_col_cut_below": "Corte debajo",
        "mrm2_cc_btn_export_report": "Exportar reporte",
        "mrm2_cc_export_dialog_title": "Exportar reporte de comparación",
        "mrm2_cc_export_filter": "Reporte CSV (*.csv);;Reporte Markdown (*.md)",
        "node_tip_predicted": "Predicho",
        "node_tip_impurity": "Impureza (I_G)",
        "node_tip_reason": "Motivo",
        "node_tip_split": "División",
        "node_tip_pruned_override": "Intervención manual: Podado [P]",
        # --- DEC-81: Institutional finish (Pass 1) ---
        "dec81_algo_family_classical": "Partición Recursiva Clásica",
        "dec81_algo_family_specialized": "Motores especializados",
        "dec81_algo_catalog_label": "Catálogo de algoritmos",
        "dec81_algo_empty_prompt": "Seleccione un algoritmo en el catálogo para inspeccionar su ficha técnica y requisitos MRM",
        "dec81_algo_lbl_family": "Familia",
        "dec81_algo_lbl_arity": "Aridad de partición",
        "dec81_algo_arity_multi": "Multivía",
        "dec81_algo_arity_binary": "Binaria",
        "dec81_algo_lbl_targets": "Tipos de objetivo admitidos",
        "dec81_algo_tgt_binary": "Binario",
        "dec81_algo_tgt_categorical": "Categórico (multiclase)",
        "dec81_algo_tgt_continuous": "Continuo",
        "dec81_algo_lbl_caps": "Capacidades activas",
        "dec81_algo_cap_pruning": "Poda por costo-complejidad",
        "dec81_algo_cap_surrogates": "Particiones sustitutas",
        "dec81_algo_cap_costs": "Costos de mala clasificación y probabilidades a priori",
        "dec81_algo_cap_merging": "Fusión multivía de categorías",
        "dec81_algo_lbl_citation": "Referencia principal",
        "dec81_algo_lbl_governance": "Nota de gobernanza MRM",
        "dec81_algo_desc_chaid": "Detección automática de interacciones por chi-cuadrado. Construye árboles multivía fusionando categorías del predictor estadísticamente indistinguibles y particionando por el predictor más significativo.",
        "dec81_algo_desc_chaid_exhaustive": "Variante exhaustiva de CHAID. Continúa fusionando categorías hasta que quedan solo dos grupos y luego elige la partición mejor respaldada, reduciendo la sensibilidad al umbral de fusión.",
        "dec81_algo_desc_crt": "Árboles de clasificación y regresión. Construye árboles estrictamente binarios buscando la partición con mayor reducción de impureza, con poda por costo-complejidad y particiones sustitutas para valores faltantes.",
        "dec81_algo_desc_quest": "Árbol estadístico rápido, insesgado y eficiente. Elige la variable de partición mediante pruebas de significancia antes de seleccionar el punto de corte, eliminando el sesgo hacia predictores con muchos niveles. Las particiones son binarias.",
        "dec81_algo_gov_chaid": "El ajuste de multiplicidad de Bonferroni limita las particiones espurias. Cada corrida es exactamente reproducible desde su SplitConfig inmutable y su params_fingerprint SHA-256.",
        "dec81_algo_gov_chaid_exhaustive": "Los valores p ajustados por Bonferroni gobiernan cada partición. El SplitConfig congelado y su params_fingerprint SHA-256 garantizan la reproducibilidad exacta de la ruta de fusión.",
        "dec81_algo_gov_crt": "La poda por costo-complejidad limita el sobreajuste. Las probabilidades a priori y los costos de mala clasificación forman parte de la huella del SplitConfig, por lo que los resultados se reproducen exactamente.",
        "dec81_algo_gov_quest": "La selección insesgada de variables evita favorecer predictores de alta cardinalidad. La configuración queda congelada en SplitConfig y se firma con SHA-256 para una reproducibilidad exacta.",
        "btn_accept": "Aceptar",
        "dec81_sc_title": "Referencia de atajos de teclado",
        "dec81_sc_col_action": "Acción",
        "dec81_sc_col_shortcut": "Atajo",
        "dec81_sc_cat_file": "Archivo",
        "dec81_sc_cat_edit": "Edición",
        "dec81_sc_cat_tree": "Árbol y Lienzo",
        "dec81_sc_cat_mrm": "Validación y MRM",
        "dec81_sc_cat_window": "Ventana y Ayuda",
        "dec81_sc_wheel_action": "Ampliar o reducir el lienzo del árbol",
        "dec81_sc_wheel_keys": "Ctrl + Rueda del ratón",
        "dec81_gg_title": "Guía de modos de gobernanza",
        "dec81_gg_intro": "TreeGov ofrece dos modos oficiales de gobernanza en la interfaz. El modo se elige en el asistente, queda estampado en el árbol y se aplica de forma consistente en cada diálogo y exportación posterior.",
        "dec81_gg_col_topic": "Control",
        "dec81_gg_mode_banking": "BANKING — MRM / IFRS 9",
        "dec81_gg_mode_research": "RESEARCH — Crudo",
        "dec81_gg_row_purpose": "Uso previsto",
        "dec81_gg_row_estimator": "Estimador de probabilidad",
        "dec81_gg_row_floor": "Piso de PD",
        "dec81_gg_row_immutable": "Inmutabilidad de la configuración",
        "dec81_gg_row_fingerprint": "Sello de reproducibilidad",
        "dec81_gg_row_interventions": "Intervenciones manuales",
        "dec81_gg_banking_purpose": "Modelos regulados de riesgo de crédito validados bajo expectativas MRM e IFRS 9.",
        "dec81_gg_research_purpose": "Análisis exploratorio y académico sobre tasas empíricas crudas.",
        "dec81_gg_banking_estimator": "El estimador de Jeffreys (a priori Beta(½, ½)) suaviza la probabilidad de cada nodo.",
        "dec81_gg_research_estimator": "Frecuencias empíricas crudas, sin suavizado.",
        "dec81_gg_banking_floor": "0.0005 (BCBS CRE 32.4, exposiciones no soberanas); solo puede aumentarse.",
        "dec81_gg_research_floor": "No se aplica piso de PD.",
        "dec81_gg_both_immutable": "SplitConfig es una configuración congelada: un árbol entrenado no puede alterarse silenciosamente.",
        "dec81_gg_both_fingerprint": "Un params_fingerprint SHA-256 sella la configuración completa.",
        "dec81_gg_banking_interventions": "La justificación MRM es obligatoria (categoría y un motivo de al menos 10 caracteres) y se almacena en la pista de auditoría.",
        "dec81_gg_research_interventions": "La justificación es opcional (la categoría por defecto es Otra); las intervenciones se siguen registrando.",
        "dec81_gg_footer": "Los modelos cargados desde artefactos externos o heredados que relajan invariantes de BANKING se muestran como CUSTOM (no regulatorio) con un banner ámbar.",
        "menu_help_academic_refs": "Referencias académicas y regulatorias",
        "dec81_ar_title": "Referencias académicas y regulatorias",
        "dec81_ar_intro": "Fuentes primarias de los algoritmos, la estadística y los controles de gobernanza. Los enlaces abren el DOI oficial o la página del editor en su navegador.",
        "dec81_ar_search_placeholder": "Filtrar referencias (autor, año, tema)...",
        "dec81_ar_counter_fmt": "{shown} de {total} referencias mostradas",
        "dec81_ar_no_match": "Ninguna referencia coincide con el filtro.",
        "dec81_ar_cat_chaid": "CHAID y CHAID exhaustivo",
        "dec81_ar_cat_crt": "C&RT y poda",
        "dec81_ar_cat_quest": "QUEST",
        "dec81_ar_cat_stats": "Validación, inferencia y estadística MRM",
        "dec81_ar_cat_regulatory": "Marcos regulatorios",
        "dec81_ar_open_source": "Abrir fuente",
        "dec81_ar_reg_sr117": "Guía supervisora sobre gestión del riesgo de modelo: desarrollo, validación, gobernanza y uso de modelos.",
        "dec81_ar_reg_bcbs": "Marco de Basilea, componentes de riesgo del enfoque IRB: estimación y pisos de la probabilidad de incumplimiento.",
        "dec81_ar_reg_eba": "Directrices de la EBA sobre la estimación de PD y LGD y el tratamiento de las exposiciones en incumplimiento.",
        "dec81_ar_reg_ifrs9": "Instrumentos financieros: clasificación, medición y modelo de deterioro por pérdida crediticia esperada.",
        "btn_reset": "Restablecer",
        "gains_copy_full_panel": "Copiar panel completo (KPIs + 5 gráficos)",
        "gains_copy_this_chart": "Copiar este gráfico (PNG)",
        "gains_copy_full_panel_ctx": "Copiar panel completo (PNG)",
        "gains_copy_chart_cumulative": "Ganancias acumuladas",
        "gains_copy_chart_ks": "Curva KS",
        "gains_copy_chart_roc": "Curva ROC",
        "gains_copy_chart_response": "Tasa de respuesta",
        "gains_copy_chart_lift": "Elevación (Lift)",
        "explorer_ctx_rename_project": "Renombrar proyecto",
        "explorer_ctx_save_project_as": "Guardar proyecto como",
        "dlg_rename_project_title": "Renombrar proyecto",
        "dlg_rename_project_label": "Nombre del proyecto:",
        "dlg_rename_project_err_empty": "El nombre del proyecto no puede estar vacío.",
        "dlg_rename_project_err_max_len": "El nombre del proyecto debe tener como máximo {max_len} caracteres.",
        "node_card_title_fmt": "Nodo {id}",
        "node_card_col_category": "Categoría",
        "uni_no_split_1_leaf": "Sin corte (1 hoja)",
        "v2p_alert_none": "Ninguna",
        "v2p_alert_warning": "Advertencia",
        "v2p_alert_critical": "Crítica",
        "v2p_sum_rpt_target_class_fmt": "{target} (clase={cls})",
        "v2p_sum_scheme_holdout": "Holdout",
        "v2p_sum_scheme_cv": "Validación cruzada (CV)",
        "v2p_sum_scheme_none": "Sin validación",
        "v2p_gov_label_banking": "BANKING — Validado MRM",
        "v2p_gov_label_research": "RESEARCH — Exploratorio (No prudencial)",
        "v2p_gov_label_custom_fmt": "CUSTOM — No regulatorio ({details})",
        "menu_help_user_manual": "Manual de usuario",
        "dec87_manual_title": "Manual de usuario de TreeGov",
        "dec87_manual_search_placeholder": "Buscar en el manual (p. ej. Gini, PSI, CHAID, MCP)...",
        "dec87_manual_btn_prev": "Anterior",
        "dec87_manual_btn_next": "Siguiente",
        "dec87_manual_matches_fmt": "{n} coincidencias",
        "dec87_manual_matches_none": "Sin coincidencias",
        "dec87_manual_btn_open_browser": "Abrir en navegador",
        "dec87_manual_toc_header": "Contenido",
        "dec87_manual_browser_fallback_title": "Manual de usuario sin conexión",
        "dec87_manual_browser_fallback_body": "El sistema no pudo abrir el navegador automáticamente. El manual HTML5 sin conexión se guardó en:\n{path}",
        "dec87_manual_doc_link_notice": "El documento de referencia '{name}' está disponible en el repositorio de documentación de TreeGov.",
    },
}

SUPPORTED: tuple[str, ...] = tuple(_STRINGS)
VALID_GOVERNANCE_MODES: frozenset[str] = frozenset(
    {"BANKING", "RESEARCH", "CUSTOM"}
)
_DEFAULT: str = "en"
_current: str = _DEFAULT


def tr(key: str, lang: str | None = None) -> str:
    """Return the string for `key` in `lang` (active language if None)."""
    lang = _current if lang is None else lang
    try:
        table = _STRINGS[lang]
    except KeyError:
        raise ValueError(
            f"Unsupported language: {lang!r} (supported: {SUPPORTED})"
        ) from None
    try:
        return table[key]
    except KeyError:
        raise KeyError(f"Unknown i18n key: '{key}'") from None


def set_language(lang: str) -> None:
    """Activate `lang` as the module-level current language."""
    global _current
    if lang not in _STRINGS:
        raise ValueError(
            f"Unsupported language: {lang!r} (supported: {SUPPORTED})"
        )
    _current = lang


def get_language() -> str:
    """Return the active language code ("en" or "es")."""
    return _current


def detect_system_language() -> str:
    """Best locale guess: QLocale.system().name() 'es_EC' -> 'es'; else 'en'.

    QLocale.system() is static-safe: no QApplication instance required.
    """
    code = QLocale.system().name().split("_")[0].lower()
    return code if code in _STRINGS else _DEFAULT


def tr_term(concept: str, mode: str, lang: str | None = None) -> str:
    """Resolve tri-state governance terminology (BANKING / RESEARCH / CUSTOM).

    Fail-fast policy (DEC-33 / CB-S2-06): ``mode`` must normalize to one of
    ``{"BANKING", "RESEARCH", "CUSTOM"}``; any other value raises ValueError
    without silent fallback.
    """
    if not isinstance(mode, str):
        raise ValueError(
            f"Unsupported governance mode: {mode!r} "
            f"(valid: {sorted(VALID_GOVERNANCE_MODES)})"
        )
    mode_norm = mode.strip().upper()
    if mode_norm not in VALID_GOVERNANCE_MODES:
        raise ValueError(
            f"Unsupported governance mode: {mode!r} "
            f"(valid: {sorted(VALID_GOVERNANCE_MODES)})"
        )
    return tr(f"term_{mode_norm.lower()}_{concept}", lang=lang)


class LanguageBus(QObject):
    """Notification channel for live language switches (Phase 2.1).

    Design invariant: every language change enters through the shell language
    switcher, which (1) calls set_language(), then (2) emits this bus.
    Dialogs and widgets connect to the bus to retranslate themselves while
    open and detach on close via disconnect_language_bus() (MAY-04).
    """

    language_changed = Signal(str)


language_bus = LanguageBus()  # process-wide singleton


def disconnect_language_bus(slot: Callable[..., Any]) -> bool:
    """Safely detach ``slot`` from ``language_bus.language_changed`` (MAY-04).

    Idempotent: returns True when a live connection was removed, and False if
    the slot was already disconnected or its Qt receiver was destroyed.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            disconnected = language_bus.language_changed.disconnect(slot)
        return bool(disconnected) if disconnected is not None else True
    except (RuntimeError, TypeError):
        return False
