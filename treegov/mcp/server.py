"""MCP server implementation for TreeGov (Phase 5.0.b).

Glue code that binds the headless treegov.core.Session to the official
Model Context Protocol SDK. The server uses stdio transport, keeping
all data on the local machine.
"""

from __future__ import annotations

import json
import logging
import math
import os
import tempfile
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from mcp.server.fastmcp import FastMCP
from pydantic import StrictInt

from treegov.core._io_tabular import (
    SUPPORTED_BATCH_OUTPUT_SUFFIXES,
    SUPPORTED_TABULAR_SUFFIXES,
)
from treegov.core.session_state import Session, SessionState
from treegov.core.tree_builder import BASEL_PD_FLOOR_MIN, classify_governance_mode
from treegov.core.types import TargetType
from treegov.mcp.dto import _jsonable

logger = logging.getLogger(__name__)

# The MCP process maintains a single in-memory session guarded by an RLock.
_session: Session | None = None
_session_lock = threading.RLock()


def _get_session() -> Session:
    global _session
    with _session_lock:
        if _session is None:
            _session = Session()
        return _session


def _get_allowed_root() -> Path:
    """Resolve the authorized directory for tabular file access (TREEGOV_MCP_ROOT or CWD)."""
    env_val = os.environ.get("TREEGOV_MCP_ROOT", "").strip()
    if env_val:
        root = Path(env_val).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            raise ValueError(
                "[mcp] TREEGOV_MCP_ROOT is not a valid directory"
            )
        return root
    return Path.cwd().resolve()


def _resolve_tabular_path(
    raw_path: str,
    *,
    must_exist: bool,
    forbid_existing: bool = False,
    allowed_suffixes: tuple[str, ...] = SUPPORTED_TABULAR_SUFFIXES,
) -> Path:
    """Validate and confine a Group 1 tabular path strictly within the authorized root."""
    if (
        not isinstance(raw_path, str)
        or not raw_path.strip()
        or "\x00" in raw_path
        or "\r" in raw_path
        or "\n" in raw_path
    ):
        raise ValueError("[mcp] invalid file path")

    allowed_root = _get_allowed_root()
    candidate = Path(raw_path).expanduser()
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        resolved = (allowed_root / candidate).resolve()

    try:
        resolved.relative_to(allowed_root)
    except ValueError as exc:
        raise ValueError(
            f"[mcp] path outside authorized root: {raw_path!r}"
        ) from exc

    name_lower = resolved.name.lower()
    if name_lower.endswith(".csv.gz"):
        suffix_allowed = ".csv.gz" in allowed_suffixes
    else:
        suffix_allowed = (
            resolved.suffix.lower() in allowed_suffixes
            and resolved.suffix.lower() != ".csv.gz"
        )
    if not suffix_allowed:
        allowed_str = ", ".join(allowed_suffixes)
        raise ValueError(
            f"[mcp] unsupported tabular file extension for {raw_path!r} "
            f"(allowed: {allowed_str})"
        )

    if must_exist and not (resolved.exists() and resolved.is_file()):
        raise ValueError(f"[mcp] tabular file does not exist: {raw_path!r}")

    if forbid_existing:
        if not (resolved.parent.exists() and resolved.parent.is_dir()):
            raise ValueError(
                f"[mcp] output directory does not exist: {raw_path!r}"
            )
        if resolved.exists():
            raise ValueError(
                "[mcp] output file already exists; overwrite is blocked by security policy"
            )

    return resolved


def _atomic_write_utf8(target: Path, content: str) -> int:
    """Write UTF-8 text (no BOM, LF) atomically via temp file + os.replace."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    encoded = normalized.encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(encoded)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return len(encoded)


def _resolve_output_path(
    raw_path: str,
    *,
    allowed_suffixes: tuple[str, ...],
    forbid_existing: bool = True,
) -> Path:
    """Validate and confine an export output path strictly within the authorized root."""
    if (
        not isinstance(raw_path, str)
        or not raw_path.strip()
        or "\x00" in raw_path
        or "\r" in raw_path
        or "\n" in raw_path
    ):
        raise ValueError("[mcp] invalid output file path")

    allowed_root = _get_allowed_root()
    candidate = Path(raw_path).expanduser()
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        resolved = (allowed_root / candidate).resolve()

    try:
        resolved.relative_to(allowed_root)
    except ValueError as exc:
        raise ValueError(
            f"[mcp] output path outside authorized root: {raw_path!r}"
        ) from exc

    if resolved.suffix.lower() not in allowed_suffixes:
        raise ValueError(
            f"[mcp] unsupported output file extension {resolved.suffix!r} "
            f"(allowed: {allowed_suffixes!r})"
        )

    if not (resolved.parent.exists() and resolved.parent.is_dir()):
        raise ValueError(
            f"[mcp] output directory does not exist: {raw_path!r}"
        )

    if forbid_existing and resolved.exists():
        raise ValueError(
            "[mcp] output file already exists; overwrite is blocked by security policy"
        )

    return resolved


def _validate_int(
    name: str,
    value: Any,
    *,
    min_val: int | None = None,
    max_val: int | None = None,
) -> int:
    """Validate an integer parameter, rejecting booleans and out-of-range values."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, np.integer)
    ):
        raise ValueError(
            f"[mcp] {name} must be an integer (received: {value!r})"
        )
    ival = int(value)
    if min_val is not None and ival < min_val:
        raise ValueError(
            f"[mcp] {name} must be >= {min_val} (received: {ival})"
        )
    if max_val is not None and ival > max_val:
        raise ValueError(
            f"[mcp] {name} must be <= {max_val} (received: {ival})"
        )
    return ival


def _validate_float(
    name: str,
    value: Any,
    *,
    min_val: float | None = None,
    max_val: float | None = None,
    strict_min: bool = False,
    strict_max: bool = False,
) -> float:
    """Validate a finite numeric parameter, rejecting booleans and NaN/Inf."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise ValueError(
            f"[mcp] {name} must be a finite number (received: {value!r})"
        )
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(
            f"[mcp] {name} must be a finite number (received: {value!r})"
        )
    if min_val is not None:
        if strict_min and not (fval > min_val):
            raise ValueError(
                f"[mcp] {name} must be > {min_val} (received: {fval})"
            )
        if not strict_min and not (fval >= min_val):
            raise ValueError(
                f"[mcp] {name} must be >= {min_val} (received: {fval})"
            )
    if max_val is not None:
        if strict_max and not (fval < max_val):
            raise ValueError(
                f"[mcp] {name} must be < {max_val} (received: {fval})"
            )
        if not strict_max and not (fval <= max_val):
            raise ValueError(
                f"[mcp] {name} must be <= {max_val} (received: {fval})"
            )
    return fval


def _coerce_target_value(raw_val: Any, observed: list[Any]) -> Any:
    """Coerce a JSON-serialized class value against observed target classes.

    - Rejects booleans when the observed target classes are not boolean.
    - Preserves exact matches (including string classes such as ``"01"``).
    - Coerces canonical string representations (e.g. ``"1"``, ``"-1"``) only
      when matching a unique observed non-bool integer class; avoids crashing
      on Unicode digits such as ``"²"`` and refuses silent coercion of ``"01"``
      into ``1``.
    - Returns ``raw_val`` unchanged if unmatched so ``Session.fix_spec`` emits
      its standard diagnostic ``ValueError``.
    """
    norm_obs: list[Any] = []
    for val in observed:
        if isinstance(val, (bool, np.bool_)):
            norm_obs.append(bool(val))
        elif isinstance(val, (int, np.integer)):
            norm_obs.append(int(val))
        else:
            norm_obs.append(val)

    has_bool_obs = any(isinstance(val, bool) for val in norm_obs)
    if isinstance(raw_val, (bool, np.bool_)) and not has_bool_obs:
        raise ValueError(
            f"[mcp] boolean value is not allowed as a target class: {raw_val!r}"
        )

    raw_is_bool = isinstance(raw_val, (bool, np.bool_))
    for val in norm_obs:
        val_is_bool = isinstance(val, bool)
        if raw_is_bool != val_is_bool:
            continue
        if isinstance(raw_val, str) != isinstance(val, str):
            continue
        if raw_val == val:
            return val

    if isinstance(raw_val, str):
        int_matches = [
            val
            for val in norm_obs
            if isinstance(val, int)
            and not isinstance(val, bool)
            and str(int(val)) == raw_val
        ]
        if len(int_matches) == 1:
            return int_matches[0]

    return raw_val


def _sanitize_session_state(state: SessionState) -> dict:
    """Convert SessionState to a compact JSON-safe dict without index arrays (DEC-83).

    Replaces potentially multi-megabyte raw ``train_idx``, ``test_idx``, and
    ``cv_folds`` arrays with compact scalar counts (``n_train``, ``n_test``,
    ``n_cv_folds``) so MCP tool responses remain bounded on large portfolios.
    """
    out = _jsonable(state)
    out["n_train"] = None if state.train_idx is None else len(state.train_idx)
    out["n_test"] = None if state.test_idx is None else len(state.test_idx)
    out["n_cv_folds"] = len(state.cv_folds) if state.cv_folds else 0
    out.pop("train_idx", None)
    out.pop("test_idx", None)
    out.pop("cv_folds", None)
    return out


app = FastMCP("TreeGov")

# --- Group A: State and dataset inspection ---


@app.tool()
def list_engines() -> list[dict]:
    """Return JSON-safe descriptors and capabilities for all registered white-box engines.

    Note: ``supported_target_types`` reflects mathematical engine capabilities,
    whereas ``session_supported_target_types`` lists the target types supported
    by ``Session`` and MCP tools in v1.0 (``['BINARY', 'CATEGORICAL']``).
    """
    with _session_lock:
        return _jsonable(_get_session().list_engines())


@app.tool()
def get_session_state() -> dict:
    """Current FlowState and a summary of the session."""
    with _session_lock:
        return _sanitize_session_state(_get_session().state)


@app.tool()
def reset_session() -> dict:
    """Reset the session completely to EMPTY, clearing the dataset and all caches."""
    with _session_lock:
        return _sanitize_session_state(_get_session().reset_session())


@app.tool()
def load_dataset(csv_path: str) -> dict:
    """Load a local tabular dataset (.csv, .csv.gz, .tsv, .txt, .xlsx, .parquet, .feather)."""
    resolved = _resolve_tabular_path(csv_path, must_exist=True)
    with _session_lock:
        return _sanitize_session_state(_get_session().load_dataset(str(resolved)))


@app.tool()
def describe_dataset() -> dict:
    """Profile columns and inferred types."""
    with _session_lock:
        cols, types = _get_session().describe_dataset()
        return _jsonable({"columns": cols, "types": types})


@app.tool()
def describe_all_variables(
    max_categories: StrictInt = 200,
    promote_target: bool = False,
) -> list[dict]:
    """Return read-only profiling metadata for every column in the loaded dataset."""
    max_categories = _validate_int(
        "max_categories", max_categories, min_val=1, max_val=1000
    )
    if not isinstance(promote_target, bool):
        raise ValueError(
            f"[mcp] promote_target must be a boolean (received: {promote_target!r})"
        )
    with _session_lock:
        return _jsonable(
            _get_session().describe_all_variables(
                max_categories=max_categories,
                promote_target=promote_target,
            )
        )


@app.tool()
def get_data_preview(n_rows: StrictInt = 50) -> dict:
    """Raw JSON-native preview of the CSV."""
    n_rows = _validate_int("n_rows", n_rows, min_val=1, max_val=5000)
    with _session_lock:
        return _jsonable(_get_session().get_data_preview(n_rows))


@app.tool()
def describe_target(target: str) -> dict:
    """Distribution of a candidate target column."""
    with _session_lock:
        return _jsonable(_get_session().describe_target(target))


@app.tool()
def describe_weight_column(col: str) -> dict:
    """Validate a sample-weight column."""
    with _session_lock:
        return _jsonable(_get_session().describe_weight_column(col))


@app.tool()
def describe_population_column(col: str) -> dict:
    """Validate a population-filter column."""
    with _session_lock:
        return _jsonable(_get_session().describe_population_column(col))


# --- Group B: Specification and partitioning ---


@app.tool()
def fix_spec(
    target: str,
    target_class: StrictInt | str,
    class_labels: dict[str, str],
    predictors: list[str] | None = None,
    weight_col: str | None = None,
    population_col: str | None = None,
    population_ok_values: list[str] | None = None,
    cost_matrix: list[list[float]] | None = None,
    priors: str | list[float] | dict[str, float] | None = None,
    adjust_priors_by_costs: bool = False,
) -> dict:
    """Fix target, class labels, predictors, weights, population, costs, and priors."""
    if not isinstance(class_labels, Mapping):
        raise ValueError("[mcp] class_labels must be a dictionary")
    for k_raw, v_raw in class_labels.items():
        if isinstance(k_raw, str):
            _reject_lone_surrogates(k_raw, "class_labels key")
        if isinstance(v_raw, str):
            _reject_lone_surrogates(v_raw, f"class_labels[{k_raw!r}]")
    if population_ok_values is not None and len(population_ok_values) == 0:
        raise ValueError(
            "[mcp] population_ok_values cannot be an empty list"
        )
    if not isinstance(adjust_priors_by_costs, bool):
        raise ValueError(
            "[mcp] adjust_priors_by_costs must be a boolean "
            f"(received: {adjust_priors_by_costs!r})"
        )
    p_ok = (
        tuple(population_ok_values)
        if population_ok_values is not None
        else None
    )
    cost = tuple(tuple(row) for row in cost_matrix) if cost_matrix else ()

    with _session_lock:
        session = _get_session()
        try:
            observed = list(session.describe_target(target).keys())
        except (RuntimeError, ValueError):
            observed = []

        parsed_labels: dict[Any, str] = {}
        for k, v in class_labels.items():
            coerced_k = _coerce_target_value(k, observed)
            if coerced_k in parsed_labels:
                raise ValueError(
                    "[mcp] duplicate keys in class_labels after normalization"
                )
            parsed_labels[coerced_k] = v

        parsed_tc = _coerce_target_value(target_class, observed)

        parsed_priors: Any = priors
        if isinstance(priors, Mapping):
            coerced_priors: dict[Any, float] = {}
            for k, v in priors.items():
                coerced_k = _coerce_target_value(k, observed)
                if coerced_k in coerced_priors:
                    raise ValueError(
                        "[mcp] duplicate keys in priors mapping after normalization"
                    )
                coerced_priors[coerced_k] = _validate_float(
                    f"priors[{k!r}]", v, min_val=0.0, strict_min=True
                )
            parsed_priors = coerced_priors
        elif isinstance(priors, Sequence) and not isinstance(priors, (str, bytes)):
            parsed_priors = [
                _validate_float(f"priors[{idx}]", val, min_val=0.0, strict_min=True)
                for idx, val in enumerate(priors)
            ]
        elif priors is not None and not isinstance(priors, str):
            raise ValueError(
                "[mcp] priors must be 'training', 'equal', a list of floats, "
                "a mapping, or None"
            )

        return _sanitize_session_state(
            session.fix_spec(
                target=target,
                predictors=predictors,
                target_class=parsed_tc,
                class_labels=parsed_labels,
                weight_col=weight_col,
                population_col=population_col,
                population_ok_values=p_ok,
                cost_matrix=cost,
                priors=parsed_priors if parsed_priors is not None else "training",
                adjust_priors_by_costs=adjust_priors_by_costs,
            )
        )


@app.tool()
def partition(
    train_frac: float = 0.7,
    seed: StrictInt = 42,
    scheme: str = "holdout",
    k: StrictInt = 5,
    stratify_by: str = "count",
) -> dict:
    """Stratified holdout, K-fold CV, or full-dataset (none) partition."""
    if not isinstance(scheme, str):
        raise ValueError(
            f"[mcp] invalid partition scheme: {scheme!r} "
            "(valid: 'holdout', 'cv', 'none')"
        )
    scheme_norm = scheme.strip().lower()
    if scheme_norm not in ("holdout", "cv", "none"):
        raise ValueError(
            f"[mcp] invalid partition scheme: {scheme!r} "
            "(valid: 'holdout', 'cv', 'none')"
        )
    if not isinstance(stratify_by, str) or stratify_by.strip().lower() not in (
        "count",
        "weight",
    ):
        raise ValueError(
            f"[mcp] invalid stratify_by: {stratify_by!r} "
            "(valid: 'count', 'weight')"
        )
    stratify_norm = stratify_by.strip().lower()
    seed = _validate_int("seed", seed)
    if scheme_norm == "holdout":
        train_frac = _validate_float(
            "train_frac",
            train_frac,
            min_val=0.0,
            max_val=1.0,
            strict_min=True,
            strict_max=True,
        )
        with _session_lock:
            return _sanitize_session_state(
                _get_session().partition(
                    train_frac,
                    seed,
                    scheme=scheme_norm,
                    k=k,
                    stratify_by=stratify_norm,
                )
            )
    if scheme_norm == "cv":
        k = _validate_int("k", k, min_val=2, max_val=50)
        with _session_lock:
            return _sanitize_session_state(
                _get_session().partition(
                    train_frac,
                    seed,
                    scheme=scheme_norm,
                    k=k,
                    stratify_by=stratify_norm,
                )
            )
    with _session_lock:
        return _sanitize_session_state(
            _get_session().partition(
                1.0, seed, scheme="none", stratify_by=stratify_norm
            )
        )


@app.tool()
def reset_to_data_loaded() -> dict:
    """Reset session to DATA_LOADED, keeping the CSV cached."""
    with _session_lock:
        return _sanitize_session_state(_get_session().reset_to_data_loaded())


# --- Group C: Training and evaluation ---


def _resolve_mcp_train_args(
    *,
    target_type: str,
    governance_mode: str,
    pd_floor: float | None,
    apply_jeffreys: bool | None,
    min_parent_size: int | None,
    min_child_size: int,
    min_child_weight: float | None,
    engine_params: dict[str, Any] | None,
) -> tuple[
    TargetType,
    float | None,
    bool,
    int | None,
    int,
    float | None,
    dict[str, object] | None,
]:
    """Validate common target_type, governance, stopping, and engine_params inputs."""
    if not isinstance(target_type, str):
        raise ValueError(
            f"[mcp] invalid target_type: {target_type!r} "
            "(valid: 'binary', 'categorical')"
        )
    tt_norm = target_type.strip().lower()
    if tt_norm == "binary":
        tt = TargetType.BINARY
    elif tt_norm == "categorical":
        tt = TargetType.CATEGORICAL
    else:
        raise ValueError(
            f"[mcp] invalid target_type: {target_type!r} "
            "(valid: 'binary', 'categorical')"
        )

    if not isinstance(governance_mode, str):
        raise ValueError(
            f"[mcp] invalid governance_mode: {governance_mode!r} "
            "(valid: 'banking', 'research', 'custom')"
        )
    if apply_jeffreys is not None and not isinstance(apply_jeffreys, bool):
        raise ValueError(
            f"[mcp] apply_jeffreys must be a boolean or None (received: {apply_jeffreys!r})"
        )
    if pd_floor is not None:
        pd_floor = _validate_float(
            "pd_floor",
            pd_floor,
            min_val=0.0,
            max_val=0.5,
            strict_max=True,
        )

    gov_norm = governance_mode.strip().lower()
    if gov_norm == "banking":
        if apply_jeffreys is False:
            raise ValueError(
                "[mcp] BANKING governance_mode requires apply_jeffreys=True "
                "(fail-closed BCBS CRE 32.4)"
            )
        if pd_floor is not None and pd_floor < BASEL_PD_FLOOR_MIN:
            raise ValueError(
                f"[mcp] BANKING governance_mode requires pd_floor >= "
                f"{BASEL_PD_FLOOR_MIN} (received: {pd_floor})"
            )
        resolved_pd_floor: float | None = (
            BASEL_PD_FLOOR_MIN if pd_floor is None else float(pd_floor)
        )
        resolved_jeffreys = True
    elif gov_norm == "research":
        if apply_jeffreys is True or pd_floor is not None:
            raise ValueError(
                "[mcp] RESEARCH governance_mode requires apply_jeffreys=False "
                "and pd_floor=None; use governance_mode='custom' for overrides"
            )
        resolved_pd_floor = None
        resolved_jeffreys = False
    elif gov_norm == "custom":
        if apply_jeffreys is None:
            raise ValueError(
                "[mcp] CUSTOM governance_mode requires explicit apply_jeffreys"
            )
        resolved_mode = classify_governance_mode(apply_jeffreys, pd_floor)
        if resolved_mode != "CUSTOM":
            raise ValueError(
                f"[mcp] CUSTOM governance_mode parameters resolve to "
                f"{resolved_mode}; pass governance_mode={resolved_mode.lower()!r} "
                "explicitly"
            )
        resolved_pd_floor = pd_floor
        resolved_jeffreys = apply_jeffreys
    else:
        raise ValueError(
            f"[mcp] invalid governance_mode: {governance_mode!r} "
            "(valid: 'banking', 'research', 'custom')"
        )

    validated_min_parent: int | None = None
    if min_parent_size is not None:
        validated_min_parent = _validate_int(
            "min_parent_size", min_parent_size, min_val=2
        )
    validated_min_child = _validate_int(
        "min_child_size", min_child_size, min_val=1
    )
    validated_min_weight: float | None = None
    if min_child_weight is not None:
        validated_min_weight = _validate_float(
            "min_child_weight",
            min_child_weight,
            min_val=0.0,
            strict_min=True,
        )
    validated_engine_params: dict[str, object] | None = None
    if engine_params is not None:
        if not isinstance(engine_params, Mapping):
            raise ValueError("[mcp] engine_params must be a dictionary or None")
        validated_engine_params = {}
        for key, val in engine_params.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError(
                    f"[mcp] engine_params keys must be non-empty strings (received: {key!r})"
                )
            validated_engine_params[key] = val

    return (
        tt,
        resolved_pd_floor,
        resolved_jeffreys,
        validated_min_parent,
        validated_min_child,
        validated_min_weight,
        validated_engine_params,
    )


@app.tool()
def train(
    engine: str,
    target_type: str = "binary",
    max_depth: StrictInt = 4,
    min_child_size: StrictInt = 50,
    min_child_weight: float | None = None,
    governance_mode: str = "banking",
    pd_floor: float | None = None,
    apply_jeffreys: bool | None = None,
    min_parent_size: StrictInt | None = None,
    engine_params: dict[str, Any] | None = None,
) -> dict:
    """Train a white-box decision tree on the active partition.

    Call list_engines() for valid engine IDs ('CHAID', 'CHAID_EXHAUSTIVE',
    'CRT', 'QUEST') and engine_params. Valid target_type values: 'binary',
    'categorical'. Valid governance_mode values: 'banking', 'research'.
    """
    (
        tt,
        resolved_pd_floor,
        resolved_jeffreys,
        validated_min_parent,
        validated_min_child,
        validated_min_weight,
        validated_engine_params,
    ) = _resolve_mcp_train_args(
        target_type=target_type,
        governance_mode=governance_mode,
        pd_floor=pd_floor,
        apply_jeffreys=apply_jeffreys,
        min_parent_size=min_parent_size,
        min_child_size=min_child_size,
        min_child_weight=min_child_weight,
        engine_params=engine_params,
    )
    max_depth = _validate_int("max_depth", max_depth, min_val=0, max_val=20)

    with _session_lock:
        return _sanitize_session_state(
            _get_session().train(
                engine=engine,
                target_type=tt,
                max_depth=max_depth,
                min_parent_size=validated_min_parent,
                min_child_size=validated_min_child,
                min_child_weight=validated_min_weight,
                pd_floor=resolved_pd_floor,
                apply_jeffreys=resolved_jeffreys,
                engine_params=validated_engine_params,
            )
        )


@app.tool()
def grow_and_prune(
    engine: str,
    target_type: str = "binary",
    max_depth: StrictInt | None = None,
    min_parent_size: StrictInt | None = None,
    min_child_size: StrictInt = 50,
    min_child_weight: float | None = None,
    governance_mode: str = "banking",
    pd_floor: float | None = None,
    apply_jeffreys: bool | None = None,
    engine_params: dict[str, Any] | None = None,
    se_multiplier: float = 1.0,
) -> dict:
    """Grow a maximal tree and automatically apply Breiman m-SE cost-complexity pruning.

    Call list_engines() for valid engine IDs ('CHAID', 'CHAID_EXHAUSTIVE',
    'CRT', 'QUEST') and engine_params. Valid target_type values: 'binary',
    'categorical'. Valid governance_mode values: 'banking', 'research'.
    """
    (
        tt,
        resolved_pd_floor,
        resolved_jeffreys,
        validated_min_parent,
        validated_min_child,
        validated_min_weight,
        validated_engine_params,
    ) = _resolve_mcp_train_args(
        target_type=target_type,
        governance_mode=governance_mode,
        pd_floor=pd_floor,
        apply_jeffreys=apply_jeffreys,
        min_parent_size=min_parent_size,
        min_child_size=min_child_size,
        min_child_weight=min_child_weight,
        engine_params=engine_params,
    )
    validated_max_depth: int | None = None
    if max_depth is not None:
        validated_max_depth = _validate_int(
            "max_depth", max_depth, min_val=0, max_val=20
        )
    validated_se = _validate_float(
        "se_multiplier", se_multiplier, min_val=0.0, max_val=2.5
    )

    with _session_lock:
        session = _get_session()
        st = session.grow_and_prune(
            engine=engine,
            target_type=tt,
            max_depth=validated_max_depth,
            min_parent_size=validated_min_parent,
            min_child_size=validated_min_child,
            min_child_weight=validated_min_weight,
            pd_floor=resolved_pd_floor,
            apply_jeffreys=resolved_jeffreys,
            engine_params=validated_engine_params,
            se_multiplier=validated_se,
        )
        out = _sanitize_session_state(st)
        out["auto_prune"] = _jsonable(session._auto_prune_report)
        return out


@app.tool()
def evaluate_oos(
    n_groups: StrictInt | None = None,
    unseen_policy: str = "exclude",
) -> dict:
    """Compute OOS metrics (holdout test split or K-fold CV)."""
    if n_groups is not None:
        n_groups = _validate_int("n_groups", n_groups, min_val=3, max_val=100)
    if not isinstance(unseen_policy, str) or unseen_policy not in (
        "exclude",
        "majority",
        "error",
    ):
        raise ValueError(
            f"[mcp] invalid unseen_policy: {unseen_policy!r} "
            "(valid: 'exclude', 'majority', 'error')"
        )
    with _session_lock:
        s = _get_session()
        if n_groups is None:
            n_test = len(s.state.test_idx) if s.state.test_idx else 0
            n_groups = max(3, min(10, n_test // 5))
        result = s.evaluate_oos(
            n_groups=n_groups, unseen_policy=unseen_policy
        )
        if isinstance(result, SessionState):
            return _sanitize_session_state(result)
        return _jsonable(result)


@app.tool()
def get_oos_oot_report() -> dict:
    """Flat DTO of the OOS/OOT report."""
    with _session_lock:
        session = _get_session()
        if session.active_tree is None:
            raise ValueError("[mcp] get_oos_oot_report requires a trained model")
        return _jsonable(session.get_oos_oot_report())


@app.tool()
def get_gains_table(
    partition: str = "oos",
    by: str = "leaf",
    n_buckets: StrictInt = 10,
    tie: str = "preserve",
    seed: StrictInt | None = None,
    hold_training_order: bool = False,
) -> dict:
    """Gains table by leaf or bucket, optionally locked to Training order."""
    n_buckets = _validate_int("n_buckets", n_buckets, min_val=1, max_val=1000)
    if seed is not None:
        seed = _validate_int("seed", seed)
    if not isinstance(hold_training_order, bool):
        raise ValueError(
            f"[mcp] hold_training_order must be a boolean "
            f"(received: {hold_training_order!r})"
        )
    with _session_lock:
        session = _get_session()
        if session.active_tree is None:
            raise ValueError("[mcp] get_gains_table requires a trained model")
        return _jsonable(
            session.get_gains_table(
                partition=partition,
                by=by,
                n_buckets=n_buckets,
                tie=tie,
                seed=seed,
                hold_training_order=hold_training_order,
            )
        )


@app.tool()
def get_classification_matrix(
    partition: str = "oos", threshold: float = 0.5
) -> dict:
    """Classification matrix."""
    threshold = _validate_float(
        "threshold", threshold, min_val=0.0, max_val=1.0
    )
    with _session_lock:
        session = _get_session()
        if session.active_tree is None:
            raise ValueError(
                "[mcp] get_classification_matrix requires a trained model"
            )
        return _jsonable(
            session.get_classification_matrix(
                partition=partition, threshold=threshold
            )
        )


@app.tool()
def get_univariate_trees(
    max_depth: StrictInt = 3,
    predictors: list[str] | None = None,
) -> list:
    """Fit governed univariate trees across holdout, CV, or in-sample schemes."""
    max_depth = _validate_int("max_depth", max_depth, min_val=1, max_val=20)
    validated_predictors: list[str] | None = None
    if predictors is not None:
        if isinstance(predictors, (str, bytes)) or not isinstance(
            predictors, Sequence
        ):
            raise ValueError(
                "[mcp] predictors must be a non-empty list of column names"
            )
        if len(predictors) == 0:
            raise ValueError("[mcp] predictors must be non-empty")
        validated_predictors = []
        for pred in predictors:
            if not isinstance(pred, str) or not pred.strip():
                raise ValueError(
                    f"[mcp] predictors entries must be non-empty strings "
                    f"(received: {pred!r})"
                )
            validated_predictors.append(pred)
    with _session_lock:
        return _jsonable(
            _get_session().get_univariate_trees(
                max_depth=max_depth,
                predictors=validated_predictors,
            )
        )


# --- Group D: Interaction and pruning ---


@app.tool()
def get_prune_sequence() -> list:
    """Cost-complexity pruning sequence."""
    with _session_lock:
        return _jsonable(_get_session().get_prune_sequence())


@app.tool()
def prune(alpha: float) -> dict:
    """Apply pruning at a given alpha."""
    alpha = _validate_float("alpha", alpha, min_val=0.0)
    with _session_lock:
        return _sanitize_session_state(_get_session().prune(alpha))


@app.tool()
def intervene_node(
    node_id: StrictInt,
    action: str,
    payload: dict | None = None,
    strict_audit: bool = False,
) -> dict:
    """Manual intervention on a node (supported actions: 'prune_branch', 'revert_override', 'redo_override').

    In BANKING mode, strict audit validation (category 1..64 non-empty trimmed
    chars and reason >= 10 non-whitespace chars) is always enforced regardless
    of ``strict_audit``.
    """
    node_id = _validate_int("node_id", node_id, min_val=0)
    if not isinstance(strict_audit, bool):
        raise ValueError(
            f"[mcp] strict_audit must be a boolean (received: {strict_audit!r})"
        )
    if isinstance(payload, Mapping):
        for field in ("category", "reason", "justification"):
            val = payload.get(field)
            if isinstance(val, str):
                _reject_lone_surrogates(val, f"payload.{field}")
    with _session_lock:
        return _sanitize_session_state(
            _get_session().intervene_node(
                node_id, action, payload, strict_audit=strict_audit
            )
        )


# --- Group E: Out-of-Time (OOT) validation ---


@app.tool()
def load_oot(csv_path: str, time_col: str | None = None) -> dict:
    """Load an out-of-time cohort (.csv, .csv.gz, .tsv, .txt, .xlsx, .parquet, .feather)."""
    resolved = _resolve_tabular_path(csv_path, must_exist=True)
    with _session_lock:
        return _sanitize_session_state(
            _get_session().load_oot(str(resolved), time_col=time_col)
        )


@app.tool()
def evaluate_oot(
    n_groups: StrictInt = 10,
    weight_oot: bool = True,
    unseen_policy: str = "exclude",
) -> dict:
    """Evaluate OOT metrics and stability."""
    n_groups = _validate_int("n_groups", n_groups, min_val=3, max_val=100)
    if not isinstance(unseen_policy, str) or unseen_policy not in (
        "exclude",
        "majority",
        "error",
    ):
        raise ValueError(
            f"[mcp] invalid unseen_policy: {unseen_policy!r} "
            "(valid: 'exclude', 'majority', 'error')"
        )
    with _session_lock:
        return _sanitize_session_state(
            _get_session().evaluate_oot(
                n_groups=n_groups,
                weight_oot=weight_oot,
                unseen_policy=unseen_policy,
            )
        )


# --- Group F: Exporters ---


@app.tool()
def export_sql(
    unseen_policy: str = "exclude",
    include_surrogates: bool = False,
) -> str:
    """Export the active model as ANSI SQL."""
    if not isinstance(include_surrogates, bool):
        raise ValueError(
            f"[mcp] include_surrogates must be a boolean (received: {include_surrogates!r})"
        )
    with _session_lock:
        session = _get_session()
        if session.active_tree is None:
            raise ValueError("[mcp] export_sql requires a trained model")
        result = session.export_to_sql(
            unseen_policy=unseen_policy,
            include_surrogates=include_surrogates,
        )
        if result is None:
            raise ValueError("[mcp] export_sql requires a trained model")
        return result


@app.tool()
def export_python(
    unseen_policy: str = "exclude",
    include_surrogates: bool = False,
) -> str:
    """Export the active model as a standalone Python module."""
    if not isinstance(include_surrogates, bool):
        raise ValueError(
            f"[mcp] include_surrogates must be a boolean (received: {include_surrogates!r})"
        )
    with _session_lock:
        session = _get_session()
        if session.active_tree is None:
            raise ValueError("[mcp] export_python requires a trained model")
        result = session.export_to_python(
            unseen_policy=unseen_policy,
            include_surrogates=include_surrogates,
        )
        if result is None:
            raise ValueError("[mcp] export_python requires a trained model")
        return result


@app.tool()
def export_markdown(
    unseen_policy: str = "exclude",
    include_surrogates: bool = False,
) -> str:
    """Export the active model as a Markdown audit report."""
    if not isinstance(include_surrogates, bool):
        raise ValueError(
            f"[mcp] include_surrogates must be a boolean (received: {include_surrogates!r})"
        )
    with _session_lock:
        session = _get_session()
        if session.active_tree is None:
            raise ValueError("[mcp] export_markdown requires a trained model")
        result = session.export_to_markdown(
            unseen_policy=unseen_policy,
            include_surrogates=include_surrogates,
        )
        if result is None:
            raise ValueError("[mcp] export_markdown requires a trained model")
        return result


@app.tool()
def export_model_json(output_path: str | None = None) -> str:
    """Export the active trained model structure and governance metadata as JSON.

    When output_path is omitted, returns the JSON payload directly. When
    output_path is provided (confined under TREEGOV_MCP_ROOT with a .json
    suffix and anti-overwrite protection), writes UTF-8 atomically and returns
    a JSON receipt string.
    """
    with _session_lock:
        session = _get_session()
        tree = session.active_tree
        if tree is None:
            raise ValueError("[mcp] export_model_json requires a trained model")
        payload = session.export_model_json()
        if payload is None:
            raise ValueError("[mcp] export_model_json requires a trained model")
        if output_path is None:
            return payload
        resolved = _resolve_output_path(
            output_path,
            allowed_suffixes=(".json",),
            forbid_existing=True,
        )
        n_bytes = _atomic_write_utf8(resolved, payload)
        return json.dumps(
            {
                "written_path": str(resolved),
                "bytes": n_bytes,
                "format": "json",
                "fingerprint": str(tree.params_fingerprint),
            },
            allow_nan=False,
        )


@app.tool()
def export_model_xml(output_path: str | None = None) -> str:
    """Export the active trained model structure and governance metadata as XML.

    When output_path is omitted, returns the XML payload directly. When
    output_path is provided (confined under TREEGOV_MCP_ROOT with a .xml
    suffix and anti-overwrite protection), writes UTF-8 atomically and returns
    a JSON receipt string.
    """
    with _session_lock:
        session = _get_session()
        tree = session.active_tree
        if tree is None:
            raise ValueError("[mcp] export_model_xml requires a trained model")
        payload = session.export_model_xml()
        if payload is None:
            raise ValueError("[mcp] export_model_xml requires a trained model")
        if output_path is None:
            return payload
        resolved = _resolve_output_path(
            output_path,
            allowed_suffixes=(".xml",),
            forbid_existing=True,
        )
        n_bytes = _atomic_write_utf8(resolved, payload)
        return json.dumps(
            {
                "written_path": str(resolved),
                "bytes": n_bytes,
                "format": "xml",
                "fingerprint": str(tree.params_fingerprint),
            },
            allow_nan=False,
        )


# --- Group G: Batch scoring and Champion-Challenger (Phase 6) ---


@app.tool()
def score_batch(
    csv_path: str,
    output_path: str,
    unseen_policy: str = "exclude",
    chunksize: StrictInt = 50000,
    include_rules: bool = True,
) -> dict:
    """Score a Group 1 tabular file in chunks using the trained model, writing .csv or .parquet."""
    chunksize = _validate_int(
        "chunksize", chunksize, min_val=1, max_val=1_000_000
    )
    in_path = _resolve_tabular_path(csv_path, must_exist=True)
    out_path = _resolve_tabular_path(
        output_path,
        must_exist=False,
        forbid_existing=False,
        allowed_suffixes=SUPPORTED_BATCH_OUTPUT_SUFFIXES,
    )
    if out_path == in_path:
        raise ValueError("[mcp] output_path cannot be identical to csv_path")
    out_path = _resolve_tabular_path(
        output_path,
        must_exist=False,
        forbid_existing=True,
        allowed_suffixes=SUPPORTED_BATCH_OUTPUT_SUFFIXES,
    )
    with _session_lock:
        return _jsonable(
            _get_session().score_batch(
                csv_path=str(in_path),
                output_path=str(out_path),
                unseen_policy=unseen_policy,
                chunksize=chunksize,
                include_rules=include_rules,
            )
        )


@app.tool()
def compare_champion_challenger(
    evaluation_csv: str,
    challenger_engine: str | None = None,
    challenger_params: dict | None = None,
    target: str | None = None,
    weight_col: str | None = None,
    unseen_policy: str = "exclude",
    n_groups: StrictInt = 10,
) -> dict:
    """Compare champion and challenger models on an evaluation tabular file (.csv/.csv.gz/.tsv/.txt/.xlsx/.parquet/.feather).

    All delta metrics (AUC, Gini, KS, PR-AUC, Brier, Brier Skill; equivalently
    ``delta_auc``, ``delta_gini``, ``delta_ks``, ``delta_brier``, etc.) are
    computed as ``challenger - champion``: a positive delta means Challenger
    exceeds Champion and a negative delta means Champion exceeds Challenger
    (note that for Brier score, lower is better, so a negative delta indicates
    better calibration for Challenger).
    """
    n_groups = _validate_int("n_groups", n_groups, min_val=3, max_val=100)
    if challenger_params is not None:
        if not isinstance(challenger_params, Mapping):
            raise ValueError(
                "[mcp] challenger_params must be a dictionary or None"
            )
        allowed_challenger_keys = frozenset(
            {
                "target_type",
                "max_depth",
                "min_parent_size",
                "min_child_size",
                "min_child_weight",
                "pd_floor",
                "apply_jeffreys",
                "engine_params",
            }
        )
        unknown_keys = sorted(
            str(k) for k in challenger_params if k not in allowed_challenger_keys
        )
        if unknown_keys:
            raise ValueError(
                f"[mcp] unknown challenger_params key(s): {unknown_keys!r} "
                f"(allowed: {sorted(allowed_challenger_keys)!r})"
            )
    resolved = _resolve_tabular_path(evaluation_csv, must_exist=True)
    with _session_lock:
        return _jsonable(
            _get_session().compare_champion_challenger(
                evaluation_csv=str(resolved),
                challenger_engine=challenger_engine,
                challenger_params=challenger_params,
                target=target,
                weight_col=weight_col,
                unseen_policy=unseen_policy,
                n_groups=n_groups,
            )
        )


# --- Group H: IFRS 9 ECL (Phase 7) ---


@app.tool()
def calculate_ecl(
    csv_path: str,
    pd_column: str = "pd_current",
    eir: float | None = None,
) -> dict:
    """Calculate Expected Credit Loss (ECL) per IFRS 9 on a Group 1 tabular file (BANKING mode only)."""
    if not isinstance(pd_column, str) or not pd_column.strip():
        raise ValueError("[mcp] pd_column must be a non-empty string")
    if eir is not None:
        eir = _validate_float("eir", eir, min_val=0.0)
    resolved = _resolve_tabular_path(csv_path, must_exist=True)
    with _session_lock:
        session = _get_session()
        if session.active_tree is None:
            raise ValueError("[mcp] calculate_ecl requires a trained model")
        if len(session.active_tree.class_labels) != 2:
            raise ValueError(
                "[mcp] ECL_REQUIRES_BINARY: IFRS 9 ECL calculation is "
                f"restricted to binary (K=2) models "
                f"(current K={len(session.active_tree.class_labels)})"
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
            raise ValueError(
                "[mcp] ECL_REQUIRES_BANKING: IFRS 9 ECL calculation is "
                f"restricted to BANKING governance mode (current mode: {mode})"
            )
        return _jsonable(
            session.calculate_ecl(
                csv_path=str(resolved),
                pd_column=pd_column,
                eir=eir,
            )
        )


# --- Tier A Read-Only Parity Endpoints (EXT-10 / MAY-05) ---


@app.tool()
def get_rules(
    format: str = "markdown",
    node_id: StrictInt | None = None,
    unseen_policy: str = "exclude",
    include_surrogates: bool = False,
    table_name: str = "scoring_table",
    use_labels: bool = True,
    node_ids: list[StrictInt] | None = None,
) -> str | None:
    """Return formatted decision rules for the active model or selected node(s)."""
    if not isinstance(format, str):
        raise ValueError(
            f"[mcp] format must be a string (received: {format!r})"
        )
    if format not in (
        "sql",
        "sql_select",
        "sql_assign",
        "python",
        "decision",
        "markdown",
    ):
        raise ValueError(
            f"[mcp] invalid rules format: {format!r} "
            "(valid: 'sql', 'sql_select', 'sql_assign', 'python', 'decision', 'markdown')"
        )
    if unseen_policy not in ("exclude", "majority", "error"):
        raise ValueError(
            f"[mcp] invalid unseen_policy: {unseen_policy!r} "
            "(valid: 'exclude', 'majority', 'error')"
        )
    if not isinstance(include_surrogates, bool):
        raise ValueError(
            f"[mcp] include_surrogates must be a boolean (received: {include_surrogates!r})"
        )
    if not isinstance(use_labels, bool):
        raise ValueError(
            f"[mcp] use_labels must be a boolean (received: {use_labels!r})"
        )
    if (
        not isinstance(table_name, str)
        or not table_name.strip()
        or "\r" in table_name
        or "\n" in table_name
        or "\x00" in table_name
    ):
        raise ValueError(
            f"[mcp] table_name must be a non-empty string without control "
            f"characters (received: {table_name!r})"
        )
    if node_id is not None:
        node_id = _validate_int("node_id", node_id, min_val=0)
    validated_ids: list[int] | None = None
    if node_ids is not None:
        if isinstance(node_ids, (str, bytes)) or not isinstance(
            node_ids, Sequence
        ):
            raise ValueError("[mcp] node_ids must be a sequence of integers")
        validated_ids = [
            _validate_int("node_ids[]", nid, min_val=0) for nid in node_ids
        ]
    with _session_lock:
        return _jsonable(
            _get_session().get_rules(
                format=format,
                node_id=node_id,
                unseen_policy=unseen_policy,
                include_surrogates=include_surrogates,
                table_name=table_name,
                use_labels=use_labels,
                node_ids=validated_ids,
            )
        )


@app.tool()
def get_summary() -> dict | None:
    """Return the plain-Python model summary DTO for the active session."""
    with _session_lock:
        return _jsonable(_get_session().get_summary())


@app.tool()
def get_node_cases(
    node_id: StrictInt | None = None,
    partition: str = "train",
    n_rows: StrictInt = 50,
    offset: StrictInt = 0,
    node_ids: list[StrictInt] | None = None,
) -> dict:
    """Return paginated raw CSV rows routed to one node or disjoint nodes."""
    n_rows = _validate_int("n_rows", n_rows, min_val=0, max_val=5000)
    offset = _validate_int("offset", offset, min_val=0)
    if node_id is not None:
        node_id = _validate_int("node_id", node_id, min_val=0)
    validated_ids: list[int] | None = None
    if node_ids is not None:
        if isinstance(node_ids, (str, bytes)) or not isinstance(
            node_ids, Sequence
        ):
            raise ValueError("[mcp] node_ids must be a sequence of integers")
        validated_ids = [
            _validate_int("node_ids[]", nid, min_val=0) for nid in node_ids
        ]
    with _session_lock:
        return _jsonable(
            _get_session().get_node_cases(
                node_id,
                partition=partition,
                n_rows=n_rows,
                offset=offset,
                node_ids=validated_ids,
            )
        )


@app.tool()
def get_cv_report() -> dict | None:
    """Return the cross-validation report DTO if CV evaluation was run."""
    with _session_lock:
        return _jsonable(_get_session().get_cv_report())


# --- Phase 9.2 Massive Univariate Feature Export (DEC-58) ---


@app.tool()
def export_univariate_features(
    output_path: str,
    predictors: list[str] | None = None,
    top_n: StrictInt | None = None,
    rank_by: str = "gini",
    max_depth: StrictInt | None = None,
    include_pd: bool = True,
    include_node: bool = False,
    include_bin: bool = True,
    include_logit_pd: bool = False,
    include_target: bool = True,
    include_id_cols: list[str] | None = None,
    row_scope: str = "all",
    include_oot_in_all: bool = False,
    file_format: str | None = None,
    unseen_policy: str = "exclude",
    sql_output_path: str | None = None,
    table_name: str = "scoring_table",
    logit_eps: float | None = None,
) -> dict:
    """Export Training-fitted univariate features (CSV/Parquet) and optional ANSI SQL."""
    for flag_name, flag_val in (
        ("include_pd", include_pd),
        ("include_node", include_node),
        ("include_bin", include_bin),
        ("include_logit_pd", include_logit_pd),
        ("include_target", include_target),
        ("include_oot_in_all", include_oot_in_all),
    ):
        if not isinstance(flag_val, bool):
            raise ValueError(
                f"[mcp] {flag_name} must be a boolean (received: {flag_val!r})"
            )

    if not isinstance(rank_by, str) or rank_by not in ("gini", "ks", "auc"):
        raise ValueError(
            f"[mcp] invalid rank_by {rank_by!r} (valid: 'gini', 'ks', 'auc')"
        )
    if not isinstance(row_scope, str) or row_scope.strip().lower() not in (
        "train",
        "training",
        "oos",
        "testing",
        "test",
        "oot",
        "all",
    ):
        raise ValueError(
            f"[mcp] invalid row_scope {row_scope!r} "
            "(valid: 'train', 'oos', 'oot', 'all')"
        )
    if unseen_policy not in ("exclude", "majority", "error"):
        raise ValueError(
            f"[mcp] invalid unseen_policy {unseen_policy!r} "
            "(valid: 'exclude', 'majority', 'error')"
        )
    if (
        not isinstance(table_name, str)
        or not table_name.strip()
        or "\r" in table_name
        or "\n" in table_name
        or "\x00" in table_name
    ):
        raise ValueError(
            f"[mcp] table_name must be a non-empty string without control "
            f"characters (received: {table_name!r})"
        )
    if file_format is not None:
        if not isinstance(file_format, str) or file_format.strip().lower() not in (
            "csv",
            "parquet",
        ):
            raise ValueError(
                f"[mcp] invalid file_format {file_format!r} "
                "(valid: 'csv', 'parquet')"
            )

    if top_n is not None:
        top_n = _validate_int("top_n", top_n, min_val=1)
    if max_depth is not None:
        max_depth = _validate_int("max_depth", max_depth, min_val=1, max_val=20)
    if logit_eps is not None:
        logit_eps = _validate_float(
            "logit_eps",
            logit_eps,
            min_val=0.0,
            max_val=0.05,
            strict_min=True,
            strict_max=True,
        )

    validated_predictors: list[str] | None = None
    if predictors is not None:
        if isinstance(predictors, (str, bytes)) or not isinstance(
            predictors, Sequence
        ):
            raise ValueError(
                "[mcp] predictors must be a non-empty list of column names"
            )
        if len(predictors) == 0:
            raise ValueError("[mcp] predictors must be non-empty")
        validated_predictors = []
        for pred in predictors:
            if not isinstance(pred, str) or not pred.strip():
                raise ValueError(
                    f"[mcp] predictors entries must be non-empty strings "
                    f"(received: {pred!r})"
                )
            validated_predictors.append(pred)

    validated_id_cols: list[str] | None = None
    if include_id_cols is not None:
        if isinstance(include_id_cols, (str, bytes)) or not isinstance(
            include_id_cols, Sequence
        ):
            raise ValueError(
                "[mcp] include_id_cols must be a sequence of column names"
            )
        validated_id_cols = []
        for col in include_id_cols:
            if not isinstance(col, str) or not col.strip():
                raise ValueError(
                    f"[mcp] include_id_cols entries must be non-empty strings "
                    f"(received: {col!r})"
                )
            validated_id_cols.append(col)

    out_resolved = _resolve_output_path(
        output_path,
        allowed_suffixes=(".csv", ".parquet"),
        forbid_existing=True,
    )
    sql_resolved: Path | None = None
    if sql_output_path is not None:
        sql_resolved = _resolve_output_path(
            sql_output_path,
            allowed_suffixes=(".sql",),
            forbid_existing=True,
        )
        if sql_resolved == out_resolved:
            raise ValueError(
                "[mcp] sql_output_path must be distinct from output_path"
            )

    with _session_lock:
        return _jsonable(
            _get_session().export_univariate_features(
                output_path=str(out_resolved),
                predictors=validated_predictors,
                top_n=top_n,
                rank_by=rank_by,
                max_depth=max_depth,
                include_pd=include_pd,
                include_node=include_node,
                include_bin=include_bin,
                include_logit_pd=include_logit_pd,
                include_target=include_target,
                include_id_cols=validated_id_cols,
                row_scope=row_scope,
                include_oot_in_all=include_oot_in_all,
                file_format=file_format,
                unseen_policy=unseen_policy,
                sql_output_path=None if sql_resolved is None else str(sql_resolved),
                table_name=table_name,
                logit_eps=logit_eps,
                overwrite=False,
            )
        )


# --- Phase 9.2C Autonomous Univariate Screening Studio (DEC-59) ---


def _validate_mcp_predictors(predictors: list[str] | None) -> list[str] | None:
    """Validate optional predictor list passed to MCP univariate endpoints."""
    if predictors is None:
        return None
    if isinstance(predictors, (str, bytes)) or not isinstance(predictors, Sequence):
        raise ValueError(
            "[mcp] predictors must be a non-empty list of column names"
        )
    if len(predictors) == 0:
        raise ValueError("[mcp] predictors must be non-empty")
    validated: list[str] = []
    for pred in predictors:
        if not isinstance(pred, str) or not pred.strip():
            raise ValueError(
                f"[mcp] predictors entries must be non-empty strings "
                f"(received: {pred!r})"
            )
        validated.append(pred)
    return validated


@app.tool()
def run_univariate_study(
    target_col: str | None = None,
    method: str | None = None,
    max_depth: StrictInt = 3,
    validation_scheme: str | None = None,
    train_frac: float | None = None,
    cv_k: StrictInt | None = None,
    seed: StrictInt | None = None,
    governance_mode: str | None = None,
    predictors: list[str] | None = None,
    min_child_size: StrictInt | None = None,
    pd_floor: float | None = None,
    apply_jeffreys: bool | None = None,
    weight_col: str | None = None,
    population_col: str | None = None,
    population_ok_values: list[str] | None = None,
) -> list[dict]:
    """Run an autonomous project-level univariate screening study from DATA_LOADED."""
    if target_col is not None and (not isinstance(target_col, str) or not target_col.strip()):
        raise ValueError(
            f"[mcp] target_col must be a non-empty string or None (received: {target_col!r})"
        )
    if method is not None and (
        not isinstance(method, str)
        or method.strip().upper() not in ("CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST")
    ):
        raise ValueError(
            f"[mcp] invalid method: {method!r} "
            "(valid: 'CHAID', 'CHAID_EXHAUSTIVE', 'CRT', 'QUEST')"
        )
    max_depth = _validate_int("max_depth", max_depth, min_val=1, max_val=20)
    if validation_scheme is not None and (
        not isinstance(validation_scheme, str)
        or validation_scheme.strip().lower() not in ("holdout", "cv", "none")
    ):
        raise ValueError(
            f"[mcp] invalid validation_scheme: {validation_scheme!r} "
            "(valid: 'holdout', 'cv', 'none')"
        )
    if train_frac is not None:
        train_frac = _validate_float(
            "train_frac",
            train_frac,
            min_val=0.0,
            max_val=1.0,
            strict_min=True,
            strict_max=True,
        )
    if cv_k is not None:
        cv_k = _validate_int("cv_k", cv_k, min_val=2, max_val=50)
    if seed is not None:
        seed = _validate_int("seed", seed)
    if governance_mode is not None and (
        not isinstance(governance_mode, str)
        or governance_mode.strip().lower() not in ("banking", "research", "custom")
    ):
        raise ValueError(
            f"[mcp] invalid governance_mode: {governance_mode!r} "
            "(valid: 'banking', 'research', 'custom')"
        )
    if min_child_size is not None:
        min_child_size = _validate_int("min_child_size", min_child_size, min_val=1)
    if pd_floor is not None:
        pd_floor = _validate_float(
            "pd_floor", pd_floor, min_val=0.0, max_val=0.5, strict_max=True
        )
    if apply_jeffreys is not None and not isinstance(apply_jeffreys, bool):
        raise ValueError(
            f"[mcp] apply_jeffreys must be a boolean or None (received: {apply_jeffreys!r})"
        )
    validated_predictors = _validate_mcp_predictors(predictors)
    if population_ok_values is not None:
        if isinstance(population_ok_values, (str, bytes)) or not isinstance(
            population_ok_values, Sequence
        ):
            raise ValueError(
                "[mcp] population_ok_values must be a sequence of strings"
            )
        if len(population_ok_values) == 0:
            raise ValueError("[mcp] population_ok_values must be non-empty")

    with _session_lock:
        return _jsonable(
            _get_session().run_univariate_study(
                target_col=target_col,
                method=method,
                max_depth=max_depth,
                validation_scheme=validation_scheme,
                train_frac=train_frac,
                cv_k=cv_k,
                seed=seed,
                governance_mode=governance_mode,
                predictors=validated_predictors,
                min_child_size=min_child_size,
                pd_floor=pd_floor,
                apply_jeffreys=apply_jeffreys,
                weight_col=weight_col,
                population_col=population_col,
                population_ok_values=population_ok_values,
            )
        )


@app.tool()
def get_univariate_bins_table(
    predictors: list[str] | None = None,
    logit_eps: float | None = None,
) -> list[dict]:
    """Return the detailed per-leaf univariate bins table across selected predictors."""
    validated_predictors = _validate_mcp_predictors(predictors)
    if logit_eps is not None:
        logit_eps = _validate_float(
            "logit_eps",
            logit_eps,
            min_val=0.0,
            max_val=0.05,
            strict_min=True,
            strict_max=True,
        )
    with _session_lock:
        return _jsonable(
            _get_session().get_univariate_bins_table(
                predictors=validated_predictors,
                logit_eps=logit_eps,
            )
        )


@app.tool()
def get_univariate_rules_bundle(
    predictors: list[str] | None = None,
    fmt: str = "sql",
    unseen_policy: str = "majority",
    table_name: str = "dataset",
    use_labels: bool = True,
) -> str:
    """Return a consolidated multi-predictor univariate rules bundle."""
    validated_predictors = _validate_mcp_predictors(predictors)
    if not isinstance(fmt, str) or fmt.strip().lower() not in (
        "sql",
        "python",
        "decision",
        "markdown",
    ):
        raise ValueError(
            f"[mcp] invalid fmt: {fmt!r} "
            "(valid: 'sql', 'python', 'decision', 'markdown')"
        )
    if unseen_policy not in ("exclude", "majority", "error"):
        raise ValueError(
            f"[mcp] invalid unseen_policy: {unseen_policy!r} "
            "(valid: 'exclude', 'majority', 'error')"
        )
    if (
        not isinstance(table_name, str)
        or not table_name.strip()
        or "\r" in table_name
        or "\n" in table_name
        or "\x00" in table_name
    ):
        raise ValueError(
            f"[mcp] table_name must be a non-empty string without control "
            f"characters (received: {table_name!r})"
        )
    if not isinstance(use_labels, bool):
        raise ValueError(
            f"[mcp] use_labels must be a boolean (received: {use_labels!r})"
        )
    with _session_lock:
        return _jsonable(
            _get_session().get_univariate_rules_bundle(
                predictors=validated_predictors,
                fmt=fmt,
                unseen_policy=unseen_policy,
                table_name=table_name,
                use_labels=use_labels,
            )
        )


# --- Phase 9.4 Interactive Tree Growth & Node-Level Editing (DEC-76) ---


def _reject_lone_surrogates(value: str, field_name: str) -> None:
    """Reject lone UTF-16 surrogates (U+D800..U+DFFF) at the MCP input boundary."""
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        raise ValueError(
            f"[mcp] {field_name} contains an invalid lone UTF-16 surrogate code point"
        )


def _validate_mcp_audit_strings(category: Any, reason: Any) -> tuple[str, str]:
    """Validate required category and reason audit strings at the MCP boundary."""
    if not isinstance(category, str) or not (1 <= len(category.strip()) <= 64):
        raise ValueError(
            f"[mcp] category must be a non-empty string (1..64 chars, received: {category!r})"
        )
    if not isinstance(reason, str) or len(reason) > 1000:
        raise ValueError(
            f"[mcp] reason must be a string (<= 1000 chars, received: {type(reason).__name__})"
        )
    _reject_lone_surrogates(category, "category")
    _reject_lone_surrogates(reason, "reason")
    return category, reason


def _validate_finite_json(obj: Any, path: str) -> None:
    """Reject non-finite floats recursively inside JSON-like split_spec objects."""
    if isinstance(obj, (float, np.floating)) and not math.isfinite(float(obj)):
        raise ValueError(f"[mcp] {path} contains a non-finite number: {obj!r}")
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            _validate_finite_json(v, f"{path}.{k}")
    elif isinstance(obj, Sequence) and not isinstance(obj, (str, bytes)):
        for idx, item in enumerate(obj):
            _validate_finite_json(item, f"{path}[{idx}]")


def _structural_receipt(session: Session) -> dict:
    """Build a compact JSON-safe receipt after a committed structural edit."""
    st = session.state
    tree = session.active_tree
    row = st.manual_overrides[-1]
    n_nodes = len(tree.nodes) if tree is not None else 0
    n_leaves = sum(1 for nd in tree.nodes if nd.is_leaf) if tree is not None else 0
    return _jsonable(
        {
            "action": row[2],
            "node_id": int(row[1]),
            "fp_before": row[4],
            "fp_after": row[5],
            "n_nodes": n_nodes,
            "n_leaves": n_leaves,
            "manual_overrides_count": len(st.manual_overrides),
            "override_row": list(row),
            "invalidated_oos_oot": True,
            "can_undo": bool(session.can_undo_intervention),
            "can_redo": bool(session.can_redo_intervention),
        }
    )


@app.tool()
def list_node_candidates(node_id: StrictInt) -> dict:
    """Return ranked candidate predictor splits, observed summaries, and surrogates for a node."""
    nid = _validate_int("node_id", node_id, min_val=0)
    with _session_lock:
        return _jsonable(_get_session().list_node_candidates(nid))


@app.tool()
def grow_node(
    action: str,
    category: str,
    reason: str,
    node_id: StrictInt | None = None,
    max_additional_depth: StrictInt | None = None,
) -> dict:
    """Grow or remove tree levels or branches with full MRM audit provenance."""
    valid_actions = ("grow_one_level", "grow_branch", "remove_branch", "remove_one_level")
    if not isinstance(action, str) or action not in valid_actions:
        raise ValueError(
            f"[mcp] invalid grow_node action: {action!r} (valid: {valid_actions!r})"
        )
    _validate_mcp_audit_strings(category, reason)
    nid = None if node_id is None else _validate_int("node_id", node_id, min_val=0)
    mad = (
        None
        if max_additional_depth is None
        else _validate_int("max_additional_depth", max_additional_depth, min_val=1)
    )
    if action in ("grow_branch", "remove_branch") and nid is None:
        raise ValueError(f"[mcp] grow_node action {action!r} requires node_id")
    if action == "remove_one_level" and nid is not None:
        raise ValueError("[mcp] grow_node action 'remove_one_level' forbids node_id")
    if action != "grow_branch" and mad is not None:
        raise ValueError(
            f"[mcp] max_additional_depth is only valid with 'grow_branch' (got {action!r})"
        )
    with _session_lock:
        sess = _get_session()
        sess.grow_node(
            action,
            node_id=nid,
            max_additional_depth=mad,
            category=category,
            reason=reason,
        )
        return _structural_receipt(sess)


@app.tool()
def edit_node_split(
    action: str,
    node_id: StrictInt,
    category: str,
    reason: str,
    predictor: str | None = None,
    surrogate_index: StrictInt | None = None,
    split_spec: dict | None = None,
) -> dict:
    """Edit a node split via select_predictor, select_surrogate, or define_split."""
    valid_actions = ("select_predictor", "select_surrogate", "define_split")
    if not isinstance(action, str) or action not in valid_actions:
        raise ValueError(
            f"[mcp] invalid edit_node_split action: {action!r} (valid: {valid_actions!r})"
        )
    nid = _validate_int("node_id", node_id, min_val=0)
    _validate_mcp_audit_strings(category, reason)
    if predictor is not None and (not isinstance(predictor, str) or not predictor):
        raise ValueError(f"[mcp] predictor must be a non-empty string (received: {predictor!r})")
    s_idx = (
        None
        if surrogate_index is None
        else _validate_int("surrogate_index", surrogate_index, min_val=0)
    )
    if split_spec is not None:
        if not isinstance(split_spec, dict):
            raise ValueError("[mcp] split_spec must be a JSON object (dict)")
        _validate_finite_json(split_spec, "split_spec")

    if action == "select_predictor":
        if predictor is None or s_idx is not None or split_spec is not None:
            raise ValueError(
                "[mcp] select_predictor requires predictor and forbids surrogate_index/split_spec"
            )
    elif action == "select_surrogate":
        if s_idx is None or predictor is not None or split_spec is not None:
            raise ValueError(
                "[mcp] select_surrogate requires surrogate_index and forbids predictor/split_spec"
            )
    elif action == "define_split":
        if predictor is None or split_spec is None or s_idx is not None:
            raise ValueError(
                "[mcp] define_split requires predictor and split_spec and forbids surrogate_index"
            )

    with _session_lock:
        sess = _get_session()
        sess.edit_node_split(
            action,
            nid,
            predictor=predictor,
            surrogate_index=s_idx,
            split_spec=split_spec,
            category=category,
            reason=reason,
        )
        return _structural_receipt(sess)


@app.tool()
def reorder_node_children(
    node_id: StrictInt,
    direction: str,
    category: str,
    reason: str,
) -> dict:
    """Swap a categorical or binned child node with its left or right sibling."""
    nid = _validate_int("node_id", node_id, min_val=0)
    if not isinstance(direction, str) or direction not in ("left", "right"):
        raise ValueError(
            f"[mcp] direction must be 'left' or 'right' (received: {direction!r})"
        )
    _validate_mcp_audit_strings(category, reason)
    with _session_lock:
        sess = _get_session()
        sess.move_node_sibling(nid, direction, category=category, reason=reason)
        return _structural_receipt(sess)
