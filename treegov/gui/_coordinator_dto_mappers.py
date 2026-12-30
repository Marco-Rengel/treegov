"""Pure-Python DTO mappers for SessionCoordinator (zero Qt, zero treegov.core).

Flat helper module under ``treegov/gui/`` (DEC-43) isolating stateless mapping
of backend dicts and duck-typed tree objects into frozen L1 DTOs from
``treegov.gui.view_models``.
"""

from __future__ import annotations

import ast
import datetime
import math
from collections.abc import Mapping, Sequence

from .view_models import (
    AutoPruneSummaryDTO,
    BatchScoreSummaryDTO,
    ChampionChallengerDTO,
    DataPageDTO,
    ECLSummaryDTO,
    EngineDescriptorDTO,
    EngineFamilyLiteral,
    EngineParameterSpecDTO,
    EngineParamTypeLiteral,
    EvalBasisLiteral,
    GainsRisksSnapshotDTO,
    GovernanceModeLiteral,
    GovernanceStamp,
    InferredTypeLiteral,
    MeasurementLevelLiteral,
    MonotonicityFlagLiteral,
    NodeCandidateDTO,
    NodeCandidatesSnapshotDTO,
    NodeEditCapabilitiesDTO,
    NodeViewDTO,
    OOTReportDTO,
    OverrideRowDTO,
    SampleLiteral,
    SplitPreviewDTO,
    SummaryDTO,
    SurrogateCandidateDTO,
    TreeViewSnapshot,
    UnivariateBinRowDTO,
    UnivariateRowDTO,
    UnivariateStatusLiteral,
    ValidationSchemeLiteral,
    VariableProfileDTO,
    VariableRoleLiteral,
)

__all__ = [
    "build_auto_prune_summary_dto",
    "build_batch_summary_dto",
    "build_cc_dto",
    "build_column_profiles",
    "build_data_page_dto",
    "build_ecl_summary_dto",
    "build_engine_descriptor_dto",
    "build_engine_parameter_spec_dto",
    "build_gains_risks_dto",
    "build_governance_stamp",
    "build_node_candidate_dto",
    "build_node_candidates_snapshot_dto",
    "build_node_edit_capabilities_dto",
    "build_oot_report_dto",
    "build_split_preview_dto",
    "build_summary_dto",
    "build_surrogate_candidate_dto",
    "build_tree_snapshot_dto",
    "build_univariate_bin_row_dto",
    "build_univariate_bin_rows",
    "build_univariate_row_dto",
    "build_univariate_rows",
    "build_variable_profile_dto",
    "build_variable_profiles",
    "compute_quantile_cutpoints",
    "parse_override_row",
    "sanitize_error_message",
    "utc_now",
]


def _to_native_scalar(raw: object) -> int | float | str | None:
    """Convert a scalar (including duck-typed numpy scalars) to a Python native."""
    if raw is None:
        return None
    val = raw.item() if hasattr(raw, "item") and callable(raw.item) else raw
    if val is None:
        return None
    if isinstance(val, bool):
        return bool(val)
    if isinstance(val, int):
        return int(val)
    if isinstance(val, float):
        return float(val) if math.isfinite(val) else None
    return str(val)


def _series_is_integer(series: object, dropna: object) -> bool:
    """Detect integer columns by dtype name or finite integer values via duck-typing."""
    dtype_str = str(getattr(series, "dtype", ""))
    if dtype_str.startswith(("int", "uint", "Int", "UInt")):
        return True
    if not dtype_str.startswith(("float", "Float")):
        return False
    try:
        vals = dropna.tolist() if hasattr(dropna, "tolist") else list(dropna)  # type: ignore[call-overload]
    except TypeError:
        return False
    if not vals:
        return False
    for raw in vals:
        val = _to_native_scalar(raw)
        if isinstance(val, bool):
            return False
        if isinstance(val, int):
            continue
        if isinstance(val, float) and math.isfinite(val) and val.is_integer():
            continue
        return False
    return True


def build_column_profiles(
    df: object, types_map: Mapping[str, str]
) -> dict[str, dict[str, object]]:
    """Inspect each column of a duck-typed DataFrame into plain Python profiles."""
    if df is None:
        return {}
    raw_cols = getattr(df, "columns", None)
    if raw_cols is None:
        return {}

    profiles: dict[str, dict[str, object]] = {}
    for raw_col in raw_cols:
        col = str(raw_col)
        series = df[raw_col]  # type: ignore[index]
        n_total = len(series)
        try:
            n_missing = int(series.isna().sum())
        except (AttributeError, TypeError, ValueError):
            n_missing = 0
        try:
            n_unique = int(series.nunique(dropna=True))
        except (AttributeError, TypeError, ValueError):
            n_unique = 0

        dropna = series.dropna() if hasattr(series, "dropna") else ()
        is_integer = _series_is_integer(series, dropna)
        min_val: int | float | str | None = None
        max_val: int | float | str | None = None
        if len(dropna) > 0:
            try:
                min_val = _to_native_scalar(dropna.min())
                max_val = _to_native_scalar(dropna.max())
            except (AttributeError, TypeError, ValueError):
                min_val, max_val = None, None

        inferred = str(types_map.get(col, "CONTINUOUS")).strip().upper()
        profiles[col] = {
            "name": col,
            "inferred_type": inferred,
            "n_unique": n_unique,
            "n_missing": n_missing,
            "n_total": n_total,
            "is_integer": is_integer,
            "min_val": min_val,
            "max_val": max_val,
        }
    return profiles


def _norm_scheme(raw: object) -> ValidationSchemeLiteral:
    norm = str(raw or "holdout").strip().lower()
    if norm in ("holdout", "cv", "none"):
        return norm  # type: ignore[return-value]
    return "holdout"


def _norm_inferred_type(raw: object) -> InferredTypeLiteral:
    norm = str(raw or "CONTINUOUS").strip().upper()
    if norm in ("CONTINUOUS", "ORDINAL", "NOMINAL"):
        return norm  # type: ignore[return-value]
    return "CONTINUOUS"


def _norm_level(raw: object, fallback: InferredTypeLiteral) -> MeasurementLevelLiteral:
    norm = str(raw or fallback).strip().upper()
    if norm in ("CONTINUOUS", "ORDINAL", "NOMINAL", "IGNORE"):
        return norm  # type: ignore[return-value]
    return fallback


def _norm_role(raw: object) -> VariableRoleLiteral:
    norm = str(raw or "predictor").strip().lower()
    if norm in ("target", "predictor", "weight", "population", "ignored"):
        return norm  # type: ignore[return-value]
    return "predictor"


def build_variable_profile_dto(
    raw: Mapping[str, object],
    *,
    role_override: str | None = None,
    level_override: str | None = None,
    custom_intervals: Sequence[float] | None = None,
) -> VariableProfileDTO:
    """Convert a ``Session.describe_all_variables`` entry into VariableProfileDTO."""
    name = str(raw["name"])
    inferred = _norm_inferred_type(raw.get("inferred_type"))
    role = _norm_role(role_override if role_override is not None else raw.get("role"))
    current_level = _norm_level(
        level_override if level_override is not None else raw.get("current_level"),
        inferred,
    )
    if role == "ignored":
        current_level = "IGNORE"

    n_total = int(raw.get("n_total", 0))  # type: ignore[arg-type]
    n_missing = int(raw.get("n_missing", 0))  # type: ignore[arg-type]
    n_valid = int(raw.get("n_valid", max(0, n_total - n_missing)))  # type: ignore[arg-type]
    n_unique = int(raw.get("n_unique", 0))  # type: ignore[arg-type]
    is_integer = bool(raw.get("is_integer", False))
    min_val = _to_native_scalar(raw.get("min_val"))
    max_val = _to_native_scalar(raw.get("max_val"))

    raw_vals = raw.get("valid_values", ())
    valid_values: list[tuple[str, int]] = []
    if isinstance(raw_vals, (list, tuple)):
        for pair in raw_vals:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                valid_values.append((str(pair[0]), int(pair[1])))

    cuts_tuple: tuple[float, ...] | None = None
    if custom_intervals is not None:
        cleaned_cuts = tuple(
            float(x)
            for x in custom_intervals
            if isinstance(x, (int, float))
            and not isinstance(x, bool)
            and math.isfinite(float(x))
        )
        if cleaned_cuts:
            cuts_tuple = cleaned_cuts

    return VariableProfileDTO(
        name=name,
        role=role,
        inferred_type=inferred,
        current_level=current_level,
        n_total=n_total,
        n_valid=n_valid,
        n_missing=n_missing,
        n_unique=n_unique,
        is_integer=is_integer,
        min_val=min_val,
        max_val=max_val,
        valid_values=tuple(valid_values),
        values_truncated=bool(raw.get("values_truncated", False)),
        custom_intervals=cuts_tuple,
    )


def build_variable_profiles(
    raw_list: Sequence[Mapping[str, object]],
    *,
    config: Mapping[str, object] | None = None,
    promote_target: bool = False,
) -> tuple[VariableProfileDTO, ...]:
    """Map ``Session.describe_all_variables`` rows into frozen VariableProfileDTOs."""
    cfg = config if isinstance(config, Mapping) else {}
    cfg_target = str(cfg["target"]) if cfg.get("target") else None
    cfg_weight = str(cfg["weight_col"]) if cfg.get("weight_col") else None
    cfg_pop = str(cfg["population_col"]) if cfg.get("population_col") else None
    raw_spec = cfg.get("spec")
    spec_map = (
        {str(k): str(v).strip().upper() for k, v in raw_spec.items()}
        if isinstance(raw_spec, Mapping)
        else None
    )
    raw_intervals = cfg.get("intervals")
    intervals_map = (
        {str(k): v for k, v in raw_intervals.items() if isinstance(v, (list, tuple))}
        if isinstance(raw_intervals, Mapping)
        else {}
    )

    dtos: list[VariableProfileDTO] = []
    for entry in raw_list:
        col = str(entry["name"])
        role_ovr: str | None = None
        level_ovr: str | None = None

        raw_role = str(entry.get("role", "predictor")).strip().lower()
        if raw_role in ("target", "weight", "population"):
            role_ovr = raw_role
        elif cfg_target and col == cfg_target:
            role_ovr = "target"
        elif cfg_weight and col == cfg_weight:
            role_ovr = "weight"
        elif cfg_pop and col == cfg_pop:
            role_ovr = "population"
        elif spec_map is not None:
            if col in spec_map:
                role_ovr = "predictor"
                level_ovr = spec_map[col]
            elif raw_role == "ignored":
                role_ovr = "ignored"
                level_ovr = "IGNORE"

        cuts = intervals_map.get(col)
        dtos.append(
            build_variable_profile_dto(
                entry,
                role_override=role_ovr,
                level_override=level_ovr,
                custom_intervals=cuts,  # type: ignore[arg-type]
            )
        )

    if promote_target:
        targets = [d for d in dtos if d.role == "target"]
        others = [d for d in dtos if d.role != "target"]
        dtos = targets + others
    return tuple(dtos)


def compute_quantile_cutpoints(
    df: object, col: str, n_intervals: int
) -> list[float]:
    """Compute strictly increasing interior quantile cutpoints via duck-typing."""
    k = int(n_intervals)
    if k < 2:
        raise ValueError(f"n_intervals must be >= 2, got {n_intervals!r}")
    if df is None:
        return []
    try:
        series = df[col]  # type: ignore[index]
    except (KeyError, TypeError, IndexError):
        return []
    dropna = series.dropna() if hasattr(series, "dropna") else series
    try:
        raw_vals = dropna.tolist() if hasattr(dropna, "tolist") else list(dropna)  # type: ignore[call-overload]
    except TypeError:
        return []

    numeric_vals: list[float] = []
    for raw in raw_vals:
        val = _to_native_scalar(raw)
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        fval = float(val)
        if math.isfinite(fval):
            numeric_vals.append(fval)
    if len(set(numeric_vals)) < 2:
        return []

    probs = [i / k for i in range(1, k)]
    raw_cuts: list[object] = []
    quantile_fn = getattr(dropna, "quantile", None)
    if callable(quantile_fn):
        try:
            q_res = quantile_fn(probs)
            raw_cuts = q_res.tolist() if hasattr(q_res, "tolist") else list(q_res)
        except (TypeError, ValueError):
            raw_cuts = []
    if not raw_cuts:
        ordered = sorted(numeric_vals)
        n_obs = len(ordered)
        for prob in probs:
            pos = prob * (n_obs - 1)
            lo = int(math.floor(pos))
            hi = int(math.ceil(pos))
            frac = pos - lo
            raw_cuts.append(ordered[lo] + frac * (ordered[hi] - ordered[lo]))

    cleaned: set[float] = set()
    for raw in raw_cuts:
        val = _to_native_scalar(raw)
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        fval = float(val)
        if math.isfinite(fval):
            cleaned.add(fval)
    return sorted(cleaned)


def utc_now() -> str:
    """Return current UTC ISO-8601 timestamp ending with 'Z'."""
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def sanitize_error_message(message: str) -> str:
    """Strip multi-line tracebacks from user-facing error notifications."""
    text = message.strip()
    return text.splitlines()[0][:300] if text else ""


def parse_override_row(
    index: int, raw: tuple[str, int, str, str, str, str]
) -> OverrideRowDTO:
    """Parse a backend 6-tuple manual override entry into an OverrideRowDTO."""
    ts, node_id, action, raw_params, fp_before, fp_after = raw
    category, justification = "", ""
    if raw_params:
        try:
            parsed = ast.literal_eval(raw_params)
            if isinstance(parsed, Mapping):
                category = str(parsed.get("category", "") or "")
                justification = str(
                    parsed.get("reason", parsed.get("justification", "")) or ""
                )
        except (ValueError, SyntaxError):
            justification = raw_params
    return OverrideRowDTO(
        index=index,
        utc_timestamp=str(ts),
        node_id=int(node_id),
        action=str(action),
        category=category,
        justification=justification,
        raw_params=str(raw_params),
        fp_before=str(fp_before),
        fp_after=str(fp_after),
    )


def _edge_label_for_child(parent_node: object, child_id: int) -> str | None:
    split = getattr(parent_node, "split", None)
    child_ids = tuple(getattr(parent_node, "child_ids", ()))
    if split is None or child_id not in child_ids:
        return None
    idx = child_ids.index(child_id)
    if split.threshold is not None:
        return f"<= {split.threshold:g}" if idx == 0 else f"> {split.threshold:g}"
    if split.bin_edges and split.branches:
        bins = sorted(int(str(lbl).split("_")[1]) for lbl in split.branches[idx])
        lo, hi, edges = bins[0], bins[-1], split.bin_edges
        if hi == len(edges):
            return f"> {edges[lo - 1]:g}" if lo > 0 else "all"
        if lo == 0:
            return f"<= {edges[hi]:g}"
        return f"({edges[lo - 1]:g}, {edges[hi]:g}]"
    if split.branches:
        return ", ".join(str(v) for v in split.branches[idx])
    return None


def _split_stat_label(split: object | None) -> str | None:
    if split is None:
        return None
    if split.p_value_adjusted is not None:
        return (
            f"{split.statistic_name}={split.statistic:.3g}, "
            f"p_adj={split.p_value_adjusted:.3g}"
        )
    if split.impurity_gain is not None:
        return f"dI={split.impurity_gain:.4g}"
    return f"{split.statistic_name}={split.statistic:.3g}"


def build_tree_snapshot_dto(
    *,
    tree_id: str,
    tree_name: str,
    target_name: str,
    eff_sample: SampleLiteral,
    tree: object,
    stamp: GovernanceStamp,
    sample_stats: Mapping[int, Mapping[str, object]] | None,
    projection_ok: bool,
    sample_breakdown: Mapping[int, Mapping[str, object]] | None = None,
) -> TreeViewSnapshot:
    """Convert a trained tree object and optional sample stats into TreeViewSnapshot."""
    nodes = getattr(tree, "nodes")
    root_id = int(getattr(tree, "root_id"))
    root_n = int(nodes[root_id].n)
    class_labels = tuple(str(lbl) for lbl in getattr(tree, "class_labels"))
    target_idx = int(getattr(tree, "target_class_index"))

    node_dtos: list[NodeViewDTO] = []
    for nd in nodes:
        parent = None if nd.parent_id is None else nodes[int(nd.parent_id)]
        rates = tuple(float(p) for p in nd.pd_final)
        raw_pred_idx = getattr(nd, "predicted_class_index", None)
        if (
            isinstance(raw_pred_idx, int)
            and not isinstance(raw_pred_idx, bool)
            and 0 <= raw_pred_idx < len(nd.class_labels)
        ):
            best_idx = raw_pred_idx
        else:
            best_idx = max(range(len(rates)), key=lambda i: rates[i]) if rates else 0
        pred_cls = str(nd.class_labels[best_idx]) if nd.class_labels else ""
        s_n, s_rate = None, None
        s_counts: tuple[int, ...] = ()
        s_rates: tuple[float, ...] = ()
        s_pct_pop: float | None = None
        if sample_breakdown is not None:
            if nd.node_id in sample_breakdown:
                bd = sample_breakdown[nd.node_id]
                s_n = int(bd["n"])  # type: ignore[arg-type]
                s_rate = float(bd["event_rate"])  # type: ignore[arg-type]
                raw_cc = bd.get("class_counts")
                raw_cr = bd.get("class_rates")
                if isinstance(raw_cc, (list, tuple)):
                    s_counts = tuple(int(c) for c in raw_cc)
                if isinstance(raw_cr, (list, tuple)):
                    s_rates = tuple(float(r) for r in raw_cr)
                raw_pct = bd.get("pct_pop")
                if isinstance(raw_pct, (int, float)) and not isinstance(raw_pct, bool):
                    s_pct_pop = float(raw_pct)
            else:
                s_n = 0
                s_rate = 0.0
                s_counts = tuple(0 for _ in nd.class_labels)
                s_rates = tuple(0.0 for _ in nd.class_labels)
                s_pct_pop = 0.0
        elif sample_stats is not None and nd.node_id in sample_stats:
            st_nd = sample_stats[nd.node_id]
            s_n = int(st_nd["n"])
            ev_rates = st_nd.get("event_rates")
            if isinstance(ev_rates, tuple) and ev_rates:
                s_rate = float(ev_rates[0])
        node_dtos.append(
            NodeViewDTO(
                node_id=int(nd.node_id),
                parent_id=None if nd.parent_id is None else int(nd.parent_id),
                depth=int(nd.depth),
                child_ids=tuple(int(c) for c in nd.child_ids),
                is_leaf=bool(nd.is_leaf),
                n=int(nd.n),
                pct_total=float(nd.n / root_n) if root_n > 0 else 0.0,
                n_events=tuple(int(c) for c in nd.n_events),
                w_events=tuple(float(w) for w in nd.w_events),
                event_rates=rates,
                class_labels=tuple(str(lbl) for lbl in nd.class_labels),
                target_class_index=target_idx,
                predicted_class=pred_cls,
                gini_impurity=float(nd.gini_impurity),
                split_feature=None if nd.split is None else str(nd.split.predictor),
                split_stat_label=_split_stat_label(nd.split),
                edge_label_from_parent=(
                    None
                    if parent is None
                    else _edge_label_for_child(parent, int(nd.node_id))
                ),
                leaf_reason=nd.leaf_reason,
                sample_n=s_n,
                sample_event_rate=s_rate,
                is_pruned_override=nd.leaf_reason == "podado",
                sample_class_counts=s_counts,
                sample_class_rates=s_rates,
                sample_pct_pop=s_pct_pop,
            )
        )
    target_type = "binary" if len(class_labels) == 2 else "multiclass"
    return TreeViewSnapshot(
        tree_id=tree_id,
        tree_name=tree_name,
        active_sample=eff_sample,
        sample_locked=eff_sample != "Training",
        root_id=root_id,
        nodes=tuple(node_dtos),
        target_name=target_name,
        target_type=target_type,  # type: ignore[arg-type]
        class_labels=class_labels,
        target_class_index=target_idx,
        method=str(getattr(tree, "method")),
        stamp=stamp,
        sample_projection_available=projection_ok,
    )


def build_data_page_dto(
    *,
    tree_id: str,
    eff_sample: SampleLiteral,
    node_ids: tuple[int, ...],
    columns: tuple[str, ...],
    rows: tuple[tuple[object, ...], ...],
    offset: int,
    limit: int,
    total_rows: int,
    target_col: str | None,
    spec_roles: Mapping[str, str],
    stamp: GovernanceStamp,
) -> DataPageDTO:
    """Build a frozen DataPageDTO from raw case rows and column roles."""
    roles = tuple(
        (
            col,
            "target"
            if col == target_col
            else spec_roles.get(col, "other"),
        )
        for col in columns
    )
    return DataPageDTO(
        tree_id=tree_id,
        active_sample=eff_sample,
        node_ids=node_ids,
        columns=columns,
        column_roles=roles,
        rows=rows,
        offset=offset,
        limit=limit,
        total_rows=total_rows,
        precision_hints=(),
        stamp=stamp,
    )


def build_gains_risks_dto(
    *,
    tree_id: str,
    eff_sample: SampleLiteral,
    gains_by: str,
    gains_raw: Mapping[str, object] | None,
    cm_raw: Mapping[str, object] | None,
    oos_oot: Mapping[str, object],
    cv_raw: Mapping[str, object] | None,
    stale_eval: bool,
    stamp: GovernanceStamp,
    hold_training_order: bool = False,
    validation_scheme: str = "holdout",
    class_labels: Sequence[str] | None = None,
) -> GainsRisksSnapshotDTO:
    """Convert backend gains, confusion matrix, CV, and OOT dicts into a DTO."""
    gains_cols: tuple[str, ...] = ()
    gains_rows: tuple[tuple[object, ...], ...] = ()
    if gains_raw and gains_raw.get("rows"):
        raw_rows = gains_raw["rows"]  # type: ignore[index]
        gains_cols = tuple(str(k) for k in raw_rows[0].keys())
        gains_rows = tuple(tuple(row[k] for k in gains_cols) for row in raw_rows)

    cm_labels: tuple[str, ...] = ()
    cm_mat: tuple[tuple[float, ...], ...] = ()
    if cm_raw:
        raw_matrix = cm_raw.get("matrix") or cm_raw.get("confusion_matrix")
        if raw_matrix:
            cm_labels = tuple(str(lbl) for lbl in cm_raw.get("class_labels", ()))  # type: ignore[union-attr]
            if not cm_labels and class_labels:
                cm_labels = tuple(str(lbl) for lbl in class_labels)
            cm_mat = tuple(
                tuple(float(v) for v in r) for r in raw_matrix  # type: ignore[union-attr]
            )
        elif all(k in cm_raw for k in ("tn", "fp", "fn", "tp")):
            cleaned_labels = tuple(
                str(lbl).strip()
                for lbl in (class_labels or ())
                if str(lbl).strip()
            )
            if len(cleaned_labels) >= 2:
                # TreeModel.class_labels[0] is the target/event class and [1] is non-event,
                # matching cm_mat = ((tn, fp), (fn, tp)) where row/col 0 is non-event and 1 is event.
                cm_labels = (cleaned_labels[1], cleaned_labels[0])
            else:
                cm_labels = ()
            cm_mat = (
                (float(cm_raw["tn"]), float(cm_raw["fp"])),  # type: ignore[arg-type]
                (float(cm_raw["fn"]), float(cm_raw["tp"])),  # type: ignore[arg-type]
            )

    oos_map = oos_oot.get("oos")
    oos_pairs = (
        tuple(
            (str(k), None if v is None else float(v))
            for k, v in oos_map.items()
            if isinstance(v, (int, float)) or v is None
        )
        if isinstance(oos_map, Mapping)
        else ()
    )
    cv_pairs_list: list[tuple[str, float | None]] = []
    if isinstance(cv_raw, Mapping):
        skip_std_keys = frozenset({"n_test", "n_events", "hl_df", "hl_groups"})
        raw_k = cv_raw.get("k")
        if raw_k is None:
            raw_k = cv_raw.get("n_folds", cv_raw.get("cv_k"))
        if isinstance(raw_k, (int, float)) and not isinstance(raw_k, bool):
            cv_pairs_list.append(("n_folds", float(int(raw_k))))

        cv_mean = cv_raw.get("metrics_mean")
        cv_std = cv_raw.get("metrics_std")
        if isinstance(cv_mean, Mapping):
            for k, v in cv_mean.items():
                key_s = str(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    cv_pairs_list.append((key_s, float(v)))
                elif v is None:
                    cv_pairs_list.append((key_s, None))
                if (
                    isinstance(cv_std, Mapping)
                    and key_s not in skip_std_keys
                    and key_s in cv_std
                ):
                    sv = cv_std[key_s]
                    if isinstance(sv, (int, float)) and not isinstance(sv, bool):
                        cv_pairs_list.append((f"{key_s}_std", float(sv)))
        elif isinstance(cv_std, Mapping):
            for k, v in cv_std.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    cv_pairs_list.append((f"{k}_std", float(v)))
        else:
            meta_keys = frozenset({"k", "n_folds", "cv_k", "scheme", "metrics_per_fold"})
            for k, v in cv_raw.items():
                key_s = str(k)
                if key_s in meta_keys:
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    cv_pairs_list.append((key_s, float(v)))
                elif v is None:
                    cv_pairs_list.append((key_s, None))
    cv_pairs = tuple(cv_pairs_list)
    oot_map = oos_oot.get("oot")
    oot_pairs = (
        tuple((str(k), v) for k, v in oot_map.items())
        if isinstance(oot_map, Mapping)
        else ()
    )

    eff_hold = bool(
        gains_raw.get("hold_training_order", hold_training_order)
        if isinstance(gains_raw, Mapping)
        else hold_training_order
    )
    raw_order = (
        gains_raw.get("training_label_order", ())
        if isinstance(gains_raw, Mapping)
        else ()
    )
    training_label_order = (
        tuple(str(x) for x in raw_order)
        if isinstance(raw_order, (list, tuple))
        else ()
    )

    return GainsRisksSnapshotDTO(
        tree_id=tree_id,
        active_sample=eff_sample,
        gains_by="percentile" if gains_by == "percentile" else "leaf",
        gains_columns=gains_cols,
        gains_rows=gains_rows,
        roc_points=(),
        gains_curve=(),
        lift_curve=(),
        confusion_labels=cm_labels,
        confusion_matrix=cm_mat,
        risk_estimate=None,
        risk_se=None,
        oos_metrics=oos_pairs,
        cv_folds_summary=cv_pairs,
        oot_stability=oot_pairs,
        stale_eval=stale_eval,
        stamp=stamp,
        hold_training_order=eff_hold,
        training_label_order=training_label_order,
        validation_scheme=_norm_scheme(validation_scheme),
    )


def _sanitize_literal_obj(obj: object) -> object:
    """Recursively convert numpy scalars and non-finite floats into ast.literal_eval-safe natives."""
    if obj is None:
        return None
    if isinstance(obj, Mapping):
        return {str(k): _sanitize_literal_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_literal_obj(v) for v in obj]
    return _to_native_scalar(obj)


def build_summary_dto(
    *,
    tree_id: str,
    tree_name: str,
    raw: Mapping[str, object],
    stamp: GovernanceStamp,
) -> SummaryDTO:
    """Convert ``Session.get_summary()`` dict into a tri-state SummaryDTO."""
    disclaimer: str | None = None
    if stamp.governance_mode == "RESEARCH":
        disclaimer = "Exploratory non-prudential mode (no Jeffreys, no PD floor)."
    elif stamp.governance_mode == "CUSTOM":
        disclaimer = (
            "Non-regulatory custom governance: "
            f"{', '.join(stamp.relaxed_invariants)}."
        )
    part_raw = raw.get("partition")
    scheme = (
        _norm_scheme(part_raw.get("scheme"))
        if isinstance(part_raw, Mapping)
        else "holdout"
    )
    val_pairs: list[tuple[str, str]] = [
        (str(k), str(v)) for k, v in raw["partition"].items()  # type: ignore[union-attr]
    ]
    val_raw = raw.get("validation")
    if isinstance(val_raw, Mapping):
        for vk in ("oos_metrics", "cv_report", "oot_report"):
            vv = val_raw.get(vk)
            if vv is not None:
                val_pairs.append((vk, repr(_sanitize_literal_obj(vv))))
    return SummaryDTO(
        tree_id=tree_id,
        tree_name=tree_name,
        dataset_info=tuple(
            (str(k), str(v)) for k, v in raw["dataset"].items()  # type: ignore[union-attr]
        ),
        model_params=tuple(
            (str(k), str(v)) for k, v in raw["model"].items()  # type: ignore[union-attr]
        ),
        validation_info=tuple(val_pairs),
        governance_audit=tuple(
            (str(k), str(v)) for k, v in raw["governance"].items()  # type: ignore[union-attr]
        ),
        prudential_disclaimer=disclaimer,
        stamp=stamp,
        validation_scheme=scheme,
    )


def build_oot_report_dto(
    report: object, *, stamp: GovernanceStamp
) -> OOTReportDTO:
    """Convert backend OOTReport dataclass into OOTReportDTO."""
    csi_rows = tuple(
        (str(c.predictor), c.csi, str(c.flag)) for c in getattr(report, "csi")
    )
    metrics_obj = getattr(report, "metrics")
    metrics_pairs = (
        (
            ("auc", metrics_obj.auc),
            ("gini", metrics_obj.gini),
            ("ks", metrics_obj.ks),
            ("brier", metrics_obj.brier),
        )
        if metrics_obj is not None
        else ()
    )
    drop = getattr(report, "drop")
    psi = getattr(report, "psi")
    return OOTReportDTO(
        n_oot=int(getattr(report, "n_oot")),
        temporal_verified=bool(drop.temporal_verified),
        psi=psi.psi,
        psi_status=str(psi.flag),
        gini_drop=drop.drop_oot,
        gini_status=str(drop.alert_oot),
        csi_rows=csi_rows,
        metrics=metrics_pairs,
        stamp=stamp,
    )


def build_ecl_summary_dto(
    raw: Mapping[str, object],
    *,
    pd_column: str,
    eir: float | None,
    stale_warning: bool,
    stamp: GovernanceStamp,
) -> ECLSummaryDTO:
    """Convert ``Session.calculate_ecl()`` dict into ECLSummaryDTO."""
    sc_raw = raw.get("stage_counts", (0, 0, 0))
    if isinstance(sc_raw, Mapping):
        sc = (int(sc_raw.get(1, 0)), int(sc_raw.get(2, 0)), int(sc_raw.get(3, 0)))
    else:
        sc_seq = tuple(int(v) for v in sc_raw)  # type: ignore[union-attr]
        sc = (
            sc_seq[0] if len(sc_seq) > 0 else 0,
            sc_seq[1] if len(sc_seq) > 1 else 0,
            sc_seq[2] if len(sc_seq) > 2 else 0,
        )
    return ECLSummaryDTO(
        n_accounts=sum(sc),
        total_ead=float(raw.get("total_ead", 0.0)),  # type: ignore[arg-type]
        total_ecl=float(raw.get("total_ecl_staged", 0.0)),  # type: ignore[arg-type]
        stage_counts=sc,
        stage_ecl=(
            float(raw.get("total_ecl_12m", 0.0)),  # type: ignore[arg-type]
            float(raw.get("total_ecl_lifetime", 0.0)),  # type: ignore[arg-type]
            float(raw.get("total_ecl_staged", 0.0)),  # type: ignore[arg-type]
        ),
        pd_column=str(pd_column),
        eir_used=eir,
        stale_warning=stale_warning,
        stamp=stamp,
    )


def build_batch_summary_dto(
    raw: Mapping[str, object], *, include_rules: bool, stamp: GovernanceStamp
) -> BatchScoreSummaryDTO:
    """Convert ``Session.score_batch()`` dict into BatchScoreSummaryDTO."""
    total = int(raw["total_rows"])  # type: ignore[arg-type]
    scored = int(raw["scored_rows"])  # type: ignore[arg-type]
    return BatchScoreSummaryDTO(
        input_path=str(raw["input_path"]),
        output_path=str(raw["output_path"]),
        n_scored=scored,
        n_unseen=int(raw["excluded_rows"]),  # type: ignore[arg-type]
        coverage_pct=float(scored / total) if total > 0 else 0.0,
        unseen_policy=str(raw["unseen_policy"]),
        include_rules=bool(include_rules),
        stamp=stamp,
    )


def build_cc_dto(
    raw: Mapping[str, object], *, stamp: GovernanceStamp
) -> ChampionChallengerDTO:
    """Convert ``Session.compare_champion_challenger()`` dict into DTO."""
    champ_mode: GovernanceModeLiteral = (
        raw.get("champion_governance_mode") or stamp.governance_mode
    )  # type: ignore[assignment]
    chall_mode: GovernanceModeLiteral = (
        raw.get("challenger_governance_mode") or stamp.governance_mode
    )  # type: ignore[assignment]
    return ChampionChallengerDTO(
        champion_fingerprint=str(raw["champion_fingerprint"]),
        challenger_fingerprint=str(raw["challenger_fingerprint"]),
        champion_mode=champ_mode,
        challenger_mode=chall_mode,
        mixed_governance_warning=(champ_mode != chall_mode),
        n_total=int(raw["n_total"]),  # type: ignore[arg-type]
        n_common_routed=int(raw["n_common_routed"]),  # type: ignore[arg-type]
        champion_coverage=float(raw["champion_coverage"]),  # type: ignore[arg-type]
        challenger_coverage=float(raw["challenger_coverage"]),  # type: ignore[arg-type]
        metrics=tuple(
            (str(m[0]), m[1], m[2], m[3]) for m in raw["metrics"]  # type: ignore[index]
        ),
        stamp=stamp,
    )


def _norm_opt_float(raw: object) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    val = _to_native_scalar(raw)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        fval = float(val)
        return fval if math.isfinite(fval) else None
    return None


def _norm_float(raw: object, default: float = 0.0) -> float:
    parsed = _norm_opt_float(raw)
    return default if parsed is None else parsed


def _norm_monotonicity(raw: object) -> MonotonicityFlagLiteral:
    norm = str(raw or "NOT_APPLICABLE").strip().upper()
    if norm in (
        "MONOTONIC_INC",
        "MONOTONIC_DEC",
        "FLAT",
        "NON_MONOTONIC",
        "SINGLE_LEAF",
        "NOT_APPLICABLE",
    ):
        return norm  # type: ignore[return-value]
    return "NOT_APPLICABLE"


def _norm_eval_basis(raw: object) -> EvalBasisLiteral:
    norm = str(raw or "oos").strip().lower()
    if norm in ("oos", "cv_kfold", "in_sample"):
        return norm  # type: ignore[return-value]
    return "oos"


def _norm_univariate_status(raw: object) -> UnivariateStatusLiteral:
    norm = str(raw or "ok").strip().lower()
    if norm in ("ok", "no_split", "error"):
        return norm  # type: ignore[return-value]
    return "ok"


def _norm_gov_mode(raw: object) -> GovernanceModeLiteral:
    norm = str(raw or "BANKING").strip().upper()
    if norm in ("BANKING", "RESEARCH", "CUSTOM"):
        return norm  # type: ignore[return-value]
    return "CUSTOM"


def build_univariate_row_dto(raw: Mapping[str, object]) -> UnivariateRowDTO:
    """Convert a ``Session.get_univariate_trees()`` row dict into UnivariateRowDTO."""
    predictor = str(raw.get("predictor", ""))
    raw_cuts = raw.get("cut_points", ())
    cuts_out: list[tuple[str, float]] = []
    if isinstance(raw_cuts, Sequence) and not isinstance(raw_cuts, (str, bytes)):
        for entry in raw_cuts:
            if (
                isinstance(entry, Sequence)
                and not isinstance(entry, (str, bytes))
                and len(entry) >= 2
            ):
                thr = _norm_opt_float(entry[1])
                if thr is not None:
                    cuts_out.append((str(entry[0]), thr))
            else:
                thr = _norm_opt_float(entry)
                if thr is not None:
                    cuts_out.append((predictor, thr))

    eval_basis = _norm_eval_basis(raw.get("eval_basis"))
    is_unvalidated = bool(
        raw.get("is_unvalidated", eval_basis == "in_sample")
    )
    raw_warn = raw.get("validation_warning")
    validation_warning = None if raw_warn is None else str(raw_warn)
    raw_err = raw.get("error_detail")
    error_detail = None if raw_err is None else str(raw_err)

    return UnivariateRowDTO(
        predictor=predictor,
        predictor_type=_norm_inferred_type(raw.get("predictor_type")),
        gini=_norm_float(raw.get("gini"), 0.0),
        ks=_norm_float(raw.get("ks"), 0.0),
        auc=_norm_opt_float(raw.get("auc")),
        gini_std=_norm_opt_float(raw.get("gini_std")),
        ks_std=_norm_opt_float(raw.get("ks_std")),
        n_leaves=int(raw.get("n_leaves", 0)),  # type: ignore[arg-type]
        max_depth_actual=int(raw.get("max_depth_actual", 0)),  # type: ignore[arg-type]
        cut_points=tuple(cuts_out),
        split_summary=str(raw.get("split_summary", "") or ""),
        monotonicity_flag=_norm_monotonicity(raw.get("monotonicity_flag")),
        eval_basis=eval_basis,
        is_unvalidated=is_unvalidated,
        validation_warning=validation_warning,
        governance_mode=_norm_gov_mode(raw.get("governance_mode")),
        params_fingerprint=str(raw.get("params_fingerprint", "") or ""),
        status=_norm_univariate_status(raw.get("status")),
        error_detail=error_detail,
    )


def build_governance_stamp(
    session: object,
    *,
    governance_mode: str,
    params_fingerprint: str = "",
    apply_jeffreys: bool | None = None,
    pd_floor: float | None = None,
    manual_overrides_count: int = 0,
) -> GovernanceStamp:
    """Build a GovernanceStamp mapping immutable scope fields from a duck-typed Session."""
    raw_scope = getattr(session, "model_scope", None)
    if raw_scope is None:
        st = getattr(session, "state", None)
        raw_scope = getattr(st, "model_scope", "MULTIVARIATE") if st is not None else "MULTIVARIATE"
    raw_pred = getattr(session, "univariate_predictor", None)
    if raw_pred is None:
        st = getattr(session, "state", None)
        raw_pred = getattr(st, "univariate_predictor", None) if st is not None else None
    norm_scope = str(raw_scope or "MULTIVARIATE").strip().upper()
    if norm_scope not in ("MULTIVARIATE", "UNIVARIATE"):
        norm_scope = "MULTIVARIATE"
    pred_str = (
        str(raw_pred).strip()
        if norm_scope == "UNIVARIATE" and raw_pred is not None and str(raw_pred).strip()
        else None
    )
    return GovernanceStamp.from_summary_fields(
        governance_mode=governance_mode,
        params_fingerprint=params_fingerprint,
        apply_jeffreys=apply_jeffreys,
        pd_floor=pd_floor,
        manual_overrides_count=manual_overrides_count,
        model_scope=norm_scope,
        univariate_predictor=pred_str,
    )


def build_univariate_bin_row_dto(raw: Mapping[str, object]) -> UnivariateBinRowDTO:
    """Convert a ``Session.get_univariate_bins_table()`` row dict into UnivariateBinRowDTO."""
    return UnivariateBinRowDTO(
        predictor=str(raw.get("predictor", "")),
        predictor_type=_norm_inferred_type(raw.get("predictor_type")),
        node_id=int(raw.get("node_id", 0)),  # type: ignore[arg-type]
        split_rule=str(raw.get("split_rule", "") or ""),
        n=int(raw.get("n", 0)),  # type: ignore[arg-type]
        pct_pop=_norm_float(raw.get("pct_pop"), 0.0),
        n_events=int(raw.get("n_events", 0)),  # type: ignore[arg-type]
        pd=_norm_float(raw.get("pd"), 0.0),
        logit_pd=_norm_opt_float(raw.get("logit_pd")),
        gini=_norm_float(raw.get("gini"), 0.0),
        ks=_norm_float(raw.get("ks"), 0.0),
        auc=_norm_opt_float(raw.get("auc")),
        monotonicity_flag=_norm_monotonicity(raw.get("monotonicity_flag")),
    )


def build_univariate_bin_rows(
    raw_rows: Sequence[Mapping[str, object]],
) -> tuple[UnivariateBinRowDTO, ...]:
    """Convert a sequence of univariate bin dicts into frozen UnivariateBinRowDTOs."""
    return tuple(build_univariate_bin_row_dto(row) for row in raw_rows)


def build_univariate_rows(
    raw_rows: Sequence[Mapping[str, object]],
) -> tuple[UnivariateRowDTO, ...]:
    """Convert a sequence of univariate row dicts into frozen UnivariateRowDTOs."""
    return tuple(build_univariate_row_dto(row) for row in raw_rows)


def _norm_param_type(raw: object) -> EngineParamTypeLiteral:
    norm = str(raw or "float").strip().lower()
    if norm in ("int", "float", "bool", "enum"):
        return norm  # type: ignore[return-value]
    return "float"


def _norm_engine_family(raw: object) -> EngineFamilyLiteral:
    norm = str(raw or "specialized").strip().lower()
    if norm in ("chi_square", "impurity", "unbiased_statistical", "specialized"):
        return norm  # type: ignore[return-value]
    return "specialized"


def _norm_bound(raw: object) -> int | float | None:
    if raw is None or isinstance(raw, bool):
        return None
    val = _to_native_scalar(raw)
    if isinstance(val, int) and not isinstance(val, bool):
        return int(val)
    if isinstance(val, float) and math.isfinite(val):
        return float(val)
    return None


def build_engine_parameter_spec_dto(
    raw: Mapping[str, object],
) -> EngineParameterSpecDTO:
    """Convert a serialized EngineParameterSpec dict into EngineParameterSpecDTO."""
    ptype = _norm_param_type(raw.get("param_type"))
    raw_default = raw.get("default")
    default_val: int | float | bool | str
    if ptype == "bool":
        default_val = bool(raw_default)
    elif ptype == "int":
        default_val = int(raw_default) if isinstance(raw_default, (int, float)) and not isinstance(raw_default, bool) else 0
    elif ptype == "float":
        default_val = _norm_float(raw_default, 0.0)
    else:
        default_val = str(raw_default or "")

    raw_choices = raw.get("choices", ())
    choices = (
        tuple(str(c) for c in raw_choices)
        if isinstance(raw_choices, (list, tuple))
        else ()
    )
    raw_dec = raw.get("decimals")
    decimals = (
        int(raw_dec)
        if isinstance(raw_dec, int) and not isinstance(raw_dec, bool)
        else None
    )
    return EngineParameterSpecDTO(
        name=str(raw.get("name", "")),
        param_type=ptype,
        default=default_val,
        min_value=_norm_bound(raw.get("min_value")),
        max_value=_norm_bound(raw.get("max_value")),
        strict_min=bool(raw.get("strict_min", False)),
        strict_max=bool(raw.get("strict_max", False)),
        choices=choices,
        step=_norm_opt_float(raw.get("step")),
        decimals=decimals,
        ui_group=str(raw.get("ui_group", "engine") or "engine"),
        affects_fingerprint=bool(raw.get("affects_fingerprint", True)),
        description=str(raw.get("description", "") or ""),
        citation=str(raw.get("citation", "") or ""),
    )


def build_engine_descriptor_dto(
    raw: Mapping[str, object],
) -> EngineDescriptorDTO:
    """Convert ``descriptor_to_dict(...)`` into a frozen EngineDescriptorDTO."""
    raw_params = raw.get("parameters", ())
    params = (
        tuple(
            build_engine_parameter_spec_dto(item)
            for item in raw_params
            if isinstance(item, Mapping)
        )
        if isinstance(raw_params, (list, tuple))
        else ()
    )
    raw_targets = raw.get("supported_target_types", ("BINARY", "CATEGORICAL"))
    raw_preds = raw.get(
        "supported_predictor_types", ("CONTINUOUS", "ORDINAL", "NOMINAL")
    )
    raw_tabs = raw.get("advanced_tabs", ("stopping", "costs"))
    raw_cites = raw.get("citations", ())
    return EngineDescriptorDTO(
        engine_id=str(raw.get("engine_id", "")).strip().upper(),
        display_name=str(raw.get("display_name", "")),
        family=_norm_engine_family(raw.get("family")),
        supports_pruning=bool(raw.get("supports_pruning", False)),
        supports_surrogates=bool(raw.get("supports_surrogates", False)),
        supports_costs=bool(raw.get("supports_costs", True)),
        supports_cost_sensitive_growth=bool(
            raw.get("supports_cost_sensitive_growth", False)
        ),
        supports_priors=bool(raw.get("supports_priors", False)),
        supports_intervals=bool(raw.get("supports_intervals", False)),
        supports_interactive_split=bool(
            raw.get("supports_interactive_split", True)
        ),
        supports_multiclass=bool(raw.get("supports_multiclass", True)),
        supports_sample_weights=bool(raw.get("supports_sample_weights", True)),
        supported_target_types=(
            tuple(str(t) for t in raw_targets)
            if isinstance(raw_targets, (list, tuple))
            else ("BINARY", "CATEGORICAL")
        ),
        supported_predictor_types=(
            tuple(str(p) for p in raw_preds)
            if isinstance(raw_preds, (list, tuple))
            else ("CONTINUOUS", "ORDINAL", "NOMINAL")
        ),
        advanced_tabs=(
            tuple(str(t) for t in raw_tabs)
            if isinstance(raw_tabs, (list, tuple))
            else ("stopping", "costs")
        ),
        parameters=params,
        citations=(
            tuple(str(c) for c in raw_cites)
            if isinstance(raw_cites, (list, tuple))
            else ()
        ),
        icon_name=str(raw.get("icon_name", "engine-crt") or "engine-crt"),
    )


def build_auto_prune_summary_dto(
    raw: Mapping[str, object],
    *,
    tree_id: str = "",
    stamp: GovernanceStamp | None = None,
) -> AutoPruneSummaryDTO:
    """Convert ``Session.auto_prune()`` result dict into AutoPruneSummaryDTO."""
    raw_steps = raw.get("steps", ())
    steps_out: list[tuple[float, int, float, float, float, bool]] = []
    if isinstance(raw_steps, (list, tuple)):
        for item in raw_steps:
            if isinstance(item, Mapping):
                steps_out.append(
                    (
                        _norm_float(item.get("alpha"), 0.0),
                        int(item.get("n_leaves", 0)),  # type: ignore[arg-type]
                        _norm_float(item.get("r_subtree"), 0.0),
                        _norm_float(item.get("val_risk"), 0.0),
                        _norm_float(item.get("val_se"), 0.0),
                        bool(item.get("within_se_rule", False)),
                    )
                )
    return AutoPruneSummaryDTO(
        selected_alpha=_norm_float(raw.get("selected_alpha"), 0.0),
        selected_n_leaves=int(raw.get("selected_n_leaves", 0)),  # type: ignore[arg-type]
        selected_risk=_norm_float(raw.get("selected_risk"), 0.0),
        min_risk_alpha=_norm_float(raw.get("min_risk_alpha"), 0.0),
        min_risk=_norm_float(raw.get("min_risk"), 0.0),
        min_risk_se=_norm_float(raw.get("min_risk_se"), 0.0),
        se_multiplier=_norm_float(raw.get("se_multiplier"), 1.0),
        threshold_risk=_norm_float(raw.get("threshold_risk"), 0.0),
        eval_basis=str(raw.get("eval_basis", "holdout") or "holdout"),
        steps=tuple(steps_out),
        tree_id=str(tree_id),
        stamp=stamp,
    )


def _opt_float(raw: object) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    val = _to_native_scalar(raw)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        fval = float(val)
        return fval if math.isfinite(fval) else None
    return None


def _opt_int(raw: object) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    val = _to_native_scalar(raw)
    if isinstance(val, int) and not isinstance(val, bool):
        return int(val)
    return None


def build_node_candidate_dto(raw: Mapping[str, object]) -> NodeCandidateDTO:
    """Convert one ``Session.list_node_candidates`` predictor entry into a DTO."""
    obs = raw.get("observed")
    obs_map = obs if isinstance(obs, Mapping) else {}
    obs_kind = str(obs_map.get("kind", "range") or "range")
    raw_deciles = obs_map.get("deciles", ())
    deciles = tuple(
        fv
        for fv in (_opt_float(x) for x in raw_deciles)  # type: ignore[union-attr]
        if fv is not None
    ) if isinstance(raw_deciles, (list, tuple)) else ()
    raw_cats = obs_map.get("categories", ())
    cats: list[tuple[str, int]] = []
    if isinstance(raw_cats, (list, tuple)):
        for pair in raw_cats:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                cats.append((str(pair[0]), int(pair[1])))
    raw_cns = raw.get("child_ns", ())
    child_ns = (
        tuple(int(c) for c in raw_cns) if isinstance(raw_cns, (list, tuple)) else ()
    )
    skip_raw = raw.get("skip_reason")
    stat_name_raw = raw.get("statistic_name")
    return NodeCandidateDTO(
        rank=_opt_int(raw.get("rank")),
        predictor=str(raw.get("predictor", "")),
        predictor_type=str(raw.get("predictor_type", "CONTINUOUS")).strip().upper(),
        eligible=bool(raw.get("eligible", False)),
        skip_reason=None if skip_raw is None else str(skip_raw),
        is_current=bool(raw.get("is_current", False)),
        statistic_name=None if stat_name_raw is None else str(stat_name_raw),
        statistic=_opt_float(raw.get("statistic")),
        p_value_adjusted=_opt_float(raw.get("p_value_adjusted")),
        impurity_gain=_opt_float(raw.get("impurity_gain")),
        n_branches=_opt_int(raw.get("n_branches")),
        child_ns=child_ns,
        split_preview=str(raw.get("split_preview", "") or ""),
        observed_kind=obs_kind,
        observed_min=_opt_float(obs_map.get("min")),
        observed_max=_opt_float(obs_map.get("max")),
        observed_deciles=deciles,
        observed_categories=tuple(cats),
    )


def build_surrogate_candidate_dto(raw: Mapping[str, object]) -> SurrogateCandidateDTO:
    """Convert one ``Session.list_node_candidates`` surrogate entry into a DTO."""
    return SurrogateCandidateDTO(
        index=int(raw.get("index", 0)),  # type: ignore[arg-type]
        rank=int(raw.get("rank", 1)),  # type: ignore[arg-type]
        predictor=str(raw.get("predictor", "")),
        agreement=_opt_float(raw.get("agreement")) or 0.0,
        majority_agreement=_opt_float(raw.get("majority_agreement")) or 0.0,
        lambda_w=_opt_float(raw.get("lambda_w")) or 0.0,
        n_used=int(raw.get("n_used", 0)),  # type: ignore[arg-type]
        invert=bool(raw.get("invert", False)),
        split_preview=str(raw.get("split_preview", "") or ""),
    )


def build_node_candidates_snapshot_dto(
    raw: Mapping[str, object], *, tree_id: str
) -> NodeCandidatesSnapshotDTO:
    """Convert ``Session.list_node_candidates`` dict into NodeCandidatesSnapshotDTO."""
    node_map = raw.get("node")
    nd = node_map if isinstance(node_map, Mapping) else {}
    cur_pred = nd.get("current_predictor")
    raw_preds = raw.get("predictors", ())
    candidates = tuple(
        build_node_candidate_dto(p)
        for p in raw_preds
        if isinstance(p, Mapping)
    ) if isinstance(raw_preds, (list, tuple)) else ()
    raw_surrs = raw.get("surrogates", ())
    surrogates = tuple(
        build_surrogate_candidate_dto(s)
        for s in raw_surrs
        if isinstance(s, Mapping)
    ) if isinstance(raw_surrs, (list, tuple)) else ()
    return NodeCandidatesSnapshotDTO(
        tree_id=str(tree_id),
        node_id=int(raw.get("node_id", 0)),  # type: ignore[arg-type]
        engine=str(raw.get("engine", "")).strip().upper(),
        ranking_key=str(raw.get("ranking_key", "p_value_adjusted") or "p_value_adjusted"),
        adjustment_family=str(raw.get("adjustment_family", "spec") or "spec"),
        current_predictor=None if cur_pred is None else str(cur_pred),
        node_n=int(nd.get("n", 0)),  # type: ignore[arg-type]
        is_leaf=bool(nd.get("is_leaf", False)),
        supports_surrogates=bool(raw.get("supports_surrogates", False)),
        candidates=candidates,
        surrogates=surrogates,
    )


def build_split_preview_dto(raw: Mapping[str, object]) -> SplitPreviewDTO:
    """Convert ``Session.preview_split`` dict into SplitPreviewDTO."""
    raw_viol = raw.get("violations", ())
    violations = (
        tuple(str(v) for v in raw_viol) if isinstance(raw_viol, (list, tuple)) else ()
    )
    raw_ns = raw.get("child_ns", ())
    child_ns = (
        tuple(int(c) for c in raw_ns) if isinstance(raw_ns, (list, tuple)) else ()
    )
    raw_ws = raw.get("child_weights", ())
    child_weights = (
        tuple(_opt_float(w) or 0.0 for w in raw_ws)
        if isinstance(raw_ws, (list, tuple))
        else ()
    )
    return SplitPreviewDTO(
        valid=bool(raw.get("valid", False)),
        violations=violations,
        child_ns=child_ns,
        child_weights=child_weights,
    )


def build_node_edit_capabilities_dto(
    node_id: int,
    *,
    can_grow_one_level: bool,
    can_grow_branch: bool,
    can_remove_branch: bool,
    can_select_predictor: bool,
    can_select_surrogate: bool,
    can_define_split: bool,
    can_move_left: bool,
    can_move_right: bool,
    disabled_reasons: Sequence[tuple[str, str]] = (),
) -> NodeEditCapabilitiesDTO:
    """Build a frozen NodeEditCapabilitiesDTO from validated eligibility flags."""
    return NodeEditCapabilitiesDTO(
        node_id=int(node_id),
        can_grow_one_level=bool(can_grow_one_level),
        can_grow_branch=bool(can_grow_branch),
        can_remove_branch=bool(can_remove_branch),
        can_select_predictor=bool(can_select_predictor),
        can_select_surrogate=bool(can_select_surrogate),
        can_define_split=bool(can_define_split),
        can_move_left=bool(can_move_left),
        can_move_right=bool(can_move_right),
        disabled_reasons=tuple((str(a), str(k)) for a, k in disabled_reasons),
    )
