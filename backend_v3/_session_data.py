"""Dataset ingestion, read-only profiling, and specification helpers for Session.

Internal delegate module for ``backend_v3.session_state.Session`` (BR-06 / DEC-39).
All mutating helpers enforce a validate-then-commit protocol (MAY-02): every
precondition is validated in local variables before updating instance caches or
calling ``session._commit(...)``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from .chaid_engine import validate_custom_intervals
from .profiling import _infer_column, infer_spec
from .types import PredictorType

if TYPE_CHECKING:
    from .session_state import Session, SessionState


def load_dataset(session: Session, csv_path: str) -> SessionState:
    """Transition EMPTY -> DATA_LOADED by reading a CSV in read-only mode."""
    from .session_state import FlowState

    session._require(FlowState.EMPTY, "load_dataset")
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(f"[session] dataset not found: {csv_path}")
    df = pd.read_csv(csv_path)
    if df.shape[0] == 0 or df.shape[1] == 0:
        raise ValueError(f"[session] empty dataset: shape={df.shape}")
    evento = (
        f"load_dataset:{os.path.basename(csv_path)}"
        f"|filas={df.shape[0]}|cols={df.shape[1]}"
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


def _coerce_target_series(session: Session, series: pd.Series) -> pd.Series:
    """Preserve integer dtype for binary {0, 1} targets and original dtype for K > 2."""
    if len(session._state.target_classes) == 2:
        return series.astype(int)
    return series


def _translate_y_to_internal(session: Session, y: np.ndarray) -> np.ndarray:
    """Map raw CSV target labels to canonical internal indices (0..K-1) for K > 2."""
    st = session._state
    if st.target_class is None or not st.target_classes:
        raise RuntimeError(
            "[session] _translate_y_to_internal called without target_class/"
            "target_classes in SessionState (fix_spec not executed)"
        )
    order = (st.target_class,) + tuple(
        sorted(c for c in st.target_classes if c != st.target_class)
    )
    mapping = {val: idx for idx, val in enumerate(order)}
    return np.array([mapping[v] for v in np.asarray(y)], dtype=int)


def _population_ok_indices(session: Session) -> np.ndarray:
    """Return positional row indices passing the declared population filter."""
    if session._df is None:
        raise RuntimeError("[session] _population_ok_indices called without dataset")
    if session._pop_col is None:
        return np.arange(len(session._df))
    mask = (
        session._df[session._pop_col]
        .isin(session._pop_ok_values or ())
        .to_numpy()
    )
    return np.flatnonzero(mask)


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
    values = sorted(pd.unique(df[target].dropna()))
    if len(values) < 2:
        raise ValueError(
            f"[session] constant target {target!r}: {len(values)} class(es)"
        )
    if len(values) == 2 and set(values) != {0, 1}:
        raise ValueError(
            f"[session] binary target {target!r} must be encoded 0/1 (event=1); "
            f"recode before loading. Observed values: {values!r}"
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
        ok_mask = col_p.isin(population_ok_values).to_numpy()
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

    # Validate cost_matrix (N x N, finite >= 0, zero diagonal) before commit.
    normalized_cost_matrix: tuple[tuple[float, ...], ...] = ()
    if cost_matrix:
        n_classes = len(class_labels)
        if len(cost_matrix) != n_classes or any(
            len(row) != n_classes for row in cost_matrix
        ):
            raise ValueError(
                f"[session] cost_matrix must be {n_classes}x{n_classes} "
                f"(N = number of target classes); received shape "
                f"{len(cost_matrix)}x{[len(r) for r in cost_matrix]}"
            )
        for i, row in enumerate(cost_matrix):
            for j, v in enumerate(row):
                if (
                    isinstance(v, bool)
                    or not isinstance(v, (int, float))
                    or not np.isfinite(v)
                ):
                    raise ValueError(
                        f"[session] cost_matrix[{i}][{j}] is not a finite float: "
                        f"{v!r}"
                    )
                if v < 0:
                    raise ValueError(
                        f"[session] cost_matrix[{i}][{j}] is negative: {v}"
                    )
                if i == j and v != 0:
                    raise ValueError(
                        f"[session] cost_matrix[{i}][{i}] must be 0 "
                        f"(fixed diagonal); received: {v}"
                    )
        normalized_cost_matrix = tuple(
            tuple(float(v) for v in row) for row in cost_matrix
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
    target_classes_tuple = tuple(values)
    evento = f"fix_spec:{target}|predictores={len(resolved_spec)}"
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
    )
