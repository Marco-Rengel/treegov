"""Single UI-to-Backend boundary coordinator for TreeGov v2 (Layer L4).

Architectural contract (DEC-35, DEC-36, DEC-43):
- Sole UI module authorized to import ``backend_v3.session_state`` and
  ``backend_v3.tree_builder.classify_governance_mode``.
- Zero numpy, pandas, or scipy imports (clean-room AST guardrail).
- Manages multi-tree ``_sessions: dict[str, Session]`` indexed by ``tree_id``,
  delegates DTO translation to ``_coordinator_dto_mappers``, and runs
  cooperative QThread tasks with per-session RLocks.
"""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from backend_v3.session_state import (
    FlowState,
    PredictorType,
    Session,
    TargetType,
    load_project,
    save_project,
)
from backend_v3.tree_builder import classify_governance_mode

from ._coordinator_dto_mappers import (
    build_batch_summary_dto,
    build_cc_dto,
    build_column_profiles,
    build_data_page_dto,
    build_ecl_summary_dto,
    build_gains_risks_dto,
    build_oot_report_dto,
    build_summary_dto,
    build_tree_snapshot_dto,
    build_variable_profiles,
    compute_quantile_cutpoints,
    parse_override_row,
    sanitize_error_message,
    utc_now,
)
from .view_models import (
    ActionContext,
    BatchScoreSummaryDTO,
    ChampionChallengerDTO,
    DataPageDTO,
    ECLSummaryDTO,
    GainsRisksSnapshotDTO,
    GovernanceStamp,
    InterventionResultDTO,
    OOTReportDTO,
    OverrideRowDTO,
    ProjectManifestDTO,
    ProjectTreeSummaryDTO,
    RulesViewDTO,
    SampleLiteral,
    SummaryDTO,
    TaskProgressDTO,
    TreeViewSnapshot,
    ValidationSchemeLiteral,
    VariableProfileDTO,
)

__all__ = ["CoordinatorTaskWorker", "SessionCoordinator"]

_SAMPLE_TO_PARTITION: dict[str, str] = {
    "Training": "train",
    "Testing": "oos",
    "OOT": "oot",
}


def _flow_to_literal(state: FlowState) -> str:
    if state is FlowState.EMPTY:
        return "EMPTY"
    if state in (FlowState.DATA_LOADED, FlowState.SPEC_FIXED, FlowState.PARTITIONED):
        return "LOADED"
    if state in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED):
        return "OOT_READY"
    return "TRAINED"


class CoordinatorTaskWorker(QObject):
    """Cooperative background worker executing a locked backend callable."""

    started = Signal(object)
    progress = Signal(object)
    finished = Signal(str, object)
    cancelled = Signal(str)
    failed = Signal(str, str, str)

    def __init__(
        self, task_id: str, operation_key: str, fn: Callable[[], object],
        lock: threading.RLock, cancel_event: threading.Event,
        *, cancellable: bool = True,
    ) -> None:
        super().__init__()
        self._task_id = task_id
        self._operation_key = operation_key
        self._fn = fn
        self._lock = lock
        self._cancel_event = cancel_event
        self._cancellable = cancellable
        self._started_utc = utc_now()

    def run(self) -> None:
        """Execute callable under RLock and quit the worker thread cleanly."""
        try:
            self.started.emit(TaskProgressDTO(
                task_id=self._task_id, operation_key=self._operation_key,
                phase_label="running", percent=None,
                cancellable=self._cancellable, started_utc=self._started_utc,
            ))
            if self._cancel_event.is_set():
                self.cancelled.emit(self._task_id)
                return
            with self._lock:
                if self._cancel_event.is_set():
                    self.cancelled.emit(self._task_id)
                    return
                result = self._fn()
            if self._cancel_event.is_set():
                self.cancelled.emit(self._task_id)
                return
            self.progress.emit(TaskProgressDTO(
                task_id=self._task_id, operation_key=self._operation_key,
                phase_label="completed", percent=100,
                cancellable=False, started_utc=self._started_utc,
            ))
            self.finished.emit(self._task_id, result)
        except Exception as exc:
            self.failed.emit(
                self._task_id, type(exc).__name__, sanitize_error_message(str(exc))
            )
        finally:
            current = QThread.currentThread()
            if current is not None:
                current.quit()


class SessionCoordinator(QObject):
    """Multi-tree UI-to-Backend facade over ``_sessions: dict[str, Session]``."""

    session_changed = Signal(object)
    active_tree_changed = Signal(str)
    tree_snapshot_ready = Signal(object)
    data_page_ready = Signal(object)
    gains_risks_ready = Signal(object)
    summary_ready = Signal(object)
    rules_ready = Signal(object)
    overrides_updated = Signal(object)
    task_started = Signal(object)
    task_progress = Signal(object)
    task_finished = Signal(str, object)
    error_occurred = Signal(str, str, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._sessions: dict[str, Session] = {}
        self._locks: dict[str, threading.RLock] = {}
        self._tree_names: dict[str, str] = {}
        self._tree_dirty: dict[str, bool] = {}
        self._tree_stale_eval: dict[str, bool] = {}
        self._tree_configs: dict[str, dict[str, object]] = {}
        self._active_tree_id: str | None = None
        self._active_sample: SampleLiteral = "Training"
        self._dataset_path: str | None = None
        self._saved_path: str | None = None
        self._next_seq: int = 1
        self._global_lock = threading.RLock()
        self._active_tasks: dict[str, tuple[QThread, CoordinatorTaskWorker, threading.Event]] = {}

    @property
    def active_tree_id(self) -> str | None:
        return self._active_tree_id

    @property
    def active_sample(self) -> SampleLiteral:
        return self._active_sample

    @property
    def active_task_count(self) -> int:
        return len(self._active_tasks)

    @property
    def dataset_path(self) -> str | None:
        return self._dataset_path

    def get_governance_stamp(self, tree_id: str | None = None) -> GovernanceStamp:
        """Return the immutable GovernanceStamp for ``tree_id``."""
        return self._stamp_for(self._resolve_tree_id(tree_id))

    def is_stale_eval(self, tree_id: str | None = None) -> bool:
        """Return whether OOS/OOT evaluations are stale for ``tree_id``."""
        return bool(self._tree_stale_eval[self._resolve_tree_id(tree_id)])

    def get_prune_alpha(self, tree_id: str | None = None) -> float:
        """Return the currently applied cost-complexity alpha (0.0 if unpruned)."""
        raw = self._sessions[self._resolve_tree_id(tree_id)].state.prune_alpha
        return 0.0 if raw is None else float(raw)

    # -- Internal helpers --------------------------------------------------

    def _resolve_tree_id(self, tree_id: str | None = None) -> str:
        tid = self._active_tree_id if tree_id is None else tree_id
        if tid is None or tid not in self._sessions:
            raise KeyError(f"[coordinator] unknown tree_id: {tid!r}")
        return tid

    def _validate_tree_name(self, name: str, *, exclude_tree_id: str | None = None) -> str:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("[coordinator] tree name must be a non-empty string (REM-03)")
        norm = name.strip()
        fold = norm.casefold()
        for tid, existing in self._tree_names.items():
            if tid != exclude_tree_id and existing.strip().casefold() == fold:
                raise ValueError(f"[coordinator] duplicate tree name: {norm!r} (REM-03)")
        return norm

    def _stamp_for(self, tid: str) -> GovernanceStamp:
        session = self._sessions[tid]
        tree, params = session.active_tree, session._last_train_params
        n_ov = len(session.state.manual_overrides)
        if tree is None:
            return GovernanceStamp.from_summary_fields(
                governance_mode="BANKING", params_fingerprint="",
                apply_jeffreys=True, pd_floor=0.0005, manual_overrides_count=n_ov,
            )
        if params is None:
            return GovernanceStamp.from_summary_fields(
                governance_mode="CUSTOM", params_fingerprint=tree.params_fingerprint,
                apply_jeffreys=None, pd_floor=None, manual_overrides_count=n_ov,
            )
        apply_j, floor = bool(params["apply_jeffreys"]), params["pd_floor"]
        return GovernanceStamp.from_summary_fields(
            governance_mode=classify_governance_mode(apply_j, floor),
            params_fingerprint=tree.params_fingerprint,
            apply_jeffreys=apply_j, pd_floor=floor, manual_overrides_count=n_ov,
        )

    def _emit_session_context(self, tid: str | None = None) -> ActionContext:
        ctx = self.build_action_context(tid)
        self.session_changed.emit(ctx)
        return ctx

    # -- Cooperative QThread worker orchestration (MAY-03 / REM-11) --------

    def run_in_worker(
        self, operation_key: str, fn: Callable[[], object], *,
        tree_id: str | None = None, cancellable: bool = True,
        on_result: Callable[[object], None] | None = None,
    ) -> str:
        """Execute ``fn`` on a cooperative QThread with RLock and clean teardown."""
        task_id = uuid.uuid4().hex[:12]
        lock = self._locks[tree_id] if tree_id in self._locks else self._global_lock
        cancel_event = threading.Event()
        thread = QThread(self)
        worker = CoordinatorTaskWorker(
            task_id, operation_key, fn, lock, cancel_event, cancellable=cancellable
        )
        worker.moveToThread(thread)
        self._active_tasks[task_id] = (thread, worker, cancel_event)

        def _cleanup() -> None:
            self._active_tasks.pop(task_id, None)
            if self._active_tree_id in self._sessions:
                self._emit_session_context(self._active_tree_id)

        def _on_finished(tid_done: str, result: object) -> None:
            if on_result is not None:
                on_result(result)
            self.task_finished.emit(tid_done, result)

        thread.started.connect(worker.run)
        worker.started.connect(self.task_started.emit)
        worker.progress.connect(self.task_progress.emit)
        worker.finished.connect(_on_finished)
        worker.cancelled.connect(lambda tid_done: self.task_finished.emit(tid_done, None))
        worker.failed.connect(self.error_occurred.emit)
        thread.finished.connect(_cleanup)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.start()
        return task_id

    def cancel_task(self, task_id: str) -> bool:
        entry = self._active_tasks.get(task_id)
        if entry is None:
            return False
        entry[2].set()
        return True

    def wait_for_tasks(self, timeout_ms: int = 5000) -> bool:
        """Wait for all active worker threads to terminate cleanly."""
        all_done = True
        for task_id in list(self._active_tasks):
            entry = self._active_tasks.get(task_id)
            if entry is None:
                continue
            if entry[0].isRunning() and not entry[0].wait(timeout_ms):
                all_done = False
            self._active_tasks.pop(task_id, None)
        return all_done

    # -- Multi-tree and project lifecycle ----------------------------------

    def create_tree_session(
        self, name: str, *, copy_spec_from: str | None = None
    ) -> str:
        norm_name = self._validate_tree_name(name)
        tree_id = f"tree-{self._next_seq}"
        self._next_seq += 1
        session = Session()
        if self._dataset_path is not None and os.path.isfile(self._dataset_path):
            session.load_dataset(self._dataset_path)
        self._sessions[tree_id] = session
        self._locks[tree_id] = threading.RLock()
        self._tree_names[tree_id] = norm_name
        self._tree_dirty[tree_id] = False
        self._tree_stale_eval[tree_id] = False
        self._tree_configs[tree_id] = (
            dict(self._tree_configs[copy_spec_from])
            if copy_spec_from in self._tree_configs
            else {}
        )
        if self._active_tree_id is None:
            self._active_tree_id = tree_id
            self.active_tree_changed.emit(tree_id)
        self._emit_session_context(tree_id)
        return tree_id

    def select_active_tree(self, tree_id: str) -> str:
        tid = self._resolve_tree_id(tree_id)
        self._active_tree_id = tid
        self.active_tree_changed.emit(tid)
        self._emit_session_context(tid)
        return tid

    def rename_tree(self, tree_id: str, new_name: str) -> str:
        tid = self._resolve_tree_id(tree_id)
        norm = self._validate_tree_name(new_name, exclude_tree_id=tid)
        self._tree_names[tid] = norm
        self._tree_dirty[tid] = True
        self._emit_session_context(tid)
        return norm

    def duplicate_tree(self, tree_id: str, new_name: str | None = None) -> str:
        src_id = self._resolve_tree_id(tree_id)
        if new_name is None:
            suffix = 2
            candidate = f"{self._tree_names[src_id]} ({suffix})"
            while any(n.casefold() == candidate.casefold() for n in self._tree_names.values()):
                suffix += 1
                candidate = f"{self._tree_names[src_id]} ({suffix})"
            new_name = candidate
        new_id = self.create_tree_session(new_name, copy_spec_from=src_id)
        src_cfg = self._tree_configs.get(src_id)
        if src_cfg and self._sessions[new_id].state.state is FlowState.DATA_LOADED:
            self.run_wizard_pipeline(new_id, src_cfg)
        self._tree_dirty[new_id] = True
        self._emit_session_context(new_id)
        return new_id

    def delete_tree(self, tree_id: str) -> None:
        tid = self._resolve_tree_id(tree_id)
        for store in (
            self._sessions, self._locks, self._tree_names,
            self._tree_dirty, self._tree_stale_eval, self._tree_configs,
        ):
            store.pop(tid)
        if self._active_tree_id == tid:
            self._active_tree_id = next(iter(self._sessions), None)
            if self._active_tree_id is not None:
                self.active_tree_changed.emit(self._active_tree_id)
        self._emit_session_context(self._active_tree_id)

    def open_dataset(
        self, csv_path: str, *, tree_id: str | None = None, tree_name: str = "Tree 1"
    ) -> str:
        self._dataset_path = str(csv_path)
        if tree_id is None:
            if (
                self._active_tree_id is not None
                and self._sessions[self._active_tree_id].state.state is FlowState.EMPTY
            ):
                tid = self._active_tree_id
                self._sessions[tid].load_dataset(self._dataset_path)
            else:
                tid = self.create_tree_session(tree_name)
                self._active_tree_id = tid
                self.active_tree_changed.emit(tid)
        else:
            tid = self._resolve_tree_id(tree_id)
            self._sessions[tid].load_dataset(self._dataset_path)
        self._tree_dirty[tid] = True
        self._emit_session_context(tid)
        return tid

    def set_active_sample(self, sample: SampleLiteral) -> bool:
        if sample not in _SAMPLE_TO_PARTITION:
            raise ValueError(
                f"[coordinator] invalid sample: {sample!r} (valid: 'Training', 'Testing', 'OOT')"
            )
        self._active_sample = sample
        if self._active_tree_id is not None:
            self._emit_session_context(self._active_tree_id)
        return sample != "Training"

    def list_tree_summaries(self) -> tuple[ProjectTreeSummaryDTO, ...]:
        out: list[ProjectTreeSummaryDTO] = []
        for tid, session in self._sessions.items():
            tree, stamp = session.active_tree, self._stamp_for(tid)
            raw_scheme = str(session.state.validation_scheme or "holdout").strip().lower()
            scheme: ValidationSchemeLiteral = (
                raw_scheme if raw_scheme in ("holdout", "cv", "none") else "holdout"
            )  # type: ignore[assignment]
            out.append(ProjectTreeSummaryDTO(
                tree_id=tid, name=self._tree_names[tid],
                engine="" if tree is None else str(tree.method),
                flow_state=_flow_to_literal(session.state.state),  # type: ignore[arg-type]
                governance_mode=stamp.governance_mode,
                n_nodes=0 if tree is None else len(tree.nodes),
                n_leaves=0 if tree is None else sum(1 for nd in tree.nodes if nd.is_leaf),
                max_depth=0 if tree is None else max((int(nd.depth) for nd in tree.nodes), default=0),
                params_fingerprint=stamp.params_fingerprint,
                is_dirty=self._tree_dirty[tid], is_stale_eval=self._tree_stale_eval[tid],
                manual_overrides_count=stamp.manual_overrides_count,
                validation_scheme=scheme,
            ))
        return tuple(out)

    def build_action_context(
        self, tree_id: str | None = None, *, selection_state: str = "NONE"
    ) -> ActionContext:
        tid = self._active_tree_id if tree_id is None else tree_id
        if tid is None or tid not in self._sessions:
            return ActionContext(
                flow_state="EMPTY", active_sample=self._active_sample,
                governance_mode="BANKING", selection_state=selection_state,  # type: ignore[arg-type]
                busy=bool(self._active_tasks), has_oos=False, has_cv=False,
                has_oot=False, is_dirty=False, has_saved_path=self._saved_path is not None,
                can_undo=False, can_redo=False, manual_overrides_count=0, target_type="unknown",
                validation_scheme="holdout",
            )
        session = self._sessions[tid]
        st, tree, stamp = session.state, session.active_tree, self._stamp_for(tid)
        vstat = session.get_validation_status()
        raw_scheme = str(vstat.get("scheme") or st.validation_scheme or "holdout").strip().lower()
        scheme: ValidationSchemeLiteral = (
            raw_scheme if raw_scheme in ("holdout", "cv", "none") else "holdout"
        )  # type: ignore[assignment]
        target_type = (
            "unknown" if tree is None
            else ("binary" if len(tree.class_labels) == 2 else "multiclass")
        )
        return ActionContext(
            flow_state=_flow_to_literal(st.state),  # type: ignore[arg-type]
            active_sample=self._active_sample, governance_mode=stamp.governance_mode,
            selection_state=selection_state,  # type: ignore[arg-type]
            busy=bool(self._active_tasks),
            has_oos=bool(vstat.get("has_oos", False)),
            has_cv=bool(vstat.get("has_cv", False)),
            has_oot=st.state in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED),
            is_dirty=any(self._tree_dirty.values()),
            has_saved_path=self._saved_path is not None,
            can_undo=bool(session._override_tree_history), can_redo=False,
            manual_overrides_count=stamp.manual_overrides_count,
            target_type=target_type,  # type: ignore[arg-type]
            validation_scheme=scheme,
        )

    def build_project_manifest(self) -> ProjectManifestDTO:
        dataset_ref = self._dataset_path or next(
            (s.state.csv_path for s in self._sessions.values() if s.state.csv_path), ""
        )
        if not dataset_ref:
            raise ValueError("[coordinator] cannot save project without a loaded dataset")
        entries: list[tuple[str, Mapping[str, object]]] = []
        for tid, session in self._sessions.items():
            tree, stamp = session.active_tree, self._stamp_for(tid)
            serial_params = {
                k: (v.name if isinstance(v, TargetType) else v)
                for k, v in (session._last_train_params or {}).items()
            }
            spec_map = {c: p.name for c, p in session.state.spec} if session.state.spec else {}
            entries.append((tid, {
                "name": self._tree_names[tid],
                "engine": tree.method if tree is not None else "UNSET",
                "train_params": serial_params, "spec": spec_map,
                "seed": session.state.seed,
                "validation_scheme": session.state.validation_scheme,
                "governance_mode": stamp.governance_mode,
                "apply_jeffreys": stamp.apply_jeffreys, "pd_floor": stamp.pd_floor,
                "params_fingerprint": stamp.params_fingerprint or "untrained",
                "manual_overrides": [list(row) for row in session.state.manual_overrides],
            }))
        return ProjectManifestDTO(
            schema_version="1.0", dataset_ref=dataset_ref, dataset_sha256=None,
            trees=tuple(entries), utc_timestamp=utc_now(),
        )

    def save_project(self, path: str | Path) -> ProjectManifestDTO:
        manifest_dto = self.build_project_manifest()
        saved = save_project({
            "schema_version": manifest_dto.schema_version,
            "dataset_ref": manifest_dto.dataset_ref,
            "dataset_sha256": manifest_dto.dataset_sha256,
            "trees": {tid: dict(entry) for tid, entry in manifest_dto.trees},
            "utc_timestamp": manifest_dto.utc_timestamp,
        }, path)
        self._saved_path = str(saved)
        for tid in self._tree_dirty:
            self._tree_dirty[tid] = False
        self._emit_session_context(self._active_tree_id)
        return manifest_dto

    def open_project(self, path: str | Path) -> ProjectManifestDTO:
        loaded = load_project(path)
        for store in (
            self._sessions, self._locks, self._tree_names,
            self._tree_dirty, self._tree_stale_eval, self._tree_configs,
        ):
            store.clear()
        self._active_tree_id = None
        self._dataset_path = str(loaded["dataset_ref"])
        self._saved_path = str(Path(path))
        ordered: list[tuple[str, Mapping[str, object]]] = []
        trees_map = loaded["trees"]
        if isinstance(trees_map, Mapping):
            for tid, entry in trees_map.items():
                session = Session()
                if os.path.isfile(self._dataset_path):
                    session.load_dataset(self._dataset_path)
                tid_s = str(tid)
                self._sessions[tid_s] = session
                self._locks[tid_s] = threading.RLock()
                self._tree_names[tid_s] = str(entry["name"])
                self._tree_dirty[tid_s] = False
                self._tree_stale_eval[tid_s] = False
                self._tree_configs[tid_s] = dict(entry)
                ordered.append((tid_s, dict(entry)))
                if self._active_tree_id is None:
                    self._active_tree_id = tid_s
        if self._active_tree_id is not None:
            self.active_tree_changed.emit(self._active_tree_id)
        self._emit_session_context(self._active_tree_id)
        return ProjectManifestDTO(
            schema_version=str(loaded["schema_version"]), dataset_ref=self._dataset_path,
            dataset_sha256=None if loaded.get("dataset_sha256") is None else str(loaded["dataset_sha256"]),
            trees=tuple(ordered), utc_timestamp=str(loaded["utc_timestamp"]),
        )

    # -- Profiling, modeling, evaluation, and analytical views -------------

    def describe_dataset(self, tree_id: str | None = None) -> tuple[tuple[str, ...], dict[str, str]]:
        return self._sessions[self._resolve_tree_id(tree_id)].describe_dataset()

    def describe_all_variables(
        self,
        tree_id: str | None = None,
        *,
        max_categories: int = 200,
        promote_target: bool = False,
    ) -> tuple[VariableProfileDTO, ...]:
        """Return immutable VariableProfileDTOs via ``Session.describe_all_variables``."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        raw_profiles = session.describe_all_variables(
            max_categories=max_categories,
            promote_target=promote_target,
        )
        return build_variable_profiles(
            raw_profiles,
            config=self._tree_configs.get(tid),
            promote_target=promote_target,
        )

    def get_validation_status(self, tree_id: str | None = None) -> dict[str, object]:
        """Return read-only validation status snapshot via ``Session.get_validation_status``."""
        tid = self._resolve_tree_id(tree_id)
        return dict(self._sessions[tid].get_validation_status())

    def describe_column_profiles(
        self, tree_id: str | None = None
    ) -> dict[str, dict[str, object]]:
        session = self._sessions[self._resolve_tree_id(tree_id)]
        _cols, types_map = session.describe_dataset()
        return build_column_profiles(session._df, types_map)

    def compute_variable_intervals(
        self, col: str, n_intervals: int = 10, *, tree_id: str | None = None
    ) -> list[float]:
        session = self._sessions[self._resolve_tree_id(tree_id)]
        return compute_quantile_cutpoints(session._df, col, n_intervals)

    def describe_variable(
        self, col: str, *, role: str = "target", tree_id: str | None = None
    ) -> dict[str, object]:
        session = self._sessions[self._resolve_tree_id(tree_id)]
        if role == "target":
            return dict(session.describe_target(col))
        if role == "weight":
            return dict(session.describe_weight_column(col))
        if role == "population":
            return dict(session.describe_population_column(col))
        raise ValueError(f"[coordinator] invalid variable role: {role!r}")

    def _snapshot_for(self, tid: str, eff_sample: SampleLiteral) -> TreeViewSnapshot:
        session = self._sessions[tid]
        tree = session.active_tree
        if tree is None:
            raise ValueError("[coordinator] get_tree_snapshot requires a trained model")
        sample_stats = None
        projection_ok = eff_sample == "Training"
        if eff_sample != "Training":
            try:
                sample_stats = session.get_tree_sample_stats(_SAMPLE_TO_PARTITION[eff_sample])
                projection_ok = True
            except (RuntimeError, ValueError):
                sample_stats, projection_ok = None, False
        return build_tree_snapshot_dto(
            tree_id=tid, tree_name=self._tree_names[tid],
            target_name=str(session.state.target or ""), eff_sample=eff_sample,
            tree=tree, stamp=self._stamp_for(tid),
            sample_stats=sample_stats, projection_ok=projection_ok,
        )

    def run_wizard_pipeline(
        self, tree_id: str, wizard_spec: Mapping[str, object], *, async_run: bool = False
    ) -> TreeViewSnapshot | str:
        """Execute fix_spec -> partition -> train atomically (sync or worker)."""
        tid = self._resolve_tree_id(tree_id)

        def _execute() -> TreeViewSnapshot:
            session = self._sessions[tid]
            if session.state.state is not FlowState.DATA_LOADED:
                session.reset_to_data_loaded()
            raw_spec = wizard_spec.get("spec")
            resolved_spec = (
                {
                    str(col): (val if isinstance(val, PredictorType) else PredictorType[str(val).upper()])
                    for col, val in raw_spec.items()
                }
                if isinstance(raw_spec, Mapping)
                else None
            )
            session.fix_spec(
                str(wizard_spec["target"]), spec=resolved_spec,
                predictors=wizard_spec.get("predictors"),  # type: ignore[arg-type]
                target_class=wizard_spec["target_class"],  # type: ignore[arg-type]
                class_labels=wizard_spec["class_labels"],  # type: ignore[arg-type]
                weight_col=wizard_spec.get("weight_col"),  # type: ignore[arg-type]
                population_col=wizard_spec.get("population_col"),  # type: ignore[arg-type]
                population_ok_values=wizard_spec.get("population_ok_values"),  # type: ignore[arg-type]
                cost_matrix=wizard_spec.get("cost_matrix"),  # type: ignore[arg-type]
                intervals=wizard_spec.get("intervals"),  # type: ignore[arg-type]
            )
            scheme = str(wizard_spec.get("scheme", "holdout")).strip().lower()
            session.partition(
                train_frac=float(wizard_spec.get("train_frac", 0.7)),
                seed=int(wizard_spec.get("seed", 42)),
                scheme=scheme,
                k=int(wizard_spec.get("k", 5)),
            )
            session.train(
                wizard_spec.get("engine", "CRT"),
                target_type=wizard_spec.get("target_type"),  # type: ignore[arg-type]
                max_depth=int(wizard_spec.get("max_depth", 4)),
                min_child_size=int(wizard_spec.get("min_child_size", 50)),
                min_child_weight=wizard_spec.get("min_child_weight"),  # type: ignore[arg-type]
                pd_floor=wizard_spec.get("pd_floor", 0.0005),  # type: ignore[arg-type]
                apply_jeffreys=bool(wizard_spec.get("apply_jeffreys", True)),
                engine_params=wizard_spec.get("engine_params"),  # type: ignore[arg-type]
            )
            self._tree_configs[tid] = dict(wizard_spec)
            self._tree_dirty[tid] = True
            self._tree_stale_eval[tid] = scheme != "none"
            if scheme == "none" and self._active_sample == "Testing":
                self._active_sample = "Training"
            return self._snapshot_for(tid, "Training")

        def _publish(snap: object) -> None:
            if isinstance(snap, TreeViewSnapshot):
                self.tree_snapshot_ready.emit(snap)
            self._emit_session_context(tid)

        if async_run:
            return self.run_in_worker(
                "train_pipeline", _execute, tree_id=tid, on_result=_publish
            )
        snap = _execute()
        _publish(snap)
        return snap

    def get_tree_config(self, tree_id: str | None = None) -> dict[str, object]:
        """Return a shallow copy of the stored wizard configuration for ``tree_id``."""
        tid = self._resolve_tree_id(tree_id)
        return dict(self._tree_configs.get(tid, {}))

    def get_tree_snapshot(
        self, tree_id: str | None = None, *, sample: SampleLiteral | None = None
    ) -> TreeViewSnapshot:
        tid = self._resolve_tree_id(tree_id)
        snap = self._snapshot_for(tid, self._active_sample if sample is None else sample)
        self.tree_snapshot_ready.emit(snap)
        return snap

    def evaluate_oos(self, tree_id: str | None = None, *, n_groups: int = 10) -> GainsRisksSnapshotDTO:
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        if session.state.validation_scheme == "none":
            raise ValueError(
                "[coordinator] evaluate_oos is disabled for validation_scheme='none' "
                "(UNVALIDATED — 100% Training; load an external OOT cohort instead)"
            )
        session.evaluate_oos(n_groups=n_groups)
        self._tree_stale_eval[tid] = False
        self._emit_session_context(tid)
        target_sample: SampleLiteral = (
            "Training" if session.state.validation_scheme == "cv" else "Testing"
        )
        return self.get_gains_risks(tid, sample=target_sample)

    def load_and_evaluate_oot(
        self, csv_path: str, *, tree_id: str | None = None,
        time_col: str | None = None, n_groups: int = 10, weight_oot: bool = True,
    ) -> OOTReportDTO:
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        session.load_oot(csv_path, time_col=time_col)
        report = session.evaluate_oot(n_groups=n_groups, weight_oot=weight_oot).oot_report
        if report is None:
            raise RuntimeError("[coordinator] evaluate_oot returned no OOTReport")
        dto = build_oot_report_dto(report, stamp=self._stamp_for(tid))
        self._emit_session_context(tid)
        return dto

    def load_oot(
        self, csv_path: str, *, tree_id: str | None = None,
        time_col: str | None = None, n_groups: int = 10, weight_oot: bool = True,
    ) -> OOTReportDTO:
        """Load and evaluate an external OOT cohort for ``tree_id``."""
        return self.load_and_evaluate_oot(
            csv_path,
            tree_id=tree_id,
            time_col=time_col,
            n_groups=n_groups,
            weight_oot=weight_oot,
        )

    def get_prune_sequence(self, tree_id: str | None = None) -> tuple[dict[str, object], ...]:
        return tuple(self._sessions[self._resolve_tree_id(tree_id)].get_prune_sequence())

    def prune_tree(self, alpha: float, *, tree_id: str | None = None) -> TreeViewSnapshot:
        tid = self._resolve_tree_id(tree_id)
        self._sessions[tid].prune(alpha)
        self._tree_dirty[tid] = True
        self._tree_stale_eval[tid] = True
        snap = self.get_tree_snapshot(tid)
        self._emit_session_context(tid)
        return snap

    def intervene_prune_branch(
        self, node_id: int, category: str, reason: str, *, tree_id: str | None = None
    ) -> InterventionResultDTO:
        """Apply audited prune_branch intervention (strict_audit in BANKING)."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        strict = self._stamp_for(tid).governance_mode == "BANKING"
        st = session.intervene_node(
            node_id, "prune_branch",
            payload={"category": str(category), "reason": str(reason)},
            strict_audit=strict,
        )
        self._tree_dirty[tid] = True
        self._tree_stale_eval[tid] = True
        latest = self.get_override_rows(tid)[-1]
        result = InterventionResultDTO(
            tree_id=tid, node_id=int(node_id), action="prune_branch",
            fp_before=latest.fp_before, fp_after=latest.fp_after,
            override_row=latest,
            invalidated_oos_oot=st.oos_metrics is None and st.oot_report is None,
            stamp=self._stamp_for(tid),
        )
        self.get_tree_snapshot(tid)
        self._emit_session_context(tid)
        return result

    def get_univariate_trees(
        self, tree_id: str | None = None, *, max_depth: int = 3
    ) -> tuple[dict[str, object], ...]:
        return tuple(self._sessions[self._resolve_tree_id(tree_id)].get_univariate_trees(max_depth=max_depth))

    def get_data_page(
        self, tree_id: str | None = None, *, sample: SampleLiteral | None = None,
        node_ids: Sequence[int] | None = None, offset: int = 0, limit: int = 50,
    ) -> DataPageDTO:
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        eff_sample: SampleLiteral = self._active_sample if sample is None else sample
        tree = session.active_tree
        if tree is None:
            raw = session.get_data_preview(n_rows=offset + limit)
            rows_slice = tuple(tuple(r) for r in raw["rows"][offset : offset + limit])
            resolved_nodes: tuple[int, ...] = ()
        else:
            part = _SAMPLE_TO_PARTITION[eff_sample]
            if node_ids:
                resolved_nodes = tuple(int(n) for n in node_ids)
                raw = session.get_node_cases(
                    node_ids=resolved_nodes, partition=part, n_rows=limit, offset=offset
                )
            else:
                resolved_nodes = (int(tree.root_id),)
                raw = session.get_node_cases(
                    int(tree.root_id), partition=part, n_rows=limit, offset=offset
                )
            rows_slice = tuple(tuple(r) for r in raw["rows"])
        page = build_data_page_dto(
            tree_id=tid, eff_sample=eff_sample, node_ids=resolved_nodes,
            columns=tuple(str(c) for c in raw["columns"]), rows=rows_slice,
            offset=int(offset), limit=int(limit), total_rows=int(raw["n_total"]),
            target_col=session.state.target,
            spec_roles={c: p.name.lower() for c, p in (session.state.spec or ())},
            stamp=self._stamp_for(tid),
        )
        self.data_page_ready.emit(page)
        return page

    def get_gains_risks(
        self,
        tree_id: str | None = None,
        *,
        sample: SampleLiteral | None = None,
        gains_by: str = "leaf",
        n_buckets: int = 10,
        hold_training_order: bool = False,
    ) -> GainsRisksSnapshotDTO:
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        eff_sample: SampleLiteral = self._active_sample if sample is None else sample
        part = _SAMPLE_TO_PARTITION[eff_sample]
        by_param = "bucket" if gains_by in ("percentile", "bucket") else "leaf"
        vstat = session.get_validation_status()
        dto = build_gains_risks_dto(
            tree_id=tid,
            eff_sample=eff_sample,
            gains_by=gains_by,
            gains_raw=session.get_gains_table(
                partition=part,
                by=by_param,
                n_buckets=n_buckets,
                hold_training_order=bool(hold_training_order),
            ),
            cm_raw=session.get_classification_matrix(partition=part),
            oos_oot=session.get_oos_oot_report() or {},
            cv_raw=session.get_cv_report(),
            stale_eval=self._tree_stale_eval[tid],
            stamp=self._stamp_for(tid),
            hold_training_order=bool(hold_training_order),
            validation_scheme=str(vstat.get("scheme") or "holdout"),
        )
        self.gains_risks_ready.emit(dto)
        return dto

    def get_summary(self, tree_id: str | None = None) -> SummaryDTO:
        tid = self._resolve_tree_id(tree_id)
        raw = self._sessions[tid].get_summary()
        if raw is None:
            raise ValueError("[coordinator] get_summary requires a trained model")
        dto = build_summary_dto(
            tree_id=tid, tree_name=self._tree_names[tid],
            raw=raw, stamp=self._stamp_for(tid),
        )
        self.summary_ready.emit(dto)
        return dto

    def get_rules(
        self,
        tree_id: str | None = None,
        *,
        fmt: str = "markdown",
        node_ids: Sequence[int] | None = None,
        unseen_policy: str = "exclude",
        include_surrogates: bool = False,
        table_name: str = "scoring_table",
        use_labels: bool = True,
    ) -> RulesViewDTO:
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        stamp = self._stamp_for(tid)
        tree = session.active_tree
        has_surrogates = bool(getattr(tree, "has_surrogates", False)) if tree is not None else False
        selected = tuple(int(n) for n in node_ids) if node_ids else ()
        norm_fmt = str(fmt).strip().lower()
        single_nid = selected[0] if len(selected) == 1 else None
        multi_nids = (
            selected
            if len(selected) > 1 and norm_fmt in ("sql_select", "decision")
            else None
        )
        raw_code = session.get_rules(
            format=norm_fmt,
            node_id=single_nid,
            node_ids=multi_nids,
            unseen_policy=unseen_policy,
            include_surrogates=bool(include_surrogates),
            table_name=table_name,
            use_labels=bool(use_labels),
        )
        if raw_code is None:
            raise ValueError("[coordinator] get_rules requires a trained model")
        dto = RulesViewDTO(
            tree_id=tid,
            tree_name=self._tree_names[tid],
            format=norm_fmt,  # type: ignore[arg-type]
            unseen_policy=unseen_policy,  # type: ignore[arg-type]
            selected_node_ids=selected,
            raw_code=raw_code,
            include_audit_block=stamp.governance_mode != "RESEARCH",
            audit_block_locked=stamp.governance_mode == "BANKING",
            stamp=stamp,
            include_surrogates=bool(include_surrogates),
            has_surrogates=has_surrogates,
            use_labels=bool(use_labels),
            table_name=str(table_name),
        )
        self.rules_ready.emit(dto)
        return dto

    def get_override_rows(self, tree_id: str | None = None) -> tuple[OverrideRowDTO, ...]:
        tid = self._resolve_tree_id(tree_id)
        rows = tuple(
            parse_override_row(idx, entry)
            for idx, entry in enumerate(self._sessions[tid].state.manual_overrides)
        )
        self.overrides_updated.emit(rows)
        return rows

    # -- Specialized MRM dialogs (8.0.e §7.1) ------------------------------

    def calculate_ecl(
        self, csv_path: str, *, tree_id: str | None = None,
        pd_column: str = "pd_current", eir: float | None = None,
    ) -> ECLSummaryDTO:
        """Compute IFRS 9 ECL summary (enforces BANKING guard before backend)."""
        tid = self._resolve_tree_id(tree_id)
        stamp = self._stamp_for(tid)
        if stamp.governance_mode != "BANKING":
            raise ValueError(
                "[coordinator] ECL_REQUIRES_BANKING: IFRS 9 ECL is restricted "
                f"to BANKING mode (current mode: {stamp.governance_mode})"
            )
        raw = self._sessions[tid].calculate_ecl(csv_path, pd_column=pd_column, eir=eir)
        return build_ecl_summary_dto(
            raw, pd_column=pd_column, eir=eir,
            stale_warning=self._tree_stale_eval[tid], stamp=stamp,
        )

    def score_batch(
        self, input_path: str, output_path: str, *, tree_id: str | None = None,
        unseen_policy: str = "exclude", chunksize: int = 50000, include_rules: bool = True,
    ) -> BatchScoreSummaryDTO:
        tid = self._resolve_tree_id(tree_id)
        raw = self._sessions[tid].score_batch(
            input_path, output_path, unseen_policy=unseen_policy,
            chunksize=chunksize, include_rules=include_rules,
        )
        return build_batch_summary_dto(
            raw, include_rules=include_rules, stamp=self._stamp_for(tid)
        )

    def compare_champion_challenger(
        self, eval_csv: str, *, tree_id: str | None = None,
        challenger_engine: str | None = None, challenger_params: dict | None = None,
        target: str | None = None, weight_col: str | None = None,
        unseen_policy: str = "exclude", n_groups: int = 10,
    ) -> ChampionChallengerDTO:
        tid = self._resolve_tree_id(tree_id)
        raw = self._sessions[tid].compare_champion_challenger(
            eval_csv, challenger_engine=challenger_engine,
            challenger_params=challenger_params, target=target,
            weight_col=weight_col, unseen_policy=unseen_policy, n_groups=n_groups,
        )
        return build_cc_dto(raw, stamp=self._stamp_for(tid))

    def compare_project_trees(
        self,
        champion_tree_id: str,
        challenger_tree_id: str,
        *,
        eval_csv: str | None = None,
        target: str | None = None,
        weight_col: str | None = None,
        unseen_policy: str = "exclude",
        n_groups: int = 10,
    ) -> ChampionChallengerDTO:
        """Compare two trained project trees and flag mixed governance modes."""
        champ_tid = self._resolve_tree_id(champion_tree_id)
        chall_tid = self._resolve_tree_id(challenger_tree_id)
        if champ_tid == chall_tid:
            raise ValueError("[coordinator] champion and challenger must be different trees")
        champ_session = self._sessions[champ_tid]
        chall_session = self._sessions[chall_tid]
        if champ_session.active_tree is None or chall_session.active_tree is None:
            raise ValueError("[coordinator] both project trees must be trained before comparison")
        resolved_csv = eval_csv or self._dataset_path or champ_session.state.csv_path
        if not resolved_csv:
            raise ValueError("[coordinator] evaluation CSV path is required for comparison")
        chall_params = dict(chall_session._last_train_params or {})
        raw = champ_session.compare_champion_challenger(
            str(resolved_csv),
            challenger_engine=chall_session.active_tree.method,
            challenger_params=chall_params,
            target=target,
            weight_col=weight_col,
            unseen_policy=unseen_policy,
            n_groups=n_groups,
        )
        champ_stamp = self._stamp_for(champ_tid)
        chall_stamp = self._stamp_for(chall_tid)
        raw_with_modes = dict(raw)
        raw_with_modes["champion_governance_mode"] = champ_stamp.governance_mode
        raw_with_modes["challenger_governance_mode"] = chall_stamp.governance_mode
        return build_cc_dto(raw_with_modes, stamp=champ_stamp)
