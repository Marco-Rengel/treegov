"""Reporting, gains tables, classification matrix, summary, and node cases.

Internal delegate module for ``treegov.core.session_state.Session`` (BR-06 / DEC-39).
All functions are read-only queries returning plain-Python DTOs (no state mutation).
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from .reporting import (
    build_classification_matrix,
    build_classification_matrix_multiclass,
    build_gains_table,
)
from .tree_builder import _is_uniform_cost_matrix, classify_governance_mode
from .types import TargetType
from .validation import predict_leaf_assignment

if TYPE_CHECKING:
    from .session_state import Session


def _routed_partition(session: Session, partition: str) -> tuple[Any, Any, str]:
    """Resolve a partition name to its cached (X, y) and unseen policy."""
    from .session_state import FlowState

    if session.active_tree is None:
        raise ValueError("[session] partition requires a trained model")
    if partition == "train":
        X, y, unseen_policy = session._X_train, session._y_train, "error"
    elif partition == "oos":
        if session._state.validation_scheme == "none":
            raise RuntimeError(
                "[session] partition='oos' is unavailable when "
                "validation_scheme='none'"
            )
        X, y, unseen_policy = session._X_test, session._y_test, "exclude"
    elif partition == "oot":
        if session._state.state not in (
            FlowState.OOT_LOADED,
            FlowState.OOT_EVALUATED,
        ):
            raise RuntimeError(
                f"[session] partition={partition!r} has no cached data"
            )
        X, y, unseen_policy = session._X_oot, session._y_oot, "exclude"
    else:
        raise ValueError(
            f"[session] invalid partition: {partition!r} "
            f"(valid: ['train', 'oos', 'oot'])"
        )
    if X is None or y is None:
        raise RuntimeError(
            f"[session] partition={partition!r} has no cached data"
        )
    return X, y, unseen_policy


def _partition_weights(session: Session, partition: str) -> np.ndarray | None:
    """Return the sample-weight vector for the given partition, or None."""
    if partition == "train":
        return session._w_train
    if partition == "oos":
        return session._w_test
    if partition == "oot":
        return session._w_oot
    return None


def get_gains_table(
    session: Session,
    *,
    partition: str = "oos",
    by: str = "leaf",
    n_buckets: int = 10,
    tie: str = "preserve",
    seed: int | None = None,
    hold_training_order: bool = False,
) -> dict[str, Any] | None:
    """Build a gains table DTO for a routed partition (None if no model trained)."""
    if not isinstance(hold_training_order, bool):
        raise ValueError(
            f"[session] hold_training_order must be a boolean "
            f"(received: {hold_training_order!r})"
        )
    tree = session.active_tree
    if tree is None:
        return None
    X, y, unseen_policy = session._routed_partition(partition)
    leaf_assignment = predict_leaf_assignment(
        tree, X, unseen_policy=unseen_policy
    )
    y_eval = (
        (session._translate_y_to_internal(np.asarray(y)) == 0).astype(int)
        if len(tree.class_labels) == 2
        else session._translate_y_to_internal(y)
    )

    training_label_order: tuple[str, ...] = ()
    fixed_label_order: tuple[str, ...] | None = None
    if by == "leaf":
        training_label_order = tuple(
            f"L{int(nd.node_id)}"
            for nd in sorted(
                (n for n in tree.nodes if n.is_leaf),
                key=lambda n: (float(n.pd_final[0]), int(n.node_id)),
            )
        )
        if hold_training_order and partition != "train":
            fixed_label_order = training_label_order
    elif by == "bucket" and hold_training_order and partition != "train":
        X_tr, y_tr, tr_policy = session._routed_partition("train")
        tr_assign = predict_leaf_assignment(tree, X_tr, unseen_policy=tr_policy)
        y_tr_eval = (
            (session._translate_y_to_internal(np.asarray(y_tr)) == 0).astype(int)
            if len(tree.class_labels) == 2
            else session._translate_y_to_internal(y_tr)
        )
        tr_res = build_gains_table(
            tree,
            tr_assign,
            y_tr_eval,
            by="bucket",
            n_buckets=n_buckets,
            tie=tie,
            seed=seed,
            weights=session._partition_weights("train"),
        )
        training_label_order = tuple(r.label for r in tr_res.rows)
        fixed_label_order = training_label_order

    result = build_gains_table(
        tree,
        leaf_assignment,
        y_eval,
        by=by,
        n_buckets=n_buckets,
        tie=tie,
        seed=seed,
        weights=session._partition_weights(partition),
        fixed_label_order=fixed_label_order,
    )
    if by == "bucket" and not training_label_order and partition == "train":
        training_label_order = tuple(r.label for r in result.rows)

    dto = asdict(result)
    dto["hold_training_order"] = bool(hold_training_order)
    dto["training_label_order"] = training_label_order
    session._log.info(
        "[session] get_gains_table: partition=%s by=%s n=%d hold_training_order=%s",
        partition,
        by,
        result.n_total,
        hold_training_order,
    )
    return dto


def get_classification_matrix(
    session: Session, *, partition: str = "oos", threshold: float | None = 0.5
) -> dict[str, Any] | None:
    """Build a classification matrix DTO for a routed partition (None if no model)."""
    tree = session.active_tree
    if tree is None:
        return None
    n_classes = len(tree.class_labels)
    X, y, unseen_policy = session._routed_partition(partition)
    leaf_assignment = predict_leaf_assignment(
        tree, X, unseen_policy=unseen_policy
    )
    st = session._state
    active_cost = (
        st.cost_matrix
        if (st.cost_matrix and not _is_uniform_cost_matrix(st.cost_matrix))
        else None
    )
    if n_classes == 2:
        pd_per_leaf = {
            nd.node_id: nd.pd_final[0] for nd in tree.nodes if nd.is_leaf
        }
        y_event = (
            session._translate_y_to_internal(np.asarray(y)) == 0
        ).astype(int)
        has_bayes_override = (active_cost is not None) or (
            st.priors_mode != "training"
        )
        use_bayes_pred = (threshold is None) or (
            has_bayes_override and threshold == 0.5
        )
        pred_per_leaf = (
            {
                nd.node_id: int(nd.predicted_class_index)
                for nd in tree.nodes
                if nd.is_leaf and nd.predicted_class_index is not None
            }
            if use_bayes_pred
            else None
        )
        eff_threshold = 0.5 if threshold is None else threshold
        result = build_classification_matrix(
            leaf_assignment,
            y_event,
            pd_per_leaf,
            threshold=eff_threshold,
            weights=session._partition_weights(partition),
            cost_matrix=active_cost,
            predicted_class_per_leaf=pred_per_leaf or None,
        )
    else:
        pd_per_leaf = {
            nd.node_id: tuple(nd.pd_final) for nd in tree.nodes if nd.is_leaf
        }
        pred_per_leaf = {
            nd.node_id: int(nd.predicted_class_index)
            for nd in tree.nodes
            if nd.is_leaf and nd.predicted_class_index is not None
        }
        y_internal = session._translate_y_to_internal(y)
        result = build_classification_matrix_multiclass(
            leaf_assignment,
            y_internal,
            pd_per_leaf,
            weights=session._partition_weights(partition),
            class_labels=tree.class_labels,
            cost_matrix=active_cost,
            predicted_class_per_leaf=pred_per_leaf or None,
        )
    session._log.info(
        "[session] get_classification_matrix: partition=%s K=%d",
        partition,
        n_classes,
    )
    return asdict(result)


_WEIGHT_DRIFT_WARN_THRESHOLD: float = 0.05
_WEIGHT_DRIFT_WARNING_MSG: str = (
    "Weighted mass drift exceeds 5 percentage points — consider stratify_by='weight'"
)
_BONFERRONI_DISABLED_WARNING: str = (
    "CHAID Bonferroni multiplicity adjustment disabled — inflated Type I error risk"
)


def _compute_weight_balance(session: Session) -> dict[str, Any] | None:
    """Compute weighted mass-balance diagnostics for holdout or CV partitions (DEC-70)."""
    st = session._state
    if (
        session._w_col is None
        or session._df is None
        or st.target is None
        or st.validation_scheme not in ("holdout", "cv")
    ):
        return None
    df = session._df
    w_all = df[session._w_col].to_numpy(dtype=float)
    y_all = df[st.target].to_numpy()
    labels_map = dict(st.class_labels)

    if st.validation_scheme == "holdout":
        if st.train_idx is None or st.test_idx is None or st.train_frac is None:
            return None
        tr_idx = np.asarray(st.train_idx, dtype=int)
        te_idx = np.asarray(st.test_idx, dtype=int)
        if tr_idx.size == 0 or te_idx.size == 0:
            return None
        y_tr, w_tr = y_all[tr_idx], w_all[tr_idx]
        y_te, w_te = y_all[te_idx], w_all[te_idx]
        all_idx = np.concatenate([tr_idx, te_idx])
        classes = list(np.unique(y_all[all_idx]))
        per_class_share: dict[str, float] = {}
        drifts: list[float] = []
        target_frac = float(st.train_frac)
        for cls in classes:
            w_c_tr = float(w_tr[y_tr == cls].sum())
            w_c_te = float(w_te[y_te == cls].sum())
            w_c_tot = w_c_tr + w_c_te
            if w_c_tot <= 0.0:
                continue
            share = w_c_tr / w_c_tot
            native_cls = session._cell_native(cls)
            lbl = str(labels_map.get(native_cls, str(native_cls)))
            per_class_share[lbl] = float(share)
            drifts.append(abs(share - target_frac))
        max_drift = float(max(drifts)) if drifts else 0.0
        warning = (
            _WEIGHT_DRIFT_WARNING_MSG
            if max_drift > _WEIGHT_DRIFT_WARN_THRESHOLD
            else None
        )
        return {
            "stratify_by": str(st.stratify_by),
            "per_class_train_weight_share": per_class_share,
            "max_abs_mass_drift": max_drift,
            "warning": warning,
        }

    # validation_scheme == "cv"
    if not st.cv_folds:
        return None
    k_folds = len(st.cv_folds)
    target_fold_share = 1.0 / float(k_folds)
    val_indices_list = [np.asarray(val_idx, dtype=int) for _, val_idx in st.cv_folds]
    all_ok_idx = np.concatenate(val_indices_list)
    total_w = float(w_all[all_ok_idx].sum())
    if total_w <= 0.0:
        return None
    per_fold_share = [
        float(w_all[val_idx].sum() / total_w) for val_idx in val_indices_list
    ]
    classes = list(np.unique(y_all[all_ok_idx]))
    drifts = []
    for cls in classes:
        w_c_tot = float(w_all[all_ok_idx][y_all[all_ok_idx] == cls].sum())
        if w_c_tot <= 0.0:
            continue
        for val_idx in val_indices_list:
            w_cf = float(w_all[val_idx][y_all[val_idx] == cls].sum())
            drifts.append(abs(w_cf / w_c_tot - target_fold_share))
    max_drift = float(max(drifts)) if drifts else 0.0
    warning = (
        _WEIGHT_DRIFT_WARNING_MSG
        if max_drift > _WEIGHT_DRIFT_WARN_THRESHOLD
        else None
    )
    return {
        "stratify_by": str(st.stratify_by),
        "per_fold_weight_share": per_fold_share,
        "max_abs_mass_drift": max_drift,
        "warning": warning,
    }


def get_summary(session: Session) -> dict | None:
    """Return a plain-Python model summary DTO (None if no model is trained)."""
    st = session._state
    tree = session.active_tree
    if tree is None:
        return None
    params = session._last_train_params

    if params is None:
        session._log.warning(
            "[session] get_summary without cached train params; "
            "governance mode defaults to CUSTOM"
        )
        params = {}
        apply_jeffreys = None
        pd_floor = None
        governance_mode = "CUSTOM"
    else:
        apply_jeffreys = bool(params["apply_jeffreys"])
        pd_floor = params["pd_floor"]
        governance_mode = classify_governance_mode(apply_jeffreys, pd_floor)

    if st.validation_scheme == "cv":
        n_train = int((st.n_rows or 0) - st.n_excluded_population)
        n_test = 0
    elif st.validation_scheme == "none":
        n_train = len(st.train_idx or ())
        n_test = 0
    else:
        n_train = len(st.train_idx or ())
        n_test = len(st.test_idx or ())
    is_unvalidated = st.validation_scheme == "none"
    validation_warning = (
        "UNVALIDATED — 100% Training" if is_unvalidated else None
    )
    has_oos = bool(st.test_idx is not None and len(st.test_idx) > 0)
    has_cv = st.validation_scheme == "cv"

    oos_oot = session.get_oos_oot_report() or {}
    target_class = tree.target_class
    if isinstance(target_class, str):
        target_class = str(target_class)
    else:
        target_class = session._cell_native(target_class)

    mrm_warnings: list[str] = []
    last_eng = getattr(session, "_last_train_engine", None)
    bonf_disabled = False
    if last_eng is not None and getattr(last_eng, "bonferroni_adjust", True) is False:
        bonf_disabled = True
    elif (
        isinstance(params.get("engine_params"), dict)
        and params["engine_params"].get("bonferroni_adjust") is False
    ):
        bonf_disabled = True
    if bonf_disabled:
        mrm_warnings.append(_BONFERRONI_DISABLED_WARNING)
    ordered_twoing_warn = getattr(session, "_ordered_twoing_warning", None)
    if isinstance(ordered_twoing_warn, str) and ordered_twoing_warn:
        mrm_warnings.append(ordered_twoing_warn)

    weight_balance = _compute_weight_balance(session)
    cost_matrix_active = bool(
        st.cost_matrix and not _is_uniform_cost_matrix(st.cost_matrix)
    )
    priors_summary: str | list[float] = (
        [float(v) for v in st.priors_vector]
        if st.priors_mode == "custom"
        else str(st.priors_mode)
    )
    auto_prune_summary = (
        None
        if session._auto_prune_report is None
        else copy.deepcopy(session._auto_prune_report)
    )

    summary = {
        "model": {
            "method": tree.method,
            "fingerprint": tree.params_fingerprint,
            "n_nodes": len(tree.nodes),
            "n_terminal": sum(1 for nd in tree.nodes if nd.is_leaf),
            "max_depth": max((int(nd.depth) for nd in tree.nodes), default=0),
            "class_labels": [str(label) for label in tree.class_labels],
            "target_class": target_class,
            "governance_mode": governance_mode,
            "model_scope": str(st.model_scope),
            "univariate_predictor": st.univariate_predictor,
            "cost_matrix_active": cost_matrix_active,
        },
        "dataset": {
            "path": st.csv_path,
            "n_rows": int(st.n_rows or 0),
            "n_cols": int(st.n_cols or 0),
            "target": st.target,
            "predictors": [str(p) for p, _ in (st.spec or ())],
            "weights_col": session._w_col,
            "population_col": st.population_col,
            "population_ok_values": [str(v) for v in st.population_ok_values],
            "cost_matrix": [
                [float(v) for v in row] for row in st.cost_matrix
            ],
        },
        "partition": {
            "scheme": st.validation_scheme,
            "train_frac": st.train_frac,
            "seed": st.seed,
            "cv_k": st.cv_k,
            "n_train": n_train,
            "n_test": n_test,
            "n_oot": st.n_oot,
            "n_excluded_population": int(st.n_excluded_population),
            "has_oos": has_oos,
            "has_cv": has_cv,
            "is_unvalidated": is_unvalidated,
            "validation_warning": validation_warning,
            "stratify_by": str(st.stratify_by),
            "weight_balance": weight_balance,
        },
        "governance": {
            "apply_jeffreys": apply_jeffreys,
            "pd_floor": None if pd_floor is None else float(pd_floor),
            "min_parent_size": (
                None
                if params.get("min_parent_size") is None
                else int(params["min_parent_size"])
            ),
            "min_child_size": (
                None
                if params.get("min_child_size") is None
                else int(params["min_child_size"])
            ),
            "min_child_weight": (
                None
                if params.get("min_child_weight") is None
                else float(params["min_child_weight"])
            ),
            "max_depth_param": (
                None
                if params.get("max_depth") is None
                else int(params["max_depth"])
            ),
            "bonferroni_adjust": not bonf_disabled,
            "priors": priors_summary,
            "adjust_priors_by_costs": bool(st.adjust_priors_by_costs),
            "cost_matrix_active": cost_matrix_active,
            "auto_prune": auto_prune_summary,
            "mrm_warnings": mrm_warnings,
        },
        "validation": {
            "oos_metrics": oos_oot.get("oos"),
            "oot_report": oos_oot.get("oot"),
            "cv_report": session.get_cv_report(),
        },
        "manual_overrides": list(st.manual_overrides),
        "event_log": list(st.event_log),
    }
    session._log.info(
        "[session] get_summary: nodes=%d|oot=%s|cv=%s",
        len(tree.nodes),
        summary["validation"]["oot_report"] is not None,
        summary["validation"]["cv_report"] is not None,
    )
    return summary


def get_validation_status(session: Session) -> dict[str, Any]:
    """Return a read-only JSON-safe validation status snapshot for the session."""
    st = session._state
    scheme = st.validation_scheme
    has_oos = bool(st.test_idx is not None and len(st.test_idx) > 0)
    has_cv = scheme == "cv"
    has_oot = st.oot_report is not None or st.n_oot is not None
    is_unvalidated = scheme == "none"
    validation_warning = (
        "UNVALIDATED — 100% Training" if is_unvalidated else None
    )
    if scheme == "cv":
        n_train = int((st.n_rows or 0) - st.n_excluded_population)
        n_test = 0
    elif scheme == "none":
        n_train = len(st.train_idx or ())
        n_test = 0
    else:
        n_train = len(st.train_idx or ())
        n_test = len(st.test_idx or ())
    return {
        "scheme": scheme,
        "has_oos": has_oos,
        "has_cv": has_cv,
        "has_oot": has_oot,
        "n_train": n_train,
        "n_test": n_test,
        "n_oot": st.n_oot,
        "is_unvalidated": is_unvalidated,
        "validation_warning": validation_warning,
        "stratify_by": str(st.stratify_by),
        "weight_balance": _compute_weight_balance(session),
    }


def _node_cases_source(
    session: Session, partition: str
) -> tuple[pd.DataFrame, pd.DataFrame | None, str]:
    """Return raw DataFrame, routed feature matrix, and unseen policy for node cases."""
    from .session_state import FlowState

    st = session._state
    if session.active_tree is None or session._df is None:
        raise RuntimeError(
            "[session] _node_cases_source called without active_tree or dataset"
        )
    if partition == "train":
        if st.validation_scheme == "cv":
            return (
                session._df.iloc[session._population_ok_indices()],
                session._X_train,
                "error",
            )
        return (
            session._df.iloc[list(st.train_idx or ())],
            session._X_train,
            "error",
        )
    if partition == "oos":
        if st.validation_scheme in ("cv", "none") or not st.test_idx:
            return session._df.iloc[0:0], None, "exclude"
        return (
            session._df.iloc[list(st.test_idx)],
            session._X_test,
            "exclude",
        )
    if partition == "oot":
        if (
            st.state not in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED)
            or session._df_oot is None
            or session._X_oot is None
        ):
            return session._df.iloc[0:0], None, "exclude"
        return session._df_oot, session._X_oot, "exclude"
    return session._df, session._df, "exclude"


def _subtree_nodes(tree: Any, root_node_id: int) -> set[int]:
    """Collect all node IDs in the subtree rooted at ``root_node_id``."""
    visited: set[int] = set()
    stack = [root_node_id]
    while stack:
        nid = stack.pop()
        if nid in visited:
            continue
        visited.add(nid)
        stack.extend(tree.nodes[nid].child_ids)
    return visited


def _validate_node_id(value: object, n_nodes: int) -> int:
    """Validate that ``value`` is a non-boolean integer node index in range."""
    if (
        isinstance(value, (bool, np.bool_))
        or not isinstance(value, (int, np.integer))
        or int(value) < 0
        or int(value) >= n_nodes
    ):
        raise ValueError(
            f"[session] non-existent node_id: {value!r} "
            f"(valid: 0..{n_nodes - 1})"
        )
    return int(value)


def get_tree_sample_stats(
    session: Session, partition: str = "oos"
) -> dict[int, dict[str, object]]:
    """Compute per-node routed sample counts and rates for a given partition.

    Supports ``partition in {'train', 'oos', 'oot'}`` via ``_routed_partition``.
    Aggregates counts from leaves up to the root so internal nodes and leaves
    both report exact routed statistics (EXT-01 / ZG-06(a)).
    """
    tree = session.active_tree
    if tree is None:
        raise ValueError(
            "[session] get_tree_sample_stats requires a trained model"
        )
    X, y, unseen_policy = session._routed_partition(partition)
    weights = session._partition_weights(partition)
    leaf_assignment = predict_leaf_assignment(
        tree, X, unseen_policy=unseen_policy
    )
    valid_mask = leaf_assignment >= 0
    total_routed = int(valid_mask.sum())

    params = session._last_train_params or {}
    is_continuous = (
        params.get("target_type") == TargetType.CONTINUOUS
        or len(tree.class_labels) == 0
    )

    n_nodes = len(tree.nodes)
    node_n = np.zeros(n_nodes, dtype=np.int64)
    w_arr = (
        None
        if weights is None
        else np.asarray(weights, dtype=float)
    )

    if is_continuous:
        y_float = np.asarray(y, dtype=float)
        node_w_sum = np.zeros(n_nodes, dtype=float)
        node_wy_sum = np.zeros(n_nodes, dtype=float)
        valid_leaves = leaf_assignment[valid_mask].astype(np.int64)
        valid_y = y_float[valid_mask]
        valid_w = (
            np.ones(len(valid_y), dtype=float)
            if w_arr is None
            else w_arr[valid_mask]
        )
        np.add.at(node_n, valid_leaves, 1)
        np.add.at(node_w_sum, valid_leaves, valid_w)
        np.add.at(node_wy_sum, valid_leaves, valid_w * valid_y)

        for nd in sorted(tree.nodes, key=lambda item: -int(item.depth)):
            if nd.parent_id is not None:
                pid = int(nd.parent_id)
                nid = int(nd.node_id)
                node_n[pid] += node_n[nid]
                node_w_sum[pid] += node_w_sum[nid]
                node_wy_sum[pid] += node_wy_sum[nid]

        stats_cont: dict[int, dict[str, object]] = {}
        for nd in tree.nodes:
            nid = int(nd.node_id)
            n_val = int(node_n[nid])
            pct = float(n_val / total_routed) if total_routed > 0 else 0.0
            mean_val = (
                float(node_wy_sum[nid] / node_w_sum[nid])
                if node_w_sum[nid] > 0.0
                else None
            )
            stats_cont[nid] = {
                "n": n_val,
                "pct_total": pct,
                "n_events": (),
                "w_events": (),
                "event_rates": (),
                "mean": mean_val,
            }
        session._log.info(
            "[session] get_tree_sample_stats: partition=%s n_routed=%d continuous=True",
            partition,
            total_routed,
        )
        return stats_cont

    n_classes = len(tree.class_labels)
    y_internal = session._translate_y_to_internal(np.asarray(y))
    node_counts = np.zeros((n_nodes, n_classes), dtype=np.int64)
    node_weights = np.zeros((n_nodes, n_classes), dtype=float)

    valid_leaves = leaf_assignment[valid_mask].astype(np.int64)
    valid_cls = y_internal[valid_mask].astype(np.int64)
    valid_w = (
        np.ones(len(valid_leaves), dtype=float)
        if w_arr is None
        else w_arr[valid_mask]
    )
    np.add.at(node_n, valid_leaves, 1)
    np.add.at(node_counts, (valid_leaves, valid_cls), 1)
    np.add.at(node_weights, (valid_leaves, valid_cls), valid_w)

    for nd in sorted(tree.nodes, key=lambda item: -int(item.depth)):
        if nd.parent_id is not None:
            pid = int(nd.parent_id)
            nid = int(nd.node_id)
            node_n[pid] += node_n[nid]
            node_counts[pid] += node_counts[nid]
            node_weights[pid] += node_weights[nid]

    stats: dict[int, dict[str, object]] = {}
    for nd in tree.nodes:
        nid = int(nd.node_id)
        n_val = int(node_n[nid])
        pct = float(n_val / total_routed) if total_routed > 0 else 0.0
        n_ev = tuple(int(c) for c in node_counts[nid])
        w_ev = tuple(float(w) for w in node_weights[nid])
        w_sum = float(sum(w_ev))
        rates = (
            tuple(float(w / w_sum) for w in w_ev)
            if w_sum > 0.0
            else tuple(0.0 for _ in range(n_classes))
        )
        if n_val > 0:
            best_idx = int(np.argmax(rates))
            pred_cls: str | None = str(tree.class_labels[best_idx])
        else:
            pred_cls = None
        stats[nid] = {
            "n": n_val,
            "pct_total": pct,
            "n_events": n_ev,
            "w_events": w_ev,
            "event_rates": rates,
            "predicted_class": pred_cls,
        }
    session._log.info(
        "[session] get_tree_sample_stats: partition=%s n_routed=%d",
        partition,
        total_routed,
    )
    return stats


def get_node_sample_breakdown(
    session: Session, sample: str
) -> dict[int, dict[str, object]]:
    """Compute exact per-node Testing/OOT class counts and rates (DEC-79).

    Routes every row of the requested sample (``"Testing"`` -> ``_X_test``,
    ``"OOT"`` -> ``_X_oot``) through ``validation.predict_leaf_assignment`` and
    aggregates counts bottom-up across all visited internal nodes and leaves.
    Returns native JSON-safe scalars and lists per ``node_id``.
    """
    tree = session.active_tree
    if tree is None:
        raise ValueError(
            "[session] get_node_sample_breakdown requires a trained model"
        )
    if sample == "Testing":
        partition = "oos"
    elif sample == "OOT":
        partition = "oot"
    else:
        raise ValueError(
            f"[session] invalid sample: {sample!r} (valid: 'Testing', 'OOT')"
        )

    X, y, unseen_policy = session._routed_partition(partition)
    leaf_assignment = predict_leaf_assignment(
        tree, X, unseen_policy=unseen_policy
    )
    valid_mask = leaf_assignment >= 0
    total_sample_n = int(valid_mask.sum())

    n_nodes = len(tree.nodes)
    n_classes = len(tree.class_labels)
    node_n = np.zeros(n_nodes, dtype=np.int64)
    node_counts = np.zeros((n_nodes, n_classes), dtype=np.int64)

    valid_leaves = leaf_assignment[valid_mask].astype(np.int64)
    np.add.at(node_n, valid_leaves, 1)
    if n_classes > 0 and total_sample_n > 0:
        y_internal = session._translate_y_to_internal(np.asarray(y))
        valid_cls = y_internal[valid_mask].astype(np.int64)
        np.add.at(node_counts, (valid_leaves, valid_cls), 1)

    for nd in sorted(tree.nodes, key=lambda item: -int(item.depth)):
        if nd.parent_id is not None:
            pid = int(nd.parent_id)
            nid = int(nd.node_id)
            node_n[pid] += node_n[nid]
            if n_classes > 0:
                node_counts[pid] += node_counts[nid]

    target_idx = int(tree.target_class_index)
    breakdown: dict[int, dict[str, object]] = {}
    for nd in tree.nodes:
        nid = int(nd.node_id)
        n_val = int(node_n[nid])
        pct_pop = (
            float(100.0 * n_val / total_sample_n)
            if total_sample_n > 0
            else 0.0
        )
        class_counts = [int(c) for c in node_counts[nid]]
        class_rates = (
            [float(c / n_val) for c in class_counts]
            if n_val > 0
            else [0.0 for _ in range(n_classes)]
        )
        event_rate = (
            float(class_rates[target_idx])
            if (n_val > 0 and 0 <= target_idx < len(class_rates))
            else 0.0
        )
        breakdown[nid] = {
            "n": n_val,
            "pct_pop": pct_pop,
            "class_counts": class_counts,
            "class_rates": class_rates,
            "event_rate": event_rate,
        }

    session._log.info(
        "[session] get_node_sample_breakdown: sample=%s n_routed=%d",
        sample,
        total_sample_n,
    )
    return breakdown


def get_node_cases(
    session: Session,
    node_id: int | None = None,
    *,
    partition: str = "train",
    n_rows: int = 50,
    offset: int = 0,
    node_ids: Sequence[int] | None = None,
) -> dict:
    """Return raw CSV rows routed to one node or a disjoint set of nodes."""
    tree = session.active_tree
    if tree is None:
        raise ValueError("[session] get_node_cases requires a trained model")
    if partition not in ("train", "oos", "oot", "all"):
        raise ValueError(
            f"[session] invalid partition: {partition!r} "
            f"(valid: ['train', 'oos', 'oot', 'all'])"
        )
    if (
        isinstance(offset, (bool, np.bool_))
        or not isinstance(offset, (int, np.integer))
        or int(offset) < 0
    ):
        raise ValueError(
            f"[session] offset must be an integer >= 0 (received: {offset!r})"
        )
    if (
        isinstance(n_rows, (bool, np.bool_))
        or not isinstance(n_rows, (int, np.integer))
        or int(n_rows) < 0
    ):
        raise ValueError(
            f"[session] n_rows must be an integer >= 0 (received: {n_rows!r})"
        )
    offset = int(offset)
    n_rows = int(n_rows)

    if node_id is not None and node_ids is not None:
        raise ValueError(
            "[session] specify either node_id or node_ids, not both"
        )
    if node_id is None and node_ids is None:
        raise ValueError(
            "[session] get_node_cases requires node_id or node_ids"
        )

    n_nodes = len(tree.nodes)
    if node_ids is not None:
        if isinstance(node_ids, (str, bytes)) or not isinstance(
            node_ids, Sequence
        ):
            raise TypeError("[session] node_ids must be a sequence of ints")
        if len(node_ids) == 0:
            raise ValueError("[session] node_ids must be non-empty")
        target_ids = [_validate_node_id(nid, n_nodes) for nid in node_ids]
        subtree_set: set[int] = set()
        for nid in target_ids:
            sub = _subtree_nodes(tree, nid)
            if subtree_set.intersection(sub):
                raise ValueError(
                    "[session] node_ids must be pairwise disjoint "
                    "(duplicate or ancestor/descendant pair detected)"
                )
            subtree_set.update(sub)
        subtree = sorted(subtree_set)
        log_target = f"nodes={target_ids}"
    else:
        resolved_id = _validate_node_id(node_id, n_nodes)
        subtree = sorted(_subtree_nodes(tree, resolved_id))
        log_target = f"node={resolved_id}"

    frame, X_routed, unseen_policy = session._node_cases_source(partition)
    columns = [str(c) for c in frame.columns]
    if X_routed is None or len(frame) == 0:
        session._log.info(
            "[session] get_node_cases: %s partition=%s n=0/0",
            log_target,
            partition,
        )
        return {"columns": columns, "rows": [], "n_total": 0, "truncated": False}

    if len(X_routed) != len(frame):
        if partition == "all":
            common = frame.index.intersection(X_routed.index, sort=False)
            session._log.warning(
                "[session] get_node_cases: partial alignment in all "
                "(%d of %d raw rows)",
                len(common),
                len(frame),
            )
            frame = frame.loc[common]
            X_routed = X_routed.loc[common]
            if len(frame) == 0:
                return {
                    "columns": columns,
                    "rows": [],
                    "n_total": 0,
                    "truncated": False,
                }
        else:
            raise RuntimeError(
                f"[session] get_node_cases: row mismatch in "
                f"partition={partition!r} ({len(frame)} raw rows vs "
                f"{len(X_routed)} routed rows)"
            )

    assignment = predict_leaf_assignment(
        tree, X_routed, unseen_policy=unseen_policy
    )
    mask = np.isin(assignment, subtree)
    n_total = int(mask.sum())
    page = frame.loc[mask].iloc[offset : offset + n_rows]
    rows = [
        tuple(session._cell_native(v) for v in row)
        for row in page.itertuples(index=False, name=None)
    ]
    session._log.info(
        "[session] get_node_cases: %s partition=%s offset=%d n=%d/%d",
        log_target,
        partition,
        offset,
        len(rows),
        n_total,
    )
    return {
        "columns": columns,
        "rows": rows,
        "n_total": n_total,
        "truncated": (offset + len(rows)) < n_total,
    }
