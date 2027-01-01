"""Batch scoring, IFRS 9 ECL, champion-challenger, and rule export helpers.

Internal delegate module for ``treegov.core.session_state.Session`` (BR-06 / DEC-39).
All functions are read-only with respect to ``SessionState`` (no state transitions).
"""

from __future__ import annotations

import datetime
import os
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from typing import TYPE_CHECKING, Any

from ._io_tabular import read_tabular_file
from ._session_data import _is_non_01_binary
from .chaid_engine import ChaidEngine
from .ecl import ECLConfig, ECLSummary, calculate_ecl as run_calculate_ecl
from .exporters import (
    _sanitize_comment,
    export_model_json as run_export_model_json,
    export_model_xml as run_export_model_xml,
    export_to_decision as run_export_to_decision,
    export_to_markdown as run_export_to_markdown,
    export_to_python as run_export_to_python,
    export_to_sql as run_export_to_sql,
    export_to_sql_assign as run_export_to_sql_assign,
    export_to_sql_select as run_export_to_sql_select,
)
from .log_config import get_logger
from .scoring import (
    BatchScoreSummary,
    ChampionChallengerRequest,
    ChampionChallengerResult,
    ScoringBundle,
    compare_champion_challenger as compare_models,
    score_batch_to_csv,
)
from .tree_builder import TreeBuilder, classify_governance_mode
from .types import TargetType

if TYPE_CHECKING:
    from .session_state import Session


def score_batch(
    session: Session,
    csv_path: str,
    output_path: str,
    *,
    unseen_policy: str = "exclude",
    chunksize: int = 50000,
    include_rules: bool = True,
) -> dict[str, Any]:
    """Score an external Group 1 tabular file in chunks to CSV or Parquet."""
    tree = session.active_tree
    if tree is None:
        raise ValueError("[session] score_batch requires a trained model")
    if session._imputer is None:
        raise RuntimeError("[session] score_batch without cached imputer")

    bundle = ScoringBundle(
        model=tree,
        imputation=session._imputer.spec,
        predictor_spec=session._state.spec,
        target_classes=session._state.target_classes,
        target_class=session._state.target_class,
    )
    summary: BatchScoreSummary = score_batch_to_csv(
        bundle,
        csv_path,
        output_path,
        unseen_policy=unseen_policy,
        chunksize=chunksize,
        include_rules=include_rules,
    )
    result = asdict(summary)
    session._log.info(
        "[session] score_batch completed: %s",
        f"input={os.path.basename(csv_path)}"
        f"|output={os.path.basename(output_path)}"
        f"|rows={result['total_rows']}"
        f"|scored={result['scored_rows']}"
        f"|excluded={result['excluded_rows']}"
        f"|majority={result['majority_fallback_rows']}",
    )
    return result


def _effective_governance_mode(session: Session) -> str:
    """Derive the effective governance mode from cached training parameters."""
    params = session._last_train_params
    if params is None:
        return "CUSTOM"
    return classify_governance_mode(
        bool(params["apply_jeffreys"]), params["pd_floor"]
    )


def _default_governance_metadata(
    session: Session,
    extra: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Assemble governance metadata for structured JSON/XML model exports."""
    tree = session.active_tree
    params = session._last_train_params
    mode = _effective_governance_mode(session)
    metadata: dict[str, object] = {
        "governance_mode": mode,
        "model_scope": str(session._state.model_scope),
        "univariate_predictor": session._state.univariate_predictor,
        "params_fingerprint": "" if tree is None else str(tree.params_fingerprint),
        "apply_jeffreys": None if params is None else bool(params["apply_jeffreys"]),
        "pd_floor": (
            None
            if params is None or params["pd_floor"] is None
            else float(params["pd_floor"])
        ),
        "manual_overrides_count": len(session._state.manual_overrides),
        "utc_timestamp": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
    }
    if extra is not None:
        if not isinstance(extra, Mapping):
            raise TypeError(
                "[session] governance_context must be a Mapping or None"
            )
        for key, val in extra.items():
            metadata[str(key)] = val
    return metadata


def calculate_ecl(
    session: Session,
    csv_path: str,
    *,
    pd_column: str = "pd_current",
    eir: float | None = None,
) -> dict[str, Any]:
    """Compute an IFRS 9 ECL summary for an external tabular file without mutating state."""
    if session.active_tree is None:
        raise ValueError("[session] calculate_ecl requires a trained model")
    if len(session.active_tree.class_labels) != 2:
        raise ValueError(
            "[session] ECL_REQUIRES_BINARY: IFRS 9 ECL calculation is "
            f"restricted to binary (K=2) models "
            f"(current K={len(session.active_tree.class_labels)})"
        )
    mode = _effective_governance_mode(session)
    if mode != "BANKING":
        raise ValueError(
            "[session] ECL_REQUIRES_BANKING: IFRS 9 ECL calculation is "
            f"restricted to BANKING governance mode (current mode: {mode})"
        )
    df = read_tabular_file(csv_path)
    summary: ECLSummary
    summary, _rows = run_calculate_ecl(
        df, pd_column=pd_column, config=ECLConfig(eir=eir)
    )
    return asdict(summary)


def compare_champion_challenger(
    session: Session,
    evaluation_csv: str,
    *,
    challenger_engine: str | None = None,
    challenger_params: dict | None = None,
    target: str | None = None,
    weight_col: str | None = None,
    unseen_policy: str = "exclude",
    n_groups: int = 10,
) -> dict[str, Any]:
    """Compare the active champion model against an isolated challenger model."""
    from .session_state import _ENGINE_FACTORIES

    st = session._state
    tree = session.active_tree
    if tree is None:
        raise ValueError(
            "[session] compare_champion_challenger requires a trained model"
        )
    if session._imputer is None:
        raise RuntimeError(
            "[session] compare_champion_challenger without cached imputer"
        )
    if session._X_train is None or session._y_train is None:
        raise RuntimeError(
            "[session] compare_champion_challenger without cached training data"
        )
    if st.spec is None:
        raise RuntimeError(
            "[session] compare_champion_challenger without spec in SessionState"
        )

    champion = ScoringBundle(
        model=tree,
        imputation=session._imputer.spec,
        predictor_spec=st.spec,
        target_classes=st.target_classes,
        target_class=st.target_class,
    )

    params = dict(session._last_train_params or {})
    if challenger_params:
        params.update(challenger_params)
    champion_mode = _effective_governance_mode(session)
    challenger_mode = classify_governance_mode(
        bool(params.get("apply_jeffreys", True)),
        params.get("pd_floor", 0.0005),
    )
    engine_name = challenger_engine or tree.method
    try:
        engine = _ENGINE_FACTORIES[engine_name]()
    except KeyError:
        raise ValueError(
            f"[session] unknown engine: {engine_name!r} "
            f"(valid: {sorted(_ENGINE_FACTORIES)})"
        ) from None
    if isinstance(engine, ChaidEngine) and session._custom_intervals:
        engine = ChaidEngine(
            alpha_merge=engine.alpha_merge,
            alpha_split=engine.alpha_split,
            exhaustive=engine.exhaustive,
            custom_intervals=session._custom_intervals,
            logger=engine._log,
        )

    builder = TreeBuilder(
        engine,
        target_type=params.get("target_type", TargetType.BINARY),
        target_class=st.target_class,
        class_labels=tree.class_labels,
        max_depth=params.get("max_depth", 4),
        min_child_size=params.get("min_child_size", 50),
        min_child_weight=params.get("min_child_weight"),
        pd_floor=params.get("pd_floor", 0.0005),
        apply_jeffreys=params.get("apply_jeffreys", True),
        weights=session._w_train,
        weight_col=session._w_col,
        population_col=st.population_col,
        population_ok_values=st.population_ok_values,
        seed=st.seed,
        logger=get_logger("builder"),
        validation_scheme=st.validation_scheme,
        train_frac=st.train_frac,
        cv_k=st.cv_k,
        stratify_by=st.stratify_by,
        binary_target_encoded=_is_non_01_binary(st),
    )
    challenger_model = builder.build(
        session._X_train, session._y_train, dict(st.spec)
    )
    challenger = ScoringBundle(
        model=challenger_model,
        imputation=session._imputer.spec,
        predictor_spec=st.spec,
        target_classes=st.target_classes,
        target_class=st.target_class,
    )

    df_eval = read_tabular_file(evaluation_csv)
    resolved_target = st.target if target is None else target
    request = ChampionChallengerRequest(
        champion=champion,
        challenger=challenger,
        dataset=df_eval,
        target=resolved_target,
        weight_col=weight_col,
        unseen_policy=unseen_policy,
        n_groups=n_groups,
    )
    comparison: ChampionChallengerResult = replace(
        compare_models(request),
        champion_governance_mode=champion_mode,
        challenger_governance_mode=challenger_mode,
    )
    result = asdict(comparison)
    session._log.info(
        "[session] compare_champion_challenger completed: %s",
        f"champion={comparison.champion_fingerprint}"
        f"|challenger={comparison.challenger_fingerprint}"
        f"|n_common={comparison.n_common_routed}",
    )
    return result


def _stamp_univariate_scope_header(
    session: Session, text: str, fmt: str
) -> str:
    """Stamp ``Model Scope: UNIVARIATE (<predictor>)`` on univariate rule exports.

    Leaves ``MULTIVARIATE`` exports byte-for-byte untouched (DEC-60 / DEC-27).
    """
    st = session._state
    if st.model_scope != "UNIVARIATE" or not st.univariate_predictor:
        return text
    pred_clean = _sanitize_comment(st.univariate_predictor)
    scope_text = f"Model Scope: UNIVARIATE ({pred_clean})"
    if fmt in ("sql", "sql_select", "sql_assign"):
        stamp_line = f"-- {scope_text}"
    elif fmt == "python":
        stamp_line = f"# {scope_text}"
    elif fmt == "decision":
        stamp_line = scope_text
    elif fmt == "markdown":
        stamp_line = f"**{scope_text}**"
    else:
        return text

    lines = text.splitlines()
    if not lines:
        return stamp_line
    if fmt == "markdown":
        # Insert after the top '# TreeGov Decision Tree' heading and blank line.
        insert_at = 2 if len(lines) >= 2 and lines[1] == "" else 1
    else:
        insert_at = 1
    trailing_nl = text.endswith("\n")
    updated = "\n".join([*lines[:insert_at], stamp_line, *lines[insert_at:]])
    return updated + "\n" if trailing_nl else updated


def export_to_sql(
    session: Session,
    *,
    unseen_policy: str = "exclude",
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str | None:
    """Export the active trained model as ANSI SQL (None if no model trained)."""
    tree = session.active_tree
    if tree is None:
        return None
    if session._imputer is None:
        raise RuntimeError(
            "[session] export_to_sql without cached imputer "
            "(partition() not executed)"
        )
    text = run_export_to_sql(
        tree,
        session._imputer.spec,
        unseen_policy=unseen_policy,
        governance_context=governance_context,
        include_surrogates=include_surrogates,
    )
    return _stamp_univariate_scope_header(session, text, "sql")


def export_to_python(
    session: Session,
    *,
    unseen_policy: str = "exclude",
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str | None:
    """Export the active trained model as a standalone Python module."""
    tree = session.active_tree
    if tree is None:
        return None
    if session._imputer is None:
        raise RuntimeError(
            "[session] export_to_python without cached imputer "
            "(partition() not executed)"
        )
    text = run_export_to_python(
        tree,
        session._imputer.spec,
        unseen_policy=unseen_policy,
        governance_context=governance_context,
        include_surrogates=include_surrogates,
    )
    return _stamp_univariate_scope_header(session, text, "python")


def export_to_markdown(
    session: Session,
    *,
    unseen_policy: str = "exclude",
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
) -> str | None:
    """Export the active trained model as a human-readable Markdown report."""
    tree = session.active_tree
    if tree is None:
        return None
    text = run_export_to_markdown(
        tree,
        unseen_policy=unseen_policy,
        governance_context=governance_context,
        include_surrogates=include_surrogates,
    )
    return _stamp_univariate_scope_header(session, text, "markdown")


def export_model_json(
    session: Session,
    *,
    governance_context: Mapping[str, object] | None = None,
) -> str | None:
    """Export the active model structure and governance metadata as JSON."""
    tree = session.active_tree
    if tree is None:
        return None
    metadata = _default_governance_metadata(session, extra=governance_context)
    return run_export_model_json(tree, governance_context=metadata)


def export_model_xml(
    session: Session,
    *,
    governance_context: Mapping[str, object] | None = None,
) -> str | None:
    """Export the active model structure and governance metadata as XML."""
    tree = session.active_tree
    if tree is None:
        return None
    metadata = _default_governance_metadata(session, extra=governance_context)
    return run_export_model_xml(tree, governance_context=metadata)


_ALLOWED_RULE_FORMATS: tuple[str, ...] = (
    "sql",
    "sql_select",
    "sql_assign",
    "python",
    "decision",
    "markdown",
)


def get_rules(
    session: Session,
    format: str = "markdown",
    node_id: int | None = None,
    unseen_policy: str = "exclude",
    *,
    governance_context: Mapping[str, object] | None = None,
    include_surrogates: bool = False,
    table_name: str = "scoring_table",
    use_labels: bool = True,
    node_ids: Sequence[int] | None = None,
) -> str | None:
    """Return formatted decision rules for the active model or selected node(s)."""
    tree = session.active_tree
    if tree is None:
        return None
    if node_id is not None and node_ids is not None:
        raise ValueError(
            "[session] get_rules: specify either node_id or node_ids, not both"
        )
    if format not in _ALLOWED_RULE_FORMATS:
        raise ValueError(
            f"[session] get_rules: invalid format {format!r} "
            f"(allowed: {_ALLOWED_RULE_FORMATS!r})"
        )

    resolved_single_node_id = node_id
    if format in ("sql", "sql_assign", "python", "markdown") and node_ids is not None:
        if isinstance(node_ids, (str, bytes)) or not isinstance(node_ids, Sequence):
            raise TypeError("[session] node_ids must be a sequence of ints")
        if len(node_ids) == 0:
            raise ValueError("[session] node_ids must be non-empty")
        if len(node_ids) > 1:
            raise ValueError(
                f"[session] get_rules({format!r}) supports at most one node_id; "
                "use 'sql_select' or 'decision' for multiple node_ids"
            )
        resolved_single_node_id = node_ids[0]

    if format == "markdown":
        text = run_export_to_markdown(
            tree,
            unseen_policy=unseen_policy,
            node_id=resolved_single_node_id,
            governance_context=governance_context,
            include_surrogates=include_surrogates,
        )
    elif format == "decision":
        imp_spec = None if session._imputer is None else session._imputer.spec
        text = run_export_to_decision(
            tree,
            imp_spec,
            unseen_policy=unseen_policy,
            node_id=node_id,
            node_ids=node_ids,
            use_labels=use_labels,
            governance_context=governance_context,
            include_surrogates=include_surrogates,
        )
    else:
        if session._imputer is None:
            raise RuntimeError(
                f"[session] get_rules({format!r}) without cached imputer "
                "(partition() not executed)"
            )
        if format == "sql":
            text = run_export_to_sql(
                tree,
                session._imputer.spec,
                unseen_policy=unseen_policy,
                node_id=resolved_single_node_id,
                governance_context=governance_context,
                include_surrogates=include_surrogates,
            )
        elif format == "sql_select":
            text = run_export_to_sql_select(
                tree,
                session._imputer.spec,
                table_name=table_name,
                unseen_policy=unseen_policy,
                node_id=node_id,
                node_ids=node_ids,
                governance_context=governance_context,
                include_surrogates=include_surrogates,
            )
        elif format == "sql_assign":
            text = run_export_to_sql_assign(
                tree,
                session._imputer.spec,
                table_name=table_name,
                unseen_policy=unseen_policy,
                node_id=resolved_single_node_id,
                governance_context=governance_context,
                include_surrogates=include_surrogates,
            )
        else:
            text = run_export_to_python(
                tree,
                session._imputer.spec,
                unseen_policy=unseen_policy,
                node_id=resolved_single_node_id,
                governance_context=governance_context,
                include_surrogates=include_surrogates,
            )
    text = _stamp_univariate_scope_header(session, text, format)
    session._log.info(
        "[session] get_rules: format=%s node_id=%s node_ids=%s surrogates=%s n_chars=%d",
        format,
        node_id,
        None if node_ids is None else list(node_ids),
        include_surrogates,
        len(text),
    )
    return text
