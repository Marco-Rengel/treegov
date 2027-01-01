"""Cost-complexity pruning and manual node interventions for Session.

Internal delegate module for ``treegov.core.session_state.Session`` (BR-06 / DEC-39).
Implements validate-then-commit atomicity for ``prune`` and ``intervene_node``.
"""

from __future__ import annotations

import copy
import datetime
import math
import re
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from numbers import Integral
from typing import TYPE_CHECKING, Any

import numpy as np

from ._session_data import _is_non_01_binary
from .engine_registry import get_engine_descriptor
from .imputation import TrainOnlyImputer
from .log_config import get_logger
from .pruning import (
    AutoPruneResult,
    PruneRiskStep,
    Pruner,
    validate_se_multiplier,
)
from .tree_builder import (
    TreeBuilder,
    TreeModel,
    TreeNode,
    _is_uniform_cost_matrix,
    classify_governance_mode,
    route_rows,
)

if TYPE_CHECKING:
    from .session_state import Session, SessionState


def _post_invalidation_state(session: Session) -> Any:
    """Return target FlowState when oot_report is invalidated (T26-01).

    Never leave a session in OOT_EVALUATED with oot_report=None: transition to
    OOT_LOADED if OOT caches remain present, or TRAINED otherwise.
    """
    from .session_state import FlowState

    st = session._state
    if st.state is FlowState.OOT_EVALUATED:
        if session._X_oot is not None and session._y_oot is not None:
            return FlowState.OOT_LOADED
        return FlowState.TRAINED
    return st.state


def _require_trained_like(session: Session, action: str) -> None:
    """Require session to be in TRAINED, OOT_LOADED, or OOT_EVALUATED (T26-03)."""
    from .session_state import FlowState

    st = session._state
    if st.state not in (
        FlowState.TRAINED,
        FlowState.OOT_LOADED,
        FlowState.OOT_EVALUATED,
    ):
        raise ValueError(
            f"[session] illegal transition '{action}' in state "
            f"{st.state.name} (requires TRAINED)"
        )


def prune(session: Session, alpha: float) -> SessionState:
    """Apply cost-complexity pruning from the original trained tree."""
    _require_trained_like(session, "prune")
    st = session._state
    if st.tree is None:
        raise RuntimeError("[session] prune called without trained tree")
    pruned = Pruner(logger=get_logger("pruning")).prune(st.tree, alpha)
    evento = (
        f"prune:alpha={alpha:.6g}|nodes={len(st.tree.nodes)}"
        f"->{len(pruned.nodes)}"
    )
    session._cv_report = None
    session._auto_prune_report = None
    return session._commit(
        _post_invalidation_state(session),
        evento=evento,
        pruned_tree=pruned,
        prune_alpha=float(alpha),
        oos_metrics=None,
        oot_report=None,
    )


def unprune(session: Session) -> SessionState:
    """Restore the original unpruned trained tree unconditionally (DEC-72)."""
    _require_trained_like(session, "unprune")
    st = session._state
    if st.tree is None:
        raise RuntimeError("[session] unprune called without trained tree")
    if st.pruned_tree is None:
        return st
    evento = f"unprune:nodes={len(st.tree.nodes)}"
    session._cv_report = None
    session._auto_prune_report = None
    return session._commit(
        _post_invalidation_state(session),
        evento=evento,
        pruned_tree=None,
        prune_alpha=None,
        oos_metrics=None,
        oot_report=None,
    )


def _auto_prune_result_to_dict(result: AutoPruneResult) -> dict[str, Any]:
    """Convert an AutoPruneResult into a strictly JSON-safe plain dict."""
    return {
        "selected_alpha": float(result.selected_alpha),
        "selected_n_leaves": int(result.selected_n_leaves),
        "selected_risk": float(result.selected_risk),
        "min_risk_alpha": float(result.min_risk_alpha),
        "min_risk": float(result.min_risk),
        "min_risk_se": float(result.min_risk_se),
        "se_multiplier": float(result.se_multiplier),
        "threshold_risk": float(result.threshold_risk),
        "eval_basis": str(result.eval_basis),
        "steps": [
            {
                "alpha": float(s.alpha),
                "n_leaves": int(s.n_leaves),
                "r_subtree": float(s.r_subtree),
                "val_risk": float(s.val_risk),
                "val_se": float(s.val_se),
                "within_se_rule": bool(s.within_se_rule),
            }
            for s in result.steps
        ],
    }


def _compute_auto_prune_result(
    session: Session,
    tree: TreeModel,
    *,
    se_multiplier: float,
    train_params: Mapping[str, object] | None,
    cv_engine: Any,
) -> AutoPruneResult:
    """Compute automated m-SE pruning result on Holdout or leak-free K-Fold CV."""
    mult = validate_se_multiplier(se_multiplier)
    st = session._state

    try:
        desc = get_engine_descriptor(tree.method)
        supports_pruning = bool(desc.supports_pruning)
    except KeyError:
        supports_pruning = False
    if not supports_pruning:
        raise ValueError(
            f"[session] auto_prune is not supported for engine {tree.method!r} "
            "(requires supports_pruning=True, e.g., CRT or QUEST)"
        )

    if st.validation_scheme == "none":
        raise ValueError(
            "[session] auto_prune is disabled for validation_scheme='none' "
            "(requires 'holdout' or 'cv' to estimate OOS risk and SE)"
        )

    pruner = Pruner(logger=get_logger("pruning"))
    active_cm = (
        st.cost_matrix
        if (st.cost_matrix and not _is_uniform_cost_matrix(st.cost_matrix))
        else None
    )

    if st.validation_scheme == "holdout":
        if session._X_test is None or session._y_test is None:
            raise RuntimeError(
                "[session] auto_prune requires cached holdout test data"
            )
        y_val_internal = session._translate_y_to_internal(session._y_test)
        return pruner.evaluate_holdout_sequence(
            tree,
            session._X_test,
            y_val_internal,
            weights=session._w_test,
            cost_matrix=active_cm,
            se_multiplier=mult,
        )

    if st.validation_scheme != "cv":
        raise ValueError(
            f"[session] unsupported validation_scheme for auto_prune: "
            f"{st.validation_scheme!r}"
        )

    if session._df is None or st.target is None or st.spec is None:
        raise RuntimeError(
            "[session] CV auto_prune called without dataset, target, or spec"
        )
    if not st.cv_folds:
        raise RuntimeError("[session] CV auto_prune called without cv_folds")
    if cv_engine is None or train_params is None:
        raise RuntimeError(
            "[session] CV auto_prune called without cached training configuration"
        )

    base_seq = pruner.sequence(tree)
    n_leaves_max = sum(1 for nd in tree.nodes if nd.is_leaf)
    r_max = math.fsum(
        pruner._errores_nodo_modelo(tree, nd) for nd in tree.nodes if nd.is_leaf
    )

    candidates: list[tuple[float, int, float, TreeModel]] = [
        (0.0, int(n_leaves_max), float(r_max), tree)
    ]
    for step in base_seq:
        candidates.append(
            (
                float(step.alpha),
                int(step.n_leaves),
                float(step.r_subtree),
                pruner.prune(tree, step.alpha),
            )
        )

    n_cand = len(candidates)
    betas: list[float] = [0.0] * n_cand
    if n_cand >= 2:
        alphas_seq = [c[0] for c in candidates]
        for idx_m in range(1, n_cand - 1):
            a_curr = max(alphas_seq[idx_m], 0.0)
            a_next = max(alphas_seq[idx_m + 1], 0.0)
            betas[idx_m] = math.sqrt(a_curr * a_next)
        betas[n_cand - 1] = math.inf

    root_full = tree.nodes[tree.root_id]
    w_full_root = (
        math.fsum(root_full.w_events) if root_full.w_events else float(root_full.n)
    )

    spec_d = dict(st.spec)
    X_all = session._df[[c for c in session._df.columns if c != st.target]]
    w_full = (
        None
        if session._w_col is None
        else session._df[session._w_col].to_numpy(dtype=float)
    )

    pooled_losses: list[list[np.ndarray]] = [[] for _ in range(n_cand)]
    pooled_weights: list[list[np.ndarray]] = [[] for _ in range(n_cand)]

    for train_idx, val_idx in st.cv_folds:
        idx_tr = np.asarray(train_idx, dtype=int)
        idx_val = np.asarray(val_idx, dtype=int)
        X_tr = X_all.iloc[idx_tr].reset_index(drop=True)
        X_val = X_all.iloc[idx_val].reset_index(drop=True)
        y_tr = session._coerce_target_series(
            session._df[st.target].iloc[idx_tr]
        ).reset_index(drop=True)
        y_val = session._coerce_target_series(
            session._df[st.target].iloc[idx_val]
        ).to_numpy()

        imp = TrainOnlyImputer(logger=get_logger("imputation"))
        imp.fit(X_tr, spec_d)
        X_tr_imp = imp.transform(X_tr)
        X_val_imp = imp.transform(X_val)

        w_tr = None if w_full is None else w_full[idx_tr]
        w_val = None if w_full is None else w_full[idx_val]

        builder = TreeBuilder(
            copy.deepcopy(cv_engine),
            target_type=train_params["target_type"],  # type: ignore[arg-type]
            target_class=st.target_class,  # type: ignore[arg-type]
            class_labels=tree.class_labels,
            max_depth=train_params["max_depth"],  # type: ignore[arg-type]
            min_parent_size=train_params.get("min_parent_size"),  # type: ignore[arg-type]
            min_child_size=int(train_params["min_child_size"]),  # type: ignore[arg-type]
            min_child_weight=train_params["min_child_weight"],  # type: ignore[arg-type]
            pd_floor=train_params["pd_floor"],  # type: ignore[arg-type]
            apply_jeffreys=bool(train_params["apply_jeffreys"]),
            weights=w_tr,
            weight_col=session._w_col,
            population_col=st.population_col,
            population_ok_values=st.population_ok_values,
            seed=st.seed,
            logger=get_logger("builder"),
            validation_scheme="cv",
            cv_k=st.cv_k,
            stratify_by=st.stratify_by,
            cost_matrix=st.cost_matrix or None,
            priors_mode=st.priors_mode,
            priors_vector=st.priors_vector,
            adjust_priors_by_costs=st.adjust_priors_by_costs,
            binary_target_encoded=_is_non_01_binary(st),
        )
        fold_tree = builder.build(X_tr_imp, y_tr, spec_d)
        root_fold = fold_tree.nodes[fold_tree.root_id]
        w_fold_root = (
            math.fsum(root_fold.w_events)
            if root_fold.w_events
            else float(root_fold.n)
        )
        scale = w_fold_root / w_full_root if w_full_root > 0.0 else 1.0
        y_val_internal = session._translate_y_to_internal(y_val)

        for idx_m in range(n_cand):
            if idx_m == 0:
                fold_sub = fold_tree
            elif math.isinf(betas[idx_m]):
                # Breiman et al. (1984) section 3.4.2: the final candidate
                # (beta_max = +inf) evaluates directly on the collapsed root
                # node of each fold tree.
                fold_sub = (
                    fold_tree
                    if len(fold_tree.nodes) == 1
                    else pruner._rebuild(fold_tree, {fold_tree.root_id: []}, math.inf)
                )
            else:
                fold_sub = pruner.prune(fold_tree, max(betas[idx_m] * scale, 0.0))
            losses_m, w_r_m = pruner.compute_validation_losses(
                fold_sub,
                X_val_imp,
                y_val_internal,
                weights=w_val,
                cost_matrix=active_cm,
            )
            pooled_losses[idx_m].append(losses_m)
            pooled_weights[idx_m].append(w_r_m)

    raw_steps: list[PruneRiskStep] = []
    for idx_m, (alpha_m, n_leaves_m, r_sub_m, _) in enumerate(candidates):
        all_l = np.concatenate(pooled_losses[idx_m])
        all_w = np.concatenate(pooled_weights[idx_m])
        val_risk, val_se = pruner.risk_and_se_from_losses(all_l, all_w)
        raw_steps.append(
            PruneRiskStep(
                alpha=alpha_m,
                n_leaves=n_leaves_m,
                r_subtree=r_sub_m,
                val_risk=val_risk,
                val_se=val_se,
                within_se_rule=False,
            )
        )

    selected_raw, min_raw, threshold_risk = pruner.select_by_se_rule(
        raw_steps, se_multiplier=mult
    )
    annotated_steps = tuple(
        replace(
            step_item,
            within_se_rule=(float(step_item.val_risk) <= threshold_risk + 1e-12),
        )
        for step_item in raw_steps
    )
    selected_idx = raw_steps.index(selected_raw)
    selected_model = candidates[selected_idx][3]
    return AutoPruneResult(
        selected_alpha=float(selected_raw.alpha),
        selected_n_leaves=int(selected_raw.n_leaves),
        selected_risk=float(selected_raw.val_risk),
        min_risk_alpha=float(min_raw.alpha),
        min_risk=float(min_raw.val_risk),
        min_risk_se=float(min_raw.val_se),
        se_multiplier=float(mult),
        threshold_risk=float(threshold_risk),
        eval_basis="cv_kfold",
        pruned_model=selected_model,
        steps=annotated_steps,
    )


def auto_prune(
    session: Session, *, se_multiplier: float = 1.0
) -> dict[str, Any]:
    """Select and commit optimal pruned subtree via Breiman m-SE rule (DEC-69)."""
    _require_trained_like(session, "auto_prune")
    st = session._state
    if st.tree is None:
        raise RuntimeError("[session] auto_prune called without trained tree")

    result = _compute_auto_prune_result(
        session,
        st.tree,
        se_multiplier=se_multiplier,
        train_params=session._last_train_params,
        cv_engine=session._cv_engine,
    )
    report = _auto_prune_result_to_dict(result)
    leaves_before = sum(1 for nd in st.tree.nodes if nd.is_leaf)
    leaves_after = int(result.selected_n_leaves)
    evento = (
        f"auto_prune:se={result.se_multiplier:.4g}"
        f"|alpha={result.selected_alpha:.6g}"
        f"|leaves={leaves_before}->{leaves_after}"
        f"|basis={result.eval_basis}"
    )
    session._cv_report = None
    session._auto_prune_report = report
    session._commit(
        _post_invalidation_state(session),
        evento=evento,
        pruned_tree=result.pruned_model,
        prune_alpha=float(result.selected_alpha),
        oos_metrics=None,
        oot_report=None,
    )
    return copy.deepcopy(report)


def get_prune_sequence(session: Session) -> list[dict[str, Any]]:
    """Return the cost-complexity pruning sequence as a list of plain dicts."""
    _require_trained_like(session, "get_prune_sequence")
    st = session._state
    if st.tree is None:
        raise RuntimeError(
            "[session] get_prune_sequence called without trained tree"
        )
    sequence = Pruner(logger=get_logger("pruning")).sequence(st.tree)
    return [asdict(step) for step in sequence]


def get_unpruned_tree_stats(session: Session) -> dict[str, Any] | None:
    """Return base unpruned tree T_0 stats (alpha=0.0, n_leaves, r_subtree)."""
    st = session._state
    if st.tree is None:
        return None
    pruner = Pruner(logger=get_logger("pruning"))
    n_leaves = sum(1 for nd in st.tree.nodes if nd.is_leaf)
    r_sub = math.fsum(
        pruner._errores_nodo_modelo(st.tree, nd)
        for nd in st.tree.nodes
        if nd.is_leaf
    )
    r_clean = 0.0 if r_sub <= 0.0 else float(r_sub)
    return {
        "alpha": 0.0,
        "n_leaves": int(n_leaves),
        "r_subtree": r_clean,
        "n_nodes": int(len(st.tree.nodes)),
        "is_base": True,
    }


def _reindex_tree(
    session: Session, model: TreeModel, nodes: Sequence, new_fp: str
) -> TreeModel:
    """Rebuild a TreeModel with contiguous BFS node IDs 0..N-1."""
    del session
    id_map: dict[int, int] = {}
    order: list[int] = []
    queue = deque([model.root_id])
    while queue:
        nid = queue.popleft()
        if nid in id_map:
            continue
        id_map[nid] = len(order)
        order.append(nid)
        for cid in nodes[nid].child_ids:
            queue.append(cid)
    rebuilt = []
    for nid in order:
        nd = nodes[nid]
        new_parent = None if nd.parent_id is None else id_map[nd.parent_id]
        rebuilt.append(
            replace(
                nd,
                node_id=id_map[nid],
                parent_id=new_parent,
                child_ids=tuple(id_map[c] for c in nd.child_ids),
            )
        )
    return TreeModel(
        root_id=0,
        nodes=tuple(rebuilt),
        method=model.method,
        params_fingerprint=new_fp,
        class_labels=model.class_labels,
        target_class=model.target_class,
        target_class_index=model.target_class_index,
        cost_matrix=model.cost_matrix,
        priors_mode=model.priors_mode,
        priors_vector=model.priors_vector,
        adjust_priors_by_costs=model.adjust_priors_by_costs,
    )


def _validate_strict_audit(
    session: Session,
    payload: Mapping[str, object] | None,
    *,
    strict_audit: bool,
) -> None:
    """Enforce mandatory non-bypassable BANKING audit validation (T15-01 / T15-03)."""
    if not isinstance(strict_audit, bool):
        raise ValueError(
            f"[session] strict_audit must be a boolean (received: {strict_audit!r})"
        )
    params = session._last_train_params
    mode = (
        "CUSTOM"
        if params is None
        else classify_governance_mode(
            bool(params["apply_jeffreys"]), params["pd_floor"]
        )
    )
    if mode != "BANKING":
        return
    cat_raw: object = None
    reason_raw: object = None
    if isinstance(payload, Mapping):
        cat_raw = payload.get("category")
        reason_raw = payload.get("reason")
        if reason_raw is None:
            reason_raw = payload.get("justification")
    if not isinstance(cat_raw, str) or not (1 <= len(cat_raw.strip()) <= 64):
        raise ValueError(
            "[session] BANKING strict audit requires a non-empty category "
            "(1..64 trimmed characters) in payload"
        )
    non_ws_count = (
        sum(1 for ch in reason_raw if not ch.isspace())
        if isinstance(reason_raw, str)
        else 0
    )
    if not isinstance(reason_raw, str) or non_ws_count < 10:
        raise ValueError(
            "[session] BANKING strict audit requires a justification/reason "
            "of at least 10 non-whitespace characters in payload"
        )


@dataclass(frozen=True)
class _InterventionSnapshot:
    """Immutable active-tree snapshot stored on the undo/redo history stacks."""

    tree: TreeModel
    node_id: int


_OVERRIDE_SUFFIX_RE = re.compile(r"(?:-i\d+)+$")


def _base_override_fingerprint(fp: str) -> str:
    """Strip any trailing ``-iN`` override chain while preserving ``-p`` if present."""
    return _OVERRIDE_SUFFIX_RE.sub("", fp)


def _next_override_fp(session: Session, current: TreeModel) -> str:
    """Return the canonical override fingerprint ``<base_fp>-iN`` (DEC-78)."""
    base_fp = _base_override_fingerprint(current.params_fingerprint)
    return f"{base_fp}-i{len(session._state.manual_overrides) + 1}"


def _is_int(val: object) -> bool:
    """Return True for non-boolean Python or NumPy integers."""
    return not isinstance(val, (bool, np.bool_)) and isinstance(val, (Integral, np.integer))


def _require_editable_session(
    session: Session, op: str, *, require_cache: bool = False
) -> TreeModel:
    """Enforce transaction preconditions P-1 (trained), P-2 (scope), P-3 (cache)."""
    from .session_state import FlowState

    st, tree = session._state, session.active_tree
    if tree is None or st.state not in (
        FlowState.TRAINED, FlowState.OOT_LOADED, FlowState.OOT_EVALUATED
    ):
        raise ValueError(f"[session] {op} requires a trained model")
    if st.model_scope != "MULTIVARIATE":
        raise ValueError(f"[session] {op} is only supported for MULTIVARIATE trees")
    if require_cache and (
        session._last_train_engine is None or session._last_train_params is None
        or session._X_train is None or session._y_train is None
    ):
        raise ValueError(
            f"[session] {op} requires the live training cache; retrain the model"
        )
    return tree


def _validate_node_id(tree: TreeModel, node_id: object, op: str) -> int:
    """Validate non-bool integer node_id within ``0 <= node_id < len(tree.nodes)``."""
    if not _is_int(node_id):
        raise ValueError(f"[session] {op}: node_id must be an integer (got {node_id!r})")
    nid = int(node_id)  # type: ignore[arg-type]
    if not (0 <= nid < len(tree.nodes)):
        raise ValueError(f"[session] {op}: node {nid} does not exist")
    return nid


def _validate_audit_args(
    session: Session, category: object, reason: object, op: str
) -> tuple[str, str]:
    """Validate P-4 category/reason bounds and enforce strict BANKING audit."""
    if not isinstance(category, str) or not (1 <= len(category.strip()) <= 64):
        raise ValueError(f"[session] {op}: category must be a non-empty string (1..64 chars)")
    if not isinstance(reason, str) or len(reason) > 1000:
        raise ValueError(f"[session] {op}: reason must be a string (<= 1000 chars)")
    cat = category.strip()
    _validate_strict_audit(session, {"category": cat, "reason": reason}, strict_audit=True)
    return cat, reason


def _route_to_node(tree: TreeModel, X: Any, node_id: int) -> np.ndarray:
    """Route full-matrix row indices from the root to ``node_id``."""
    path: list[int] = []
    cur: int | None = node_id
    while cur is not None:
        path.append(cur)
        cur = tree.nodes[cur].parent_id
    path.reverse()
    idx = np.arange(len(X))
    for pid, cid in zip(path, path[1:]):
        parent = tree.nodes[pid]
        if parent.split is None:
            raise ValueError(f"[session] corrupted tree: internal node {pid} lacks split")
        idx = route_rows(X, idx, parent.split)[parent.child_ids.index(cid)]
    return idx


def _count_subtree(tree: TreeModel, node_id: int) -> int:
    """Count total nodes in the subtree rooted at ``node_id``."""
    count, q = 0, deque([node_id])
    while q:
        count += 1
        q.extend(tree.nodes[q.popleft()].child_ids)
    return count


def _merge_and_reindex(
    session: Session, tree: TreeModel, reps: Mapping[int, TreeNode]
) -> TreeModel:
    """Apply node replacements by ID and re-index reachable nodes in BFS order."""
    max_id = max([len(tree.nodes) - 1, *reps.keys()])
    dense: list[Any] = list(tree.nodes) + [None] * (max_id + 1 - len(tree.nodes))
    for nid, nd in reps.items():
        dense[nid] = nd
    return session._reindex_tree(tree, dense, _next_override_fp(session, tree))


def _commit_structural_edit(
    session: Session,
    *,
    node_id: int,
    action: str,
    payload: Mapping[str, object] | None,
    new_tree: TreeModel,
    allow_noop: bool = False,
) -> SessionState:
    """Validate no-op and commit a structural tree edit atomically (I-1..I-3)."""
    current = session.active_tree
    if current is None:
        raise ValueError(f"[session] {action} requires a trained model")
    if (
        not allow_noop
        and replace(new_tree, params_fingerprint=current.params_fingerprint)
        == current
    ):
        raise ValueError(f"[session] {action} produced no structural change")

    new_fp = _next_override_fp(session, current)
    final_tree = (
        new_tree
        if new_tree.params_fingerprint == new_fp
        else replace(new_tree, params_fingerprint=new_fp)
    )
    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    params_str = str(dict(payload)) if payload else ""
    override = (
        timestamp,
        node_id,
        action,
        params_str,
        current.params_fingerprint,
        new_fp,
    )
    new_overrides = session._state.manual_overrides + (override,)
    evento = f"intervene:{action}|node={node_id}|fp={new_fp}"

    session._override_tree_history.append(
        _InterventionSnapshot(tree=current, node_id=node_id)
    )
    session._override_redo_history = []
    session._cv_report = None
    session._auto_prune_report = None
    return session._commit(
        _post_invalidation_state(session),
        evento=evento,
        tree=final_tree,
        pruned_tree=None,
        prune_alpha=None,
        oos_metrics=None,
        oot_report=None,
        manual_overrides=new_overrides,
    )


def undo_last_intervention(
    session: Session,
    *,
    payload: Mapping[str, object] | None = None,
) -> SessionState:
    """Restore the most recent tree snapshot from the undo stack (audited)."""
    current = session.active_tree
    if current is None:
        raise ValueError("[session] undo_last_intervention requires a trained model")
    if not session._override_tree_history:
        raise ValueError("[session] no manual override available to revert")

    snap = session._override_tree_history[-1]
    prev_tree = snap.tree if isinstance(snap, _InterventionSnapshot) else snap
    snap_node_id = snap.node_id if isinstance(snap, _InterventionSnapshot) else 0
    new_fp = _next_override_fp(session, current)
    final_tree = replace(prev_tree, params_fingerprint=new_fp)

    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    params_str = str(dict(payload)) if payload else ""
    override = (
        timestamp,
        snap_node_id,
        "revert_override",
        params_str,
        current.params_fingerprint,
        new_fp,
    )
    new_overrides = session._state.manual_overrides + (override,)
    evento = f"intervene:revert_override|node={snap_node_id}|fp={new_fp}"

    session._override_tree_history.pop()
    session._override_redo_history.append(
        _InterventionSnapshot(tree=current, node_id=snap_node_id)
    )
    session._cv_report = None
    session._auto_prune_report = None
    return session._commit(
        _post_invalidation_state(session),
        evento=evento,
        tree=final_tree,
        pruned_tree=None,
        prune_alpha=None,
        oos_metrics=None,
        oot_report=None,
        manual_overrides=new_overrides,
    )


def redo_last_intervention(
    session: Session,
    *,
    payload: Mapping[str, object] | None = None,
) -> SessionState:
    """Re-apply the most recently undone tree snapshot (audited)."""
    current = session.active_tree
    if current is None:
        raise ValueError("[session] redo_last_intervention requires a trained model")
    if not session._override_redo_history:
        raise ValueError("[session] no manual override available to redo")

    snap = session._override_redo_history[-1]
    new_fp = _next_override_fp(session, current)
    final_tree = replace(snap.tree, params_fingerprint=new_fp)

    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    params_str = str(dict(payload)) if payload else ""
    override = (
        timestamp,
        snap.node_id,
        "redo_override",
        params_str,
        current.params_fingerprint,
        new_fp,
    )
    new_overrides = session._state.manual_overrides + (override,)
    evento = f"intervene:redo_override|node={snap.node_id}|fp={new_fp}"

    session._override_redo_history.pop()
    session._override_tree_history.append(
        _InterventionSnapshot(tree=current, node_id=snap.node_id)
    )
    session._cv_report = None
    session._auto_prune_report = None
    return session._commit(
        _post_invalidation_state(session),
        evento=evento,
        tree=final_tree,
        pruned_tree=None,
        prune_alpha=None,
        oos_metrics=None,
        oot_report=None,
        manual_overrides=new_overrides,
    )


def intervene_node(
    session: Session,
    node_id: int,
    action: str,
    payload: dict | None = None,
    *,
    strict_audit: bool = False,
) -> SessionState:
    """Apply an audited manual intervention to a node of the active tree."""
    tree = session.active_tree
    if tree is None:
        raise ValueError("[session] intervene_node requires a trained model")
    if (
        isinstance(node_id, bool)
        or not isinstance(node_id, int)
        or not (0 <= node_id < len(tree.nodes))
    ):
        raise ValueError(f"[session] node {node_id!r} does not exist")
    if payload is not None and not isinstance(payload, Mapping):
        raise TypeError("[session] payload must be a Mapping or None")

    _validate_strict_audit(session, payload, strict_audit=strict_audit)

    if action == "prune_branch":
        if tree.nodes[node_id].is_leaf:
            raise ValueError("[session] node is already a leaf")

        updated_nodes = list(tree.nodes)
        target_node = updated_nodes[node_id]
        updated_nodes[node_id] = replace(
            target_node,
            is_leaf=True,
            split=None,
            child_ids=(),
            leaf_reason="podado",
            surrogates=(),
        )
        new_fp = _next_override_fp(session, tree)
        final_tree = session._reindex_tree(tree, updated_nodes, new_fp)
        return _commit_structural_edit(
            session,
            node_id=node_id,
            action=action,
            payload=payload,
            new_tree=final_tree,
            allow_noop=True,
        )

    if action == "revert_override":
        return undo_last_intervention(session, payload=payload)

    if action == "redo_override":
        return redo_last_intervention(session, payload=payload)

    raise NotImplementedError(f"Action {action} is not implemented yet")
