"""Partitioning, model training, and univariate tree analysis for Session.

Internal delegate module for ``treegov.core.session_state.Session`` (BR-06 / DEC-39).
All state transitions follow a strict validate-then-commit protocol (MAY-02):
no instance cache is mutated until all splits, imputations, and builds succeed.
"""

from __future__ import annotations

import copy
import inspect
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np

from ._session_data import _is_non_01_binary, _population_ok_mask
from .chaid_engine import ChaidEngine
from .engine_registry import get_engine_descriptor, instantiate_engine
from .imputation import TrainOnlyImputer
from .log_config import get_logger
from .pruning import validate_se_multiplier
from .splitting import stratified_kfold, stratified_split
from .tree_builder import TreeBuilder
from .types import TargetType

if TYPE_CHECKING:
    from .session_state import Session, SessionState


def partition(
    session: Session,
    train_frac: float = 0.7,
    seed: int = 42,
    *,
    scheme: str = "holdout",
    k: int = 5,
    stratify_by: str = "count",
) -> SessionState:
    """Transition SPEC_FIXED -> PARTITIONED (holdout, stratified K-fold CV, or none)."""
    from .session_state import FlowState

    session._require(FlowState.SPEC_FIXED, "partition")
    df = session._df
    st = session._state
    if df is None or st.target is None or st.spec is None:
        raise RuntimeError(
            "[session] partition called without dataset, target, or spec"
        )
    if not isinstance(stratify_by, str) or stratify_by not in ("count", "weight"):
        raise ValueError(
            f"[session] stratify_by must be 'count' or 'weight' "
            f"(received {stratify_by!r})"
        )
    if scheme == "cv":
        if stratify_by == "weight" and session._w_col is None:
            raise ValueError(
                "[session] stratify_by='weight' requires a configured weight_col"
            )
        return session._partition_cv(seed=seed, k=k, stratify_by=stratify_by)
    if scheme == "none":
        if stratify_by == "weight":
            raise ValueError(
                "[session] stratify_by='weight' is not supported with "
                "validation_scheme='none'"
            )
        return session._partition_none(seed=seed)
    if scheme != "holdout":
        raise ValueError(
            f"[session] unknown validation scheme: {scheme!r} "
            "(valid: 'holdout', 'cv', 'none')"
        )
    if stratify_by == "weight" and session._w_col is None:
        raise ValueError(
            "[session] stratify_by='weight' requires a configured weight_col"
        )

    spec_d = dict(st.spec)
    if session._pop_col is not None:
        ok_mask = _population_ok_mask(
            df[session._pop_col], session._pop_ok_values
        )
        n_excluded = int((~ok_mask).sum())
        non_ok = df.loc[~ok_mask, session._pop_col]
        vc = non_ok.value_counts()
        breakdown = tuple(
            (str(v), int(c))
            for v, c in sorted(
                vc.items(), key=lambda kv: (-int(kv[1]), str(kv[0]))
            )
        )
    else:
        ok_mask = np.ones(len(df), dtype=bool)
        n_excluded = 0
        breakdown = ()
    ok_indices = np.flatnonzero(ok_mask)

    if session._w_col is not None:
        w_full: np.ndarray | None = df[session._w_col].to_numpy(dtype=float)
        w_ok: np.ndarray | None = w_full[ok_indices]
    else:
        w_full = None
        w_ok = None

    y_ok = df[st.target].iloc[ok_indices]
    idx_tr_rel, idx_te_rel = stratified_split(
        y_ok,
        train_frac,
        seed,
        session._log,
        weights=w_ok,
        stratify_by=stratify_by,
    )
    idx_tr = ok_indices[idx_tr_rel]
    idx_te = ok_indices[idx_te_rel]

    new_w_train = w_full[idx_tr] if w_full is not None else None
    new_w_test = w_full[idx_te] if w_full is not None else None

    X = df[[c for c in df.columns if c != st.target]]
    X_train_raw = X.iloc[idx_tr].reset_index(drop=True)
    X_test_raw = X.iloc[idx_te].reset_index(drop=True)
    y_train = session._coerce_target_series(df[st.target].iloc[idx_tr]).reset_index(
        drop=True
    )
    y_test = session._coerce_target_series(df[st.target].iloc[idx_te]).to_numpy()

    imp = TrainOnlyImputer(logger=get_logger("imputation"))
    imp.fit(X_train_raw, spec_d)
    X_train_imp = imp.transform(X_train_raw)
    X_test_imp = imp.transform(X_test_raw)

    train_idx_tuple = tuple(int(i) for i in idx_tr)
    test_idx_tuple = tuple(int(i) for i in idx_te)
    evento = (
        f"partition:frac={train_frac}|seed={seed}"
        f"|train={len(idx_tr)}|test={len(idx_te)}"
    )
    if session._w_col is not None:
        evento += "|weighted=true"
    if stratify_by != "count":
        evento += f"|stratify_by={stratify_by}"
    if session._pop_col is not None:
        evento += f"|population_col={session._pop_col}|excluded={n_excluded}"

    # Atomic cache commit after all validations and transforms succeeded.
    session._cv_report = None
    session._cv_engine = None
    session._last_train_engine = None
    session._auto_prune_report = None
    session._clear_univariate_catalog()
    if w_full is not None:
        session._w_train = new_w_train
        session._w_test = new_w_test
    session._X_train = X_train_imp
    session._X_test = X_test_imp
    session._y_train = y_train
    session._y_test = y_test
    session._imputer = imp
    return session._commit(
        FlowState.PARTITIONED,
        evento=evento,
        train_idx=train_idx_tuple,
        test_idx=test_idx_tuple,
        train_frac=float(train_frac),
        seed=int(seed),
        n_excluded_population=n_excluded,
        population_breakdown=breakdown,
        stratify_by=stratify_by,
    )


def _partition_cv(
    session: Session, *, seed: int, k: int, stratify_by: str = "count"
) -> SessionState:
    """Build stratified K-fold splits and prepare the full OK set for final training."""
    from .session_state import FlowState

    df = session._df
    st = session._state
    if df is None or st.target is None or st.spec is None:
        raise RuntimeError(
            "[session] _partition_cv called without dataset, target, or spec"
        )
    spec_d = dict(st.spec)

    if session._pop_col is not None:
        ok_mask = _population_ok_mask(
            df[session._pop_col], session._pop_ok_values
        )
        n_excluded = int((~ok_mask).sum())
        non_ok = df.loc[~ok_mask, session._pop_col]
        vc = non_ok.value_counts()
        breakdown = tuple(
            (str(v), int(c))
            for v, c in sorted(
                vc.items(), key=lambda kv: (-int(kv[1]), str(kv[0]))
            )
        )
    else:
        ok_mask = np.ones(len(df), dtype=bool)
        n_excluded = 0
        breakdown = ()
    ok_indices = np.flatnonzero(ok_mask)

    new_w_train: np.ndarray | None = None
    if session._w_col is not None:
        w_ok = df[session._w_col].to_numpy(dtype=float)[ok_indices]
        if not np.isfinite(w_ok).all():
            raise ValueError("[session] weights contain non-finite values")
        new_w_train = w_ok

    y_ok = df[st.target].iloc[ok_indices]
    folds_rel = stratified_kfold(
        y_ok,
        k,
        seed,
        session._log,
        weights=new_w_train,
        stratify_by=stratify_by,
    )
    cv_folds = tuple(
        (
            tuple(int(i) for i in ok_indices[idx_tr]),
            tuple(int(i) for i in ok_indices[idx_val]),
        )
        for idx_tr, idx_val in folds_rel
    )

    X = df[[c for c in df.columns if c != st.target]]
    X_train_raw = X.iloc[ok_indices].reset_index(drop=True)
    y_train = session._coerce_target_series(
        df[st.target].iloc[ok_indices]
    ).reset_index(drop=True)

    imp = TrainOnlyImputer(logger=get_logger("imputation"))
    imp.fit(X_train_raw, spec_d)
    X_train_imp = imp.transform(X_train_raw)

    evento = f"partition:scheme=cv|k={int(k)}|seed={seed}|train={len(ok_indices)}"
    if session._w_col is not None:
        evento += "|weighted=true"
    if stratify_by != "count":
        evento += f"|stratify_by={stratify_by}"
    if session._pop_col is not None:
        evento += f"|population_col={session._pop_col}|excluded={n_excluded}"

    # Atomic cache commit after all validations and transforms succeeded.
    session._X_train = X_train_imp
    session._X_test = None
    session._y_train = y_train
    session._y_test = None
    session._imputer = imp
    session._w_train = new_w_train
    session._w_test = None
    session._cv_report = None
    session._cv_engine = None
    session._last_train_engine = None
    session._auto_prune_report = None
    session._clear_univariate_catalog()
    return session._commit(
        FlowState.PARTITIONED,
        evento=evento,
        train_idx=None,
        test_idx=None,
        train_frac=None,
        seed=int(seed),
        n_excluded_population=n_excluded,
        population_breakdown=breakdown,
        validation_scheme="cv",
        cv_k=int(k),
        cv_folds=cv_folds,
        stratify_by=stratify_by,
    )


def _partition_none(session: Session, *, seed: int) -> SessionState:
    """Assign 100% of population-eligible rows to training (n_test = 0, UNVALIDATED)."""
    from .session_state import FlowState

    df = session._df
    st = session._state
    if df is None or st.target is None or st.spec is None:
        raise RuntimeError(
            "[session] _partition_none called without dataset, target, or spec"
        )
    spec_d = dict(st.spec)

    if session._pop_col is not None:
        ok_mask = _population_ok_mask(
            df[session._pop_col], session._pop_ok_values
        )
        n_excluded = int((~ok_mask).sum())
        non_ok = df.loc[~ok_mask, session._pop_col]
        vc = non_ok.value_counts()
        breakdown = tuple(
            (str(v), int(c))
            for v, c in sorted(
                vc.items(), key=lambda kv: (-int(kv[1]), str(kv[0]))
            )
        )
    else:
        ok_mask = np.ones(len(df), dtype=bool)
        n_excluded = 0
        breakdown = ()
    ok_indices = np.flatnonzero(ok_mask)
    if len(ok_indices) == 0:
        raise ValueError(
            "[session] no rows pass the population filter for validation_scheme='none'"
        )

    new_w_train: np.ndarray | None = None
    if session._w_col is not None:
        w_ok = df[session._w_col].to_numpy(dtype=float)[ok_indices]
        if not np.isfinite(w_ok).all() or not (w_ok > 0.0).all():
            raise ValueError(
                "[session] weights must be finite and strictly positive"
            )
        new_w_train = w_ok

    X = df[[c for c in df.columns if c != st.target]]
    X_train_raw = X.iloc[ok_indices].reset_index(drop=True)
    y_train = session._coerce_target_series(
        df[st.target].iloc[ok_indices]
    ).reset_index(drop=True)

    imp = TrainOnlyImputer(logger=get_logger("imputation"))
    imp.fit(X_train_raw, spec_d)
    X_train_imp = imp.transform(X_train_raw)

    evento = (
        f"partition:scheme=none|seed={int(seed)}"
        f"|train={len(ok_indices)}|test=0|unvalidated=true"
    )
    if session._w_col is not None:
        evento += "|weighted=true"
    if session._pop_col is not None:
        evento += f"|population_col={session._pop_col}|excluded={n_excluded}"

    # Atomic cache commit after all validations and transforms succeeded.
    session._X_train = X_train_imp
    session._X_test = None
    session._y_train = y_train
    session._y_test = None
    session._imputer = imp
    session._w_train = new_w_train
    session._w_test = None
    session._cv_report = None
    session._cv_engine = None
    session._last_train_engine = None
    session._auto_prune_report = None
    session._clear_univariate_catalog()
    return session._commit(
        FlowState.PARTITIONED,
        evento=evento,
        train_idx=tuple(int(i) for i in ok_indices),
        test_idx=(),
        train_frac=1.0,
        seed=int(seed),
        n_excluded_population=n_excluded,
        population_breakdown=breakdown,
        validation_scheme="none",
        cv_k=None,
        cv_folds=(),
        stratify_by="count",
    )


def _allowed_engine_param_keys(engine_cls: type) -> set[str]:
    """Return the set of supported constructor keyword parameters for an engine."""
    sig = inspect.signature(engine_cls.__init__)
    return {
        name
        for name, param in sig.parameters.items()
        if name not in ("self", "logger")
        and param.kind
        in (
            inspect.Parameter.KEYWORD_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )
    }


def _resolve_engine(
    engine: object,
    *,
    engine_params: Mapping[str, object] | None,
    custom_intervals: Mapping[str, tuple[float, ...]] | None,
) -> object:
    """Resolve an engine name or instance via the declarative engine registry (DEC-66)."""
    params_dict: dict[str, object] = {}
    if engine_params is not None:
        if not isinstance(engine_params, Mapping):
            raise TypeError(
                "[session] engine_params must be a Mapping or None"
            )
        for key, val in engine_params.items():
            if not isinstance(key, str) or not key:
                raise ValueError(
                    f"[session] engine_params keys must be non-empty strings: {key!r}"
                )
            params_dict[key] = val

    if isinstance(engine, str):
        return instantiate_engine(
            engine,
            params_dict or None,
            custom_intervals=custom_intervals,
        )

    engine_cls = type(engine)
    allowed = _allowed_engine_param_keys(engine_cls)
    if params_dict:
        unknown = sorted(set(params_dict) - allowed)
        if unknown:
            raise ValueError(
                f"[session] unknown engine_params for {engine_cls.__name__}: "
                f"{unknown!r} (allowed: {sorted(allowed)!r})"
            )

    inject_intervals = (
        isinstance(engine, ChaidEngine)
        and bool(custom_intervals)
        and getattr(engine, "_custom_intervals", None) is None
        and "custom_intervals" not in params_dict
    )
    if not params_dict and not inject_intervals:
        return engine

    rebuilt_kwargs: dict[str, object] = {}
    for key in allowed:
        if key == "custom_intervals" and isinstance(engine, ChaidEngine):
            existing = getattr(engine, "_custom_intervals", None)
            if existing is not None:
                rebuilt_kwargs[key] = existing
        elif hasattr(engine, key):
            rebuilt_kwargs[key] = getattr(engine, key)
    rebuilt_kwargs.update(params_dict)
    if inject_intervals and custom_intervals is not None:
        rebuilt_kwargs["custom_intervals"] = custom_intervals
    sig = inspect.signature(engine_cls.__init__)
    if "logger" in sig.parameters and getattr(engine, "_log", None) is not None:
        rebuilt_kwargs["logger"] = getattr(engine, "_log")
    return engine_cls(**rebuilt_kwargs)


def _builder_from_cache(
    session: Session,
    *,
    max_depth: int | None,
    engine: Any = None,
    params: Mapping[str, object] | None = None,
    class_labels: tuple[str, ...] | None = None,
) -> TreeBuilder:
    """Construct a TreeBuilder from cached session training settings."""
    st = session._state
    resolved_params = session._last_train_params if params is None else params
    resolved_engine = (
        copy.deepcopy(session._last_train_engine) if engine is None else engine
    )
    if resolved_params is None or resolved_engine is None:
        raise ValueError(
            "[session] builder requires the live training cache; retrain the model"
        )
    if class_labels is None:
        if session.active_tree is not None:
            resolved_labels = session.active_tree.class_labels
        else:
            labels_map = dict(st.class_labels)
            target_cls = st.target_class
            rest = tuple(
                labels_map[c]
                for c in sorted(c for c in labels_map if c != target_cls)
            )
            resolved_labels = (labels_map[target_cls],) + rest  # type: ignore[index]
    else:
        resolved_labels = class_labels
    return TreeBuilder(
        resolved_engine,
        target_type=resolved_params["target_type"],  # type: ignore[arg-type]
        target_class=st.target_class,  # type: ignore[arg-type]
        class_labels=resolved_labels,
        max_depth=max_depth,
        min_parent_size=resolved_params.get("min_parent_size"),  # type: ignore[arg-type]
        min_child_size=int(resolved_params["min_child_size"]),  # type: ignore[arg-type]
        pd_floor=resolved_params["pd_floor"],  # type: ignore[arg-type]
        apply_jeffreys=bool(resolved_params["apply_jeffreys"]),
        weights=session._w_train,
        weight_col=session._w_col,
        min_child_weight=resolved_params["min_child_weight"],  # type: ignore[arg-type]
        population_col=st.population_col,
        population_ok_values=st.population_ok_values,
        seed=st.seed,
        logger=get_logger("builder"),
        validation_scheme=st.validation_scheme,
        train_frac=st.train_frac,
        cv_k=st.cv_k,
        stratify_by=st.stratify_by,
        cost_matrix=st.cost_matrix or None,
        priors_mode=st.priors_mode,
        priors_vector=st.priors_vector,
        adjust_priors_by_costs=st.adjust_priors_by_costs,
        binary_target_encoded=_is_non_01_binary(st),
        class_order=getattr(session, "_class_labels_order", None),
    )


def train(
    session: Session,
    engine,
    *,
    target_type: TargetType | str | None = None,
    max_depth: int = 4,
    min_parent_size: int | None = None,
    min_child_size: int = 50,
    min_child_weight: float | None = None,
    pd_floor: float | None = 0.0005,
    apply_jeffreys: bool = True,
    engine_params: Mapping[str, object] | None = None,
) -> SessionState:
    """Transition PARTITIONED -> TRAINED under strict validate-then-commit."""
    from .session_state import FlowState

    session._require(FlowState.PARTITIONED, "train")
    st = session._state
    if st.spec is None:
        raise RuntimeError("[session] train called without spec in SessionState")
    if session._X_train is None or session._y_train is None:
        raise RuntimeError("[session] train called without cached training data")

    target_class = st.target_class
    if target_class is None:
        raise RuntimeError(
            "[session] train called without target_class in SessionState "
            "(fix_spec not executed or corrupted state)"
        )

    resolved_engine = _resolve_engine(
        engine,
        engine_params=engine_params,
        custom_intervals=session._custom_intervals,
    )

    labels_map = dict(st.class_labels)
    target_label = labels_map[target_class]
    rest = tuple(
        labels_map[c] for c in sorted(c for c in labels_map if c != target_class)
    )
    class_labels_canonical = (target_label,) + rest

    if target_type is None:
        resolved_target_type = (
            TargetType.CATEGORICAL
            if len(st.target_classes) > 2
            else TargetType.BINARY
        )
    elif isinstance(target_type, TargetType):
        resolved_target_type = target_type
    elif isinstance(target_type, str):
        norm = target_type.strip().lower()
        if norm == "binary":
            resolved_target_type = TargetType.BINARY
        elif norm == "categorical":
            resolved_target_type = TargetType.CATEGORICAL
        else:
            raise ValueError(f"[session] invalid target_type: {target_type!r}")
    else:
        raise ValueError(f"[session] invalid target_type: {target_type!r}")

    new_params: dict[str, object] = {
        "target_type": resolved_target_type,
        "max_depth": max_depth,
        "min_parent_size": min_parent_size,
        "min_child_size": min_child_size,
        "min_child_weight": min_child_weight,
        "pd_floor": pd_floor,
        "apply_jeffreys": apply_jeffreys,
    }
    if engine_params:
        new_params["engine_params"] = dict(engine_params)
    cv_engine = (
        copy.deepcopy(resolved_engine) if st.validation_scheme == "cv" else None
    )
    builder = _builder_from_cache(
        session,
        max_depth=max_depth,
        engine=resolved_engine,
        params=new_params,
        class_labels=class_labels_canonical,
    )
    model = builder.build(session._X_train, session._y_train, dict(st.spec))
    session._ordered_twoing_warning = getattr(
        builder, "_last_ordered_twoing_warning", None
    )

    evento = (
        f"train:{model.method}|nodes={len(model.nodes)}"
        f"|fp={model.params_fingerprint}"
    )
    if session._w_col is not None:
        evento += f"|weighted=true,weight_col={session._w_col}"
    if min_child_weight is not None:
        evento += f"|min_child_weight={min_child_weight}"

    # Atomic cache commit after builder.build() succeeded.
    session._last_train_params = new_params
    session._last_train_engine = copy.deepcopy(resolved_engine)
    session._cv_report = None
    session._cv_engine = cv_engine
    session._override_tree_history = []
    session._override_redo_history = []
    session._auto_prune_report = None
    session._clear_univariate_catalog()
    return session._commit(
        FlowState.TRAINED,
        evento=evento,
        tree=model,
    )


def grow_and_prune(
    session: Session,
    engine,
    *,
    target_type: TargetType | str | None = None,
    max_depth: int | None = None,
    min_parent_size: int | None = None,
    min_child_size: int = 50,
    min_child_weight: float | None = None,
    pd_floor: float | None = 0.0005,
    apply_jeffreys: bool = True,
    engine_params: Mapping[str, object] | None = None,
    se_multiplier: float = 1.0,
) -> SessionState:
    """Atomically grow a maximal tree and apply m-SE cost-complexity pruning (DEC-69)."""
    from . import _session_interventions
    from .session_state import FlowState

    session._require(FlowState.PARTITIONED, "grow_and_prune")
    st = session._state
    if st.spec is None:
        raise RuntimeError(
            "[session] grow_and_prune called without spec in SessionState"
        )
    if session._X_train is None or session._y_train is None:
        raise RuntimeError(
            "[session] grow_and_prune called without cached training data"
        )
    target_class = st.target_class
    if target_class is None:
        raise RuntimeError(
            "[session] grow_and_prune called without target_class in SessionState"
        )

    mult = validate_se_multiplier(se_multiplier)
    if st.validation_scheme == "none":
        raise ValueError(
            "[session] grow_and_prune is disabled for validation_scheme='none' "
            "(requires 'holdout' or 'cv' to estimate OOS risk and SE)"
        )

    resolved_engine = _resolve_engine(
        engine,
        engine_params=engine_params,
        custom_intervals=session._custom_intervals,
    )

    labels_map = dict(st.class_labels)
    target_label = labels_map[target_class]
    rest = tuple(
        labels_map[c] for c in sorted(c for c in labels_map if c != target_class)
    )
    class_labels_canonical = (target_label,) + rest

    if target_type is None:
        resolved_target_type = (
            TargetType.CATEGORICAL
            if len(st.target_classes) > 2
            else TargetType.BINARY
        )
    elif isinstance(target_type, TargetType):
        resolved_target_type = target_type
    elif isinstance(target_type, str):
        norm = target_type.strip().lower()
        if norm == "binary":
            resolved_target_type = TargetType.BINARY
        elif norm == "categorical":
            resolved_target_type = TargetType.CATEGORICAL
        else:
            raise ValueError(f"[session] invalid target_type: {target_type!r}")
    else:
        raise ValueError(f"[session] invalid target_type: {target_type!r}")

    resolved_max_depth = 20 if max_depth is None else max_depth

    new_params_preview: dict[str, object] = {
        "target_type": resolved_target_type,
        "max_depth": resolved_max_depth,
        "min_parent_size": min_parent_size,
        "min_child_size": min_child_size,
        "min_child_weight": min_child_weight,
        "pd_floor": pd_floor,
        "apply_jeffreys": apply_jeffreys,
    }
    builder = _builder_from_cache(
        session,
        max_depth=resolved_max_depth,
        engine=resolved_engine,
        params=new_params_preview,
        class_labels=class_labels_canonical,
    )
    method_id = builder._method_name()
    try:
        desc = get_engine_descriptor(method_id)
        supports_pruning = bool(desc.supports_pruning)
    except KeyError:
        supports_pruning = False
    if not supports_pruning:
        raise ValueError(
            f"[session] grow_and_prune is not supported for engine {method_id!r} "
            "(requires supports_pruning=True, e.g., CRT or QUEST)"
        )

    new_params: dict[str, object] = {
        "target_type": resolved_target_type,
        "max_depth": resolved_max_depth,
        "min_parent_size": min_parent_size,
        "min_child_size": min_child_size,
        "min_child_weight": min_child_weight,
        "pd_floor": pd_floor,
        "apply_jeffreys": apply_jeffreys,
    }
    if engine_params:
        new_params["engine_params"] = dict(engine_params)
    cv_engine = (
        copy.deepcopy(resolved_engine) if st.validation_scheme == "cv" else None
    )

    model = builder.build(session._X_train, session._y_train, dict(st.spec))
    session._ordered_twoing_warning = getattr(
        builder, "_last_ordered_twoing_warning", None
    )
    result = _session_interventions._compute_auto_prune_result(
        session,
        model,
        se_multiplier=mult,
        train_params=new_params,
        cv_engine=cv_engine,
    )
    report = _session_interventions._auto_prune_result_to_dict(result)
    leaves_before = sum(1 for nd in model.nodes if nd.is_leaf)
    leaves_after = int(result.selected_n_leaves)
    evento = (
        f"grow_and_prune:{model.method}|se={result.se_multiplier:.4g}"
        f"|alpha={result.selected_alpha:.6g}"
        f"|leaves={leaves_before}->{leaves_after}"
        f"|basis={result.eval_basis}"
        f"|fp={result.pruned_model.params_fingerprint}"
    )

    # Atomic cache commit after build and m-SE auto-pruning both succeeded.
    session._last_train_params = new_params
    session._last_train_engine = copy.deepcopy(resolved_engine)
    session._cv_report = None
    session._cv_engine = cv_engine
    session._override_tree_history = []
    session._override_redo_history = []
    session._auto_prune_report = report
    session._clear_univariate_catalog()
    return session._commit(
        FlowState.TRAINED,
        evento=evento,
        tree=model,
        pruned_tree=result.pruned_model,
        prune_alpha=float(result.selected_alpha),
        oos_metrics=None,
        oot_report=None,
    )


def get_univariate_trees(
    session: Session,
    max_depth: int = 3,
    *,
    predictors: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    """Backward-compatible delegate to ``_session_univariate.get_univariate_trees``."""
    from . import _session_univariate

    return _session_univariate.get_univariate_trees(
        session, max_depth=max_depth, predictors=predictors
    )
