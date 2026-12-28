"""Pure-Python immutable UI Data Transfer Objects for TreeGov v2 (Layer L1).

Contract module (DEC-36, DEC-43):
- Zero PySide6 / Qt imports.
- Zero treegov.core imports.
- Zero numpy / pandas / scipy imports.
- Every DTO is ``@dataclass(frozen=True, slots=True)`` using native Python types.
"""

from __future__ import annotations

import datetime
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "BASEL_PD_FLOOR_MIN",
    "ActionContext",
    "AutoPruneSummaryDTO",
    "BatchScoreSummaryDTO",
    "ChampionChallengerDTO",
    "DataPageDTO",
    "DialogBannerDTO",
    "ECLSummaryDTO",
    "EngineDescriptorDTO",
    "EngineParameterSpecDTO",
    "GainsRisksSnapshotDTO",
    "GovernanceModeLiteral",
    "GovernanceStamp",
    "InterventionResultDTO",
    "ModelScopeLiteral",
    "NodeCandidateDTO",
    "NodeCandidatesSnapshotDTO",
    "NodeEditCapabilitiesDTO",
    "NodeViewDTO",
    "OOTReportDTO",
    "OverrideRowDTO",
    "ProjectManifestDTO",
    "ProjectTreeSummaryDTO",
    "RulesViewDTO",
    "SampleLiteral",
    "SplitPreviewDTO",
    "SummaryDTO",
    "SurrogateCandidateDTO",
    "TaskProgressDTO",
    "TreeViewSnapshot",
    "UnivariateBinRowDTO",
    "UnivariateRowDTO",
    "ValidationSchemeLiteral",
    "VariableProfileDTO",
]

BASEL_PD_FLOOR_MIN: float = 0.0005

GovernanceModeLiteral = Literal["BANKING", "RESEARCH", "CUSTOM"]
ModelScopeLiteral = Literal["MULTIVARIATE", "UNIVARIATE"]
FlowStateLiteral = Literal["EMPTY", "LOADED", "TRAINED", "OOT_READY"]
SampleLiteral = Literal["Training", "Testing", "OOT"]
SelectionStateLiteral = Literal[
    "NONE", "SINGLE_INTERNAL", "SINGLE_LEAF", "MULTI_DISJOINT", "TABLE_CELLS"
]
TargetTypeLiteral = Literal["binary", "multiclass", "continuous", "unknown"]
TreeTargetTypeLiteral = Literal["binary", "multiclass", "continuous"]
GainsByLiteral = Literal["leaf", "percentile"]
RulesFormatLiteral = Literal[
    "sql", "sql_select", "sql_assign", "python", "decision", "markdown"
]
UnseenPolicyLiteral = Literal["exclude", "majority", "error"]
ValidationSchemeLiteral = Literal["holdout", "cv", "none"]
VariableRoleLiteral = Literal["target", "predictor", "weight", "population", "ignored"]
InferredTypeLiteral = Literal["CONTINUOUS", "ORDINAL", "NOMINAL"]
MeasurementLevelLiteral = Literal["CONTINUOUS", "ORDINAL", "NOMINAL", "IGNORE"]
MonotonicityFlagLiteral = Literal[
    "MONOTONIC_INC",
    "MONOTONIC_DEC",
    "FLAT",
    "NON_MONOTONIC",
    "SINGLE_LEAF",
    "NOT_APPLICABLE",
]
EvalBasisLiteral = Literal["oos", "cv_kfold", "in_sample"]
UnivariateStatusLiteral = Literal["ok", "no_split", "error"]
BannerSeverityLiteral = Literal[
    "info", "warning", "error", "banking", "research", "custom"
]
EngineParamTypeLiteral = Literal["int", "float", "bool", "enum"]
EngineFamilyLiteral = Literal[
    "chi_square", "impurity", "unbiased_statistical", "specialized"
]

_VALID_GOVERNANCE_MODES: frozenset[str] = frozenset(
    {"BANKING", "RESEARCH", "CUSTOM"}
)
_VALID_MODEL_SCOPES: frozenset[str] = frozenset({"MULTIVARIATE", "UNIVARIATE"})


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format ending with 'Z'."""
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def _derive_mode_and_invariants(
    apply_jeffreys: bool | None,
    pd_floor: float | None,
) -> tuple[GovernanceModeLiteral, tuple[str, ...]]:
    """Derive canonical tri-state mode and relaxed invariants without treegov.core."""
    if apply_jeffreys is None:
        return "CUSTOM", ("unverified_train_params",)
    if (
        apply_jeffreys is True
        and pd_floor is not None
        and not isinstance(pd_floor, bool)
        and math.isfinite(float(pd_floor))
        and float(pd_floor) >= BASEL_PD_FLOOR_MIN
    ):
        return "BANKING", ()
    if apply_jeffreys is False and pd_floor is None:
        return "RESEARCH", ("jeffreys_disabled", "pd_floor_disabled")

    relaxed: list[str] = []
    if not apply_jeffreys:
        relaxed.append("jeffreys_disabled")
    if pd_floor is None:
        relaxed.append("pd_floor_disabled")
    elif not isinstance(pd_floor, bool) and math.isfinite(float(pd_floor)):
        fval = float(pd_floor)
        if fval < BASEL_PD_FLOOR_MIN:
            relaxed.append(f"pd_floor_below_basel_min:{fval:g}")
    else:
        relaxed.append("invalid_pd_floor")
    return "CUSTOM", tuple(relaxed)


# ---------------------------------------------------------------------------
# A. Core Workbench and Governance DTOs (12)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class GovernanceStamp:
    """Immutable tri-state MRM governance stamp propagated across UI and exports."""

    governance_mode: GovernanceModeLiteral
    params_fingerprint: str
    apply_jeffreys: bool
    pd_floor: float | None
    manual_overrides_count: int
    relaxed_invariants: tuple[str, ...]
    utc_timestamp: str
    model_scope: ModelScopeLiteral = "MULTIVARIATE"
    univariate_predictor: str | None = None

    @property
    def canonical_label(self) -> str:
        """Human-readable tri-state governance status label."""
        if self.governance_mode == "BANKING":
            return "BANKING — MRM Validated"
        if self.governance_mode == "RESEARCH":
            return "RESEARCH — Exploratory (Non-prudential)"
        details = ", ".join(self.relaxed_invariants) or "custom_parameters"
        return f"CUSTOM — Non-regulatory ({details})"

    @classmethod
    def from_summary_fields(
        cls,
        *,
        governance_mode: str | None = None,
        params_fingerprint: str = "",
        apply_jeffreys: bool | None = None,
        pd_floor: float | None = None,
        manual_overrides_count: int = 0,
        utc_timestamp: str | None = None,
        model_scope: str | None = None,
        univariate_predictor: str | None = None,
    ) -> GovernanceStamp:
        """Build a deterministic GovernanceStamp from plain summary fields."""
        if pd_floor is not None and (
            isinstance(pd_floor, bool)
            or not isinstance(pd_floor, (int, float))
            or not math.isfinite(float(pd_floor))
        ):
            raise ValueError(
                f"[view_models] pd_floor must be a finite float or None: {pd_floor!r}"
            )
        norm_floor: float | None = None if pd_floor is None else float(pd_floor)
        if apply_jeffreys is not None and not isinstance(apply_jeffreys, bool):
            raise ValueError(
                "[view_models] apply_jeffreys must be a bool or None: "
                f"{apply_jeffreys!r}"
            )
        if (
            isinstance(manual_overrides_count, bool)
            or not isinstance(manual_overrides_count, int)
            or manual_overrides_count < 0
        ):
            raise ValueError(
                "[view_models] manual_overrides_count must be an int >= 0: "
                f"{manual_overrides_count!r}"
            )

        derived_mode, relaxed = _derive_mode_and_invariants(
            apply_jeffreys, norm_floor
        )
        if governance_mode is not None:
            norm_mode = str(governance_mode).strip().upper()
            if norm_mode not in _VALID_GOVERNANCE_MODES:
                raise ValueError(
                    "[view_models] invalid governance_mode: "
                    f"{governance_mode!r} (valid: BANKING, RESEARCH, CUSTOM)"
                )
            if apply_jeffreys is not None and norm_mode != derived_mode:
                raise ValueError(
                    f"[view_models] governance_mode={norm_mode!r} conflicts "
                    f"with apply_jeffreys={apply_jeffreys!r}, "
                    f"pd_floor={norm_floor!r} (derived: {derived_mode!r})"
                )
            final_mode: GovernanceModeLiteral = norm_mode  # type: ignore[assignment]
            if final_mode == "BANKING":
                relaxed = ()
            elif final_mode == "RESEARCH":
                relaxed = ("jeffreys_disabled", "pd_floor_disabled")
        else:
            final_mode = derived_mode

        if model_scope is None:
            final_scope: ModelScopeLiteral = "MULTIVARIATE"
        else:
            norm_scope = str(model_scope).strip().upper()
            if norm_scope not in _VALID_MODEL_SCOPES:
                raise ValueError(
                    "[view_models] invalid model_scope: "
                    f"{model_scope!r} (valid: MULTIVARIATE, UNIVARIATE)"
                )
            final_scope = norm_scope  # type: ignore[assignment]

        final_predictor: str | None = None
        if final_scope == "UNIVARIATE" and univariate_predictor is not None:
            cleaned_pred = str(univariate_predictor).strip()
            final_predictor = cleaned_pred if cleaned_pred else None

        ts = utc_timestamp if utc_timestamp is not None else _utc_now_iso()
        return cls(
            governance_mode=final_mode,
            params_fingerprint=str(params_fingerprint),
            apply_jeffreys=bool(apply_jeffreys) if apply_jeffreys is not None else False,
            pd_floor=norm_floor,
            manual_overrides_count=manual_overrides_count,
            relaxed_invariants=relaxed,
            utc_timestamp=str(ts),
            model_scope=final_scope,
            univariate_predictor=final_predictor,
        )


@dataclass(frozen=True, slots=True)
class ActionContext:
    """Declarative snapshot consumed by ActionRegistry.refresh(ctx) (REM-15)."""

    flow_state: FlowStateLiteral
    active_sample: SampleLiteral
    governance_mode: GovernanceModeLiteral
    selection_state: SelectionStateLiteral
    busy: bool
    has_oos: bool
    has_cv: bool
    has_oot: bool
    is_dirty: bool
    has_saved_path: bool
    can_undo: bool
    can_redo: bool
    manual_overrides_count: int
    target_type: TargetTypeLiteral
    validation_scheme: ValidationSchemeLiteral = "holdout"
    supports_pruning: bool = False
    univariate_tree_count: int = 0


@dataclass(frozen=True, slots=True)
class ProjectTreeSummaryDTO:
    """Lightweight summary row for ProjectExplorerWidget and workspace tabs."""

    tree_id: str
    name: str
    engine: str
    flow_state: FlowStateLiteral
    governance_mode: GovernanceModeLiteral
    n_nodes: int
    n_leaves: int
    max_depth: int
    params_fingerprint: str
    is_dirty: bool
    is_stale_eval: bool
    manual_overrides_count: int
    validation_scheme: ValidationSchemeLiteral = "holdout"
    engine_detail: str = ""


@dataclass(frozen=True, slots=True)
class VariableProfileDTO:
    """Immutable column profile DTO for multi-variable DefineVariableDialog (DEC-52)."""

    name: str
    role: VariableRoleLiteral
    inferred_type: InferredTypeLiteral
    current_level: MeasurementLevelLiteral
    n_total: int
    n_valid: int
    n_missing: int
    n_unique: int
    is_integer: bool
    min_val: int | float | str | None
    max_val: int | float | str | None
    valid_values: tuple[tuple[str, int], ...] = ()
    values_truncated: bool = False
    custom_intervals: tuple[float, ...] | None = None


@dataclass(frozen=True, slots=True)
class UnivariateRowDTO:
    """Immutable per-predictor univariate tree diagnostic DTO (DEC-56)."""

    predictor: str
    predictor_type: InferredTypeLiteral
    gini: float
    ks: float
    auc: float | None
    gini_std: float | None
    ks_std: float | None
    n_leaves: int
    max_depth_actual: int
    cut_points: tuple[tuple[str, float], ...]
    split_summary: str
    monotonicity_flag: MonotonicityFlagLiteral
    eval_basis: EvalBasisLiteral
    is_unvalidated: bool
    validation_warning: str | None
    governance_mode: GovernanceModeLiteral
    params_fingerprint: str
    status: UnivariateStatusLiteral
    error_detail: str | None = None


@dataclass(frozen=True, slots=True)
class UnivariateBinRowDTO:
    """Immutable terminal-leaf bin row for univariate screening inspector (DEC-59)."""

    predictor: str
    predictor_type: InferredTypeLiteral
    node_id: int
    split_rule: str
    n: int
    pct_pop: float
    n_events: int
    pd: float
    logit_pd: float | None
    gini: float
    ks: float
    auc: float | None
    monotonicity_flag: MonotonicityFlagLiteral


@dataclass(frozen=True, slots=True)
class NodeViewDTO:
    """Pure visual representation of a single decision tree node."""

    node_id: int
    parent_id: int | None
    depth: int
    child_ids: tuple[int, ...]
    is_leaf: bool
    n: int
    pct_total: float
    n_events: tuple[int, ...]
    w_events: tuple[float, ...]
    event_rates: tuple[float, ...]
    class_labels: tuple[str, ...]
    target_class_index: int
    predicted_class: str
    gini_impurity: float
    split_feature: str | None
    split_stat_label: str | None
    edge_label_from_parent: str | None
    leaf_reason: str | None
    sample_n: int | None
    sample_event_rate: float | None
    is_pruned_override: bool
    sample_class_counts: tuple[int, ...] = ()
    sample_class_rates: tuple[float, ...] = ()
    sample_pct_pop: float | None = None


@dataclass(frozen=True, slots=True)
class TreeViewSnapshot:
    """Complete immutable tree snapshot for TreeCanvas and TreeMap."""

    tree_id: str
    tree_name: str
    active_sample: SampleLiteral
    sample_locked: bool
    root_id: int
    nodes: tuple[NodeViewDTO, ...]
    target_name: str
    target_type: TreeTargetTypeLiteral
    class_labels: tuple[str, ...]
    target_class_index: int
    method: str
    stamp: GovernanceStamp
    sample_projection_available: bool


@dataclass(frozen=True, slots=True)
class DataPageDTO:
    """Paginated raw data slice for virtualized DataViewer (DEC-24 / REM-12)."""

    tree_id: str
    active_sample: SampleLiteral
    node_ids: tuple[int, ...]
    columns: tuple[str, ...]
    column_roles: tuple[tuple[str, str], ...]
    rows: tuple[tuple[object, ...], ...]
    offset: int
    limit: int
    total_rows: int
    precision_hints: tuple[tuple[str, int], ...]
    stamp: GovernanceStamp


@dataclass(frozen=True, slots=True)
class GainsRisksSnapshotDTO:
    """Unified Gains, Charts, Risks, and OOS/OOT stability DTO (DEC-25)."""

    tree_id: str
    active_sample: SampleLiteral
    gains_by: GainsByLiteral
    gains_columns: tuple[str, ...]
    gains_rows: tuple[tuple[object, ...], ...]
    roc_points: tuple[tuple[float, float], ...]
    gains_curve: tuple[tuple[float, float], ...]
    lift_curve: tuple[tuple[float, float], ...]
    confusion_labels: tuple[str, ...]
    confusion_matrix: tuple[tuple[float, ...], ...]
    risk_estimate: float | None
    risk_se: float | None
    oos_metrics: tuple[tuple[str, float | None], ...]
    cv_folds_summary: tuple[tuple[str, float | None], ...]
    oot_stability: tuple[tuple[str, object], ...]
    stale_eval: bool
    stamp: GovernanceStamp
    hold_training_order: bool = False
    training_label_order: tuple[str, ...] = ()
    validation_scheme: ValidationSchemeLiteral = "holdout"


@dataclass(frozen=True, slots=True)
class SummaryDTO:
    """Tri-state model summary DTO for SummaryPanel and exports (DEC-26)."""

    tree_id: str
    tree_name: str
    dataset_info: tuple[tuple[str, str], ...]
    model_params: tuple[tuple[str, str], ...]
    validation_info: tuple[tuple[str, str], ...]
    governance_audit: tuple[tuple[str, str], ...]
    prudential_disclaimer: str | None
    stamp: GovernanceStamp
    validation_scheme: ValidationSchemeLiteral = "holdout"


@dataclass(frozen=True, slots=True)
class RulesViewDTO:
    """Formatted rules DTO for RulesPanel and RulesExportPackager (BR-03)."""

    tree_id: str
    tree_name: str
    format: RulesFormatLiteral
    unseen_policy: UnseenPolicyLiteral
    selected_node_ids: tuple[int, ...]
    raw_code: str
    include_audit_block: bool
    audit_block_locked: bool
    stamp: GovernanceStamp
    include_surrogates: bool = False
    has_surrogates: bool = False
    use_labels: bool = True
    table_name: str = "scoring_table"


@dataclass(frozen=True, slots=True)
class OverrideRowDTO:
    """Structured 6-column manual override record for ManualOverrideDialog."""

    index: int
    utc_timestamp: str
    node_id: int
    action: str
    category: str
    justification: str
    raw_params: str
    fp_before: str
    fp_after: str


@dataclass(frozen=True, slots=True)
class TaskProgressDTO:
    """Non-blocking background task progress payload (REM-11)."""

    task_id: str
    operation_key: str
    phase_label: str
    percent: int | None
    cancellable: bool
    started_utc: str


@dataclass(frozen=True, slots=True)
class DialogBannerDTO:
    """Governance or operational notice banner for dialogs and workspace header."""

    severity: BannerSeverityLiteral
    title: str
    message: str
    relaxed_invariants: tuple[str, ...]
    dismissible: bool


# ---------------------------------------------------------------------------
# B. Specialized MRM Dialog and Project Persistence DTOs (6)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ECLSummaryDTO:
    """IFRS 9 Expected Credit Loss summary DTO (BANKING-only, DEC-34)."""

    n_accounts: int
    total_ead: float
    total_ecl: float
    stage_counts: tuple[int, int, int]
    stage_ecl: tuple[float, float, float]
    pd_column: str
    eir_used: float | None
    stale_warning: bool
    stamp: GovernanceStamp


@dataclass(frozen=True, slots=True)
class BatchScoreSummaryDTO:
    """Chunked batch scoring summary DTO (DEC-34)."""

    input_path: str
    output_path: str
    n_scored: int
    n_unseen: int
    coverage_pct: float
    unseen_policy: str
    include_rules: bool
    stamp: GovernanceStamp


@dataclass(frozen=True, slots=True)
class ChampionChallengerDTO:
    """Champion vs. Challenger comparison DTO with governance homogeneity check."""

    champion_fingerprint: str
    challenger_fingerprint: str
    champion_mode: GovernanceModeLiteral
    challenger_mode: GovernanceModeLiteral
    mixed_governance_warning: bool
    n_total: int
    n_common_routed: int
    champion_coverage: float
    challenger_coverage: float
    metrics: tuple[tuple[str, float | None, float | None, float | None], ...]
    stamp: GovernanceStamp


@dataclass(frozen=True, slots=True)
class OOTReportDTO:
    """Out-of-Time validation and PSI/CSI stability report DTO."""

    n_oot: int
    temporal_verified: bool
    psi: float | None
    psi_status: str
    gini_drop: float | None
    gini_status: str
    csi_rows: tuple[tuple[str, float | None, str], ...]
    metrics: tuple[tuple[str, float | None], ...]
    stamp: GovernanceStamp


@dataclass(frozen=True, slots=True)
class InterventionResultDTO:
    """Audited manual node intervention result DTO."""

    tree_id: str
    node_id: int
    action: str
    fp_before: str
    fp_after: str
    override_row: OverrideRowDTO
    invalidated_oos_oot: bool
    stamp: GovernanceStamp


@dataclass(frozen=True, slots=True)
class ProjectManifestDTO:
    """Immutable in-memory mirror of a reproducible ``.tgproj`` manifest (EXT-11)."""

    schema_version: str
    dataset_ref: str
    dataset_sha256: str | None
    trees: tuple[tuple[str, Mapping[str, object]], ...]
    utc_timestamp: str


# ---------------------------------------------------------------------------
# C. Declarative Engine Registry & Auto-Prune DTOs (Phase 9.3, DEC-66/69/71)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EngineParameterSpecDTO:
    """Immutable declarative hyperparameter specification for one white-box engine."""

    name: str
    param_type: EngineParamTypeLiteral
    default: int | float | bool | str
    min_value: int | float | None = None
    max_value: int | float | None = None
    strict_min: bool = False
    strict_max: bool = False
    choices: tuple[str, ...] = ()
    step: float | None = None
    decimals: int | None = None
    ui_group: str = "engine"
    affects_fingerprint: bool = True
    description: str = ""
    citation: str = ""


@dataclass(frozen=True, slots=True)
class EngineDescriptorDTO:
    """Immutable declarative capability and parameter contract for one engine."""

    engine_id: str
    display_name: str
    family: EngineFamilyLiteral
    supports_pruning: bool = False
    supports_surrogates: bool = False
    supports_costs: bool = True
    supports_cost_sensitive_growth: bool = False
    supports_priors: bool = False
    supports_intervals: bool = False
    supports_interactive_split: bool = True
    supports_multiclass: bool = True
    supports_sample_weights: bool = True
    supported_target_types: tuple[str, ...] = ("BINARY", "CATEGORICAL")
    supported_predictor_types: tuple[str, ...] = (
        "CONTINUOUS",
        "ORDINAL",
        "NOMINAL",
    )
    advanced_tabs: tuple[str, ...] = ("stopping", "costs")
    parameters: tuple[EngineParameterSpecDTO, ...] = ()
    citations: tuple[str, ...] = ()
    icon_name: str = "engine-crt"


@dataclass(frozen=True, slots=True)
class AutoPruneSummaryDTO:
    """Immutable automated m-SE cost-complexity pruning summary DTO (DEC-69)."""

    selected_alpha: float
    selected_n_leaves: int
    selected_risk: float
    min_risk_alpha: float
    min_risk: float
    min_risk_se: float
    se_multiplier: float
    threshold_risk: float
    eval_basis: str
    steps: tuple[tuple[float, int, float, float, float, bool], ...] = ()
    tree_id: str = ""
    stamp: GovernanceStamp | None = None


# ---------------------------------------------------------------------------
# D. Interactive Tree Editing DTOs (Phase 9.4, DEC-77)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NodeCandidateDTO:
    """Immutable candidate predictor evaluation DTO for SelectPredictorDialog."""

    rank: int | None
    predictor: str
    predictor_type: str
    eligible: bool
    skip_reason: str | None
    is_current: bool
    statistic_name: str | None
    statistic: float | None
    p_value_adjusted: float | None
    impurity_gain: float | None
    n_branches: int | None
    child_ns: tuple[int, ...]
    split_preview: str
    observed_kind: str
    observed_min: float | None
    observed_max: float | None
    observed_deciles: tuple[float, ...]
    observed_categories: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class SurrogateCandidateDTO:
    """Immutable surrogate split candidate DTO for SelectSurrogateDialog."""

    index: int
    rank: int
    predictor: str
    agreement: float
    majority_agreement: float
    lambda_w: float
    n_used: int
    invert: bool
    split_preview: str


@dataclass(frozen=True, slots=True)
class NodeCandidatesSnapshotDTO:
    """Immutable snapshot of candidate predictors and surrogates for a node."""

    tree_id: str
    node_id: int
    engine: str
    ranking_key: str
    adjustment_family: str
    current_predictor: str | None
    node_n: int
    is_leaf: bool
    supports_surrogates: bool
    candidates: tuple[NodeCandidateDTO, ...]
    surrogates: tuple[SurrogateCandidateDTO, ...]


@dataclass(frozen=True, slots=True)
class SplitPreviewDTO:
    """Immutable live preview DTO for analyst-supplied manual splits."""

    valid: bool
    violations: tuple[str, ...]
    child_ns: tuple[int, ...]
    child_weights: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class NodeEditCapabilitiesDTO:
    """Immutable per-node interactive editing eligibility flags and reasons."""

    node_id: int
    can_grow_one_level: bool
    can_grow_branch: bool
    can_remove_branch: bool
    can_select_predictor: bool
    can_select_surrogate: bool
    can_define_split: bool
    can_move_left: bool
    can_move_right: bool
    disabled_reasons: tuple[tuple[str, str], ...]
