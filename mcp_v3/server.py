"""MCP server implementation for TreeGov (Phase 5.0.b).

Glue code that binds the headless backend_v3.Session to the official
Model Context Protocol SDK. The server uses stdio transport, keeping
all data on the local machine.
"""

from __future__ import annotations

import logging
import math
import os
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from mcp.server.fastmcp import FastMCP

from backend_v3.session_state import Session
from backend_v3.tree_builder import BASEL_PD_FLOOR_MIN, classify_governance_mode
from backend_v3.types import TargetType
from mcp_v3.dto import _jsonable

logger = logging.getLogger(__name__)

# El proceso MCP tiene una única sesión en memoria protegida por un RLock.
_session: Session | None = None
_session_lock = threading.RLock()


def _get_session() -> Session:
    global _session
    with _session_lock:
        if _session is None:
            _session = Session()
        return _session


def _get_allowed_root() -> Path:
    """Resolve the authorized directory for CSV access (TREEGOV_MCP_ROOT or CWD)."""
    env_val = os.environ.get("TREEGOV_MCP_ROOT", "").strip()
    if env_val:
        root = Path(env_val).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            raise ValueError(
                "[mcp] TREEGOV_MCP_ROOT no es un directorio válido"
            )
        return root
    return Path.cwd().resolve()


def _resolve_csv_path(
    raw_path: str,
    *,
    must_exist: bool,
    forbid_existing: bool = False,
) -> Path:
    """Validate and confine a CSV path strictly within the authorized root."""
    if (
        not isinstance(raw_path, str)
        or not raw_path.strip()
        or "\x00" in raw_path
    ):
        raise ValueError("[mcp] ruta de archivo inválida")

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
            f"[mcp] ruta fuera del directorio autorizado: {raw_path!r}"
        ) from exc

    if resolved.suffix.lower() != ".csv":
        raise ValueError(
            f"[mcp] solo se permiten archivos .csv: {raw_path!r}"
        )

    if must_exist and not (resolved.exists() and resolved.is_file()):
        raise ValueError(f"[mcp] archivo CSV inexistente: {raw_path!r}")

    if forbid_existing:
        if not (resolved.parent.exists() and resolved.parent.is_dir()):
            raise ValueError(
                f"[mcp] directorio de salida inexistente: {raw_path!r}"
            )
        if resolved.exists():
            raise ValueError(
                "[mcp] el archivo de salida ya existe; sobrescritura "
                "bloqueada por política de seguridad"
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
            f"[mcp] {name} debe ser un entero (recibido: {value!r})"
        )
    ival = int(value)
    if min_val is not None and ival < min_val:
        raise ValueError(
            f"[mcp] {name} debe ser >= {min_val} (recibido: {ival})"
        )
    if max_val is not None and ival > max_val:
        raise ValueError(
            f"[mcp] {name} debe ser <= {max_val} (recibido: {ival})"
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
            f"[mcp] {name} debe ser un número finito (recibido: {value!r})"
        )
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(
            f"[mcp] {name} debe ser un número finito (recibido: {value!r})"
        )
    if min_val is not None:
        if strict_min and not (fval > min_val):
            raise ValueError(
                f"[mcp] {name} debe ser > {min_val} (recibido: {fval})"
            )
        if not strict_min and not (fval >= min_val):
            raise ValueError(
                f"[mcp] {name} debe ser >= {min_val} (recibido: {fval})"
            )
    if max_val is not None:
        if strict_max and not (fval < max_val):
            raise ValueError(
                f"[mcp] {name} debe ser < {max_val} (recibido: {fval})"
            )
        if not strict_max and not (fval <= max_val):
            raise ValueError(
                f"[mcp] {name} debe ser <= {max_val} (recibido: {fval})"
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
            f"[mcp] valor booleano no admitido como clase del target: {raw_val!r}"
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


app = FastMCP("TreeGov")

# --- Grupo A: Estado y lectura ---


@app.tool()
def get_session_state() -> dict:
    """Current FlowState and a summary of the session."""
    with _session_lock:
        st = _jsonable(_get_session().state)
        st.pop("train_idx", None)
        st.pop("test_idx", None)
        return st


@app.tool()
def load_dataset(csv_path: str) -> dict:
    """Load a local CSV dataset."""
    resolved = _resolve_csv_path(csv_path, must_exist=True)
    with _session_lock:
        return _jsonable(_get_session().load_dataset(str(resolved)))


@app.tool()
def describe_dataset() -> dict:
    """Profile columns and inferred types."""
    with _session_lock:
        cols, types = _get_session().describe_dataset()
        return _jsonable({"columns": cols, "types": types})


@app.tool()
def describe_all_variables(
    max_categories: int = 200,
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
def get_data_preview(n_rows: int = 50) -> dict:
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


# --- Grupo B: Configuración y partición ---


@app.tool()
def fix_spec(
    target: str,
    target_class: int | str,
    class_labels: dict[str, str],
    predictors: list[str] | None = None,
    weight_col: str | None = None,
    population_col: str | None = None,
    population_ok_values: list[str] | None = None,
    cost_matrix: list[list[float]] | None = None,
) -> dict:
    """Fix target, class labels, predictors, weight_col, population_col."""
    if not isinstance(class_labels, Mapping):
        raise ValueError("[mcp] class_labels debe ser un diccionario")
    if population_ok_values is not None and len(population_ok_values) == 0:
        raise ValueError(
            "[mcp] population_ok_values no puede ser una lista vacía"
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
                    "[mcp] claves duplicadas en class_labels tras normalización"
                )
            parsed_labels[coerced_k] = v

        parsed_tc = _coerce_target_value(target_class, observed)

        return _jsonable(
            session.fix_spec(
                target=target,
                predictors=predictors,
                target_class=parsed_tc,
                class_labels=parsed_labels,
                weight_col=weight_col,
                population_col=population_col,
                population_ok_values=p_ok,
                cost_matrix=cost,
            )
        )


@app.tool()
def partition(
    train_frac: float = 0.7,
    seed: int = 42,
    scheme: str = "holdout",
    k: int = 5,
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
            return _jsonable(
                _get_session().partition(
                    train_frac, seed, scheme=scheme_norm, k=k
                )
            )
    if scheme_norm == "cv":
        k = _validate_int("k", k, min_val=2, max_val=50)
        with _session_lock:
            return _jsonable(
                _get_session().partition(
                    train_frac, seed, scheme=scheme_norm, k=k
                )
            )
    with _session_lock:
        return _jsonable(
            _get_session().partition(1.0, seed, scheme="none")
        )


@app.tool()
def reset_to_data_loaded() -> dict:
    """Reset session to DATA_LOADED, keeping the CSV cached."""
    with _session_lock:
        return _jsonable(_get_session().reset_to_data_loaded())


# --- Grupo C: Entrenamiento y evaluación ---


@app.tool()
def train(
    engine: str,
    target_type: str = "binary",
    max_depth: int = 4,
    min_child_size: int = 50,
    min_child_weight: float | None = None,
    governance_mode: str = "banking",
    pd_floor: float | None = None,
    apply_jeffreys: bool | None = None,
) -> dict:
    """Train the tree using a named engine under banking, research, or custom mode."""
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

    max_depth = _validate_int("max_depth", max_depth, min_val=1, max_val=20)
    min_child_size = _validate_int(
        "min_child_size", min_child_size, min_val=1
    )
    if min_child_weight is not None:
        min_child_weight = _validate_float(
            "min_child_weight",
            min_child_weight,
            min_val=0.0,
            strict_min=True,
        )

    with _session_lock:
        return _jsonable(
            _get_session().train(
                engine=engine,
                target_type=tt,
                max_depth=max_depth,
                min_child_size=min_child_size,
                min_child_weight=min_child_weight,
                pd_floor=resolved_pd_floor,
                apply_jeffreys=resolved_jeffreys,
            )
        )


@app.tool()
def evaluate_oos(n_groups: int | None = None) -> dict:
    """Compute OOS metrics."""
    if n_groups is not None:
        n_groups = _validate_int("n_groups", n_groups, min_val=3, max_val=100)
    with _session_lock:
        s = _get_session()
        if n_groups is None:
            n_test = len(s.state.test_idx) if s.state.test_idx else 0
            n_groups = max(3, min(10, n_test // 5))
        return _jsonable(s.evaluate_oos(n_groups=n_groups))


@app.tool()
def get_oos_oot_report() -> dict:
    """Flat DTO of the OOS/OOT report."""
    with _session_lock:
        return _jsonable(_get_session().get_oos_oot_report())


@app.tool()
def get_gains_table(
    partition: str = "oos",
    by: str = "leaf",
    n_buckets: int = 10,
    tie: str = "preserve",
    seed: int | None = None,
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
        return _jsonable(
            _get_session().get_gains_table(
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
        return _jsonable(
            _get_session().get_classification_matrix(
                partition=partition, threshold=threshold
            )
        )


@app.tool()
def get_univariate_trees(max_depth: int = 3) -> list:
    """Univariate trees for all predictors."""
    max_depth = _validate_int("max_depth", max_depth, min_val=1, max_val=20)
    with _session_lock:
        return _jsonable(_get_session().get_univariate_trees(max_depth=max_depth))


# --- Grupo D: Interacción ---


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
        return _jsonable(_get_session().prune(alpha))


@app.tool()
def intervene_node(
    node_id: int,
    action: str,
    payload: dict | None = None,
    strict_audit: bool = False,
) -> dict:
    """Manual intervention on a node (prune_branch or revert_override)."""
    node_id = _validate_int("node_id", node_id, min_val=0)
    if not isinstance(strict_audit, bool):
        raise ValueError(
            f"[mcp] strict_audit must be a boolean (received: {strict_audit!r})"
        )
    with _session_lock:
        return _jsonable(
            _get_session().intervene_node(
                node_id, action, payload, strict_audit=strict_audit
            )
        )


# --- Grupo E: OOT ---


@app.tool()
def load_oot(csv_path: str, time_col: str | None = None) -> dict:
    """Load out-of-time cohort."""
    resolved = _resolve_csv_path(csv_path, must_exist=True)
    with _session_lock:
        return _jsonable(_get_session().load_oot(str(resolved), time_col=time_col))


@app.tool()
def evaluate_oot(n_groups: int = 10, weight_oot: bool = True) -> dict:
    """Evaluate OOT metrics and stability."""
    n_groups = _validate_int("n_groups", n_groups, min_val=3, max_val=100)
    with _session_lock:
        return _jsonable(
            _get_session().evaluate_oot(
                n_groups=n_groups, weight_oot=weight_oot
            )
        )


# --- Grupo F: Exportadores ---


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
        return _get_session().export_to_sql(
            unseen_policy=unseen_policy,
            include_surrogates=include_surrogates,
        )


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
        return _get_session().export_to_python(
            unseen_policy=unseen_policy,
            include_surrogates=include_surrogates,
        )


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
        return _get_session().export_to_markdown(
            unseen_policy=unseen_policy,
            include_surrogates=include_surrogates,
        )


# --- Grupo G: Scoring y Champion-Challenger (Fase 6) ---


@app.tool()
def score_batch(
    csv_path: str,
    output_path: str,
    unseen_policy: str = "exclude",
    chunksize: int = 50000,
    include_rules: bool = True,
) -> dict:
    """Score a CSV file in chunks using the trained model."""
    chunksize = _validate_int(
        "chunksize", chunksize, min_val=1, max_val=1_000_000
    )
    in_path = _resolve_csv_path(csv_path, must_exist=True)
    out_path = _resolve_csv_path(
        output_path, must_exist=False, forbid_existing=False
    )
    if out_path == in_path:
        raise ValueError("[mcp] output_path no puede ser igual a csv_path")
    out_path = _resolve_csv_path(
        output_path, must_exist=False, forbid_existing=True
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
    n_groups: int = 10,
) -> dict:
    """Compare champion and challenger models on an evaluation CSV."""
    n_groups = _validate_int("n_groups", n_groups, min_val=3, max_val=100)
    resolved = _resolve_csv_path(evaluation_csv, must_exist=True)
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


# --- Grupo H: Fase 7 ---


@app.tool()
def calculate_ecl(
    csv_path: str,
    pd_column: str = "pd_current",
    eir: float | None = None,
) -> dict:
    """Calculate Expected Credit Loss (ECL) per IFRS 9 (BANKING mode only)."""
    if not isinstance(pd_column, str) or not pd_column.strip():
        raise ValueError("[mcp] pd_column must be a non-empty string")
    if eir is not None:
        eir = _validate_float("eir", eir, min_val=0.0)
    resolved = _resolve_csv_path(csv_path, must_exist=True)
    with _session_lock:
        session = _get_session()
        if session.active_tree is None:
            raise ValueError("[mcp] calculate_ecl requires a trained model")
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
    node_id: int | None = None,
    unseen_policy: str = "exclude",
    include_surrogates: bool = False,
    table_name: str = "scoring_table",
    use_labels: bool = True,
    node_ids: list[int] | None = None,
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
    node_id: int | None = None,
    partition: str = "train",
    n_rows: int = 50,
    offset: int = 0,
    node_ids: list[int] | None = None,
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
