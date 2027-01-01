"""Transactional session state facade with zero-state invariant (TreeGov, treegov.core).

State machine: EMPTY -> DATA_LOADED -> SPEC_FIXED -> PARTITIONED -> TRAINED
-> OOT_LOADED -> OOT_EVALUATED. Delegates domain logic to six private modules
(BR-06 / DEC-39) under a strict validate-then-commit protocol (MAY-02).
"""

from __future__ import annotations

import copy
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
    _session_structure,
    _session_univariate,
    _session_validation,
)
from ._session_univariate import UnivariateCancelledError
from .chaid_engine import ChaidEngine
from .crt_engine import CrtEngine
from .engine_registry import (
    descriptor_to_dict,
    get_engine_descriptor as _get_engine_descriptor,
    instantiate_engine as _instantiate_engine,
    list_engine_descriptors as _list_engine_descriptors,
)
from .imputation import ImputationSpec, TrainOnlyImputer
from .log_config import get_logger
from .project_io import (
    deserialize_imputation_spec,
    deserialize_tree_model,
    load_project,
    save_project,
    serialize_imputation_spec,
    serialize_tree_model,
    validate_project_manifest,
)
from .quest_engine import QuestEngine
from .splitting import stratified_kfold, stratified_split
from .stability import OOTReport
from .tree_builder import TreeModel
from .types import PredictorType, TargetType
from .validation import OOSMetrics

__all__ = [
    "FlowState", "PredictorType", "SessionState", "Session", "TargetType",
    "UnivariateCancelledError",
    "deserialize_imputation_spec", "deserialize_tree_model",
    "load_project", "save_project",
    "serialize_imputation_spec", "serialize_tree_model",
    "validate_project_manifest",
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
        self._override_tree_history: list[Any] = []
        self._override_redo_history: list[Any] = []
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

    @property
    def can_undo_intervention(self) -> bool:
        """True if at least one manual intervention snapshot can be undone."""
        return bool(self._override_tree_history)

    @property
    def can_redo_intervention(self) -> bool:
        """True if at least one undone intervention snapshot can be re-applied."""
        return bool(self._override_redo_history)

    def _clear_univariate_catalog(self) -> None:
        """Atomically clear cached univariate models, metadata, and study cache."""
        self._univariate_models = {}
        self._univariate_meta = None
        self._univariate_study_session = None

    def _clear_modeling_caches(self) -> None:
        """Clear all post-load modeling, evaluation, override, and univariate caches."""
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
        self._override_redo_history = []
        self._auto_prune_report = None
        self._clear_univariate_catalog()

    def reset_session(self) -> SessionState:
        """Reset session completely to EMPTY, clearing the dataset and all caches."""
        self._df = None
        self._clear_modeling_caches()
        self._state = SessionState(
            state=FlowState.EMPTY,
            event_log=(*self._state.event_log, "reset_session"),
        )
        self._log.info("[session] reset_session | state=EMPTY")
        return self._state

    def reset_to_data_loaded(self) -> SessionState:
        """Reset session to DATA_LOADED while keeping the cached DataFrame."""
        if self._df is None:
            raise ValueError("[session] reset_to_data_loaded in EMPTY state")
        self._clear_modeling_caches()
        self._state = SessionState(
            state=FlowState.DATA_LOADED,
            csv_path=self._state.csv_path,
            n_rows=self._state.n_rows,
            n_cols=self._state.n_cols,
            event_log=(*self._state.event_log, "reset_to_data_loaded"),
        )
        self._log.info("[session] reset_to_data_loaded | state=DATA_LOADED")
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

    def evaluate_oos(
        self, *, n_groups: int = 10, unseen_policy: str = "exclude"
    ) -> SessionState | dict:
        return _session_validation.evaluate_oos(
            self, n_groups=n_groups, unseen_policy=unseen_policy
        )

    def _evaluate_oos_cv(
        self, *, n_groups: int, unseen_policy: str = "exclude"
    ) -> dict:
        return _session_validation._evaluate_oos_cv(
            self, n_groups=n_groups, unseen_policy=unseen_policy
        )

    def get_cv_report(self) -> dict | None:
        return _session_validation.get_cv_report(self)

    def load_oot(self, csv_path: str, *, time_col: str | None = None) -> SessionState:
        return _session_validation.load_oot(self, csv_path, time_col=time_col)

    def evaluate_oot(
        self,
        *,
        n_groups: int = 10,
        weight_oot: bool = True,
        unseen_policy: str = "exclude",
    ) -> SessionState:
        return _session_validation.evaluate_oot(
            self,
            n_groups=n_groups,
            weight_oot=weight_oot,
            unseen_policy=unseen_policy,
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

    def get_node_sample_breakdown(self, sample: str) -> dict[int, dict[str, object]]:
        return _session_reporting.get_node_sample_breakdown(self, sample)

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

    def undo_last_intervention(self) -> SessionState:
        return _session_interventions.undo_last_intervention(self)

    def redo_last_intervention(self) -> SessionState:
        return _session_interventions.redo_last_intervention(self)

    # -- Interactive tree growth & node-level editing (DEC-73..75) ---------

    def grow_one_level(
        self, node_id: int | None = None, *, category: str, reason: str
    ) -> SessionState:
        return _session_structure.grow_one_level(
            self, node_id=node_id, category=category, reason=reason
        )

    def grow_branch(
        self, node_id: int, *, max_additional_depth: int | None = None,
        category: str, reason: str,
    ) -> SessionState:
        return _session_structure.grow_branch(
            self, node_id, max_additional_depth=max_additional_depth,
            category=category, reason=reason,
        )

    def remove_branch(
        self, node_id: int, *, category: str, reason: str
    ) -> SessionState:
        return _session_structure.remove_branch(
            self, node_id, category=category, reason=reason
        )

    def remove_one_level(self, *, category: str, reason: str) -> SessionState:
        return _session_structure.remove_one_level(
            self, category=category, reason=reason
        )

    def move_node_sibling(
        self, node_id: int, direction: str, *, category: str, reason: str
    ) -> SessionState:
        return _session_structure.move_node_sibling(
            self, node_id, direction, category=category, reason=reason
        )

    def list_node_candidates(self, node_id: int) -> dict[str, Any]:
        return _session_structure.list_node_candidates(self, node_id)

    def select_predictor(
        self, node_id: int, predictor: str, *, category: str, reason: str
    ) -> SessionState:
        return _session_structure.select_predictor(
            self, node_id, predictor, category=category, reason=reason
        )

    def select_surrogate(
        self, node_id: int, surrogate_index: int, *, category: str, reason: str
    ) -> SessionState:
        return _session_structure.select_surrogate(
            self, node_id, surrogate_index, category=category, reason=reason
        )

    def preview_split(
        self, node_id: int, predictor: str, split_spec: Mapping[str, object]
    ) -> dict[str, Any]:
        return _session_structure.preview_split(self, node_id, predictor, split_spec)

    def define_split(
        self, node_id: int, predictor: str, split_spec: Mapping[str, object],
        *, category: str, reason: str,
    ) -> SessionState:
        return _session_structure.define_split(
            self, node_id, predictor, split_spec, category=category, reason=reason
        )

    def grow_node(
        self, action: str, node_id: int | None = None,
        max_additional_depth: int | None = None, *, category: str, reason: str,
    ) -> SessionState:
        return _session_structure.grow_node(
            self, action, node_id=node_id,
            max_additional_depth=max_additional_depth,
            category=category, reason=reason,
        )

    def edit_node_split(
        self, action: str, node_id: int, predictor: str | None = None,
        surrogate_index: int | None = None,
        split_spec: Mapping[str, object] | None = None,
        *, category: str, reason: str,
    ) -> SessionState:
        return _session_structure.edit_node_split(
            self, action, node_id, predictor=predictor,
            surrogate_index=surrogate_index, split_spec=split_spec,
            category=category, reason=reason,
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

    @staticmethod
    def _parse_target_type(raw: object, n_classes: int) -> TargetType:
        """Resolve serialized or enum target_type into a canonical TargetType."""
        if isinstance(raw, TargetType):
            return raw
        if isinstance(raw, str):
            norm = raw.strip().lower()
            if norm.startswith("targettype."):
                norm = norm.split(".", 1)[1]
            if norm == "binary":
                return TargetType.BINARY
            if norm == "categorical":
                return TargetType.CATEGORICAL
            if norm == "continuous":
                return TargetType.CONTINUOUS
        return TargetType.BINARY if n_classes == 2 else TargetType.CATEGORICAL

    def rehydrate_live_training_cache(
        self,
        df: pd.DataFrame | None,
        *,
        partition: Mapping[str, object] | None = None,
        train_params: Mapping[str, object] | None = None,
        engine_params: Mapping[str, object] | None = None,
        weight_col: str | None = None,
        population_col: str | None = None,
        population_ok_values: Sequence[str] | None = None,
        intervals: Mapping[str, Sequence[float]] | None = None,
        dataset_n_rows: int | None = None,
    ) -> bool:
        """Non-destructively rehydrate live training caches for a restored tree (DEC-80).

        Deterministically reconstructs ``_df``, ``_X_train``, ``_y_train``,
        ``_w_train``, ``_X_test``, ``_y_test``, ``_w_test``, ``_last_train_engine``,
        and ``_last_train_params`` for ``MULTIVARIATE`` trees without ever mutating
        or retraining the persisted ``tree``, ``pruned_tree``, ``params_fingerprint``,
        or ``manual_overrides``.

        Returns ``True`` when live caches were successfully rehydrated, or ``False``
        when cleanly falling back to read-only inspection mode (``_last_train_engine``
        remains ``None`` without raising).
        """
        st = self._state
        tree_obj = st.tree
        if (
            tree_obj is None
            or st.model_scope != "MULTIVARIATE"
            or df is None
            or not isinstance(df, pd.DataFrame)
            or len(df) == 0
        ):
            return False

        if dataset_n_rows is not None and len(df) != int(dataset_n_rows):
            return False

        target = st.target
        spec_items = st.spec
        if not target or not spec_items:
            return False

        spec_d = dict(spec_items)
        required_cols = [target, *spec_d.keys()]
        if weight_col is not None:
            required_cols.append(weight_col)
        if population_col is not None:
            required_cols.append(population_col)
        if any(col not in df.columns for col in required_cols):
            return False

        part = dict(partition) if isinstance(partition, Mapping) else {}
        scheme = str(
            part.get("scheme")
            or part.get("validation_scheme")
            or st.validation_scheme
            or "holdout"
        ).strip().lower()
        if scheme not in ("holdout", "cv", "none"):
            return False

        raw_seed = part.get("seed", st.seed)
        raw_tf = part.get("train_frac", st.train_frac)
        raw_cv_k = part.get("k", part.get("cv_k", st.cv_k))
        stratify_by = str(
            part.get("stratify_by") or st.stratify_by or "count"
        ).strip().lower()
        if stratify_by not in ("count", "weight"):
            return False
        if stratify_by == "weight" and (weight_col is None or scheme == "none"):
            return False

        try:
            resolved_seed = 42 if raw_seed is None else int(raw_seed)  # type: ignore[arg-type]
            resolved_tf = 0.7 if raw_tf is None else float(raw_tf)  # type: ignore[arg-type]
            resolved_cv_k = 5 if raw_cv_k is None else int(raw_cv_k)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return False

        pop_ok: tuple[str, ...] = (
            tuple(str(v) for v in population_ok_values)
            if population_ok_values is not None
            else st.population_ok_values
        )
        if population_col is not None:
            ok_mask = _session_data._population_ok_mask(
                df[population_col], pop_ok
            )
            n_excluded = int((~ok_mask).sum())
            non_ok = df.loc[~ok_mask, population_col]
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
            return False

        w_full: np.ndarray | None = None
        w_ok: np.ndarray | None = None
        if weight_col is not None:
            try:
                w_full = df[weight_col].to_numpy(dtype=float)
            except (TypeError, ValueError):
                return False
            w_ok = w_full[ok_indices]
            if not np.isfinite(w_ok).all() or not (w_ok > 0.0).all():
                return False

        y_ok_series = df[target].iloc[ok_indices]
        if y_ok_series.isna().any():
            return False
        try:
            obs_classes = tuple(sorted(y_ok_series.unique().tolist()))
        except TypeError:
            return False
        if len(obs_classes) != len(tree_obj.class_labels):
            return False
        if tree_obj.target_class not in obs_classes:
            return False

        is_01_binary = len(obs_classes) == 2 and set(obs_classes) == {0, 1}
        is_non_01_binary = len(obs_classes) == 2 and set(obs_classes) != {0, 1}

        def _coerce_y(ser: pd.Series) -> pd.Series:
            if is_01_binary:
                return ser.astype(int)
            if is_non_01_binary:
                return (ser == tree_obj.target_class).astype(int)
            return ser

        X_all = df[[c for c in df.columns if c != target]]
        try:
            if scheme == "holdout":
                idx_tr_rel, idx_te_rel = stratified_split(
                    y_ok_series,
                    resolved_tf,
                    resolved_seed,
                    self._log,
                    weights=w_ok,
                    stratify_by=stratify_by,
                )
                idx_tr = ok_indices[idx_tr_rel]
                idx_te = ok_indices[idx_te_rel]
                X_train_raw = X_all.iloc[idx_tr].reset_index(drop=True)
                X_test_raw: pd.DataFrame | None = X_all.iloc[idx_te].reset_index(
                    drop=True
                )
                y_train = _coerce_y(df[target].iloc[idx_tr]).reset_index(drop=True)
                y_test: np.ndarray | None = _coerce_y(
                    df[target].iloc[idx_te]
                ).to_numpy()
                w_train = w_full[idx_tr] if w_full is not None else None
                w_test = w_full[idx_te] if w_full is not None else None
                train_idx_tuple: tuple[int, ...] | None = tuple(int(i) for i in idx_tr)
                test_idx_tuple: tuple[int, ...] | None = tuple(int(i) for i in idx_te)
                cv_folds_tuple: tuple[tuple[tuple[int, ...], tuple[int, ...]], ...] = ()
                out_train_frac: float | None = resolved_tf
                out_cv_k: int | None = None
            elif scheme == "cv":
                folds_rel = stratified_kfold(
                    y_ok_series,
                    resolved_cv_k,
                    resolved_seed,
                    self._log,
                    weights=w_ok,
                    stratify_by=stratify_by,
                )
                cv_folds_tuple = tuple(
                    (
                        tuple(int(i) for i in ok_indices[itr]),
                        tuple(int(i) for i in ok_indices[iva]),
                    )
                    for itr, iva in folds_rel
                )
                X_train_raw = X_all.iloc[ok_indices].reset_index(drop=True)
                X_test_raw = None
                y_train = _coerce_y(df[target].iloc[ok_indices]).reset_index(drop=True)
                y_test = None
                w_train = w_ok
                w_test = None
                train_idx_tuple = None
                test_idx_tuple = None
                out_train_frac = None
                out_cv_k = resolved_cv_k
            else:
                X_train_raw = X_all.iloc[ok_indices].reset_index(drop=True)
                X_test_raw = None
                y_train = _coerce_y(df[target].iloc[ok_indices]).reset_index(drop=True)
                y_test = None
                w_train = w_ok
                w_test = None
                train_idx_tuple = tuple(int(i) for i in ok_indices)
                test_idx_tuple = ()
                cv_folds_tuple = ()
                out_train_frac = 1.0
                out_cv_k = None
        except (ValueError, TypeError):
            return False

        # Verify training sample size matches persisted tree root to prevent drift.
        if len(X_train_raw) != int(tree_obj.nodes[tree_obj.root_id].n):
            return False

        try:
            if self._imputer is not None:
                imp = self._imputer
                X_train_imp = imp.transform(X_train_raw)
            else:
                imp = TrainOnlyImputer(logger=get_logger("imputation"))
                imp.fit(X_train_raw, spec_d)
                X_train_imp = imp.transform(X_train_raw)
            X_test_imp = (
                imp.transform(X_test_raw) if X_test_raw is not None else None
            )
        except (ValueError, TypeError, KeyError):
            return False

        resolved_intervals: dict[str, tuple[float, ...]] | None = None
        if intervals is not None:
            try:
                resolved_intervals = {
                    str(col): tuple(float(v) for v in seq)
                    for col, seq in intervals.items()
                }
            except (TypeError, ValueError):
                return False

        tp: dict[str, Any] = (
            dict(train_params)
            if train_params is not None
            else dict(self._last_train_params or {})
        )
        raw_ep = engine_params if engine_params is not None else tp.get("engine_params")
        filtered_ep: dict[str, object] | None = None
        if isinstance(raw_ep, Mapping) and raw_ep:
            try:
                desc = _get_engine_descriptor(tree_obj.method)
                allowed_ep = {pspec.name for pspec in desc.parameters} - {
                    "custom_intervals"
                }
            except (KeyError, ValueError):
                return False
            filtered = {
                str(k): v
                for k, v in raw_ep.items()
                if isinstance(k, str) and k in allowed_ep
            }
            filtered_ep = filtered or None

        try:
            engine_obj = _instantiate_engine(
                tree_obj.method,
                filtered_ep,
                custom_intervals=resolved_intervals,
            )
        except (KeyError, ValueError, TypeError):
            return False

        try:
            if "max_depth" in tp:
                md_val = tp["max_depth"]
                resolved_max_depth: int | None = (
                    None if md_val is None else int(md_val)
                )
            else:
                resolved_max_depth = 4
            mps_val = tp.get("min_parent_size")
            resolved_min_parent: int | None = (
                None if mps_val is None else int(mps_val)
            )
            mcs_val = tp.get("min_child_size")
            resolved_min_child = 50 if mcs_val is None else int(mcs_val)
            mcw_val = tp.get("min_child_weight")
            resolved_min_weight: float | None = (
                None if mcw_val is None else float(mcw_val)
            )
            resolved_jeffreys = bool(tp.get("apply_jeffreys", True))
            resolved_pd_floor: float | None = (
                None
                if ("pd_floor" in tp and tp["pd_floor"] is None)
                else float(tp.get("pd_floor", 0.0005))
            )
        except (TypeError, ValueError):
            return False

        resolved_target_type = self._parse_target_type(
            tp.get("target_type"), len(tree_obj.class_labels)
        )
        rehydrated_params: dict[str, Any] = {
            "target_type": resolved_target_type,
            "max_depth": resolved_max_depth,
            "min_parent_size": resolved_min_parent,
            "min_child_size": resolved_min_child,
            "min_child_weight": resolved_min_weight,
            "pd_floor": resolved_pd_floor,
            "apply_jeffreys": resolved_jeffreys,
        }
        if filtered_ep:
            rehydrated_params["engine_params"] = dict(filtered_ep)

        ordered_classes = (tree_obj.target_class,) + tuple(
            sorted(c for c in obs_classes if c != tree_obj.target_class)
        )
        canonical_labels = tuple(
            (cls_val, str(lbl))
            for cls_val, lbl in zip(ordered_classes, tree_obj.class_labels)
        )
        cv_engine = copy.deepcopy(engine_obj) if scheme == "cv" else None

        # Atomic live-cache commit: NEVER mutates tree, pruned_tree,
        # params_fingerprint, or manual_overrides.
        self._df = df
        self._X_train = X_train_imp
        self._X_test = X_test_imp
        self._y_train = y_train
        self._y_test = y_test
        self._w_train = w_train
        self._w_test = w_test
        self._w_col = weight_col
        self._pop_col = population_col
        self._pop_ok_values = pop_ok if population_col is not None else None
        self._custom_intervals = resolved_intervals
        self._imputer = imp
        self._last_train_engine = engine_obj
        self._last_train_params = rehydrated_params
        self._cv_engine = cv_engine
        self._state = replace(
            self._state,
            n_rows=int(len(df)),
            n_cols=int(df.shape[1]),
            target_classes=obs_classes,
            class_labels=canonical_labels,
            train_idx=train_idx_tuple,
            test_idx=test_idx_tuple,
            train_frac=out_train_frac,
            seed=resolved_seed,
            validation_scheme=scheme,
            cv_k=out_cv_k,
            cv_folds=cv_folds_tuple,
            stratify_by=stratify_by,
            population_col=population_col,
            population_ok_values=pop_ok if population_col is not None else (),
            n_excluded_population=n_excluded,
            population_breakdown=breakdown,
        )
        self._log.info(
            "[session] rehydrate_live_training_cache: method=%s|scheme=%s|train=%d",
            tree_obj.method,
            scheme,
            len(X_train_imp),
        )
        return True

    def restore_persisted_tree(
        self,
        tree: TreeModel | Mapping[str, object],
        *,
        pruned_tree: TreeModel | Mapping[str, object] | None = None,
        prune_alpha: float | None = None,
        manual_overrides: Sequence[Sequence[object]] = (),
        model_scope: str = "MULTIVARIATE",
        univariate_predictor: str | None = None,
        imputer_spec: ImputationSpec | Mapping[str, object] | None = None,
        spec: Mapping[str, PredictorType | str] | Sequence[tuple[str, PredictorType | str]] | None = None,
        target: str | None = None,
        class_labels: Mapping[int | str, str] | Sequence[tuple[int | str, str]] | None = None,
        train_params: Mapping[str, object] | None = None,
        engine_params: Mapping[str, object] | None = None,
        apply_jeffreys: bool | None = None,
        pd_floor: float | None = None,
        seed: int | None = None,
        validation_scheme: str | None = None,
        train_frac: float | None = None,
        cv_k: int | None = None,
        stratify_by: str | None = None,
        partition: Mapping[str, object] | None = None,
        weight_col: str | None = None,
        population_col: str | None = None,
        population_ok_values: Sequence[str] | None = None,
        intervals: Mapping[str, Sequence[float]] | None = None,
        dataset_n_rows: int | None = None,
        df: pd.DataFrame | None = None,
    ) -> SessionState:
        """Rehydrate a persisted ``.tgproj`` v2 tree into ``FlowState.TRAINED`` (DEC-78 / DEC-80).

        When ``df`` is ``None`` (or mismatched / non-multivariate), sets
        ``_last_train_engine = None`` and clears live training caches so
        visualization, ``get_summary()``, rule exports, audit trail, and
        ``score_batch()`` (when ``imputer_spec`` is provided) work immediately,
        while interactive re-growth / re-splitting fails fast cleanly with
        ``"retrain the model"``.

        When a compatible ``df`` is supplied for a ``MULTIVARIATE`` tree, also
        invokes ``rehydrate_live_training_cache(...)`` non-destructively so
        interactive editing resumes immediately without mutating or retraining
        the persisted ``TreeModel``, ``pruned_tree``, ``params_fingerprint``, or
        ``manual_overrides``.
        """
        tree_obj = (
            tree
            if isinstance(tree, TreeModel)
            else deserialize_tree_model(tree)
        )
        pruned_obj: TreeModel | None
        if pruned_tree is None:
            pruned_obj = None
        elif isinstance(pruned_tree, TreeModel):
            pruned_obj = pruned_tree
        else:
            pruned_obj = deserialize_tree_model(pruned_tree)

        if model_scope not in ("MULTIVARIATE", "UNIVARIATE"):
            raise ValueError(
                f"[session] restore_persisted_tree invalid model_scope: {model_scope!r}"
            )
        if model_scope == "UNIVARIATE" and (
            not isinstance(univariate_predictor, str) or not univariate_predictor.strip()
        ):
            raise ValueError(
                "[session] restore_persisted_tree with model_scope='UNIVARIATE' "
                "requires a non-empty univariate_predictor"
            )
        if model_scope == "MULTIVARIATE" and univariate_predictor is not None:
            raise ValueError(
                "[session] restore_persisted_tree with model_scope='MULTIVARIATE' "
                "forbids univariate_predictor"
            )

        norm_overrides: list[tuple[str, int, str, str, str, str]] = []
        for idx, row in enumerate(manual_overrides):
            if len(row) != 6:
                raise ValueError(
                    f"[session] restore_persisted_tree manual_overrides[{idx}] "
                    f"must have 6 elements (got {len(row)})"
                )
            norm_overrides.append(
                (
                    str(row[0]),
                    int(row[1]),  # type: ignore[arg-type]
                    str(row[2]),
                    str(row[3]),
                    str(row[4]),
                    str(row[5]),
                )
            )

        norm_spec: tuple[tuple[str, PredictorType], ...] | None = self._state.spec
        if spec is not None:
            items = spec.items() if isinstance(spec, Mapping) else spec
            parsed_spec: list[tuple[str, PredictorType]] = []
            for col, ptype in items:
                if isinstance(ptype, PredictorType):
                    parsed_spec.append((str(col), ptype))
                elif isinstance(ptype, str) and ptype in PredictorType.__members__:
                    parsed_spec.append((str(col), PredictorType[ptype]))
                else:
                    raise ValueError(
                        f"[session] restore_persisted_tree invalid predictor type for {col!r}: {ptype!r}"
                    )
            norm_spec = tuple(parsed_spec)

        restored_imputer: TrainOnlyImputer | None = None
        if imputer_spec is not None:
            imp_spec_obj = (
                imputer_spec
                if isinstance(imputer_spec, ImputationSpec)
                else deserialize_imputation_spec(imputer_spec)
            )
            restored_imputer = TrainOnlyImputer.from_spec(
                imp_spec_obj, logger=get_logger("imputation")
            )

        norm_labels: tuple[tuple[int | str, str], ...] = self._state.class_labels
        if class_labels is not None:
            lbl_items = (
                class_labels.items()
                if isinstance(class_labels, Mapping)
                else class_labels
            )
            norm_labels = tuple((k, str(v)) for k, v in lbl_items)
        elif not norm_labels:
            if len(tree_obj.class_labels) == 2 and tree_obj.target_class in (0, 1):
                other_cls = 1 - int(tree_obj.target_class)
                norm_labels = (
                    (tree_obj.target_class, str(tree_obj.class_labels[0])),
                    (other_cls, str(tree_obj.class_labels[1])),
                )
            else:
                norm_labels = tuple(
                    (tree_obj.target_class if idx == 0 else idx, str(lbl))
                    for idx, lbl in enumerate(tree_obj.class_labels)
                )

        restored_params: dict[str, Any] | None = None
        if (
            train_params is not None
            or engine_params is not None
            or apply_jeffreys is not None
            or pd_floor is not None
        ):
            restored_params = dict(train_params) if train_params is not None else {}
            if engine_params is not None:
                restored_params["engine_params"] = dict(engine_params)
            if apply_jeffreys is not None:
                restored_params["apply_jeffreys"] = bool(apply_jeffreys)
            elif "apply_jeffreys" not in restored_params:
                restored_params["apply_jeffreys"] = True
            if pd_floor is not None or "pd_floor" not in restored_params:
                restored_params["pd_floor"] = pd_floor

        # Validate all remaining inputs BEFORE mutating any self._* state (T2-02).
        resolved_prune_alpha = (
            None if prune_alpha is None else float(prune_alpha)
        )
        if dataset_n_rows is not None:
            if (
                isinstance(dataset_n_rows, (bool, np.bool_))
                or not isinstance(dataset_n_rows, (int, np.integer))
                or int(dataset_n_rows) < 0
            ):
                raise ValueError(
                    "[session] restore_persisted_tree dataset_n_rows must be "
                    f"an integer >= 0 or None (received {dataset_n_rows!r})"
                )
            resolved_n_rows = int(dataset_n_rows)
        elif self._state.n_rows is not None and int(self._state.n_rows) > 0:
            resolved_n_rows = int(self._state.n_rows)
        else:
            resolved_n_rows = int(tree_obj.nodes[tree_obj.root_id].n)

        resolved_target = (
            str(target)
            if target is not None
            else (
                str(tree["target"])
                if isinstance(tree, Mapping) and tree.get("target") is not None
                else self._state.target
            )
        )

        part_map = dict(partition) if isinstance(partition, Mapping) else {}
        resolved_scheme = (
            str(validation_scheme)
            if validation_scheme is not None
            else (
                str(part_map["scheme"])
                if part_map.get("scheme") is not None
                else self._state.validation_scheme
            )
        )
        resolved_tf = (
            float(train_frac)
            if train_frac is not None
            else (
                float(part_map["train_frac"])  # type: ignore[arg-type]
                if part_map.get("train_frac") is not None
                else self._state.train_frac
            )
        )
        resolved_seed = (
            int(seed)
            if seed is not None
            else (
                int(part_map["seed"])  # type: ignore[arg-type]
                if part_map.get("seed") is not None
                else self._state.seed
            )
        )
        resolved_cv_k = (
            int(cv_k)
            if cv_k is not None
            else (
                int(part_map["k"])  # type: ignore[arg-type]
                if part_map.get("k") is not None
                else self._state.cv_k
            )
        )
        resolved_stratify = (
            str(stratify_by)
            if stratify_by is not None
            else (
                str(part_map["stratify_by"])
                if part_map.get("stratify_by") is not None
                else self._state.stratify_by
            )
        )

        # Always populate target_classes from class_labels / tree_obj.class_labels
        # even when df is None (inspection mode) so load_oot / evaluate_oot work (T2-03).
        if norm_labels:
            resolved_target_classes: tuple = tuple(k for k, _ in norm_labels)
        elif tree_obj.class_labels:
            if len(tree_obj.class_labels) == 2 and tree_obj.target_class in (0, 1):
                resolved_target_classes = (
                    tree_obj.target_class,
                    1 - int(tree_obj.target_class),
                )
            else:
                resolved_target_classes = tuple(
                    tree_obj.target_class if idx == 0 else idx
                    for idx in range(len(tree_obj.class_labels))
                )
        else:
            resolved_target_classes = self._state.target_classes

        # Commit phase: clear live training, OOT, custom intervals, and univariate caches.
        self._X_train = None
        self._X_test = None
        self._y_train = None
        self._y_test = None
        self._w_train = None
        self._w_test = None
        self._X_oot = None
        self._y_oot = None
        self._w_oot = None
        self._df_oot = None
        self._custom_intervals = None
        self._last_train_engine = None
        self._cv_engine = None
        self._cv_report = None
        self._auto_prune_report = None
        self._override_tree_history = []
        self._override_redo_history = []
        self._clear_univariate_catalog()
        self._imputer = restored_imputer
        self._last_train_params = restored_params

        active = pruned_obj if pruned_obj is not None else tree_obj
        evento = f"restore_persisted_tree:method={active.method}|fp={active.params_fingerprint}"
        committed = self._commit(
            FlowState.TRAINED,
            evento=evento,
            n_rows=resolved_n_rows,
            target=resolved_target,
            target_class=tree_obj.target_class,
            target_classes=resolved_target_classes,
            class_labels=norm_labels,
            spec=norm_spec,
            seed=resolved_seed,
            validation_scheme=resolved_scheme,
            train_frac=resolved_tf,
            cv_k=resolved_cv_k,
            stratify_by=resolved_stratify,
            tree=tree_obj,
            pruned_tree=pruned_obj,
            prune_alpha=resolved_prune_alpha,
            manual_overrides=tuple(norm_overrides),
            model_scope=model_scope,
            univariate_predictor=(
                None if univariate_predictor is None else univariate_predictor.strip()
            ),
            cost_matrix=tree_obj.cost_matrix,
            priors_mode=tree_obj.priors_mode,
            priors_vector=tree_obj.priors_vector,
            adjust_priors_by_costs=bool(tree_obj.adjust_priors_by_costs),
            n_oot=None,
            temporal_verified=None,
            oot_source=None,
            n_excluded_population_oot=0,
            population_breakdown_oot=(),
            oos_metrics=None,
            oot_report=None,
        )

        if df is not None:
            self.rehydrate_live_training_cache(
                df,
                partition=partition,
                train_params=restored_params,
                engine_params=engine_params,
                weight_col=weight_col,
                population_col=population_col,
                population_ok_values=population_ok_values,
                intervals=intervals,
                dataset_n_rows=dataset_n_rows,
            )
            return self._state
        return committed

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
