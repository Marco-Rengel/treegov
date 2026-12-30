"""MCP tool registry for TreeGov (Phase 5.0).

Tools are represented as plain frozen dataclasses. No MCP SDK is
imported here: the registry is testable headless, and the server
(Phase 5.0.b) only assembles the protocol around it.

Invariant I-4: every tool maps 1:1 to a public method (or property)
of treegov.core.session_state.Session.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from treegov.core.session_state import FlowState


@dataclass(frozen=True)
class ToolDescriptor:
    """A single tool exposed over MCP."""

    name: str
    description: str
    method_name: str
    min_state: FlowState


TOOLS: tuple[ToolDescriptor, ...] = (
    # --- Group A: State and dataset reading ---
    ToolDescriptor(
        name="get_session_state",
        description="Current FlowState and a summary of the session.",
        method_name="state",
        min_state=FlowState.EMPTY,
    ),
    ToolDescriptor(
        name="reset_session",
        description="Reset session completely to EMPTY, clearing the dataset and all caches.",
        method_name="reset_session",
        min_state=FlowState.EMPTY,
    ),
    ToolDescriptor(
        name="load_dataset",
        description="Load a local Group 1 tabular dataset (.csv, .csv.gz, .tsv, .txt, .xlsx, .parquet, .feather).",
        method_name="load_dataset",
        min_state=FlowState.EMPTY,
    ),
    ToolDescriptor(
        name="describe_dataset",
        description="Profile columns and inferred types.",
        method_name="describe_dataset",
        min_state=FlowState.DATA_LOADED,
    ),
    ToolDescriptor(
        name="describe_all_variables",
        description="Return read-only profiling metadata for every column in the loaded dataset.",
        method_name="describe_all_variables",
        min_state=FlowState.DATA_LOADED,
    ),
    ToolDescriptor(
        name="get_data_preview",
        description="Raw JSON-native preview of the CSV.",
        method_name="get_data_preview",
        min_state=FlowState.DATA_LOADED,
    ),
    ToolDescriptor(
        name="describe_target",
        description="Distribution of a candidate target column.",
        method_name="describe_target",
        min_state=FlowState.DATA_LOADED,
    ),
    ToolDescriptor(
        name="describe_weight_column",
        description="Validate a sample-weight column.",
        method_name="describe_weight_column",
        min_state=FlowState.DATA_LOADED,
    ),
    ToolDescriptor(
        name="describe_population_column",
        description="Validate a population-filter column.",
        method_name="describe_population_column",
        min_state=FlowState.DATA_LOADED,
    ),

    # --- Group B: Specification and partitioning ---
    ToolDescriptor(
        name="fix_spec",
        description="Fix target, class labels, predictors, weight_col, population_col.",
        method_name="fix_spec",
        min_state=FlowState.DATA_LOADED,
    ),
    ToolDescriptor(
        name="partition",
        description="Stratified holdout, K-fold CV, or full-dataset (none) partition.",
        method_name="partition",
        min_state=FlowState.SPEC_FIXED,
    ),
    ToolDescriptor(
        name="reset_to_data_loaded",
        description="Reset session to DATA_LOADED, keeping the CSV cached.",
        method_name="reset_to_data_loaded",
        min_state=FlowState.DATA_LOADED,
    ),

    # --- Group C: Training and evaluation ---
    ToolDescriptor(
        name="train",
        description="Train the tree using a named engine.",
        method_name="train",
        min_state=FlowState.PARTITIONED,
    ),
    ToolDescriptor(
        name="evaluate_oos",
        description="Compute OOS metrics.",
        method_name="evaluate_oos",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="get_oos_oot_report",
        description="Flat DTO of the OOS/OOT report.",
        method_name="get_oos_oot_report",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="get_gains_table",
        description="Gains table by leaf or bucket.",
        method_name="get_gains_table",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="get_classification_matrix",
        description="Classification matrix.",
        method_name="get_classification_matrix",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="get_univariate_trees",
        description="Fit governed univariate trees across holdout, CV, or in-sample schemes.",
        method_name="get_univariate_trees",
        min_state=FlowState.TRAINED,
    ),

    # --- Group D: Interaction and pruning ---
    ToolDescriptor(
        name="get_prune_sequence",
        description="Cost-complexity pruning sequence.",
        method_name="get_prune_sequence",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="prune",
        description="Apply pruning at a given alpha.",
        method_name="prune",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="intervene_node",
        description="Manual intervention on a node (prune_branch, revert_override, redo_override).",
        method_name="intervene_node",
        min_state=FlowState.TRAINED,
    ),

    # --- Group E: Out-of-Time (OOT) validation ---
    ToolDescriptor(
        name="load_oot",
        description="Load an out-of-time cohort (.csv, .csv.gz, .tsv, .txt, .xlsx, .parquet, .feather).",
        method_name="load_oot",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="evaluate_oot",
        description="Evaluate OOT metrics and stability.",
        method_name="evaluate_oot",
        min_state=FlowState.OOT_LOADED,
    ),

    # --- Group F: Exporters ---
    ToolDescriptor(
        name="export_sql",
        description="Export as ANSI SQL.",
        method_name="export_to_sql",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="export_python",
        description="Export as Python module.",
        method_name="export_to_python",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="export_markdown",
        description="Export as Markdown.",
        method_name="export_to_markdown",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="export_model_json",
        description="Export the active trained model structure and governance metadata as JSON.",
        method_name="export_model_json",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="export_model_xml",
        description="Export the active trained model structure and governance metadata as XML.",
        method_name="export_model_xml",
        min_state=FlowState.TRAINED,
    ),

    # --- Group G: Batch scoring and Champion-Challenger (Phase 6) ---
    ToolDescriptor(
        name="score_batch",
        description="Score a Group 1 tabular file in chunks using the trained model, writing .csv or .parquet.",
        method_name="score_batch",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="compare_champion_challenger",
        description="Compare champion and challenger models on a Group 1 evaluation tabular file (deltas = challenger - champion).",
        method_name="compare_champion_challenger",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="calculate_ecl",
        description="Calculate Expected Credit Loss (ECL) per IFRS 9 on a Group 1 tabular file (BANKING mode only).",
        method_name="calculate_ecl",
        min_state=FlowState.TRAINED,
    ),
    # --- Tier A Read-Only Parity Tools (EXT-10 / MAY-05) ---
    ToolDescriptor(
        name="get_rules",
        description="Return formatted decision rules for the active model or a subtree.",
        method_name="get_rules",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="get_summary",
        description="Return the plain-Python model summary DTO for the active session.",
        method_name="get_summary",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="get_node_cases",
        description="Return paginated raw CSV rows routed to one node or disjoint nodes.",
        method_name="get_node_cases",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="get_cv_report",
        description="Return the cross-validation report DTO if CV evaluation was run.",
        method_name="get_cv_report",
        min_state=FlowState.TRAINED,
    ),
    # --- Phase 9.2 Massive Univariate Feature Export & Screening Studio (DEC-58..59) ---
    ToolDescriptor(
        name="export_univariate_features",
        description="Export Training-fitted univariate tree features (CSV/Parquet) and optional ANSI SQL for Logistic Regression.",
        method_name="export_univariate_features",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="run_univariate_study",
        description="Run an autonomous project-level univariate screening study directly from DATA_LOADED.",
        method_name="run_univariate_study",
        min_state=FlowState.DATA_LOADED,
    ),
    ToolDescriptor(
        name="get_univariate_bins_table",
        description="Return the detailed per-leaf univariate bins table across selected predictors.",
        method_name="get_univariate_bins_table",
        min_state=FlowState.DATA_LOADED,
    ),
    ToolDescriptor(
        name="get_univariate_rules_bundle",
        description="Return a consolidated multi-predictor univariate rules bundle (SQL, Python, Decision, or Markdown).",
        method_name="get_univariate_rules_bundle",
        min_state=FlowState.DATA_LOADED,
    ),
    # --- Phase 9.3 Engine Registry & Automated 1-SE Pruning (DEC-66, DEC-69, DEC-71) ---
    ToolDescriptor(
        name="list_engines",
        description="Return JSON-safe descriptors and capabilities for all registered white-box engines.",
        method_name="list_engines",
        min_state=FlowState.EMPTY,
    ),
    ToolDescriptor(
        name="grow_and_prune",
        description="Grow a maximal tree and automatically select the optimal subtree via Breiman m-SE pruning.",
        method_name="grow_and_prune",
        min_state=FlowState.PARTITIONED,
    ),
    # --- Phase 9.4 Interactive Tree Growth & Node-Level Editing (DEC-76) ---
    ToolDescriptor(
        name="list_node_candidates",
        description="Return ranked candidate predictor splits, observed summaries, and surrogates for a node.",
        method_name="list_node_candidates",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="grow_node",
        description="Grow or remove tree levels or branches (grow_one_level, grow_branch, remove_branch, remove_one_level).",
        method_name="grow_node",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="edit_node_split",
        description="Edit a node split via select_predictor, select_surrogate, or manual define_split.",
        method_name="edit_node_split",
        min_state=FlowState.TRAINED,
    ),
    ToolDescriptor(
        name="reorder_node_children",
        description="Swap a categorical or binned child node with its left or right sibling (routing-invariant).",
        method_name="move_node_sibling",
        min_state=FlowState.TRAINED,
    ),
)


def validate_registry_sync(registered_names: Iterable[str]) -> None:
    """Verify exact 1:1 parity between TOOLS and registered server tool names."""
    expected = {tool.name for tool in TOOLS}
    actual = set(registered_names)
    if expected != actual:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ValueError(
            f"[mcp] tool registry mismatch: missing={missing!r} extra={extra!r}"
        )
