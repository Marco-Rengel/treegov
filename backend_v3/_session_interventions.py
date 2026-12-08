"""Cost-complexity pruning and manual node interventions for Session.

Internal delegate module for ``backend_v3.session_state.Session`` (BR-06 / DEC-39).
Implements validate-then-commit atomicity for ``prune`` and ``intervene_node``.
"""

from __future__ import annotations

import datetime
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from typing import TYPE_CHECKING, Any

from .log_config import get_logger
from .pruning import Pruner
from .tree_builder import TreeModel, classify_governance_mode

if TYPE_CHECKING:
    from .session_state import Session, SessionState


def prune(session: Session, alpha: float) -> SessionState:
    """Apply cost-complexity pruning from the original trained tree."""
    from .session_state import FlowState

    session._require(FlowState.TRAINED, "prune")
    st = session._state
    if st.tree is None:
        raise RuntimeError("[session] prune called without trained tree")
    pruned = Pruner(logger=get_logger("pruning")).prune(st.tree, alpha)
    evento = (
        f"prune:alpha={alpha:.6g}|nodos={len(st.tree.nodes)}"
        f"->{len(pruned.nodes)}"
    )
    session._cv_report = None
    return session._commit(
        st.state,
        evento=evento,
        pruned_tree=pruned,
        prune_alpha=float(alpha),
        oos_metrics=None,
        oot_report=None,
    )


def get_prune_sequence(session: Session) -> list[dict[str, Any]]:
    """Return the cost-complexity pruning sequence as a list of plain dicts."""
    from .session_state import FlowState

    session._require(FlowState.TRAINED, "get_prune_sequence")
    st = session._state
    if st.tree is None:
        raise RuntimeError(
            "[session] get_prune_sequence called without trained tree"
        )
    sequence = Pruner(logger=get_logger("pruning")).sequence(st.tree)
    return [asdict(step) for step in sequence]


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
    )


def _validate_strict_audit(
    session: Session,
    payload: Mapping[str, object] | None,
    *,
    strict_audit: bool,
) -> None:
    """Enforce BANKING strict audit justification (>= 10 chars) when enabled."""
    if not isinstance(strict_audit, bool):
        raise ValueError(
            f"[session] strict_audit must be a boolean (received: {strict_audit!r})"
        )
    if not strict_audit:
        return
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
    reason_raw: object = None
    if isinstance(payload, Mapping):
        reason_raw = payload.get("reason")
        if reason_raw is None:
            reason_raw = payload.get("justification")
    if not isinstance(reason_raw, str) or len(reason_raw.strip()) < 10:
        raise ValueError(
            "[session] BANKING strict audit requires a justification/reason "
            "of at least 10 non-whitespace characters in payload"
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
    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    params_str = str(payload) if payload else ""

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

        new_fp = (
            f"{tree.params_fingerprint}"
            f"-i{len(session._state.manual_overrides) + 1}"
        )
        final_tree = session._reindex_tree(tree, updated_nodes, new_fp)

        override = (
            timestamp,
            node_id,
            action,
            params_str,
            tree.params_fingerprint,
            new_fp,
        )
        new_overrides = session._state.manual_overrides + (override,)
        evento = f"intervene:{action}|node={node_id}|fp={new_fp}"

        session._override_tree_history.append(tree)
        session._cv_report = None
        return session._commit(
            session._state.state,
            evento=evento,
            tree=final_tree,
            pruned_tree=None,
            prune_alpha=None,
            oos_metrics=None,
            oot_report=None,
            manual_overrides=new_overrides,
        )

    if action == "revert_override":
        if not session._override_tree_history:
            raise ValueError("[session] no manual override available to revert")

        prev_tree = session._override_tree_history[-1]
        new_fp = (
            f"{tree.params_fingerprint}"
            f"-i{len(session._state.manual_overrides) + 1}"
        )
        final_tree = replace(prev_tree, params_fingerprint=new_fp)

        override = (
            timestamp,
            node_id,
            action,
            params_str,
            tree.params_fingerprint,
            new_fp,
        )
        new_overrides = session._state.manual_overrides + (override,)
        evento = f"intervene:{action}|node={node_id}|fp={new_fp}"

        session._override_tree_history.pop()
        session._cv_report = None
        return session._commit(
            session._state.state,
            evento=evento,
            tree=final_tree,
            pruned_tree=None,
            prune_alpha=None,
            oos_metrics=None,
            oot_report=None,
            manual_overrides=new_overrides,
        )

    raise NotImplementedError(f"Action {action} is not implemented yet")
