"""OOS, cross-validation, and OOT cohort validation helpers for Session.

Internal delegate module for ``treegov.core.session_state.Session`` (BR-06 / DEC-39).
Implements validate-then-commit atomicity for ``load_oot`` and defensive deep
copying in ``get_cv_report`` (MAY-02).
"""

from __future__ import annotations

import copy
import os
from dataclasses import asdict
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from ._io_tabular import read_tabular_file
from ._session_data import _cell_native, _is_non_01_binary, _population_ok_mask
from .imputation import TrainOnlyImputer
from .log_config import get_logger
from .reporting import build_oos_oot_report
from .stability import GiniDropReport, OOTReport, StabilityMonitor, gini_drop_alert
from .tree_builder import TreeBuilder
from .validation import compute_oos_metrics, predict_leaf_assignment, predict_pd

if TYPE_CHECKING:
    from .session_state import Session, SessionState


_VALID_UNSEEN_POLICIES: tuple[str, ...] = ("exclude", "majority", "error")


def _validate_unseen_policy(unseen_policy: object) -> str:
    """Validate unseen_policy strictly against ('exclude', 'majority', 'error')."""
    if (
        not isinstance(unseen_policy, str)
        or unseen_policy not in _VALID_UNSEEN_POLICIES
    ):
        raise ValueError(
            f"[session] invalid unseen_policy: {unseen_policy!r} "
            f"(valid: {_VALID_UNSEEN_POLICIES!r})"
        )
    return unseen_policy


def _binary_event_indicator(session: Session, y: object) -> np.ndarray:
    """Map raw binary targets to canonical 1/0 event indicator for target_class."""
    return (session._translate_y_to_internal(np.asarray(y)) == 0).astype(int)


def get_oos_oot_report(session: Session) -> dict | None:
    """Return the plain-Python OOS/OOT report DTO (None if no model is trained)."""
    return build_oos_oot_report(session._state)


def evaluate_oos(
    session: Session,
    *,
    n_groups: int = 10,
    unseen_policy: str = "exclude",
) -> SessionState | dict:
    """Evaluate out-of-sample metrics on holdout test split or K-fold CV."""
    from .session_state import FlowState

    st = session._state
    if st.state not in (
        FlowState.TRAINED,
        FlowState.OOT_LOADED,
        FlowState.OOT_EVALUATED,
    ):
        raise ValueError(
            f"[session] illegal transition 'evaluate_oos' in state "
            f"{st.state.name} (requires TRAINED)"
        )
    policy = _validate_unseen_policy(unseen_policy)
    tree = session.active_tree
    if tree is None:
        raise RuntimeError("[session] evaluate_oos called without active_tree")
    if st.validation_scheme == "cv":
        return session._evaluate_oos_cv(
            n_groups=n_groups, unseen_policy=policy
        )
    if st.validation_scheme == "none":
        raise ValueError(
            "[session] evaluate_oos is disabled for validation_scheme='none' "
            "(UNVALIDATED — 100% Training; load an external OOT cohort instead)"
        )
    if session._X_test is None or session._y_test is None:
        raise RuntimeError("[session] evaluate_oos called without test cache")

    n_classes = len(tree.class_labels)
    n_unseen = 0
    if policy == "exclude":
        asign = predict_leaf_assignment(
            tree, session._X_test, unseen_policy="exclude"
        )
        valid = asign >= 0
        n_valid = int(valid.sum())
        n_unseen = int((~valid).sum())
        if n_unseen > 0:
            session._log.warning(
                "[session] evaluate_oos: excluded %d unroutable test row(s) "
                "with unseen categories (routable=%d)",
                n_unseen,
                n_valid,
            )
        if n_valid < 15:
            raise ValueError(
                f"[session] evaluate_oos: insufficient routable test rows "
                f"({n_valid} < 15 after excluding {n_unseen} unseen row(s))"
            )
        if n_classes == 2:
            p = np.array(
                [tree.nodes[int(a)].pd_final[0] for a in asign[valid]],
                dtype=float,
            )
            y_eval = _binary_event_indicator(session, session._y_test[valid])
        else:
            p = np.array(
                [tree.nodes[int(a)].pd_final for a in asign[valid]],
                dtype=float,
            )
            y_eval = session._translate_y_to_internal(session._y_test[valid])
        w_eval = None if session._w_test is None else session._w_test[valid]
        g_eff = (
            n_groups
            if (n_unseen == 0 or n_groups < 3 or n_valid >= 5 * n_groups)
            else max(3, n_valid // 5)
        )
        metrics = compute_oos_metrics(
            p, y_eval, n_groups=g_eff, weights=w_eval
        )
    else:
        p_2d = predict_pd(tree, session._X_test, unseen_policy=policy)
        if n_classes == 2:
            p = p_2d[:, 0]
            y_eval = _binary_event_indicator(session, session._y_test)
        else:
            p = p_2d
            y_eval = session._translate_y_to_internal(session._y_test)
        metrics = compute_oos_metrics(
            p, y_eval, n_groups=n_groups, weights=session._w_test
        )

    evento = (
        f"evaluate_oos:gini="
        f"{'nan' if metrics.gini is None else format(metrics.gini, '.4g')}"
        f"|ks={'nan' if metrics.ks is None else format(metrics.ks, '.4g')}"
        f"|brier={metrics.brier:.6g}"
    )
    if n_unseen > 0:
        evento += f"|unseen_excluded={n_unseen}"
    return session._commit(
        st.state,
        evento=evento,
        oos_metrics=metrics,
    )


def _evaluate_oos_cv(
    session: Session,
    *,
    n_groups: int,
    unseen_policy: str = "exclude",
) -> dict:
    """Train a temporary model per CV fold and aggregate out-of-fold metrics."""
    policy = _validate_unseen_policy(unseen_policy)
    st = session._state
    tree = session.active_tree
    if tree is None or st.spec is None:
        raise RuntimeError("[session] _evaluate_oos_cv called without tree or spec")
    if session._df is None or st.target is None:
        raise RuntimeError("[session] _evaluate_oos_cv called without dataset/target")
    if session._cv_engine is None or session._last_train_params is None:
        raise RuntimeError("[session] CV evaluation without training configuration")

    params = session._last_train_params
    spec_d = dict(st.spec)
    X = session._df[[c for c in session._df.columns if c != st.target]]
    w_full = (
        None
        if session._w_col is None
        else session._df[session._w_col].to_numpy(dtype=float)
    )
    metrics_per_fold: list[dict] = []
    total_unseen_excluded = 0
    for train_idx, val_idx in st.cv_folds:
        idx_tr = np.asarray(train_idx, dtype=int)
        idx_val = np.asarray(val_idx, dtype=int)
        X_tr = X.iloc[idx_tr].reset_index(drop=True)
        X_val = X.iloc[idx_val].reset_index(drop=True)
        y_tr = session._coerce_target_series(
            session._df[st.target].iloc[idx_tr]
        ).reset_index(drop=True)
        y_val = session._coerce_target_series(
            session._df[st.target].iloc[idx_val]
        ).to_numpy()

        imp = TrainOnlyImputer(logger=get_logger("imputation"))
        imp.fit(X_tr, spec_d)
        X_tr = imp.transform(X_tr)
        X_val = imp.transform(X_val)
        w_tr = None if w_full is None else w_full[idx_tr]
        w_val = None if w_full is None else w_full[idx_val]
        builder = TreeBuilder(
            copy.deepcopy(session._cv_engine),
            target_type=params["target_type"],
            target_class=st.target_class,
            class_labels=tree.class_labels,
            max_depth=params["max_depth"],
            min_parent_size=params.get("min_parent_size"),
            min_child_size=params["min_child_size"],
            min_child_weight=params["min_child_weight"],
            pd_floor=params["pd_floor"],
            apply_jeffreys=params["apply_jeffreys"],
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
        model = builder.build(X_tr, y_tr, spec_d)
        if policy == "exclude":
            asign_val = predict_leaf_assignment(
                model, X_val, unseen_policy="exclude"
            )
            valid = asign_val >= 0
            n_valid = int(valid.sum())
            n_unseen_fold = int((~valid).sum())
            if n_unseen_fold > 0:
                total_unseen_excluded += n_unseen_fold
                session._log.warning(
                    "[session] evaluate_oos (cv): excluded %d unroutable fold "
                    "row(s) with unseen categories (routable=%d)",
                    n_unseen_fold,
                    n_valid,
                )
            if n_valid < 15:
                raise ValueError(
                    f"[session] evaluate_oos (cv): insufficient routable fold "
                    f"rows ({n_valid} < 15 after excluding {n_unseen_fold} "
                    f"unseen row(s))"
                )
            if len(model.class_labels) == 2:
                p = np.array(
                    [model.nodes[int(a)].pd_final[0] for a in asign_val[valid]],
                    dtype=float,
                )
                y_eval = _binary_event_indicator(session, y_val[valid])
            else:
                p = np.array(
                    [model.nodes[int(a)].pd_final for a in asign_val[valid]],
                    dtype=float,
                )
                y_eval = session._translate_y_to_internal(y_val[valid])
            w_fold = None if w_val is None else w_val[valid]
            n_groups_fold = min(n_groups, max(3, n_valid // 5))
            metrics = compute_oos_metrics(
                p, y_eval, n_groups=n_groups_fold, weights=w_fold
            )
        else:
            p_2d = predict_pd(model, X_val, unseen_policy=policy)
            if len(model.class_labels) == 2:
                p = p_2d[:, 0]
                y_eval = _binary_event_indicator(session, y_val)
            else:
                p = p_2d
                y_eval = session._translate_y_to_internal(y_val)
            n_groups_fold = min(n_groups, max(3, len(idx_val) // 5))
            metrics = compute_oos_metrics(
                p, y_eval, n_groups=n_groups_fold, weights=w_val
            )
        metrics_per_fold.append(asdict(metrics))

    metrics_mean: dict[str, float] = {}
    metrics_std: dict[str, float] = {}
    if metrics_per_fold:
        for key in metrics_per_fold[0]:
            values = [fold[key] for fold in metrics_per_fold]
            if all(
                isinstance(v, (int, float, np.integer, np.floating))
                and not isinstance(v, (bool, np.bool_))
                and np.isfinite(v)
                for v in values
            ):
                metrics_mean[key] = float(np.mean(values))
                metrics_std[key] = float(np.std(values, ddof=0))

    report = {
        "scheme": "cv",
        "k": len(st.cv_folds),
        "metrics_mean": metrics_mean,
        "metrics_std": metrics_std,
        "metrics_per_fold": metrics_per_fold,
    }
    gini = metrics_mean.get("gini")
    evento_cv = (
        f"evaluate_oos:scheme=cv|k={len(st.cv_folds)}"
        f"|gini_mean={'nan' if gini is None else format(gini, '.4g')}"
    )
    if total_unseen_excluded > 0:
        evento_cv += f"|unseen_excluded={total_unseen_excluded}"
    session._cv_report = report
    session._commit(
        st.state,
        evento=evento_cv,
        oos_metrics=None,
    )
    return copy.deepcopy(report)


def get_cv_report(session: Session) -> dict | None:
    """Return a defensive deep copy of the last CV report, or None if unavailable."""
    if session._state.validation_scheme != "cv" or session._cv_report is None:
        return None
    return copy.deepcopy(session._cv_report)


def load_oot(
    session: Session, csv_path: str, *, time_col: str | None = None
) -> SessionState:
    """Load an OOT cohort from TRAINED, OOT_LOADED, or OOT_EVALUATED atomically."""
    from .session_state import FlowState

    allowed_states = (
        FlowState.TRAINED,
        FlowState.OOT_LOADED,
        FlowState.OOT_EVALUATED,
    )
    if session._state.state not in allowed_states:
        raise ValueError(
            f"[session] illegal transition 'load_oot' in state "
            f"{session._state.state.name} "
            "(requires TRAINED, OOT_LOADED, or OOT_EVALUATED)"
        )
    st = session._state
    if st.spec is None or st.target is None:
        raise RuntimeError("[session] load_oot called without spec or target")
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(f"[session] OOT file not found: {csv_path}")
    df_oot = read_tabular_file(csv_path)
    if df_oot.shape[0] == 0:
        raise ValueError(f"[session] empty OOT dataset: {csv_path}")

    spec_order = list(dict(st.spec).keys())
    required_ordered: list[str] = list(spec_order)
    for opt_col in (st.target, time_col, session._w_col, session._pop_col):
        if opt_col is not None and opt_col not in required_ordered:
            required_ordered.append(opt_col)
    expected = set(required_ordered)
    got_keys = set(df_oot.columns)
    missing = sorted(expected - got_keys)
    extra = sorted(got_keys - expected)
    if missing:
        raise ValueError(
            f"[session] OOT is missing required columns: missing={missing}"
        )
    if extra:
        session._log.info(
            "[session] load_oot: ignoring %d extra unreferenced column(s): %r",
            len(extra),
            extra,
        )
    df_oot = df_oot[required_ordered].copy()
    if not df_oot[st.target].notna().all():
        raise ValueError(f"[session] OOT target contains NaN: {st.target!r}")
    if (
        len(st.target_classes) == 2
        and pd.api.types.is_bool_dtype(df_oot[st.target])
    ):
        raise ValueError(
            f"[session] binary OOT target cannot be boolean: {st.target!r}"
        )
    raw_values = [_cell_native(v) for v in pd.unique(df_oot[st.target])]
    expected_classes = set(st.target_classes)
    unseen = [v for v in raw_values if v not in expected_classes]
    if unseen:
        raise ValueError(
            f"[session] OOT target contains classes unseen in spec: "
            f"{sorted(unseen, key=repr)!r} "
            f"(expected: {sorted(st.target_classes, key=repr)!r})"
        )

    if session._imputer is None:
        raise RuntimeError(
            "[session] load_oot without imputer: partition() not executed"
        )

    if session._pop_col is not None:
        pop_ok_mask = _population_ok_mask(
            df_oot[session._pop_col], session._pop_ok_values
        )
        n_excl_oot = int((~pop_ok_mask).sum())
        non_ok_oot = df_oot.loc[~pop_ok_mask, session._pop_col]
        vc_oot = non_ok_oot.value_counts()
        breakdown_oot = tuple(
            (str(v), int(c))
            for v, c in sorted(
                vc_oot.items(), key=lambda kv: (-int(kv[1]), str(kv[0]))
            )
        )
        df_oot = df_oot.loc[pop_ok_mask].reset_index(drop=True)
        if len(df_oot) == 0:
            raise ValueError(
                "[session] OOT cohort is empty after population filter"
            )
    else:
        n_excl_oot = 0
        breakdown_oot = ()

    spec_order = list(dict(st.spec).keys())
    X_oot = df_oot[spec_order]
    X_oot_imp = session._imputer.transform(X_oot)
    y_oot_arr = session._coerce_target_series(df_oot[st.target]).to_numpy()

    w_oot_arr: np.ndarray | None = None
    if session._w_col is not None:
        w_oot_arr = df_oot[session._w_col].to_numpy(dtype=float)
        if not np.isfinite(w_oot_arr).all():
            raise ValueError(
                f"[session] OOT weight_col {session._w_col!r} contains "
                f"non-finite values"
            )
        if not (w_oot_arr > 0).all():
            n_bad = int((w_oot_arr <= 0).sum())
            first_bad = int(np.flatnonzero(w_oot_arr <= 0)[0])
            raise ValueError(
                f"[session] OOT weight_col {session._w_col!r}: {n_bad} "
                f"value(s) <= 0 (first at row {first_bad}); weights must be "
                f"strictly positive"
            )

    temporal_ok = False
    if time_col is not None:
        if (
            session._df is not None
            and time_col in session._df.columns
            and time_col in df_oot.columns
        ):
            t_dev = pd.to_datetime(session._df[time_col])
            t_oot = pd.to_datetime(df_oot[time_col])
            if t_dev.isna().any() or t_oot.isna().any():
                raise ValueError(
                    "[session] temporal column contains missing/NaT values; "
                    "cannot verify OOT separation"
                )
            t_train_max = t_dev.max()
            t_oot_min = t_oot.min()
            if not (t_oot_min > t_train_max):
                raise ValueError(
                    f"[session] temporal leakage: OOT starts at {t_oot_min} "
                    f"<= train maximum {t_train_max}"
                )
            temporal_ok = True
        else:
            session._log.warning(
                "[session] time_col=%r unavailable in train/OOT: no temporal "
                "verification (OOS, not OOT)",
                time_col,
            )
    else:
        session._log.warning(
            "[session] load_oot without time_col: cohort not temporally "
            "verified (OOS, not OOT)"
        )

    evento = (
        f"load_oot:{os.path.basename(csv_path)}|n={len(df_oot)}"
        f"|temporal_verified={temporal_ok}"
    )
    if extra:
        evento += f"|extra_cols_ignored={len(extra)}"
    if session._w_col is not None:
        evento += "|weighted=true"
    if session._pop_col is not None:
        evento += (
            f"|population_col={session._pop_col}|excluded_oot={n_excl_oot}"
        )

    # Atomic cache commit after all validations succeeded.
    session._X_oot = X_oot_imp
    session._y_oot = y_oot_arr
    session._df_oot = df_oot
    session._w_oot = w_oot_arr
    return session._commit(
        FlowState.OOT_LOADED,
        evento=evento,
        n_oot=int(len(df_oot)),
        temporal_verified=temporal_ok,
        oot_source="external-file",
        oot_report=None,
        n_excluded_population_oot=n_excl_oot,
        population_breakdown_oot=breakdown_oot,
    )


def evaluate_oot(
    session: Session,
    *,
    n_groups: int = 10,
    weight_oot: bool = True,
    unseen_policy: str = "exclude",
) -> SessionState:
    """Transition OOT_LOADED -> OOT_EVALUATED with OOT metrics, Gini drop, PSI/CSI."""
    from .session_state import FlowState

    session._require(FlowState.OOT_LOADED, "evaluate_oot")
    policy = _validate_unseen_policy(unseen_policy)
    st = session._state
    model = session.active_tree
    if model is None or st.spec is None:
        raise RuntimeError("[session] evaluate_oot called without model or spec")
    if session._X_oot is None or session._y_oot is None:
        raise RuntimeError("[session] evaluate_oot called without OOT cache")

    n_classes = len(model.class_labels)
    spec_d = dict(st.spec)

    asign_oot = predict_leaf_assignment(
        model, session._X_oot, unseen_policy=policy
    )
    valid = asign_oot >= 0
    n_val = int(valid.sum())
    n_exc = int((~valid).sum())

    if n_val >= 15:
        if n_classes == 2:
            p_val = np.array(
                [model.nodes[int(a)].pd_final[0] for a in asign_oot[valid]]
            )
            y_val = _binary_event_indicator(session, session._y_oot[valid])
        else:
            p_val = np.array(
                [model.nodes[int(a)].pd_final for a in asign_oot[valid]]
            )
            y_val = session._translate_y_to_internal(session._y_oot[valid])
        g_eff = n_groups if n_val >= 5 * n_groups else max(3, n_val // 5)
        w_val = None if session._w_oot is None else session._w_oot[valid]
        metrics = compute_oos_metrics(
            p_val, y_val, n_groups=g_eff, weights=w_val
        )
    else:
        session._log.warning(
            "[session] routable OOT sample too small (%d): metrics omitted",
            n_val,
        )
        metrics = None
    gini_oot = None if metrics is None else metrics.gini

    asign_tr = predict_leaf_assignment(
        model, session._X_train, unseen_policy="error"
    )
    if n_classes == 2:
        p_tr = np.array([model.nodes[int(a)].pd_final[0] for a in asign_tr])
        y_tr = _binary_event_indicator(session, session._y_train.to_numpy())
    else:
        p_tr = np.array([model.nodes[int(a)].pd_final for a in asign_tr])
        y_tr = session._translate_y_to_internal(session._y_train.to_numpy())
    n_tr = int(len(p_tr))
    g_eff_tr = min(5, max(3, n_tr // 5))
    m_tr = compute_oos_metrics(
        p_tr, y_tr, n_groups=g_eff_tr, weights=session._w_train
    )
    gini_train = m_tr.gini if m_tr.gini is not None else float("nan")

    if st.oos_metrics is not None:
        gini_oos = st.oos_metrics.gini
    elif session._X_test is not None and session._y_test is not None:
        asign_te = predict_leaf_assignment(
            model, session._X_test, unseen_policy="exclude"
        )
        valid_te = asign_te >= 0
        n_val_te = int(valid_te.sum())
        if n_val_te >= 15:
            if n_classes == 2:
                p_te = np.array(
                    [
                        model.nodes[int(a)].pd_final[0]
                        for a in asign_te[valid_te]
                    ]
                )
                y_te = _binary_event_indicator(session, session._y_test[valid_te])
            else:
                p_te = np.array(
                    [model.nodes[int(a)].pd_final for a in asign_te[valid_te]]
                )
                y_te = session._translate_y_to_internal(
                    session._y_test[valid_te]
                )
            g_eff_te = (
                n_groups
                if n_val_te >= 5 * n_groups
                else max(3, n_val_te // 5)
            )
            w_te = (
                None if session._w_test is None else session._w_test[valid_te]
            )
            gini_oos = compute_oos_metrics(
                p_te, y_te, n_groups=g_eff_te, weights=w_te
            ).gini
        else:
            session._log.warning(
                "[session] evaluate_oot: routable OOS sample too small (%d): "
                "gini_oos=None (alert_oos=UNDETERMINED)",
                n_val_te,
            )
            gini_oos = None
    else:
        session._log.info(
            "[session] evaluate_oot without holdout partition or prior "
            "oos_metrics: gini_oos=None (alert_oos=UNDETERMINED)"
        )
        gini_oos = None

    def _drop(g: float | None) -> float | None:
        if (
            gini_train is None
            or gini_train != gini_train
            or gini_train <= 0.0
            or g is None
        ):
            session._log.warning(
                "[session] undefined Gini drop (train=%s, X=%s)", gini_train, g
            )
            return None
        return float((gini_train - g) / gini_train)

    drop_oos = _drop(gini_oos)
    drop_oot = _drop(gini_oot)
    drop_report = GiniDropReport(
        gini_train=float(gini_train),
        gini_oos=gini_oos,
        gini_oot=gini_oot,
        drop_oos=drop_oos,
        drop_oot=drop_oot,
        alert_oos=gini_drop_alert(drop_oos),
        alert_oot=gini_drop_alert(drop_oot),
        temporal_verified=bool(st.temporal_verified),
    )

    monitor = StabilityMonitor(logger=get_logger("stability"))
    w_actual = (
        session._w_oot if (weight_oot and session._w_oot is not None) else None
    )
    # T14-01 (DEC-93A): compute covariate CSI on raw pre-imputation training
    # and OOT matrices so <MISSING> bins detect missingness drift in OOT,
    # while keeping imputed matrices for tree routing / leaf_psi.
    X_train_csi = session._X_train
    if session._df is not None:
        if (
            st.train_idx is not None
            and len(st.train_idx) == len(session._X_train)
        ):
            X_train_csi = session._df.iloc[
                np.asarray(st.train_idx, dtype=int)
            ].reset_index(drop=True)
        elif len(session._df) == len(session._X_train):
            X_train_csi = session._df.reset_index(drop=True)
    X_oot_csi = (
        session._df_oot.reset_index(drop=True)
        if (
            session._df_oot is not None
            and len(session._df_oot) == len(session._X_oot)
        )
        else session._X_oot
    )
    psi, csi = monitor.report(
        model,
        X_train_csi,
        X_oot_csi,
        asign_tr,
        asign_oot,
        spec_d,
        weights_train=session._w_train,
        weights_actual=w_actual,
    )

    report = OOTReport(
        metrics=metrics,
        drop=drop_report,
        psi=psi,
        csi=csi,
        n_oot=int(st.n_oot or 0),
        n_excluded=n_exc,
    )
    narrative = "OOT" if st.temporal_verified else "OOS-no-verificado"
    evento = (
        f"evaluate_oot:{narrative}|n={n_val}|excluidas={n_exc}"
        f"|drop_oot={'nan' if drop_oot is None else format(drop_oot, '.4g')}"
        f"|psi={psi.psi:.4g}({psi.flag})"
    )
    if session._w_col is not None:
        evento += f"|weighted=true,weight_col={session._w_col}"
        if not weight_oot:
            evento += "|weight_oot=false"
    return session._commit(
        FlowState.OOT_EVALUATED,
        evento=evento,
        oot_report=report,
    )
