"""Production exporters for TreeGov models (Phase 4.0).

This module belongs to the clean-room analytical layer (``treegov.core``). It
contains no Qt/PySide6 imports and performs no I/O: it only translates an
already-trained :class:`TreeModel` into source code that can be pasted into a
legacy scoring system.

Design notes (see ``docs/4.0_design_exports.md``):

* The generated SQL is **ANSI SQL** on purpose. The whole decision tree is
  expressed with nested ``CASE WHEN ... THEN ... ELSE ... END`` expressions,
  which every mainstream engine (Oracle, SQL Server, PostgreSQL, SQLite)
  understands. No vendor-specific functions or syntax are emitted.
* Missing values are handled with ``COALESCE``. The imputation statistics come
  from the :class:`ImputationSpec` that was fitted on the training partition,
  never from the scoring partition. Injecting them at export time is what keeps
  the exported rule free of leakage: the production system imputes with the
  exact same constants the model saw during training.
* The model ``params_fingerprint`` is written as a leading comment so an MRM
  auditor can trace a deployed rule back to the exact artefact that produced it.

Invariants (see ``docs/4.0_design_exports.md`` §3):

* Prediction parity: the exported code must return the same ``pd_final`` as the
  backend for the same input rows.
* Zero external dependencies in the generated code.
* The generated code must stay human-readable and auditable.
"""

from __future__ import annotations

import json
import math
import numbers
import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence

from treegov.core.imputation import ImputationSpec
from treegov.core.tree_builder import TreeModel, predict_node_class
from treegov.core.validation import select_majority_leaf

__all__ = [
    "export_model_json",
    "export_model_xml",
    "export_to_decision",
    "export_to_markdown",
    "export_to_python",
    "export_to_sql",
    "export_to_sql_assign",
    "export_to_sql_select",
]


def _ensure_unseen_policy(unseen_policy: str) -> None:
    """Validate the governed ``unseen_policy`` vocabulary.

    The vocabulary mirrors the backend parameter of the same name in
    ``treegov.core.validation.predict_leaf_assignment`` (design_decisions.md §7.6):
    ``"error"``, ``"exclude"`` and ``"majority"``. Anything else raises
    ``ValueError`` naming the three admissible values. All three policies are
    implemented in sub-phase 4.0.1.b of
    ``docs/4.0.1_design_categorical_exporters.md``.
    """
    if unseen_policy not in ("error", "exclude", "majority"):
        raise ValueError(
            f"[exporters] unseen_policy invalida: {unseen_policy!r} "
            "(valores admitidos: 'error', 'exclude', 'majority')"
        )


def _is_bool_scalar(value: object) -> bool:
    """Return True for builtin bool or NumPy bool/bool_ scalars (NumPy 1.x & 2.x)."""
    return isinstance(value, bool) or (
        type(value).__module__ == "numpy"
        and type(value).__name__ in ("bool", "bool_")
    )


def _validate_finite_float(value: object, context: str) -> float:
    """Convert ``value`` to a finite builtin float, rejecting booleans."""
    if _is_bool_scalar(value):
        raise ValueError(
            f"[exporters] boolean value {value!r} is not valid for {context}."
        )
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(
            f"[exporters] non-finite numeric value {value!r} for {context}."
        )
    return num


def _is_numeric_scalar(value: object) -> bool:
    """Return True for real numeric scalars (int/float/numpy scalars), excluding bool."""
    return isinstance(value, numbers.Real) and not _is_bool_scalar(value)


_SQL_CTRL_RE = re.compile(r"[\x01-\x1f]")
_COMMENT_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_XML10_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_LONE_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def _sanitize_xml_text(value: object) -> str:
    """Strip XML 1.0 illegal chars (C0, surrogates, FFFE/FFFF) for well-formed XML."""
    return _XML10_ILLEGAL_RE.sub("", str(value))


def _sanitize_utf8_text(value: str) -> str:
    """Strip lone UTF-16 surrogates so serialized JSON is always valid UTF-8."""
    return _LONE_SURROGATE_RE.sub("", value)


def _sql_ident(name: str) -> str:
    """Quote a column identifier using ANSI SQL double quotes."""
    text = _sanitize_utf8_text(str(name))
    if "\x00" in text:
        raise ValueError(
            f"[exporters] NUL byte is forbidden in SQL identifier: {name!r}"
        )
    text = _SQL_CTRL_RE.sub(" ", text)
    return '"' + text.replace('"', '""') + '"'


def _validate_sql_identifier(value: object, param_name: str) -> str:
    """Validate a SQL table or column identifier against control characters."""
    if (
        not isinstance(value, str)
        or not value.strip()
        or "\r" in value
        or "\n" in value
        or "\x00" in value
    ):
        raise ValueError(
            f"[exporters] {param_name} must be a non-empty string without "
            f"control characters (received: {value!r})"
        )
    return value


def _validate_bool_flag(value: object, param_name: str) -> bool:
    """Validate an explicit boolean flag."""
    if not isinstance(value, bool):
        raise ValueError(
            f"[exporters] {param_name} must be a boolean (received: {value!r})"
        )
    return value


def _sanitize_comment(text: object) -> str:
    """Replace NUL/ASCII control chars with spaces and strip lone UTF-16 surrogates."""
    return _COMMENT_CTRL_RE.sub(" ", _sanitize_utf8_text(str(text)))


def _governance_entries(
    governance_context: Mapping[str, object] | None,
) -> list[tuple[str, str]]:
    """Normalize opt-in governance metadata into sorted (key, value) pairs."""
    if governance_context is None:
        return []
    if not isinstance(governance_context, Mapping):
        raise TypeError("[exporters] governance_context must be a Mapping or None.")
    entries: list[tuple[str, str]] = []
    for key in sorted(governance_context.keys(), key=str):
        val = governance_context[key]
        entries.append((_sanitize_comment(key), _sanitize_comment(val)))
    return entries


def _json_safe_value(value: object, context: str) -> object:
    """Convert a scalar or container into a strictly finite UTF-8 JSON-native value."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return _sanitize_utf8_text(value)
    if _is_bool_scalar(value):
        return bool(value)
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        return _validate_finite_float(value, context)
    if isinstance(value, Mapping):
        return {
            _sanitize_utf8_text(str(k)): _json_safe_value(v, f"{context}.{k}")
            for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))
        }
    if isinstance(value, (list, tuple)):
        return [
            _json_safe_value(item, f"{context}[{idx}]")
            for idx, item in enumerate(value)
        ]
    return _sanitize_utf8_text(str(value))


def _sql_literal(value: object) -> str:
    """Render a numeric value as a SQL literal without losing precision.

    ``repr`` is used instead of ``str`` so that the exported literal keeps every
    significant digit of the threshold stored in the model. Truncating it would
    silently move rows across a split and break prediction parity.
    """
    return repr(_validate_finite_float(value, "SQL numeric literal"))


def _sql_string(value: object) -> str:
    """Render a text value as a single-quoted ANSI SQL string literal.

    Embedded single quotes are doubled, which is the ANSI standard escape and is
    accepted by every mainstream engine. NUL bytes raise ``ValueError``, ASCII
    control characters are replaced with spaces, and lone UTF-16 surrogates are
    stripped so all SQL outputs encode cleanly in strict UTF-8.
    """
    text = _sanitize_utf8_text(str(value))
    if "\x00" in text:
        raise ValueError(
            f"[exporters] NUL byte is forbidden in SQL string literal: {value!r}"
        )
    text = _SQL_CTRL_RE.sub(" ", text)
    return "'" + text.replace("'", "''") + "'"


def _sql_value(value: object) -> str:
    """Render a categorical or mode value preserving bool, numeric, and text types."""
    if _is_bool_scalar(value):
        return "TRUE" if bool(value) else "FALSE"
    if isinstance(value, numbers.Integral):
        return str(int(value))
    if _is_numeric_scalar(value):
        return _sql_literal(value)
    return _sql_string(value)


def _is_str_typed_categorical(split: object, imputer: object) -> bool:
    """Return True when a categorical split expects DEC-83 string-coerced values."""
    if split.threshold is not None or split.bin_edges:
        return False
    modes = getattr(imputer, "modes", None) or {}
    predictor = split.predictor
    if predictor in modes and isinstance(modes[predictor], str):
        return True
    branches = getattr(split, "branches", None)
    if branches is not None:
        for grp in branches:
            for val in grp:
                if isinstance(val, str):
                    return True
    return False


def _imputed_predictor(split: object, imputer: object) -> str:
    """Return the predictor expression with the training-time imputation baked in.

    The statistics in the :class:`ImputationSpec` were fitted on the training
    partition only. Wrapping the predictor in ``COALESCE`` guarantees that the
    exported rule sees the very same value the model saw during training when a
    row contains a missing value, which is what prevents imputation leakage.
    """
    predictor = split.predictor
    col_sql = _sql_ident(predictor)
    means = getattr(imputer, "means", None) or {}
    modes = getattr(imputer, "modes", None) or {}

    if predictor in means:
        return f"COALESCE({col_sql}, {_sql_literal(means[predictor])})"
    str_cast = _is_str_typed_categorical(split, imputer)
    base_expr = f"CAST({col_sql} AS TEXT)" if str_cast else col_sql
    if predictor in modes:
        return f"COALESCE({base_expr}, {_sql_value(modes[predictor])})"
    return base_expr


def _merged_bin_branches(split: object) -> list[tuple[int, int]] | None:
    """Return ``(min_bin, max_bin)`` per branch of a CHAID continuous split.

    Applies only when ``bin_edges`` and ``branches`` are both populated;
    returns ``None`` otherwise, so callers fall back to the legacy unmerged
    bin-per-branch encoding.

    The engine labels bins ``"bin_i"`` (``chaid_engine``
    ``_reduce_continuous_predictor``) and merges only ADJACENT groups (bins
    are ORDINAL, ``chaid_engine.py:234-237``; design_decisions.md §16.1), so
    every branch is a contiguous bin interval and the branches partition
    bins ``0..len(edges)`` in order. Export conditions are therefore built
    per consolidated branch, mirroring the branch-based routing of
    ``tree_builder._partition`` (design_decisions.md §16.3) instead of one
    condition per individual bin (H-5.0.c-1).

    Raises:
        ValueError: if the branches are not an ordered, contiguous and
            exhaustive partition of the bins (structurally inconsistent
            model): silently exporting a different routing is worse than
            failing loudly.
    """
    if not split.bin_edges or not split.branches:
        return None
    n_edges = len(split.bin_edges)
    bounds: list[tuple[int, int]] = []
    expected = 0
    for group in split.branches:
        bins = sorted(int(str(label).split("_")[1]) for label in group)
        if bins[0] != expected or bins[-1] > n_edges:
            raise ValueError(
                f"CHAID split on {split.predictor!r}: bin branches do not "
                "form an ordered partition of the bins; the model is "
                "inconsistent (design_decisions.md §16.1/§16.3)."
            )
        if bins != list(range(bins[0], bins[-1] + 1)):
            raise ValueError(
                f"CHAID split on {split.predictor!r}: non-contiguous bin "
                "branch; the engine only merges adjacent bins "
                "(design_decisions.md §16.1)."
            )
        bounds.append((bins[0], bins[-1]))
        expected = bins[-1] + 1
    if expected != n_edges + 1:
        raise ValueError(
            f"CHAID split on {split.predictor!r}: bin branches do not cover "
            "all bins; the model is inconsistent."
        )
    return bounds


def _majority_leaf_pd(model: "TreeModel") -> float:
    """Return the majority-leaf PD for ``unseen_policy="majority"``.

    Delegates directly to :func:`treegov.core.validation.select_majority_leaf`
    (maximum physical ``n``, tie-break by minimum ``node_id``) and validates
    that ``pd_final[0]`` (class of interest, index 0) is a finite float.

    The choice is model-wide on purpose: a sub-tree export (``node_id``) keeps
    the same fallback constant as the full export (Phase 3.12.a). Redefining
    the majority leaf per segment would silently change the governed
    ``unseen_policy`` semantics.
    """
    destino = select_majority_leaf(model)
    return _validate_finite_float(
        destino.pd_final[0], f"majority leaf {destino.node_id} pd_final[0]"
    )


def _sql_condition_for_expr(
    split: object,
    index: int,
    expression: str,
    *,
    standalone: bool = False,
) -> str:
    """Build a SQL branch predicate for ``split`` against ``expression``."""
    if split.threshold is not None:
        threshold = _sql_literal(split.threshold)
        if index == 0:
            return f"{expression} <= {threshold}"
        if index == 1:
            return f"{expression} > {threshold}"
        raise ValueError(
            f"Threshold split on {split.predictor!r} has at most 2 branches, "
            f"got index {index}."
        )

    if split.bin_edges:
        edges = tuple(split.bin_edges)
        merged = _merged_bin_branches(split)
        if merged is not None:
            lo, hi = merged[index]
            if hi == len(edges):
                if lo == 0:
                    raise ValueError(
                        f"CHAID split on {split.predictor!r}: merged top "
                        "branch starts at bin 0 and has no lower boundary."
                    )
                return f"{expression} > {_sql_literal(edges[lo - 1])}"
            if standalone and lo > 0:
                lower = _sql_literal(edges[lo - 1])
                upper = _sql_literal(edges[hi])
                return f"({expression} > {lower} AND {expression} <= {upper})"
            return f"{expression} <= {_sql_literal(edges[hi])}"
        if index == 0:
            return f"{expression} <= {_sql_literal(edges[0])}"
        if index == len(edges):
            return f"{expression} > {_sql_literal(edges[-1])}"
        if 1 <= index < len(edges):
            lower = _sql_literal(edges[index - 1])
            upper = _sql_literal(edges[index])
            return f"{expression} > {lower} AND {expression} <= {upper}"
        raise ValueError(
            f"CHAID split on {split.predictor!r} with {len(edges)} edges has "
            f"{len(edges) + 1} branches, got index {index}."
        )

    if split.branches is not None:
        values = tuple(split.branches[index])
        literals = ", ".join(_sql_value(value) for value in values)
        return f"{expression} IN ({literals})"

    raise ValueError(
        f"Split on {split.predictor!r} has neither threshold, bin_edges nor "
        f"branches; it cannot be exported to SQL."
    )


def _sql_condition(split: object, index: int, imputer: object) -> str:
    """Build the ``WHEN`` predicate for the branch ``index`` of a split."""
    expression = _imputed_predictor(split, imputer)
    return _sql_condition_for_expr(split, index, expression, standalone=False)


def _sql_render_case_tree(
    model: TreeModel,
    imputer: ImputationSpec,
    *,
    root_node_id: int,
    unseen_policy: str,
    majority_value_sql: str | None,
    leaf_renderer,
    include_surrogates: bool,
) -> str:
    """Render a nested ANSI SQL ``CASE`` expression rooted at ``root_node_id``."""
    nodes_by_id = _index_nodes(model)

    def _sql_fallback_lines(pad: str, predictor: str) -> list[str]:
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

    def _sql_node(cur_id: int, indent: int, visiting: frozenset[int]) -> str:
        if cur_id in visiting:
            raise ValueError(
                f"[exporters] cycle detected in SQL export at node_id {cur_id}."
            )
        try:
            node = nodes_by_id[cur_id]
        except KeyError as exc:
            raise KeyError(
                f"node_id {cur_id} is not present in model.nodes."
            ) from exc

        pad = " " * indent

        if node.is_leaf:
            return leaf_renderer(node)

        split = node.split
        if split is None:
            raise ValueError(
                f"Internal node {cur_id} has no SplitConfig; it cannot be exported."
            )

        child_ids = tuple(node.child_ids)
        if split.branches is not None and len(split.branches) != len(child_ids):
            raise ValueError(
                f"Categorical split on {split.predictor!r} needs exactly one "
                f"branch value set per child ({len(child_ids)} children), got "
                f"{len(split.branches)} value sets."
            )

        merged = _merged_bin_branches(split)
        if merged is not None and len(child_ids) != len(merged):
            raise ValueError(
                f"CHAID split on {split.predictor!r} has {len(merged)} "
                f"consolidated branches, got {len(child_ids)} children."
            )

        next_visiting = visiting | {cur_id}
        surrogates = tuple(getattr(node, "surrogates", ()) or ())
        if include_surrogates and surrogates and len(child_ids) == 2:
            left_sql = _sql_node(child_ids[0], indent + 1, next_visiting)
            right_sql = _sql_node(child_ids[1], indent + 1, next_visiting)
            p_ident = _sql_ident(split.predictor)
            p_cmp = (
                f"CAST({p_ident} AS TEXT)"
                if _is_str_typed_categorical(split, imputer)
                else p_ident
            )
            inner_pad = " " * (indent + 1)
            lines = ["CASE"]
            lines.append(f"{pad}WHEN {p_ident} IS NOT NULL THEN")
            lines.append(f"{pad} CASE")
            cond_0_raw = _sql_condition_for_expr(split, 0, p_cmp)
            cond_1_raw = _sql_condition_for_expr(split, 1, p_cmp)
            lines.append(f"{inner_pad}WHEN {cond_0_raw} THEN")
            lines.append(f"{inner_pad} {left_sql}")
            lines.append(f"{inner_pad}WHEN {cond_1_raw} THEN")
            lines.append(f"{inner_pad} {right_sql}")
            lines.extend(_sql_fallback_lines(inner_pad, split.predictor))
            lines.append(f"{inner_pad}END")
            for sr in surrogates:
                s_ident = _sql_ident(sr.split.predictor)
                s_cmp = (
                    f"CAST({s_ident} AS TEXT)"
                    if _is_str_typed_categorical(sr.split, imputer)
                    else s_ident
                )
                s_cond_0 = _sql_condition_for_expr(sr.split, 0, s_cmp)
                s_cond_1 = _sql_condition_for_expr(sr.split, 1, s_cmp)
                target_0 = right_sql if sr.invert else left_sql
                target_1 = left_sql if sr.invert else right_sql
                lines.append(f"{pad}WHEN {s_ident} IS NOT NULL AND {s_cond_0} THEN")
                lines.append(f"{pad} {target_0}")
                lines.append(f"{pad}WHEN {s_ident} IS NOT NULL AND {s_cond_1} THEN")
                lines.append(f"{pad} {target_1}")
            cond_0_imp = _sql_condition(split, 0, imputer)
            cond_1_imp = _sql_condition(split, 1, imputer)
            lines.append(f"{pad}WHEN {cond_0_imp} THEN")
            lines.append(f"{pad} {left_sql}")
            lines.append(f"{pad}WHEN {cond_1_imp} THEN")
            lines.append(f"{pad} {right_sql}")
            lines.extend(_sql_fallback_lines(pad, split.predictor))
            lines.append(f"{pad}END")
            return "\n".join(lines)

        lines = ["CASE"]
        for index, child_id in enumerate(child_ids):
            child_sql = _sql_node(child_id, indent + 1, next_visiting)
            condition = _sql_condition(split, index, imputer)
            lines.append(f"{pad}WHEN {condition} THEN")
            lines.append(f"{pad} {child_sql}")
        lines.extend(_sql_fallback_lines(pad, split.predictor))
        lines.append(f"{pad}END")
        return "\n".join(lines)

    return _sql_node(root_node_id, 0, frozenset())


def _sql_policy_header(unseen_policy: str, majority_pd: float | None) -> str:
    """Build the standardized ANSI SQL unseen-policy header comment."""
    if unseen_policy == "error":
        return (
            "-- Unseen policy: error (unseen categories abort the scoring)\n"
            "-- WARNING: one or more predictors below use ELSE 1/0; query MUST "
            "fail on strict DBs (PostgreSQL/Oracle/SQL Server) and returns NULL "
            "with warning on permissive DBs (MySQL/SQLite)"
        )
    if unseen_policy == "majority":
        return (
            "-- Unseen policy: majority (unseen categories route to the majority "
            f"leaf, pd={majority_pd:.4f})"
        )
    return (
        "-- Unseen policy: exclude (unseen categories return NULL; caller must filter)"
    )


def export_to_sql(
    model: TreeModel,
    imputer: ImputationSpec,
    *,
    unseen_policy: str = "exclude",
    node_id: int | None = None,
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str:
    """Export ``model`` as an ANSI SQL expression against ``imputer``.

    Preserves byte-for-byte Phase 4.0/8.0 output when ``include_surrogates`` is
    ``False``. When ``include_surrogates`` is ``True`` and the model stores
    surrogate rules, missing primary values cascade through stored surrogates
    before falling back to training-fitted ``COALESCE`` imputation. If the model
    has no stored surrogates, surrogates are cleanly omitted without simulation.
    """
    _ensure_unseen_policy(unseen_policy)
    _validate_bool_flag(include_surrogates, "include_surrogates")
    use_surrogates = bool(
        include_surrogates and getattr(model, "has_surrogates", False)
    )
    majority_pd = _majority_leaf_pd(model) if unseen_policy == "majority" else None
    majority_sql = _sql_literal(majority_pd) if majority_pd is not None else None

    body = _sql_render_case_tree(
        model,
        imputer,
        root_node_id=model.root_id if node_id is None else node_id,
        unseen_policy=unseen_policy,
        majority_value_sql=majority_sql,
        leaf_renderer=lambda nd: _sql_literal(nd.pd_final[0]),
        include_surrogates=use_surrogates,
    )
    policy_header = _sql_policy_header(unseen_policy, majority_pd)
    class_labels = tuple(getattr(model, "class_labels", ()))
    header_lines = [
        f"-- TreeGov Model Fingerprint: {_sanitize_comment(model.params_fingerprint)}",
        policy_header,
    ]
    if len(class_labels) > 2:
        k_classes = len(class_labels)
        label_0 = _sanitize_comment(repr(class_labels[0]))
        header_lines.append(
            f"-- Multiclass note (K={k_classes}): exports class of interest "
            f"{label_0} (index 0); classes 1..{k_classes - 1} omitted"
        )
    if use_surrogates:
        header_lines.append(
            "-- Surrogates: enabled (primary NULL values cascade through stored surrogate splits)"
        )
    for key, val in _governance_entries(governance_context):
        header_lines.append(f"-- Governance {key}: {val}")
    header_lines.append(f"SELECT {body} AS prediction_score;")
    return "\n".join(header_lines)


def _resolve_selected_node_ids(
    model: TreeModel,
    nodes_by_id: dict,
    *,
    node_id: int | None,
    node_ids: Sequence[int] | None,
    default_all_leaves: bool,
) -> list[int]:
    """Validate and resolve target node IDs for multi-node rule exporters."""
    if node_id is not None and node_ids is not None:
        raise ValueError(
            "[exporters] specify either node_id or node_ids, not both."
        )
    if node_ids is not None:
        if isinstance(node_ids, (str, bytes)) or not isinstance(node_ids, Sequence):
            raise TypeError("[exporters] node_ids must be a sequence of integers.")
        if len(node_ids) == 0:
            raise ValueError("[exporters] node_ids must be non-empty.")
        resolved: list[int] = []
        seen: set[int] = set()
        for raw_nid in node_ids:
            if isinstance(raw_nid, bool) or not isinstance(raw_nid, numbers.Integral):
                raise ValueError(
                    f"[exporters] node_ids entries must be integers (got {raw_nid!r})."
                )
            nid = int(raw_nid)
            if nid not in nodes_by_id:
                raise KeyError(f"node_id {nid} is not present in model.nodes.")
            if nid in seen:
                raise ValueError(
                    f"[exporters] duplicate node_id {nid} in node_ids."
                )
            seen.add(nid)
            resolved.append(nid)
        return resolved
    if node_id is not None:
        if isinstance(node_id, bool) or not isinstance(node_id, numbers.Integral):
            raise ValueError(
                f"[exporters] node_id must be an integer (got {node_id!r})."
            )
        nid = int(node_id)
        if nid not in nodes_by_id:
            raise KeyError(f"node_id {nid} is not present in model.nodes.")
        return [nid]
    if default_all_leaves:
        return sorted(
            int(nid) for nid, nd in nodes_by_id.items() if nd.is_leaf
        )
    return [int(model.root_id)]


def _path_from_root(
    model: TreeModel,
    nodes_by_id: dict,
    target_id: int,
) -> list[tuple[object, int]]:
    """Return [(parent_node, branch_index), ...] from root down to ``target_id``."""
    steps: list[tuple[object, int]] = []
    cur_id = target_id
    visited: set[int] = set()
    while cur_id != model.root_id:
        if cur_id in visited:
            raise ValueError(
                f"[exporters] cycle detected tracing path to node_id {target_id}."
            )
        visited.add(cur_id)
        node = nodes_by_id[cur_id]
        pid = node.parent_id
        if pid is None or pid not in nodes_by_id:
            raise ValueError(
                f"[exporters] node_id {cur_id} has invalid parent_id {pid!r}."
            )
        parent = nodes_by_id[pid]
        child_ids = tuple(parent.child_ids)
        if cur_id not in child_ids:
            raise ValueError(
                f"[exporters] parent {pid} does not list child {cur_id}."
            )
        branch_idx = child_ids.index(cur_id)
        steps.append((parent, branch_idx))
        cur_id = pid
    steps.reverse()
    return steps


def _sql_step_predicate(
    parent: object,
    branch_idx: int,
    imputer: ImputationSpec,
    *,
    include_surrogates: bool,
) -> str:
    """Build a standalone ANSI SQL predicate for one edge (parent -> branch_idx)."""
    split = parent.split
    if split is None:
        raise ValueError(
            f"Internal node {parent.node_id} has no SplitConfig; it cannot be exported."
        )
    surrogates = tuple(getattr(parent, "surrogates", ()) or ())
    if include_surrogates and surrogates and len(tuple(parent.child_ids)) == 2:
        p_ident = _sql_ident(split.predictor)
        p_cmp = (
            f"CAST({p_ident} AS TEXT)"
            if _is_str_typed_categorical(split, imputer)
            else p_ident
        )
        primary_raw = _sql_condition_for_expr(
            split, branch_idx, p_cmp, standalone=True
        )
        disjuncts: list[str] = [f"({p_ident} IS NOT NULL AND {primary_raw})"]
        null_guards: list[str] = [f"{p_ident} IS NULL"]
        for sr in surrogates:
            s_ident = _sql_ident(sr.split.predictor)
            s_cmp = (
                f"CAST({s_ident} AS TEXT)"
                if _is_str_typed_categorical(sr.split, imputer)
                else s_ident
            )
            s_branch = (1 - branch_idx) if sr.invert else branch_idx
            s_raw = _sql_condition_for_expr(
                sr.split, s_branch, s_cmp, standalone=True
            )
            prefix = " AND ".join(null_guards)
            disjuncts.append(f"({prefix} AND {s_ident} IS NOT NULL AND {s_raw})")
            null_guards.append(f"{s_ident} IS NULL")
        imp_cond = _sql_condition_for_expr(
            split, branch_idx, _imputed_predictor(split, imputer), standalone=True
        )
        disjuncts.append(f"({' AND '.join(null_guards)} AND {imp_cond})")
        return "(" + " OR ".join(disjuncts) + ")"

    return _sql_condition_for_expr(
        split, branch_idx, _imputed_predictor(split, imputer), standalone=True
    )


def _subtree_leaf_ids(nodes_by_id: dict, root_id: int) -> list[int]:
    """Return sorted terminal leaf node IDs reachable from ``root_id``."""
    leaves: list[int] = []
    stack = [root_id]
    visited: set[int] = set()
    while stack:
        nid = stack.pop()
        if nid in visited:
            raise ValueError(
                f"[exporters] cycle detected traversing subtree at node_id {nid}."
            )
        visited.add(nid)
        nd = nodes_by_id[nid]
        if nd.is_leaf:
            leaves.append(int(nid))
        else:
            stack.extend(reversed(tuple(nd.child_ids)))
    return sorted(leaves)


def export_to_sql_select(
    model: TreeModel,
    imputer: ImputationSpec,
    *,
    table_name: str = "scoring_table",
    unseen_policy: str = "exclude",
    node_id: int | None = None,
    node_ids: Sequence[int] | None = None,
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str:
    """Export an ANSI SQL ``SELECT * FROM <table> WHERE ...`` case-selection query.

    Uses training-fitted ``COALESCE`` imputation predicates and ANSI double-quoted
    identifiers. When ``include_surrogates=True`` and the model stores surrogate
    splits, path predicates incorporate the exact surrogate fallback cascade.
    """
    _ensure_unseen_policy(unseen_policy)
    _validate_sql_identifier(table_name, "table_name")
    _validate_bool_flag(include_surrogates, "include_surrogates")
    use_surrogates = bool(
        include_surrogates and getattr(model, "has_surrogates", False)
    )
    nodes_by_id = _index_nodes(model)
    target_ids = _resolve_selected_node_ids(
        model,
        nodes_by_id,
        node_id=node_id,
        node_ids=node_ids,
        default_all_leaves=True,
    )
    majority_leaf = (
        select_majority_leaf(model) if unseen_policy == "majority" else None
    )
    majority_pd = (
        _validate_finite_float(
            majority_leaf.pd_final[0],
            f"majority leaf {majority_leaf.node_id} pd_final[0]",
        )
        if majority_leaf is not None
        else None
    )

    covered_leaves = sorted(
        {
            lid
            for tid in target_ids
            for lid in _subtree_leaf_ids(nodes_by_id, tid)
        }
    )
    if int(model.root_id) in target_ids and unseen_policy == "majority":
        where_sql = "1 = 1"
    else:
        node_case = _sql_render_case_tree(
            model,
            imputer,
            root_node_id=model.root_id,
            unseen_policy=unseen_policy,
            majority_value_sql=(
                str(int(majority_leaf.node_id))
                if majority_leaf is not None
                else None
            ),
            leaf_renderer=lambda nd: str(int(nd.node_id)),
            include_surrogates=use_surrogates,
        )
        if len(covered_leaves) == 1:
            where_sql = f"({node_case}) = {covered_leaves[0]}"
        else:
            leaf_list = ", ".join(str(lid) for lid in covered_leaves)
            where_sql = f"({node_case}) IN ({leaf_list})"
    header_lines = [
        f"-- TreeGov Model Fingerprint: {_sanitize_comment(model.params_fingerprint)}",
        _sql_policy_header(unseen_policy, majority_pd),
        f"-- Target nodes: {', '.join(str(tid) for tid in target_ids)}",
    ]
    if use_surrogates:
        header_lines.append(
            "-- Surrogates: enabled (primary NULL values cascade through stored surrogate splits)"
        )
    for key, val in _governance_entries(governance_context):
        header_lines.append(f"-- Governance {key}: {val}")
    header_lines.append(f"SELECT * FROM {_sql_ident(table_name)}")
    header_lines.append(f"WHERE {where_sql};")
    return "\n".join(header_lines)


def export_to_sql_assign(
    model: TreeModel,
    imputer: ImputationSpec,
    *,
    table_name: str = "scoring_table",
    score_col: str = "prediction_score",
    node_col: str = "predicted_node_id",
    unseen_policy: str = "exclude",
    node_id: int | None = None,
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str:
    """Export an ANSI SQL ``UPDATE <table> SET ...`` statement assigning PD and node ID."""
    _ensure_unseen_policy(unseen_policy)
    _validate_sql_identifier(table_name, "table_name")
    _validate_sql_identifier(score_col, "score_col")
    _validate_sql_identifier(node_col, "node_col")
    _validate_bool_flag(include_surrogates, "include_surrogates")
    use_surrogates = bool(
        include_surrogates and getattr(model, "has_surrogates", False)
    )
    majority_leaf = (
        select_majority_leaf(model) if unseen_policy == "majority" else None
    )
    majority_pd = (
        _validate_finite_float(
            majority_leaf.pd_final[0],
            f"majority leaf {majority_leaf.node_id} pd_final[0]",
        )
        if majority_leaf is not None
        else None
    )
    nodes_by_id = _index_nodes(model)
    root = model.root_id if node_id is None else node_id
    if root not in nodes_by_id:
        raise KeyError(f"node_id {root} is not present in model.nodes.")
    where_clause: str | None = None
    if root != model.root_id:
        steps = _path_from_root(model, nodes_by_id, root)
        if steps:
            conjuncts = [
                _sql_step_predicate(
                    parent, b_idx, imputer, include_surrogates=use_surrogates
                )
                for parent, b_idx in steps
            ]
            where_clause = " AND ".join(conjuncts)

    score_case = _sql_render_case_tree(
        model,
        imputer,
        root_node_id=root,
        unseen_policy=unseen_policy,
        majority_value_sql=_sql_literal(majority_pd) if majority_pd is not None else None,
        leaf_renderer=lambda nd: _sql_literal(nd.pd_final[0]),
        include_surrogates=use_surrogates,
    )
    node_case = _sql_render_case_tree(
        model,
        imputer,
        root_node_id=root,
        unseen_policy=unseen_policy,
        majority_value_sql=(
            str(int(majority_leaf.node_id)) if majority_leaf is not None else None
        ),
        leaf_renderer=lambda nd: str(int(nd.node_id)),
        include_surrogates=use_surrogates,
    )

    class_labels = tuple(getattr(model, "class_labels", ()))
    header_lines = [
        f"-- TreeGov Model Fingerprint: {_sanitize_comment(model.params_fingerprint)}",
        _sql_policy_header(unseen_policy, majority_pd),
    ]
    if len(class_labels) > 2:
        k_classes = len(class_labels)
        label_0 = _sanitize_comment(repr(class_labels[0]))
        header_lines.append(
            f"-- Multiclass note (K={k_classes}): exports class of interest "
            f"{label_0} (index 0); classes 1..{k_classes - 1} omitted"
        )
    if use_surrogates:
        header_lines.append(
            "-- Surrogates: enabled (primary NULL values cascade through stored surrogate splits)"
        )
    for key, val in _governance_entries(governance_context):
        header_lines.append(f"-- Governance {key}: {val}")
    header_lines.append(f"UPDATE {_sql_ident(table_name)}")
    header_lines.append(f"SET {_sql_ident(score_col)} = {score_case},")
    if where_clause is not None:
        header_lines.append(f"    {_sql_ident(node_col)} = {node_case}")
        header_lines.append(f"WHERE {where_clause};")
    else:
        header_lines.append(f"    {_sql_ident(node_col)} = {node_case};")
    return "\n".join(header_lines)


# --------------------------------------------------------------------------- #
# Python exporter
# --------------------------------------------------------------------------- #


def _index_nodes(model: "TreeModel") -> dict:
    """Index ``model.nodes`` by ``node_id``.

    The public contract exposes ``nodes`` as a tuple, but a mapping keyed by
    ``node_id`` is also accepted so the exporter keeps working if the session
    state is serialised as a dict. Nothing is assumed about the position of a
    node inside the sequence: the ``node_id`` attribute is the only key used.
    """
    raw_nodes = model.nodes
    if isinstance(raw_nodes, dict):
        return dict(raw_nodes)
    return {node.node_id: node for node in raw_nodes}


def _python_variable(predictor: str) -> str:
    """Derive a valid Python identifier for a predictor column.

    Column names may contain spaces, accents, dashes or leading digits, none of
    which are legal in a Python identifier. Every other character is replaced by
    an underscore and a leading underscore is added when the result would start
    with a digit. The mapping is deterministic, which keeps the generated script
    stable across exports of the same model.
    """
    cleaned = "".join(
        char if (char.isalnum() or char == "_") else "_" for char in predictor
    )
    if not cleaned or cleaned[0].isdigit():
        cleaned = "_" + cleaned
    return "val_" + cleaned


def _python_number(value: object) -> str:
    """Render a numeric value as a Python literal without losing precision.

    ``float`` is applied first so numpy scalars are converted to builtin floats:
    ``repr`` on a ``numpy.float64`` would emit ``np.float64(0.1)`` and the
    exported script must stay free of third-party dependencies.
    """
    return repr(_validate_finite_float(value, "Python numeric literal"))


def _python_literal(value: object) -> str:
    """Render a categorical or mode value preserving bool, numeric, and text types."""
    if _is_bool_scalar(value):
        return "True" if bool(value) else "False"
    if isinstance(value, numbers.Integral):
        return repr(int(value))
    if _is_numeric_scalar(value):
        return _python_number(value)
    return repr(str(value))


def _python_tuple(values: object) -> str:
    """Render a tuple of category values as a Python tuple literal.

    Preserves integer/real types for numeric categories and quotes text values
    via ``repr``. A single element keeps its trailing comma so the literal
    stays a tuple instead of collapsing into a parenthesised scalar.
    """
    items = [_python_literal(value) for value in values]
    if len(items) == 1:
        return "(" + items[0] + ",)"
    return "(" + ", ".join(items) + ")"


def _python_imputation(
    predictor: str,
    variable: str,
    imputer: object,
    *,
    coerce_str: bool = False,
) -> list:
    """Build the ``row.get`` lines that impute one predictor.

    The constants come from the :class:`ImputationSpec` fitted on the training
    partition, so the exported script imputes with exactly the values the model
    saw during training. This is the same anti-leakage guarantee that
    ``COALESCE`` provides in the SQL exporter.

    The returned lines are relative to the body of ``_eval_tree``; the caller
    adds the base indentation.

    The guard checks both ``None`` and ``NaN`` (via ``val != val``, zero
    imports, works for builtin ``float('nan')`` and ``numpy.nan``) so both
    exporters treat missing values identically.
    """
    means = getattr(imputer, "means", None) or {}
    modes = getattr(imputer, "modes", None) or {}
    key = repr(predictor)

    if predictor in means:
        default = _python_number(means[predictor])
        return [
            f"{variable} = row.get({key}, {default})",
            f"if {variable} is None or {variable} != {variable}:",
            f"    {variable} = {default}",
        ]
    if predictor in modes:
        default = _python_literal(modes[predictor])
        lines = [
            f"{variable} = row.get({key}, {default})",
            f"if {variable} is None or {variable} != {variable}:",
            f"    {variable} = {default}",
        ]
        if coerce_str or isinstance(modes[predictor], str):
            lines.extend([
                "else:",
                f"    {variable} = str({variable})",
            ])
        return lines
    if coerce_str:
        return [
            f"{variable} = row.get({key})",
            f"if {variable} is not None and {variable} == {variable}:",
            f"    {variable} = str({variable})",
        ]
    return [f"{variable} = row.get({key})"]


def _python_raw_variable(predictor: str) -> str:
    """Derive a deterministic raw (unimputed) Python variable name for a predictor."""
    return "raw_" + _python_variable(predictor)[4:]


def _python_predictors(
    root_id: int,
    nodes_by_id: dict,
    *,
    include_surrogates: bool = False,
) -> list:
    """List the predictors used by the tree, in depth-first appearance order.

    Only columns that actually appear in a split (or surrogate split when
    ``include_surrogates=True``) are collected.
    """
    ordered = []
    seen = set()
    visited: set[int] = set()
    stack = [root_id]

    while stack:
        node_id = stack.pop()
        if node_id in visited:
            raise ValueError(
                f"[exporters] cycle detected in Python export at node_id {node_id}."
            )
        visited.add(node_id)
        try:
            node = nodes_by_id[node_id]
        except KeyError as exc:
            raise KeyError(
                f"node_id {node_id} is not present in model.nodes."
            ) from exc

        if node.is_leaf:
            continue

        split = node.split
        if split is None:
            raise ValueError(
                f"Internal node {node_id} has no SplitConfig; it cannot be exported."
            )

        if split.predictor not in seen:
            seen.add(split.predictor)
            ordered.append(split.predictor)

        if include_surrogates:
            for sr in tuple(getattr(node, "surrogates", ()) or ()):
                sp_name = sr.split.predictor
                if sp_name not in seen:
                    seen.add(sp_name)
                    ordered.append(sp_name)

        stack.extend(reversed(tuple(node.child_ids)))

    return ordered


def _python_unseen_fallback(
    pad: str,
    predictor: str,
    variable: str,
    *,
    unseen_policy: str,
    majority_pd: float | None,
    reason: str,
) -> list[str]:
    """Emit the policy-governed fallback statement without f-string interpolation."""
    if unseen_policy == "error":
        prefix_lit = repr(f"{reason} in predictor {str(predictor)!r}: ")
        return [f"{pad}raise ValueError({prefix_lit} + repr({variable}))"]
    if unseen_policy == "majority":
        if majority_pd is None:
            raise ValueError(
                "[exporters] majority_pd is required when unseen_policy='majority'."
            )
        return [f"{pad}return {_python_number(majority_pd)}"]
    return [f"{pad}return None"]


def _python_node(
    node_id: int,
    depth: int,
    nodes_by_id: dict,
    *,
    unseen_policy: str,
    majority_pd: float | None,
    visiting: frozenset[int] = frozenset(),
    include_surrogates: bool = False,
    skip_surrogates_here: bool = False,
) -> list:
    """Render one node as a list of Python source lines indented by ``depth``.

    ``depth`` counts indentation levels of four spaces, so the generated script
    always keeps strict Python indentation. Leaves emit ``return`` with the
    class-of-interest probability (index 0 of ``pd_final``); internal nodes emit
    an ``if`` / ``elif`` / ``else`` chain whose arms recurse into the children.
    Missing/NaN numeric values (when not imputed) and unseen categorical values
    apply ``unseen_policy`` identically to the backend.
    """
    if node_id in visiting:
        raise ValueError(
            f"[exporters] cycle detected in Python export at node_id {node_id}."
        )
    pad = "    " * depth

    try:
        node = nodes_by_id[node_id]
    except KeyError as exc:
        raise KeyError(
            f"node_id {node_id} is not present in model.nodes."
        ) from exc

    if node.is_leaf:
        return [f"{pad}return {_python_number(node.pd_final[0])}"]

    split = node.split
    if split is None:
        raise ValueError(
            f"Internal node {node_id} has no SplitConfig; it cannot be exported."
        )

    variable = _python_variable(split.predictor)
    child_ids = tuple(node.child_ids)
    next_visiting = visiting | {node_id}

    if len(child_ids) < 2:
        raise ValueError(
            f"Internal node {node_id} must have at least 2 children, "
            f"got {len(child_ids)}."
        )

    surrogates = tuple(getattr(node, "surrogates", ()) or ())
    if (
        include_surrogates
        and not skip_surrogates_here
        and surrogates
        and len(child_ids) == 2
    ):
        raw_var = _python_raw_variable(split.predictor)
        left_lines = _python_node(
            child_ids[0],
            depth + 2,
            nodes_by_id,
            unseen_policy=unseen_policy,
            majority_pd=majority_pd,
            visiting=next_visiting,
            include_surrogates=include_surrogates,
        )
        right_lines = _python_node(
            child_ids[1],
            depth + 2,
            nodes_by_id,
            unseen_policy=unseen_policy,
            majority_pd=majority_pd,
            visiting=next_visiting,
            include_surrogates=include_surrogates,
        )
        inner_pad = pad + "    "
        lines = [f"{pad}if {raw_var} is not None and {raw_var} == {raw_var}:"]
        if split.threshold is not None:
            lines.append(
                f"{inner_pad}if {raw_var} <= {_python_number(split.threshold)}:"
            )
            lines.extend(left_lines)
            lines.append(f"{inner_pad}else:")
            lines.extend(right_lines)
        elif split.branches is not None and len(split.branches) == 2:
            b0 = _python_tuple(split.branches[0])
            b1 = _python_tuple(split.branches[1])
            lines.append(f"{inner_pad}if {raw_var} in {b0}:")
            lines.extend(left_lines)
            lines.append(f"{inner_pad}elif {raw_var} in {b1}:")
            lines.extend(right_lines)
            lines.append(f"{inner_pad}else:")
            lines.extend(
                _python_unseen_fallback(
                    inner_pad + "    ",
                    split.predictor,
                    raw_var,
                    unseen_policy=unseen_policy,
                    majority_pd=majority_pd,
                    reason="Unseen category",
                )
            )
        else:
            raise ValueError(
                f"Surrogate cascade on {split.predictor!r} requires a binary "
                "threshold or 2-branch categorical split."
            )

        for sr in surrogates:
            s_raw = _python_raw_variable(sr.split.predictor)
            t_left = right_lines if sr.invert else left_lines
            t_right = left_lines if sr.invert else right_lines
            if sr.split.threshold is not None:
                lines.append(
                    f"{pad}elif {s_raw} is not None and {s_raw} == {s_raw}:"
                )
                lines.append(
                    f"{inner_pad}if {s_raw} <= {_python_number(sr.split.threshold)}:"
                )
                lines.extend(t_left)
                lines.append(f"{inner_pad}else:")
                lines.extend(t_right)
            elif sr.split.branches is not None and len(sr.split.branches) == 2:
                sb0 = _python_tuple(sr.split.branches[0])
                sb1 = _python_tuple(sr.split.branches[1])
                t_left_1 = _python_node(
                    child_ids[1] if sr.invert else child_ids[0],
                    depth + 1,
                    nodes_by_id,
                    unseen_policy=unseen_policy,
                    majority_pd=majority_pd,
                    visiting=next_visiting,
                    include_surrogates=include_surrogates,
                )
                t_right_1 = _python_node(
                    child_ids[0] if sr.invert else child_ids[1],
                    depth + 1,
                    nodes_by_id,
                    unseen_policy=unseen_policy,
                    majority_pd=majority_pd,
                    visiting=next_visiting,
                    include_surrogates=include_surrogates,
                )
                lines.append(
                    f"{pad}elif {s_raw} is not None and {s_raw} == {s_raw} "
                    f"and {s_raw} in {sb0}:"
                )
                lines.extend(t_left_1)
                lines.append(
                    f"{pad}elif {s_raw} is not None and {s_raw} == {s_raw} "
                    f"and {s_raw} in {sb1}:"
                )
                lines.extend(t_right_1)

        lines.append(f"{pad}else:")
        lines.extend(
            _python_node(
                node_id,
                depth + 1,
                nodes_by_id,
                unseen_policy=unseen_policy,
                majority_pd=majority_pd,
                visiting=visiting,
                include_surrogates=include_surrogates,
                skip_surrogates_here=True,
            )
        )
        return lines

    if split.threshold is not None:
        if len(child_ids) != 2:
            raise ValueError(
                f"Threshold split on {split.predictor!r} has exactly 2 branches, "
                f"got {len(child_ids)} children."
            )
        lines = [f"{pad}if {variable} is None or {variable} != {variable}:"]
        lines.extend(
            _python_unseen_fallback(
                pad + "    ",
                split.predictor,
                variable,
                unseen_policy=unseen_policy,
                majority_pd=majority_pd,
                reason="Missing value",
            )
        )
        lines.append(f"{pad}if {variable} <= {_python_number(split.threshold)}:")
        lines.extend(
            _python_node(
                child_ids[0],
                depth + 1,
                nodes_by_id,
                unseen_policy=unseen_policy,
                majority_pd=majority_pd,
                visiting=next_visiting,
                include_surrogates=include_surrogates,
            )
        )
        lines.append(f"{pad}else:")
        lines.extend(
            _python_node(
                child_ids[1],
                depth + 1,
                nodes_by_id,
                unseen_policy=unseen_policy,
                majority_pd=majority_pd,
                visiting=next_visiting,
                include_surrogates=include_surrogates,
            )
        )
        return lines

    if split.bin_edges:
        edges = tuple(split.bin_edges)
        merged = _merged_bin_branches(split)
        if merged is not None:
            if len(child_ids) != len(merged):
                raise ValueError(
                    f"CHAID split on {split.predictor!r} has {len(merged)} "
                    f"consolidated branches, got {len(child_ids)} children."
                )
            lines = [f"{pad}if {variable} is None or {variable} != {variable}:"]
            lines.extend(
                _python_unseen_fallback(
                    pad + "    ",
                    split.predictor,
                    variable,
                    unseen_policy=unseen_policy,
                    majority_pd=majority_pd,
                    reason="Missing value",
                )
            )
            for index, (_lo, hi) in enumerate(merged):
                if hi == len(edges):
                    lines.append(f"{pad}else:")
                else:
                    keyword = "if" if index == 0 else "elif"
                    lines.append(
                        f"{pad}{keyword} {variable} <= {_python_number(edges[hi])}:"
                    )
                lines.extend(
                    _python_node(
                        child_ids[index],
                        depth + 1,
                        nodes_by_id,
                        unseen_policy=unseen_policy,
                        majority_pd=majority_pd,
                        visiting=next_visiting,
                        include_surrogates=include_surrogates,
                    )
                )
            return lines
        if len(child_ids) != len(edges) + 1:
            raise ValueError(
                f"CHAID split on {split.predictor!r} with {len(edges)} edges needs "
                f"{len(edges) + 1} children, got {len(child_ids)}."
            )
        lines = [f"{pad}if {variable} is None or {variable} != {variable}:"]
        lines.extend(
            _python_unseen_fallback(
                pad + "    ",
                split.predictor,
                variable,
                unseen_policy=unseen_policy,
                majority_pd=majority_pd,
                reason="Missing value",
            )
        )
        for index, edge in enumerate(edges):
            keyword = "if" if index == 0 else "elif"
            lines.append(f"{pad}{keyword} {variable} <= {_python_number(edge)}:")
            lines.extend(
                _python_node(
                    child_ids[index],
                    depth + 1,
                    nodes_by_id,
                    unseen_policy=unseen_policy,
                    majority_pd=majority_pd,
                    visiting=next_visiting,
                    include_surrogates=include_surrogates,
                )
            )
        lines.append(f"{pad}else:")
        lines.extend(
            _python_node(
                child_ids[-1],
                depth + 1,
                nodes_by_id,
                unseen_policy=unseen_policy,
                majority_pd=majority_pd,
                visiting=next_visiting,
                include_surrogates=include_surrogates,
            )
        )
        return lines

    if split.branches is not None:
        branch_values = tuple(split.branches)
        if len(branch_values) != len(child_ids):
            raise ValueError(
                f"Categorical split on {split.predictor!r} needs exactly one "
                f"branch value set per child ({len(child_ids)} children), got "
                f"{len(branch_values)} value sets."
            )
        lines = []
        for index in range(len(child_ids)):
            keyword = "if" if index == 0 else "elif"
            values = _python_tuple(branch_values[index])
            lines.append(f"{pad}{keyword} {variable} in {values}:")
            lines.extend(
                _python_node(
                    child_ids[index],
                    depth + 1,
                    nodes_by_id,
                    unseen_policy=unseen_policy,
                    majority_pd=majority_pd,
                    visiting=next_visiting,
                    include_surrogates=include_surrogates,
                )
            )
        # An unseen categorical value matches no branch set; apply the same
        # residual policy as the backend and the other scoring exporters.
        lines.append(f"{pad}else:")
        lines.extend(
            _python_unseen_fallback(
                pad + "    ",
                split.predictor,
                variable,
                unseen_policy=unseen_policy,
                majority_pd=majority_pd,
                reason="Unseen category",
            )
        )
        return lines

    raise ValueError(
        f"Split on {split.predictor!r} has neither threshold, bin_edges nor "
        f"branches; it cannot be exported to Python."
    )


def export_to_python(
    model: TreeModel,
    imputer: ImputationSpec,
    *,
    unseen_policy: str = "exclude",
    node_id: int | None = None,
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str:
    """Export ``model`` as a self-contained, dependency-free Python script.

    Preserves byte-for-byte Phase 4.0/8.0 output when ``include_surrogates`` is
    ``False``. When ``include_surrogates=True`` and the model has stored
    surrogate splits, missing primary values cascade through stored surrogates
    before falling back to training-fitted imputation constants. If the model
    has no stored surrogates, surrogates are cleanly omitted without simulation.
    """
    _ensure_unseen_policy(unseen_policy)
    _validate_bool_flag(include_surrogates, "include_surrogates")
    use_surrogates = bool(
        include_surrogates and getattr(model, "has_surrogates", False)
    )
    nodes_by_id = _index_nodes(model)
    root = model.root_id if node_id is None else node_id
    predictors = _python_predictors(
        root, nodes_by_id, include_surrogates=use_surrogates
    )

    variables = {}
    for predictor in predictors:
        variable = _python_variable(predictor)
        for other, taken in variables.items():
            if taken == variable:
                raise ValueError(
                    f"Predictors {other!r} and {predictor!r} both map to the "
                    f"variable {variable!r}; rename one of them before exporting."
                )
        variables[predictor] = variable

    majority_pd = _majority_leaf_pd(model) if unseen_policy == "majority" else None
    if unseen_policy == "error":
        policy_header = (
            "# Unseen policy: error (unseen categories raise ValueError; caller sees the exception)"
        )
    elif unseen_policy == "majority":
        policy_header = (
            "# Unseen policy: majority (unseen categories route to the majority "
            f"leaf, pd={majority_pd:.4f})"
        )
    else:
        policy_header = (
            "# Unseen policy: exclude (unseen categories return None; caller must filter)"
        )
    return_type = "float | None" if unseen_policy == "exclude" else "float"

    class_labels = tuple(getattr(model, "class_labels", ()))
    lines = [
        f"# TreeGov Model Fingerprint: {_sanitize_comment(model.params_fingerprint)}",
        policy_header,
    ]
    if len(class_labels) > 2:
        k_classes = len(class_labels)
        label_0 = _sanitize_comment(repr(class_labels[0]))
        lines.append(
            f"# Multiclass note (K={k_classes}): exports class of interest "
            f"{label_0} (index 0); classes 1..{k_classes - 1} omitted"
        )
    if use_surrogates:
        lines.append(
            "# Surrogates: enabled (primary missing values cascade through stored surrogate splits)"
        )
    for key, val in _governance_entries(governance_context):
        lines.append(f"# Governance {key}: {val}")
    lines.extend([
        "",
        f"def predict(row: dict) -> {return_type}:",
        "    return _eval_tree(row)",
        "",
        "",
        f"def _eval_tree(row: dict) -> {return_type}:",
    ])

    str_cat_predictors: set[str] = set()
    stack_p = [root]
    seen_p: set[int] = set()
    while stack_p:
        nid_p = stack_p.pop()
        if nid_p in seen_p or nid_p not in nodes_by_id:
            continue
        seen_p.add(nid_p)
        nd_p = nodes_by_id[nid_p]
        if nd_p.is_leaf or nd_p.split is None:
            continue
        if _is_str_typed_categorical(nd_p.split, imputer):
            str_cat_predictors.add(nd_p.split.predictor)
        if use_surrogates:
            for sr_p in tuple(getattr(nd_p, "surrogates", ()) or ()):
                if _is_str_typed_categorical(sr_p.split, imputer):
                    str_cat_predictors.add(sr_p.split.predictor)
        stack_p.extend(tuple(nd_p.child_ids))

    if use_surrogates:
        for predictor in predictors:
            raw_var = _python_raw_variable(predictor)
            lines.append(f"    {raw_var} = row.get({repr(predictor)})")
            if predictor in str_cat_predictors:
                lines.append(
                    f"    if {raw_var} is not None and {raw_var} == {raw_var}:"
                )
                lines.append(f"        {raw_var} = str({raw_var})")

    for predictor in predictors:
        for line in _python_imputation(
            predictor,
            variables[predictor],
            imputer,
            coerce_str=(predictor in str_cat_predictors),
        ):
            lines.append("    " + line)

    lines.extend(
        _python_node(
            root,
            1,
            nodes_by_id,
            unseen_policy=unseen_policy,
            majority_pd=majority_pd,
            include_surrogates=use_surrogates,
        )
    )

    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# Markdown exporter
# --------------------------------------------------------------------------- #


def _format_rule_condition(
    split: object,
    index: int,
    *,
    use_labels: bool = True,
) -> str:
    """Format a human-readable condition string for Decision/Markdown rules."""
    pred_expr = str(split.predictor) if use_labels else f"[{split.predictor}]"
    if split.threshold is not None:
        thr = _validate_finite_float(split.threshold, f"{split.predictor} threshold")
        if index == 0:
            return f"{pred_expr} <= {repr(thr)}"
        if index == 1:
            return f"{pred_expr} > {repr(thr)}"
        raise ValueError(
            f"Threshold split on {split.predictor!r} has at most 2 branches, "
            f"got index {index}."
        )
    if split.bin_edges:
        edges = tuple(
            _validate_finite_float(edge, f"{split.predictor} bin_edges[{idx}]")
            for idx, edge in enumerate(split.bin_edges)
        )
        merged = _merged_bin_branches(split)
        if merged is not None:
            lo, hi = merged[index]
            if hi == len(edges):
                return f"{pred_expr} > {repr(edges[lo - 1])}"
            if lo == 0:
                return f"{pred_expr} <= {repr(edges[hi])}"
            return f"({pred_expr} > {repr(edges[lo - 1])} AND {pred_expr} <= {repr(edges[hi])})"
        if index == 0:
            return f"{pred_expr} <= {repr(edges[0])}"
        if index == len(edges):
            return f"{pred_expr} > {repr(edges[-1])}"
        return f"({pred_expr} > {repr(edges[index - 1])} AND {pred_expr} <= {repr(edges[index])})"
    if split.branches is not None:
        values = tuple(split.branches[index])
        formatted = ", ".join(repr(v) for v in values)
        return f"{pred_expr} IN ({formatted})"
    raise ValueError(
        f"Split on {split.predictor!r} has neither threshold, bin_edges nor "
        "branches; it cannot be formatted as a rule."
    )


def _format_surrogate_annotation(
    primary_predictor: str,
    sr: object,
    child_ids: tuple[int, ...],
    rank: int,
    *,
    use_labels: bool = True,
) -> str:
    """Format one surrogate fallback annotation line."""
    left_cid = child_ids[1] if sr.invert else child_ids[0]
    right_cid = child_ids[0] if sr.invert else child_ids[1]
    cond_left = _format_rule_condition(sr.split, 0, use_labels=use_labels)
    cond_right = _format_rule_condition(sr.split, 1, use_labels=use_labels)
    primary_expr = primary_predictor if use_labels else f"[{primary_predictor}]"
    return (
        f"Surrogate fallback #{rank}: IF {primary_expr} IS MISSING AND "
        f"{cond_left} (agreement={float(sr.agreement):.3f}) -> Node {left_cid} "
        f"(ELSE {cond_right} -> Node {right_cid})"
    )


def export_to_markdown(
    model: TreeModel,
    *,
    unseen_policy: str = "exclude",
    node_id: int | None = None,
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str:
    """Export ``model`` as a human-readable Markdown report.

    Preserves byte-for-byte Phase 4.0/8.0 output when ``include_surrogates`` is
    ``False``. When ``include_surrogates=True`` and the model has stored
    surrogate splits, appends surrogate fallback annotations beneath each split.
    If the model has no stored surrogates, surrogates are cleanly omitted.
    """
    _ensure_unseen_policy(unseen_policy)
    _validate_bool_flag(include_surrogates, "include_surrogates")
    use_surrogates = bool(
        include_surrogates and getattr(model, "has_surrogates", False)
    )
    majority_pd = _majority_leaf_pd(model) if unseen_policy == "majority" else None
    nodes_by_id = _index_nodes(model)
    class_labels = tuple(getattr(model, "class_labels", ()))
    is_multiclass = len(class_labels) > 2

    def _append_md_surrogates(
        lines_out: list[str],
        indent: str,
        node_obj: object,
        split_obj: object,
        child_ids_tuple: tuple[int, ...],
    ) -> None:
        if not use_surrogates or len(child_ids_tuple) != 2:
            return
        for rank, sr in enumerate(
            tuple(getattr(node_obj, "surrogates", ()) or ()), start=1
        ):
            note = _format_surrogate_annotation(
                split_obj.predictor, sr, child_ids_tuple, rank, use_labels=True
            )
            lines_out.append(f"{indent}  - {note}\n")

    def _md_node(node_id: int, depth: int, visiting: frozenset[int]) -> str:
        """Render one node and its descendants as a nested Markdown list.

        ``depth`` counts indentation levels of two spaces. Leaves render as a
        single bullet with the leaf probability (and the full class vector when
        ``K > 2``); internal nodes render as a bullet naming the split
        predictor followed by one indented sub-bullet per branch, whose bodies
        recurse into the children.
        """
        if node_id in visiting:
            raise ValueError(
                f"[exporters] cycle detected in Markdown export at node_id {node_id}."
            )
        try:
            node = nodes_by_id[node_id]
        except KeyError as exc:
            raise KeyError(
                f"node_id {node_id} is not present in model.nodes."
            ) from exc

        indent = "  " * depth

        if node.is_leaf:
            pd_0 = _validate_finite_float(
                node.pd_final[0], f"leaf {node.node_id} pd_final[0]"
            )
            if is_multiclass:
                labels = (
                    tuple(node.class_labels)
                    if len(node.class_labels) == len(node.pd_final)
                    else class_labels
                )
                if len(labels) != len(node.pd_final):
                    raise ValueError(
                        f"[exporters] leaf {node.node_id} pd_final length "
                        f"{len(node.pd_final)} != class_labels length {len(labels)}."
                    )
                vec = ", ".join(
                    f"{lbl}: {_validate_finite_float(prob, f'leaf {node.node_id} pd_final[{idx}]'):.4f}"
                    for idx, (lbl, prob) in enumerate(zip(labels, node.pd_final))
                )
                return (
                    f"{indent}- **Leaf {node.node_id}**: "
                    f"Probability ({labels[0]}) = {pd_0:.4f} | Vector = ({vec})\n"
                )
            return (
                f"{indent}- **Leaf {node.node_id}**: "
                f"Probability = {pd_0:.4f}\n"
            )

        split = node.split
        if split is None:
            raise ValueError(
                f"Internal node {node_id} has no SplitConfig; it cannot be exported."
            )

        child_ids = tuple(node.child_ids)
        if len(child_ids) < 2:
            raise ValueError(
                f"Internal node {node_id} must have at least 2 children, "
                f"got {len(child_ids)}."
            )

        next_visiting = visiting | {node_id}
        lines = [
            f"{indent}- **Node {node.node_id}** (Split on `{split.predictor}`):\n"
        ]

        if split.threshold is not None:
            if len(child_ids) != 2:
                raise ValueError(
                    f"Threshold split on {split.predictor!r} has exactly 2 "
                    f"branches, got {len(child_ids)} children."
                )
            _validate_finite_float(split.threshold, f"node {node_id} threshold")
            lines.append(
                f"{indent}  - If <= {split.threshold}:\n"
                + _md_node(child_ids[0], depth + 1, next_visiting)
            )
            lines.append(
                f"{indent}  - Else:\n"
                + _md_node(child_ids[1], depth + 1, next_visiting)
            )
            _append_md_surrogates(lines, indent, node, split, child_ids)
            return "".join(lines)

        if split.bin_edges:
            edges = tuple(split.bin_edges)
            for idx, edge in enumerate(edges):
                _validate_finite_float(edge, f"node {node_id} bin_edges[{idx}]")
            merged = _merged_bin_branches(split)
            if merged is not None:
                # CHAID continuo con ramas fusionadas (H-5.0.c-1): reglas por
                # RAMA consolidada, espejo del routing de tree_builder (§16.3).
                if len(child_ids) != len(merged):
                    raise ValueError(
                        f"CHAID split on {split.predictor!r} has {len(merged)} "
                        f"consolidated branches, got {len(child_ids)} children."
                    )
                for index, (_lo, hi) in enumerate(merged):
                    if hi == len(edges):
                        lines.append(
                            f"{indent}  - Else:\n"
                            + _md_node(child_ids[index], depth + 1, next_visiting)
                        )
                        continue
                    keyword = "If" if index == 0 else "Elif"
                    lines.append(
                        f"{indent}  - {keyword} <= {edges[hi]}:\n"
                        + _md_node(child_ids[index], depth + 1, next_visiting)
                    )
                return "".join(lines)
            if len(child_ids) != len(edges) + 1:
                raise ValueError(
                    f"CHAID split on {split.predictor!r} with {len(edges)} edges "
                    f"needs {len(edges) + 1} children, got {len(child_ids)}."
                )
            for index, edge in enumerate(edges):
                keyword = "If" if index == 0 else "Elif"
                lines.append(
                    f"{indent}  - {keyword} <= {edge}:\n"
                    + _md_node(child_ids[index], depth + 1, next_visiting)
                )
            lines.append(
                f"{indent}  - Else:\n"
                + _md_node(child_ids[-1], depth + 1, next_visiting)
            )
            return "".join(lines)

        if split.branches:
            branch_values = tuple(split.branches)
            if len(branch_values) != len(child_ids):
                raise ValueError(
                    f"Categorical split on {split.predictor!r} needs exactly "
                    f"one branch value set per child ({len(child_ids)} "
                    f"children), got {len(branch_values)} value sets."
                )
            # One rule per branch value set (CHAID emits exactly one set per
            # child), followed by a residual bullet describing the active
            # policy for values unseen at training time.
            for index in range(len(child_ids)):
                keyword = "If" if index == 0 else "Elif"
                lines.append(
                    f"{indent}  - {keyword} in {branch_values[index]}:\n"
                    + _md_node(child_ids[index], depth + 1, next_visiting)
                )
            if unseen_policy == "error":
                lines.append(
                    f"{indent}  - Else (unseen category → ValueError raised; policy = error):\n"
                )
            elif unseen_policy == "majority":
                lines.append(
                    f"{indent}  - Else (unseen category → routed to majority leaf "
                    f"pd={majority_pd:.4f}; policy = majority):\n"
                )
            else:
                lines.append(
                    f"{indent}  - Else (unseen category → not scored; policy = exclude):\n"
                )
            _append_md_surrogates(lines, indent, node, split, child_ids)
            return "".join(lines)

        raise ValueError(
            f"Split on {split.predictor!r} has neither threshold, bin_edges nor "
            f"branches; it cannot be exported to Markdown."
        )

    if unseen_policy == "error":
        policy_header = (
            "**Unseen policy:** error (unseen categories abort the scoring; "
            "caller sees the exception)."
        )
    elif unseen_policy == "majority":
        policy_header = (
            "**Unseen policy:** majority (unseen categories route to the "
            f"majority leaf, pd={majority_pd:.4f})."
        )
    else:
        policy_header = (
            "**Unseen policy:** exclude (unseen categories are not scored; "
            "caller must filter NULL/None)."
        )
    header_lines = [
        "# TreeGov Decision Tree",
        "",
        f"**Fingerprint:** {_sanitize_comment(model.params_fingerprint)}",
        f"**Method:** {_sanitize_comment(model.method)}",
        policy_header,
    ]
    if is_multiclass:
        header_lines.append(
            f"**Multiclass note (K={len(class_labels)}):** primary score is "
            f"class of interest {class_labels[0]!r} (index 0); full class "
            "probability vector shown per leaf."
        )
    if use_surrogates:
        header_lines.append(
            "**Surrogates:** enabled (stored surrogate fallback rules listed per split)."
        )
    for key, val in _governance_entries(governance_context):
        header_lines.append(f"**Governance {key}:** {val}")
    header_lines.extend(["", "## Decision Rules", "", ""])
    header = "\n".join(header_lines)
    return header + _md_node(
        model.root_id if node_id is None else node_id, 0, frozenset()
    )


# --------------------------------------------------------------------------- #
# Decision Rulebook exporter (IF ... THEN ... — DEC-53)
# --------------------------------------------------------------------------- #


def _decision_class_codes(model: TreeModel) -> tuple[str, ...]:
    """Derive raw technical class codes in canonical class order."""
    class_labels = tuple(getattr(model, "class_labels", ()))
    k_classes = len(class_labels)
    if k_classes == 0:
        return ()
    target_class = getattr(model, "target_class", 0)
    if k_classes == 2 and isinstance(target_class, numbers.Integral) and not isinstance(target_class, bool):
        t_int = int(target_class)
        if t_int in (0, 1):
            return (str(t_int), str(1 - t_int))
    return (str(target_class),) + tuple(f"class_{idx}" for idx in range(1, k_classes))


def export_to_decision(
    model: TreeModel,
    imputer: ImputationSpec | None = None,
    *,
    unseen_policy: str = "exclude",
    node_id: int | None = None,
    node_ids: Sequence[int] | None = None,
    use_labels: bool = True,
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str:
    """Export ``model`` as a structured MRM IF...THEN decision rulebook."""
    _ensure_unseen_policy(unseen_policy)
    _validate_bool_flag(use_labels, "use_labels")
    _validate_bool_flag(include_surrogates, "include_surrogates")
    use_surrogates = bool(
        include_surrogates and getattr(model, "has_surrogates", False)
    )
    nodes_by_id = _index_nodes(model)
    selected_roots = _resolve_selected_node_ids(
        model,
        nodes_by_id,
        node_id=node_id,
        node_ids=node_ids,
        default_all_leaves=True,
    )

    leaf_ids_ordered: list[int] = []
    seen_leaves: set[int] = set()
    for root_nid in selected_roots:
        for lid in _subtree_leaf_ids(nodes_by_id, root_nid):
            if lid not in seen_leaves:
                seen_leaves.add(lid)
                leaf_ids_ordered.append(lid)

    class_labels = tuple(getattr(model, "class_labels", ()))
    class_codes = _decision_class_codes(model)
    majority_pd = _majority_leaf_pd(model) if unseen_policy == "majority" else None

    header_lines = [
        "TreeGov Decision Rulebook",
        f"Fingerprint: {_sanitize_comment(model.params_fingerprint)}",
        f"Method: {_sanitize_comment(model.method)}",
        f"Unseen policy: {unseen_policy}"
        + (f" (majority leaf PD={majority_pd:.4f})" if majority_pd is not None else ""),
        f"Display mode: {'labels' if use_labels else 'codes'}",
    ]
    if use_surrogates:
        header_lines.append("Surrogates: enabled")
    if imputer is not None:
        means = getattr(imputer, "means", None) or {}
        modes = getattr(imputer, "modes", None) or {}
        imp_parts: list[str] = []
        for col in sorted(means):
            imp_parts.append(
                f"{col}={repr(_validate_finite_float(means[col], f'imputer.means[{col!r}]'))}"
            )
        for col in sorted(modes):
            imp_parts.append(f"{col}={modes[col]!r}")
        if imp_parts:
            header_lines.append(f"Imputation (train-fitted): {', '.join(imp_parts)}")
    for key, val in _governance_entries(governance_context):
        header_lines.append(f"Governance {key}: {val}")

    body_lines: list[str] = [""]
    for rule_idx, lid in enumerate(leaf_ids_ordered, start=1):
        leaf = nodes_by_id[lid]
        steps = _path_from_root(model, nodes_by_id, lid)
        if steps:
            cond_str = " AND ".join(
                _format_rule_condition(parent.split, b_idx, use_labels=use_labels)
                for parent, b_idx in steps
            )
        else:
            cond_str = "TRUE (Root)"

        pd_0 = _validate_finite_float(leaf.pd_final[0], f"leaf {lid} pd_final[0]")
        pred_idx = getattr(leaf, "predicted_class_index", None)
        if pred_idx is not None:
            best_idx = int(pred_idx)
        else:
            cm = getattr(model, "cost_matrix", None)
            if cm is not None and len(cm) > 0:
                best_idx = int(predict_node_class(leaf.pd_final, cm))
            else:
                best_idx = max(
                    range(len(leaf.pd_final)),
                    key=lambda idx: float(leaf.pd_final[idx]),
                )
        if use_labels and best_idx < len(class_labels):
            pred_str = str(class_labels[best_idx])
            pd_label = f"PD ({class_labels[0]})" if class_labels else "PD"
        else:
            pred_str = (
                class_codes[best_idx]
                if best_idx < len(class_codes)
                else str(best_idx)
            )
            pd_label = "PD"

        n_events_0 = int(leaf.n_events[0]) if leaf.n_events else 0
        body_lines.append(f"Rule {rule_idx} (Node {lid}):")
        body_lines.append(f"  IF {cond_str}")
        body_lines.append(
            f"  THEN Predicted = {pred_str}, {pd_label} = {pd_0:.4f}, "
            f"n = {int(leaf.n)}, Events = {n_events_0}"
        )

        if use_surrogates and steps:
            for parent, _b_idx in steps:
                p_surrs = tuple(getattr(parent, "surrogates", ()) or ())
                if not p_surrs or len(tuple(parent.child_ids)) != 2:
                    continue
                for rank, sr in enumerate(p_surrs, start=1):
                    note = _format_surrogate_annotation(
                        parent.split.predictor,
                        sr,
                        tuple(parent.child_ids),
                        rank,
                        use_labels=use_labels,
                    )
                    body_lines.append(f"  [Node {parent.node_id}] {note}")

    return "\n".join(header_lines + body_lines) + "\n"


# --------------------------------------------------------------------------- #
# Structured Model Exporters (JSON / XML — EXT-05)
# --------------------------------------------------------------------------- #


def _serialize_split(split: object | None, node_id: int) -> dict[str, object] | None:
    """Serialize a SplitConfig into strictly finite JSON-native primitives."""
    if split is None:
        return None
    branches_out: list[list[object]] | None = None
    if split.branches is not None:
        branches_out = [
            [
                _json_safe_value(v, f"node {node_id} split.branches")
                for v in branch
            ]
            for branch in split.branches
        ]
    bin_edges_out = [
        _validate_finite_float(edge, f"node {node_id} split.bin_edges[{idx}]")
        for idx, edge in enumerate(split.bin_edges or ())
    ]
    return {
        "predictor": str(split.predictor),
        "method": str(split.method),
        "statistic": _validate_finite_float(
            split.statistic, f"node {node_id} split.statistic"
        ),
        "statistic_name": str(split.statistic_name),
        "df": None if split.df is None else _json_safe_value(
            split.df, f"node {node_id} split.df"
        ),
        "parent_n": int(split.parent_n),
        "child_ns": [int(c) for c in split.child_ns],
        "p_value": (
            None
            if split.p_value is None
            else _validate_finite_float(
                split.p_value, f"node {node_id} split.p_value"
            )
        ),
        "p_value_adjusted": (
            None
            if split.p_value_adjusted is None
            else _validate_finite_float(
                split.p_value_adjusted, f"node {node_id} split.p_value_adjusted"
            )
        ),
        "bonferroni_multiplier": (
            None
            if split.bonferroni_multiplier is None
            else int(split.bonferroni_multiplier)
        ),
        "n_merges": None if split.n_merges is None else int(split.n_merges),
        "threshold": (
            None
            if split.threshold is None
            else _validate_finite_float(
                split.threshold, f"node {node_id} split.threshold"
            )
        ),
        "branches": branches_out,
        "bin_edges": bin_edges_out,
        "impurity_gain": (
            None
            if split.impurity_gain is None
            else _validate_finite_float(
                split.impurity_gain, f"node {node_id} split.impurity_gain"
            )
        ),
    }


def _build_model_payload(
    model: TreeModel,
    *,
    governance_context: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Build a canonical, strictly finite dictionary representation of ``model``."""
    if governance_context is not None and not isinstance(
        governance_context, Mapping
    ):
        raise TypeError("[exporters] governance_context must be a Mapping or None.")
    governance_dict: dict[str, object] = (
        {
            str(k): _json_safe_value(v, f"governance_context.{k}")
            for k, v in sorted(governance_context.items(), key=lambda kv: str(kv[0]))
        }
        if governance_context is not None
        else {}
    )
    nodes_payload: list[dict[str, object]] = []
    for nd in model.nodes:
        nid = int(nd.node_id)
        nodes_payload.append(
            {
                "node_id": nid,
                "parent_id": None if nd.parent_id is None else int(nd.parent_id),
                "depth": int(nd.depth),
                "n": int(nd.n),
                "n_events": [int(c) for c in nd.n_events],
                "w_events": [
                    _validate_finite_float(w, f"node {nid} w_events[{idx}]")
                    for idx, w in enumerate(nd.w_events)
                ],
                "pd_jeffreys": [
                    _validate_finite_float(p, f"node {nid} pd_jeffreys[{idx}]")
                    for idx, p in enumerate(nd.pd_jeffreys)
                ],
                "pd_final": [
                    _validate_finite_float(p, f"node {nid} pd_final[{idx}]")
                    for idx, p in enumerate(nd.pd_final)
                ],
                "gini_impurity": _validate_finite_float(
                    nd.gini_impurity, f"node {nid} gini_impurity"
                ),
                "is_leaf": bool(nd.is_leaf),
                "leaf_reason": (
                    None if nd.leaf_reason is None else str(nd.leaf_reason)
                ),
                "child_ids": [int(cid) for cid in nd.child_ids],
                "split": _serialize_split(nd.split, nid),
            }
        )
    return {
        "schema_version": "1.0",
        "method": str(model.method),
        "params_fingerprint": str(model.params_fingerprint),
        "root_id": int(model.root_id),
        "target_class": _json_safe_value(model.target_class, "target_class"),
        "target_class_index": int(model.target_class_index),
        "class_labels": [str(lbl) for lbl in model.class_labels],
        "governance": governance_dict,
        "nodes": nodes_payload,
    }


def export_model_json(
    model: TreeModel,
    *,
    governance_context: Mapping[str, object] | None = None,
) -> str:
    """Export ``model`` and governance metadata as strict UTF-8 JSON (no NaN)."""
    payload = _json_safe_value(
        _build_model_payload(model, governance_context=governance_context),
        "model_payload",
    )
    return json.dumps(payload, allow_nan=False, ensure_ascii=False, indent=2)


def export_model_xml(
    model: TreeModel,
    *,
    governance_context: Mapping[str, object] | None = None,
) -> str:
    """Export ``model`` and governance metadata as well-formed UTF-8 XML."""
    payload = _build_model_payload(
        model, governance_context=governance_context
    )
    root = ET.Element(
        "TreeGovModel",
        {
            "schema_version": str(payload["schema_version"]),
            "method": str(payload["method"]),
            "params_fingerprint": str(payload["params_fingerprint"]),
            "root_id": str(payload["root_id"]),
            "target_class": str(payload["target_class"]),
            "target_class_index": str(payload["target_class_index"]),
        },
    )

    labels_el = ET.SubElement(root, "ClassLabels")
    class_labels: list[str] = payload["class_labels"]  # type: ignore[assignment]
    for idx, label in enumerate(class_labels):
        cls_el = ET.SubElement(labels_el, "Class", {"index": str(idx)})
        cls_el.text = label

    gov_el = ET.SubElement(root, "Governance")
    gov_map: dict[str, object] = payload["governance"]  # type: ignore[assignment]
    for key, val in gov_map.items():
        entry_el = ET.SubElement(gov_el, "Entry", {"key": str(key)})
        entry_el.text = "" if val is None else str(val)

    nodes_el = ET.SubElement(root, "Nodes")
    nodes_list: list[dict[str, object]] = payload["nodes"]  # type: ignore[assignment]
    for nd in nodes_list:
        attrs = {
            "node_id": str(nd["node_id"]),
            "parent_id": "" if nd["parent_id"] is None else str(nd["parent_id"]),
            "depth": str(nd["depth"]),
            "n": str(nd["n"]),
            "is_leaf": "true" if nd["is_leaf"] else "false",
            "gini_impurity": repr(nd["gini_impurity"]),
        }
        if nd["leaf_reason"] is not None:
            attrs["leaf_reason"] = str(nd["leaf_reason"])
        nd_el = ET.SubElement(nodes_el, "Node", attrs)

        stats_el = ET.SubElement(nd_el, "ClassStats")
        n_events: list[int] = nd["n_events"]  # type: ignore[assignment]
        w_events: list[float] = nd["w_events"]  # type: ignore[assignment]
        pd_j: list[float] = nd["pd_jeffreys"]  # type: ignore[assignment]
        pd_f: list[float] = nd["pd_final"]  # type: ignore[assignment]
        for idx, label in enumerate(class_labels):
            stat_attrs = {
                "index": str(idx),
                "label": label,
                "n_events": str(n_events[idx]),
                "pd_jeffreys": repr(pd_j[idx]),
                "pd_final": repr(pd_f[idx]),
            }
            if idx < len(w_events):
                stat_attrs["w_events"] = repr(w_events[idx])
            ET.SubElement(stats_el, "Class", stat_attrs)

        children_el = ET.SubElement(nd_el, "Children")
        child_ids: list[int] = nd["child_ids"]  # type: ignore[assignment]
        for cid in child_ids:
            ET.SubElement(children_el, "Child", {"node_id": str(cid)})

        split_data = nd["split"]
        if isinstance(split_data, dict):
            split_attrs = {
                "predictor": str(split_data["predictor"]),
                "method": str(split_data["method"]),
                "statistic": repr(split_data["statistic"]),
                "statistic_name": str(split_data["statistic_name"]),
                "parent_n": str(split_data["parent_n"]),
            }
            if split_data["n_merges"] is not None:
                split_attrs["n_merges"] = str(split_data["n_merges"])
            if split_data["threshold"] is not None:
                split_attrs["threshold"] = repr(split_data["threshold"])
            if split_data["p_value"] is not None:
                split_attrs["p_value"] = repr(split_data["p_value"])
            if split_data["p_value_adjusted"] is not None:
                split_attrs["p_value_adjusted"] = repr(
                    split_data["p_value_adjusted"]
                )
            if split_data["impurity_gain"] is not None:
                split_attrs["impurity_gain"] = repr(split_data["impurity_gain"])
            split_el = ET.SubElement(nd_el, "Split", split_attrs)

            bin_edges: list[float] = split_data["bin_edges"]  # type: ignore[assignment]
            if bin_edges:
                edges_el = ET.SubElement(split_el, "BinEdges")
                for idx, edge in enumerate(bin_edges):
                    edge_el = ET.SubElement(edges_el, "Edge", {"index": str(idx)})
                    edge_el.text = repr(edge)

            branches = split_data["branches"]
            if isinstance(branches, list):
                branches_el = ET.SubElement(split_el, "Branches")
                for b_idx, branch_vals in enumerate(branches):
                    b_el = ET.SubElement(
                        branches_el, "Branch", {"index": str(b_idx)}
                    )
                    for val in branch_vals:
                        v_el = ET.SubElement(b_el, "Value")
                        v_el.text = str(val)

    for elem in root.iter():
        if elem.text is not None:
            elem.text = _sanitize_xml_text(elem.text)
        if elem.tail is not None:
            elem.tail = _sanitize_xml_text(elem.tail)
        if elem.attrib:
            for attr_k, attr_v in list(elem.attrib.items()):
                elem.attrib[attr_k] = _sanitize_xml_text(attr_v)

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True) + "\n"
