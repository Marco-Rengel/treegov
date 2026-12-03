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
        "menu_file_new_wizard": "New Model Wizard...",
        "menu_file_open": "Open Dataset...",
        "menu_file_exit": "Exit",
        "menu_edit_undo": "Undo",
        "menu_format_node_display": "Node Display...",
        "menu_analysis_var_types": "Define Variable Types...",
        "menu_window_tile": "Tile",
        "menu_model_train": "Train",
        "menu_model_evaluate_oos": "Evaluate OOS",
        "menu_model_view_cv": "View CV",
        "cv_report_title": "Cross-validation report",
        "cv_report_fold_header": "Per-fold metrics",
        "menu_model_load_oot": "Load OOT Cohort...",
        "menu_model_prune": "Prune Tree...",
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
        "step2_target_label": "Target (binary 0/1):",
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
        "wizard_population_ok_title": "Population OK values",
        "wizard_population_ok_hint": (
            "Check every value that should be treated as OK. Every "
            "unchecked value becomes an exclusion reason."
        ),
        "wizard_population_ok_col_value": "Value",
        "wizard_population_ok_col_count": "Rows",
        "wizard_population_ok_col_ok": "OK",
        "step3_title": "Step 3 — Validation scheme",
        "step3_subtitle": "Stratified holdout partition (Hamilton-Hare).",
        "step3_scheme_none": "Do not validate",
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
        "step4_advanced_options": "Advanced Options...",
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
        "dlg_open_dataset_filter": "CSV files (*.csv)",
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
        "reports_export_save": "Save as...",
        "reports_export_close": "Close",
        "reports_export_saved_title": "Export successful",
        "reports_export_saved_body": "HTML saved to:\n{path}",
        "reports_export_error_title": "Export error",
        "reports_export_error_body": "Could not save file:\n{error}",
        "reports_export_file_filter": "HTML files (*.html)",
        "reports_export_default_filename": "treegov_report.html",
        "reports_export_hint": "Preview below. Use 'Save as...' to save the file.",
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
        "menu_analysis_batch": "Batch Scoring...",
        "menu_analysis_cc": "Champion-Challenger...",
        # --- Phase 7: IFRS 9 / ECL ---
        "menu_analysis_ecl": "IFRS 9 / ECL...",
        "ecl_dlg_title": "IFRS 9 / ECL Calculation",
        "ecl_input_csv": "Scoring CSV:",
        "ecl_input_dialog_title": "Select scoring CSV",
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
        "dlg_btn_browse": "Browse...",
        "dlg_btn_run": "Run",
        "dlg_btn_cancel": "Cancel",
        "dlg_col_metric": "Metric",
        "dlg_col_champion": "Champion",
        "dlg_col_challenger": "Challenger",
        "dlg_col_delta": "Delta",
        # Aliases consumed by scoring_dialogs.py (kept separate from the
        # menu contract above so both public naming schemes remain stable).
        "scoring_btn_browse": "Browse...",
        "scoring_btn_execute": "Run",
        "scoring_csv_filter": "CSV files (*.csv)",
        "scoring_policy_label": "Unseen policy:",
        "unseen_policy_exclude": "Exclude unseen categories",
        "unseen_policy_error": "Raise an error for unseen categories",
        "unseen_policy_majority": "Use majority fallback",
        "batch_dialog_title": "Batch Scoring",
        "batch_input_label": "Input CSV:",
        "batch_output_label": "Output CSV:",
        "batch_chunksize_label": "Chunk size:",
        "batch_include_rules_label": "Include decision rules",
        "batch_input_dialog_title": "Select input CSV",
        "batch_output_dialog_title": "Select output CSV",
        "batch_success_title": "Batch scoring completed",
        "batch_success_body": (
            "Output: {output}\nTotal: {total}\nScored: {scored}\n"
            "Excluded: {excluded}\nMajority fallbacks: {fallbacks}"
        ),
        "cc_dialog_title": "Champion-Challenger",
        "cc_eval_label": "Evaluation CSV:",
        "cc_eval_dialog_title": "Select evaluation CSV",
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
        "cc_col_delta": "Delta",
        "cc_result_summary": (
            "Champion: {champion}\nChallenger: {challenger}\n"
            "Common routed rows: {common}"
        ),
        "menu_analysis_univariate": "Generate Univariate Trees",
        "univariate_title": "Univariate Trees",
        "univariate_col_predictor": "Predictor",
        "univariate_col_gini": "Gini",
        "univariate_col_ks": "KS",
        "univariate_col_cuts": "Cuts",
        "univariate_btn_copy": "Copy TSV",
        "univariate_btn_export": "Export CSV",
        "univariate_empty": "No univariate trees available. Train a model first.",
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
        "term_banking_act_oot": "Load OOT Cohort...",
        "term_research_act_oot": "Out-of-Time Evaluation...",
        "term_custom_act_oot": "Out-of-Time Evaluation (Non-reg.)...",
        "term_banking_act_batch": "Batch Scoring...",
        "term_research_act_batch": "Batch Prediction...",
        "term_custom_act_batch": "Batch Prediction (Non-reg.)...",
        "term_banking_act_cc": "Champion-Challenger...",
        "term_research_act_cc": "Model Comparison...",
        "term_custom_act_cc": "Model Comparison (Non-reg.)...",
        "term_banking_act_audit_trail": "View Audit Trail (Manual Overrides)...",
        "term_research_act_audit_trail": "Edit History (Manual Edits)...",
        "term_custom_act_audit_trail": "Audit Trail (Non-reg.)...",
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
        "menu_view_explorer": "Project Explorer",
        "menu_view_treemap": "Tree Map",
        "menu_view_dataviewer": "Data Viewer",
        "menu_file_export_sql": "Export SQL...",
        "menu_file_export_python": "Export Python...",
        "menu_file_export_markdown": "Export Markdown...",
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
        "rules_btn_export": "Export…",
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
        "summary_field_cv_k": "CV folds:",
        "summary_field_n_train": "Training rows:",
        "summary_field_n_test": "Test rows:",
        "summary_field_n_oot": "OOT rows:",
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
        "summary_btn_export": "Export…",
        "summary_export_title": "Export summary",
        "summary_export_saved": "Summary saved to:\n{path}",
        "summary_export_error": "Could not save file:\n{error}",
        # --- Phase 3.12.f: Node-filtered DataViewer ---
        "data_viewer_partition_label": "Partition:",
        "data_viewer_partition_train": "Training",
        "data_viewer_partition_oos": "Test (OOS)",
        "data_viewer_partition_oot": "OOT",
        "data_viewer_partition_all": "All rows",
        "data_viewer_node_hint": "Rows of node {node_id}",
        "data_viewer_node_empty": (
            "No cases for the selected node and partition."
        ),
        # --- Phase 3.12.g: Gains curves ---
        "gains_chart_title_cumulative": "Cumulative gains",
        "gains_chart_title_response": "Response rate",
        "gains_chart_title_lift": "Lift",
        "gains_chart_axis_percentile": "Percentile",
        "gains_chart_empty": "No gains table to plot.",
        # --- Phase 8.0 (Ola 2A): Shell v2 menus, banners, locks, and badges ---
        "menu_file_new_project": "New Project",
        "menu_file_open_project": "Open Project...",
        "menu_file_save_project": "Save Project",
        "menu_file_save_project_as": "Save Project As...",
        "menu_file_new_tree": "New Tree...",
        "menu_file_export": "Export",
        "menu_file_revert_project": "Revert to Saved",
        "menu_edit_redo": "Redo",
        "menu_edit_copy": "Copy",
        "menu_edit_copy_tree_image": "Copy Tree Image",
        "menu_edit_find_node": "Find Node",
        "menu_edit_select_terminal": "Select Terminal Nodes",
        "menu_edit_select_terminal_all": "All Terminal Nodes",
        "menu_edit_select_terminal_rule": "Rule-Based / Top-N...",
        "menu_edit_clear_selection": "Clear Selection",
        "menu_view_sample": "Sample",
        "menu_view_sample_train": "Training",
        "menu_view_sample_test": "Testing",
        "menu_view_sample_oot": "OOT",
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
        "menu_view_format_active": "Format Active View...",
        "menu_tree_define_variable": "Define Variable...",
        "menu_tree_advanced_options": "Advanced Options...",
        "menu_window_split_side_by_side": "Split Side-by-Side",
        "menu_window_close_active": "Close Active Tree",
        "menu_window_close_others": "Close Other Trees",
        "menu_window_next_tree": "Next Tree",
        "menu_window_prev_tree": "Previous Tree",
        "menu_help_shortcuts": "Keyboard Shortcuts Reference",
        "menu_help_governance_guide": "Governance Modes Guide",
        "tab_gains_risks": "Gains & Risks",
        "tab_data_viewer": "Data Viewer",
        "banner_custom_title": "CUSTOM Mode (Non-regulatory)",
        "banner_custom_body": (
            "CUSTOM — Non-regulatory mode: prudential invariants relaxed "
            "({invariants}). Not suitable for BCBS / IFRS 9 reporting."
        ),
        "banner_custom_details": "View details",
        "sample_lock_testing": "Testing (Read-only)",
        "sample_lock_oot": "OOT (Read-only)",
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
            "Editing specification on a trained tree will reset the active model. "
            "Continue?"
        ),
        "dlg_close_others_body": "Close {n} other tree(s) from the project?",
        "file_filter_tgproj": "TreeGov Project (*.tgproj)",
        "menu_export_model": "Model (XML/JSON)...",
        "menu_export_tree_html": "Tree (HTML5)...",
        "menu_export_gains": "Gains Table (CSV/TSV)...",
        "menu_export_chart": "Gains Chart (PNG/SVG)...",
        "menu_export_risk": "Risk Table...",
        "menu_export_rules": "Rules (SQL/Python/Decision)...",
        "menu_export_summary": "Summary (Markdown/HTML)...",
        "menu_cycle_focus": "Cycle Focus",
        "split_empty_hint": "Add a second tree to compare side-by-side.",
        "split_summary_fmt": (
            "Engine: {engine}\nState: {state}\n"
            "Nodes: {nodes} | Leaves: {leaves}\nFingerprint: {fp}"
        ),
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
        "menu_file_new_wizard": "Asistente de nuevo modelo...",
        "menu_file_open": "Abrir dataset...",
        "menu_file_exit": "Salir",
        "menu_edit_undo": "Deshacer",
        "menu_format_node_display": "Presentación de nodos...",
        "menu_analysis_var_types": "Definir tipos de variable...",
        "menu_window_tile": "Mosaico",
        "menu_model_train": "Entrenar",
        "menu_model_evaluate_oos": "Evaluar OOS",
        "menu_model_view_cv": "Ver CV",
        "cv_report_title": "Reporte de validación cruzada",
        "cv_report_fold_header": "Métricas por fold",
        "menu_model_load_oot": "Cargar cohorte OOT...",
        "menu_model_prune": "Podar Árbol...",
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
        "step2_target_label": "Objetivo (binario 0/1):",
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
        "wizard_population_ok_title": "Valores OK de población",
        "wizard_population_ok_hint": (
            "Marque todos los valores que deban tratarse como OK. Cada "
            "valor no marcado se convierte en un motivo de exclusión."
        ),
        "wizard_population_ok_col_value": "Valor",
        "wizard_population_ok_col_count": "Filas",
        "wizard_population_ok_col_ok": "OK",
        "step3_title": "Paso 3 — Esquema de validación",
        "step3_subtitle": "Partición holdout estratificada (Hamilton-Hare).",
        "step3_scheme_none": "No validar",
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
        "step4_advanced_options": "Opciones avanzadas...",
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
        "dlg_open_dataset_filter": "Archivos CSV (*.csv)",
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
        "reports_export_save": "Guardar como...",
        "reports_export_close": "Cerrar",
        "reports_export_saved_title": "Exportación exitosa",
        "reports_export_saved_body": "HTML guardado en:\n{path}",
        "reports_export_error_title": "Error al exportar",
        "reports_export_error_body": "No se pudo guardar el archivo:\n{error}",
        "reports_export_file_filter": "Archivos HTML (*.html)",
        "reports_export_default_filename": "treegov_report.html",
        "reports_export_hint": "Vista previa abajo. Use 'Guardar como...' para guardar el archivo.",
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
        "menu_analysis_batch": "Puntuación por Lotes...",
        "menu_analysis_cc": "Campeón-Retador...",
        # --- Phase 7: IFRS 9 / ECL ---
        "menu_analysis_ecl": "IFRS 9 / ECL...",
        "ecl_dlg_title": "Cálculo IFRS 9 / ECL",
        "ecl_input_csv": "CSV de scoring:",
        "ecl_input_dialog_title": "Seleccionar CSV de scoring",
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
        "dlg_btn_browse": "Examinar...",
        "dlg_btn_run": "Ejecutar",
        "dlg_btn_cancel": "Cancelar",
        "dlg_col_metric": "Métrica",
        "dlg_col_champion": "Campeón",
        "dlg_col_challenger": "Retador",
        "dlg_col_delta": "Delta",
        # Aliases consumed by scoring_dialogs.py (kept separate from the
        # menu contract above so both public naming schemes remain stable).
        "scoring_btn_browse": "Examinar...",
        "scoring_btn_execute": "Ejecutar",
        "scoring_csv_filter": "Archivos CSV (*.csv)",
        "scoring_policy_label": "Política de no vistos:",
        "unseen_policy_exclude": "Excluir categorías no vistas",
        "unseen_policy_error": "Lanzar error con categorías no vistas",
        "unseen_policy_majority": "Usar fallback de mayoría",
        "batch_dialog_title": "Puntuación por Lotes",
        "batch_input_label": "CSV de entrada:",
        "batch_output_label": "CSV de salida:",
        "batch_chunksize_label": "Tamaño de lote:",
        "batch_include_rules_label": "Incluir reglas de decisión",
        "batch_input_dialog_title": "Seleccionar CSV de entrada",
        "batch_output_dialog_title": "Seleccionar CSV de salida",
        "batch_success_title": "Puntuación por lotes completada",
        "batch_success_body": (
            "Salida: {output}\nTotal: {total}\nPuntuadas: {scored}\n"
            "Excluidas: {excluded}\nFallbacks a mayoría: {fallbacks}"
        ),
        "cc_dialog_title": "Campeón-Retador",
        "cc_eval_label": "CSV de evaluación:",
        "cc_eval_dialog_title": "Seleccionar CSV de evaluación",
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
        "cc_col_delta": "Delta",
        "cc_result_summary": (
            "Campeón: {champion}\nRetador: {challenger}\n"
            "Filas enrutables comunes: {common}"
        ),
        "menu_analysis_univariate": "Generar Árboles Univariados",
        "univariate_title": "Árboles Univariados",
        "univariate_col_predictor": "Predictor",
        "univariate_col_gini": "Gini",
        "univariate_col_ks": "KS",
        "univariate_col_cuts": "Cortes",
        "univariate_btn_copy": "Copiar TSV",
        "univariate_btn_export": "Exportar CSV",
        "univariate_empty": "No hay árboles univariados disponibles. Entrene un modelo primero.",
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
        "menu_tree_define_split": "Definir Corte",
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
        "term_banking_act_oot": "Cargar cohorte OOT...",
        "term_research_act_oot": "Evaluación fuera de tiempo...",
        "term_custom_act_oot": "Evaluación OOT (No reg.)...",
        "term_banking_act_batch": "Scoring por lotes...",
        "term_research_act_batch": "Predicción por lotes...",
        "term_custom_act_batch": "Predicción por lotes (No reg.)...",
        "term_banking_act_cc": "Campeón-Retador...",
        "term_research_act_cc": "Comparación de modelos...",
        "term_custom_act_cc": "Comparación de modelos (No reg.)...",
        "term_banking_act_audit_trail": "Ver bitácora de auditoría (Overrides)...",
        "term_research_act_audit_trail": "Historial de ediciones manuales...",
        "term_custom_act_audit_trail": "Bitácora de ediciones (No reg.)...",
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
        "menu_view_explorer": "Explorador del Proyecto",
        "menu_view_treemap": "Mapa del Árbol",
        "menu_view_dataviewer": "Visor de Datos",
        "menu_file_export_sql": "Exportar SQL...",
        "menu_file_export_python": "Exportar Python...",
        "menu_file_export_markdown": "Exportar Markdown...",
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
        "rules_btn_export": "Exportar…",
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
        "summary_field_cv_k": "Folds de validación cruzada:",
        "summary_field_n_train": "Filas de entrenamiento:",
        "summary_field_n_test": "Filas de prueba:",
        "summary_field_n_oot": "Filas OOT:",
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
        "summary_btn_export": "Exportar…",
        "summary_export_title": "Exportar resumen",
        "summary_export_saved": "Resumen guardado en:\n{path}",
        "summary_export_error": "No se pudo guardar el archivo:\n{error}",
        # --- Phase 3.12.f: Node-filtered DataViewer ---
        "data_viewer_partition_label": "Partición:",
        "data_viewer_partition_train": "Entrenamiento",
        "data_viewer_partition_oos": "Prueba (OOS)",
        "data_viewer_partition_oot": "OOT",
        "data_viewer_partition_all": "Todas las filas",
        "data_viewer_node_hint": "Filas del nodo {node_id}",
        "data_viewer_node_empty": (
            "No hay casos para el nodo y la partición seleccionados."
        ),
        # --- Phase 3.12.g: Gains curves ---
        "gains_chart_title_cumulative": "Ganancias acumuladas",
        "gains_chart_title_response": "Tasa de respuesta",
        "gains_chart_title_lift": "Elevación",
        "gains_chart_axis_percentile": "Percentil",
        "gains_chart_empty": "No hay tabla de ganancias que dibujar.",
        # --- Phase 8.0 (Ola 2A): Shell v2 menus, banners, locks, and badges ---
        "menu_file_new_project": "Nuevo proyecto",
        "menu_file_open_project": "Abrir proyecto...",
        "menu_file_save_project": "Guardar proyecto",
        "menu_file_save_project_as": "Guardar proyecto como...",
        "menu_file_new_tree": "Nuevo árbol...",
        "menu_file_export": "Exportar",
        "menu_file_revert_project": "Revertir a lo guardado",
        "menu_edit_redo": "Rehacer",
        "menu_edit_copy": "Copiar",
        "menu_edit_copy_tree_image": "Copiar imagen del árbol",
        "menu_edit_find_node": "Buscar nodo",
        "menu_edit_select_terminal": "Seleccionar nodos terminales",
        "menu_edit_select_terminal_all": "Todos los nodos terminales",
        "menu_edit_select_terminal_rule": "Por regla / Top-N...",
        "menu_edit_clear_selection": "Limpiar selección",
        "menu_view_sample": "Muestra",
        "menu_view_sample_train": "Entrenamiento",
        "menu_view_sample_test": "Prueba",
        "menu_view_sample_oot": "OOT",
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
        "menu_view_format_active": "Formato de vista activa...",
        "menu_tree_define_variable": "Definir variable...",
        "menu_tree_advanced_options": "Opciones avanzadas...",
        "menu_window_split_side_by_side": "Dividir lado a lado",
        "menu_window_close_active": "Cerrar árbol activo",
        "menu_window_close_others": "Cerrar otros árboles",
        "menu_window_next_tree": "Árbol siguiente",
        "menu_window_prev_tree": "Árbol anterior",
        "menu_help_shortcuts": "Referencia de atajos de teclado",
        "menu_help_governance_guide": "Guía de modos de gobernanza",
        "tab_gains_risks": "Ganancias y Riesgos",
        "tab_data_viewer": "Visor de Datos",
        "banner_custom_title": "Modo CUSTOM (No regulatorio)",
        "banner_custom_body": (
            "Modo CUSTOM — No regulatorio: invariantes prudenciales relajadas "
            "({invariants}). No apto para reporte BCBS / IFRS 9."
        ),
        "banner_custom_details": "Ver detalles",
        "sample_lock_testing": "Prueba (Solo lectura)",
        "sample_lock_oot": "OOT (Solo lectura)",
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
            "Editar la especificación de un árbol entrenado reiniciará el "
            "modelo activo. ¿Continuar?"
        ),
        "dlg_close_others_body": "¿Cerrar los otros {n} árboles del proyecto?",
        "file_filter_tgproj": "Proyecto TreeGov (*.tgproj)",
        "menu_export_model": "Modelo (XML/JSON)...",
        "menu_export_tree_html": "Árbol (HTML5)...",
        "menu_export_gains": "Tabla de ganancias (CSV/TSV)...",
        "menu_export_chart": "Gráfico de ganancias (PNG/SVG)...",
        "menu_export_risk": "Tabla de riesgos...",
        "menu_export_rules": "Reglas (SQL/Python/Decisión)...",
        "menu_export_summary": "Resumen (Markdown/HTML)...",
        "menu_cycle_focus": "Alternar foco",
        "split_empty_hint": "Añada un segundo árbol para comparar lado a lado.",
        "split_summary_fmt": (
            "Motor: {engine}\nEstado: {state}\n"
            "Nodos: {nodes} | Hojas: {leaves}\nHuella: {fp}"
        ),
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
