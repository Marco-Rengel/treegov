"""Massive univariate decision-tree suite, child promotion, and feature export.

Internal delegate module for ``treegov.core.session_state.Session`` (Phase 9.2,
DEC-56..58; modular Facade pattern BR-06 / DEC-39).

Key guarantees:
  - Strictly headless analytical layer: zero Qt / frontend imports and zero
    prohibited black-box ML libraries (DEC-09).
  - Zero data leakage: every univariate tree and TrainOnlyImputer is fitted
    exclusively on Training (or per-fold training indices during K-Fold CV).
  - Zero WOE / IV columns or metrics (DEC-02 / DEC-40 / BR-07 / BR-08).
  - Deterministic, JSON-safe outputs (allow_nan=False compatible) with exact
    CSV / Parquet / ANSI SQL discretization parity.
"""

from __future__ import annotations

import copy
import csv
import datetime
import json
import math
import os
import re
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from . import _session_modeling
from ._session_data import _is_non_01_binary
from .exporters import (
    _ensure_unseen_policy,
    _governance_entries,
    _merged_bin_branches,
    _sanitize_comment,
    _sql_condition_for_expr,
    _sql_ident,
    _sql_literal,
    _sql_string,
    _sql_value,
    _validate_sql_identifier,
    export_to_decision,
    export_to_markdown,
    export_to_python,
)
from .imputation import ImputationSpec, TrainOnlyImputer
from .log_config import get_logger
from .profiling import _infer_column
from .tree_builder import (
    BASEL_PD_FLOOR_MIN,
    TreeBuilder,
    TreeModel,
    TreeNode,
    classify_governance_mode,
)
from .types import PredictorType, TargetType
from .validation import (
    compute_oos_metrics,
    predict_leaf_assignment,
    predict_pd,
    select_majority_leaf,
)

if TYPE_CHECKING:
    from .session_state import Session

_UNVALIDATED_IN_SAMPLE_WARNING = "UNVALIDATED — In-Sample"
_MONOTONICITY_EPS = 1e-12
_MAX_CATEGORY_DISPLAY = 6
_SAFE_NEG_NUM_RE = re.compile(r"^-(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_ROW_SCOPE_ALIASES: dict[str, str] = {
    "train": "train",
    "training": "train",
    "oos": "oos",
    "testing": "oos",
    "test": "oos",
    "oot": "oot",
    "all": "all",
}
_VALID_RANK_BY: tuple[str, ...] = ("gini", "ks", "auc")
_VALID_METHODS: tuple[str, ...] = (
    "CHAID",
    "CHAID_EXHAUSTIVE",
    "CRT",
    "QUEST",
)
_VALID_BUNDLE_FORMATS: tuple[str, ...] = (
    "sql",
    "python",
    "decision",
    "markdown",
)
_BINS_TABLE_COLUMNS: tuple[str, ...] = (
    "predictor",
    "predictor_type",
    "node_id",
    "split_rule",
    "n",
    "pct_pop",
    "n_events",
    "pd",
    "logit_pd",
    "gini",
    "ks",
    "auc",
    "monotonicity_flag",
)
_PY_IDENT_RE = re.compile(r"[^0-9A-Za-z_]+")


class UnivariateCancelledError(RuntimeError):
    """Raised when a univariate screening run is cooperatively cancelled (DEC-63)."""


# ---------------------------------------------------------------------------
# Small validation, formatting, and governance helpers
# ---------------------------------------------------------------------------


def _validate_non_bool_int(
    name: str,
    value: object,
    *,
    min_val: int | None = None,
    max_val: int | None = None,
) -> int:
    """Validate an integer argument, rejecting booleans and out-of-range values."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, np.integer)
    ):
        raise ValueError(
            f"[session] {name} must be an integer (received: {value!r})"
        )
    ival = int(value)
    if min_val is not None and ival < min_val:
        raise ValueError(
            f"[session] {name} must be >= {min_val} (received: {ival})"
        )
    if max_val is not None and ival > max_val:
        raise ValueError(
            f"[session] {name} must be <= {max_val} (received: {ival})"
        )
    return ival


def _validate_bool(name: str, value: object) -> bool:
    """Validate an explicit Python boolean flag."""
    if not isinstance(value, bool):
        raise ValueError(
            f"[session] {name} must be a boolean (received: {value!r})"
        )
    return value


def _validate_logit_eps(logit_eps: float | None) -> float | None:
    """Validate optional logit clipping epsilon strictly in (0.0, 0.05)."""
    if logit_eps is None:
        return None
    if isinstance(logit_eps, (bool, np.bool_)) or not isinstance(
        logit_eps, (int, float, np.integer, np.floating)
    ):
        raise ValueError(
            f"[session] logit_eps must be a finite float in (0, 0.05) "
            f"(received: {logit_eps!r})"
        )
    eps = float(logit_eps)
    if not math.isfinite(eps) or not (0.0 < eps < 0.05):
        raise ValueError(
            f"[session] logit_eps must be finite and strictly in (0.0, 0.05) "
            f"(received: {logit_eps!r})"
        )
    return eps


def _validate_predictor_list(
    predictors: Sequence[str] | None,
    spec_dict: Mapping[str, PredictorType],
) -> list[str]:
    """Validate an optional predictor subset, preserving caller order."""
    if predictors is None:
        return list(spec_dict.keys())
    if isinstance(predictors, (str, bytes)) or not isinstance(
        predictors, Sequence
    ):
        raise ValueError(
            "[session] predictors must be a non-empty sequence of column names"
        )
    if len(predictors) == 0:
        raise ValueError("[session] predictors must be non-empty")
    resolved: list[str] = []
    seen: set[str] = set()
    for raw in predictors:
        if not isinstance(raw, str) or not raw:
            raise ValueError(
                f"[session] predictors entries must be non-empty strings "
                f"(received: {raw!r})"
            )
        if raw in seen:
            raise ValueError(
                f"[session] duplicate predictor in predictors: {raw!r}"
            )
        if raw not in spec_dict:
            raise ValueError(
                f"[session] predictor {raw!r} is not in the active session spec"
            )
        seen.add(raw)
        resolved.append(raw)
    return resolved


def _sanitize_csv_text(text: str) -> str:
    """Neutralize spreadsheet formula-injection prefixes while preserving negatives."""
    if not text:
        return text
    if _SAFE_NEG_NUM_RE.match(text):
        try:
            if math.isfinite(float(text)):
                return text
        except ValueError:
            pass
    stripped = text.lstrip(" \t\r\n")
    if text[0] in _FORMULA_PREFIXES or (
        stripped and stripped[0] in _FORMULA_PREFIXES
    ):
        return "'" + text
    return text


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def _prudential_notice(governance_mode: str) -> str:
    """Return the MRM prudential vs. PIT notice for the active governance mode."""
    if governance_mode == "BANKING":
        return (
            "BANKING mode applies Jeffreys smoothing and the BCBS CRE 32.4 "
            "prudential PD floor (>= 0.0005). Suitable for rank-ordering and "
            "IRB scorecard feature construction; distinct from unfloored "
            "IFRS 9 Point-in-Time (PIT) PDs."
        )
    if governance_mode == "RESEARCH":
        return (
            "RESEARCH mode computes raw empirical frequencies without Jeffreys "
            "smoothing or a prudential PD floor (non-prudential)."
        )
    return (
        "CUSTOM governance mode applies non-standard smoothing or PD floor "
        "settings; confirm MRM sign-off prior to production deployment."
    )


def _format_bound(val: float) -> str:
    """Format a finite continuous bound with full canonical precision (export/SQL)."""
    fval = float(val)
    if fval == 0.0:
        fval = 0.0
    if fval.is_integer() and abs(fval) < 1e15:
        return str(int(fval))
    return f"{fval:.10g}"


def _format_bound_display(val: float) -> str:
    """Format a finite continuous bound compactly for visual tables (no 6+ digit tails)."""
    fval = float(val)
    if fval == 0.0:
        return "0"
    if fval.is_integer() and abs(fval) < 1e15:
        return str(int(fval))
    mag = abs(fval)
    if mag >= 1e12 or mag < 1e-4:
        return f"{fval:.4g}"
    raw = f"{fval:.2f}" if mag >= 1.0 else f"{fval:.4f}"
    cleaned = raw.rstrip("0").rstrip(".")
    return "0" if cleaned in ("", "-0") else cleaned


def _format_category_literal(val: object) -> str:
    """Render a category value cleanly as a deterministic readable literal."""
    if isinstance(val, np.generic):
        val = val.item()
    return repr(val)


def _sort_categories(values: Sequence[object]) -> list[object]:
    """Sort category values deterministically, falling back to string order."""
    items = [v.item() if isinstance(v, np.generic) else v for v in values]
    try:
        return sorted(items)
    except TypeError:
        return sorted(items, key=str)


def _format_category_set(
    values: Sequence[object],
    *,
    max_items: int = _MAX_CATEGORY_DISPLAY,
) -> str:
    """Format a set of categories with deterministic ordering and display cap."""
    ordered = _sort_categories(values)
    if len(ordered) <= max_items:
        return ", ".join(_format_category_literal(v) for v in ordered)
    shown = ", ".join(_format_category_literal(v) for v in ordered[:max_items])
    extra = len(ordered) - max_items
    return f"{shown}, +{extra} more"


def _safe_logit(p: float | None, logit_eps: float | None) -> float | None:
    """Compute ln(p / (1 - p)) safely without ever producing +/-inf."""
    if p is None:
        return None
    pf = float(p)
    if not math.isfinite(pf):
        return None
    if logit_eps is not None:
        p_clip = min(max(pf, logit_eps), 1.0 - logit_eps)
        return float(math.log(p_clip / (1.0 - p_clip)))
    if pf <= 0.0 or pf >= 1.0:
        return None
    val = float(math.log(pf / (1.0 - pf)))
    return val if math.isfinite(val) else None


def _resolve_cached_method(
    session: Session, cached: Mapping[str, Any]
) -> str:
    """Return the uppercase engine ID associated with cached training params."""
    raw = cached.get("method")
    if isinstance(raw, str) and raw.strip():
        return raw.strip().upper()
    active_tree = session.active_tree
    if active_tree is not None and active_tree.method:
        return str(active_tree.method).strip().upper()
    return ""


def _filter_inherited_engine_params(
    session: Session,
    cached: Mapping[str, Any],
    resolved_method: str,
) -> dict[str, object] | None:
    """Inherit cached engine_params strictly when methods match and keys are valid (DEC-80)."""
    from .engine_registry import get_engine_descriptor

    raw_ep = cached.get("engine_params")
    if not isinstance(raw_ep, Mapping) or not raw_ep:
        return None
    target_method = str(resolved_method).strip().upper()
    cached_method = _resolve_cached_method(session, cached)
    if not cached_method or target_method != cached_method:
        return None
    try:
        desc = get_engine_descriptor(target_method)
    except (KeyError, ValueError):
        return None
    allowed = {pspec.name for pspec in desc.parameters} - {"custom_intervals"}
    filtered = {
        str(key): val
        for key, val in raw_ep.items()
        if isinstance(key, str) and key in allowed
    }
    return filtered or None


def _resolve_train_params(session: Session, tree: TreeModel) -> dict[str, Any]:
    """Extract active training parameters with safe defaults."""
    cached = session._last_train_params or {}
    default_tt = (
        TargetType.BINARY
        if len(tree.class_labels) == 2
        else TargetType.CATEGORICAL
    )
    resolved_method = str(tree.method).strip().upper()
    return {
        "target_type": cached.get("target_type", default_tt),
        "min_parent_size": cached.get("min_parent_size", None),
        "min_child_size": cached.get("min_child_size", 5),
        "min_child_weight": cached.get("min_child_weight", None),
        "pd_floor": cached.get("pd_floor", 0.0005),
        "apply_jeffreys": bool(cached.get("apply_jeffreys", True)),
        "engine_params": _filter_inherited_engine_params(
            session, cached, resolved_method
        ),
    }


def _extract_engine_params_for_univariate(
    session: Session,
    method: str,
    params: Mapping[str, Any],
) -> dict[str, object] | None:
    """Resolve explicit or instance-derived engine kwargs (excluding intervals)."""
    from .engine_registry import get_engine_descriptor

    if params.get("engine_params") is not None:
        out = dict(params["engine_params"])
        out.pop("custom_intervals", None)
        return out or None

    last_engine = getattr(session, "_last_train_engine", None)
    if last_engine is None:
        return None
    target_method = str(method).strip().upper()
    cached_method = _resolve_cached_method(
        session, getattr(session, "_last_train_params", None) or {}
    )
    if cached_method and target_method != cached_method:
        return None
    try:
        desc = get_engine_descriptor(target_method)
        allowed = {pspec.name for pspec in desc.parameters}
    except (KeyError, ValueError):
        engine_cls = type(last_engine)
        allowed = _session_modeling._allowed_engine_param_keys(engine_cls)
    extracted: dict[str, object] = {}
    for key in sorted(allowed):
        if key == "custom_intervals":
            continue
        if hasattr(last_engine, key):
            val = getattr(last_engine, key)
            if not callable(val):
                extracted[key] = val
    return extracted or None


def _build_univariate_engine(
    session: Session,
    method: str,
    predictor: str,
    params: Mapping[str, Any],
) -> object:
    """Build an isolated engine for a single predictor, scoping CHAID intervals."""
    pred_intervals = (
        {predictor: session._custom_intervals[predictor]}
        if session._custom_intervals and predictor in session._custom_intervals
        else None
    )
    engine_kwargs = _extract_engine_params_for_univariate(session, method, params)
    return _session_modeling._resolve_engine(
        method,
        engine_params=engine_kwargs,
        custom_intervals=pred_intervals,
    )


def _make_univariate_builder(
    session: Session,
    method: str,
    class_labels: tuple[str, ...],
    predictor: str,
    params: Mapping[str, Any],
    *,
    max_depth: int,
    weights: np.ndarray | None,
) -> TreeBuilder:
    """Construct a governed TreeBuilder inheriting all parent session settings."""
    st = session._state
    engine = _build_univariate_engine(session, method, predictor, params)
    return TreeBuilder(
        engine,
        target_type=params["target_type"],
        target_class=st.target_class,
        class_labels=class_labels,
        max_depth=max_depth,
        min_parent_size=params.get("min_parent_size"),
        min_child_size=params["min_child_size"],
        min_child_weight=params["min_child_weight"],
        pd_floor=params["pd_floor"],
        apply_jeffreys=params["apply_jeffreys"],
        weights=weights,
        weight_col=session._w_col,
        population_col=st.population_col,
        population_ok_values=st.population_ok_values,
        seed=st.seed,
        logger=get_logger("builder"),
        validation_scheme=st.validation_scheme,
        train_frac=st.train_frac,
        cv_k=st.cv_k,
        stratify_by=st.stratify_by,
        binary_target_encoded=_is_non_01_binary(st),
    )


# ---------------------------------------------------------------------------
# Metric evaluation helpers (holdout, CV, and small-sample binary fallback)
# ---------------------------------------------------------------------------


def _binary_auc_ks_small(
    scores: np.ndarray,
    y_bin: np.ndarray,
    weights: np.ndarray | None,
) -> tuple[float | None, float | None, float | None]:
    """Compute exact weighted Wilcoxon-Mann-Whitney AUC/Gini and KS for N < 15."""
    s = np.asarray(scores, dtype=float)
    y = np.asarray(y_bin, dtype=int)
    w = np.ones(len(y), dtype=float) if weights is None else np.asarray(weights, dtype=float)
    pos = y == 1
    neg = y == 0
    w_pos = float(w[pos].sum())
    w_neg = float(w[neg].sum())
    if w_pos <= 0.0 or w_neg <= 0.0:
        return None, None, None

    s_pos = s[pos]
    s_neg = s[neg]
    wp = w[pos]
    wn = w[neg]
    diff = s_pos[:, None] - s_neg[None, :]
    pair_w = wp[:, None] * wn[None, :]
    auc = float(
        ((diff > 0.0).astype(float) + 0.5 * (diff == 0.0).astype(float))
        .__mul__(pair_w)
        .sum()
        / (w_pos * w_neg)
    )
    gini = 2.0 * auc - 1.0

    order = np.argsort(-s, kind="mergesort")
    ys = y[order]
    ps = s[order]
    ws = w[order]
    ends = np.flatnonzero(np.r_[ps[1:] != ps[:-1], True])
    tpr = np.cumsum(ys * ws)[ends] / w_pos
    fpr = np.cumsum((1 - ys) * ws)[ends] / w_neg
    ks = float(np.max(np.abs(tpr - fpr))) if ends.size else 0.0
    return auc, gini, ks


def _evaluate_univariate_metrics(
    session: Session,
    uni_tree: TreeModel,
    X_eval: pd.DataFrame,
    y_eval_raw: np.ndarray,
    w_eval: np.ndarray | None,
) -> tuple[float | None, float | None, float | None]:
    """Score ``uni_tree`` with unseen_policy='exclude' and return (auc, gini, ks)."""
    p_2d = predict_pd(uni_tree, X_eval, unseen_policy="exclude")
    valid = ~np.isnan(p_2d[:, 0])
    n_valid = int(valid.sum())
    if n_valid == 0:
        return None, 0.0, 0.0

    n_classes = len(uni_tree.class_labels)
    w_valid = None if w_eval is None else np.asarray(w_eval, dtype=float)[valid]
    if n_classes == 2:
        p_valid = p_2d[valid, 0]
        y_raw = np.asarray(y_eval_raw)[valid]
        if _is_non_01_binary(session._state):
            y_valid = y_raw.astype(int)
        else:
            tc = session._state.target_class
            y_valid = (
                (y_raw == tc).astype(int)
                if tc is not None and tc != 1
                else y_raw.astype(int)
            )
        n_pos = int(y_valid.sum())
        if n_pos == 0 or n_pos == n_valid:
            return None, 0.0, 0.0
        if n_valid < 15:
            return _binary_auc_ks_small(p_valid, y_valid, w_valid)
        n_groups = min(10, max(3, n_valid // 5))
        metrics = compute_oos_metrics(
            p_valid, y_valid, n_groups=n_groups, weights=w_valid
        )
        return metrics.auc, metrics.gini, metrics.ks

    # Multiclass (K >= 3): One-vs-Rest Gini/KS/AUC for chosen target_class (index 0, DEC-64).
    p_ovr = p_2d[valid, 0]
    y_internal = session._translate_y_to_internal(np.asarray(y_eval_raw)[valid])
    y_ovr = (y_internal == 0).astype(int)
    n_pos = int(y_ovr.sum())
    if n_pos == 0 or n_pos == n_valid:
        return None, 0.0, 0.0
    if n_valid < 15:
        return _binary_auc_ks_small(p_ovr, y_ovr, w_valid)
    n_groups = min(10, max(3, n_valid // 5))
    metrics = compute_oos_metrics(
        p_ovr, y_ovr, n_groups=n_groups, weights=w_valid
    )
    return metrics.auc, metrics.gini, metrics.ks


# ---------------------------------------------------------------------------
# Split geometry, readable summaries, bin labels, and monotonicity analysis
# ---------------------------------------------------------------------------


def _path_steps(model: TreeModel, leaf_id: int) -> list[tuple[TreeNode, int]]:
    """Return [(parent_node, branch_index), ...] from root to ``leaf_id``."""
    nodes_by_id = {int(nd.node_id): nd for nd in model.nodes}
    steps: list[tuple[TreeNode, int]] = []
    cur = int(leaf_id)
    visited: set[int] = set()
    while cur != model.root_id:
        if cur in visited:
            raise ValueError(
                f"[session] cycle detected in univariate tree at node {cur}"
            )
        visited.add(cur)
        nd = nodes_by_id[cur]
        pid = nd.parent_id
        if pid is None or pid not in nodes_by_id:
            raise ValueError(
                f"[session] invalid parent_id {pid!r} for node {cur}"
            )
        parent = nodes_by_id[pid]
        b_idx = tuple(parent.child_ids).index(cur)
        steps.append((parent, b_idx))
        cur = pid
    steps.reverse()
    return steps


def _tree_uses_numeric_splits(model: TreeModel) -> bool:
    """Return True when internal splits use numeric thresholds or CHAID bin_edges."""
    for nd in model.nodes:
        if not nd.is_leaf and nd.split is not None:
            if nd.split.threshold is not None or bool(nd.split.bin_edges):
                return True
            return False
    return False


def _leaf_numeric_interval(
    model: TreeModel, leaf_id: int
) -> tuple[float, bool, float, bool]:
    """Intersect root-to-leaf constraints into (lo, lo_inc, hi, hi_inc)."""
    lo = -math.inf
    lo_inc = False
    hi = math.inf
    hi_inc = False

    for parent, b_idx in _path_steps(model, leaf_id):
        sp = parent.split
        if sp is None:
            continue
        if sp.threshold is not None:
            t = float(sp.threshold)
            if b_idx == 0:
                if t < hi:
                    hi, hi_inc = t, True
                elif t == hi:
                    hi_inc = hi_inc and True
            elif b_idx == 1:
                if t > lo:
                    lo, lo_inc = t, False
                elif t == lo:
                    lo_inc = False
        elif sp.bin_edges:
            edges = tuple(float(e) for e in sp.bin_edges)
            merged = _merged_bin_branches(sp)
            if merged is not None:
                b_lo, b_hi = merged[b_idx]
            else:
                b_lo, b_hi = b_idx, b_idx
            if b_lo > 0:
                cand_lo = edges[b_lo - 1]
                if cand_lo > lo:
                    lo, lo_inc = cand_lo, False
                elif cand_lo == lo:
                    lo_inc = False
            if b_hi < len(edges):
                cand_hi = edges[b_hi]
                if cand_hi < hi:
                    hi, hi_inc = cand_hi, True
                elif cand_hi == hi:
                    hi_inc = hi_inc and True

    return lo, lo_inc, hi, hi_inc


def _format_interval(
    lo: float,
    lo_inc: bool,
    hi: float,
    hi_inc: bool,
    *,
    compact: bool = False,
) -> str:
    """Format a continuous domain interval without any bin_N labels."""
    lo_inf = not math.isfinite(lo)
    hi_inf = not math.isfinite(hi)
    if lo_inf and hi_inf:
        return "All"
    fmt = _format_bound_display if compact else _format_bound
    if lo_inf:
        op = "<=" if hi_inc else "<"
        return f"{op} {fmt(hi)}"
    if hi_inf:
        op = ">=" if lo_inc else ">"
        return f"{op} {fmt(lo)}"
    left_br = "[" if lo_inc else "("
    right_br = "]" if hi_inc else ")"
    return f"{left_br}{fmt(lo)}, {fmt(hi)}{right_br}"


def _leaf_category_values(model: TreeModel, leaf_id: int) -> list[object]:
    """Intersect categorical/ordinal branch value sets along root-to-leaf path."""
    active: list[object] | None = None
    for parent, b_idx in _path_steps(model, leaf_id):
        sp = parent.split
        if sp is None or sp.branches is None:
            continue
        branch_vals = [
            v.item() if isinstance(v, np.generic) else v
            for v in sp.branches[b_idx]
        ]
        if active is None:
            active = list(dict.fromkeys(branch_vals))
        else:
            branch_set = set(branch_vals)
            active = [v for v in active if v in branch_set]
    return _sort_categories(active or [])


def _extract_cut_points(
    model: TreeModel, predictor: str
) -> list[tuple[str, float]]:
    """Extract sorted unique numeric cut points (thresholds and CHAID edges)."""
    cuts: set[float] = set()
    for nd in model.nodes:
        if nd.is_leaf or nd.split is None:
            continue
        sp = nd.split
        if sp.threshold is not None:
            cuts.add(float(sp.threshold))
        elif sp.bin_edges:
            edges = tuple(float(e) for e in sp.bin_edges)
            merged = _merged_bin_branches(sp)
            if merged is not None:
                for _b_lo, b_hi in merged:
                    if b_hi < len(edges):
                        cuts.add(edges[b_hi])
            else:
                cuts.update(edges)
    return [(predictor, c) for c in sorted(cuts)]


def _ordinal_category_ranks(
    X_train: pd.DataFrame | None, predictor: str
) -> dict[object, int]:
    """Compute natural ascending ranks of observed ordinal categories on Training."""
    if X_train is None or predictor not in X_train.columns:
        return {}
    raw_uniques = X_train[predictor].dropna().unique().tolist()
    ordered = _sort_categories(raw_uniques)
    return {val: idx for idx, val in enumerate(ordered)}


def _ordered_leaves_and_descriptions(
    model: TreeModel,
    predictor: str,
    ptype: PredictorType,
    X_train: pd.DataFrame | None = None,
) -> tuple[list[TreeNode], dict[int, str], str]:
    """Order terminal leaves, build canonical bin_<p> labels, and split_summary."""
    leaves = [nd for nd in model.nodes if nd.is_leaf]
    if len(leaves) <= 1:
        if not leaves:
            return [], {}, "No split (0 leaves)"
        only = leaves[0]
        return (
            [only],
            {int(only.node_id): f"L1: {predictor} (All)"},
            "No split (1 leaf)",
        )

    if _tree_uses_numeric_splits(model):
        geom: list[tuple[float, float, int, TreeNode, str, str]] = []
        for lf in leaves:
            lo, lo_inc, hi, hi_inc = _leaf_numeric_interval(model, lf.node_id)
            interval_exact = _format_interval(lo, lo_inc, hi, hi_inc, compact=False)
            interval_disp = _format_interval(lo, lo_inc, hi, hi_inc, compact=True)
            geom.append((lo, hi, int(lf.node_id), lf, interval_exact, interval_disp))
        geom.sort(key=lambda item: (item[0], item[1], item[2]))
        ordered_leaves = [item[3] for item in geom]
        bin_labels: dict[int, str] = {}
        summary_parts: list[str] = []
        for rank, (_lo, _hi, nid, _lf, interval_exact, interval_disp) in enumerate(
            geom, start=1
        ):
            summary_parts.append(interval_disp)
            if interval_exact.startswith(("<", ">")):
                bin_labels[nid] = f"L{rank}: {predictor} {interval_exact}"
            elif interval_exact == "All":
                bin_labels[nid] = f"L{rank}: {predictor} (All)"
            else:
                bin_labels[nid] = f"L{rank}: {predictor} in {interval_exact}"
        return ordered_leaves, bin_labels, " | ".join(summary_parts)

    # Categorical or symbolic ordinal branch splits
    ord_ranks = (
        _ordinal_category_ranks(X_train, predictor)
        if ptype == PredictorType.ORDINAL
        else {}
    )
    cat_entries: list[tuple[int, int, TreeNode, list[object]]] = []
    for lf in leaves:
        cats = _leaf_category_values(model, lf.node_id)
        if ptype == PredictorType.ORDINAL and cats:
            min_rank = min(ord_ranks.get(c, 10**9) for c in cats)
        else:
            min_rank = int(lf.node_id)
        cat_entries.append((min_rank, int(lf.node_id), lf, cats))
    cat_entries.sort(key=lambda item: (item[0], item[1]))

    ordered_leaves = [item[2] for item in cat_entries]
    bin_labels = {}
    summary_parts = []
    for rank, (_r, nid, _lf, cats) in enumerate(cat_entries, start=1):
        cats_str = _format_category_set(cats, max_items=_MAX_CATEGORY_DISPLAY)
        summary_parts.append(f"L{rank}: {{{cats_str}}}")
        bin_labels[nid] = f"L{rank}: {predictor} in {{{cats_str}}}"
    return ordered_leaves, bin_labels, " | ".join(summary_parts)


def _compute_monotonicity_flag(
    model: TreeModel,
    ptype: PredictorType,
    ordered_leaves: Sequence[TreeNode],
) -> str:
    """Compute deterministic monotonicity flag over domain-ordered leaves."""
    if len(ordered_leaves) <= 1:
        return "SINGLE_LEAF"
    if len(model.class_labels) != 2 or ptype == PredictorType.NOMINAL:
        return "NOT_APPLICABLE"

    p_vals = [float(lf.pd_final[0]) for lf in ordered_leaves]
    if max(p_vals) - min(p_vals) <= _MONOTONICITY_EPS:
        return "FLAT"
    is_inc = all(
        p_vals[i + 1] >= p_vals[i] - _MONOTONICITY_EPS
        for i in range(len(p_vals) - 1)
    ) and (p_vals[-1] > p_vals[0] + _MONOTONICITY_EPS)
    if is_inc:
        return "MONOTONIC_INC"
    is_dec = all(
        p_vals[i + 1] <= p_vals[i] + _MONOTONICITY_EPS
        for i in range(len(p_vals) - 1)
    ) and (p_vals[0] > p_vals[-1] + _MONOTONICITY_EPS)
    if is_dec:
        return "MONOTONIC_DEC"
    return "NON_MONOTONIC"


# ---------------------------------------------------------------------------
# DEC-56: Persistent catalog & multi-scheme massive univariate tree fitting
# ---------------------------------------------------------------------------


def get_univariate_model(session: Session, predictor: str) -> TreeModel:
    """Return the persisted univariate TreeModel for ``predictor``."""
    if not isinstance(predictor, str) or not predictor:
        raise ValueError(
            f"[session] predictor must be a non-empty string (received: {predictor!r})"
        )
    models = session._univariate_models
    if predictor not in models:
        raise KeyError(
            f"[session] no persisted univariate model for predictor {predictor!r}; "
            "run get_univariate_trees() first"
        )
    return models[predictor]


def _fit_univariate_catalog(
    source_session: Session,
    *,
    method: str,
    class_labels: tuple[str, ...],
    params: Mapping[str, Any],
    max_depth: int,
    predictors: Sequence[str] | None,
    parent_fingerprint: str,
    target_session: Session,
    study_session: Session | None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> list[dict[str, Any]]:
    """Core leak-free univariate fitting engine shared by trained and study modes."""
    st = source_session._state
    if st.spec is None:
        raise RuntimeError("[session] univariate fitting called without spec")
    if source_session._X_train is None or source_session._y_train is None:
        raise RuntimeError(
            "[session] univariate fitting called without training cache"
        )
    if progress_callback is not None and not callable(progress_callback):
        raise ValueError(
            f"[session] progress_callback must be callable or None "
            f"(received: {progress_callback!r})"
        )
    if cancel_check is not None and not callable(cancel_check):
        raise ValueError(
            f"[session] cancel_check must be callable or None "
            f"(received: {cancel_check!r})"
        )

    depth_limit = _validate_non_bool_int(
        "max_depth", max_depth, min_val=1, max_val=20
    )
    spec_dict = dict(st.spec)
    selected_predictors = _validate_predictor_list(predictors, spec_dict)

    if cancel_check is not None and cancel_check():
        raise UnivariateCancelledError(
            "[session] univariate screening cancelled"
        )

    scheme = st.validation_scheme
    if scheme == "holdout":
        if source_session._X_test is None or source_session._y_test is None:
            raise RuntimeError(
                "[session] univariate fitting without test cache"
            )
        eval_basis = "oos"
        validation_warning: str | None = None
    elif scheme == "cv":
        if (
            source_session._df is None
            or st.target is None
            or not st.cv_folds
        ):
            raise RuntimeError(
                "[session] univariate fitting without CV fold configuration"
            )
        eval_basis = "cv_kfold"
        validation_warning = None
    elif scheme == "none":
        eval_basis = "in_sample"
        validation_warning = _UNVALIDATED_IN_SAMPLE_WARNING
    else:
        raise ValueError(
            f"[session] unsupported validation_scheme: {scheme!r}"
        )

    is_unvalidated = eval_basis == "in_sample"
    governance_mode = classify_governance_mode(
        bool(params["apply_jeffreys"]), params["pd_floor"]
    )
    is_binary = len(class_labels) == 2

    w_full: np.ndarray | None = None
    if (
        scheme == "cv"
        and source_session._w_col is not None
        and source_session._df is not None
    ):
        w_full = source_session._df[source_session._w_col].to_numpy(dtype=float)

    new_models: dict[str, TreeModel] = {}
    results: list[dict[str, Any]] = []
    total_predictors = len(selected_predictors)

    for pred_idx, predictor in enumerate(selected_predictors, start=1):
        if cancel_check is not None and cancel_check():
            raise UnivariateCancelledError(
                "[session] univariate screening cancelled"
            )
        if progress_callback is not None:
            progress_callback(pred_idx, total_predictors, predictor)
        ptype = spec_dict[predictor]
        try:
            # 1. Fit canonical inspectable/exportable univariate tree on Training.
            canonical_builder = _make_univariate_builder(
                source_session,
                method,
                class_labels,
                predictor,
                params,
                max_depth=depth_limit,
                weights=source_session._w_train,
            )
            uni_tree = canonical_builder.build(
                source_session._X_train,
                source_session._y_train,
                {predictor: ptype},
            )
            leaves = [nd for nd in uni_tree.nodes if nd.is_leaf]
            n_leaves = len(leaves)
            max_depth_actual = max(
                (int(nd.depth) for nd in uni_tree.nodes), default=0
            )

            ordered_leaves, _bin_labels, split_summary = (
                _ordered_leaves_and_descriptions(
                    uni_tree, predictor, ptype, source_session._X_train
                )
            )
            mono_flag = _compute_monotonicity_flag(
                uni_tree, ptype, ordered_leaves
            )
            cuts = _extract_cut_points(uni_tree, predictor)

            # 2. Evaluate metrics strictly according to active validation scheme.
            gini_std: float | None = None
            ks_std: float | None = None

            if scheme == "holdout":
                auc_val, gini_val, ks_val = _evaluate_univariate_metrics(
                    source_session,
                    uni_tree,
                    source_session._X_test,
                    source_session._y_test,
                    source_session._w_test,
                )
            elif scheme == "none":
                y_tr_arr = source_session._y_train.to_numpy()
                auc_val, gini_val, ks_val = _evaluate_univariate_metrics(
                    source_session,
                    uni_tree,
                    source_session._X_train,
                    y_tr_arr,
                    source_session._w_train,
                )
            else:
                # Zero-leakage K-Fold CV: fresh TrainOnlyImputer per fold.
                fold_aucs: list[float] = []
                fold_ginis: list[float] = []
                fold_kss: list[float] = []
                df = source_session._df
                target_col = st.target
                if df is None or target_col is None:
                    raise RuntimeError(
                        "[session] missing dataset/target during CV univariate fit"
                    )
                for tr_idx, val_idx in st.cv_folds:
                    if cancel_check is not None and cancel_check():
                        raise UnivariateCancelledError(
                            "[session] univariate screening cancelled"
                        )
                    idx_tr = np.asarray(tr_idx, dtype=int)
                    idx_val = np.asarray(val_idx, dtype=int)
                    X_tr_raw = df[[predictor]].iloc[idx_tr].reset_index(drop=True)
                    X_val_raw = df[[predictor]].iloc[idx_val].reset_index(drop=True)
                    y_tr = source_session._coerce_target_series(
                        df[target_col].iloc[idx_tr]
                    ).reset_index(drop=True)
                    y_val = source_session._coerce_target_series(
                        df[target_col].iloc[idx_val]
                    ).to_numpy()
                    w_tr = None if w_full is None else w_full[idx_tr]
                    w_val = None if w_full is None else w_full[idx_val]

                    fold_imp = TrainOnlyImputer(logger=get_logger("imputation"))
                    fold_imp.fit(X_tr_raw, {predictor: ptype})
                    X_tr_imp = fold_imp.transform(X_tr_raw)
                    X_val_imp = fold_imp.transform(X_val_raw)

                    fold_builder = _make_univariate_builder(
                        source_session,
                        method,
                        class_labels,
                        predictor,
                        params,
                        max_depth=depth_limit,
                        weights=w_tr,
                    )
                    fold_tree = fold_builder.build(
                        X_tr_imp, y_tr, {predictor: ptype}
                    )
                    f_auc, f_gini, f_ks = _evaluate_univariate_metrics(
                        source_session, fold_tree, X_val_imp, y_val, w_val
                    )
                    if f_auc is not None and math.isfinite(f_auc):
                        fold_aucs.append(float(f_auc))
                    if f_gini is not None and math.isfinite(f_gini):
                        fold_ginis.append(float(f_gini))
                    if f_ks is not None and math.isfinite(f_ks):
                        fold_kss.append(float(f_ks))

                auc_val = float(np.mean(fold_aucs)) if fold_aucs else None
                gini_val = float(np.mean(fold_ginis)) if fold_ginis else 0.0
                gini_std = float(np.std(fold_ginis, ddof=0)) if fold_ginis else 0.0
                ks_val = float(np.mean(fold_kss)) if fold_kss else 0.0
                ks_std = float(np.std(fold_kss, ddof=0)) if fold_kss else 0.0

            if n_leaves == 1:
                status = "no_split"
                gini_out = 0.0
                ks_out = 0.0
                auc_out: float | None = 0.5 if is_binary else None
                if eval_basis == "cv_kfold":
                    gini_std = 0.0
                    ks_std = 0.0
            else:
                status = "ok"
                gini_out = (
                    float(gini_val)
                    if gini_val is not None and math.isfinite(gini_val)
                    else 0.0
                )
                ks_out = (
                    float(ks_val)
                    if ks_val is not None and math.isfinite(ks_val)
                    else 0.0
                )
                auc_out = (
                    float(auc_val)
                    if auc_val is not None and math.isfinite(auc_val)
                    else None
                )

            new_models[predictor] = uni_tree
            results.append(
                {
                    "predictor": predictor,
                    "predictor_type": ptype.name,
                    "gini": gini_out,
                    "ks": ks_out,
                    "auc": auc_out,
                    "gini_std": gini_std,
                    "ks_std": ks_std,
                    "n_leaves": n_leaves,
                    "max_depth_actual": max_depth_actual,
                    "cut_points": cuts,
                    "split_summary": split_summary,
                    "monotonicity_flag": mono_flag,
                    "eval_basis": eval_basis,
                    "is_unvalidated": is_unvalidated,
                    "validation_warning": validation_warning,
                    "governance_mode": governance_mode,
                    "params_fingerprint": str(uni_tree.params_fingerprint),
                    "status": status,
                }
            )
        except UnivariateCancelledError:
            raise
        except Exception as exc:
            sanitized = _sanitize_comment(str(exc))
            target_session._log.warning(
                "[session] Failed to fit univariate tree for %s: %s",
                predictor,
                sanitized,
            )
            results.append(
                {
                    "predictor": predictor,
                    "predictor_type": ptype.name,
                    "gini": 0.0,
                    "ks": 0.0,
                    "auc": None,
                    "gini_std": None,
                    "ks_std": None,
                    "n_leaves": 0,
                    "max_depth_actual": 0,
                    "cut_points": [],
                    "split_summary": "",
                    "monotonicity_flag": "NOT_APPLICABLE",
                    "eval_basis": eval_basis,
                    "is_unvalidated": is_unvalidated,
                    "validation_warning": validation_warning,
                    "governance_mode": governance_mode,
                    "params_fingerprint": "",
                    "status": "error",
                    "error_detail": sanitized,
                }
            )

    # Atomic catalog commit after all predictor iterations complete.
    target_session._univariate_models = new_models
    target_session._univariate_study_session = study_session
    target_session._univariate_meta = {
        "method": str(method),
        "class_labels": tuple(str(lbl) for lbl in class_labels),
        "class_labels_map": (
            dict(study_session._state.class_labels)
            if study_session is not None
            else dict(st.class_labels)
        ),
        "target_class": (
            study_session._state.target_class
            if study_session is not None
            else st.target_class
        ),
        "target_label": str(class_labels[0]) if class_labels else "",
        "train_params": dict(params),
        "max_depth": depth_limit,
        "eval_basis": eval_basis,
        "is_unvalidated": is_unvalidated,
        "validation_scheme": scheme,
        "validation_warning": validation_warning,
        "governance_mode": governance_mode,
        "parent_fingerprint": str(parent_fingerprint),
        "predictors": tuple(selected_predictors),
        "rows": copy.deepcopy(results),
        "utc_timestamp": _utc_now_iso(),
    }
    return results


def get_univariate_trees(
    session: Session,
    max_depth: int = 3,
    *,
    predictors: Sequence[str] | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> list[dict[str, Any]]:
    """Fit one governed univariate tree per predictor across holdout, CV, or none."""
    tree = session.active_tree
    if tree is None:
        raise ValueError(
            "[session] get_univariate_trees requires a trained model"
        )
    params = _resolve_train_params(session, tree)
    return _fit_univariate_catalog(
        session,
        method=str(tree.method),
        class_labels=tuple(str(lbl) for lbl in tree.class_labels),
        params=params,
        max_depth=max_depth,
        predictors=predictors,
        parent_fingerprint=str(tree.params_fingerprint),
        target_session=session,
        study_session=None,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )


def _resolve_study_governance(
    session: Session,
    *,
    governance_mode: str | None,
    apply_jeffreys: bool | None,
    pd_floor: float | None,
    n_classes: int | None = None,
) -> tuple[bool, float | None]:
    """Resolve and validate governance parameters for run_univariate_study."""
    if apply_jeffreys is not None and not isinstance(apply_jeffreys, bool):
        raise ValueError(
            f"[session] apply_jeffreys must be a boolean or None "
            f"(received: {apply_jeffreys!r})"
        )
    max_floor = (
        1.0 / float(n_classes)
        if n_classes is not None and n_classes >= 2
        else 0.5
    )
    if pd_floor is not None:
        if isinstance(pd_floor, (bool, np.bool_)) or not isinstance(
            pd_floor, (int, float, np.integer, np.floating)
        ):
            raise ValueError(
                f"[session] pd_floor must be a finite float in [0, {max_floor:.6g}) "
                f"(received: {pd_floor!r})"
            )
        pd_floor = float(pd_floor)
        if not math.isfinite(pd_floor) or not (0.0 <= pd_floor < max_floor):
            raise ValueError(
                f"[session] pd_floor must be finite in [0, {max_floor:.6g}) "
                f"(received: {pd_floor!r})"
            )

    if governance_mode is not None:
        if not isinstance(governance_mode, str) or not governance_mode.strip():
            raise ValueError(
                f"[session] invalid governance_mode: {governance_mode!r} "
                "(valid: 'banking', 'research', 'custom')"
            )
        gov_norm = governance_mode.strip().lower()
        if gov_norm == "banking":
            if apply_jeffreys is False:
                raise ValueError(
                    "[session] BANKING governance_mode requires apply_jeffreys=True "
                    "(fail-closed BCBS CRE 32.4)"
                )
            if pd_floor is not None and pd_floor < BASEL_PD_FLOOR_MIN:
                raise ValueError(
                    f"[session] BANKING governance_mode requires pd_floor >= "
                    f"{BASEL_PD_FLOOR_MIN} (received: {pd_floor})"
                )
            return True, (BASEL_PD_FLOOR_MIN if pd_floor is None else pd_floor)
        if gov_norm == "research":
            if apply_jeffreys is True or pd_floor is not None:
                raise ValueError(
                    "[session] RESEARCH governance_mode requires apply_jeffreys=False "
                    "and pd_floor=None; use governance_mode='custom' for overrides"
                )
            return False, None
        if gov_norm == "custom":
            if apply_jeffreys is None:
                raise ValueError(
                    "[session] CUSTOM governance_mode requires explicit apply_jeffreys"
                )
            resolved_mode = classify_governance_mode(apply_jeffreys, pd_floor)
            if resolved_mode != "CUSTOM":
                raise ValueError(
                    f"[session] CUSTOM governance_mode parameters resolve to "
                    f"{resolved_mode}; pass governance_mode={resolved_mode.lower()!r} "
                    "explicitly"
                )
            return apply_jeffreys, pd_floor
        raise ValueError(
            f"[session] invalid governance_mode: {governance_mode!r} "
            "(valid: 'banking', 'research', 'custom')"
        )

    cached = session._last_train_params
    if cached is not None:
        eff_j = (
            bool(cached.get("apply_jeffreys", True))
            if apply_jeffreys is None
            else apply_jeffreys
        )
        eff_floor = (
            cached.get("pd_floor", BASEL_PD_FLOOR_MIN)
            if pd_floor is None
            else pd_floor
        )
        if eff_floor is not None and not (0.0 <= float(eff_floor) < max_floor):
            raise ValueError(
                f"[session] pd_floor must be finite in [0, {max_floor:.6g}) "
                f"(received: {eff_floor!r})"
            )
        return eff_j, eff_floor

    eff_j = True if apply_jeffreys is None else apply_jeffreys
    eff_floor = BASEL_PD_FLOOR_MIN if pd_floor is None else pd_floor
    return eff_j, eff_floor


def _resolve_study_class_labels(
    session: Session,
    ordered_classes: Sequence[Any],
    *,
    class_labels: Mapping[object, str] | None,
    existing_labels: Mapping[Any, str] | None,
) -> dict[Any, str]:
    """Validate and normalize full target class_labels mapping against observed classes."""
    resolved: dict[Any, str] = {c: str(c) for c in ordered_classes}
    if existing_labels:
        for c in ordered_classes:
            if c in existing_labels and str(existing_labels[c]).strip():
                resolved[c] = str(existing_labels[c]).strip()

    if class_labels is None:
        return resolved

    if not isinstance(class_labels, Mapping):
        raise ValueError(
            f"[session] class_labels must be a mapping or None "
            f"(received: {class_labels!r})"
        )
    by_str: dict[str, list[Any]] = {}
    for c in ordered_classes:
        by_str.setdefault(str(c), []).append(c)

    for raw_k, raw_v in class_labels.items():
        if not isinstance(raw_v, str):
            raise ValueError(
                f"[session] class_labels[{raw_k!r}] must be a string "
                f"(received: {raw_v!r})"
            )
        native_k = session._cell_native(raw_k)
        matched: Any | None = None
        if native_k in resolved:
            matched = native_k
        else:
            cands = by_str.get(str(raw_k), [])
            if len(cands) == 1:
                matched = cands[0]
        if matched is None:
            raise ValueError(
                f"[session] class_labels contains unobserved class key: "
                f"{raw_k!r} (observed: {list(ordered_classes)!r})"
            )
        cleaned = raw_v.strip()
        resolved[matched] = cleaned if cleaned else str(matched)

    return resolved


def run_univariate_study(
    session: Session,
    *,
    target_col: str | None = None,
    target_class: object | None = None,
    target_label: str | None = None,
    class_labels: Mapping[object, str] | None = None,
    predictors: Sequence[str] | None = None,
    spec: Mapping[str, PredictorType] | None = None,
    method: str | None = None,
    max_depth: int = 3,
    min_parent_size: int | None = None,
    min_child_size: int | None = None,
    min_child_weight: float | None = None,
    validation_scheme: str | None = None,
    train_frac: float | None = None,
    cv_k: int | None = None,
    seed: int | None = None,
    governance_mode: str | None = None,
    pd_floor: float | None = None,
    apply_jeffreys: bool | None = None,
    weight_col: str | None = None,
    population_col: str | None = None,
    population_ok_values: Sequence[str] | None = None,
    engine_params: Mapping[str, object] | None = None,
    intervals: Mapping[str, Sequence[float]] | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> list[dict[str, Any]]:
    """Run an autonomous project-level univariate screening study from DATA_LOADED.

    Operates directly on a loaded dataset without requiring or mutating an
    existing multivariate tree. Automatically inherits active session settings
    when called on an already-configured or trained Session (DEC-59, DEC-63).
    """
    from .session_state import FlowState, Session, SessionState

    if session._df is None:
        raise ValueError(
            "[session] run_univariate_study requires a loaded dataset "
            "(state >= DATA_LOADED)"
        )
    if progress_callback is not None and not callable(progress_callback):
        raise ValueError(
            f"[session] progress_callback must be callable or None "
            f"(received: {progress_callback!r})"
        )
    if cancel_check is not None and not callable(cancel_check):
        raise ValueError(
            f"[session] cancel_check must be callable or None "
            f"(received: {cancel_check!r})"
        )
    if cancel_check is not None and cancel_check():
        raise UnivariateCancelledError(
            "[session] univariate screening cancelled"
        )

    df = session._df
    st = session._state
    active_tree = session.active_tree
    depth_limit = _validate_non_bool_int(
        "max_depth", max_depth, min_val=1, max_val=20
    )

    resolved_target = target_col if target_col is not None else st.target
    if not isinstance(resolved_target, str) or not resolved_target.strip():
        raise ValueError(
            "[session] run_univariate_study requires target_col when session "
            "has no active target"
        )
    if resolved_target not in df.columns:
        raise ValueError(
            f"[session] target_col {resolved_target!r} not found in dataset"
        )

    same_target_as_session = st.target == resolved_target
    resolved_weight_col = (
        weight_col
        if weight_col is not None
        else (session._w_col if same_target_as_session else None)
    )
    resolved_pop_col = (
        population_col
        if population_col is not None
        else (st.population_col if same_target_as_session else None)
    )
    resolved_pop_ok: tuple[str, ...] | None
    if population_ok_values is not None:
        resolved_pop_ok = tuple(str(v) for v in population_ok_values)
    elif same_target_as_session and st.population_ok_values:
        resolved_pop_ok = st.population_ok_values
    else:
        resolved_pop_ok = None

    if target_label is not None and not isinstance(target_label, str):
        raise ValueError(
            f"[session] target_label must be a string or None "
            f"(received: {target_label!r})"
        )

    # Resolve observed target classes and canonical target_class / class_labels.
    raw_uniques = df[resolved_target].dropna().unique().tolist()
    native_uniques = [session._cell_native(v) for v in raw_uniques]
    ordered_classes = _sort_categories(native_uniques)
    if len(ordered_classes) < 2:
        raise ValueError(
            f"[session] target_col {resolved_target!r} must have at least "
            f"2 non-null classes (found: {len(ordered_classes)})"
        )

    if target_class is not None:
        resolved_tc: Any = session._cell_native(target_class)
    elif (
        same_target_as_session
        and st.target_class is not None
        and st.target_class in ordered_classes
    ):
        resolved_tc = st.target_class
    elif len(ordered_classes) == 2 and set(ordered_classes) == {0, 1}:
        resolved_tc = 1
    else:
        resolved_tc = ordered_classes[-1]

    existing_labels = (
        dict(st.class_labels)
        if same_target_as_session and st.class_labels
        else None
    )
    resolved_labels = _resolve_study_class_labels(
        session,
        ordered_classes,
        class_labels=class_labels,
        existing_labels=existing_labels,
    )

    if target_label is not None:
        cleaned_target_label = target_label.strip()
        if cleaned_target_label:
            resolved_labels[resolved_tc] = cleaned_target_label

    # Resolve candidate predictors & spec (excluding target, weight, population).
    reserved = {resolved_target}
    if resolved_weight_col is not None:
        reserved.add(resolved_weight_col)
    if resolved_pop_col is not None:
        reserved.add(resolved_pop_col)

    if spec is not None and predictors is not None:
        raise ValueError(
            "[session] run_univariate_study: specify either spec or predictors, "
            "not both"
        )
    if spec is not None:
        if not isinstance(spec, Mapping) or len(spec) == 0:
            raise ValueError("[session] spec must be a non-empty mapping")
        resolved_spec: dict[str, PredictorType] = {}
        for col, ptype in spec.items():
            if col not in df.columns:
                raise ValueError(
                    f"[session] spec predictor {col!r} not found in dataset"
                )
            if col in reserved:
                raise ValueError(
                    f"[session] spec predictor {col!r} conflicts with reserved "
                    "target/weight/population column"
                )
            resolved_spec[str(col)] = ptype
    elif predictors is not None:
        if isinstance(predictors, (str, bytes)) or not isinstance(
            predictors, Sequence
        ):
            raise ValueError(
                "[session] predictors must be a non-empty sequence of column names"
            )
        if len(predictors) == 0:
            raise ValueError("[session] predictors must be non-empty")
        existing_spec = (
            dict(st.spec)
            if same_target_as_session and st.spec is not None
            else {}
        )
        resolved_spec = {}
        for col in predictors:
            if not isinstance(col, str) or not col:
                raise ValueError(
                    f"[session] predictors entries must be non-empty strings "
                    f"(received: {col!r})"
                )
            if col in resolved_spec:
                raise ValueError(
                    f"[session] duplicate predictor in predictors: {col!r}"
                )
            if col not in df.columns:
                raise ValueError(
                    f"[session] predictor {col!r} not found in dataset"
                )
            if col in reserved:
                raise ValueError(
                    f"[session] predictor {col!r} conflicts with reserved "
                    "target/weight/population column"
                )
            resolved_spec[col] = existing_spec.get(col, _infer_column(df[col]))
    elif (
        same_target_as_session
        and st.spec is not None
        and resolved_weight_col == session._w_col
        and resolved_pop_col == st.population_col
    ):
        resolved_spec = {
            str(p): pt for p, pt in st.spec if str(p) not in reserved
        }
    else:
        resolved_spec = {
            str(col): _infer_column(df[col])
            for col in df.columns
            if str(col) not in reserved
        }

    if not resolved_spec:
        raise ValueError(
            "[session] no eligible candidate predictors found for univariate study"
        )

    # Resolve engine method.
    raw_method = (
        method
        if method is not None
        else (str(active_tree.method) if active_tree is not None else "CRT")
    )
    if not isinstance(raw_method, str) or not raw_method.strip():
        raise ValueError(
            f"[session] invalid method {raw_method!r} (valid: {_VALID_METHODS!r})"
        )
    resolved_method = raw_method.strip().upper()
    if resolved_method not in _VALID_METHODS:
        raise ValueError(
            f"[session] invalid method {raw_method!r} (valid: {_VALID_METHODS!r})"
        )

    # Resolve validation scheme and partition parameters.
    has_partition = bool(st.train_idx is not None or st.cv_folds)
    raw_scheme = (
        validation_scheme
        if validation_scheme is not None
        else (st.validation_scheme if has_partition else "holdout")
    )
    if not isinstance(raw_scheme, str) or not raw_scheme.strip():
        raise ValueError(
            f"[session] invalid validation_scheme {raw_scheme!r} "
            "(valid: 'holdout', 'cv', 'none')"
        )
    resolved_scheme = raw_scheme.strip().lower()
    if resolved_scheme not in ("holdout", "cv", "none"):
        raise ValueError(
            f"[session] invalid validation_scheme {raw_scheme!r} "
            "(valid: 'holdout', 'cv', 'none')"
        )

    resolved_seed = _validate_non_bool_int(
        "seed",
        seed if seed is not None else (42 if st.seed is None else st.seed),
    )
    resolved_cv_k = _validate_non_bool_int(
        "cv_k",
        cv_k if cv_k is not None else (5 if st.cv_k is None else st.cv_k),
        min_val=2,
        max_val=50,
    )
    raw_tf = (
        train_frac
        if train_frac is not None
        else (0.7 if st.train_frac is None else float(st.train_frac))
    )
    if resolved_scheme == "holdout":
        if isinstance(raw_tf, (bool, np.bool_)) or not isinstance(
            raw_tf, (int, float, np.integer, np.floating)
        ):
            raise ValueError(
                f"[session] train_frac must be a finite float in (0, 1) "
                f"(received: {raw_tf!r})"
            )
        resolved_tf = float(raw_tf)
        if not math.isfinite(resolved_tf) or not (0.0 < resolved_tf < 1.0):
            raise ValueError(
                f"[session] train_frac must be strictly in (0, 1) "
                f"(received: {raw_tf!r})"
            )
    else:
        resolved_tf = 1.0 if resolved_scheme == "none" else float(raw_tf)

    resolved_jeffreys, resolved_pd_floor = _resolve_study_governance(
        session,
        governance_mode=governance_mode,
        apply_jeffreys=apply_jeffreys,
        pd_floor=pd_floor,
        n_classes=len(ordered_classes),
    )

    resolved_intervals: Mapping[str, Sequence[float]] | None
    if intervals is not None:
        resolved_intervals = intervals
    elif session._custom_intervals:
        scoped = {
            p: session._custom_intervals[p]
            for p in resolved_spec
            if p in session._custom_intervals
        }
        resolved_intervals = scoped or None
    else:
        resolved_intervals = None

    # Build isolated study Session sharing read-only DataFrame (zero parent mutation).
    study = Session(logger=session._log)
    study._df = df
    study._state = SessionState(
        state=FlowState.DATA_LOADED,
        csv_path=st.csv_path,
        n_rows=st.n_rows,
        n_cols=st.n_cols,
        event_log=(
            "init/state=EMPTY",
            f"load_dataset:{os.path.basename(st.csv_path or 'shared_df')}"
            f"|rows={st.n_rows}|cols={st.n_cols}",
        ),
    )

    study.fix_spec(
        target=resolved_target,
        spec=resolved_spec,
        target_class=resolved_tc,
        class_labels=resolved_labels,
        weight_col=resolved_weight_col,
        population_col=resolved_pop_col,
        population_ok_values=resolved_pop_ok,
        cost_matrix=(st.cost_matrix or None) if same_target_as_session else None,
        intervals=resolved_intervals,
    )
    study.partition(
        train_frac=resolved_tf,
        seed=resolved_seed,
        scheme=resolved_scheme,
        k=resolved_cv_k,
    )

    study_st = study._state
    cached = session._last_train_params or {}
    if min_child_size is not None:
        resolved_min_child = _validate_non_bool_int(
            "min_child_size", min_child_size, min_val=1
        )
    elif "min_child_size" in cached and cached["min_child_size"] is not None:
        resolved_min_child = int(cached["min_child_size"])
    else:
        n_tr = len(study._X_train) if study._X_train is not None else 0
        resolved_min_child = max(5, min(50, n_tr // 10))

    resolved_min_parent = (
        _validate_non_bool_int("min_parent_size", min_parent_size, min_val=2)
        if min_parent_size is not None
        else cached.get("min_parent_size", None)
    )
    resolved_min_weight = (
        min_child_weight
        if min_child_weight is not None
        else cached.get("min_child_weight", None)
    )
    resolved_engine_params = (
        dict(engine_params)
        if engine_params is not None
        else _filter_inherited_engine_params(session, cached, resolved_method)
    )

    labels_map = dict(study_st.class_labels)
    tc_val = study_st.target_class
    target_label = labels_map[tc_val]
    rest = tuple(
        labels_map[c] for c in sorted(c for c in labels_map if c != tc_val)
    )
    class_labels_canonical = tuple(str(lbl) for lbl in ((target_label,) + rest))
    resolved_target_type = (
        TargetType.BINARY
        if len(study_st.target_classes) == 2
        else TargetType.CATEGORICAL
    )

    study_params: dict[str, Any] = {
        "method": resolved_method,
        "target_type": resolved_target_type,
        "max_depth": depth_limit,
        "min_parent_size": resolved_min_parent,
        "min_child_size": resolved_min_child,
        "min_child_weight": resolved_min_weight,
        "pd_floor": resolved_pd_floor,
        "apply_jeffreys": resolved_jeffreys,
        "engine_params": resolved_engine_params,
    }
    study._last_train_params = dict(study_params)

    parent_fp = (
        str(active_tree.params_fingerprint)
        if active_tree is not None
        else "autonomous_study"
    )
    return _fit_univariate_catalog(
        study,
        method=resolved_method,
        class_labels=class_labels_canonical,
        params=study_params,
        max_depth=depth_limit,
        predictors=None,
        parent_fingerprint=parent_fp,
        target_session=session,
        study_session=study,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )


# ---------------------------------------------------------------------------
# DEC-57: Standalone univariate child Session factory
# ---------------------------------------------------------------------------


def create_univariate_child_session(
    session: Session,
    predictor: str,
    *,
    max_depth: int | None = None,
) -> Session:
    """Materialize a standalone Session for one univariate predictor.

    Shares the read-only DataFrame reference without re-reading CSV from disk,
    leaves the parent Session 100% immutable, stamps immutable UNIVARIATE scope
    provenance (DEC-60), and guarantees bit-exact ``params_fingerprint`` parity
    with the univariate catalog model (DEC-57).
    """
    from .session_state import FlowState, Session, SessionState

    study_src = session._univariate_study_session
    tree = session.active_tree
    if tree is None and study_src is None:
        raise ValueError(
            "[session] create_univariate_child_session requires a trained model "
            "or a completed univariate study"
        )
    if not isinstance(predictor, str) or not predictor:
        raise ValueError(
            f"[session] predictor must be a non-empty string (received: {predictor!r})"
        )

    use_study = study_src is not None and (
        tree is None or predictor in session._univariate_models
    )
    src = study_src if use_study else session
    st = src._state
    if (
        src._df is None
        or st.spec is None
        or st.target is None
        or st.target_class is None
    ):
        raise RuntimeError(
            "[session] create_univariate_child_session called on incomplete session"
        )
    spec_dict = dict(st.spec)
    if predictor not in spec_dict:
        raise ValueError(
            f"[session] predictor {predictor!r} is not in the active session spec"
        )

    if max_depth is not None:
        resolved_depth = _validate_non_bool_int(
            "max_depth", max_depth, min_val=1, max_val=20
        )
    elif (
        session._univariate_meta is not None
        and predictor in session._univariate_models
    ):
        resolved_depth = int(session._univariate_meta["max_depth"])
    else:
        resolved_depth = 3

    meta = session._univariate_meta
    if use_study and meta is not None and meta.get("method"):
        method_name = str(meta["method"])
        params = dict(meta.get("train_params") or src._last_train_params or {})
    elif tree is not None:
        method_name = str(tree.method)
        params = _resolve_train_params(src, tree)
    else:
        raise RuntimeError(
            "[session] create_univariate_child_session could not resolve method"
        )

    engine_kwargs = _extract_engine_params_for_univariate(src, method_name, params)
    pred_intervals = (
        {predictor: src._custom_intervals[predictor]}
        if src._custom_intervals and predictor in src._custom_intervals
        else None
    )

    child = Session(logger=session._log)
    # Attach read-only dataset reference directly (no disk re-read, no parent mutation).
    # Stamp immutable UNIVARIATE scope provenance (DEC-60) preserved across _commit().
    child._df = src._df
    child._state = SessionState(
        state=FlowState.DATA_LOADED,
        csv_path=st.csv_path,
        n_rows=st.n_rows,
        n_cols=st.n_cols,
        model_scope="UNIVARIATE",
        univariate_predictor=predictor,
        event_log=(
            "init/state=EMPTY",
            f"load_dataset:{os.path.basename(st.csv_path or 'shared_df')}"
            f"|rows={st.n_rows}|cols={st.n_cols}",
        ),
    )

    child.fix_spec(
        target=st.target,
        spec={predictor: spec_dict[predictor]},
        target_class=st.target_class,
        class_labels=dict(st.class_labels),
        weight_col=src._w_col,
        population_col=st.population_col,
        population_ok_values=st.population_ok_values or None,
        cost_matrix=st.cost_matrix or None,
        intervals=pred_intervals,
    )

    child.partition(
        train_frac=0.7 if st.train_frac is None else float(st.train_frac),
        seed=42 if st.seed is None else int(st.seed),
        scheme=st.validation_scheme,
        k=5 if st.cv_k is None else int(st.cv_k),
    )

    child.train(
        engine=method_name,
        target_type=params["target_type"],
        max_depth=resolved_depth,
        min_child_size=params["min_child_size"],
        min_child_weight=params["min_child_weight"],
        pd_floor=params["pd_floor"],
        apply_jeffreys=params["apply_jeffreys"],
        engine_params=engine_kwargs,
    )

    # Hydrate OOS / CV evaluation immediately so promoted univariate child trees
    # report real stability metrics and never surface a false stale_eval badge.
    if st.validation_scheme == "holdout" and child._state.test_idx:
        if child._X_test is not None and len(child._X_test) >= 15:
            base_groups = (
                st.oos_metrics.hl_groups
                if st.oos_metrics is not None
                else 10
            )
            n_groups = min(base_groups, max(3, len(child._X_test) // 5))
            try:
                child.evaluate_oos(n_groups=n_groups)
            except ValueError as exc:
                session._log.warning(
                    "[session] child OOS evaluation skipped for %s: %s",
                    predictor,
                    exc,
                )
    elif st.validation_scheme == "cv" and child._state.cv_folds:
        try:
            child.evaluate_oos()
        except ValueError as exc:
            session._log.warning(
                "[session] child CV evaluation skipped for %s: %s",
                predictor,
                exc,
            )

    # Propagate loaded OOT cohort cleanly without mutating parent caches.
    if (
        src._df_oot is not None
        and st.state in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED)
        and child._imputer is not None
    ):
        X_oot_child = src._df_oot[[predictor]]
        child._X_oot = child._imputer.transform(X_oot_child)
        child._y_oot = (
            None if src._y_oot is None else src._y_oot.copy()
        )
        child._df_oot = src._df_oot
        child._w_oot = (
            None if src._w_oot is None else src._w_oot.copy()
        )
        child._commit(
            FlowState.OOT_LOADED,
            evento=(
                f"load_oot:shared_parent|n={len(src._df_oot)}"
                f"|temporal_verified={bool(st.temporal_verified)}"
            ),
            n_oot=st.n_oot,
            temporal_verified=st.temporal_verified,
            oot_source=st.oot_source,
            n_excluded_population_oot=st.n_excluded_population_oot,
            population_breakdown_oot=st.population_breakdown_oot,
        )
        if st.state == FlowState.OOT_EVALUATED:
            child.evaluate_oot()

    return child


# ---------------------------------------------------------------------------
# DEC-58: Massive univariate feature export (CSV / Parquet) & ANSI SQL
# ---------------------------------------------------------------------------


def _ensure_selected_univariate_catalog(
    session: Session,
    *,
    predictors: Sequence[str] | None,
    top_n: int | None,
    rank_by: str,
    max_depth: int | None,
) -> tuple[list[str], dict[str, TreeModel], dict[str, Any]]:
    """Resolve selected predictors and ensure matching univariate catalog exists."""
    study_src = session._univariate_study_session
    tree = session.active_tree
    if tree is None and study_src is None:
        raise ValueError(
            "[session] univariate export requires a trained model or univariate study"
        )
    src = study_src if study_src is not None else session
    st = src._state
    if st.spec is None:
        raise RuntimeError("[session] univariate export without spec")
    if src._imputer is None:
        raise RuntimeError(
            "[session] univariate export without cached Training imputer"
        )

    if predictors is not None and top_n is not None:
        raise ValueError(
            "[session] specify either predictors or top_n, not both"
        )
    if not isinstance(rank_by, str) or rank_by not in _VALID_RANK_BY:
        raise ValueError(
            f"[session] invalid rank_by {rank_by!r} "
            f"(valid: {_VALID_RANK_BY!r})"
        )
    if top_n is not None:
        top_n = _validate_non_bool_int("top_n", top_n, min_val=1)
    if max_depth is not None:
        max_depth = _validate_non_bool_int(
            "max_depth", max_depth, min_val=1, max_val=20
        )

    spec_dict = dict(st.spec)
    explicit_preds = (
        _validate_predictor_list(predictors, spec_dict)
        if predictors is not None
        else None
    )

    meta = session._univariate_meta
    models = session._univariate_models
    expected_parent_fp = (
        str(tree.params_fingerprint) if tree is not None else "autonomous_study"
    )
    need_refit = False
    if meta is None or not models:
        need_refit = True
    elif study_src is None and meta.get("parent_fingerprint") != expected_parent_fp:
        need_refit = True
    elif max_depth is not None and int(meta["max_depth"]) != max_depth:
        need_refit = True
    elif explicit_preds is not None:
        if not all(p in models for p in explicit_preds):
            need_refit = True
    else:
        cached_preds = set(meta.get("predictors", ()))
        if set(spec_dict.keys()) - cached_preds:
            need_refit = True

    if need_refit:
        fit_depth = (
            max_depth
            if max_depth is not None
            else (int(meta["max_depth"]) if meta is not None else 3)
        )
        fit_targets = explicit_preds if explicit_preds is not None else None
        if study_src is not None and meta is not None:
            _fit_univariate_catalog(
                study_src,
                method=str(meta["method"]),
                class_labels=tuple(meta["class_labels"]),
                params=dict(meta["train_params"]),
                max_depth=fit_depth,
                predictors=fit_targets,
                parent_fingerprint=str(meta.get("parent_fingerprint", "autonomous_study")),
                target_session=session,
                study_session=study_src,
            )
        else:
            get_univariate_trees(session, max_depth=fit_depth, predictors=fit_targets)
        meta = session._univariate_meta
        models = session._univariate_models

    if meta is None:
        raise RuntimeError("[session] failed to populate univariate catalog")

    rows = meta.get("rows", [])
    valid_rows = [
        r for r in rows if r.get("status") != "error" and r["predictor"] in models
    ]

    if explicit_preds is not None:
        missing_models = [p for p in explicit_preds if p not in models]
        if missing_models:
            raise ValueError(
                f"[session] univariate models unavailable (fit error) for: "
                f"{missing_models!r}"
            )
        selected = explicit_preds
    elif top_n is not None:
        ranked = sorted(
            valid_rows,
            key=lambda r: (
                -(
                    float(r[rank_by])
                    if r.get(rank_by) is not None
                    and math.isfinite(float(r[rank_by]))
                    else -math.inf
                ),
                str(r["predictor"]),
            ),
        )
        selected = [str(r["predictor"]) for r in ranked[:top_n]]
    else:
        selected = [str(r["predictor"]) for r in valid_rows]

    if not selected:
        raise ValueError(
            "[session] effective predictor set for univariate export is empty"
        )
    return selected, {p: models[p] for p in selected}, meta


def _resolve_row_scope(row_scope: str) -> str:
    """Validate and normalize row_scope to canonical {'train', 'oos', 'oot', 'all'}."""
    if not isinstance(row_scope, str):
        raise ValueError(
            f"[session] invalid row_scope {row_scope!r} "
            "(valid: 'train', 'oos', 'oot', 'all')"
        )
    norm = row_scope.strip().lower()
    if norm not in _ROW_SCOPE_ALIASES:
        raise ValueError(
            f"[session] invalid row_scope {row_scope!r} "
            "(valid: 'train', 'oos', 'oot', 'all')"
        )
    return _ROW_SCOPE_ALIASES[norm]


def _resolve_file_format(output_path: Path, file_format: str | None) -> str:
    """Resolve and validate ('csv' | 'parquet') against output_path suffix."""
    suffix = output_path.suffix.lower()
    if file_format is None:
        if suffix == ".csv":
            return "csv"
        if suffix == ".parquet":
            return "parquet"
        raise ValueError(
            f"[session] cannot infer file_format from suffix {suffix!r}; "
            "use '.csv' or '.parquet'"
        )
    if not isinstance(file_format, str):
        raise ValueError(
            f"[session] file_format must be 'csv' or 'parquet' "
            f"(received: {file_format!r})"
        )
    fmt = file_format.strip().lower()
    if fmt not in ("csv", "parquet"):
        raise ValueError(
            f"[session] invalid file_format {file_format!r} "
            "(valid: 'csv', 'parquet')"
        )
    expected_suffix = f".{fmt}"
    if suffix != expected_suffix:
        raise ValueError(
            f"[session] output_path suffix {suffix!r} does not match "
            f"file_format={fmt!r} (expected {expected_suffix!r})"
        )
    return fmt


def _validate_output_target(
    raw_path: str, *, param_name: str, overwrite: bool
) -> Path:
    """Validate output file path, parent directory, and anti-overwrite policy."""
    if (
        not isinstance(raw_path, str)
        or not raw_path.strip()
        or "\x00" in raw_path
        or "\r" in raw_path
        or "\n" in raw_path
    ):
        raise ValueError(
            f"[session] {param_name} must be a valid non-empty file path"
        )
    target = Path(raw_path)
    if not target.parent.exists() or not target.parent.is_dir():
        raise ValueError(
            f"[session] output directory does not exist for {param_name}: "
            f"{str(target.parent)!r}"
        )
    if not overwrite and target.exists():
        raise ValueError(
            f"[session] {param_name} already exists and overwrite=False: "
            f"{raw_path!r}"
        )
    return target


def _sql_univariate_case_expression(
    model: TreeModel,
    imputer: ImputationSpec,
    *,
    table_alias: str,
    unseen_policy: str,
    majority_value_sql: str | None,
    leaf_renderer,
) -> str:
    """Render one ANSI SQL CASE expression for a univariate TreeModel."""
    nodes_by_id = {int(nd.node_id): nd for nd in model.nodes}
    root = nodes_by_id[int(model.root_id)]
    if root.is_leaf:
        return f"CASE WHEN 1 = 1 THEN {leaf_renderer(root)} END"

    def _imputed_expr(predictor: str) -> str:
        col_ref = (
            f"{table_alias}.{_sql_ident(predictor)}"
            if table_alias
            else _sql_ident(predictor)
        )
        if predictor in imputer.means:
            return f"COALESCE({col_ref}, {_sql_literal(imputer.means[predictor])})"
        if predictor in imputer.modes:
            return f"COALESCE({col_ref}, {_sql_value(imputer.modes[predictor])})"
        return col_ref

    def _fallback_lines(pad: str, predictor: str) -> list[str]:
        if unseen_policy == "error":
            return [
                (
                    f"{pad}-- WARNING: unseen category in predictor "
                    f"{_sanitize_comment(repr(predictor))} -> division by zero"
                ),
                f"{pad}ELSE 1/0",
            ]
        if unseen_policy == "majority":
            return [f"{pad}ELSE {majority_value_sql}"]
        return [f"{pad}ELSE NULL"]

    def _render(cur_id: int, indent: int, visiting: frozenset[int]) -> str:
        if cur_id in visiting:
            raise ValueError(
                f"[session] cycle detected in SQL export at node_id {cur_id}"
            )
        nd = nodes_by_id[cur_id]
        if nd.is_leaf:
            return leaf_renderer(nd)
        sp = nd.split
        if sp is None:
            raise ValueError(
                f"[session] internal node {cur_id} has no SplitConfig"
            )
        pad = " " * indent
        expr = _imputed_expr(sp.predictor)
        next_visiting = visiting | {cur_id}
        lines = ["CASE"]
        for idx, cid in enumerate(nd.child_ids):
            cond = _sql_condition_for_expr(sp, idx, expr, standalone=False)
            child_sql = _render(int(cid), indent + 2, next_visiting)
            if "\n" in child_sql:
                lines.append(f"{pad}  WHEN {cond} THEN")
                lines.append(f"{pad}    {child_sql}")
            else:
                lines.append(f"{pad}  WHEN {cond} THEN {child_sql}")
        lines.extend(_fallback_lines(f"{pad}  ", sp.predictor))
        lines.append(f"{pad}END")
        return "\n".join(lines)

    return _render(int(model.root_id), 4, frozenset())


def export_univariate_sql(
    session: Session,
    *,
    predictors: Sequence[str] | None = None,
    top_n: int | None = None,
    rank_by: str = "gini",
    max_depth: int | None = None,
    include_pd: bool = True,
    include_node: bool = False,
    include_bin: bool = True,
    include_logit_pd: bool = False,
    unseen_policy: str = "exclude",
    table_name: str = "scoring_table",
    logit_eps: float | None = None,
    governance_context: Mapping[str, object] | None = None,
) -> str:
    """Return a unified ANSI SQL discretization script for selected univariate trees."""
    _validate_bool("include_pd", include_pd)
    _validate_bool("include_node", include_node)
    _validate_bool("include_bin", include_bin)
    _validate_bool("include_logit_pd", include_logit_pd)
    if not (include_pd or include_node or include_bin or include_logit_pd):
        raise ValueError(
            "[session] at least one of include_pd, include_node, include_bin, "
            "or include_logit_pd must be True"
        )
    _ensure_unseen_policy(unseen_policy)
    _validate_sql_identifier(table_name, "table_name")
    validated_eps = _validate_logit_eps(logit_eps)

    tree = session.active_tree
    study_src = session._univariate_study_session
    if tree is None and study_src is None:
        raise ValueError(
            "[session] export_univariate_sql requires a trained model or univariate study"
        )

    selected, uni_models, meta = _ensure_selected_univariate_catalog(
        session,
        predictors=predictors,
        top_n=top_n,
        rank_by=rank_by,
        max_depth=max_depth,
    )
    src = study_src if study_src is not None else session
    class_labels = (
        tuple(meta["class_labels"])
        if meta.get("class_labels")
        else (tuple(tree.class_labels) if tree is not None else ())
    )
    if include_logit_pd and len(class_labels) != 2:
        raise ValueError(
            "[session] include_logit_pd=True is only supported for binary targets"
        )
    st = src._state
    if st.spec is None or src._imputer is None:
        raise RuntimeError(
            "[session] export_univariate_sql without spec or Training imputer"
        )
    spec_dict = dict(st.spec)
    params = (
        dict(meta["train_params"])
        if meta.get("train_params")
        else _resolve_train_params(src, tree)
    )
    parent_fp = str(
        meta.get(
            "parent_fingerprint",
            tree.params_fingerprint if tree is not None else "autonomous_study",
        )
    )
    governance_mode = str(meta["governance_mode"])
    eval_basis = str(meta["eval_basis"])
    validation_warning = meta.get("validation_warning")
    prudential = _prudential_notice(governance_mode)
    utc_ts = _utc_now_iso()

    # Check output column collisions deterministically.
    generated_cols: list[str] = []
    for p in selected:
        if include_pd:
            generated_cols.append(f"pd_{p}")
        if include_node:
            generated_cols.append(f"node_{p}")
        if include_bin:
            generated_cols.append(f"bin_{p}")
        if include_logit_pd:
            generated_cols.append(f"logit_pd_{p}")
    if len(set(generated_cols)) != len(generated_cols):
        raise ValueError(
            "[session] generated univariate SQL column names collide"
        )

    uni_fps = {p: str(uni_models[p].params_fingerprint) for p in selected}
    header_lines = [
        "-- TreeGov Unified Univariate Discretization Script (ANSI SQL)",
        f"-- Governance Mode: {_sanitize_comment(governance_mode)}",
        f"-- apply_jeffreys: {bool(params['apply_jeffreys'])}",
        f"-- pd_floor: {params['pd_floor']!r}",
        f"-- Prudential vs. PIT Notice: {_sanitize_comment(prudential)}",
        f"-- Parent Fingerprint: {_sanitize_comment(parent_fp)}",
        f"-- Univariate Fingerprints: {json.dumps(uni_fps, sort_keys=True, allow_nan=False)}",
        f"-- Validation Scheme: {_sanitize_comment(st.validation_scheme)}",
        f"-- Evaluation Basis: {_sanitize_comment(eval_basis)}",
    ]
    if validation_warning:
        header_lines.append(
            f"-- Validation Warning: {_sanitize_comment(validation_warning)}"
        )
    header_lines.append(f"-- Unseen Policy: {unseen_policy}")
    if validated_eps is not None:
        header_lines.append(f"-- logit_eps: {validated_eps!r}")
    header_lines.append(f"-- UTC Timestamp: {utc_ts}")
    for key, val in _governance_entries(governance_context):
        header_lines.append(f"-- Governance {key}: {val}")

    select_items: list[str] = ["    t.*"]
    imputer_spec = src._imputer.spec

    for p in selected:
        uni_model = uni_models[p]
        ptype = spec_dict[p]
        _ordered, bin_labels, _summary = _ordered_leaves_and_descriptions(
            uni_model, p, ptype, src._X_train
        )
        maj_leaf = (
            select_majority_leaf(uni_model)
            if unseen_policy == "majority"
            else None
        )

        if include_pd:
            maj_pd_sql = (
                _sql_literal(maj_leaf.pd_final[0])
                if maj_leaf is not None
                else None
            )
            expr_pd = _sql_univariate_case_expression(
                uni_model,
                imputer_spec,
                table_alias="t",
                unseen_policy=unseen_policy,
                majority_value_sql=maj_pd_sql,
                leaf_renderer=lambda nd: _sql_literal(nd.pd_final[0]),
            )
            select_items.append(f"    {expr_pd} AS {_sql_ident(f'pd_{p}')}")

        if include_node:
            maj_node_sql = (
                str(int(maj_leaf.node_id)) if maj_leaf is not None else None
            )
            expr_node = _sql_univariate_case_expression(
                uni_model,
                imputer_spec,
                table_alias="t",
                unseen_policy=unseen_policy,
                majority_value_sql=maj_node_sql,
                leaf_renderer=lambda nd: str(int(nd.node_id)),
            )
            select_items.append(f"    {expr_node} AS {_sql_ident(f'node_{p}')}")

        if include_bin:
            maj_bin_sql = (
                _sql_string(bin_labels[int(maj_leaf.node_id)])
                if maj_leaf is not None
                else None
            )
            expr_bin = _sql_univariate_case_expression(
                uni_model,
                imputer_spec,
                table_alias="t",
                unseen_policy=unseen_policy,
                majority_value_sql=maj_bin_sql,
                leaf_renderer=lambda nd, _bl=bin_labels: _sql_string(
                    _bl[int(nd.node_id)]
                ),
            )
            select_items.append(f"    {expr_bin} AS {_sql_ident(f'bin_{p}')}")

        if include_logit_pd:
            def _render_logit(nd: TreeNode, _eps: float | None = validated_eps) -> str:
                lv = _safe_logit(nd.pd_final[0], _eps)
                return "NULL" if lv is None else _sql_literal(lv)

            maj_logit_sql: str | None = None
            if maj_leaf is not None:
                maj_lv = _safe_logit(maj_leaf.pd_final[0], validated_eps)
                maj_logit_sql = "NULL" if maj_lv is None else _sql_literal(maj_lv)

            expr_logit = _sql_univariate_case_expression(
                uni_model,
                imputer_spec,
                table_alias="t",
                unseen_policy=unseen_policy,
                majority_value_sql=maj_logit_sql,
                leaf_renderer=_render_logit,
            )
            select_items.append(
                f"    {expr_logit} AS {_sql_ident(f'logit_pd_{p}')}"
            )

    sql_lines = [
        *header_lines,
        "SELECT",
        ",\n".join(select_items),
        f"FROM {_sql_ident(table_name)} AS t;",
    ]
    return "\n".join(sql_lines)


def _write_csv_atomic(df: pd.DataFrame, target: Path) -> None:
    """Write DataFrame to CSV atomically (UTF-8 no BOM, LF, formula-safe)."""
    columns = [str(c) for c in df.columns]
    sanitized_headers = [_sanitize_csv_text(c) for c in columns]

    is_numeric_col = [
        bool(pd.api.types.is_numeric_dtype(df[c]))
        and not bool(pd.api.types.is_bool_dtype(df[c]))
        for c in columns
    ]

    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(sanitized_headers)
            for row in df.itertuples(index=False, name=None):
                out_row: list[str] = []
                for idx, val in enumerate(row):
                    if val is None or pd.isna(val):
                        out_row.append("")
                    elif is_numeric_col[idx]:
                        if isinstance(val, (int, np.integer)) and not isinstance(
                            val, (bool, np.bool_)
                        ):
                            out_row.append(str(int(val)))
                        else:
                            fval = float(val)
                            out_row.append(
                                "" if not math.isfinite(fval) else repr(fval)
                            )
                    elif isinstance(val, (bool, np.bool_)):
                        out_row.append("True" if bool(val) else "False")
                    else:
                        out_row.append(_sanitize_csv_text(str(val)))
                writer.writerow(out_row)
        os.replace(tmp_name, target)
    except Exception:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _write_parquet_atomic(
    df: pd.DataFrame, target: Path, metadata: Mapping[str, str]
) -> None:
    """Write DataFrame to Parquet atomically with TreeGov schema metadata."""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError(
            "[session] Parquet export requires 'pyarrow' to be installed"
        ) from exc

    table = pa.Table.from_pandas(df, preserve_index=False)
    existing_meta = dict(table.schema.metadata or {})
    for key, val in metadata.items():
        existing_meta[str(key).encode("utf-8")] = str(val).encode("utf-8")
    table = table.replace_schema_metadata(existing_meta)

    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    os.close(fd)
    try:
        pq.write_table(table, tmp_name)
        os.replace(tmp_name, target)
    except Exception:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _write_text_atomic(text: str, target: Path) -> None:
    """Write UTF-8 (no BOM) LF text atomically."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(normalized)
        os.replace(tmp_name, target)
    except Exception:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass
        raise


def export_univariate_features(
    session: Session,
    output_path: str,
    *,
    predictors: Sequence[str] | None = None,
    top_n: int | None = None,
    rank_by: str = "gini",
    max_depth: int | None = None,
    include_pd: bool = True,
    include_node: bool = False,
    include_bin: bool = True,
    include_logit_pd: bool = False,
    include_target: bool = True,
    include_id_cols: Sequence[str] | None = None,
    row_scope: str = "all",
    include_oot_in_all: bool = False,
    file_format: str | None = None,
    unseen_policy: str = "exclude",
    sql_output_path: str | None = None,
    table_name: str = "scoring_table",
    logit_eps: float | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Export Training-fitted univariate features (CSV/Parquet) and optional SQL."""
    from .session_state import FlowState

    _validate_bool("include_pd", include_pd)
    _validate_bool("include_node", include_node)
    _validate_bool("include_bin", include_bin)
    _validate_bool("include_logit_pd", include_logit_pd)
    _validate_bool("include_target", include_target)
    _validate_bool("include_oot_in_all", include_oot_in_all)
    _validate_bool("overwrite", overwrite)
    if not (include_pd or include_node or include_bin or include_logit_pd):
        raise ValueError(
            "[session] at least one of include_pd, include_node, include_bin, "
            "or include_logit_pd must be True"
        )
    _ensure_unseen_policy(unseen_policy)
    _validate_sql_identifier(table_name, "table_name")
    validated_eps = _validate_logit_eps(logit_eps)
    canonical_scope = _resolve_row_scope(row_scope)

    target_path = _validate_output_target(
        output_path, param_name="output_path", overwrite=overwrite
    )
    resolved_format = _resolve_file_format(target_path, file_format)

    sql_target_path: Path | None = None
    if sql_output_path is not None:
        sql_target_path = _validate_output_target(
            sql_output_path, param_name="sql_output_path", overwrite=overwrite
        )
        if sql_target_path.resolve() == target_path.resolve():
            raise ValueError(
                "[session] sql_output_path must be distinct from output_path"
            )

    tree = session.active_tree
    study_src = session._univariate_study_session
    if tree is None and study_src is None:
        raise ValueError(
            "[session] export_univariate_features requires a trained model or univariate study"
        )
    src = study_src if study_src is not None else session
    st = src._state
    if (
        src._df is None
        or st.spec is None
        or st.target is None
        or src._imputer is None
        or src._X_train is None
    ):
        raise RuntimeError(
            "[session] export_univariate_features called on incomplete session"
        )

    # Validate include_id_cols before heavy computation.
    id_cols: list[str] = []
    if include_id_cols is not None:
        if isinstance(include_id_cols, (str, bytes)) or not isinstance(
            include_id_cols, Sequence
        ):
            raise ValueError(
                "[session] include_id_cols must be a sequence of column names"
            )
        seen_ids: set[str] = set()
        for col in include_id_cols:
            if not isinstance(col, str) or not col:
                raise ValueError(
                    f"[session] include_id_cols entries must be non-empty strings "
                    f"(received: {col!r})"
                )
            if col in seen_ids:
                raise ValueError(
                    f"[session] duplicate column in include_id_cols: {col!r}"
                )
            seen_ids.add(col)
            id_cols.append(col)

    selected, uni_models, meta = _ensure_selected_univariate_catalog(
        session,
        predictors=predictors,
        top_n=top_n,
        rank_by=rank_by,
        max_depth=max_depth,
    )
    class_labels = (
        tuple(meta["class_labels"])
        if meta.get("class_labels")
        else (tuple(tree.class_labels) if tree is not None else ())
    )
    if include_logit_pd and len(class_labels) != 2:
        raise ValueError(
            "[session] include_logit_pd=True is only supported for binary targets"
        )
    spec_dict = dict(st.spec)

    # Assemble pass-through DataFrames and zero-leakage routing segments.
    scheme = st.validation_scheme
    use_dev_interleaved = False
    dev_ok_idx: np.ndarray | None = None
    tr_dst: np.ndarray | None = None
    te_dst: np.ndarray | None = None

    if canonical_scope == "train":
        if scheme in ("holdout", "none"):
            if not st.train_idx:
                raise RuntimeError("[session] missing train_idx for row_scope='train'")
            raw_base = src._df.iloc[list(st.train_idx)].reset_index(drop=True)
        else:
            ok_idx = src._population_ok_indices()
            raw_base = src._df.iloc[ok_idx].reset_index(drop=True)
        raw_frames = [raw_base]
        split_col_values: list[str] | None = None
    elif canonical_scope == "oos":
        if scheme in ("cv", "none") or not st.test_idx or src._X_test is None:
            raise ValueError(
                f"[session] row_scope='oos' is unavailable under "
                f"validation_scheme={scheme!r}"
            )
        raw_base = src._df.iloc[list(st.test_idx)].reset_index(drop=True)
        raw_frames = [raw_base]
        split_col_values = None
    elif canonical_scope == "oot":
        if (
            st.state not in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED)
            or src._df_oot is None
            or src._X_oot is None
        ):
            raise ValueError(
                "[session] row_scope='oot' requires a loaded OOT cohort"
            )
        raw_base = src._df_oot.reset_index(drop=True)
        raw_frames = [raw_base]
        split_col_values = None
    else:  # "all"
        dev_ok_idx = src._population_ok_indices()
        raw_dev = src._df.iloc[dev_ok_idx].reset_index(drop=True)
        if scheme == "holdout":
            if not st.train_idx or not st.test_idx or src._X_test is None:
                raise RuntimeError(
                    "[session] holdout session missing train/test caches"
                )
            use_dev_interleaved = True
            orig_to_ok = {int(orig_i): pos for pos, orig_i in enumerate(dev_ok_idx)}
            tr_dst = np.array(
                [orig_to_ok[int(i)] for i in st.train_idx], dtype=int
            )
            te_dst = np.array(
                [orig_to_ok[int(i)] for i in st.test_idx], dtype=int
            )
            dev_splits = np.empty(len(dev_ok_idx), dtype=object)
            dev_splits[tr_dst] = "TRAIN"
            dev_splits[te_dst] = "TEST"
            split_list = dev_splits.tolist()
        else:
            split_list = ["TRAIN"] * len(dev_ok_idx)

        raw_frames = [raw_dev]
        if include_oot_in_all:
            if (
                st.state not in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED)
                or src._df_oot is None
                or src._X_oot is None
            ):
                raise ValueError(
                    "[session] include_oot_in_all=True requires a loaded OOT cohort"
                )
            raw_frames.append(src._df_oot.reset_index(drop=True))
            split_list.extend(["OOT"] * len(src._df_oot))
        split_col_values = split_list

    # Validate include_id_cols presence across all participating frames.
    for col in id_cols:
        for frame in raw_frames:
            if col not in frame.columns:
                raise ValueError(
                    f"[session] include_id_cols column {col!r} is missing "
                    f"from the requested row_scope={canonical_scope!r}"
                )

    # Validate column-name collision guard across all exported columns.
    feature_cols: list[str] = []
    for p in selected:
        if include_pd:
            feature_cols.append(f"pd_{p}")
        if include_node:
            feature_cols.append(f"node_{p}")
        if include_bin:
            feature_cols.append(f"bin_{p}")
        if include_logit_pd:
            feature_cols.append(f"logit_pd_{p}")

    planned_cols: list[str] = []
    if canonical_scope == "all":
        planned_cols.append("partition_split")
    planned_cols.extend(id_cols)
    if include_target:
        planned_cols.append(st.target)
    planned_cols.extend(feature_cols)

    seen_cols: set[str] = set()
    duplicates: list[str] = []
    for col in planned_cols:
        if col in seen_cols:
            duplicates.append(col)
        seen_cols.add(col)
    if duplicates:
        raise ValueError(
            f"[session] exported column name collision detected: "
            f"{sorted(set(duplicates))!r}"
        )

    # Build output columns cleanly.
    out_data: dict[str, Any] = {}
    if canonical_scope == "all" and split_col_values is not None:
        out_data["partition_split"] = split_col_values

    raw_concat = (
        raw_frames[0]
        if len(raw_frames) == 1
        else pd.concat(raw_frames, axis=0, ignore_index=True)
    )
    for col in id_cols:
        out_data[col] = raw_concat[col].to_numpy()
    if include_target:
        out_data[st.target] = raw_concat[st.target].to_numpy()

    n_rows = int(len(raw_concat))
    n_excluded_by_pred: dict[str, int] = {}
    n_logit_undef_by_pred: dict[str, int] = {}

    for p in selected:
        uni_model = uni_models[p]
        ptype = spec_dict[p]
        _ordered, bin_labels, _summary = _ordered_leaves_and_descriptions(
            uni_model, p, ptype, src._X_train
        )

        # Route using pre-imputed Training/Testing/OOT matrices (zero leakage).
        if canonical_scope == "train":
            assign = predict_leaf_assignment(
                uni_model, src._X_train, unseen_policy=unseen_policy
            )
        elif canonical_scope == "oos":
            assign = predict_leaf_assignment(
                uni_model, src._X_test, unseen_policy=unseen_policy
            )
        elif canonical_scope == "oot":
            assign = predict_leaf_assignment(
                uni_model, src._X_oot, unseen_policy=unseen_policy
            )
        else:  # "all"
            if use_dev_interleaved and dev_ok_idx is not None and tr_dst is not None and te_dst is not None:
                a_tr = predict_leaf_assignment(
                    uni_model, src._X_train, unseen_policy=unseen_policy
                )
                a_te = predict_leaf_assignment(
                    uni_model, src._X_test, unseen_policy=unseen_policy
                )
                a_dev = np.empty(len(dev_ok_idx), dtype=int)
                a_dev[tr_dst] = a_tr
                a_dev[te_dst] = a_te
            else:
                a_dev = predict_leaf_assignment(
                    uni_model, src._X_train, unseen_policy=unseen_policy
                )
            if include_oot_in_all and src._X_oot is not None:
                a_oot = predict_leaf_assignment(
                    uni_model, src._X_oot, unseen_policy=unseen_policy
                )
                assign = np.concatenate([a_dev, a_oot])
            else:
                assign = a_dev

        excluded_mask = assign < 0
        n_excluded_by_pred[p] = int(excluded_mask.sum())

        nodes_by_id = {int(nd.node_id): nd for nd in uni_model.nodes}

        if include_pd:
            pd_arr = np.full(n_rows, np.nan, dtype=np.float64)
            for nid in {int(a) for a in assign[~excluded_mask]}:
                pd_arr[assign == nid] = float(nodes_by_id[nid].pd_final[0])
            out_data[f"pd_{p}"] = pd_arr

        if include_node:
            node_vals = [
                int(a) if a >= 0 else pd.NA for a in assign
            ]
            out_data[f"node_{p}"] = pd.array(node_vals, dtype="Int64")

        if include_bin:
            bin_vals = [
                bin_labels[int(a)] if a >= 0 else None for a in assign
            ]
            out_data[f"bin_{p}"] = pd.Series(bin_vals, dtype="object")

        if include_logit_pd:
            logit_arr = np.full(n_rows, np.nan, dtype=np.float64)
            n_undef = 0
            for nid in {int(a) for a in assign[~excluded_mask]}:
                mask_nid = assign == nid
                lv = _safe_logit(nodes_by_id[nid].pd_final[0], validated_eps)
                if lv is None:
                    n_undef += int(mask_nid.sum())
                else:
                    logit_arr[mask_nid] = lv
            n_logit_undef_by_pred[p] = n_undef
            out_data[f"logit_pd_{p}"] = logit_arr
        else:
            n_logit_undef_by_pred[p] = 0

    out_df = pd.DataFrame(out_data)

    governance_mode = str(meta["governance_mode"])
    eval_basis = str(meta["eval_basis"])
    validation_warning = meta.get("validation_warning")
    prudential = _prudential_notice(governance_mode)
    utc_ts = _utc_now_iso()
    uni_fps = {p: str(uni_models[p].params_fingerprint) for p in selected}

    # Build SQL script before writing anything so any validation error fails cleanly.
    sql_text: str | None = None
    if sql_target_path is not None:
        sql_text = export_univariate_sql(
            session,
            predictors=selected,
            include_pd=include_pd,
            include_node=include_node,
            include_bin=include_bin,
            include_logit_pd=include_logit_pd,
            unseen_policy=unseen_policy,
            table_name=table_name,
            logit_eps=validated_eps,
        )

    parent_fp = str(
        meta.get(
            "parent_fingerprint",
            tree.params_fingerprint if tree is not None else "autonomous_study",
        )
    )
    if resolved_format == "csv":
        _write_csv_atomic(out_df, target_path)
    else:
        pq_meta = {
            "treegov_governance_mode": governance_mode,
            "treegov_parent_fingerprint": parent_fp,
            "treegov_univariate_fingerprints": json.dumps(
                uni_fps, sort_keys=True, allow_nan=False
            ),
            "treegov_validation_scheme": str(st.validation_scheme),
            "treegov_eval_basis": eval_basis,
            "treegov_row_scope": canonical_scope,
            "treegov_unseen_policy": unseen_policy,
            "treegov_utc_timestamp": utc_ts,
            "treegov_prudential_notice": prudential,
        }
        _write_parquet_atomic(out_df, target_path, pq_meta)

    if sql_target_path is not None and sql_text is not None:
        _write_text_atomic(sql_text, sql_target_path)

    return {
        "output_path": str(target_path),
        "sql_output_path": None if sql_target_path is None else str(sql_target_path),
        "file_format": resolved_format,
        "row_scope": canonical_scope,
        "n_rows": n_rows,
        "n_predictors": len(selected),
        "predictors": list(selected),
        "generated_columns": list(feature_cols),
        "unseen_policy": unseen_policy,
        "governance_mode": governance_mode,
        "parent_fingerprint": parent_fp,
        "univariate_fingerprints": uni_fps,
        "validation_scheme": str(st.validation_scheme),
        "eval_basis": eval_basis,
        "validation_warning": validation_warning,
        "prudential_notice": prudential,
        "logit_eps": validated_eps,
        "n_excluded_by_predictor": n_excluded_by_pred,
        "n_logit_undefined_by_predictor": n_logit_undef_by_pred,
        "utc_timestamp": utc_ts,
    }


# ---------------------------------------------------------------------------
# DEC-59: Consolidated bins/leaves table, atomic CSV export & bulk rules bundle
# ---------------------------------------------------------------------------


def _resolve_catalog_for_study_query(
    session: Session,
    predictors: Sequence[str] | None,
) -> tuple[Session, list[str], dict[str, TreeModel], dict[str, Any]]:
    """Resolve active univariate catalog and source Session for DEC-59 queries."""
    meta = session._univariate_meta
    models = session._univariate_models
    if meta is None or not models:
        if session.active_tree is not None:
            get_univariate_trees(session)
            meta = session._univariate_meta
            models = session._univariate_models
        else:
            raise ValueError(
                "[session] no univariate study catalog available; "
                "run run_univariate_study() or get_univariate_trees() first"
            )
    if meta is None or not models:
        raise ValueError(
            "[session] no valid univariate models in catalog"
        )

    src = session._univariate_study_session or session
    rows = meta.get("rows", [])
    valid_in_order = [
        str(r["predictor"])
        for r in rows
        if r.get("status") != "error" and str(r["predictor"]) in models
    ]

    if predictors is None:
        selected = valid_in_order
    else:
        if isinstance(predictors, (str, bytes)) or not isinstance(
            predictors, Sequence
        ):
            raise ValueError(
                "[session] predictors must be a non-empty sequence of column names"
            )
        if len(predictors) == 0:
            raise ValueError("[session] predictors must be non-empty")
        selected = []
        seen: set[str] = set()
        for raw in predictors:
            if not isinstance(raw, str) or not raw:
                raise ValueError(
                    f"[session] predictors entries must be non-empty strings "
                    f"(received: {raw!r})"
                )
            if raw in seen:
                raise ValueError(
                    f"[session] duplicate predictor in predictors: {raw!r}"
                )
            if raw not in models:
                raise ValueError(
                    f"[session] predictor {raw!r} is not present in the "
                    "univariate catalog"
                )
            seen.add(raw)
            selected.append(raw)

    if not selected:
        raise ValueError(
            "[session] effective predictor set for univariate query is empty"
        )
    return src, selected, {p: models[p] for p in selected}, meta


def _format_leaf_split_rule(
    model: TreeModel,
    leaf: TreeNode,
    predictor: str,
    ptype: PredictorType,
) -> str:
    """Format a deterministic human-readable leaf split rule (zero bin_N)."""
    leaves = [nd for nd in model.nodes if nd.is_leaf]
    if len(leaves) <= 1:
        return f"{predictor} (All)"
    if _tree_uses_numeric_splits(model):
        lo, lo_inc, hi, hi_inc = _leaf_numeric_interval(model, int(leaf.node_id))
        interval_str = _format_interval(lo, lo_inc, hi, hi_inc, compact=True)
        if interval_str == "All":
            return f"{predictor} (All)"
        if interval_str.startswith(("<", ">")):
            return f"{predictor} {interval_str}"
        return f"{predictor} in {interval_str}"
    cats = _leaf_category_values(model, int(leaf.node_id))
    cats_str = ", ".join(_format_category_literal(v) for v in cats)
    return f"{predictor} in {{{cats_str}}}"


def get_univariate_bins_table(
    session: Session,
    predictors: Sequence[str] | None = None,
    *,
    logit_eps: float | None = None,
) -> list[dict[str, Any]]:
    """Return one JSON-safe row per terminal leaf across selected predictors.

    Columns per row (DEC-59, zero WOE/IV):
      predictor, predictor_type, node_id, split_rule, n, pct_pop, n_events,
      pd, logit_pd, gini, ks, auc, monotonicity_flag.
    """
    validated_eps = _validate_logit_eps(logit_eps)
    src, selected, uni_models, meta = _resolve_catalog_for_study_query(
        session, predictors
    )
    st = src._state
    if st.spec is None:
        raise RuntimeError(
            "[session] get_univariate_bins_table without spec in source session"
        )
    spec_dict = dict(st.spec)
    rows_by_pred = {str(r["predictor"]): r for r in meta.get("rows", [])}

    table: list[dict[str, Any]] = []
    for predictor in selected:
        uni_model = uni_models[predictor]
        ptype = spec_dict[predictor]
        row_meta = rows_by_pred.get(predictor, {})
        ordered_leaves, _bin_labels, _summary = _ordered_leaves_and_descriptions(
            uni_model, predictor, ptype, src._X_train
        )
        total_n = sum(int(lf.n) for lf in ordered_leaves)
        is_binary = len(uni_model.class_labels) == 2

        gini_val = float(row_meta.get("gini", 0.0))
        ks_val = float(row_meta.get("ks", 0.0))
        raw_auc = row_meta.get("auc")
        auc_val = (
            float(raw_auc)
            if raw_auc is not None and math.isfinite(float(raw_auc))
            else None
        )
        mono_flag = str(
            row_meta.get(
                "monotonicity_flag",
                _compute_monotonicity_flag(uni_model, ptype, ordered_leaves),
            )
        )

        for lf in ordered_leaves:
            n_leaf = int(lf.n)
            pct_pop = (
                (100.0 * float(n_leaf) / float(total_n))
                if total_n > 0
                else 0.0
            )
            n_events = int(lf.n_events[0]) if lf.n_events else 0
            pd_val = float(lf.pd_final[0]) if lf.pd_final else 0.0
            logit_val = (
                _safe_logit(pd_val, validated_eps) if is_binary else None
            )
            table.append(
                {
                    "predictor": predictor,
                    "predictor_type": ptype.name,
                    "node_id": int(lf.node_id),
                    "split_rule": _format_leaf_split_rule(
                        uni_model, lf, predictor, ptype
                    ),
                    "n": n_leaf,
                    "pct_pop": pct_pop,
                    "n_events": n_events,
                    "pd": pd_val,
                    "logit_pd": logit_val,
                    "gini": gini_val,
                    "ks": ks_val,
                    "auc": auc_val,
                    "monotonicity_flag": mono_flag,
                }
            )
    return table


def export_univariate_bins_csv(
    session: Session,
    output_path: str,
    predictors: Sequence[str] | None = None,
    *,
    logit_eps: float | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Export the consolidated univariate bins/leaves table to atomic CSV."""
    _validate_bool("overwrite", overwrite)
    target_path = _validate_output_target(
        output_path, param_name="output_path", overwrite=overwrite
    )
    if target_path.suffix.lower() != ".csv":
        raise ValueError(
            f"[session] export_univariate_bins_csv requires a '.csv' suffix "
            f"(received: {target_path.suffix!r})"
        )

    rows = get_univariate_bins_table(
        session, predictors=predictors, logit_eps=logit_eps
    )
    meta = session._univariate_meta or {}
    out_df = pd.DataFrame(rows, columns=list(_BINS_TABLE_COLUMNS))
    _write_csv_atomic(out_df, target_path)

    selected_preds = list(dict.fromkeys(str(r["predictor"]) for r in rows))
    return {
        "output_path": str(target_path),
        "n_rows": len(rows),
        "n_predictors": len(selected_preds),
        "predictors": selected_preds,
        "columns": list(_BINS_TABLE_COLUMNS),
        "governance_mode": str(meta.get("governance_mode", "CUSTOM")),
        "validation_scheme": str(meta.get("validation_scheme", "")),
        "eval_basis": str(meta.get("eval_basis", "")),
        "validation_warning": meta.get("validation_warning"),
        "utc_timestamp": _utc_now_iso(),
    }


def _safe_python_func_slug(predictor: str, used: set[str]) -> str:
    """Create a deterministic, collision-free Python identifier suffix."""
    raw = _PY_IDENT_RE.sub("_", str(predictor)).strip("_")
    if not raw or raw[0].isdigit():
        raw = f"p_{raw}" if raw else "p_var"
    cand = raw
    suffix = 2
    while cand in used:
        cand = f"{raw}_{suffix}"
        suffix += 1
    used.add(cand)
    return cand


def _extract_eval_tree_body(py_script: str) -> tuple[str, list[str]]:
    """Extract return-type annotation and body lines of ``_eval_tree``."""
    lines = py_script.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith("def _eval_tree(row: dict) -> "):
            ret_type = line.split("-> ", 1)[1].rstrip(":").strip()
            return ret_type, lines[idx + 1 :]
    raise RuntimeError(
        "[session] unexpected Python exporter structure while bundling rules"
    )


def get_univariate_rules_bundle(
    session: Session,
    predictors: Sequence[str] | None = None,
    *,
    fmt: str = "sql",
    unseen_policy: str = "majority",
    table_name: str = "dataset",
    use_labels: bool = True,
    governance_context: Mapping[str, object] | None = None,
) -> str:
    """Build a consolidated multi-predictor rules bundle without opening tabs.

    Supports ``fmt`` in ``{'sql', 'python', 'decision', 'markdown'}`` with a
    single unified GovernanceStamp header and mandatory BANKING prudential vs.
    IFRS 9 PIT notice (DEC-59).
    """
    if not isinstance(fmt, str) or not fmt.strip():
        raise ValueError(
            f"[session] invalid fmt {fmt!r} "
            f"(valid: {_VALID_BUNDLE_FORMATS!r})"
        )
    fmt_norm = fmt.strip().lower()
    if fmt_norm not in _VALID_BUNDLE_FORMATS:
        raise ValueError(
            f"[session] invalid fmt {fmt!r} "
            f"(valid: {_VALID_BUNDLE_FORMATS!r})"
        )
    _ensure_unseen_policy(unseen_policy)
    _validate_sql_identifier(table_name, "table_name")
    _validate_bool("use_labels", use_labels)

    src, selected, uni_models, meta = _resolve_catalog_for_study_query(
        session, predictors
    )
    st = src._state
    if st.spec is None or src._imputer is None:
        raise RuntimeError(
            "[session] get_univariate_rules_bundle without spec or Training imputer"
        )
    spec_dict = dict(st.spec)
    imputer_spec = src._imputer.spec
    rows_by_pred = {str(r["predictor"]): r for r in meta.get("rows", [])}

    train_params = dict(meta.get("train_params") or src._last_train_params or {})
    apply_jeffreys = bool(train_params.get("apply_jeffreys", True))
    pd_floor = train_params.get("pd_floor", BASEL_PD_FLOOR_MIN)
    governance_mode = str(
        meta.get("governance_mode")
        or classify_governance_mode(apply_jeffreys, pd_floor)
    )
    eval_basis = str(meta.get("eval_basis", ""))
    validation_scheme = str(meta.get("validation_scheme", st.validation_scheme))
    validation_warning = meta.get("validation_warning")
    prudential = _prudential_notice(governance_mode)
    utc_ts = _utc_now_iso()
    uni_fps = {p: str(uni_models[p].params_fingerprint) for p in selected}
    extra_gov = _governance_entries(governance_context)

    stamp_pairs: list[tuple[str, str]] = [
        ("Model Scope", f"UNIVARIATE_BUNDLE ({len(selected)} predictors)"),
        ("Governance Mode", _sanitize_comment(governance_mode)),
        ("apply_jeffreys", str(apply_jeffreys)),
        ("pd_floor", repr(pd_floor)),
        ("Prudential vs. PIT Notice", _sanitize_comment(prudential)),
        ("Validation Scheme", _sanitize_comment(validation_scheme)),
        ("Evaluation Basis", _sanitize_comment(eval_basis)),
    ]
    if validation_warning:
        stamp_pairs.append(
            ("Validation Warning", _sanitize_comment(validation_warning))
        )
    stamp_pairs.extend(
        [
            ("Unseen Policy", unseen_policy),
            ("Predictors", ", ".join(_sanitize_comment(p) for p in selected)),
            (
                "Univariate Fingerprints",
                json.dumps(uni_fps, sort_keys=True, allow_nan=False),
            ),
            ("UTC Timestamp", utc_ts),
        ]
    )
    for key, val in extra_gov:
        stamp_pairs.append((f"Governance {key}", val))

    if fmt_norm == "sql":
        header_lines = [
            "-- TreeGov Univariate Rules Bundle (ANSI SQL)",
            *[f"-- {k}: {v}" for k, v in stamp_pairs],
        ]
        select_items: list[str] = ["    t.*"]
        for p in selected:
            uni_model = uni_models[p]
            ptype = spec_dict[p]
            row_meta = rows_by_pred.get(p, {})
            _ordered, bin_labels, _summary = _ordered_leaves_and_descriptions(
                uni_model, p, ptype, src._X_train
            )
            maj_leaf = (
                select_majority_leaf(uni_model)
                if unseen_policy == "majority"
                else None
            )
            maj_pd_sql = (
                _sql_literal(maj_leaf.pd_final[0])
                if maj_leaf is not None
                else None
            )
            maj_bin_sql = (
                _sql_string(bin_labels[int(maj_leaf.node_id)])
                if maj_leaf is not None
                else None
            )
            expr_pd = _sql_univariate_case_expression(
                uni_model,
                imputer_spec,
                table_alias="t",
                unseen_policy=unseen_policy,
                majority_value_sql=maj_pd_sql,
                leaf_renderer=lambda nd: _sql_literal(nd.pd_final[0]),
            )
            expr_bin = _sql_univariate_case_expression(
                uni_model,
                imputer_spec,
                table_alias="t",
                unseen_policy=unseen_policy,
                majority_value_sql=maj_bin_sql,
                leaf_renderer=lambda nd, _bl=bin_labels: _sql_string(
                    _bl[int(nd.node_id)]
                ),
            )
            pred_comment = (
                f"    -- Predictor: {_sanitize_comment(p)} ({ptype.name})"
                f" | Gini={float(row_meta.get('gini', 0.0)):.4f}"
                f" | KS={float(row_meta.get('ks', 0.0)):.4f}"
                f" | Leaves={int(row_meta.get('n_leaves', 0))}"
                f" | Monotonicity={_sanitize_comment(row_meta.get('monotonicity_flag', 'N/A'))}"
                f" | Fingerprint={_sanitize_comment(uni_model.params_fingerprint)}"
            )
            select_items.append(
                f"{pred_comment}\n    {expr_pd} AS {_sql_ident(f'pd_{p}')}"
            )
            select_items.append(f"    {expr_bin} AS {_sql_ident(f'bin_{p}')}")
        return (
            "\n".join(
                [
                    *header_lines,
                    "SELECT",
                    ",\n".join(select_items),
                    f"FROM {_sql_ident(table_name)} AS t;",
                ]
            )
            + "\n"
        )

    if fmt_norm == "python":
        py_lines: list[str] = [
            "# TreeGov Univariate Rules Bundle (Python)",
            *[f"# {k}: {v}" for k, v in stamp_pairs],
            "",
        ]
        used_slugs: set[str] = set()
        func_map: list[tuple[str, str]] = []
        bundle_ret = "float | None" if unseen_policy == "exclude" else "float"

        for p in selected:
            uni_model = uni_models[p]
            ptype = spec_dict[p]
            row_meta = rows_by_pred.get(p, {})
            slug = _safe_python_func_slug(p, used_slugs)
            fn_name = f"predict_univariate_{slug}"
            func_map.append((p, fn_name))
            raw_py = export_to_python(
                uni_model, imputer_spec, unseen_policy=unseen_policy
            )
            ret_type, body_lines = _extract_eval_tree_body(raw_py)
            py_lines.append(
                f"# Predictor: {_sanitize_comment(p)} ({ptype.name})"
                f" | Gini={float(row_meta.get('gini', 0.0)):.4f}"
                f" | KS={float(row_meta.get('ks', 0.0)):.4f}"
                f" | Fingerprint={_sanitize_comment(uni_model.params_fingerprint)}"
            )
            py_lines.append(f"def {fn_name}(row: dict) -> {ret_type}:")
            py_lines.extend(body_lines)
            py_lines.append("")
            py_lines.append("")

        py_lines.append(
            f"def score_univariate_bundle(row: dict) -> dict[str, {bundle_ret}]:"
        )
        py_lines.append("    return {")
        for p, fn_name in func_map:
            py_lines.append(f"        {p!r}: {fn_name}(row),")
        py_lines.append("    }")
        return "\n".join(py_lines) + "\n"

    if fmt_norm == "decision":
        dec_lines: list[str] = [
            "TreeGov Univariate Rules Bundle (Decision IF...THEN)",
            *[f"{k}: {v}" for k, v in stamp_pairs],
            f"Display mode: {'labels' if use_labels else 'codes'}",
            "",
        ]
        for p in selected:
            uni_model = uni_models[p]
            ptype = spec_dict[p]
            row_meta = rows_by_pred.get(p, {})
            dec_lines.append(
                f"=== Predictor: {_sanitize_comment(p)} ({ptype.name})"
                f" | Gini={float(row_meta.get('gini', 0.0)):.4f}"
                f" | KS={float(row_meta.get('ks', 0.0)):.4f}"
                f" | Leaves={int(row_meta.get('n_leaves', 0))}"
                f" | Monotonicity={_sanitize_comment(row_meta.get('monotonicity_flag', 'N/A'))} ==="
            )
            raw_dec = export_to_decision(
                uni_model,
                imputer_spec,
                unseen_policy=unseen_policy,
                use_labels=use_labels,
            )
            # Keep fingerprint, imputation, and rule lines without repeating top title.
            raw_lines = raw_dec.splitlines()
            body = [
                ln
                for ln in raw_lines
                if not ln.startswith("TreeGov Decision Rulebook")
                and not ln.startswith("Display mode:")
            ]
            dec_lines.extend(body)
            dec_lines.append("")
        return "\n".join(dec_lines).rstrip() + "\n"

    # fmt_norm == "markdown"
    md_lines: list[str] = [
        "# TreeGov Univariate Rules Bundle",
        "",
        "## Governance Stamp",
        "",
        *[f"- **{k}:** {v}" for k, v in stamp_pairs],
        "",
        "## Predictor Summary",
        "",
        "| Predictor | Type | Gini | KS | AUC | Leaves | Monotonicity | Fingerprint |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for p in selected:
        uni_model = uni_models[p]
        ptype = spec_dict[p]
        row_meta = rows_by_pred.get(p, {})
        auc_v = row_meta.get("auc")
        auc_str = (
            f"{float(auc_v):.4f}"
            if auc_v is not None and math.isfinite(float(auc_v))
            else "N/A"
        )
        md_lines.append(
            f"| `{_sanitize_comment(p)}` | {ptype.name}"
            f" | {float(row_meta.get('gini', 0.0)):.4f}"
            f" | {float(row_meta.get('ks', 0.0)):.4f}"
            f" | {auc_str}"
            f" | {int(row_meta.get('n_leaves', 0))}"
            f" | {_sanitize_comment(row_meta.get('monotonicity_flag', 'N/A'))}"
            f" | `{_sanitize_comment(uni_model.params_fingerprint)}` |"
        )
    md_lines.append("")
    for p in selected:
        uni_model = uni_models[p]
        ptype = spec_dict[p]
        md_lines.append(
            f"## Predictor: {_sanitize_comment(p)} ({ptype.name})"
        )
        md_lines.append("")
        raw_md = export_to_markdown(uni_model, unseen_policy=unseen_policy)
        # Re-level headings cleanly under the predictor section.
        for ln in raw_md.splitlines():
            if ln.startswith("# TreeGov Decision Tree"):
                continue
            if ln.startswith("## Decision Rules"):
                md_lines.append("### Decision Rules")
            else:
                md_lines.append(ln)
        md_lines.append("")
    return "\n".join(md_lines).rstrip() + "\n"
