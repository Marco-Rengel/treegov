"""Transactional session state facade with zero-state invariant (TreeGov, backend_v3).

State machine: EMPTY -> DATA_LOADED -> SPEC_FIXED -> PARTITIONED -> TRAINED
-> OOT_LOADED -> OOT_EVALUATED. Delegates domain logic to six private modules
(BR-06 / DEC-39) under a strict validate-then-commit protocol (MAY-02).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum, auto
from types import MappingProxyType
from typing import Any

import numpy as np
import pandas as pd

from . import (
    _session_data,
    _session_interventions,
    _session_modeling,
    _session_reporting,
    _session_scoring,
    _session_univariate,
    _session_validation,
)
from ._session_univariate import UnivariateCancelledError
from .chaid_engine import ChaidEngine
from .crt_engine import CrtEngine
from .engine_registry import (
    descriptor_to_dict,
    get_engine_descriptor as _get_engine_descriptor,
    list_engine_descriptors as _list_engine_descriptors,
)
from .imputation import TrainOnlyImputer
from .log_config import get_logger
from .project_io import load_project, save_project, validate_project_manifest
from .quest_engine import QuestEngine
from .stability import OOTReport
from .tree_builder import TreeModel
from .types import PredictorType, TargetType
from .validation import OOSMetrics

__all__ = [
    "FlowState", "PredictorType", "SessionState", "Session", "TargetType",
    "UnivariateCancelledError",
    "load_project", "save_project", "validate_project_manifest",
]

_ENGINE_FACTORIES = {
    "CHAID": ChaidEngine,
    "CHAID_EXHAUSTIVE": lambda: ChaidEngine(exhaustive=True),
    "CRT": CrtEngine,
    "QUEST": QuestEngine,
}


class FlowState(Enum):
    """States of the transactional TreeGov pipeline."""

    EMPTY = auto()
    DATA_LOADED = auto()
    SPEC_FIXED = auto()
    PARTITIONED = auto()
    TRAINED = auto()
    OOT_LOADED = auto()
    OOT_EVALUATED = auto()


@dataclass(frozen=True)
class SessionState:
    """Immutable session snapshot; all fields are hashable by construction."""

    state: FlowState = FlowState.EMPTY
    csv_path: str | None = None
    n_rows: int | None = None
    n_cols: int | None = None
    target: str | None = None
    target_classes: tuple = ()
    spec: tuple[tuple[str, PredictorType], ...] | None = None
    train_idx: tuple[int, ...] | None = None
    test_idx: tuple[int, ...] | None = None
    train_frac: float | None = None
    seed: int | None = None
    tree: TreeModel | None = None
    pruned_tree: TreeModel | None = None
    prune_alpha: float | None = None
    oos_metrics: OOSMetrics | None = None
    n_oot: int | None = None
    temporal_verified: bool | None = None
    oot_report: OOTReport | None = None
    oot_source: str | None = None
    target_class: int | str | None = None
    class_labels: tuple[tuple[int | str, str], ...] = ()
    cost_matrix: tuple[tuple[float, ...], ...] = ()
    population_col: str | None = None
    population_ok_values: tuple[str, ...] = ()
    n_excluded_population: int = 0
    population_breakdown: tuple[tuple[str, int], ...] = ()
    n_excluded_population_oot: int = 0
    population_breakdown_oot: tuple[tuple[str, int], ...] = ()
    manual_overrides: tuple[tuple[str, int, str, str, str, str], ...] = ()
    event_log: tuple[str, ...] = ("init/state=EMPTY",)
    validation_scheme: str = "holdout"
    cv_k: int | None = None
    cv_folds: tuple[tuple[tuple[int, ...], tuple[int, ...]], ...] = ()
    model_scope: str = "MULTIVARIATE"
    univariate_predictor: str | None = None
    stratify_by: str = "count"
    priors_mode: str = "training"
    priors_vector: tuple[float, ...] = ()
    adjust_priors_by_costs: bool = False


class Session:
    """Transactional session orchestrator (public Facade over SessionState)."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._log = logger if logger is not None else get_logger("session")
        self._state = SessionState()
        self._df: pd.DataFrame | None = None
        self._X_train = None
        self._X_test = None
        self._y_train = None
        self._y_test = None
        self._imputer: TrainOnlyImputer | None = None
        self._X_oot = None
        self._y_oot = None
        self._df_oot: pd.DataFrame | None = None
        self._w_train: np.ndarray | None = None
        self._w_test: np.ndarray | None = None
        self._w_oot: np.ndarray | None = None
        self._w_col: str | None = None
        self._pop_col: str | None = None
        self._pop_ok_values: tuple[str, ...] | None = None
        self._last_train_params: dict | None = None
        self._last_train_engine: Any = None
        self._cv_report: dict | None = None
        self._cv_engine = None
        self._custom_intervals: dict[str, tuple[float, ...]] | None = None
        self._override_tree_history: list[TreeModel] = []
        self._univariate_models: dict[str, TreeModel] = {}
        self._univariate_meta: dict[str, Any] | None = None
        self._univariate_study_session: Session | None = None
        self._auto_prune_report: dict[str, Any] | None = None

    @property
    def state(self) -> SessionState:
        """Current immutable session snapshot."""
        return self._state

    @property
    def active_tree(self) -> TreeModel | None:
        """Active tree model: pruned_tree if pruned, otherwise tree."""
        st = self._state
        return st.pruned_tree if st.pruned_tree is not None else st.tree

    @property
    def class_labels_dict(self) -> dict[int | str, str]:
        """Dict view of class value -> human label mapping."""
        return dict(self._state.class_labels)

    @property
    def univariate_models(self) -> Mapping[str, TreeModel]:
        """Read-only view of the persisted univariate TreeModel catalog."""
        return MappingProxyType(self._univariate_models)

    @property
    def model_scope(self) -> str:
        """Immutable model scope provenance ('MULTIVARIATE' or 'UNIVARIATE')."""
        return self._state.model_scope

    @property
    def univariate_predictor(self) -> str | None:
        """Target predictor name when model_scope == 'UNIVARIATE', else None."""
        return self._state.univariate_predictor

    def _clear_univariate_catalog(self) -> None:
        """Atomically clear cached univariate models, metadata, and study cache."""
        self._univariate_models = {}
        self._univariate_meta = None
        self._univariate_study_session = None

    def reset_to_data_loaded(self) -> SessionState:
        """Reset session to DATA_LOADED while keeping the cached DataFrame."""
        if self._df is None:
            raise ValueError("[session] reset_to_data_loaded in EMPTY state")
        self._X_train = self._X_test = None
        self._y_train = self._y_test = None
        self._imputer = None
        self._X_oot = self._y_oot = None
        self._df_oot = None
        self._w_train = self._w_test = self._w_oot = None
        self._w_col = None
        self._pop_col = None
        self._pop_ok_values = None
        self._last_train_params = None
        self._last_train_engine = None
        self._cv_report = None
        self._cv_engine = None
        self._custom_intervals = None
        self._override_tree_history = []
        self._auto_prune_report = None
        self._clear_univariate_catalog()
        self._state = SessionState(
            state=FlowState.DATA_LOADED,
            csv_path=self._state.csv_path,
            n_rows=self._state.n_rows,
            n_cols=self._state.n_cols,
            event_log=(*self._state.event_log, "reset_to_data_loaded"),
        )
        self._log.info("[session] reset_to_data_loaded | estado=DATA_LOADED")
        return self._state

    # -- Declarative engine registry queries (DEC-66) ----------------------

    def list_engines(self) -> list[dict[str, Any]]:
        """Return JSON-safe descriptors for all registered white-box engines."""
        return [
            descriptor_to_dict(desc) for desc in _list_engine_descriptors()
        ]

    def get_engine_descriptor(self, engine_id: str) -> dict[str, Any]:
        """Return the JSON-safe EngineDescriptor dict for ``engine_id``."""
        return descriptor_to_dict(_get_engine_descriptor(engine_id))

    # -- Data ingestion, profiling, and specification ----------------------

    def load_dataset(self, csv_path: str) -> SessionState:
        return _session_data.load_dataset(self, csv_path)

    def describe_dataset(self) -> tuple[tuple[str, ...], dict[str, str]]:
        return _session_data.describe_dataset(self)

    def describe_all_variables(
        self,
        *,
        max_categories: int = 200,
        promote_target: bool = False,
    ) -> list[dict[str, object]]:
        return _session_data.describe_all_variables(
            self,
            max_categories=max_categories,
            promote_target=promote_target,
        )

    def describe_target(self, target: str) -> dict:
        return _session_data.describe_target(self, target)

    def describe_weight_column(self, col: str) -> dict:
        return _session_data.describe_weight_column(self, col)

    def describe_population_column(self, col: str) -> dict:
        return _session_data.describe_population_column(self, col)

    def get_data_preview(self, n_rows: int = 50) -> dict:
        return _session_data.get_data_preview(self, n_rows=n_rows)

    @staticmethod
    def _cell_native(v: Any) -> Any:
        return _session_data._cell_native(v)

    def _coerce_target_series(self, series: pd.Series) -> pd.Series:
        return _session_data._coerce_target_series(self, series)

    def _translate_y_to_internal(self, y: np.ndarray) -> np.ndarray:
        return _session_data._translate_y_to_internal(self, y)

    def fix_spec(
        self, target: str, spec: dict[str, PredictorType] | None = None,
        *, predictors: Sequence[str] | None = None,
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
        return _session_data.fix_spec(
            self, target, spec, predictors=predictors,
            target_class=target_class, class_labels=class_labels,
            weight_col=weight_col, population_col=population_col,
            population_ok_values=population_ok_values, cost_matrix=cost_matrix,
            intervals=intervals, priors=priors,
            adjust_priors_by_costs=adjust_priors_by_costs,
        )

    def _population_ok_indices(self) -> np.ndarray:
        return _session_data._population_ok_indices(self)

    # -- Partitioning, training, and univariate analysis -------------------

    def partition(
        self, train_frac: float = 0.7, seed: int = 42,
        *, scheme: str = "holdout", k: int = 5,
        stratify_by: str = "count",
    ) -> SessionState:
        return _session_modeling.partition(
            self, train_frac, seed, scheme=scheme, k=k,
            stratify_by=stratify_by,
        )

    def _partition_cv(
        self, *, seed: int, k: int, stratify_by: str = "count"
    ) -> SessionState:
        return _session_modeling._partition_cv(
            self, seed=seed, k=k, stratify_by=stratify_by
        )

    def _partition_none(self, *, seed: int) -> SessionState:
        return _session_modeling._partition_none(self, seed=seed)

    def train(
        self,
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
        return _session_modeling.train(
            self, engine, target_type=target_type, max_depth=max_depth,
            min_parent_size=min_parent_size,
            min_child_size=min_child_size, min_child_weight=min_child_weight,
            pd_floor=pd_floor, apply_jeffreys=apply_jeffreys,
            engine_params=engine_params,
        )

    def grow_and_prune(
        self,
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
        return _session_modeling.grow_and_prune(
            self,
            engine,
            target_type=target_type,
            max_depth=max_depth,
            min_parent_size=min_parent_size,
            min_child_size=min_child_size,
            min_child_weight=min_child_weight,
            pd_floor=pd_floor,
            apply_jeffreys=apply_jeffreys,
            engine_params=engine_params,
            se_multiplier=se_multiplier,
        )

    def get_univariate_trees(
        self,
        max_depth: int = 3,
        *,
        predictors: Sequence[str] | None = None,
        progress_callback: Callable[[int, int, str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> list[dict[str, Any]]:
        return _session_univariate.get_univariate_trees(
            self,
            max_depth=max_depth,
            predictors=predictors,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
        )

    def run_univariate_study(
        self,
        *,
        target_col: str | None = None,
        target_class: object | None = None,
        target_label: str | None = None,
        class_labels: Mapping[object, str] | None = None,
        predictors: Sequence[str] | None = None,
        spec: Mapping[str, PredictorType] | None = None,
        method: str | None = None,
        max_depth: int = 3,
        min_parent_size: int | None = None,
        min_child_size: int | None = None,
        min_child_weight: float | None = None,
        validation_scheme: str | None = None,
        train_frac: float | None = None,
        cv_k: int | None = None,
        seed: int | None = None,
        governance_mode: str | None = None,
        pd_floor: float | None = None,
        apply_jeffreys: bool | None = None,
        weight_col: str | None = None,
        population_col: str | None = None,
        population_ok_values: Sequence[str] | None = None,
        engine_params: Mapping[str, object] | None = None,
        intervals: Mapping[str, Sequence[float]] | None = None,
        progress_callback: Callable[[int, int, str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> list[dict[str, Any]]:
        return _session_univariate.run_univariate_study(
            self,
            target_col=target_col,
            target_class=target_class,
            target_label=target_label,
            class_labels=class_labels,
            predictors=predictors,
            spec=spec,
            method=method,
            max_depth=max_depth,
            min_parent_size=min_parent_size,
            min_child_size=min_child_size,
            min_child_weight=min_child_weight,
            validation_scheme=validation_scheme,
            train_frac=train_frac,
            cv_k=cv_k,
            seed=seed,
            governance_mode=governance_mode,
            pd_floor=pd_floor,
            apply_jeffreys=apply_jeffreys,
            weight_col=weight_col,
            population_col=population_col,
            population_ok_values=population_ok_values,
            engine_params=engine_params,
            intervals=intervals,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
        )

    def get_univariate_model(self, predictor: str) -> TreeModel:
        return _session_univariate.get_univariate_model(self, predictor)

    def get_univariate_bins_table(
        self,
        predictors: Sequence[str] | None = None,
        *,
        logit_eps: float | None = None,
    ) -> list[dict[str, Any]]:
        return _session_univariate.get_univariate_bins_table(
            self, predictors=predictors, logit_eps=logit_eps
        )

    def export_univariate_bins_csv(
        self,
        output_path: str,
        predictors: Sequence[str] | None = None,
        *,
        logit_eps: float | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _session_univariate.export_univariate_bins_csv(
            self,
            output_path,
            predictors=predictors,
            logit_eps=logit_eps,
            overwrite=overwrite,
        )

    def get_univariate_rules_bundle(
        self,
        predictors: Sequence[str] | None = None,
        *,
        fmt: str = "sql",
        unseen_policy: str = "majority",
        table_name: str = "dataset",
        use_labels: bool = True,
        governance_context: Mapping[str, object] | None = None,
    ) -> str:
        return _session_univariate.get_univariate_rules_bundle(
            self,
            predictors=predictors,
            fmt=fmt,
            unseen_policy=unseen_policy,
            table_name=table_name,
            use_labels=use_labels,
            governance_context=governance_context,
        )

    def create_univariate_child_session(
        self,
        predictor: str,
        *,
        max_depth: int | None = None,
    ) -> Session:
        return _session_univariate.create_univariate_child_session(
            self, predictor, max_depth=max_depth
        )

    def export_univariate_features(
        self,
        output_path: str,
        *,
        predictors: Sequence[str] | None = None,
        top_n: int | None = None,
        rank_by: str = "gini",
        max_depth: int | None = None,
        include_pd: bool = True,
        include_node: bool = False,
        include_bin: bool = True,
        include_logit_pd: bool = False,
        include_target: bool = True,
        include_id_cols: Sequence[str] | None = None,
        row_scope: str = "all",
        include_oot_in_all: bool = False,
        file_format: str | None = None,
        unseen_policy: str = "exclude",
        sql_output_path: str | None = None,
        table_name: str = "scoring_table",
        logit_eps: float | None = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return _session_univariate.export_univariate_features(
            self,
            output_path,
            predictors=predictors,
            top_n=top_n,
            rank_by=rank_by,
            max_depth=max_depth,
            include_pd=include_pd,
            include_node=include_node,
            include_bin=include_bin,
            include_logit_pd=include_logit_pd,
            include_target=include_target,
            include_id_cols=include_id_cols,
            row_scope=row_scope,
            include_oot_in_all=include_oot_in_all,
            file_format=file_format,
            unseen_policy=unseen_policy,
            sql_output_path=sql_output_path,
            table_name=table_name,
            logit_eps=logit_eps,
            overwrite=overwrite,
        )

    def export_univariate_sql(
        self,
        *,
        predictors: Sequence[str] | None = None,
        top_n: int | None = None,
        rank_by: str = "gini",
        max_depth: int | None = None,
        include_pd: bool = True,
        include_node: bool = False,
        include_bin: bool = True,
        include_logit_pd: bool = False,
        unseen_policy: str = "exclude",
        table_name: str = "scoring_table",
        logit_eps: float | None = None,
        governance_context: Mapping[str, object] | None = None,
    ) -> str:
        return _session_univariate.export_univariate_sql(
            self,
            predictors=predictors,
            top_n=top_n,
            rank_by=rank_by,
            max_depth=max_depth,
            include_pd=include_pd,
            include_node=include_node,
            include_bin=include_bin,
            include_logit_pd=include_logit_pd,
            unseen_policy=unseen_policy,
            table_name=table_name,
            logit_eps=logit_eps,
            governance_context=governance_context,
        )

    # -- Validation (OOS, CV, OOT) -----------------------------------------

    def get_oos_oot_report(self) -> dict | None:
        return _session_validation.get_oos_oot_report(self)

    def evaluate_oos(self, *, n_groups: int = 10) -> SessionState | dict:
        return _session_validation.evaluate_oos(self, n_groups=n_groups)

    def _evaluate_oos_cv(self, *, n_groups: int) -> dict:
        return _session_validation._evaluate_oos_cv(self, n_groups=n_groups)

    def get_cv_report(self) -> dict | None:
        return _session_validation.get_cv_report(self)

    def load_oot(self, csv_path: str, *, time_col: str | None = None) -> SessionState:
        return _session_validation.load_oot(self, csv_path, time_col=time_col)

    def evaluate_oot(
        self, *, n_groups: int = 10, weight_oot: bool = True
    ) -> SessionState:
        return _session_validation.evaluate_oot(
            self, n_groups=n_groups, weight_oot=weight_oot
        )

    # -- Reporting, summary, and node cases --------------------------------

    def _routed_partition(self, partition: str) -> tuple[Any, Any, str]:
        return _session_reporting._routed_partition(self, partition)

    def _partition_weights(self, partition: str) -> np.ndarray | None:
        return _session_reporting._partition_weights(self, partition)

    def get_gains_table(
        self, *, partition: str = "oos", by: str = "leaf", n_buckets: int = 10,
        tie: str = "preserve", seed: int | None = None,
        hold_training_order: bool = False,
    ) -> dict[str, Any] | None:
        return _session_reporting.get_gains_table(
            self, partition=partition, by=by, n_buckets=n_buckets,
            tie=tie, seed=seed, hold_training_order=hold_training_order,
        )

    def get_classification_matrix(
        self, *, partition: str = "oos", threshold: float = 0.5
    ) -> dict[str, Any] | None:
        return _session_reporting.get_classification_matrix(
            self, partition=partition, threshold=threshold
        )

    def get_summary(self) -> dict | None:
        return _session_reporting.get_summary(self)

    def get_validation_status(self) -> dict[str, Any]:
        return _session_reporting.get_validation_status(self)

    def _node_cases_source(
        self, partition: str,
    ) -> tuple[pd.DataFrame, pd.DataFrame | None, str]:
        return _session_reporting._node_cases_source(self, partition)

    def get_tree_sample_stats(self, partition: str = "oos") -> dict[int, dict[str, object]]:
        return _session_reporting.get_tree_sample_stats(self, partition=partition)

    def get_node_cases(
        self, node_id: int | None = None, *, partition: str = "train",
        n_rows: int = 50, offset: int = 0, node_ids: Sequence[int] | None = None,
    ) -> dict:
        return _session_reporting.get_node_cases(
            self, node_id, partition=partition, n_rows=n_rows,
            offset=offset, node_ids=node_ids,
        )

    # -- Pruning and manual interventions ----------------------------------

    def prune(self, alpha: float) -> SessionState:
        return _session_interventions.prune(self, alpha)

    def unprune(self) -> SessionState:
        return _session_interventions.unprune(self)

    def auto_prune(self, *, se_multiplier: float = 1.0) -> dict[str, Any]:
        return _session_interventions.auto_prune(
            self, se_multiplier=se_multiplier
        )

    def get_prune_sequence(self) -> list[dict[str, Any]]:
        return _session_interventions.get_prune_sequence(self)

    def get_unpruned_tree_stats(self) -> dict[str, Any] | None:
        return _session_interventions.get_unpruned_tree_stats(self)

    def _reindex_tree(self, model: TreeModel, nodes: Sequence, new_fp: str) -> TreeModel:
        return _session_interventions._reindex_tree(self, model, nodes, new_fp)

    def intervene_node(
        self, node_id: int, action: str, payload: dict | None = None,
        *, strict_audit: bool = False,
    ) -> SessionState:
        return _session_interventions.intervene_node(
            self, node_id, action, payload=payload, strict_audit=strict_audit
        )

    # -- Scoring, ECL, champion-challenger, and exports --------------------

    def score_batch(
        self, csv_path: str, output_path: str, *, unseen_policy: str = "exclude",
        chunksize: int = 50000, include_rules: bool = True,
    ) -> dict[str, Any]:
        return _session_scoring.score_batch(
            self, csv_path, output_path, unseen_policy=unseen_policy,
            chunksize=chunksize, include_rules=include_rules,
        )

    def calculate_ecl(
        self, csv_path: str, *, pd_column: str = "pd_current",
        eir: float | None = None,
    ) -> dict[str, Any]:
        return _session_scoring.calculate_ecl(
            self, csv_path, pd_column=pd_column, eir=eir
        )

    def compare_champion_challenger(
        self, evaluation_csv: str, *, challenger_engine: str | None = None,
        challenger_params: dict | None = None, target: str | None = None,
        weight_col: str | None = None, unseen_policy: str = "exclude",
        n_groups: int = 10,
    ) -> dict[str, Any]:
        return _session_scoring.compare_champion_challenger(
            self, evaluation_csv, challenger_engine=challenger_engine,
            challenger_params=challenger_params, target=target,
            weight_col=weight_col, unseen_policy=unseen_policy, n_groups=n_groups,
        )

    def export_to_sql(
        self, *, unseen_policy: str = "exclude",
        governance_context: Mapping[str, object] | None = None,
        include_surrogates: bool = False,
    ) -> str | None:
        return _session_scoring.export_to_sql(
            self, unseen_policy=unseen_policy,
            governance_context=governance_context,
            include_surrogates=include_surrogates,
        )

    def export_to_python(
        self, *, unseen_policy: str = "exclude",
        governance_context: Mapping[str, object] | None = None,
        include_surrogates: bool = False,
    ) -> str | None:
        return _session_scoring.export_to_python(
            self, unseen_policy=unseen_policy,
            governance_context=governance_context,
            include_surrogates=include_surrogates,
        )

    def export_to_markdown(
        self, *, unseen_policy: str = "exclude",
        governance_context: Mapping[str, object] | None = None,
        include_surrogates: bool = False,
    ) -> str | None:
        return _session_scoring.export_to_markdown(
            self, unseen_policy=unseen_policy,
            governance_context=governance_context,
            include_surrogates=include_surrogates,
        )

    def export_model_json(
        self, *, governance_context: Mapping[str, object] | None = None,
    ) -> str | None:
        return _session_scoring.export_model_json(
            self, governance_context=governance_context
        )

    def export_model_xml(
        self, *, governance_context: Mapping[str, object] | None = None,
    ) -> str | None:
        return _session_scoring.export_model_xml(
            self, governance_context=governance_context
        )

    def get_rules(
        self, format: str = "markdown", node_id: int | None = None,
        unseen_policy: str = "exclude", *,
        governance_context: Mapping[str, object] | None = None,
        include_surrogates: bool = False,
        table_name: str = "scoring_table",
        use_labels: bool = True,
        node_ids: Sequence[int] | None = None,
    ) -> str | None:
        return _session_scoring.get_rules(
            self, format=format, node_id=node_id, unseen_policy=unseen_policy,
            governance_context=governance_context,
            include_surrogates=include_surrogates,
            table_name=table_name,
            use_labels=use_labels,
            node_ids=node_ids,
        )

    # -- Internal state-machine guards -------------------------------------

    def _require(self, esperado: FlowState, accion: str) -> None:
        if self._state.state is not esperado:
            raise ValueError(
                f"[session] illegal transition '{accion}' in state "
                f"{self._state.state.name} (requires {esperado.name})"
            )

    def _commit(self, nuevo: FlowState, evento: str, **campos) -> SessionState:
        """Atomic transition: build and replace SessionState, then log event."""
        event_log = (*self._state.event_log, evento)
        self._state = replace(
            self._state, state=nuevo, event_log=event_log, **campos
        )
        self._log.info("[session] %s | estado=%s", evento, nuevo.name)
        return self._state
