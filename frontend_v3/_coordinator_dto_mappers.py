"""Pure-Python DTO mappers for SessionCoordinator (zero Qt, zero backend_v3).

Flat helper module under ``frontend_v3/`` (DEC-43) isolating stateless mapping
of backend dicts and duck-typed tree objects into frozen L1 DTOs from
``frontend_v3.view_models``.
"""

from __future__ import annotations

import ast
import datetime
import math
from collections.abc import Mapping

from .view_models import (
    BatchScoreSummaryDTO,
    ChampionChallengerDTO,
    DataPageDTO,
    ECLSummaryDTO,
    GainsRisksSnapshotDTO,
    GovernanceModeLiteral,
    GovernanceStamp,
    NodeViewDTO,
    OOTReportDTO,
    OverrideRowDTO,
    SampleLiteral,
    SummaryDTO,
    TreeViewSnapshot,
)

__all__ = [
    "build_batch_summary_dto",
    "build_cc_dto",
    "build_column_profiles",
    "build_data_page_dto",
    "build_ecl_summary_dto",
    "build_gains_risks_dto",
    "build_oot_report_dto",
    "build_summary_dto",
    "build_tree_snapshot_dto",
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
        best_idx = max(range(len(rates)), key=lambda i: rates[i]) if rates else 0
        pred_cls = str(nd.class_labels[best_idx]) if nd.class_labels else ""
        s_n, s_rate = None, None
        if sample_stats is not None and nd.node_id in sample_stats:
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
        if "matrix" in cm_raw:
            cm_labels = tuple(str(lbl) for lbl in cm_raw.get("class_labels", ()))  # type: ignore[union-attr]
            cm_mat = tuple(
                tuple(float(v) for v in r) for r in cm_raw["matrix"]  # type: ignore[index]
            )
        elif all(k in cm_raw for k in ("tn", "fp", "fn", "tp")):
            cm_labels = ("Non-event", "Event")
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
    )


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
    return SummaryDTO(
        tree_id=tree_id,
        tree_name=tree_name,
        dataset_info=tuple(
            (str(k), str(v)) for k, v in raw["dataset"].items()  # type: ignore[union-attr]
        ),
        model_params=tuple(
            (str(k), str(v)) for k, v in raw["model"].items()  # type: ignore[union-attr]
        ),
        validation_info=tuple(
            (str(k), str(v)) for k, v in raw["partition"].items()  # type: ignore[union-attr]
        ),
        governance_audit=tuple(
            (str(k), str(v)) for k, v in raw["governance"].items()  # type: ignore[union-attr]
        ),
        prudential_disclaimer=disclaimer,
        stamp=stamp,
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
