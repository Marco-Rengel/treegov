"""Dataset ingestion, read-only profiling, and specification helpers for Session.

Internal delegate module for ``treegov.core.session_state.Session`` (BR-06 / DEC-39).
All mutating helpers enforce a validate-then-commit protocol (MAY-02): every
precondition is validated in local variables before updating instance caches or
calling ``session._commit(...)``.
"""

from __future__ import annotations

import math
import os
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from ._io_tabular import read_tabular_file
from .chaid_engine import validate_custom_intervals
from .profiling import _infer_column, infer_spec
from .tree_builder import _is_uniform_cost_matrix
from .types import PredictorType

if TYPE_CHECKING:
    from .session_state import Session, SessionState


def load_dataset(session: Session, csv_path: str) -> SessionState:
    """Transition EMPTY -> DATA_LOADED by reading a Group 1 tabular file."""
    from .session_state import FlowState

    session._require(FlowState.EMPTY, "load_dataset")
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(f"[session] dataset not found: {csv_path}")
    df = read_tabular_file(csv_path)
    if df.shape[0] == 0 or df.shape[1] == 0:
        raise ValueError(f"[session] empty dataset: shape={df.shape}")
    evento = (
        f"load_dataset:{os.path.basename(csv_path)}"
        f"|rows={df.shape[0]}|cols={df.shape[1]}"
    )
    session._df = df
    return session._commit(
        FlowState.DATA_LOADED,
        evento=evento,
        csv_path=csv_path,
        n_rows=df.shape[0],
        n_cols=df.shape[1],
    )


def describe_dataset(session: Session) -> tuple[tuple[str, ...], dict[str, str]]:
    """Return column names and inferred PredictorType names without mutating state."""
    if session._df is None:
        raise RuntimeError("[session] describe_dataset called without a loaded dataset")
    cols = tuple(str(c) for c in session._df.columns)
    types = {str(c): _infer_column(session._df[c]).name for c in session._df.columns}
    session._log.info("[session] describe_dataset: %d columns", len(cols))
    return cols, types


def describe_all_variables(
    session: Session,
    *,
    max_categories: int = 200,
    promote_target: bool = False,
) -> list[dict[str, object]]:
    """Return read-only JSON-safe profiling metadata for every dataset column.

    Preserves original column names (REM-04), avoids NumPy/Pandas scalar types,
    and never mutates SessionState or internal caches.
    """
    if session._df is None:
        raise RuntimeError(
            "[session] describe_all_variables called without a loaded dataset"
        )
    if (
        isinstance(max_categories, (bool, np.bool_))
        or not isinstance(max_categories, (int, np.integer))
        or int(max_categories) < 1
    ):
        raise ValueError(
            f"[session] max_categories must be an integer >= 1 "
            f"(received: {max_categories!r})"
        )
    if not isinstance(promote_target, bool):
        raise ValueError(
            f"[session] promote_target must be a boolean "
            f"(received: {promote_target!r})"
        )

    limit = int(max_categories)
    df = session._df
    st = session._state
    spec_map = dict(st.spec) if st.spec is not None else None
    profiles: list[dict[str, object]] = []

    for col_raw in df.columns:
        col = str(col_raw)
        series = df[col_raw]
        inferred_type = _infer_column(series).name
        is_target = bool(st.target is not None and col == st.target)

        if is_target:
            role = "target"
            current_level = inferred_type
        elif session._w_col is not None and col == session._w_col:
            role = "weight"
            current_level = inferred_type
        elif st.population_col is not None and col == st.population_col:
            role = "population"
            current_level = inferred_type
        elif spec_map is not None:
            if col in spec_map:
                role = "predictor"
                current_level = spec_map[col].name
            else:
                role = "ignored"
                current_level = "IGNORE"
        else:
            role = "predictor"
            current_level = inferred_type

        n_total = int(len(series))
        n_missing = int(series.isna().sum())
        n_valid = n_total - n_missing
        non_null = series.dropna()
        n_unique = int(non_null.nunique(dropna=True))

        is_bool_col = bool(pd.api.types.is_bool_dtype(series))
        is_num_col = bool(pd.api.types.is_numeric_dtype(series)) and not is_bool_col
        is_integer = False
        min_val: int | float | str | None = None
        max_val: int | float | str | None = None
        observed_min: int | float | None = None
        observed_max: int | float | None = None

        if is_num_col:
            num_vals = non_null.to_numpy(dtype=float)
            finite_mask = np.isfinite(num_vals)
            finite_vals = num_vals[finite_mask]
            if finite_vals.size > 0:
                is_integer = bool(
                    finite_mask.all()
                    and np.all(np.floor(finite_vals) == finite_vals)
                )
                raw_min = float(np.min(finite_vals))
                raw_max = float(np.max(finite_vals))
                min_val = int(raw_min) if is_integer else raw_min
                max_val = int(raw_max) if is_integer else raw_max
                observed_min = min_val
                observed_max = max_val
        elif len(non_null) > 0:
            str_uniques = [str(v) for v in non_null.unique()]
            min_val = min(str_uniques)
            max_val = max(str_uniques)

        if n_unique == 0:
            valid_values: list[tuple[str, int]] = []
            values_truncated = False
        elif inferred_type == "CONTINUOUS" and n_unique > limit:
            valid_values = []
            values_truncated = True
        else:
            vc = non_null.value_counts(dropna=True)
            pairs = [(str(v), int(c)) for v, c in vc.items()]
            pairs.sort(key=lambda kv: (-kv[1], kv[0]))
            valid_values = pairs[:limit]
            values_truncated = n_unique > len(valid_values)

        profiles.append(
            {
                "name": col,
                "role": role,
                "is_target": is_target,
                "inferred_type": inferred_type,
                "current_level": current_level,
                "n_total": n_total,
                "n_valid": n_valid,
                "n_missing": n_missing,
                "n_unique": n_unique,
                "is_integer": is_integer,
                "min_val": min_val,
                "max_val": max_val,
                "observed_min": observed_min,
                "observed_max": observed_max,
                "valid_values": valid_values,
                "values_truncated": values_truncated,
            }
        )

    if promote_target and st.target is not None:
        target_entries = [p for p in profiles if p["is_target"]]
        other_entries = [p for p in profiles if not p["is_target"]]
        profiles = target_entries + other_entries

    session._log.info(
        "[session] describe_all_variables: %d columns (promote_target=%s)",
        len(profiles),
        promote_target,
    )
    return profiles


def describe_target(session: Session, target: str) -> dict:
    """Return observed value counts for the target column, sorted ascending."""
    if session._df is None:
        raise RuntimeError("[session] describe_target called without a loaded dataset")
    if target not in session._df.columns:
        raise ValueError(f"[session] describe_target: missing column {target!r}")
    vc = session._df[target].value_counts(dropna=True)
    ordered = sorted(vc.items(), key=lambda kv: kv[0])
    return {k: int(v) for k, v in ordered}


def describe_weight_column(session: Session, col: str) -> dict:
    """Diagnose a candidate weight column in read-only mode."""
    if session._df is None:
        raise RuntimeError(
            "[session] describe_weight_column called without a loaded dataset"
        )
    if col not in session._df.columns:
        return {"exists": False, "n": 0, "n_nonpositive": 0, "n_nan": 0}
    series = session._df[col]
    n_nan = int(series.isna().sum())
    if pd.api.types.is_numeric_dtype(series):
        vals = series.dropna().to_numpy(dtype=float)
        n_nonpositive = int((~(np.isfinite(vals) & (vals > 0))).sum())
    else:
        n_nonpositive = int(series.notna().sum())
    return {
        "exists": True,
        "n": int(len(series)),
        "n_nonpositive": n_nonpositive,
        "n_nan": n_nan,
    }


def describe_population_column(session: Session, col: str) -> dict:
    """Profile a candidate population column in read-only mode."""
    if session._df is None:
        raise RuntimeError(
            "[session] describe_population_column called without a loaded dataset"
        )
    if col not in session._df.columns:
        return {"exists": False, "n": 0, "values": ()}
    series = session._df[col]
    n = int(len(series))
    vc = series.value_counts(dropna=False)
    items: list[tuple[str, int]] = []
    for v, c in vc.items():
        v_str = "<NaN>" if pd.isna(v) else str(v)
        items.append((v_str, int(c)))
    items.sort(key=lambda kv: (-kv[1], kv[0]))
    return {"exists": True, "n": n, "values": tuple(items)}


def _cell_native(v: Any) -> Any:
    """Convert a pandas/numpy cell scalar to a native Python value."""
    if pd.isna(v):
        return None
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    return v


def get_data_preview(session: Session, n_rows: int = 50) -> dict:
    """Return a JSON-serializable preview of raw rows from the loaded CSV."""
    if session._df is None:
        return {"columns": [], "rows": [], "n_total": 0, "truncated": False}
    n_total = int(session._df.shape[0])
    columns = [str(c) for c in session._df.columns]
    rows = [
        tuple(_cell_native(v) for v in row)
        for row in session._df.iloc[:n_rows].itertuples(index=False, name=None)
    ]
    session._log.info("[session] get_data_preview: %d/%d rows", len(rows), n_total)
    return {
        "columns": columns,
        "rows": rows,
        "n_total": n_total,
        "truncated": n_total > len(rows),
    }


def _is_non_01_binary(st: SessionState) -> bool:
    """Return True for 2-class binary targets whose raw values are not {0, 1}."""
    return len(st.target_classes) == 2 and set(st.target_classes) != {0, 1}


def _coerce_target_series(session: Session, series: pd.Series) -> pd.Series:
    """Encode binary targets cleanly as int 0/1 while preserving K > 2 raw labels.

    - Binary ``{0, 1}`` targets: preserves exact integer values (bit-for-bit parity).
    - Non-0/1 binary targets (e.g. ``'No'/'Yes'``, ``1/2``): deterministically
      encodes ``target_class -> 1`` and the non-event class ``-> 0`` (DEC-83).
    - Multiclass (``K > 2``): preserves original dtype and labels.
    """
    st = session._state
    if len(st.target_classes) == 2:
        if _is_non_01_binary(st):
            return (series == st.target_class).astype(int)
        return series.astype(int)
    return series


def _translate_y_to_internal(session: Session, y: np.ndarray) -> np.ndarray:
    """Map coerced target labels to canonical internal indices (0 = target_class)."""
    st = session._state
    if st.target_class is None or not st.target_classes:
        raise RuntimeError(
            "[session] _translate_y_to_internal called without target_class/"
            "target_classes in SessionState (fix_spec not executed)"
        )
    if _is_non_01_binary(st):
        return (1 - np.asarray(y, dtype=int)).astype(int)
    order = (st.target_class,) + tuple(
        sorted(c for c in st.target_classes if c != st.target_class)
    )
    mapping = {val: idx for idx, val in enumerate(order)}
    return np.array([mapping[v] for v in np.asarray(y)], dtype=int)


def _population_ok_mask(
    series: pd.Series, ok_values: Sequence[str] | None
) -> np.ndarray:
    """Return a boolean mask of rows whose population value matches ``ok_values``.

    Matches non-null values by their canonical ``str(v)`` representation (matching
    ``describe_population_column``), and for numeric columns also treats
    equivalent finite integer representations (e.g., ``1`` and ``1.0``) as equal
    so ``int64`` / ``float64`` columns align cleanly across training and OOT.
    Missing values (``NaN`` / ``pd.NA``) are always ``False``.
    """
    n = len(series)
    if n == 0 or not ok_values:
        return np.zeros(n, dtype=bool)

    ok_set: set[str] = {str(v) for v in ok_values}
    notna_mask = series.notna().to_numpy(dtype=bool)
    if not notna_mask.any():
        return np.zeros(n, dtype=bool)

    base_dtype = (
        series.dtype.categories.dtype
        if isinstance(series.dtype, pd.CategoricalDtype)
        else series.dtype
    )
    is_numeric = bool(pd.api.types.is_numeric_dtype(base_dtype)) and not bool(
        pd.api.types.is_bool_dtype(base_dtype)
    )

    if is_numeric:
        ok_int_vals: set[int] = set()
        for token in ok_set:
            try:
                ok_int_vals.add(int(token))
                continue
            except ValueError:
                pass
            try:
                fval = float(token)
            except ValueError:
                continue
            if math.isfinite(fval) and fval.is_integer():
                ok_int_vals.add(int(fval))

        matched_vals: list[object] = []
        for u in pd.unique(series.dropna()):
            if str(u) in ok_set:
                matched_vals.append(u)
                continue
            if not ok_int_vals:
                continue
            if isinstance(u, (int, np.integer)) and not isinstance(
                u, (bool, np.bool_)
            ):
                if int(u) in ok_int_vals:
                    matched_vals.append(u)
            elif isinstance(u, (float, np.floating)):
                fu = float(u)
                if (
                    math.isfinite(fu)
                    and fu.is_integer()
                    and int(fu) in ok_int_vals
                ):
                    matched_vals.append(u)

        if not matched_vals:
            return np.zeros(n, dtype=bool)
        raw_match = series.isin(matched_vals).fillna(False).to_numpy(dtype=bool)
        return notna_mask & raw_match

    # Non-numeric columns preserve exact string matching (no int/float coercion).
    if isinstance(series.dtype, pd.StringDtype) or (
        isinstance(series.dtype, pd.CategoricalDtype)
        and all(isinstance(c, str) for c in series.dtype.categories)
    ):
        raw_match = series.isin(ok_set).fillna(False).to_numpy(dtype=bool)
        return notna_mask & raw_match

    uniques = pd.unique(series.dropna())
    if all(isinstance(u, str) for u in uniques):
        raw_match = series.isin(ok_set).fillna(False).to_numpy(dtype=bool)
        return notna_mask & raw_match

    return np.fromiter(
        (
            bool(ok) and (str(val) in ok_set)
            for ok, val in zip(notna_mask, series.tolist())
        ),
        dtype=bool,
        count=n,
    )


def _population_ok_indices(session: Session) -> np.ndarray:
    """Return positional row indices passing the declared population filter."""
    if session._df is None:
        raise RuntimeError("[session] _population_ok_indices called without dataset")
    if session._pop_col is None:
        return np.arange(len(session._df))
    mask = _population_ok_mask(
        session._df[session._pop_col], session._pop_ok_values
    )
    return np.flatnonzero(mask)


def _normalize_priors(
    priors: str | Sequence[float] | Mapping[object, float] | None,
    *,
    ordered_classes: tuple[object, ...],
    class_labels: Mapping[object, str],
) -> tuple[str, tuple[float, ...]]:
    """Validate and normalize class priors into (priors_mode, priors_vector)."""
    if priors is None:
        return "training", ()
    if isinstance(priors, str):
        norm = priors.strip().lower()
        if norm == "training":
            return "training", ()
        if norm == "equal":
            return "equal", ()
        raise ValueError(
            f"[session] invalid priors mode: {priors!r} "
            "(valid: 'training', 'equal', or custom probabilities)"
        )

    k_classes = len(ordered_classes)
    raw_vals: list[object]
    if isinstance(priors, Mapping):
        obs_set = set(ordered_classes)
        key_set = set(priors.keys())
        if key_set == obs_set:
            raw_vals = [priors[c] for c in ordered_classes]
        else:
            label_values = [class_labels[c] for c in ordered_classes]
            if len(set(label_values)) == k_classes and key_set == set(label_values):
                raw_vals = [priors[class_labels[c]] for c in ordered_classes]
            else:
                raise ValueError(
                    "[session] priors mapping keys must cover all observed target "
                    f"classes {ordered_classes!r} (received {sorted(key_set, key=repr)!r})"
                )
    elif not isinstance(priors, (str, bytes)) and isinstance(priors, Sequence):
        if len(priors) != k_classes:
            raise ValueError(
                f"[session] priors sequence length ({len(priors)}) must match "
                f"number of target classes ({k_classes})"
            )
        raw_vals = list(priors)
    else:
        raise TypeError(
            "[session] priors must be 'training', 'equal', a sequence of floats, "
            "or a mapping of class -> float"
        )

    parsed: list[float] = []
    for idx, val in enumerate(raw_vals):
        if (
            isinstance(val, (bool, np.bool_))
            or not isinstance(val, (int, float, np.integer, np.floating))
        ):
            raise ValueError(
                f"[session] priors[{idx}] must be a finite float (received {val!r})"
            )
        fval = float(val)
        if not math.isfinite(fval):
            raise ValueError(
                f"[session] priors[{idx}] must be finite (received {val!r})"
            )
        if fval <= 0.0:
            raise ValueError(
                f"[session] priors[{idx}] must be strictly positive (received {fval})"
            )
        parsed.append(fval)

    total = math.fsum(parsed)
    if abs(total - 1.0) > 1e-9:
        raise ValueError(
            f"[session] custom priors must sum to 1.0 +/- 1e-9 (sum={total:.12g})"
        )
    return "custom", tuple(parsed)


def fix_spec(
    session: Session,
    target: str,
    spec: dict[str, PredictorType] | None = None,
    *,
    predictors: Sequence[str] | None = None,
    target_class: int | str,
    class_labels: Mapping[int | str, str],
    weight_col: str | None = None,
    population_col: str | None = None,
    population_ok_values: tuple[str, ...] | None = None,
    cost_matrix: tuple[tuple[float, ...], ...] | None = None,
    intervals: Mapping[str, Sequence[float]] | None = None,
    priors: str | Sequence[float] | Mapping[object, float] | None = "training",
    adjust_priors_by_costs: bool = False,
) -> SessionState:
    """Transition DATA_LOADED -> SPEC_FIXED under strict validate-then-commit."""
    from .session_state import FlowState

    session._require(FlowState.DATA_LOADED, "fix_spec")
    df = session._df
    if df is None:
        raise RuntimeError("[session] fix_spec called without a loaded dataset")

    if target not in df.columns:
        raise ValueError(f"[session] missing target column: {target!r}")
    if not df[target].notna().all():
        raise ValueError(f"[session] target {target!r} contains NaN")
    if pd.api.types.is_bool_dtype(df[target]):
        raise ValueError(
            f"[session] target {target!r} cannot be boolean; "
            "encode as strings or 0/1"
        )
    raw_uniques = [_cell_native(v) for v in pd.unique(df[target].dropna())]
    try:
        values = sorted(raw_uniques)
    except TypeError:
        raise ValueError(
            f"[session] target {target!r} contains mutually incomparable "
            f"mixed types: {raw_uniques!r}"
        ) from None
    if len(values) < 2:
        raise ValueError(
            f"[session] constant target {target!r}: {len(values)} class(es)"
        )
    if isinstance(target_class, (bool, np.bool_)):
        raise ValueError(
            f"[session] target_class cannot be boolean: {target_class!r}"
        )
    if target_class not in values:
        raise ValueError(
            f"[session] target_class {target_class!r} not in observed classes: "
            f"{values!r}"
        )
    if not isinstance(class_labels, Mapping):
        raise TypeError("[session] class_labels must be a Mapping")
    keys = set(class_labels.keys())
    missing_keys = sorted(set(values) - keys)
    if missing_keys:
        raise ValueError(
            f"[session] class_labels does not cover observed classes; "
            f"missing: {missing_keys!r}"
        )
    extra_keys = sorted(keys - set(values))
    if extra_keys:
        raise ValueError(
            f"[session] class_labels contains unobserved keys: {extra_keys!r}"
        )
    for k, v in class_labels.items():
        if not isinstance(v, str) or not v:
            raise ValueError(
                f"[session] class_labels[{k!r}] must be a non-empty string"
            )
    labels = list(class_labels.values())
    if len(set(labels)) != len(labels):
        session._log.warning(
            "[session] class_labels contains duplicate labels: %r", labels
        )

    spec_was_inferred = spec is None
    resolved_spec = (
        infer_spec(df, target, session._log) if spec is None else dict(spec)
    )
    if predictors is not None:
        sel = {str(p) for p in predictors}
        if target in sel:
            raise ValueError(
                f"[session] target {target!r} cannot be listed as a predictor"
            )
        missing_preds = sorted(sel - set(resolved_spec))
        if missing_preds:
            raise ValueError(
                f"[session] predictors missing from dataset: {missing_preds!r}"
            )
        resolved_spec = {k: v for k, v in resolved_spec.items() if k in sel}
    if not resolved_spec:
        raise ValueError("[session] empty spec")

    if (
        weight_col is not None
        and population_col is not None
        and weight_col == population_col
    ):
        raise ValueError(
            f"[session] weight_col and population_col cannot be the same column: "
            f"{weight_col!r}"
        )

    # Validate sample weight column in locals before mutating caches.
    new_w_col: str | None = None
    if weight_col is not None:
        if weight_col not in df.columns:
            raise ValueError(
                f"[session] weight_col missing from dataset: {weight_col!r}"
            )
        if weight_col == target:
            raise ValueError(
                f"[session] weight_col {weight_col!r} cannot be the target"
            )
        if predictors is not None:
            if weight_col in {str(p) for p in predictors}:
                raise ValueError(
                    f"[session] weight_col {weight_col!r}: weight column cannot "
                    f"be a predictor"
                )
        else:
            if not spec_was_inferred and weight_col in resolved_spec:
                raise ValueError(
                    f"[session] weight_col {weight_col!r}: weight column cannot "
                    f"be a predictor"
                )
            if spec_was_inferred:
                resolved_spec.pop(weight_col, None)
        col_w = df[weight_col]
        if pd.api.types.is_bool_dtype(col_w) or not pd.api.types.is_numeric_dtype(
            col_w
        ):
            raise ValueError(
                f"[session] weight_col {weight_col!r} must be numeric (int or "
                f"float); observed dtype: {col_w.dtype}"
            )
        if col_w.isna().any():
            raise ValueError(f"[session] weight_col {weight_col!r} contains NaN")
        wvals = col_w.to_numpy(dtype=float)
        if not np.isfinite(wvals).all():
            raise ValueError(
                f"[session] weight_col {weight_col!r} contains non-finite values"
            )
        if not (wvals > 0).all():
            n_bad = int((wvals <= 0).sum())
            first_bad = int(np.flatnonzero(wvals <= 0)[0])
            raise ValueError(
                f"[session] weight_col {weight_col!r}: {n_bad} value(s) <= 0 "
                f"(first at row {first_bad}); weights must be strictly positive"
            )
        new_w_col = weight_col

    # Validate population filter column in locals before mutating caches.
    new_pop_col: str | None = None
    new_pop_ok_values: tuple[str, ...] | None = None
    if population_col is None:
        if population_ok_values:
            raise ValueError(
                "[session] population_ok_values requires population_col "
                "(cannot declare whitelist without column)"
            )
    else:
        if population_col not in df.columns:
            raise ValueError(
                f"[session] population_col missing from dataset: {population_col!r}"
            )
        if population_col == target:
            raise ValueError(
                f"[session] population_col {population_col!r} cannot be the target"
            )
        if predictors is not None:
            if population_col in {str(p) for p in predictors}:
                raise ValueError(
                    f"[session] population_col {population_col!r}: population "
                    f"column cannot be a predictor"
                )
        else:
            if not spec_was_inferred and population_col in resolved_spec:
                raise ValueError(
                    f"[session] population_col {population_col!r}: population "
                    f"column cannot be a predictor"
                )
            if spec_was_inferred:
                resolved_spec.pop(population_col, None)
        if population_ok_values is None or len(population_ok_values) == 0:
            raise ValueError(
                "[session] population_col declared with empty population_ok_values; "
                "a non-empty whitelist of OK values is required"
            )
        for v in population_ok_values:
            if not isinstance(v, str) or not v:
                raise ValueError(
                    f"[session] population_ok_values must contain non-empty "
                    f"strings; received {v!r}"
                )
        col_p = df[population_col]
        if col_p.isna().any():
            first_nan = int(np.flatnonzero(col_p.isna().to_numpy())[0])
            raise ValueError(
                f"[session] population_col {population_col!r} contains NaN "
                f"(first row: {first_nan}); encode missing values as a string "
                f"in the CSV"
            )
        ok_mask = _population_ok_mask(col_p, population_ok_values)
        k_full = len(pd.unique(df[target].dropna()))
        k_ok = len(pd.unique(df.loc[ok_mask, target].dropna()))
        classes_full = set(pd.unique(df[target].dropna()))
        classes_ok = set(pd.unique(df.loc[ok_mask, target].dropna()))
        lost_classes = sorted(classes_full - classes_ok)
        for c in lost_classes:
            n_c = int((df[target] == c).sum())
            session._log.warning(
                "[session] class %r (n=%d in full dataset) disappears after "
                "population filter (K_ok=%d)",
                c,
                n_c,
                k_ok,
            )
        if k_ok < 2:
            raise ValueError(
                f"[session] population filter leaves K_ok={k_ok} target classes "
                f"(full dataset: K={k_full}); >= 2 classes are required to train"
            )
        new_pop_col = population_col
        new_pop_ok_values = tuple(population_ok_values)

    if not resolved_spec:
        raise ValueError("[session] empty spec")

    # Validate cost_matrix (K x K, finite >= 0, zero diagonal, >= 1 positive off-diagonal).
    normalized_cost_matrix: tuple[tuple[float, ...], ...] = ()
    has_cost_matrix = (
        cost_matrix is not None and np.asarray(cost_matrix, dtype=object).size > 0
    )
    if has_cost_matrix:
        cm_rows = list(cost_matrix)  # type: ignore[arg-type]
        n_classes = len(class_labels)
        if len(cm_rows) != n_classes or any(
            len(row) != n_classes for row in cm_rows
        ):
            raise ValueError(
                f"[session] cost_matrix must be {n_classes}x{n_classes} "
                f"(K = number of target classes); received shape "
                f"{len(cm_rows)}x{[len(r) for r in cm_rows]}"
            )
        has_positive_off_diag = False
        for i, row in enumerate(cm_rows):
            for j, v in enumerate(row):
                if (
                    isinstance(v, (bool, np.bool_))
                    or not isinstance(v, (int, float, np.integer, np.floating))
                    or not np.isfinite(v)
                ):
                    raise ValueError(
                        f"[session] cost_matrix[{i}][{j}] is not a finite float: "
                        f"{v!r}"
                    )
                fv = float(v)
                if fv < 0.0:
                    raise ValueError(
                        f"[session] cost_matrix[{i}][{j}] is negative: {fv}"
                    )
                if i == j and fv != 0.0:
                    raise ValueError(
                        f"[session] cost_matrix[{i}][{i}] must be 0 "
                        f"(fixed diagonal); received: {fv}"
                    )
                if i != j and fv > 0.0:
                    has_positive_off_diag = True
        if not has_positive_off_diag:
            raise ValueError(
                "[session] cost_matrix must contain at least one strictly "
                "positive off-diagonal misclassification cost"
            )
        normalized_cost_matrix = tuple(
            tuple(float(v) for v in row) for row in cost_matrix
        )

    # Validate class priors and adjust_priors_by_costs (DEC-68).
    if not isinstance(adjust_priors_by_costs, bool):
        raise ValueError(
            "[session] adjust_priors_by_costs must be a boolean "
            f"(received {adjust_priors_by_costs!r})"
        )
    ordered_classes = (target_class,) + tuple(c for c in values if c != target_class)
    priors_mode, priors_vector = _normalize_priors(
        priors,
        ordered_classes=ordered_classes,
        class_labels=class_labels,
    )
    if (
        adjust_priors_by_costs
        and normalized_cost_matrix
        and not _is_uniform_cost_matrix(normalized_cost_matrix)
    ):
        for row_idx, row in enumerate(normalized_cost_matrix):
            if math.fsum(row) <= 0.0:
                raise ValueError(
                    f"[session] adjust_priors_by_costs=True requires strictly "
                    f"positive row sum C({row_idx}) > 0 in cost_matrix"
                )

    # Validate opt-in custom CHAID intervals before commit (EXT-03 / REM-07).
    new_custom_intervals: dict[str, tuple[float, ...]] | None = None
    if intervals is not None:
        validated_intervals = validate_custom_intervals(intervals)
        for col_name in validated_intervals:
            if col_name not in resolved_spec:
                raise ValueError(
                    f"[session] intervals column {col_name!r} is not in resolved spec"
                )
            if resolved_spec[col_name] != PredictorType.CONTINUOUS:
                raise ValueError(
                    f"[session] intervals column {col_name!r} must be CONTINUOUS "
                    f"(got {resolved_spec[col_name].name})"
                )
        if validated_intervals:
            new_custom_intervals = validated_intervals

    # Prepare commit payload locally before mutating instance caches.
    spec_tuple = tuple(resolved_spec.items())
    class_labels_tuple = tuple(sorted(class_labels.items()))
    session._class_labels_order = tuple(class_labels.keys())
    target_classes_tuple = tuple(values)
    evento = f"fix_spec:{target}|predictors={len(resolved_spec)}"
    if new_w_col is not None:
        evento += f"|weight_col={new_w_col}"
    if new_pop_col is not None:
        evento += (
            f"|population_col={new_pop_col},ok={len(new_pop_ok_values or ())}"
        )

    session._w_col = new_w_col
    session._pop_col = new_pop_col
    session._pop_ok_values = new_pop_ok_values
    session._custom_intervals = new_custom_intervals
    session._last_train_engine = None
    session._auto_prune_report = None
    session._clear_univariate_catalog()
    return session._commit(
        FlowState.SPEC_FIXED,
        evento=evento,
        target=target,
        target_classes=target_classes_tuple,
        target_class=target_class,
        class_labels=class_labels_tuple,
        spec=spec_tuple,
        population_col=new_pop_col,
        population_ok_values=new_pop_ok_values or (),
        cost_matrix=normalized_cost_matrix,
        priors_mode=priors_mode,
        priors_vector=priors_vector,
        adjust_priors_by_costs=adjust_priors_by_costs,
    )
