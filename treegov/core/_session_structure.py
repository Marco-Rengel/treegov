"""Interactive tree growth, node-level split editing, and candidate inspection.

Internal delegate module for ``treegov.core.session_state.Session`` (BR-06 / DEC-39).
Implements Phase 9.4 ``DEC-73``, ``DEC-74``, and ``DEC-75``.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping, Sequence
from dataclasses import replace
from numbers import Real
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from ._session_interventions import (
    _commit_structural_edit,
    _count_subtree,
    _is_int,
    _merge_and_reindex,
    _require_editable_session,
    _route_to_node,
    _validate_audit_args,
    _validate_node_id,
    intervene_node,
)
from ._session_modeling import _builder_from_cache
from .engine_registry import get_engine_descriptor
from .tree_builder import BuildContext, GrowSeed, TreeBuilder, TreeModel, TreeNode, route_rows
from .types import PredictorType, SplitConfig, SurrogateRule

if TYPE_CHECKING:
    from .session_state import Session, SessionState

_SPLIT_ERR = ({}, None, None, (), [], [])


def _sf(val: Any) -> float | None:
    if val is None:
        return None
    fv = float(val)
    return fv if math.isfinite(fv) else None


def _native(val: Any) -> Any:
    if isinstance(val, np.bool_):
        return bool(val)
    if isinstance(val, np.integer):
        return int(val)
    return _sf(val) if isinstance(val, (float, np.floating)) else val


def _swap(seq: Sequence[Any], i: int, j: int) -> tuple[Any, ...]:
    items = list(seq)
    items[i], items[j] = items[j], items[i]
    return tuple(items)


def _lambda_w(agreement: float, majority: float) -> float:
    return 0.0 if majority >= 1.0 else float((agreement - majority) / (1.0 - majority))


def _node_ctx(session: Session, tree: TreeModel, nid: int | None = None, *, max_depth: Any = ...):
    X, y, params = session._X_train, session._y_train, session._last_train_params
    spec_d = dict(session._state.spec or ())
    engine = copy.deepcopy(session._last_train_engine)
    md = params["max_depth"] if max_depth is ... else max_depth  # type: ignore[index]
    builder = _builder_from_cache(session, max_depth=md, engine=engine)
    ctx = builder.prepare(X, y, spec_d)  # type: ignore[arg-type]
    if nid is None:
        return X, y, params, spec_d, engine, builder, ctx
    idx = _route_to_node(tree, X, nid)
    y_node = pd.Series(ctx.ycodes[idx], index=ctx.y_index[idx])
    w_node = None if builder._weights is None else ctx.weights[idx]
    return X, params, spec_d, engine, builder, ctx, idx, y_node, w_node


def _growth_context(builder: TreeBuilder, ctx: BuildContext) -> dict[str, object]:
    extra: dict[str, object] = {"class_order": ctx.natural_code_order} if ctx.use_ordered_twoing else {}
    if ctx.has_prior_or_cost_growth:
        extra.update(
            effective_priors=ctx.effective_priors,
            root_class_weights=ctx.root_class_weights,
            cost_matrix=ctx.active_cost_matrix if ctx.non_uniform_costs else None,
            adjust_priors_by_costs=bool(builder._adjust_priors_by_costs),
        )
    return extra


def _eval_pred(engine, method, X_node, y_node, pred, ptype, builder, ctx, w_node) -> SplitConfig | None:
    extra = _growth_context(builder, ctx)
    if method == "QUEST":
        return engine.evaluate(X_node[[pred]], y_node, {pred: ptype}, weights=w_node, **extra)
    return engine.evaluate(
        X_node[pred], y_node, predictor=pred, predictor_type=ptype,
        target_type=builder._target_type, weights=w_node, **extra,
    )


def _passes_floors(parts: list[np.ndarray], w: np.ndarray, params: Mapping[str, object]) -> bool:
    if any(len(p) < int(params["min_child_size"]) for p in parts):  # type: ignore[arg-type]
        return False
    min_w = params.get("min_child_weight")
    return min_w is None or all(float(w[p].sum()) >= float(min_w) for p in parts)


def _bin_run(edges: list[float], nb: int, lo: int, hi: int) -> str:
    l_s = "(-inf" if lo == 0 else f"({edges[lo - 1]:.6g}"
    r_s = "+inf)" if hi == nb - 1 else f"{edges[hi]:.6g}]"
    return f"{l_s}, {r_s}"


def _preview_str(cfg: SplitConfig) -> str:
    if cfg.bin_edges:
        edges, nb, parts = [float(e) for e in cfg.bin_edges], len(cfg.bin_edges) + 1, []
        for g in (cfg.branches or ()):
            idxs = sorted(int(str(l)[4:]) for l in g)
            cuts = [i for i in range(1, len(idxs)) if idxs[i] != idxs[i - 1] + 1]
            bounds = zip([0, *cuts], [*cuts, len(idxs)])
            parts.append(" U ".join(_bin_run(edges, nb, idxs[a], idxs[b - 1]) for a, b in bounds))
        return " | ".join(parts)
    if cfg.threshold is not None:
        return f"{cfg.predictor} <= {float(cfg.threshold):.6g} | {cfg.predictor} > {float(cfg.threshold):.6g}"
    return " | ".join("{" + ",".join(str(v) for v in g) + "}" for g in (cfg.branches or ()))


def _canonical_cats(series: pd.Series, ptype: PredictorType) -> list[Any]:
    nn = series.dropna()
    if ptype == PredictorType.ORDINAL:
        if isinstance(series.dtype, pd.CategoricalDtype) and series.cat.ordered:
            present = set(pd.unique(nn))
            return [c for c in series.cat.categories if c in present]
        try:
            return list(sorted(pd.unique(nn)))
        except TypeError:
            pass
    return sorted(pd.unique(nn), key=str)


def _observed(series: pd.Series, ptype: PredictorType) -> dict[str, Any]:
    if ptype == PredictorType.CONTINUOUS:
        vals = series.dropna().to_numpy(dtype=float)
        if vals.size == 0:
            return {"kind": "range", "min": None, "max": None, "n_distinct": 0, "deciles": []}
        return {
            "kind": "range", "min": _sf(vals.min()), "max": _sf(vals.max()),
            "n_distinct": int(np.unique(vals).size),
            "deciles": [_sf(q) for q in np.quantile(vals, np.linspace(0.1, 0.9, 9))],
        }
    cats = _canonical_cats(series, ptype)
    counts = series.value_counts(dropna=True).to_dict()
    return {"kind": "categories", "categories": [[_native(c), int(counts.get(c, 0))] for c in cats]}


def _node_surrogates(engine, node, X_node, y_node, spec_d, builder, ctx, w_node) -> tuple[bool, list[SurrogateRule]]:
    supports = hasattr(engine, "surrogate_splits") and int(getattr(engine, "max_surrogates", 0)) > 0
    if not supports or node.is_leaf or node.split is None:
        return supports, []
    if node.surrogates:
        return True, list(node.surrogates)
    kw: dict[str, object] = {"target_type": builder._target_type, "weights": w_node}
    if ctx.use_ordered_twoing:
        kw["class_order"] = ctx.natural_code_order
    raw = engine.surrogate_splits(node.split, X_node, y_node, spec_d, **kw)
    return True, [
        SurrogateRule(it.split, float(it.agreement), float(it.majority_to_beat), int(it.n_used), bool(it.flipped))
        for it in raw
    ]


def _is_multiway(method: str) -> bool:
    if method in ("CHAID", "CHAID_EXHAUSTIVE"):
        return True
    if method in ("CRT", "QUEST"):
        return False
    try:
        return get_engine_descriptor(method).family == "chi_square"
    except KeyError as exc:
        raise ValueError(f"[session] unknown engine {method!r}") from exc


def _match_label(raw: object, observed: list[Any], str_counts: dict[str, int]) -> tuple[Any, bool]:
    for cat in observed:
        try:
            if isinstance(raw, bool) == isinstance(cat, bool) and raw == cat:
                return cat, True
        except TypeError:
            continue
    s_raw = str(raw)
    if str_counts.get(s_raw) == 1:
        for cat in observed:
            if str(cat) == s_raw:
                return cat, True
    return None, False


def _validate_and_route(tree, X, w, params, predictor, ptype, split_spec, idx):
    if not isinstance(split_spec, Mapping):
        return (*_SPLIT_ERR, ["split_spec must be a mapping"])
    multiway = _is_multiway(tree.method)
    key = "thresholds" if ptype == PredictorType.CONTINUOUS else "groups"
    if set(split_spec.keys()) != {key}:
        extra = sorted(set(split_spec.keys()) - {key})
        msg = f"unexpected split_spec key(s): {extra!r}" if extra else f"missing required split_spec key {key!r}"
        return (*_SPLIT_ERR, [msg])

    if ptype == PredictorType.CONTINUOUS:
        raw_th = split_spec["thresholds"]
        if isinstance(raw_th, (str, bytes)) or not isinstance(raw_th, Sequence) or not raw_th:
            return (*_SPLIT_ERR, ["thresholds must be a non-empty sequence"])
        if not multiway and len(raw_th) != 1:
            return (*_SPLIT_ERR, [f"engine {tree.method} requires exactly 1 threshold (got {len(raw_th)})"])
        thresholds: list[float] = []
        for item in raw_th:
            if isinstance(item, (bool, np.bool_)) or not isinstance(item, (Real, np.integer, np.floating)):
                return (*_SPLIT_ERR, [f"threshold must be a finite real number: {item!r}"])
            fv = float(item)
            if not math.isfinite(fv):
                return (*_SPLIT_ERR, [f"threshold must be finite: {item!r}"])
            thresholds.append(fv)
        if any(thresholds[k] >= thresholds[k + 1] for k in range(len(thresholds) - 1)):
            return (*_SPLIT_ERR, ["thresholds must be strictly increasing without duplicates"])
        vals = X[predictor].iloc[idx].to_numpy(dtype=float)
        if not np.all(np.isfinite(vals)):
            return (*_SPLIT_ERR, [f"predictor {predictor!r} contains non-finite values"])
        edges = tuple(thresholds)
        if tree.method.startswith("CHAID"):
            threshold, bin_edges = None, edges
            branches: tuple[tuple[Any, ...], ...] | None = tuple((f"bin_{k}",) for k in range(len(edges) + 1))
            bidx = np.digitize(vals, edges, right=True)
            parts = [idx[bidx == k] for k in range(len(edges) + 1)]
        else:
            threshold, branches, bin_edges = thresholds[0], None, ()
            left = vals <= threshold
            parts = [idx[left], idx[~left]]
        canonical: dict[str, Any] = {"thresholds": thresholds}
    else:
        raw_g = split_spec["groups"]
        if isinstance(raw_g, (str, bytes)) or not isinstance(raw_g, Sequence) or len(raw_g) < 2:
            return (*_SPLIT_ERR, ["groups must be a sequence of at least 2 groups"])
        if not multiway and len(raw_g) != 2:
            return (*_SPLIT_ERR, [f"engine {tree.method} requires exactly 2 groups (got {len(raw_g)})"])
        series = X[predictor].iloc[idx]
        obs = _canonical_cats(series, ptype)
        str_counts: dict[str, int] = {}
        for c in obs:
            str_counts[str(c)] = str_counts.get(str(c), 0) + 1
        c2p = {c: p for p, c in enumerate(obs)}
        matched, seen, flat = [], set(), []
        for gi, grp in enumerate(raw_g):
            if isinstance(grp, (str, bytes)) or not isinstance(grp, Sequence) or not grp:
                return (*_SPLIT_ERR, [f"group {gi} must be a non-empty sequence"])
            gm = []
            for lbl in grp:
                cat, ok = _match_label(lbl, obs, str_counts)
                if not ok:
                    return (*_SPLIT_ERR, [f"unknown or ambiguous category {lbl!r} in group {gi}"])
                pos = c2p[cat]
                if pos in seen:
                    return (*_SPLIT_ERR, [f"duplicate category {cat!r} across or within groups"])
                seen.add(pos)
                gm.append(cat)
                flat.append(pos)
            matched.append(tuple(gm) if ptype == PredictorType.ORDINAL else tuple(sorted(gm, key=str)))
        if len(seen) != len(obs):
            miss = [_native(obs[p]) for p in range(len(obs)) if p not in seen]
            return (*_SPLIT_ERR, [f"uncovered observed categories: {miss!r}"])
        if ptype == PredictorType.ORDINAL and flat != list(range(len(obs))):
            return (*_SPLIT_ERR, ["ordinal groups must be contiguous ascending runs of the canonical order"])
        threshold, branches, bin_edges = None, tuple(matched), ()
        parts = [idx[series.isin(list(g)).to_numpy()] for g in branches]
        canonical = {"groups": [[_native(c) for c in g] for g in branches]}

    child_ns, child_ws = [int(len(p)) for p in parts], [float(w[p].sum()) for p in parts]
    min_sz, min_w = int(params["min_child_size"]), params.get("min_child_weight")
    violations: list[str] = []
    for k, (cn, cw) in enumerate(zip(child_ns, child_ws)):
        if cn == 0:
            violations.append(f"child branch {k} is empty")
        elif cn < min_sz:
            violations.append(f"child branch {k} has {cn} rows (< min_child_size={min_sz})")
        if min_w is not None and cw < float(min_w):
            violations.append(f"child branch {k} has weight {cw:.6g} (< min_child_weight={min_w})")
    return canonical, threshold, branches, bin_edges, child_ns, child_ws, violations


def grow_one_level(session: Session, node_id: int | None = None, *, category: str, reason: str) -> SessionState:
    tree = _require_editable_session(session, "grow_one_level", require_cache=True)
    cat, rsn = _validate_audit_args(session, category, reason, "grow_one_level")
    if node_id is not None:
        nid = _validate_node_id(tree, node_id, "grow_one_level")
        if not tree.nodes[nid].is_leaf:
            raise ValueError(f"[session] grow_one_level: node {nid} is not a leaf")
        targets, scope, audit_nid = [nid], "node", nid
    else:
        targets = [nd.node_id for nd in tree.nodes if nd.is_leaf]
        if not targets:
            raise ValueError("[session] grow_one_level: tree has no leaves")
        scope, audit_nid = "tree", tree.root_id
    X, _, params, spec_d, _, builder, ctx = _node_ctx(session, tree)
    tmd = params["max_depth"]
    reps: dict[int, TreeNode] = {}
    next_id, n_exp, relaxed, last_reason = len(tree.nodes), 0, False, "no_split"
    for lid in targets:
        leaf = tree.nodes[lid]
        grown = builder.grow_from(
            ctx, X, spec_d, seeds=(GrowSeed(lid, leaf.parent_id, leaf.depth, _route_to_node(tree, X, lid)),),
            depth_limit=leaf.depth + 1, first_node_id=next_id,
        )
        for nd in grown:
            reps[nd.node_id] = nd
        next_id += len(grown) - 1
        if not grown[0].is_leaf:
            n_exp += 1
            relaxed = relaxed or (tmd is not None and leaf.depth + 1 > int(tmd))
        else:
            last_reason = str(grown[0].leaf_reason)
    if n_exp == 0:
        msg = (f"[session] grow_one_level could not split node {audit_nid} ({last_reason})"
               if node_id is not None else "[session] grow_one_level produced no structural change")
        raise ValueError(msg)
    payload = {"category": cat, "reason": rsn, "scope": scope, "n_expanded": n_exp, "relaxed_max_depth": relaxed}
    return _commit_structural_edit(session, node_id=audit_nid, action="grow_one_level", payload=payload,
                                   new_tree=_merge_and_reindex(session, tree, reps))


def grow_branch(session: Session, node_id: int, *, max_additional_depth: int | None = None,
                category: str, reason: str) -> SessionState:
    tree = _require_editable_session(session, "grow_branch", require_cache=True)
    nid = _validate_node_id(tree, node_id, "grow_branch")
    cat, rsn = _validate_audit_args(session, category, reason, "grow_branch")
    leaf = tree.nodes[nid]
    if not leaf.is_leaf:
        raise ValueError(f"[session] grow_branch: node {nid} is not a leaf")
    if max_additional_depth is not None and (not _is_int(max_additional_depth) or int(max_additional_depth) < 1):
        raise ValueError("[session] grow_branch: max_additional_depth must be None or int >= 1")
    mad = None if max_additional_depth is None else int(max_additional_depth)
    dlim = None if mad is None else leaf.depth + mad
    X, params, spec_d, _, builder, ctx, idx, _, _ = _node_ctx(session, tree, nid, max_depth=dlim)
    tmd = params["max_depth"]
    relaxed = tmd is not None and (dlim is None or dlim > int(tmd))
    grown = builder.grow_from(ctx, X, spec_d, seeds=(GrowSeed(nid, leaf.parent_id, leaf.depth, idx),),
                              depth_limit=dlim, first_node_id=len(tree.nodes))
    if len(grown) <= 1:
        raise ValueError(f"[session] grow_branch could not split node {nid} ({grown[0].leaf_reason})")
    payload = {"category": cat, "reason": rsn, "max_additional_depth": mad,
               "n_new_nodes": len(grown) - 1, "relaxed_max_depth": relaxed}
    return _commit_structural_edit(session, node_id=nid, action="grow_branch", payload=payload,
                                   new_tree=_merge_and_reindex(session, tree, {nd.node_id: nd for nd in grown}))


def remove_branch(session: Session, node_id: int, *, category: str, reason: str) -> SessionState:
    tree = _require_editable_session(session, "remove_branch")
    nid = _validate_node_id(tree, node_id, "remove_branch")
    cat, rsn = _validate_audit_args(session, category, reason, "remove_branch")
    return intervene_node(session, nid, "prune_branch", payload={"category": cat, "reason": rsn}, strict_audit=True)


def remove_one_level(session: Session, *, category: str, reason: str) -> SessionState:
    tree = _require_editable_session(session, "remove_one_level")
    cat, rsn = _validate_audit_args(session, category, reason, "remove_one_level")
    max_d = max(nd.depth for nd in tree.nodes)
    if max_d < 2:
        raise ValueError("[session] remove_one_level requires tree depth >= 2")
    cd = max_d - 1
    reps = {nd.node_id: replace(nd, is_leaf=True, split=None, child_ids=(), leaf_reason="podado", surrogates=())
            for nd in tree.nodes if not nd.is_leaf and nd.depth == cd}
    payload = {"category": cat, "reason": rsn, "scope": "tree", "n_collapsed": len(reps), "collapsed_depth": cd}
    return _commit_structural_edit(session, node_id=tree.root_id, action="remove_one_level", payload=payload,
                                   new_tree=_merge_and_reindex(session, tree, reps))


def move_node_sibling(session: Session, node_id: int, direction: str, *, category: str, reason: str) -> SessionState:
    tree = _require_editable_session(session, "move_node_sibling")
    nid = _validate_node_id(tree, node_id, "move_node_sibling")
    cat, rsn = _validate_audit_args(session, category, reason, "move_node_sibling")
    if direction not in ("left", "right"):
        raise ValueError(f"[session] move_node_sibling: invalid direction {direction!r}")
    nd = tree.nodes[nid]
    if nd.parent_id is None:
        raise ValueError("[session] move_node_sibling: root node cannot be reordered")
    parent = tree.nodes[nd.parent_id]
    cfg = parent.split
    if cfg is None or cfg.threshold is not None:
        raise ValueError("[session] threshold splits have a fixed left (<=) / right (>) order and cannot be reordered")
    i = parent.child_ids.index(nid)
    j = i - 1 if direction == "left" else i + 1
    if not (0 <= j < len(parent.child_ids)):
        raise ValueError(f"[session] move_node_sibling: node {nid} cannot move {direction}")
    new_cfg = replace(cfg, branches=_swap(cfg.branches or (), i, j), child_ns=_swap(cfg.child_ns, i, j))
    new_children = _swap(parent.child_ids, i, j)
    new_surrs = (tuple(replace(s, invert=not s.invert) for s in parent.surrogates)
                 if len(new_children) == 2 and parent.surrogates else parent.surrogates)
    payload = {"category": cat, "reason": rsn, "from_index": i, "to_index": j}
    return _commit_structural_edit(
        session, node_id=nid, action=f"move_node_{direction}", payload=payload,
        new_tree=_merge_and_reindex(session, tree, {parent.node_id: replace(
            parent, split=new_cfg, child_ids=new_children, surrogates=new_surrs)}),
    )


def list_node_candidates(session: Session, node_id: int) -> dict[str, Any]:
    tree = _require_editable_session(session, "list_node_candidates", require_cache=True)
    nid = _validate_node_id(tree, node_id, "list_node_candidates")
    node = tree.nodes[nid]
    X, params, spec_d, engine, builder, ctx, idx, y_node, w_node = _node_ctx(session, tree, nid)
    X_node = X.iloc[idx]
    cur_pred = None if node.is_leaf or node.split is None else node.split.predictor
    rows: list[tuple[int, dict[str, Any], tuple[float, ...] | None]] = []
    for si, (pred, ptype) in enumerate(spec_d.items()):
        obs = _observed(X_node[pred], ptype)
        ndist = obs["n_distinct"] if obs["kind"] == "range" else len(obs["categories"])
        cfg = None if ndist < 2 else _eval_pred(engine, tree.method, X_node, y_node, pred, ptype, builder, ctx, w_node)
        elig, skip = False, None
        if ndist < 2:
            skip = "constant_at_node"
        elif cfg is None:
            skip = "no_valid_split"
        elif _passes_floors(route_rows(X, idx, cfg), ctx.weights, params):
            elig = True
        else:
            skip = "rama_insuficiente"
        entry = {
            "rank": None, "predictor": pred, "predictor_type": ptype.name, "eligible": elig,
            "skip_reason": skip, "is_current": pred == cur_pred,
            "statistic_name": None if cfg is None else cfg.statistic_name,
            "statistic": None if cfg is None else _sf(cfg.statistic),
            "df": [] if cfg is None else [int(d) for d in cfg.df],
            "p_value": None if cfg is None else _sf(cfg.p_value),
            "p_value_adjusted": None if cfg is None else _sf(cfg.p_value_adjusted),
            "impurity_gain": None if cfg is None else _sf(cfg.impurity_gain),
            "n_branches": None if cfg is None else len(cfg.child_ns),
            "child_ns": [] if cfg is None else [int(c) for c in cfg.child_ns],
            "split_preview": "" if cfg is None else _preview_str(cfg), "observed": obs,
        }
        sk: tuple[float, ...] | None = None
        if elig and cfg is not None:
            sk = ((-float(cfg.impurity_gain or 0.0), float(si)) if tree.method == "CRT" else (
                (float(cfg.p_value or 1.0), -float(cfg.statistic), float(si)) if tree.method == "QUEST" else
                (float(cfg.p_value_adjusted or 1.0), float(cfg.p_value or 1.0), -float(cfg.statistic), float(si))))
        rows.append((si, entry, sk))
    ranked = sorted((r for r in rows if r[2] is not None), key=lambda r: r[2])  # type: ignore[arg-type,return-value]
    for ri, (_, entry, _) in enumerate(ranked, start=1):
        entry["rank"] = ri
    supports_s, surrs = _node_surrogates(engine, node, X_node, y_node, spec_d, builder, ctx, w_node)
    rkey = "impurity_gain" if tree.method == "CRT" else ("p_value" if tree.method == "QUEST" else "p_value_adjusted")
    return {
        "node_id": nid, "params_fingerprint": tree.params_fingerprint, "engine": tree.method,
        "ranking_key": rkey, "adjustment_family": "single_predictor" if tree.method == "QUEST" else "spec",
        "node": {"n": int(node.n), "depth": int(node.depth), "is_leaf": bool(node.is_leaf), "current_predictor": cur_pred},
        "predictors": [e for _, e, _ in ranked] + [e for _, e, k in rows if k is None],
        "supports_surrogates": supports_s,
        "surrogates": [
            {"index": i, "rank": i + 1, "predictor": s.split.predictor, "agreement": _sf(s.agreement),
             "majority_agreement": _sf(s.majority_agreement),
             "lambda_w": _sf(_lambda_w(s.agreement, s.majority_agreement)),
             "n_used": int(s.n_used), "invert": bool(s.invert), "split_preview": _preview_str(s.split)}
            for i, s in enumerate(surrs)
        ],
    }


def _apply_forced(session, tree, nid, cfg, builder, ctx, spec_d, idx, op) -> tuple[TreeModel, int]:
    node, tmd = tree.nodes[nid], session._last_train_params["max_depth"]
    dlim = None if tmd is None else max(int(tmd), node.depth + 1)
    grown = builder.grow_from(ctx, session._X_train, spec_d,
                              seeds=(GrowSeed(nid, node.parent_id, node.depth, idx, forced_split=cfg),),
                              depth_limit=dlim, first_node_id=len(tree.nodes))
    if grown[0].is_leaf:
        raise ValueError(f"[session] {op} rejected split at node {nid} ({grown[0].leaf_reason})")
    return _merge_and_reindex(session, tree, {nd.node_id: nd for nd in grown}), len(grown) - 1


def select_predictor(session: Session, node_id: int, predictor: str, *, category: str, reason: str) -> SessionState:
    tree = _require_editable_session(session, "select_predictor", require_cache=True)
    nid = _validate_node_id(tree, node_id, "select_predictor")
    cat, rsn = _validate_audit_args(session, category, reason, "select_predictor")
    X, params, spec_d, engine, builder, ctx, idx, y_node, w_node = _node_ctx(session, tree, nid)
    if predictor not in spec_d:
        raise ValueError(f"[session] select_predictor: unknown predictor {predictor!r}")
    node = tree.nodes[nid]
    cfg = _eval_pred(engine, tree.method, X.iloc[idx], y_node, predictor, spec_d[predictor], builder, ctx, w_node)
    if cfg is None or not _passes_floors(route_rows(X, idx, cfg), ctx.weights, params):
        raise ValueError(f"[session] select_predictor: predictor {predictor!r} is not eligible at node {nid}")
    if not node.is_leaf and node.split == cfg:
        raise ValueError("[session] select_predictor produced no structural change")
    n_rem = _count_subtree(tree, nid) - 1
    new_tree, n_add = _apply_forced(session, tree, nid, cfg, builder, ctx, spec_d, idx, "select_predictor")
    payload = {"category": cat, "reason": rsn, "predictor": predictor,
               "previous_predictor": None if node.is_leaf or node.split is None else node.split.predictor,
               "n_nodes_removed": n_rem, "n_nodes_added": n_add}
    return _commit_structural_edit(session, node_id=nid, action="select_predictor", payload=payload, new_tree=new_tree)


def select_surrogate(session: Session, node_id: int, surrogate_index: int, *, category: str, reason: str) -> SessionState:
    tree = _require_editable_session(session, "select_surrogate", require_cache=True)
    nid = _validate_node_id(tree, node_id, "select_surrogate")
    cat, rsn = _validate_audit_args(session, category, reason, "select_surrogate")
    if not _is_int(surrogate_index):
        raise ValueError("[session] select_surrogate: surrogate_index must be an integer")
    si, node = int(surrogate_index), tree.nodes[nid]
    if node.is_leaf or node.split is None:
        raise ValueError(f"[session] select_surrogate: node {nid} is a leaf")
    X, params, spec_d, engine, builder, ctx, idx, y_node, w_node = _node_ctx(session, tree, nid)
    _, surrs = _node_surrogates(engine, node, X.iloc[idx], y_node, spec_d, builder, ctx, w_node)
    if not surrs:
        raise ValueError(f"[session] node {nid} has no surrogate splits")
    if not (0 <= si < len(surrs)):
        raise ValueError(f"[session] select_surrogate: index {si} out of range (0..{len(surrs) - 1})")
    surr = surrs[si]
    parts = route_rows(X, idx, surr.split)
    if not _passes_floors(parts, ctx.weights, params):
        raise ValueError("[session] select_surrogate: surrogate violates minimum child size/weight")
    cfg = replace(surr.split, parent_n=int(len(idx)), child_ns=tuple(int(len(p)) for p in parts))
    new_tree, _ = _apply_forced(session, tree, nid, cfg, builder, ctx, spec_d, idx, "select_surrogate")
    payload = {"category": cat, "reason": rsn, "surrogate_index": si, "predictor": cfg.predictor,
               "agreement": float(surr.agreement), "lambda_w": _lambda_w(surr.agreement, surr.majority_agreement),
               "invert": bool(surr.invert)}
    return _commit_structural_edit(session, node_id=nid, action="select_surrogate", payload=payload, new_tree=new_tree)


def preview_split(session: Session, node_id: int, predictor: str, split_spec: Mapping[str, object]) -> dict[str, Any]:
    tree = _require_editable_session(session, "preview_split", require_cache=True)
    nid = _validate_node_id(tree, node_id, "preview_split")
    spec_d = dict(session._state.spec or ())
    if predictor not in spec_d:
        raise ValueError(f"[session] preview_split: unknown predictor {predictor!r}")
    X, params = session._X_train, session._last_train_params
    w = np.ones(len(X), dtype=float) if session._w_train is None else session._w_train  # type: ignore[arg-type]
    _, _, _, _, cns, cws, viol = _validate_and_route(
        tree, X, w, params, predictor, spec_d[predictor], split_spec, _route_to_node(tree, X, nid))
    return {"valid": not viol, "violations": viol, "child_ns": cns, "child_weights": [_sf(v) for v in cws]}


def define_split(session: Session, node_id: int, predictor: str, split_spec: Mapping[str, object],
                 *, category: str, reason: str) -> SessionState:
    tree = _require_editable_session(session, "define_split", require_cache=True)
    nid = _validate_node_id(tree, node_id, "define_split")
    cat, rsn = _validate_audit_args(session, category, reason, "define_split")
    spec_d = dict(session._state.spec or ())
    if predictor not in spec_d:
        raise ValueError(f"[session] define_split: unknown predictor {predictor!r}")
    if not hasattr(session._last_train_engine, "score_split"):
        raise ValueError(f"[session] engine {tree.method!r} cannot score manual splits")
    X, params, _, engine, builder, ctx, idx, y_node, w_node = _node_ctx(session, tree, nid)
    canonical, threshold, branches, bin_edges, _, _, viol = _validate_and_route(
        tree, X, ctx.weights, params, predictor, spec_d[predictor], split_spec, idx)
    if viol:
        raise ValueError(f"[session] define_split invalid: {viol[0]}")
    cfg = engine.score_split(
        X[predictor].iloc[idx], y_node, predictor=predictor, predictor_type=spec_d[predictor],
        target_type=builder._target_type, threshold=threshold, branches=branches,
        bin_edges=bin_edges, weights=w_node, **_growth_context(builder, ctx))
    new_tree, _ = _apply_forced(session, tree, nid, cfg, builder, ctx, spec_d, idx, "define_split")
    payload = {"category": cat, "reason": rsn, "predictor": predictor, "split_spec": canonical}
    return _commit_structural_edit(session, node_id=nid, action="define_split", payload=payload, new_tree=new_tree)


def grow_node(session: Session, action: str, node_id: int | None = None,
              max_additional_depth: int | None = None, *, category: str, reason: str) -> SessionState:
    if action == "grow_one_level":
        if max_additional_depth is not None:
            raise ValueError("[session] grow_one_level does not accept max_additional_depth")
        return grow_one_level(session, node_id=node_id, category=category, reason=reason)
    if action == "grow_branch":
        if node_id is None:
            raise ValueError("[session] grow_branch requires node_id")
        return grow_branch(session, node_id, max_additional_depth=max_additional_depth, category=category, reason=reason)
    if action == "remove_branch":
        if node_id is None or max_additional_depth is not None:
            raise ValueError("[session] remove_branch requires node_id and forbids max_additional_depth")
        return remove_branch(session, node_id, category=category, reason=reason)
    if action == "remove_one_level":
        if node_id is not None or max_additional_depth is not None:
            raise ValueError("[session] remove_one_level forbids node_id and max_additional_depth")
        return remove_one_level(session, category=category, reason=reason)
    raise ValueError(f"[session] invalid grow_node action: {action!r}")


def edit_node_split(session: Session, action: str, node_id: int, predictor: str | None = None,
                    surrogate_index: int | None = None, split_spec: Mapping[str, object] | None = None,
                    *, category: str, reason: str) -> SessionState:
    if action == "select_predictor":
        if predictor is None or surrogate_index is not None or split_spec is not None:
            raise ValueError("[session] select_predictor requires only predictor")
        return select_predictor(session, node_id, predictor, category=category, reason=reason)
    if action == "select_surrogate":
        if surrogate_index is None or predictor is not None or split_spec is not None:
            raise ValueError("[session] select_surrogate requires only surrogate_index")
        return select_surrogate(session, node_id, surrogate_index, category=category, reason=reason)
    if action == "define_split":
        if predictor is None or split_spec is None or surrogate_index is not None:
            raise ValueError("[session] define_split requires predictor and split_spec only")
        return define_split(session, node_id, predictor, split_spec, category=category, reason=reason)
    raise ValueError(f"[session] invalid edit_node_split action: {action!r}")
