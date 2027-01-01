"""Reproducible multi-tree project persistence in ``.tgproj`` JSON format (EXT-11 / DEC-43).

Clean-room backend module (zero Qt imports, zero blocked black-box libraries).
Enforces strict schema validation, REM-03 tree-name uniqueness and non-emptiness,
fail-closed governance mode consistency via ``classify_governance_mode``, strict
JSON serialization with ``allow_nan=False`` (UTF-8 without BOM, LF), and atomic
disk writes via temporary file in the target directory plus ``os.replace``.
"""

from __future__ import annotations

import json
import math
import numbers
import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from .imputation import ImputationSpec
from .tree_builder import TreeModel, TreeNode, classify_governance_mode
from .types import SplitConfig, SurrogateRule

__all__ = [
    "MAX_TGPROJ_BYTES",
    "MAX_TGPROJ_TREES",
    "PROJECT_FILE_SUFFIX",
    "PROJECT_SCHEMA_VERSION",
    "SUPPORTED_SCHEMA_VERSIONS",
    "deserialize_imputation_spec",
    "deserialize_tree_model",
    "load_project",
    "save_project",
    "serialize_imputation_spec",
    "serialize_tree_model",
    "validate_project_manifest",
]

PROJECT_SCHEMA_VERSION: str = "2.0"
SUPPORTED_SCHEMA_VERSIONS: frozenset[str] = frozenset({"1.0", "2.0"})
PROJECT_FILE_SUFFIX: str = ".tgproj"
MAX_TGPROJ_BYTES: int = 100 * 1024 * 1024
MAX_TGPROJ_TREES: int = 200

_VALID_GOVERNANCE_MODES: frozenset[str] = frozenset(
    {"BANKING", "RESEARCH", "CUSTOM"}
)
_VALID_MODEL_SCOPES: frozenset[str] = frozenset(
    {"MULTIVARIATE", "UNIVARIATE"}
)
_VALID_VALIDATION_SCHEMES: frozenset[str] = frozenset(
    {"holdout", "cv", "none"}
)
_ISO8601_UTC_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$"
)
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_REQUIRED_TOP_KEYS: frozenset[str] = frozenset(
    {"schema_version", "dataset_ref", "trees", "utc_timestamp"}
)
_ALLOWED_TOP_KEYS: frozenset[str] = _REQUIRED_TOP_KEYS | frozenset(
    {"dataset_sha256", "dataset_n_rows"}
)
_REQUIRED_TREE_KEYS: frozenset[str] = frozenset(
    {
        "name",
        "engine",
        "train_params",
        "seed",
        "governance_mode",
        "apply_jeffreys",
        "pd_floor",
        "params_fingerprint",
        "manual_overrides",
    }
)


def _is_bool_like(value: object) -> bool:
    """Return True for builtin bool or NumPy bool_ scalars."""
    return isinstance(value, bool) or type(value).__name__ == "bool_"


def _validate_finite_json_value(value: object, context: str) -> object:
    """Recursively validate and normalize a value to finite JSON-native types."""
    if value is None or isinstance(value, str):
        return value
    if _is_bool_like(value):
        return bool(value)
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        fval = float(value)
        if not math.isfinite(fval):
            raise ValueError(
                f"[project_io] non-finite numeric value at {context}: {value!r}"
            )
        return fval
    if isinstance(value, Mapping):
        result: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(
                    f"[project_io] mapping key at {context} must be a string: "
                    f"{key!r}"
                )
            result[key] = _validate_finite_json_value(
                item, f"{context}.{key}"
            )
        return result
    if isinstance(value, (list, tuple)):
        return [
            _validate_finite_json_value(item, f"{context}[{idx}]")
            for idx, item in enumerate(value)
        ]
    raise TypeError(
        f"[project_io] unsupported JSON value type at {context}: "
        f"{type(value).__name__}"
    )


def _validate_manual_overrides(
    raw_overrides: object, context: str
) -> list[list[object]]:
    """Validate manual_overrides as a sequence of canonical 6-tuples."""
    if isinstance(raw_overrides, (str, bytes)) or not isinstance(
        raw_overrides, Sequence
    ):
        raise ValueError(
            f"[project_io] {context} must be a sequence of 6-element entries"
        )
    normalized: list[list[object]] = []
    for idx, entry in enumerate(raw_overrides):
        if isinstance(entry, (str, bytes)) or not isinstance(entry, Sequence):
            raise ValueError(
                f"[project_io] {context}[{idx}] must be a 6-element sequence"
            )
        if len(entry) != 6:
            raise ValueError(
                f"[project_io] {context}[{idx}] must have exactly 6 elements "
                f"(got {len(entry)})"
            )
        ts, node_id, action, params_str, fp_before, fp_after = entry
        if not isinstance(ts, str) or not ts.strip():
            raise ValueError(
                f"[project_io] {context}[{idx}][0] timestamp must be a "
                "non-empty string"
            )
        if _is_bool_like(node_id) or not isinstance(node_id, numbers.Integral):
            raise ValueError(
                f"[project_io] {context}[{idx}][1] node_id must be an integer"
            )
        if int(node_id) < 0:
            raise ValueError(
                f"[project_io] {context}[{idx}][1] node_id must be >= 0"
            )
        for pos, field_name, field_val in (
            (2, "action", action),
            (3, "params_str", params_str),
            (4, "fp_before", fp_before),
            (5, "fp_after", fp_after),
        ):
            if not isinstance(field_val, str):
                raise ValueError(
                    f"[project_io] {context}[{idx}][{pos}] {field_name} must "
                    "be a string"
                )
        if not action.strip():
            raise ValueError(
                f"[project_io] {context}[{idx}][2] action must be non-empty"
            )
        normalized.append(
            [ts, int(node_id), action, params_str, fp_before, fp_after]
        )
    return normalized


def _req_int(value: object, context: str, *, min_val: int | None = None) -> int:
    """Validate a non-boolean integer scalar."""
    if _is_bool_like(value) or not isinstance(value, numbers.Integral):
        raise ValueError(f"[project_io] {context} must be an integer (got {value!r})")
    iv = int(value)
    if min_val is not None and iv < min_val:
        raise ValueError(f"[project_io] {context} must be >= {min_val} (got {iv})")
    return iv


def _req_float(value: object, context: str) -> float:
    """Validate a non-boolean finite float scalar."""
    if _is_bool_like(value) or not isinstance(value, numbers.Real):
        raise ValueError(f"[project_io] {context} must be a finite number (got {value!r})")
    fv = float(value)
    if not math.isfinite(fv):
        raise ValueError(f"[project_io] non-finite numeric value at {context}: {value!r}")
    return fv


def _serialize_split_config(cfg: SplitConfig) -> dict[str, object]:
    """Serialize a SplitConfig into a finite JSON-safe dictionary."""
    branches = (
        None
        if cfg.branches is None
        else [
            [_validate_finite_json_value(v, "split.branches") for v in grp]
            for grp in cfg.branches
        ]
    )
    return {
        "predictor": str(cfg.predictor),
        "method": str(cfg.method),
        "statistic": _req_float(cfg.statistic, "split.statistic"),
        "statistic_name": str(cfg.statistic_name),
        "df": [int(d) for d in cfg.df],
        "parent_n": int(cfg.parent_n),
        "child_ns": [int(c) for c in cfg.child_ns],
        "p_value": None if cfg.p_value is None else _req_float(cfg.p_value, "split.p_value"),
        "p_value_adjusted": (
            None
            if cfg.p_value_adjusted is None
            else _req_float(cfg.p_value_adjusted, "split.p_value_adjusted")
        ),
        "bonferroni_multiplier": (
            None if cfg.bonferroni_multiplier is None else int(cfg.bonferroni_multiplier)
        ),
        "n_merges": None if cfg.n_merges is None else int(cfg.n_merges),
        "threshold": (
            None if cfg.threshold is None else _req_float(cfg.threshold, "split.threshold")
        ),
        "branches": branches,
        "impurity_gain": (
            None
            if cfg.impurity_gain is None
            else _req_float(cfg.impurity_gain, "split.impurity_gain")
        ),
        "bin_edges": [_req_float(e, "split.bin_edges") for e in cfg.bin_edges],
    }


def _deserialize_split_config(data: object, context: str) -> SplitConfig:
    """Validate and reconstruct a SplitConfig from a JSON mapping."""
    if not isinstance(data, Mapping):
        raise ValueError(f"[project_io] {context} must be a mapping")
    required = {
        "predictor",
        "method",
        "statistic",
        "statistic_name",
        "df",
        "parent_n",
        "child_ns",
    }
    missing = sorted(required - set(data.keys()))
    if missing:
        raise ValueError(f"[project_io] {context} missing keys: {missing!r}")
    raw_df = data["df"]
    if isinstance(raw_df, (str, bytes)) or not isinstance(raw_df, Sequence):
        raise ValueError(f"[project_io] {context}.df must be a sequence")
    raw_cns = data["child_ns"]
    if isinstance(raw_cns, (str, bytes)) or not isinstance(raw_cns, Sequence):
        raise ValueError(f"[project_io] {context}.child_ns must be a sequence")
    raw_branches = data.get("branches")
    branches: tuple[tuple[object, ...], ...] | None
    if raw_branches is None:
        branches = None
    elif isinstance(raw_branches, (str, bytes)) or not isinstance(raw_branches, Sequence):
        raise ValueError(f"[project_io] {context}.branches must be a sequence or None")
    else:
        parsed_groups: list[tuple[object, ...]] = []
        for gi, grp in enumerate(raw_branches):
            if isinstance(grp, (str, bytes)) or not isinstance(grp, Sequence):
                raise ValueError(f"[project_io] {context}.branches[{gi}] must be a sequence")
            parsed_groups.append(
                tuple(
                    _validate_finite_json_value(v, f"{context}.branches[{gi}]")
                    for v in grp
                )
            )
        branches = tuple(parsed_groups)
    raw_edges = data.get("bin_edges", ())
    if isinstance(raw_edges, (str, bytes)) or not isinstance(raw_edges, Sequence):
        raise ValueError(f"[project_io] {context}.bin_edges must be a sequence")
    return SplitConfig(
        predictor=str(data["predictor"]),
        method=str(data["method"]),  # type: ignore[arg-type]
        statistic=_req_float(data["statistic"], f"{context}.statistic"),
        statistic_name=str(data["statistic_name"]),  # type: ignore[arg-type]
        df=tuple(_req_int(d, f"{context}.df[{i}]") for i, d in enumerate(raw_df)),
        parent_n=_req_int(data["parent_n"], f"{context}.parent_n", min_val=1),
        child_ns=tuple(_req_int(c, f"{context}.child_ns[{i}]", min_val=1) for i, c in enumerate(raw_cns)),
        p_value=(
            None
            if data.get("p_value") is None
            else _req_float(data["p_value"], f"{context}.p_value")
        ),
        p_value_adjusted=(
            None
            if data.get("p_value_adjusted") is None
            else _req_float(data["p_value_adjusted"], f"{context}.p_value_adjusted")
        ),
        bonferroni_multiplier=(
            None
            if data.get("bonferroni_multiplier") is None
            else _req_int(data["bonferroni_multiplier"], f"{context}.bonferroni_multiplier", min_val=1)
        ),
        n_merges=(
            None
            if data.get("n_merges") is None
            else _req_int(data["n_merges"], f"{context}.n_merges", min_val=0)
        ),
        threshold=(
            None
            if data.get("threshold") is None
            else _req_float(data["threshold"], f"{context}.threshold")
        ),
        branches=branches,  # type: ignore[arg-type]
        impurity_gain=(
            None
            if data.get("impurity_gain") is None
            else _req_float(data["impurity_gain"], f"{context}.impurity_gain")
        ),
        bin_edges=tuple(_req_float(e, f"{context}.bin_edges[{i}]") for i, e in enumerate(raw_edges)),
    )


def _serialize_surrogate_rule(rule: SurrogateRule) -> dict[str, object]:
    """Serialize a SurrogateRule into a finite JSON-safe dictionary."""
    return {
        "split": _serialize_split_config(rule.split),
        "agreement": _req_float(rule.agreement, "surrogate.agreement"),
        "majority_agreement": _req_float(rule.majority_agreement, "surrogate.majority_agreement"),
        "n_used": int(rule.n_used),
        "invert": bool(rule.invert),
    }


def _deserialize_surrogate_rule(data: object, context: str) -> SurrogateRule:
    """Validate and reconstruct a SurrogateRule from a JSON mapping."""
    if not isinstance(data, Mapping):
        raise ValueError(f"[project_io] {context} must be a mapping")
    required = {"split", "agreement", "majority_agreement", "n_used", "invert"}
    missing = sorted(required - set(data.keys()))
    if missing:
        raise ValueError(f"[project_io] {context} missing keys: {missing!r}")
    if not _is_bool_like(data["invert"]):
        raise ValueError(f"[project_io] {context}.invert must be a boolean")
    return SurrogateRule(
        split=_deserialize_split_config(data["split"], f"{context}.split"),
        agreement=_req_float(data["agreement"], f"{context}.agreement"),
        majority_agreement=_req_float(data["majority_agreement"], f"{context}.majority_agreement"),
        n_used=_req_int(data["n_used"], f"{context}.n_used", min_val=1),
        invert=bool(data["invert"]),
    )


def serialize_tree_model(
    tree: TreeModel,
    *,
    target: str | None = None,
    target_type: str | None = None,
    predictors: Sequence[str] | None = None,
) -> dict[str, object]:
    """Serialize a TreeModel into a pure, zero-pickle, finite JSON-safe dict (DEC-78)."""
    if not isinstance(tree, TreeModel):
        raise TypeError(f"[project_io] expected TreeModel, got {type(tree).__name__}")
    nodes_out: list[dict[str, object]] = []
    for nd in tree.nodes:
        pd_raw = [
            float(k / nd.n) if nd.n > 0 else 0.0
            for k in nd.n_events
        ]
        nodes_out.append(
            {
                "node_id": int(nd.node_id),
                "depth": int(nd.depth),
                "parent_id": None if nd.parent_id is None else int(nd.parent_id),
                "n": int(nd.n),
                "n_events": [int(k) for k in nd.n_events],
                "w_events": [_req_float(w, f"node[{nd.node_id}].w_events") for w in nd.w_events],
                "pd_raw": pd_raw,
                "pd_jeffreys": [_req_float(p, f"node[{nd.node_id}].pd_jeffreys") for p in nd.pd_jeffreys],
                "pd_final": [_req_float(p, f"node[{nd.node_id}].pd_final") for p in nd.pd_final],
                "class_labels": [str(lbl) for lbl in nd.class_labels],
                "is_leaf": bool(nd.is_leaf),
                "split": None if nd.split is None else _serialize_split_config(nd.split),
                "child_ids": [int(cid) for cid in nd.child_ids],
                "leaf_reason": None if nd.leaf_reason is None else str(nd.leaf_reason),
                "surrogates": [_serialize_surrogate_rule(s) for s in nd.surrogates],
                "predicted_class_index": (
                    None if nd.predicted_class_index is None else int(nd.predicted_class_index)
                ),
            }
        )
    out: dict[str, object] = {
        "root_id": int(tree.root_id),
        "method": str(tree.method),
        "params_fingerprint": str(tree.params_fingerprint),
        "class_labels": [str(lbl) for lbl in tree.class_labels],
        "target_class": _validate_finite_json_value(tree.target_class, "tree.target_class"),
        "target_class_index": int(tree.target_class_index),
        "cost_matrix": [
            [_req_float(v, "tree.cost_matrix") for v in row]
            for row in tree.cost_matrix
        ],
        "priors_mode": str(tree.priors_mode),
        "priors_vector": [_req_float(v, "tree.priors_vector") for v in tree.priors_vector],
        "adjust_priors_by_costs": bool(tree.adjust_priors_by_costs),
        "nodes": nodes_out,
    }
    if target is not None:
        out["target"] = str(target)
    if target_type is not None:
        out["target_type"] = str(target_type)
    if predictors is not None:
        out["predictors"] = [str(p) for p in predictors]
    return out


def deserialize_tree_model(data: Mapping[str, object]) -> TreeModel:
    """Validate and reconstruct an immutable TreeModel from a serialized dict (DEC-78)."""
    if not isinstance(data, Mapping):
        raise ValueError("[project_io] tree_snapshot must be a mapping")
    required = {
        "root_id",
        "method",
        "params_fingerprint",
        "class_labels",
        "target_class",
        "target_class_index",
        "nodes",
    }
    missing = sorted(required - set(data.keys()))
    if missing:
        raise ValueError(f"[project_io] tree_snapshot missing required keys: {missing!r}")

    raw_labels = data["class_labels"]
    if isinstance(raw_labels, (str, bytes)) or not isinstance(raw_labels, Sequence):
        raise ValueError("[project_io] tree_snapshot.class_labels must be a sequence")
    class_labels = tuple(str(lbl) for lbl in raw_labels)

    raw_tc = data["target_class"]
    if isinstance(raw_tc, str):
        target_class: int | str = raw_tc
    elif not _is_bool_like(raw_tc) and isinstance(raw_tc, numbers.Integral):
        target_class = int(raw_tc)
    else:
        raise ValueError(
            f"[project_io] tree_snapshot.target_class must be int or str (got {raw_tc!r})"
        )

    raw_nodes = data["nodes"]
    if isinstance(raw_nodes, (str, bytes)) or not isinstance(raw_nodes, Sequence) or not raw_nodes:
        raise ValueError("[project_io] tree_snapshot.nodes must be a non-empty sequence")

    nodes: list[TreeNode] = []
    for idx, raw_nd in enumerate(raw_nodes):
        nctx = f"tree_snapshot.nodes[{idx}]"
        if not isinstance(raw_nd, Mapping):
            raise ValueError(f"[project_io] {nctx} must be a mapping")
        req_nd = {
            "node_id",
            "depth",
            "parent_id",
            "n",
            "n_events",
            "pd_jeffreys",
            "pd_final",
            "class_labels",
            "is_leaf",
            "split",
            "child_ids",
            "leaf_reason",
        }
        miss_nd = sorted(req_nd - set(raw_nd.keys()))
        if miss_nd:
            raise ValueError(f"[project_io] {nctx} missing keys: {miss_nd!r}")
        if not _is_bool_like(raw_nd["is_leaf"]):
            raise ValueError(f"[project_io] {nctx}.is_leaf must be a boolean")
        raw_parent = raw_nd["parent_id"]
        parent_id = None if raw_parent is None else _req_int(raw_parent, f"{nctx}.parent_id", min_val=0)
        raw_nev = raw_nd["n_events"]
        raw_wev = raw_nd.get("w_events", ())
        raw_pdj = raw_nd["pd_jeffreys"]
        raw_pdf = raw_nd["pd_final"]
        raw_clbl = raw_nd["class_labels"]
        raw_cids = raw_nd["child_ids"]
        raw_surrs = raw_nd.get("surrogates", ())
        for fname, seq in (
            ("n_events", raw_nev),
            ("w_events", raw_wev),
            ("pd_jeffreys", raw_pdj),
            ("pd_final", raw_pdf),
            ("class_labels", raw_clbl),
            ("child_ids", raw_cids),
            ("surrogates", raw_surrs),
        ):
            if isinstance(seq, (str, bytes)) or not isinstance(seq, Sequence):
                raise ValueError(f"[project_io] {nctx}.{fname} must be a sequence")
        raw_pred_idx = raw_nd.get("predicted_class_index")
        pred_idx = (
            None
            if raw_pred_idx is None
            else _req_int(raw_pred_idx, f"{nctx}.predicted_class_index", min_val=0)
        )
        raw_reason = raw_nd["leaf_reason"]
        if raw_reason is not None and not isinstance(raw_reason, str):
            raise ValueError(f"[project_io] {nctx}.leaf_reason must be str or None")
        split_obj = (
            None
            if raw_nd["split"] is None
            else _deserialize_split_config(raw_nd["split"], f"{nctx}.split")
        )
        nodes.append(
            TreeNode(
                node_id=_req_int(raw_nd["node_id"], f"{nctx}.node_id", min_val=0),
                depth=_req_int(raw_nd["depth"], f"{nctx}.depth", min_val=0),
                parent_id=parent_id,
                n=_req_int(raw_nd["n"], f"{nctx}.n", min_val=0),
                n_events=tuple(_req_int(v, f"{nctx}.n_events[{i}]", min_val=0) for i, v in enumerate(raw_nev)),
                pd_jeffreys=tuple(_req_float(v, f"{nctx}.pd_jeffreys[{i}]") for i, v in enumerate(raw_pdj)),
                pd_final=tuple(_req_float(v, f"{nctx}.pd_final[{i}]") for i, v in enumerate(raw_pdf)),
                class_labels=tuple(str(v) for v in raw_clbl),
                is_leaf=bool(raw_nd["is_leaf"]),
                split=split_obj,
                child_ids=tuple(_req_int(c, f"{nctx}.child_ids[{i}]", min_val=0) for i, c in enumerate(raw_cids)),
                leaf_reason=raw_reason,
                w_events=tuple(_req_float(v, f"{nctx}.w_events[{i}]") for i, v in enumerate(raw_wev)),
                surrogates=tuple(
                    _deserialize_surrogate_rule(s, f"{nctx}.surrogates[{i}]")
                    for i, s in enumerate(raw_surrs)
                ),
                predicted_class_index=pred_idx,
            )
        )

    raw_cm = data.get("cost_matrix", ())
    if isinstance(raw_cm, (str, bytes)) or not isinstance(raw_cm, Sequence):
        raise ValueError("[project_io] tree_snapshot.cost_matrix must be a sequence")
    cost_matrix: list[tuple[float, ...]] = []
    for ri, row in enumerate(raw_cm):
        if isinstance(row, (str, bytes)) or not isinstance(row, Sequence):
            raise ValueError(f"[project_io] tree_snapshot.cost_matrix[{ri}] must be a sequence")
        cost_matrix.append(
            tuple(_req_float(v, f"tree_snapshot.cost_matrix[{ri}][{ci}]") for ci, v in enumerate(row))
        )

    raw_pv = data.get("priors_vector", ())
    if isinstance(raw_pv, (str, bytes)) or not isinstance(raw_pv, Sequence):
        raise ValueError("[project_io] tree_snapshot.priors_vector must be a sequence")
    priors_vector = tuple(
        _req_float(v, f"tree_snapshot.priors_vector[{i}]") for i, v in enumerate(raw_pv)
    )
    raw_adj = data.get("adjust_priors_by_costs", False)
    if not _is_bool_like(raw_adj):
        raise ValueError("[project_io] tree_snapshot.adjust_priors_by_costs must be a boolean")

    return TreeModel(
        root_id=_req_int(data["root_id"], "tree_snapshot.root_id", min_val=0),
        nodes=tuple(nodes),
        method=str(data["method"]),
        params_fingerprint=str(data["params_fingerprint"]),
        class_labels=class_labels,
        target_class=target_class,
        target_class_index=_req_int(data["target_class_index"], "tree_snapshot.target_class_index", min_val=0),
        cost_matrix=tuple(cost_matrix),
        priors_mode=str(data.get("priors_mode", "training")),
        priors_vector=priors_vector,
        adjust_priors_by_costs=bool(raw_adj),
    )


def serialize_imputation_spec(spec: ImputationSpec) -> dict[str, object]:
    """Serialize an ImputationSpec into a finite JSON-safe dict (DEC-78)."""
    if not isinstance(spec, ImputationSpec):
        raise TypeError(f"[project_io] expected ImputationSpec, got {type(spec).__name__}")
    return {
        "means": {str(k): _req_float(v, f"imputer_spec.means.{k}") for k, v in spec.means.items()},
        "modes": {
            str(k): _validate_finite_json_value(v, f"imputer_spec.modes.{k}")
            for k, v in spec.modes.items()
        },
        "fitted_n": _req_int(spec.fitted_n, "imputer_spec.fitted_n", min_val=0),
    }


def deserialize_imputation_spec(data: Mapping[str, object]) -> ImputationSpec:
    """Validate and reconstruct an ImputationSpec from a JSON mapping (DEC-78)."""
    if not isinstance(data, Mapping):
        raise ValueError("[project_io] imputer_spec must be a mapping")
    required = {"means", "modes", "fitted_n"}
    missing = sorted(required - set(data.keys()))
    if missing:
        raise ValueError(f"[project_io] imputer_spec missing keys: {missing!r}")
    raw_means = data["means"]
    raw_modes = data["modes"]
    if not isinstance(raw_means, Mapping):
        raise ValueError("[project_io] imputer_spec.means must be a mapping")
    if not isinstance(raw_modes, Mapping):
        raise ValueError("[project_io] imputer_spec.modes must be a mapping")
    means: dict[str, float] = {}
    for k, v in raw_means.items():
        if not isinstance(k, str):
            raise ValueError(f"[project_io] imputer_spec.means key must be str: {k!r}")
        means[k] = _req_float(v, f"imputer_spec.means.{k}")
    modes: dict[str, object] = {}
    for k, v in raw_modes.items():
        if not isinstance(k, str):
            raise ValueError(f"[project_io] imputer_spec.modes key must be str: {k!r}")
        norm_v = _validate_finite_json_value(v, f"imputer_spec.modes.{k}")
        if norm_v is None or isinstance(norm_v, (list, dict)):
            raise ValueError(
                f"[project_io] imputer_spec.modes.{k} must be a hashable scalar (got {v!r})"
            )
        modes[k] = norm_v
    return ImputationSpec(
        means=means,
        modes=modes,  # type: ignore[arg-type]
        fitted_n=_req_int(data["fitted_n"], "imputer_spec.fitted_n", min_val=0),
    )


def _validate_tree_entry(
    tree_id: str,
    entry: object,
    seen_names: set[str],
) -> dict[str, object]:
    """Validate and normalize a single tree record inside ``trees``."""
    ctx = f"trees[{tree_id!r}]"
    if not isinstance(entry, Mapping):
        raise ValueError(f"[project_io] {ctx} must be a mapping")
    missing = sorted(_REQUIRED_TREE_KEYS - set(entry.keys()))
    if missing:
        raise ValueError(
            f"[project_io] {ctx} is missing required keys: {missing!r}"
        )

    # REM-03: non-empty, non-whitespace, and unique tree name across project.
    raw_name = entry["name"]
    if not isinstance(raw_name, str) or not raw_name.strip():
        raise ValueError(
            f"[project_io] {ctx}.name must be a non-empty string (REM-03)"
        )
    norm_name = raw_name.strip()
    fold_name = norm_name.casefold()
    if fold_name in seen_names:
        raise ValueError(
            f"[project_io] duplicate tree name {norm_name!r} across project "
            "(REM-03)"
        )
    seen_names.add(fold_name)

    engine = entry["engine"]
    if not isinstance(engine, str) or not engine.strip():
        raise ValueError(
            f"[project_io] {ctx}.engine must be a non-empty string"
        )

    raw_train_params = entry["train_params"]
    if raw_train_params is None:
        train_params: object = None
    elif not isinstance(raw_train_params, Mapping):
        raise ValueError(
            f"[project_io] {ctx}.train_params must be a mapping or None"
        )
    else:
        train_params = _validate_finite_json_value(
            raw_train_params, f"{ctx}.train_params"
        )

    raw_seed = entry["seed"]
    if raw_seed is None:
        seed: int | None = None
    elif _is_bool_like(raw_seed) or not isinstance(raw_seed, numbers.Integral):
        raise ValueError(f"[project_io] {ctx}.seed must be an integer or None")
    else:
        seed = int(raw_seed)

    gov_mode = entry["governance_mode"]
    if not isinstance(gov_mode, str) or gov_mode not in _VALID_GOVERNANCE_MODES:
        raise ValueError(
            f"[project_io] {ctx}.governance_mode must be one of "
            f"{sorted(_VALID_GOVERNANCE_MODES)!r} (received: {gov_mode!r})"
        )

    raw_jeffreys = entry["apply_jeffreys"]
    if not _is_bool_like(raw_jeffreys):
        raise ValueError(
            f"[project_io] {ctx}.apply_jeffreys must be a boolean"
        )
    apply_jeffreys = bool(raw_jeffreys)

    raw_pd_floor = entry["pd_floor"]
    if raw_pd_floor is None:
        pd_floor: float | None = None
    elif _is_bool_like(raw_pd_floor) or not isinstance(
        raw_pd_floor, numbers.Real
    ):
        raise ValueError(
            f"[project_io] {ctx}.pd_floor must be a finite float in [0, 0.5) "
            "or None"
        )
    else:
        pd_floor_f = float(raw_pd_floor)
        if not math.isfinite(pd_floor_f) or not (0.0 <= pd_floor_f < 0.5):
            raise ValueError(
                f"[project_io] {ctx}.pd_floor must be finite in [0, 0.5) "
                f"(received: {raw_pd_floor!r})"
            )
        pd_floor = pd_floor_f

    effective_mode = classify_governance_mode(apply_jeffreys, pd_floor)
    if effective_mode != gov_mode:
        raise ValueError(
            f"[project_io] {ctx} governance_mode={gov_mode!r} is inconsistent "
            f"with apply_jeffreys={apply_jeffreys!r} and pd_floor={pd_floor!r} "
            f"(resolved: {effective_mode!r})"
        )

    params_fp = entry["params_fingerprint"]
    if not isinstance(params_fp, str) or not params_fp.strip():
        raise ValueError(
            f"[project_io] {ctx}.params_fingerprint must be a non-empty string"
        )

    overrides = _validate_manual_overrides(
        entry["manual_overrides"], f"{ctx}.manual_overrides"
    )

    normalized_entry: dict[str, object] = {
        "name": norm_name,
        "engine": engine.strip(),
        "train_params": train_params,
        "seed": seed,
        "governance_mode": gov_mode,
        "apply_jeffreys": apply_jeffreys,
        "pd_floor": pd_floor,
        "params_fingerprint": params_fp.strip(),
        "manual_overrides": overrides,
    }
    for optional_key in ("split_config", "split_configs", "spec", "partition"):
        if optional_key in entry:
            normalized_entry[optional_key] = _validate_finite_json_value(
                entry[optional_key], f"{ctx}.{optional_key}"
            )

    # Schema v2 optional persisted tree artifacts (DEC-78).
    if "tree_snapshot" in entry:
        raw_snap = entry["tree_snapshot"]
        if raw_snap is None:
            normalized_entry["tree_snapshot"] = None
        else:
            deserialize_tree_model(raw_snap)  # type: ignore[arg-type]
            normalized_entry["tree_snapshot"] = _validate_finite_json_value(
                raw_snap, f"{ctx}.tree_snapshot"
            )
    if "pruned_tree_snapshot" in entry:
        raw_psnap = entry["pruned_tree_snapshot"]
        if raw_psnap is None:
            normalized_entry["pruned_tree_snapshot"] = None
        else:
            deserialize_tree_model(raw_psnap)  # type: ignore[arg-type]
            normalized_entry["pruned_tree_snapshot"] = _validate_finite_json_value(
                raw_psnap, f"{ctx}.pruned_tree_snapshot"
            )
    if "prune_alpha" in entry:
        raw_pa = entry["prune_alpha"]
        if raw_pa is None:
            normalized_entry["prune_alpha"] = None
        else:
            pa_f = _req_float(raw_pa, f"{ctx}.prune_alpha")
            if pa_f < 0.0:
                raise ValueError(
                    f"[project_io] {ctx}.prune_alpha must be >= 0.0 (got {pa_f})"
                )
            normalized_entry["prune_alpha"] = pa_f

    if "model_scope" in entry:
        raw_scope = entry["model_scope"]
        if not isinstance(raw_scope, str) or raw_scope not in _VALID_MODEL_SCOPES:
            raise ValueError(
                f"[project_io] {ctx}.model_scope must be one of "
                f"{sorted(_VALID_MODEL_SCOPES)!r} (received: {raw_scope!r})"
            )
        normalized_entry["model_scope"] = raw_scope
    if "univariate_predictor" in entry:
        raw_up = entry["univariate_predictor"]
        if raw_up is None:
            normalized_entry["univariate_predictor"] = None
        elif isinstance(raw_up, str) and raw_up.strip():
            normalized_entry["univariate_predictor"] = raw_up.strip()
        else:
            raise ValueError(
                f"[project_io] {ctx}.univariate_predictor must be a non-empty string or None"
            )
    if normalized_entry.get("model_scope") == "UNIVARIATE":
        if not normalized_entry.get("univariate_predictor"):
            raise ValueError(
                f"[project_io] {ctx} with model_scope='UNIVARIATE' requires a non-empty univariate_predictor"
            )
    elif normalized_entry.get("model_scope") == "MULTIVARIATE":
        if normalized_entry.get("univariate_predictor") is not None:
            raise ValueError(
                f"[project_io] {ctx} with model_scope='MULTIVARIATE' forbids univariate_predictor"
            )

    if "imputer_spec" in entry:
        raw_imp = entry["imputer_spec"]
        if raw_imp is None:
            normalized_entry["imputer_spec"] = None
        else:
            deserialize_imputation_spec(raw_imp)  # type: ignore[arg-type]
            normalized_entry["imputer_spec"] = _validate_finite_json_value(
                raw_imp, f"{ctx}.imputer_spec"
            )

    if "summary_metrics" in entry:
        raw_sm = entry["summary_metrics"]
        if raw_sm is None:
            normalized_entry["summary_metrics"] = None
        elif not isinstance(raw_sm, Mapping):
            raise ValueError(f"[project_io] {ctx}.summary_metrics must be a mapping or None")
        else:
            normalized_entry["summary_metrics"] = _validate_finite_json_value(
                raw_sm, f"{ctx}.summary_metrics"
            )

    if "dataset_n_rows" in entry:
        raw_dnr = entry["dataset_n_rows"]
        if raw_dnr is None:
            normalized_entry["dataset_n_rows"] = None
        else:
            normalized_entry["dataset_n_rows"] = _req_int(
                raw_dnr, f"{ctx}.dataset_n_rows", min_val=0
            )

    # Schema v2 optional training / rehydration metadata (DEC-80).
    if "engine_params" in entry:
        raw_ep = entry["engine_params"]
        if raw_ep is None:
            normalized_entry["engine_params"] = None
        elif not isinstance(raw_ep, Mapping):
            raise ValueError(
                f"[project_io] {ctx}.engine_params must be a mapping or None"
            )
        else:
            normalized_entry["engine_params"] = _validate_finite_json_value(
                raw_ep, f"{ctx}.engine_params"
            )

    if "validation_scheme" in entry:
        raw_vs = entry["validation_scheme"]
        if raw_vs is None:
            normalized_entry["validation_scheme"] = None
        elif (
            not isinstance(raw_vs, str)
            or raw_vs.strip().lower() not in _VALID_VALIDATION_SCHEMES
        ):
            raise ValueError(
                f"[project_io] {ctx}.validation_scheme must be one of "
                f"{sorted(_VALID_VALIDATION_SCHEMES)!r} or None "
                f"(received: {raw_vs!r})"
            )
        else:
            normalized_entry["validation_scheme"] = raw_vs.strip().lower()

    for opt_col in ("weight_col", "population_col"):
        if opt_col in entry:
            raw_col = entry[opt_col]
            if raw_col is None:
                normalized_entry[opt_col] = None
            elif isinstance(raw_col, str) and raw_col.strip():
                normalized_entry[opt_col] = raw_col.strip()
            else:
                raise ValueError(
                    f"[project_io] {ctx}.{opt_col} must be a non-empty string or None"
                )

    if "population_ok_values" in entry:
        raw_pok = entry["population_ok_values"]
        if raw_pok is None:
            normalized_entry["population_ok_values"] = None
        elif isinstance(raw_pok, (str, bytes)) or not isinstance(
            raw_pok, Sequence
        ):
            raise ValueError(
                f"[project_io] {ctx}.population_ok_values must be a sequence of strings or None"
            )
        else:
            normalized_entry["population_ok_values"] = [
                str(v) for v in raw_pok
            ]

    if "intervals" in entry:
        raw_iv = entry["intervals"]
        if raw_iv is None:
            normalized_entry["intervals"] = None
        elif not isinstance(raw_iv, Mapping):
            raise ValueError(
                f"[project_io] {ctx}.intervals must be a mapping or None"
            )
        else:
            norm_iv: dict[str, list[float]] = {}
            for pred_key, edges in raw_iv.items():
                if not isinstance(pred_key, str) or not pred_key.strip():
                    raise ValueError(
                        f"[project_io] {ctx}.intervals key must be a non-empty string: {pred_key!r}"
                    )
                if isinstance(edges, (str, bytes)) or not isinstance(
                    edges, Sequence
                ):
                    raise ValueError(
                        f"[project_io] {ctx}.intervals.{pred_key} must be a sequence of finite numbers"
                    )
                norm_iv[pred_key] = [
                    _req_float(e, f"{ctx}.intervals.{pred_key}[{i}]")
                    for i, e in enumerate(edges)
                ]
            normalized_entry["intervals"] = norm_iv

    if "class_labels" in entry:
        raw_cl = entry["class_labels"]
        if raw_cl is None:
            normalized_entry["class_labels"] = None
        else:
            normalized_entry["class_labels"] = _validate_finite_json_value(
                raw_cl, f"{ctx}.class_labels"
            )

    return normalized_entry


def validate_project_manifest(
    manifest: Mapping[str, object],
) -> dict[str, object]:
    """Validate and normalize a ``.tgproj`` project manifest dictionary."""
    if not isinstance(manifest, Mapping):
        raise TypeError("[project_io] manifest must be a Mapping")

    missing = sorted(_REQUIRED_TOP_KEYS - set(manifest.keys()))
    if missing:
        raise ValueError(
            f"[project_io] manifest is missing required keys: {missing!r}"
        )
    unknown = sorted(set(manifest.keys()) - _ALLOWED_TOP_KEYS)
    if unknown:
        raise ValueError(
            f"[project_io] manifest contains unknown top-level keys: {unknown!r}"
        )

    schema_version = manifest["schema_version"]
    if (
        not isinstance(schema_version, str)
        or schema_version not in SUPPORTED_SCHEMA_VERSIONS
    ):
        raise ValueError(
            f"[project_io] unsupported schema_version: {schema_version!r} "
            f"(supported: {sorted(SUPPORTED_SCHEMA_VERSIONS)!r})"
        )

    dataset_ref = manifest["dataset_ref"]
    if (
        not isinstance(dataset_ref, str)
        or not dataset_ref.strip()
        or "\x00" in dataset_ref
    ):
        raise ValueError(
            "[project_io] dataset_ref must be a non-empty string without null bytes"
        )

    raw_sha = manifest.get("dataset_sha256")
    if raw_sha is None:
        dataset_sha256: str | None = None
    elif not isinstance(raw_sha, str) or not _SHA256_RE.match(raw_sha):
        raise ValueError(
            "[project_io] dataset_sha256 must be None or a 64-char hex digest"
        )
    else:
        dataset_sha256 = raw_sha.lower()

    utc_timestamp = manifest["utc_timestamp"]
    if not isinstance(utc_timestamp, str) or not _ISO8601_UTC_RE.match(
        utc_timestamp
    ):
        raise ValueError(
            f"[project_io] utc_timestamp must be ISO-8601 UTC ending in 'Z' "
            f"(received: {utc_timestamp!r})"
        )

    raw_trees = manifest["trees"]
    if not isinstance(raw_trees, Mapping):
        raise ValueError("[project_io] trees must be a mapping indexed by tree_id")
    if len(raw_trees) > MAX_TGPROJ_TREES:
        raise ValueError(
            f"[project_io] project exceeds maximum allowed tree count "
            f"({len(raw_trees)} > {MAX_TGPROJ_TREES})"
        )

    seen_names: set[str] = set()
    normalized_trees: dict[str, dict[str, object]] = {}
    for tree_id, entry in raw_trees.items():
        if not isinstance(tree_id, str) or not tree_id.strip():
            raise ValueError(
                f"[project_io] tree_id must be a non-empty string: {tree_id!r}"
            )
        norm_tid = tree_id.strip()
        if norm_tid in normalized_trees:
            raise ValueError(
                f"[project_io] duplicate normalized tree_id: {norm_tid!r}"
            )
        normalized_trees[norm_tid] = _validate_tree_entry(
            norm_tid, entry, seen_names
        )

    result: dict[str, object] = {
        "schema_version": schema_version,
        "dataset_ref": dataset_ref,
        "dataset_sha256": dataset_sha256,
        "trees": normalized_trees,
        "utc_timestamp": utc_timestamp,
    }
    if "dataset_n_rows" in manifest:
        raw_top_dnr = manifest["dataset_n_rows"]
        if raw_top_dnr is None:
            result["dataset_n_rows"] = None
        else:
            result["dataset_n_rows"] = _req_int(
                raw_top_dnr, "dataset_n_rows", min_val=0
            )
    return result


def _reject_json_constant(token: str) -> object:
    """Reject non-standard JSON constants (NaN, Infinity, -Infinity) on load."""
    raise ValueError(
        f"[project_io] non-standard JSON constant forbidden in .tgproj: {token!r}"
    )


def _normalize_target_path(path: str | Path) -> Path:
    """Validate that ``path`` is a valid ``.tgproj`` target path."""
    if not isinstance(path, (str, Path)):
        raise TypeError("[project_io] path must be a str or Path")
    raw = str(path)
    if not raw.strip() or "\x00" in raw:
        raise ValueError("[project_io] path must be non-empty without null bytes")
    target = Path(path)
    if target.suffix.lower() != PROJECT_FILE_SUFFIX:
        raise ValueError(
            f"[project_io] project file must use '{PROJECT_FILE_SUFFIX}' suffix "
            f"(received: {target!s})"
        )
    return target


def save_project(manifest: Mapping[str, object], path: str | Path) -> Path:
    """Validate and atomically write a ``.tgproj`` manifest as UTF-8 LF JSON."""
    target = _normalize_target_path(path)
    if not target.parent.exists() or not target.parent.is_dir():
        raise FileNotFoundError(
            f"[project_io] destination directory does not exist: {target.parent}"
        )
    normalized = validate_project_manifest(manifest)
    payload_text = (
        json.dumps(normalized, allow_nan=False, ensure_ascii=False, indent=2)
        + "\n"
    )
    payload_bytes = len(payload_text.encode("utf-8"))
    if payload_bytes > MAX_TGPROJ_BYTES:
        raise ValueError(
            f"[project_io] serialized project exceeds maximum allowed size "
            f"({payload_bytes} > {MAX_TGPROJ_BYTES} bytes)"
        )

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=str(target.parent),
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            handle.write(payload_text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        if tmp_path is not None and os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise

    return target


def load_project(path: str | Path) -> dict[str, object]:
    """Read and strictly validate a ``.tgproj`` JSON manifest from disk."""
    target = _normalize_target_path(path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(
            f"[project_io] project file not found: {target}"
        )
    file_size = target.stat().st_size
    if file_size > MAX_TGPROJ_BYTES:
        raise ValueError(
            f"[project_io] project file exceeds maximum allowed size "
            f"({file_size} > {MAX_TGPROJ_BYTES} bytes): {target}"
        )
    raw_bytes = target.read_bytes()
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        raise ValueError(
            "[project_io] UTF-8 BOM is forbidden in .tgproj files (REM-04)"
        )
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"[project_io] project file is not valid UTF-8: {exc}"
        ) from exc
    try:
        data = json.loads(text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(
            f"[project_io] malformed or excessively nested JSON in .tgproj file: {exc}"
        ) from exc
    if not isinstance(data, Mapping):
        raise ValueError(
            "[project_io] root JSON element in .tgproj must be an object"
        )
    return validate_project_manifest(data)
