"""Single UI-to-Backend boundary coordinator for TreeGov v2 (Layer L4).

Architectural contract (DEC-35, DEC-36, DEC-43):
- Sole UI module authorized to import ``treegov.core.session_state`` and
  ``treegov.core.tree_builder.classify_governance_mode``.
- Zero numpy, pandas, or scipy imports (clean-room AST guardrail).
- Manages multi-tree ``_sessions: dict[str, Session]`` indexed by ``tree_id``,
  delegates DTO translation to ``_coordinator_dto_mappers``, and runs
  cooperative QThread tasks with per-session RLocks.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

_logger = logging.getLogger(__name__)


def _compute_file_sha256(path: str | Path) -> str | None:
    """Return lowercase SHA-256 hex digest of an existing file via streaming reads."""
    if not path or not os.path.isfile(path):
        return None
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest().lower()

from PySide6.QtCore import QObject, QThread, Signal

from treegov.core.session_state import (
    FlowState,
    PredictorType,
    Session,
    TargetType,
    load_project,
    save_project,
    serialize_imputation_spec,
    serialize_tree_model,
)
from treegov.core.tree_builder import classify_governance_mode

from ._coordinator_dto_mappers import (
    build_auto_prune_summary_dto,
    build_batch_summary_dto,
    build_cc_dto,
    build_column_profiles,
    build_data_page_dto,
    build_ecl_summary_dto,
    build_engine_descriptor_dto,
    build_gains_risks_dto,
    build_governance_stamp,
    build_node_candidates_snapshot_dto,
    build_node_edit_capabilities_dto,
    build_oot_report_dto,
    build_split_preview_dto,
    build_summary_dto,
    build_tree_snapshot_dto,
    build_univariate_bin_rows,
    build_univariate_rows,
    build_variable_profiles,
    compute_quantile_cutpoints,
    parse_override_row,
    sanitize_error_message,
    utc_now,
)
from .view_models import (
    ActionContext,
    AutoPruneSummaryDTO,
    BatchScoreSummaryDTO,
    ChampionChallengerDTO,
    DataPageDTO,
    ECLSummaryDTO,
    EngineDescriptorDTO,
    GainsRisksSnapshotDTO,
    GovernanceStamp,
    InterventionResultDTO,
    NodeCandidatesSnapshotDTO,
    NodeEditCapabilitiesDTO,
    OOTReportDTO,
    OverrideRowDTO,
    ProjectManifestDTO,
    ProjectTreeSummaryDTO,
    RulesViewDTO,
    SampleLiteral,
    SplitPreviewDTO,
    SummaryDTO,
    TaskProgressDTO,
    TreeViewSnapshot,
    UnivariateBinRowDTO,
    UnivariateRowDTO,
    ValidationSchemeLiteral,
    VariableProfileDTO,
)

__all__ = ["CoordinatorTaskWorker", "SessionCoordinator"]

_SAMPLE_TO_PARTITION: dict[str, str] = {
    "Training": "train",
    "Testing": "oos",
    "OOT": "oot",
}

_DEFAULT_TREE_NAME_RE = re.compile(r"^(?:Tree|Árbol)\s+(\d+)$")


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
    project_loaded = Signal(str)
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
        self._active_governance_mode: str = "BANKING"
        self._dataset_path: str | None = None
        self._saved_path: str | None = None
        self._project_display_name: str | None = None
        self._next_seq: int = 1
        self._global_lock = threading.RLock()
        self._active_tasks: dict[str, tuple[QThread, CoordinatorTaskWorker, threading.Event]] = {}
        self._project_study_session: Session | None = None
        self._project_study_rows: tuple[UnivariateRowDTO, ...] = ()
        self._project_study_meta: dict[str, object] = {}
        self._project_study_config: dict[str, object] = {}
        self._project_study_selected: tuple[str, ...] = ()

    @property
    def active_tree_id(self) -> str | None:
        return self._active_tree_id

    @property
    def active_sample(self) -> SampleLiteral:
        return self._active_sample

    @property
    def active_governance_mode(self) -> str:
        return self._active_governance_mode

    def set_active_governance_mode(self, mode: str) -> None:
        """Record the active Workbench governance mode for DATA_LOADED study defaults (DEC-64)."""
        norm = str(mode).strip().upper()
        if norm not in ("BANKING", "RESEARCH", "CUSTOM"):
            raise ValueError(f"[coordinator] unknown governance mode: {mode!r}")
        self._active_governance_mode = norm

    @property
    def active_task_count(self) -> int:
        return len(self._active_tasks)

    @property
    def dataset_path(self) -> str | None:
        return self._dataset_path

    @property
    def saved_path(self) -> str | None:
        return self._saved_path

    @property
    def project_display_name(self) -> str | None:
        """Return explicit project display name or active .tgproj stem, else None (DEC-81)."""
        if self._project_display_name:
            return self._project_display_name
        if not self._saved_path:
            return None
        stem = Path(self._saved_path).stem.strip()
        return stem or None

    def set_project_display_name(self, name: str) -> str:
        """Set an explicit display name for the active project (DEC-81 Pass 3)."""
        cleaned = str(name).strip()
        if not cleaned:
            raise ValueError("Project name cannot be empty")
        if len(cleaned) > 120:
            raise ValueError("Project name must be at most 120 characters")
        self._project_display_name = cleaned
        self._emit_session_context(self._active_tree_id)
        return cleaned

    def suggested_project_filename(self) -> str:
        """Return suggested ``.tgproj`` filename for File > Save Project As... (DEC-81 Pass 3)."""
        name = self.project_display_name
        if not name:
            return "treegov_project.tgproj"
        safe = re.sub(r'[<>:"/\\|?*]+', "_", name).strip().rstrip(".")
        return f"{safe or 'treegov_project'}.tgproj"

    def get_governance_stamp(self, tree_id: str | None = None) -> GovernanceStamp:
        """Return the immutable GovernanceStamp for ``tree_id``."""
        return self._stamp_for(self._resolve_tree_id(tree_id))

    def is_stale_eval(self, tree_id: str | None = None) -> bool:
        """Return whether OOS/OOT evaluations are stale for ``tree_id``."""
        return bool(self._tree_stale_eval[self._resolve_tree_id(tree_id)])

    def is_pruned(self, tree_id: str | None = None) -> bool:
        """Return True if the active tree currently has a committed pruned subtree."""
        return self._sessions[self._resolve_tree_id(tree_id)].state.pruned_tree is not None

    def get_prune_alpha(self, tree_id: str | None = None) -> float:
        """Return the currently applied cost-complexity alpha (0.0 if unpruned)."""
        raw = self._sessions[self._resolve_tree_id(tree_id)].state.prune_alpha
        return 0.0 if raw is None else float(raw)

    # -- Declarative Engine Registry Bridge (DEC-66 / DEC-71) --------------

    def list_engines(self) -> tuple[EngineDescriptorDTO, ...]:
        """Return immutable EngineDescriptorDTOs for all registered white-box engines."""
        host = (
            self._sessions[self._active_tree_id]
            if self._active_tree_id is not None and self._active_tree_id in self._sessions
            else Session()
        )
        return tuple(
            build_engine_descriptor_dto(entry) for entry in host.list_engines()
        )

    def list_engine_descriptors(self) -> tuple[EngineDescriptorDTO, ...]:
        """Alias for ``list_engines()`` returning all registered EngineDescriptorDTOs."""
        return self.list_engines()

    def get_engine_descriptor(self, engine_id: str) -> EngineDescriptorDTO:
        """Return the immutable EngineDescriptorDTO for ``engine_id``."""
        host = (
            self._sessions[self._active_tree_id]
            if self._active_tree_id is not None and self._active_tree_id in self._sessions
            else Session()
        )
        return build_engine_descriptor_dto(host.get_engine_descriptor(engine_id))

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
            eff_mode = (
                self._active_governance_mode
                if self._active_governance_mode in ("BANKING", "RESEARCH", "CUSTOM")
                else "BANKING"
            )
            is_bank = eff_mode == "BANKING"
            return build_governance_stamp(
                session,
                governance_mode=eff_mode,  # type: ignore[arg-type]
                params_fingerprint="",
                apply_jeffreys=is_bank,
                pd_floor=0.0005 if is_bank else None,
                manual_overrides_count=n_ov,
            )
        if params is None:
            return build_governance_stamp(
                session,
                governance_mode="CUSTOM",
                params_fingerprint=tree.params_fingerprint,
                apply_jeffreys=None,
                pd_floor=None,
                manual_overrides_count=n_ov,
            )
        apply_j, floor = bool(params["apply_jeffreys"]), params["pd_floor"]
        return build_governance_stamp(
            session,
            governance_mode=classify_governance_mode(apply_j, floor),
            params_fingerprint=tree.params_fingerprint,
            apply_jeffreys=apply_j,
            pd_floor=floor,
            manual_overrides_count=n_ov,
        )

    def _clear_project_univariate_study(self) -> None:
        """Invalidate project-level univariate screening cache on dataset/project reset."""
        self._project_study_session = None
        self._project_study_rows = ()
        self._project_study_meta = {}
        self._project_study_config = {}
        self._project_study_selected = ()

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
        session = self._sessions[tid]
        st = session.state
        vstat = session.get_validation_status()
        has_oos = bool(vstat.get("has_oos", False))
        has_oot = st.state in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED)
        if (self._active_sample == "Testing" and not has_oos) or (
            self._active_sample == "OOT" and not has_oot
        ):
            self._active_sample = "Training"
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

    def retranslate_default_tree_names(self) -> int:
        """Re-localize default generic tree titles (Tree N <-> Árbol N) on language switch."""
        from treegov.gui.i18n import tr as _tr

        updated = 0
        for tid, current_name in list(self._tree_names.items()):
            match = _DEFAULT_TREE_NAME_RE.match(current_name.strip())
            if match is None:
                continue
            target_name = _tr("default_tree_name_fmt").format(n=int(match.group(1)))
            if target_name == current_name:
                continue
            fold = target_name.casefold()
            if any(
                other_tid != tid and existing.strip().casefold() == fold
                for other_tid, existing in self._tree_names.items()
            ):
                continue
            self._tree_names[tid] = target_name
            updated += 1
        return updated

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
        if not self._sessions:
            self._clear_project_univariate_study()
        self._emit_session_context(self._active_tree_id)

    def close_project(self) -> None:
        """Close the active project, clearing all trees, dataset refs, and saved path (DEC-79)."""
        for store in (
            self._sessions, self._locks, self._tree_names,
            self._tree_dirty, self._tree_stale_eval, self._tree_configs,
        ):
            store.clear()
        self._active_tree_id = None
        self._dataset_path = None
        self._saved_path = None
        self._project_display_name = None
        self._active_sample = "Training"
        self._clear_project_univariate_study()
        self._emit_session_context(None)

    def is_univariate_tree(self, tree_id: str | None = None) -> bool:
        """Return True if ``tree_id`` has ``model_scope == 'UNIVARIATE'``."""
        tid = self._active_tree_id if tree_id is None else tree_id
        if tid is None or tid not in self._sessions:
            return False
        session = self._sessions[tid]
        scope = getattr(session, "model_scope", None) or getattr(
            session.state, "model_scope", "MULTIVARIATE"
        )
        return str(scope).strip().upper() == "UNIVARIATE"

    def has_live_training_cache(self, tree_id: str | None = None) -> bool:
        """Return True if ``tree_id`` has live training caches (False for reopened .tgproj)."""
        tid = self._active_tree_id if tree_id is None else tree_id
        if tid is None or tid not in self._sessions:
            return False
        session = self._sessions[tid]
        return getattr(session, "_last_train_engine", None) is not None

    def get_dataset_row_count(self, tree_id: str | None = None) -> int | None:
        """Return persisted or loaded dataset row count for ``tree_id`` (DEC-79)."""
        tid = self._active_tree_id if tree_id is None else tree_id
        if tid is None or tid not in self._sessions:
            return None
        session = self._sessions[tid]
        n_rows = getattr(session.state, "n_rows", None)
        if isinstance(n_rows, int) and not isinstance(n_rows, bool) and n_rows > 0:
            return n_rows
        df = getattr(session, "_df", None)
        if df is not None:
            return int(len(df))
        tree = session.active_tree
        if tree is not None and tree.nodes:
            return int(tree.nodes[tree.root_id].n)
        return None

    def open_dataset(
        self, csv_path: str, *, tree_id: str | None = None, tree_name: str | None = None
    ) -> str:
        from treegov.gui.i18n import tr as _tr

        resolved_name = (
            tree_name
            if tree_name is not None and str(tree_name).strip()
            else _tr("default_tree_name_fmt").format(n=1)
        )
        csv_path_str = str(csv_path)
        target_tid = self._resolve_tree_id(tree_id) if tree_id is not None else None

        # Transactional load (OC2-02): validate and load dataset into a fresh
        # Session before mutating coordinator state or creating any tree tab.
        staged = Session()
        staged.load_dataset(csv_path_str)

        self._dataset_path = csv_path_str
        self._clear_project_univariate_study()
        if target_tid is None:
            if (
                self._active_tree_id is not None
                and self._sessions[self._active_tree_id].state.state is FlowState.EMPTY
            ):
                tid = self._active_tree_id
                self._sessions[tid] = staged
            else:
                tid = self.create_tree_session(resolved_name)
                self._sessions[tid] = staged
                self._active_tree_id = tid
                self.active_tree_changed.emit(tid)
        else:
            tid = target_tid
            self._sessions[tid] = staged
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

    @staticmethod
    def _engine_detail_for(session: Session) -> str:
        """Build a concise engine + active criterion display label for HUD/summary."""
        tree = session.active_tree
        if tree is None:
            return ""
        method = str(tree.method).strip().upper()
        last_eng = getattr(session, "_last_train_engine", None)
        last_params = session._last_train_params or {}
        raw_ep = last_params.get("engine_params")
        ep_map = raw_ep if isinstance(raw_ep, Mapping) else {}
        if method == "CRT":
            crit = getattr(last_eng, "criterion", None) if last_eng is not None else None
            crit_s = str(crit if crit is not None else ep_map.get("criterion", "gini")).strip().lower()
            crit_map = {"gini": "Gini", "twoing": "Twoing", "ordered_twoing": "Ordered Twoing"}
            return f"C&RT ({crit_map.get(crit_s, crit_s)})"
        if method in ("CHAID", "CHAID_EXHAUSTIVE"):
            chi2_m = getattr(last_eng, "chi2_method", None) if last_eng is not None else None
            chi2_s = str(chi2_m if chi2_m is not None else ep_map.get("chi2_method", "pearson")).strip().lower()
            tag = "Ex-CHAID" if method == "CHAID_EXHAUSTIVE" else "CHAID"
            stat_lbl = "G²" if chi2_s == "likelihood_ratio" else "Pearson"
            return f"{tag} ({stat_lbl})"
        if method == "QUEST":
            return "QUEST"
        return str(tree.method)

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
                engine_detail=self._engine_detail_for(session),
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
        supports_pruning = False
        if tree is not None:
            try:
                eng_desc = session.get_engine_descriptor(str(tree.method))
                supports_pruning = bool(eng_desc.get("supports_pruning", False))
            except (KeyError, ValueError):
                supports_pruning = False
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
            can_undo=bool(session.can_undo_intervention),
            can_redo=bool(session.can_redo_intervention),
            manual_overrides_count=stamp.manual_overrides_count,
            target_type=target_type,  # type: ignore[arg-type]
            validation_scheme=scheme,
            supports_pruning=supports_pruning,
            univariate_tree_count=sum(
                1 for t_id in self._sessions if self.is_univariate_tree(t_id)
            ),
        )

    @staticmethod
    def _json_safe_param(val: object) -> object:
        if isinstance(val, (TargetType, PredictorType)):
            return val.name
        if isinstance(val, dict):
            return {
                str(k): SessionCoordinator._json_safe_param(v)
                for k, v in val.items()
            }
        if isinstance(val, (list, tuple, set, frozenset)):
            return [SessionCoordinator._json_safe_param(x) for x in val]
        if isinstance(val, bool) or val is None or isinstance(val, (int, str)):
            return val
        if isinstance(val, float):
            return val if (val == val and abs(val) != float("inf")) else None
        return str(val)

    def build_project_manifest(self) -> ProjectManifestDTO:
        dataset_ref = self._dataset_path or next(
            (s.state.csv_path for s in self._sessions.values() if s.state.csv_path), ""
        )
        if not dataset_ref:
            raise ValueError("[coordinator] cannot save project without a loaded dataset")
        entries: list[tuple[str, Mapping[str, object]]] = []
        for tid, session in self._sessions.items():
            st = session.state
            base_tree = st.tree
            active_tree = session.active_tree
            stamp = self._stamp_for(tid)
            serial_params = {
                str(k): self._json_safe_param(v)
                for k, v in (session._last_train_params or {}).items()
            }
            spec_map = {c: p.name for c, p in st.spec} if st.spec else {}
            target_col = st.target
            raw_tt = serial_params.get("target_type")
            target_type_str = str(raw_tt) if raw_tt is not None else None
            preds_list = [c for c, _ in st.spec] if st.spec else None

            entry: dict[str, object] = {
                "name": self._tree_names[tid],
                "engine": active_tree.method if active_tree is not None else "UNSET",
                "train_params": serial_params,
                "spec": spec_map,
                "seed": st.seed,
                "validation_scheme": st.validation_scheme,
                "partition": {
                    "scheme": st.validation_scheme,
                    "train_frac": st.train_frac,
                    "seed": st.seed,
                    "k": st.cv_k,
                    "cv_k": st.cv_k,
                    "stratify_by": st.stratify_by,
                },
                "governance_mode": stamp.governance_mode,
                "apply_jeffreys": stamp.apply_jeffreys,
                "pd_floor": stamp.pd_floor,
                "params_fingerprint": stamp.params_fingerprint or "untrained",
                "manual_overrides": [list(row) for row in st.manual_overrides],
                "model_scope": session.model_scope,
                "univariate_predictor": session.univariate_predictor,
            }
            if isinstance(serial_params.get("engine_params"), Mapping):
                entry["engine_params"] = dict(serial_params["engine_params"])  # type: ignore[arg-type]
            w_col = getattr(session, "_w_col", None)
            if w_col:
                entry["weight_col"] = str(w_col)
            if st.population_col:
                entry["population_col"] = str(st.population_col)
                entry["population_ok_values"] = [str(v) for v in st.population_ok_values]
            raw_iv = getattr(session, "_custom_intervals", None)
            if isinstance(raw_iv, Mapping) and raw_iv:
                entry["intervals"] = {
                    str(col): [float(edge) for edge in edges]
                    for col, edges in raw_iv.items()
                }
            if st.class_labels:
                entry["class_labels"] = [
                    [self._json_safe_param(k), str(v)] for k, v in st.class_labels
                ]
            ds_n_rows = self.get_dataset_row_count(tid)
            if ds_n_rows is not None and ds_n_rows >= 0:
                entry["dataset_n_rows"] = int(ds_n_rows)
            if base_tree is not None:
                entry["tree_snapshot"] = serialize_tree_model(
                    base_tree,
                    target=target_col,
                    target_type=target_type_str,
                    predictors=preds_list,
                )
                if st.pruned_tree is not None:
                    entry["pruned_tree_snapshot"] = serialize_tree_model(
                        st.pruned_tree,
                        target=target_col,
                        target_type=target_type_str,
                        predictors=preds_list,
                    )
                    entry["prune_alpha"] = (
                        None if st.prune_alpha is None else float(st.prune_alpha)
                    )
                if session._imputer is not None and session._imputer.spec is not None:
                    entry["imputer_spec"] = serialize_imputation_spec(
                        session._imputer.spec
                    )
                if active_tree is not None:
                    entry["summary_metrics"] = {
                        "n_nodes": len(active_tree.nodes),
                        "n_leaves": sum(1 for nd in active_tree.nodes if nd.is_leaf),
                        "max_depth": max(
                            (int(nd.depth) for nd in active_tree.nodes), default=0
                        ),
                    }
            entries.append((tid, entry))
        dataset_sha256 = (
            _compute_file_sha256(self._dataset_path)
            if self._dataset_path
            else None
        )
        return ProjectManifestDTO(
            schema_version="2.0",
            dataset_ref=dataset_ref,
            dataset_sha256=dataset_sha256,
            trees=tuple(entries),
            utc_timestamp=utc_now(),
        )

    def save_project(self, path: str | Path) -> ProjectManifestDTO:
        manifest_dto = self.build_project_manifest()
        top_n_rows = next(
            (
                int(entry["dataset_n_rows"])
                for _tid, entry in manifest_dto.trees
                if isinstance(entry.get("dataset_n_rows"), int)
                and not isinstance(entry.get("dataset_n_rows"), bool)
            ),
            None,
        )
        payload: dict[str, object] = {
            "schema_version": manifest_dto.schema_version,
            "dataset_ref": manifest_dto.dataset_ref,
            "dataset_sha256": manifest_dto.dataset_sha256,
            "trees": {tid: dict(entry) for tid, entry in manifest_dto.trees},
            "utc_timestamp": manifest_dto.utc_timestamp,
        }
        if top_n_rows is not None:
            payload["dataset_n_rows"] = top_n_rows
        saved = save_project(payload, path)
        self._saved_path = str(saved)
        self._project_display_name = None
        for tid in self._tree_dirty:
            self._tree_dirty[tid] = False
        self._emit_session_context(self._active_tree_id)
        return manifest_dto

    def open_project(self, path: str | Path) -> ProjectManifestDTO:
        # Transactional open (OC2-01): build and restore all sessions into local
        # staging containers before mutating live coordinator state.
        loaded = load_project(path)
        new_dataset_path = str(loaded["dataset_ref"])
        new_saved_path = str(Path(path))
        staged_sessions: dict[str, Session] = {}
        staged_locks: dict[str, threading.RLock] = {}
        staged_names: dict[str, str] = {}
        staged_dirty: dict[str, bool] = {}
        staged_stale: dict[str, bool] = {}
        staged_configs: dict[str, dict[str, object]] = {}
        ordered: list[tuple[str, Mapping[str, object]]] = []
        first_tid: str | None = None
        first_trained_tid: str | None = None
        expected_sha = loaded.get("dataset_sha256")
        sha_ok = True
        shared_df = None
        if os.path.isfile(new_dataset_path):
            if isinstance(expected_sha, str) and expected_sha.strip():
                actual_sha = _compute_file_sha256(new_dataset_path)
                if (
                    actual_sha is None
                    or actual_sha.lower() != expected_sha.strip().lower()
                ):
                    sha_ok = False
                    _logger.warning(
                        "[coordinator] MRM dataset SHA-256 mismatch for %s: "
                        "expected=%s, actual=%s; failing closed to inspection mode",
                        new_dataset_path,
                        expected_sha.strip().lower(),
                        actual_sha,
                    )
            if sha_ok:
                try:
                    loader = Session()
                    loader.load_dataset(new_dataset_path)
                    shared_df = loader._df
                except (ValueError, OSError):
                    shared_df = None

        trees_map = loaded["trees"]
        if isinstance(trees_map, Mapping):
            for tid, entry in trees_map.items():
                session = Session()
                tree_snap = entry.get("tree_snapshot")
                if isinstance(tree_snap, Mapping):
                    train_p = (
                        dict(entry["train_params"])
                        if isinstance(entry.get("train_params"), Mapping)
                        else {}
                    )
                    part_m = (
                        dict(entry["partition"])
                        if isinstance(entry.get("partition"), Mapping)
                        else None
                    )
                    eng_p = (
                        dict(entry["engine_params"])
                        if isinstance(entry.get("engine_params"), Mapping)
                        else (
                            dict(train_p["engine_params"])
                            if isinstance(train_p.get("engine_params"), Mapping)
                            else None
                        )
                    )
                    raw_target = tree_snap.get("target") or train_p.get("target")
                    raw_spec = entry.get("spec")
                    raw_cl = entry.get("class_labels")
                    parsed_cl = None
                    if isinstance(raw_cl, Mapping):
                        parsed_cl = dict(raw_cl)
                    elif isinstance(raw_cl, (list, tuple)):
                        parsed_cl = [
                            (pair[0], str(pair[1]))
                            for pair in raw_cl
                            if isinstance(pair, (list, tuple)) and len(pair) >= 2
                        ]
                    raw_pok = entry.get("population_ok_values")
                    parsed_pok = (
                        tuple(str(v) for v in raw_pok)
                        if isinstance(raw_pok, (list, tuple))
                        else None
                    )
                    raw_iv = entry.get("intervals")
                    parsed_iv = (
                        {
                            str(k): [float(x) for x in v]
                            for k, v in raw_iv.items()
                            if isinstance(v, (list, tuple))
                        }
                        if isinstance(raw_iv, Mapping)
                        else None
                    )
                    ds_n_rows = (
                        int(entry["dataset_n_rows"])
                        if isinstance(entry.get("dataset_n_rows"), int)
                        and not isinstance(entry.get("dataset_n_rows"), bool)
                        else (
                            int(loaded["dataset_n_rows"])
                            if isinstance(loaded.get("dataset_n_rows"), int)
                            and not isinstance(loaded.get("dataset_n_rows"), bool)
                            else None
                        )
                    )
                    session.restore_persisted_tree(
                        tree_snap,
                        pruned_tree=(
                            entry["pruned_tree_snapshot"]
                            if isinstance(entry.get("pruned_tree_snapshot"), Mapping)
                            else None
                        ),
                        prune_alpha=(
                            None
                            if entry.get("prune_alpha") is None
                            else float(entry["prune_alpha"])  # type: ignore[arg-type]
                        ),
                        manual_overrides=entry.get("manual_overrides") or (),  # type: ignore[arg-type]
                        model_scope=str(entry.get("model_scope") or "MULTIVARIATE"),
                        univariate_predictor=(
                            None
                            if entry.get("univariate_predictor") is None
                            else str(entry["univariate_predictor"])
                        ),
                        imputer_spec=(
                            entry["imputer_spec"]
                            if isinstance(entry.get("imputer_spec"), Mapping)
                            else None
                        ),
                        spec=raw_spec if isinstance(raw_spec, Mapping) else None,  # type: ignore[arg-type]
                        target=None if raw_target is None else str(raw_target),
                        class_labels=parsed_cl,  # type: ignore[arg-type]
                        train_params=train_p or None,
                        engine_params=eng_p,
                        apply_jeffreys=(
                            None
                            if entry.get("apply_jeffreys") is None
                            else bool(entry["apply_jeffreys"])
                        ),
                        pd_floor=(
                            None
                            if entry.get("pd_floor") is None
                            else float(entry["pd_floor"])  # type: ignore[arg-type]
                        ),
                        seed=(
                            None
                            if entry.get("seed") is None
                            else int(entry["seed"])  # type: ignore[arg-type]
                        ),
                        validation_scheme=(
                            None
                            if entry.get("validation_scheme") is None
                            else str(entry["validation_scheme"])
                        ),
                        partition=part_m,
                        weight_col=(
                            None
                            if entry.get("weight_col") is None
                            else str(entry["weight_col"])
                        ),
                        population_col=(
                            None
                            if entry.get("population_col") is None
                            else str(entry["population_col"])
                        ),
                        population_ok_values=parsed_pok,
                        intervals=parsed_iv,
                        dataset_n_rows=ds_n_rows,
                        df=shared_df,
                    )
                elif sha_ok and os.path.isfile(new_dataset_path):
                    session.load_dataset(new_dataset_path)
                tid_s = str(tid)
                staged_sessions[tid_s] = session
                staged_locks[tid_s] = threading.RLock()
                staged_names[tid_s] = str(entry["name"])
                staged_dirty[tid_s] = False
                if isinstance(tree_snap, Mapping):
                    staged_stale[tid_s] = (
                        session.state.validation_scheme in ("holdout", "cv")
                        and session.state.oos_metrics is None
                    )
                else:
                    staged_stale[tid_s] = False
                cfg_entry = dict(entry)
                if isinstance(tree_snap, Mapping):
                    if tree_snap.get("target") is not None:
                        cfg_entry.setdefault("target", tree_snap["target"])
                    if isinstance(tree_snap.get("predictors"), (list, tuple)):
                        cfg_entry.setdefault("predictors", list(tree_snap["predictors"]))
                    if isinstance(entry.get("train_params"), Mapping):
                        for tp_k in (
                            "max_depth", "min_parent_size", "min_child_size",
                            "min_child_weight", "pd_floor", "apply_jeffreys",
                            "target_type", "engine_params",
                        ):
                            if tp_k in entry["train_params"]:  # type: ignore[operator]
                                cfg_entry.setdefault(tp_k, entry["train_params"][tp_k])  # type: ignore[index]
                    if isinstance(entry.get("partition"), Mapping):
                        part_cfg = entry["partition"]
                        if part_cfg.get("scheme") is not None:
                            cfg_entry.setdefault("scheme", part_cfg["scheme"])
                        if part_cfg.get("train_frac") is not None:
                            cfg_entry.setdefault("train_frac", part_cfg["train_frac"])
                        if part_cfg.get("k") is not None:
                            cfg_entry.setdefault("k", part_cfg["k"])
                        if part_cfg.get("stratify_by") is not None:
                            cfg_entry.setdefault("stratify_by", part_cfg["stratify_by"])
                staged_configs[tid_s] = cfg_entry
                ordered.append((tid_s, dict(entry)))
                if first_tid is None:
                    first_tid = tid_s
                if first_trained_tid is None and session.active_tree is not None:
                    first_trained_tid = tid_s

        # Commit staged state atomically once every tree restored cleanly.
        self._sessions.clear()
        self._sessions.update(staged_sessions)
        self._locks.clear()
        self._locks.update(staged_locks)
        self._tree_names.clear()
        self._tree_names.update(staged_names)
        self._tree_dirty.clear()
        self._tree_dirty.update(staged_dirty)
        self._tree_stale_eval.clear()
        self._tree_stale_eval.update(staged_stale)
        self._tree_configs.clear()
        self._tree_configs.update(staged_configs)
        self._clear_project_univariate_study()
        self._dataset_path = new_dataset_path
        self._saved_path = new_saved_path
        self._project_display_name = None
        self._active_tree_id = first_trained_tid or first_tid
        if self._active_tree_id is not None:
            self.active_tree_changed.emit(self._active_tree_id)
        self._emit_session_context(self._active_tree_id)
        self.project_loaded.emit(self._active_tree_id or "")
        return ProjectManifestDTO(
            schema_version=str(loaded["schema_version"]), dataset_ref=self._dataset_path,
            dataset_sha256=None if loaded.get("dataset_sha256") is None else str(loaded["dataset_sha256"]),
            trees=tuple(ordered), utc_timestamp=str(loaded["utc_timestamp"]),
        )

    def load_project(self, path: str | Path) -> ProjectManifestDTO:
        """Alias for ``open_project(path)`` supporting both .tgproj v1.0 and v2.0."""
        return self.open_project(path)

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
        sample_breakdown = None
        projection_ok = eff_sample == "Training"
        if eff_sample != "Training":
            if hasattr(session, "get_node_sample_breakdown"):
                try:
                    sample_breakdown = session.get_node_sample_breakdown(eff_sample)
                    projection_ok = True
                except (RuntimeError, ValueError):
                    sample_breakdown = None
            if sample_breakdown is None:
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
            sample_breakdown=sample_breakdown,
        )

    def run_wizard_pipeline(
        self, tree_id: str, wizard_spec: Mapping[str, object], *, async_run: bool = False
    ) -> TreeViewSnapshot | str:
        """Execute fix_spec -> partition -> train atomically (sync or worker)."""
        tid = self._resolve_tree_id(tree_id)

        def _execute() -> TreeViewSnapshot:
            prev_session = self._sessions[tid]
            if prev_session._df is None:
                raise ValueError("[session] reset_to_data_loaded in EMPTY state")
            # DEC-93C (T17-02): stage reconfiguration/retraining on a candidate
            # Session so any backend ValueError preserves the prior TRAINED model.
            session = Session()
            session._df = prev_session._df
            session._state = prev_session.state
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
            raw_cm = wizard_spec.get("cost_matrix")
            resolved_cm: tuple[tuple[float, ...], ...] | None = None
            if raw_cm:
                resolved_cm = tuple(
                    tuple(float(v) for v in row)
                    for row in raw_cm  # type: ignore[union-attr]
                )
            raw_priors = wizard_spec.get("priors")
            if raw_priors is None:
                p_mode = str(wizard_spec.get("priors_mode", "training") or "training").strip().lower()
                p_vec = wizard_spec.get("priors_vector")
                if p_mode == "custom" and p_vec:
                    resolved_priors: object = tuple(float(v) for v in p_vec)  # type: ignore[union-attr]
                else:
                    resolved_priors = p_mode
            else:
                resolved_priors = raw_priors

            session.fix_spec(
                str(wizard_spec["target"]), spec=resolved_spec,
                predictors=wizard_spec.get("predictors"),  # type: ignore[arg-type]
                target_class=wizard_spec["target_class"],  # type: ignore[arg-type]
                class_labels=wizard_spec["class_labels"],  # type: ignore[arg-type]
                weight_col=wizard_spec.get("weight_col"),  # type: ignore[arg-type]
                population_col=wizard_spec.get("population_col"),  # type: ignore[arg-type]
                population_ok_values=wizard_spec.get("population_ok_values"),  # type: ignore[arg-type]
                cost_matrix=resolved_cm,
                intervals=wizard_spec.get("intervals"),  # type: ignore[arg-type]
                priors=resolved_priors,  # type: ignore[arg-type]
                adjust_priors_by_costs=bool(wizard_spec.get("adjust_priors_by_costs", False)),
            )
            scheme = str(wizard_spec.get("scheme", "holdout")).strip().lower()
            stratify_by = str(wizard_spec.get("stratify_by") or "count").strip().lower()
            session.partition(
                train_frac=float(wizard_spec.get("train_frac", 0.7)),
                seed=int(wizard_spec.get("seed", 42)),
                scheme=scheme,
                k=int(wizard_spec.get("k", 5)),
                stratify_by=stratify_by,
            )
            raw_min_parent = wizard_spec.get("min_parent_size")
            min_parent_size: int | None = (
                None if raw_min_parent is None else int(raw_min_parent)  # type: ignore[arg-type]
            )
            use_auto_prune = bool(wizard_spec.get("auto_prune", False))
            if use_auto_prune:
                se_mult = float(wizard_spec.get("se_multiplier", 1.0))  # type: ignore[arg-type]
                raw_md = wizard_spec.get("max_depth")
                md_opt = None if raw_md is None else int(raw_md)  # type: ignore[arg-type]
                session.grow_and_prune(
                    wizard_spec.get("engine", "CRT"),
                    target_type=wizard_spec.get("target_type"),  # type: ignore[arg-type]
                    max_depth=md_opt,
                    min_parent_size=min_parent_size,
                    min_child_size=int(wizard_spec.get("min_child_size", 50)),
                    min_child_weight=wizard_spec.get("min_child_weight"),  # type: ignore[arg-type]
                    pd_floor=wizard_spec.get("pd_floor", 0.0005),  # type: ignore[arg-type]
                    apply_jeffreys=bool(wizard_spec.get("apply_jeffreys", True)),
                    engine_params=wizard_spec.get("engine_params"),  # type: ignore[arg-type]
                    se_multiplier=se_mult,
                )
            else:
                session.train(
                    wizard_spec.get("engine", "CRT"),
                    target_type=wizard_spec.get("target_type"),  # type: ignore[arg-type]
                    max_depth=int(wizard_spec.get("max_depth", 4)),
                    min_parent_size=min_parent_size,
                    min_child_size=int(wizard_spec.get("min_child_size", 50)),
                    min_child_weight=wizard_spec.get("min_child_weight"),  # type: ignore[arg-type]
                    pd_floor=wizard_spec.get("pd_floor", 0.0005),  # type: ignore[arg-type]
                    apply_jeffreys=bool(wizard_spec.get("apply_jeffreys", True)),
                    engine_params=wizard_spec.get("engine_params"),  # type: ignore[arg-type]
                )
            self._sessions[tid] = session
            self._tree_configs[tid] = dict(wizard_spec)
            self._tree_dirty[tid] = True
            if use_auto_prune and scheme in ("holdout", "cv"):
                try:
                    session.evaluate_oos()
                    self._tree_stale_eval[tid] = False
                except (KeyError, ValueError, RuntimeError):
                    self._tree_stale_eval[tid] = True
            else:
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
        if (
            session.state.validation_scheme == "none"
            or session.state.oos_metrics is not None
        ):
            self._tree_stale_eval[tid] = False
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

    def get_unpruned_tree_stats(self, tree_id: str | None = None) -> dict[str, object] | None:
        """Return base unpruned tree T_0 stats (alpha=0.0, n_leaves, r_subtree) if trained."""
        raw = self._sessions[self._resolve_tree_id(tree_id)].get_unpruned_tree_stats()
        return None if raw is None else dict(raw)

    def prune_tree(self, alpha: float, *, tree_id: str | None = None) -> TreeViewSnapshot:
        tid = self._resolve_tree_id(tree_id)
        self._sessions[tid].prune(alpha)
        self._tree_dirty[tid] = True
        self._tree_stale_eval[tid] = True
        snap = self.get_tree_snapshot(tid)
        self._emit_session_context(tid)
        return snap

    def unprune_tree(self, tree_id: str | None = None) -> TreeViewSnapshot:
        """Restore the exact unpruned trained tree unconditionally (DEC-72)."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        session.unprune()
        self._tree_dirty[tid] = True
        scheme = str(session.state.validation_scheme or "holdout").strip().lower()
        if scheme in ("holdout", "cv"):
            try:
                session.evaluate_oos()
                self._tree_stale_eval[tid] = False
            except (KeyError, ValueError, RuntimeError):
                self._tree_stale_eval[tid] = True
        else:
            self._tree_stale_eval[tid] = False
        snap = self.get_tree_snapshot(tid)
        self._emit_session_context(tid)
        return snap

    def auto_prune(
        self, tree_id: str | None = None, *, se_multiplier: float = 1.0
    ) -> AutoPruneSummaryDTO:
        """Apply automated Breiman m-SE cost-complexity pruning on a trained tree (DEC-69)."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        report = session.auto_prune(se_multiplier=float(se_multiplier))
        self._tree_dirty[tid] = True
        scheme = str(session.state.validation_scheme or "holdout").strip().lower()
        if scheme in ("holdout", "cv"):
            try:
                session.evaluate_oos()
                self._tree_stale_eval[tid] = False
            except (KeyError, ValueError, RuntimeError):
                self._tree_stale_eval[tid] = True
        else:
            self._tree_stale_eval[tid] = False
        dto = build_auto_prune_summary_dto(
            report, tree_id=tid, stamp=self._stamp_for(tid)
        )
        self.get_tree_snapshot(tid)
        self._emit_session_context(tid)
        return dto

    def auto_prune_tree(
        self, se_multiplier: float = 1.0, *, tree_id: str | None = None
    ) -> AutoPruneSummaryDTO:
        """Alias for ``auto_prune(tree_id=..., se_multiplier=...)`` (DEC-69)."""
        return self.auto_prune(tree_id=tree_id, se_multiplier=se_multiplier)

    def grow_and_prune(
        self,
        tree_id: str | None = None,
        *,
        se_multiplier: float = 1.0,
        engine: str | None = None,
        max_depth: int | None = None,
        min_parent_size: int | None = None,
        min_child_size: int | None = None,
        min_child_weight: float | None = None,
        engine_params: Mapping[str, object] | None = None,
        async_run: bool = False,
    ) -> TreeViewSnapshot | str:
        """Atomically grow a maximal tree and apply m-SE pruning (DEC-69, DEC-71)."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        stored_cfg = self._tree_configs.get(tid, {})
        if stored_cfg and stored_cfg.get("target") and stored_cfg.get("predictors"):
            merged = dict(stored_cfg)
            if engine is not None:
                merged["engine"] = engine
            if max_depth is not None:
                merged["max_depth"] = int(max_depth)
            if min_parent_size is not None:
                merged["min_parent_size"] = int(min_parent_size)
            if min_child_size is not None:
                merged["min_child_size"] = int(min_child_size)
            if min_child_weight is not None:
                merged["min_child_weight"] = float(min_child_weight)
            if engine_params is not None:
                merged["engine_params"] = dict(engine_params)
            merged["auto_prune"] = True
            merged["se_multiplier"] = float(se_multiplier)
            return self.run_wizard_pipeline(tid, merged, async_run=async_run)

        if session.state.state is FlowState.PARTITIONED:
            session.grow_and_prune(
                engine or "CRT",
                max_depth=max_depth,
                min_parent_size=min_parent_size,
                min_child_size=50 if min_child_size is None else int(min_child_size),
                min_child_weight=min_child_weight,
                engine_params=engine_params,
                se_multiplier=float(se_multiplier),
            )
            self._tree_dirty[tid] = True
            scheme = str(session.state.validation_scheme or "holdout").strip().lower()
            if scheme in ("holdout", "cv"):
                try:
                    session.evaluate_oos()
                    self._tree_stale_eval[tid] = False
                except (KeyError, ValueError, RuntimeError):
                    self._tree_stale_eval[tid] = True
            else:
                self._tree_stale_eval[tid] = False
            snap = self.get_tree_snapshot(tid)
            self._emit_session_context(tid)
            return snap

        self.auto_prune(tid, se_multiplier=se_multiplier)
        return self.get_tree_snapshot(tid)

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

    def _require_training_sample(self) -> None:
        if self._active_sample in {"Testing", "OOT"}:
            raise RuntimeError(
                "[coordinator] structural edits are blocked on Testing/OOT samples"
            )

    def _finish_intervention(
        self, tid: str, st: object, action_fallback: str
    ) -> InterventionResultDTO:
        self._tree_dirty[tid] = True
        self._tree_stale_eval[tid] = True
        rows = self.get_override_rows(tid)
        latest = rows[-1]
        invalidated = (
            getattr(st, "oos_metrics", None) is None
            and getattr(st, "oot_report", None) is None
        )
        result = InterventionResultDTO(
            tree_id=tid,
            node_id=int(latest.node_id),
            action=str(latest.action or action_fallback),
            fp_before=latest.fp_before,
            fp_after=latest.fp_after,
            override_row=latest,
            invalidated_oos_oot=invalidated,
            stamp=self._stamp_for(tid),
        )
        self.get_tree_snapshot(tid)
        self._emit_session_context(tid)
        return result

    def get_node_candidates(
        self, node_id: int, *, tree_id: str | None = None
    ) -> NodeCandidatesSnapshotDTO:
        """Return read-only candidate predictors and surrogates for ``node_id``."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        raw = session.list_node_candidates(int(node_id))
        return build_node_candidates_snapshot_dto(raw, tree_id=tid)

    def preview_split(
        self,
        node_id: int,
        predictor: str,
        split_spec: Mapping[str, object],
        *,
        tree_id: str | None = None,
    ) -> SplitPreviewDTO:
        """Return read-only validation and routed counts for a manual split."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        raw = session.preview_split(int(node_id), str(predictor), split_spec)
        return build_split_preview_dto(raw)

    def get_node_edit_capabilities(
        self, node_id: int, *, tree_id: str | None = None
    ) -> NodeEditCapabilitiesDTO:
        """Compute per-node interactive editing eligibility from the active tree."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        tree = session.active_tree
        st = session.state
        nid = int(node_id)
        if tree is None or nid < 0 or nid >= len(tree.nodes):
            raise ValueError(f"[coordinator] invalid node_id: {node_id!r}")

        reasons: list[tuple[str, str]] = []
        scope = str(
            getattr(session, "model_scope", None)
            or getattr(st, "model_scope", "MULTIVARIATE")
            or "MULTIVARIATE"
        ).strip().upper()
        if scope != "MULTIVARIATE":
            for aid in (
                "act_grow_tree_one_level",
                "act_grow_branch",
                "act_remove_branch",
                "act_select_predictor",
                "act_select_surrogate",
                "act_define_split",
                "act_move_node_left",
                "act_move_node_right",
            ):
                reasons.append((aid, "iedit_err_univariate"))
            return build_node_edit_capabilities_dto(
                nid,
                can_grow_one_level=False,
                can_grow_branch=False,
                can_remove_branch=False,
                can_select_predictor=False,
                can_select_surrogate=False,
                can_define_split=False,
                can_move_left=False,
                can_move_right=False,
                disabled_reasons=reasons,
            )

        engine = getattr(session, "_last_train_engine", None)
        has_cache = all(
            getattr(session, attr, None) is not None
            for attr in ("_last_train_engine", "_last_train_params", "_X_train", "_y_train")
        )
        node = tree.nodes[nid]
        is_leaf = bool(node.is_leaf)

        can_grow = is_leaf and has_cache
        if not is_leaf:
            reasons.append(("act_grow_tree_one_level", "iedit_err_requires_leaf"))
            reasons.append(("act_grow_branch", "iedit_err_requires_leaf"))
        elif not has_cache:
            reasons.append(("act_grow_tree_one_level", "iedit_err_no_cache"))
            reasons.append(("act_grow_branch", "iedit_err_no_cache"))

        can_remove = not is_leaf
        if is_leaf:
            reasons.append(("act_remove_branch", "ctx_prune_leaf_tip"))

        can_sel_pred = has_cache
        if not has_cache:
            reasons.append(("act_select_predictor", "iedit_err_no_cache"))

        can_define = has_cache and hasattr(engine, "score_split")
        if not has_cache:
            reasons.append(("act_define_split", "iedit_err_no_cache"))
        elif not hasattr(engine, "score_split"):
            reasons.append(("act_define_split", "iedit_err_no_score_split"))

        supports_surr = bool(hasattr(engine, "surrogate_splits"))
        has_surr = False
        if not is_leaf and supports_surr:
            if getattr(node, "surrogates", ()):
                has_surr = True
            elif has_cache:
                try:
                    raw_cand = session.list_node_candidates(nid)
                    supports_surr = bool(raw_cand.get("supports_surrogates", False))
                    has_surr = bool(raw_cand.get("surrogates"))
                except (KeyError, ValueError, RuntimeError):
                    has_surr = False
        can_surr = (not is_leaf) and supports_surr and has_surr
        if is_leaf:
            reasons.append(("act_select_surrogate", "iedit_err_requires_internal"))
        elif not supports_surr:
            reasons.append(("act_select_surrogate", "iedit_err_no_surrogate_support"))
        elif not has_surr:
            reasons.append(("act_select_surrogate", "iedit_err_no_surrogates"))

        can_left = False
        can_right = False
        if node.parent_id is None:
            reasons.append(("act_move_node_left", "iedit_err_root_no_move"))
            reasons.append(("act_move_node_right", "iedit_err_root_no_move"))
        else:
            parent = tree.nodes[int(node.parent_id)]
            psplit = getattr(parent, "split", None)
            if psplit is not None and getattr(psplit, "threshold", None) is not None:
                reasons.append(("act_move_node_left", "iedit_err_threshold_no_move"))
                reasons.append(("act_move_node_right", "iedit_err_threshold_no_move"))
            else:
                cids = tuple(int(c) for c in getattr(parent, "child_ids", ()))
                if nid in cids:
                    idx = cids.index(nid)
                    can_left = idx > 0
                    can_right = idx < len(cids) - 1
                    if not can_left:
                        reasons.append(("act_move_node_left", "iedit_err_already_leftmost"))
                    if not can_right:
                        reasons.append(("act_move_node_right", "iedit_err_already_rightmost"))
                else:
                    reasons.append(("act_move_node_left", "iedit_err_root_no_move"))
                    reasons.append(("act_move_node_right", "iedit_err_root_no_move"))

        return build_node_edit_capabilities_dto(
            nid,
            can_grow_one_level=can_grow,
            can_grow_branch=can_grow,
            can_remove_branch=can_remove,
            can_select_predictor=can_sel_pred,
            can_select_surrogate=can_surr,
            can_define_split=can_define,
            can_move_left=can_left,
            can_move_right=can_right,
            disabled_reasons=reasons,
        )

    def edit_node_structure(
        self,
        action: str,
        node_id: int | None,
        *,
        category: str,
        reason: str,
        params: Mapping[str, object] | None = None,
        tree_id: str | None = None,
    ) -> InterventionResultDTO:
        """Apply an audited interactive structural edit on the Training sample."""
        self._require_training_sample()
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        cat, rsn = str(category), str(reason)
        p = dict(params) if isinstance(params, Mapping) else {}
        act = str(action).strip()

        if act == "grow_tree_one_level":
            st = session.grow_one_level(node_id=None, category=cat, reason=rsn)
        elif act == "grow_one_level":
            st = session.grow_one_level(
                node_id=None if node_id is None else int(node_id),
                category=cat,
                reason=rsn,
            )
        elif act in ("remove_one_level", "remove_tree_one_level"):
            st = session.remove_one_level(category=cat, reason=rsn)
        elif act == "grow_branch":
            if node_id is None:
                raise ValueError("[coordinator] grow_branch requires node_id")
            st = session.grow_branch(
                int(node_id),
                max_additional_depth=p.get("max_additional_depth"),  # type: ignore[arg-type]
                category=cat,
                reason=rsn,
            )
        elif act in ("remove_branch", "prune_branch"):
            if node_id is None:
                raise ValueError("[coordinator] remove_branch requires node_id")
            st = session.remove_branch(int(node_id), category=cat, reason=rsn)
        elif act == "select_predictor":
            if node_id is None or "predictor" not in p:
                raise ValueError("[coordinator] select_predictor requires node_id and predictor")
            st = session.select_predictor(
                int(node_id), str(p["predictor"]), category=cat, reason=rsn
            )
        elif act == "select_surrogate":
            if node_id is None or "surrogate_index" not in p:
                raise ValueError(
                    "[coordinator] select_surrogate requires node_id and surrogate_index"
                )
            st = session.select_surrogate(
                int(node_id), int(p["surrogate_index"]), category=cat, reason=rsn  # type: ignore[arg-type]
            )
        elif act == "define_split":
            if node_id is None or "predictor" not in p or "split_spec" not in p:
                raise ValueError(
                    "[coordinator] define_split requires node_id, predictor, and split_spec"
                )
            st = session.define_split(
                int(node_id),
                str(p["predictor"]),
                p["split_spec"],  # type: ignore[arg-type]
                category=cat,
                reason=rsn,
            )
        elif act == "move_node_left":
            if node_id is None:
                raise ValueError("[coordinator] move_node_left requires node_id")
            st = session.move_node_sibling(int(node_id), "left", category=cat, reason=rsn)
        elif act == "move_node_right":
            if node_id is None:
                raise ValueError("[coordinator] move_node_right requires node_id")
            st = session.move_node_sibling(int(node_id), "right", category=cat, reason=rsn)
        elif act == "move_node_sibling":
            if node_id is None or "direction" not in p:
                raise ValueError(
                    "[coordinator] move_node_sibling requires node_id and direction"
                )
            st = session.move_node_sibling(
                int(node_id), str(p["direction"]), category=cat, reason=rsn
            )
        else:
            raise ValueError(f"[coordinator] unknown structural edit action: {action!r}")
        return self._finish_intervention(tid, st, act)

    def undo_intervention(
        self, tree_id: str | None = None
    ) -> InterventionResultDTO:
        """Undo the latest structural intervention (blocked on Testing/OOT)."""
        self._require_training_sample()
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        st = session.undo_last_intervention()
        return self._finish_intervention(tid, st, "revert_override")

    def redo_intervention(
        self, tree_id: str | None = None
    ) -> InterventionResultDTO:
        """Redo the latest undone structural intervention (blocked on Testing/OOT)."""
        self._require_training_sample()
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        st = session.redo_last_intervention()
        return self._finish_intervention(tid, st, "redo_override")

    def get_univariate_trees(
        self,
        tree_id: str | None = None,
        *,
        max_depth: int = 3,
        predictors: Sequence[str] | None = None,
    ) -> tuple[dict[str, object], ...]:
        """Run univariate tree screening and return raw native-Python row dicts."""
        session = self._sessions[self._resolve_tree_id(tree_id)]
        return tuple(
            session.get_univariate_trees(
                max_depth=max_depth, predictors=predictors
            )
        )

    def get_univariate_rows(
        self,
        tree_id: str | None = None,
        *,
        max_depth: int = 3,
        predictors: Sequence[str] | None = None,
    ) -> tuple[tuple[UnivariateRowDTO, ...], dict[str, object]]:
        """Run DEC-56 univariate screening and return typed DTOs + evaluation metadata."""
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        raw_rows = session.get_univariate_trees(
            max_depth=max_depth, predictors=predictors
        )
        rows = build_univariate_rows(raw_rows)
        st = session.state
        tree = session.active_tree
        stamp = self._stamp_for(tid)
        vstat = session.get_validation_status()
        scheme = str(vstat.get("scheme") or st.validation_scheme or "holdout").strip().lower()
        if rows:
            eval_basis = rows[0].eval_basis
            is_unvalidated = rows[0].is_unvalidated
            validation_warning = rows[0].validation_warning
        else:
            eval_basis = (
                "in_sample"
                if scheme == "none"
                else ("cv_kfold" if scheme == "cv" else "oos")
            )
            is_unvalidated = eval_basis == "in_sample"
            validation_warning = (
                "UNVALIDATED — In-Sample" if is_unvalidated else None
            )
        meta: dict[str, object] = {
            "max_depth": int(max_depth),
            "validation_scheme": scheme,
            "eval_basis": eval_basis,
            "is_unvalidated": bool(is_unvalidated),
            "validation_warning": validation_warning,
            "governance_mode": stamp.governance_mode,
            "parent_fingerprint": stamp.params_fingerprint,
            "has_oos": bool(vstat.get("has_oos", False)),
            "has_cv": bool(vstat.get("has_cv", False)),
            "has_oot": st.state in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED),
            "is_binary": bool(tree is not None and len(tree.class_labels) == 2),
            "target": str(st.target or ""),
            "cv_k": st.cv_k,
        }
        return rows, meta

    def _next_univariate_tree_name(
        self, predictor: str, *, reserved_folded: set[str]
    ) -> str:
        """Build a deterministic unique ``Univ - <predictor>`` name (<= 120 chars)."""
        base = f"Univ - {predictor}"[:120].strip()
        candidate = base
        suffix = 2
        while (
            candidate.casefold() in reserved_folded
            or any(
                existing.strip().casefold() == candidate.casefold()
                for existing in self._tree_names.values()
            )
        ):
            tag = f" ({suffix})"
            candidate = f"{base[: 120 - len(tag)].rstrip()}{tag}"
            suffix += 1
        reserved_folded.add(candidate.casefold())
        return candidate

    def _resolve_project_base_session(self) -> tuple[str | None, Session]:
        """Resolve the project-level base Session without depending on a univariate child tab."""
        active_id = self._active_tree_id
        if active_id is not None and active_id in self._sessions:
            active_sess = self._sessions[active_id]
            if (
                active_sess.model_scope != "UNIVARIATE"
                and active_sess._df is not None
            ):
                return active_id, active_sess

        for tid, sess in self._sessions.items():
            if (
                sess.model_scope != "UNIVARIATE"
                and sess.active_tree is not None
                and sess._df is not None
            ):
                return tid, sess

        for tid, sess in self._sessions.items():
            if sess.model_scope != "UNIVARIATE" and sess._df is not None:
                return tid, sess

        if (
            self._project_study_session is not None
            and self._project_study_session._df is not None
        ):
            return None, self._project_study_session

        for sess in self._sessions.values():
            if sess._df is not None:
                host = Session()
                if self._dataset_path and os.path.isfile(self._dataset_path):
                    host.load_dataset(self._dataset_path)
                else:
                    host._df = sess._df
                    host.reset_to_data_loaded()
                return None, host

        if self._dataset_path and os.path.isfile(self._dataset_path):
            host = Session()
            host.load_dataset(self._dataset_path)
            return None, host

        raise ValueError(
            "[coordinator] no loaded dataset available for project univariate study"
        )

    def _require_project_study_session(self) -> Session:
        """Return the Session holding the cached project univariate study catalog."""
        if (
            self._project_study_session is not None
            and bool(self._project_study_session.univariate_models)
        ):
            return self._project_study_session
        raise ValueError(
            "[coordinator] no project univariate study cached; run run_project_univariate_study() first"
        )

    def has_project_univariate_study(self) -> bool:
        """Return True when a project-level univariate screening study is cached."""
        return (
            self._project_study_session is not None
            and bool(self._project_study_rows)
            and bool(self._project_study_session.univariate_models)
        )

    def get_cached_project_univariate_study(self) -> dict[str, object] | None:
        """Return cached project univariate study payload (rows, meta, config, selected)."""
        if not self.has_project_univariate_study():
            return None
        return {
            "rows": self._project_study_rows,
            "meta": dict(self._project_study_meta),
            "config": dict(self._project_study_config),
            "selected": self._project_study_selected,
        }

    def set_project_univariate_selection(self, predictors: Sequence[str]) -> None:
        """Persist the user's checked predictor selection in the project study cache."""
        if isinstance(predictors, (str, bytes)) or not isinstance(predictors, Sequence):
            self._project_study_selected = ()
            return
        self._project_study_selected = tuple(
            dict.fromkeys(str(p) for p in predictors if str(p).strip())
        )

    def get_project_univariate_stamp(self) -> GovernanceStamp:
        """Return the GovernanceStamp reflecting the active project univariate study."""
        meta = self._project_study_meta
        raw_mode = str(meta.get("governance_mode") or "BANKING").strip().upper()
        fp = str(meta.get("parent_fingerprint") or "")
        if raw_mode == "BANKING":
            return GovernanceStamp.from_summary_fields(
                governance_mode="BANKING",
                params_fingerprint=fp,
                apply_jeffreys=True,
                pd_floor=0.0005,
            )
        if raw_mode == "RESEARCH":
            return GovernanceStamp.from_summary_fields(
                governance_mode="RESEARCH",
                params_fingerprint=fp,
                apply_jeffreys=False,
                pd_floor=None,
            )
        apply_j = meta.get("apply_jeffreys")
        pd_floor = meta.get("pd_floor")
        return GovernanceStamp.from_summary_fields(
            governance_mode="CUSTOM",
            params_fingerprint=fp,
            apply_jeffreys=bool(apply_j) if isinstance(apply_j, bool) else None,
            pd_floor=pd_floor if isinstance(pd_floor, (int, float)) else None,
        )

    def get_project_dataset_columns(self) -> tuple[str, ...]:
        """Return ordered column names from the project dataset (DATA_LOADED or later)."""
        _tid, base_session = self._resolve_project_base_session()
        cols, _types = base_session.describe_dataset()
        return tuple(str(c) for c in cols)

    def get_project_candidate_predictors(
        self, target_col: str | None = None
    ) -> tuple[tuple[str, str], ...]:
        """Return ordered (column, PredictorType name) candidates excluding target/reserved."""
        _tid, base_session = self._resolve_project_base_session()
        cols, types_map = base_session.describe_dataset()
        st = base_session.state
        reserved: set[str] = set()
        if target_col:
            reserved.add(str(target_col))
        same_target = bool(target_col and st.target == target_col)
        if same_target:
            if base_session._w_col:
                reserved.add(str(base_session._w_col))
            if st.population_col:
                reserved.add(str(st.population_col))
        spec_override = (
            {str(p): pt.name for p, pt in st.spec}
            if same_target and st.spec is not None
            else {}
        )
        out: list[tuple[str, str]] = []
        for col in cols:
            col_s = str(col)
            if col_s in reserved:
                continue
            ptype = spec_override.get(col_s, str(types_map.get(col_s, "CONTINUOUS")))
            out.append((col_s, ptype))
        return tuple(out)

    def describe_project_target(
        self,
        target_col: str,
        *,
        governance_mode: str | None = None,
        target_class: object | None = None,
    ) -> dict[str, object]:
        """Return observed classes, counts, percentages, minority recommendation, and labels."""
        _tid, base_session = self._resolve_project_base_session()
        raw_counts = base_session.describe_target(target_col)
        native_items: list[tuple[object, int]] = [
            (base_session._cell_native(k), int(v))
            for k, v in raw_counts.items()
        ]
        total = sum(cnt for _val, cnt in native_items)
        recommended: object | None = None
        if native_items:
            min_cnt = min(cnt for _val, cnt in native_items)
            min_vals = [val for val, cnt in native_items if cnt == min_cnt]
            if len(min_vals) == 1:
                recommended = min_vals[0]
            else:
                all_vals = [val for val, _cnt in native_items]
                if len(all_vals) == 2 and set(all_vals) == {0, 1}:
                    recommended = 1
                else:
                    recommended = min_vals[-1]

        existing_labels: dict[object, str] | None = None
        if base_session.state.target == target_col and base_session.state.class_labels:
            existing_labels = dict(base_session.state.class_labels)
        else:
            for _tid_iter, sess in self._sessions.items():
                if sess.state.target == target_col and sess.state.class_labels:
                    existing_labels = dict(sess.state.class_labels)
                    break

        # DEC-62: Domain-neutral default class labels preserve raw dataset values
        # (str(val)) unless inherited from an existing configured project tree.
        _ = (governance_mode, target_class)
        resolved_labels: dict[object, str] = {}
        has_existing = existing_labels is not None
        if existing_labels is not None:
            for val, _cnt in native_items:
                lbl = existing_labels.get(val)
                resolved_labels[val] = (
                    str(lbl).strip() if lbl is not None and str(lbl).strip() else str(val)
                )
        else:
            for val, _cnt in native_items:
                resolved_labels[val] = str(val)

        classes_info: list[dict[str, object]] = []
        counts_map: dict[object, int] = {}
        max_cnt = max((cnt for _val, cnt in native_items), default=0)
        min_cnt_all = min((cnt for _val, cnt in native_items), default=0)
        for val, cnt in native_items:
            pct = (100.0 * cnt / total) if total > 0 else 0.0
            counts_map[val] = cnt
            classes_info.append(
                {
                    "value": val,
                    "label": resolved_labels[val],
                    "count": cnt,
                    "pct": pct,
                    "is_majority": pct > 50.0,
                    "is_modal": bool(total > 0 and cnt == max_cnt and max_cnt > min_cnt_all),
                }
            )

        return {
            "target_col": str(target_col),
            "total": int(total),
            "classes": tuple(classes_info),
            "recommended_class": recommended,
            "counts": counts_map,
            "class_labels": resolved_labels,
            "has_existing_labels": has_existing,
        }

    def get_default_univariate_study_config(self) -> dict[str, object]:
        """Return default univariate study settings (inheriting multivariate model if present)."""
        base_tid, base_session = self._resolve_project_base_session()
        st = base_session.state
        tree = base_session.active_tree

        if tree is not None and st.target:
            stamp = (
                self._stamp_for(base_tid)
                if base_tid is not None and base_tid in self._sessions
                else build_governance_stamp(
                    base_session,
                    governance_mode="BANKING",
                    params_fingerprint=tree.params_fingerprint,
                    apply_jeffreys=True,
                    pd_floor=0.0005,
                    manual_overrides_count=len(st.manual_overrides),
                )
            )
            params = base_session._last_train_params or {}
            scheme = str(st.validation_scheme or "holdout").strip().lower()
            if scheme not in ("holdout", "cv", "none"):
                scheme = "holdout"
            labels_map = dict(st.class_labels) if st.class_labels else {}
            default_tc = st.target_class
            default_lbl = (
                str(labels_map[default_tc])
                if default_tc is not None and default_tc in labels_map
                else ("" if default_tc is None else str(default_tc))
            )
            raw_mcs = params.get("min_child_size")
            default_mcs = (
                int(raw_mcs)
                if isinstance(raw_mcs, int) and not isinstance(raw_mcs, bool) and raw_mcs >= 1
                else max(5, min(50, int(max(1, st.n_rows) * 0.7) // 10))
            )
            return {
                "target_col": str(st.target),
                "target_class": default_tc,
                "target_label": default_lbl,
                "class_labels": dict(labels_map),
                "method": str(tree.method),
                "max_depth": 3,
                "validation_scheme": scheme,
                "train_frac": 0.7 if st.train_frac is None else float(st.train_frac),
                "cv_k": 5 if st.cv_k is None else int(st.cv_k),
                "seed": 42 if st.seed is None else int(st.seed),
                "min_child_size": default_mcs,
                "governance_mode": stamp.governance_mode,
                "apply_jeffreys": bool(params.get("apply_jeffreys", stamp.apply_jeffreys)),
                "pd_floor": params.get("pd_floor", stamp.pd_floor),
                "has_multivariate_model": True,
            }

        # Clean DATA_LOADED defaults (DEC-64): never auto-select a target column without
        # explicit user intervention; inherit active Workbench governance mode.
        eff_gov = (
            self._active_governance_mode
            if self._active_governance_mode in ("BANKING", "RESEARCH")
            else "BANKING"
        )
        is_bank = eff_gov == "BANKING"
        default_mcs = max(5, min(50, int(max(1, st.n_rows) * 0.7) // 10))
        return {
            "target_col": "",
            "target_class": None,
            "target_label": "",
            "class_labels": {},
            "method": "CHAID_EXHAUSTIVE",
            "max_depth": 3,
            "validation_scheme": "holdout",
            "train_frac": 0.7,
            "cv_k": 5,
            "seed": 42,
            "min_child_size": default_mcs,
            "governance_mode": eff_gov,
            "apply_jeffreys": is_bank,
            "pd_floor": 0.0005 if is_bank else None,
            "has_multivariate_model": False,
        }

    def run_project_univariate_study(
        self,
        *,
        target_col: str | None = None,
        target_class: object | None = None,
        target_label: str | None = None,
        class_labels: Mapping[object, str] | None = None,
        method: str | None = None,
        max_depth: int = 3,
        validation_scheme: str | None = None,
        train_frac: float | None = None,
        cv_k: int | None = None,
        seed: int | None = None,
        governance_mode: str | None = None,
        predictors: Sequence[str] | None = None,
        min_child_size: int | None = None,
        min_child_weight: float | None = None,
        pd_floor: float | None = None,
        apply_jeffreys: bool | None = None,
        progress_callback: Callable[[int, int, str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> tuple[tuple[UnivariateRowDTO, ...], dict[str, object]]:
        """Run autonomous project-level univariate screening via Session.run_univariate_study (DEC-59, DEC-63)."""
        base_tid, base_session = self._resolve_project_base_session()
        defaults = self.get_default_univariate_study_config()

        eff_target = str(target_col or defaults["target_col"])
        eff_method = str(method or defaults["method"]).strip().upper()
        eff_depth = int(max_depth)
        eff_scheme = str(
            validation_scheme or defaults["validation_scheme"]
        ).strip().lower()
        eff_tf = (
            float(train_frac)
            if train_frac is not None
            else float(defaults["train_frac"])  # type: ignore[arg-type]
        )
        eff_cv_k = (
            int(cv_k)
            if cv_k is not None
            else int(defaults["cv_k"])  # type: ignore[arg-type]
        )
        eff_seed = (
            int(seed)
            if seed is not None
            else int(defaults["seed"])  # type: ignore[arg-type]
        )
        eff_gov = str(
            governance_mode or defaults["governance_mode"]
        ).strip().upper()

        req_gov_arg: str | None
        req_apply_j: bool | None = apply_jeffreys
        req_floor: float | None = pd_floor
        if eff_gov == "BANKING":
            req_gov_arg = "banking"
        elif eff_gov == "RESEARCH":
            req_gov_arg = "research"
        else:
            req_gov_arg = "custom"
            if req_apply_j is None:
                req_apply_j = bool(defaults.get("apply_jeffreys", True))
            if req_floor is None:
                raw_fl = defaults.get("pd_floor")
                req_floor = float(raw_fl) if isinstance(raw_fl, (int, float)) else None

        raw_rows = base_session.run_univariate_study(
            target_col=eff_target,
            target_class=target_class,
            target_label=target_label,
            class_labels=class_labels,
            predictors=predictors,
            method=eff_method,
            max_depth=eff_depth,
            min_child_size=min_child_size,
            min_child_weight=min_child_weight,
            validation_scheme=eff_scheme,
            train_frac=eff_tf,
            cv_k=eff_cv_k,
            seed=eff_seed,
            governance_mode=req_gov_arg,
            pd_floor=req_floor,
            apply_jeffreys=req_apply_j,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
        )
        rows = build_univariate_rows(raw_rows)

        study_src = base_session._univariate_study_session or base_session
        study_st = study_src.state
        uni_meta = base_session._univariate_meta or {}
        if rows:
            eval_basis = rows[0].eval_basis
            is_unvalidated = rows[0].is_unvalidated
            validation_warning = rows[0].validation_warning
            resolved_gov_mode = rows[0].governance_mode
        else:
            eval_basis = (
                "in_sample"
                if eff_scheme == "none"
                else ("cv_kfold" if eff_scheme == "cv" else "oos")
            )
            is_unvalidated = eval_basis == "in_sample"
            validation_warning = (
                "UNVALIDATED — In-Sample" if is_unvalidated else None
            )
            resolved_gov_mode = eff_gov

        train_params = dict(
            uni_meta.get("train_params") or study_src._last_train_params or {}
        )
        resolved_tc = study_st.target_class
        study_labels = dict(study_st.class_labels) if study_st.class_labels else {}
        resolved_tlabel = (
            str(study_labels[resolved_tc])
            if resolved_tc is not None and resolved_tc in study_labels
            else ("" if resolved_tc is None else str(resolved_tc))
        )
        meta: dict[str, object] = {
            "target": eff_target,
            "target_class": resolved_tc,
            "target_label": resolved_tlabel,
            "class_labels": dict(study_labels),
            "method": eff_method,
            "max_depth": eff_depth,
            "validation_scheme": eff_scheme,
            "eval_basis": eval_basis,
            "is_unvalidated": bool(is_unvalidated),
            "validation_warning": validation_warning,
            "governance_mode": resolved_gov_mode,
            "apply_jeffreys": bool(train_params.get("apply_jeffreys", resolved_gov_mode == "BANKING")),
            "pd_floor": train_params.get("pd_floor", 0.0005 if resolved_gov_mode == "BANKING" else None),
            "parent_fingerprint": str(
                uni_meta.get(
                    "parent_fingerprint",
                    base_session.active_tree.params_fingerprint
                    if base_session.active_tree is not None
                    else "autonomous_study",
                )
            ),
            "has_oos": eff_scheme == "holdout" and bool(study_st.test_idx),
            "has_cv": eff_scheme == "cv" and bool(study_st.cv_folds),
            "has_oot": study_st.state in (FlowState.OOT_LOADED, FlowState.OOT_EVALUATED),
            "is_binary": len(study_st.target_classes) == 2,
            "cv_k": study_st.cv_k,
            "train_frac": eff_tf,
            "seed": eff_seed,
            "min_child_size": train_params.get("min_child_size", min_child_size),
            "base_tree_id": base_tid,
        }
        config: dict[str, object] = {
            "target_col": eff_target,
            "target_class": resolved_tc,
            "target_label": resolved_tlabel,
            "class_labels": dict(study_labels),
            "predictors": tuple(str(p) for p in predictors) if predictors is not None else None,
            "method": eff_method,
            "max_depth": eff_depth,
            "validation_scheme": eff_scheme,
            "train_frac": eff_tf,
            "cv_k": eff_cv_k,
            "seed": eff_seed,
            "min_child_size": train_params.get("min_child_size", min_child_size),
            "governance_mode": resolved_gov_mode,
        }

        valid_preds = {r.predictor for r in rows if r.status != "error"}
        self._project_study_session = base_session
        self._project_study_rows = rows
        self._project_study_meta = dict(meta)
        self._project_study_config = config
        self._project_study_selected = tuple(
            p for p in self._project_study_selected if p in valid_preds
        )
        return rows, meta

    def get_project_univariate_bins(
        self,
        predictors: Sequence[str] | None = None,
        *,
        logit_eps: float | None = None,
    ) -> tuple[UnivariateBinRowDTO, ...]:
        """Return typed terminal-leaf bin rows from the cached project univariate study."""
        study_host = self._require_project_study_session()
        raw_bins = study_host.get_univariate_bins_table(
            predictors=predictors, logit_eps=logit_eps
        )
        return build_univariate_bin_rows(raw_bins)

    def export_project_univariate_bins_csv(
        self,
        output_path: str,
        predictors: Sequence[str] | None = None,
        *,
        logit_eps: float | None = None,
        overwrite: bool = False,
    ) -> dict[str, object]:
        """Export consolidated bins CSV from the cached project univariate study."""
        study_host = self._require_project_study_session()
        return dict(
            study_host.export_univariate_bins_csv(
                output_path,
                predictors=predictors,
                logit_eps=logit_eps,
                overwrite=overwrite,
            )
        )

    def get_project_univariate_rules_bundle(
        self,
        predictors: Sequence[str] | None = None,
        *,
        fmt: str = "sql",
        unseen_policy: str = "majority",
        table_name: str = "dataset",
        use_labels: bool = True,
        governance_context: Mapping[str, object] | None = None,
    ) -> str:
        """Return unified multi-predictor rules bundle from the cached project study."""
        study_host = self._require_project_study_session()
        return study_host.get_univariate_rules_bundle(
            predictors=predictors,
            fmt=fmt,
            unseen_policy=unseen_policy,
            table_name=table_name,
            use_labels=use_labels,
            governance_context=governance_context,
        )

    def _find_existing_univariate_tree(
        self, predictor: str, params_fingerprint: str
    ) -> str | None:
        """Return an existing tree_id for an identical promoted UNIVARIATE tree."""
        for tid in self._sessions:
            stamp = self._stamp_for(tid)
            if (
                stamp.model_scope == "UNIVARIATE"
                and stamp.univariate_predictor == predictor
                and stamp.params_fingerprint == params_fingerprint
            ):
                return tid
        return None

    def _register_promoted_univariate_children(
        self,
        src_session: Session,
        predictors: Sequence[str],
        *,
        src_cfg: Mapping[str, object] | None = None,
        max_depth: int | None = None,
    ) -> tuple[str, ...]:
        """Validate-then-commit registration of UNIVARIATE child tabs (DEC-57, DEC-60)."""
        if isinstance(predictors, (str, bytes)) or not isinstance(predictors, Sequence):
            raise ValueError(
                "[coordinator] predictors must be a non-empty sequence of predictor names"
            )
        ordered_preds: list[str] = []
        seen: set[str] = set()
        for raw in predictors:
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(
                    f"[coordinator] invalid predictor name: {raw!r}"
                )
            if raw not in seen:
                seen.add(raw)
                ordered_preds.append(raw)
        if not ordered_preds:
            raise ValueError(
                "[coordinator] promote_univariate_trees requires at least one predictor"
            )

        base_cfg = dict(src_cfg) if isinstance(src_cfg, Mapping) else {}
        reserved_folded: set[str] = set()
        staged: list[tuple[str, str, str, Session | None]] = []
        for pred in ordered_preds:
            child = src_session.create_univariate_child_session(
                pred, max_depth=max_depth
            )
            child_fp = (
                ""
                if child.active_tree is None
                else str(child.active_tree.params_fingerprint or "")
            )
            existing_tid = self._find_existing_univariate_tree(pred, child_fp)
            if existing_tid is not None:
                staged.append(("reuse", pred, existing_tid, None))
                continue
            name = self._next_univariate_tree_name(
                pred, reserved_folded=reserved_folded
            )
            self._validate_tree_name(name)
            staged.append(("create", pred, name, child))

        result_ids: list[str] = []
        for action, pred, name_or_tid, child in staged:
            if action == "reuse":
                result_ids.append(name_or_tid)
                continue
            if child is None:
                continue
            name = name_or_tid
            new_tid = f"tree-{self._next_seq}"
            self._next_seq += 1
            child_st = child.state
            child_params = child._last_train_params or {}
            child_spec = {c: p.name for c, p in (child_st.spec or ())}
            child_intervals = (
                {pred: list(child._custom_intervals[pred])}
                if child._custom_intervals and pred in child._custom_intervals
                else None
            )
            child_cfg: dict[str, object] = dict(base_cfg)
            child_cfg.update(
                {
                    "engine": (
                        str(child.active_tree.method)
                        if child.active_tree is not None
                        else str(base_cfg.get("engine", "CRT"))
                    ),
                    "target": child_st.target,
                    "spec": child_spec,
                    "predictors": [pred],
                    "target_class": child_st.target_class,
                    "class_labels": dict(child_st.class_labels),
                    "intervals": child_intervals,
                    "scheme": str(child_st.validation_scheme or "holdout"),
                    "train_frac": (
                        1.0
                        if child_st.train_frac is None
                        else float(child_st.train_frac)
                    ),
                    "k": 5 if child_st.cv_k is None else int(child_st.cv_k),
                    "seed": 42 if child_st.seed is None else int(child_st.seed),
                    "max_depth": int(
                        child_params.get("max_depth", max_depth or 3)
                    ),
                    "min_child_size": int(
                        child_params.get(
                            "min_child_size", base_cfg.get("min_child_size", 50)
                        )
                    ),
                    "min_child_weight": child_params.get(
                        "min_child_weight", base_cfg.get("min_child_weight")
                    ),
                    "apply_jeffreys": bool(
                        child_params.get("apply_jeffreys", True)
                    ),
                    "pd_floor": child_params.get("pd_floor", 0.0005),
                }
            )
            scheme = str(child_st.validation_scheme or "holdout")
            stale_eval = (
                False
                if scheme == "none"
                else (
                    child._cv_report is None
                    if scheme == "cv"
                    else child_st.oos_metrics is None
                )
            )
            self._sessions[new_tid] = child
            self._locks[new_tid] = threading.RLock()
            self._tree_names[new_tid] = name
            self._tree_dirty[new_tid] = True
            self._tree_stale_eval[new_tid] = stale_eval
            self._tree_configs[new_tid] = child_cfg
            result_ids.append(new_tid)

        self._active_tree_id = result_ids[-1]
        self.active_tree_changed.emit(self._active_tree_id)
        self._emit_session_context(self._active_tree_id)
        return tuple(result_ids)

    def promote_project_univariate_trees(
        self,
        predictors: Sequence[str],
        *,
        max_depth: int | None = None,
    ) -> tuple[str, ...]:
        """Promote predictors from the project univariate study into real Univ tabs (DEC-59/60)."""
        study_host = self._require_project_study_session()
        base_tid = self._project_study_meta.get("base_tree_id")
        base_cfg = (
            self._tree_configs.get(str(base_tid), {})
            if base_tid is not None and str(base_tid) in self._tree_configs
            else {}
        )
        return self._register_promoted_univariate_children(
            study_host,
            predictors,
            src_cfg=base_cfg,
            max_depth=max_depth,
        )

    def export_project_univariate_features(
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
    ) -> dict[str, object]:
        """Delegate DEC-58 feature export to the cached project univariate study."""
        study_host = self._require_project_study_session()
        return dict(
            study_host.export_univariate_features(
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
        )

    def export_project_univariate_sql(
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
        """Delegate DEC-58 unified ANSI SQL export to the cached project univariate study."""
        study_host = self._require_project_study_session()
        return study_host.export_univariate_sql(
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

    def promote_univariate_trees(
        self,
        predictors: Sequence[str],
        *,
        tree_id: str | None = None,
        max_depth: int | None = None,
    ) -> tuple[str, ...]:
        """Materialize selected univariate trees as real project trees (DEC-57)."""
        src_tid = self._resolve_tree_id(tree_id)
        src_session = self._sessions[src_tid]
        src_cfg = self._tree_configs.get(src_tid, {})
        return self._register_promoted_univariate_children(
            src_session,
            predictors,
            src_cfg=src_cfg,
            max_depth=max_depth,
        )

    def export_univariate_features(
        self,
        output_path: str,
        *,
        tree_id: str | None = None,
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
    ) -> dict[str, object]:
        """Delegate DEC-58 univariate feature export to the active Session."""
        session = self._sessions[self._resolve_tree_id(tree_id)]
        return dict(
            session.export_univariate_features(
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
        )

    def export_univariate_sql(
        self,
        *,
        tree_id: str | None = None,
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
        """Delegate DEC-58 unified ANSI SQL discretization export to the active Session."""
        session = self._sessions[self._resolve_tree_id(tree_id)]
        return session.export_univariate_sql(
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
        active_tree = session.active_tree
        tree_labels = (
            getattr(active_tree, "class_labels", None)
            if active_tree is not None
            else None
        )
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
            class_labels=tree_labels,
        )
        self.gains_risks_ready.emit(dto)
        return dto

    def get_summary(self, tree_id: str | None = None) -> SummaryDTO:
        tid = self._resolve_tree_id(tree_id)
        session = self._sessions[tid]
        raw = session.get_summary()
        if raw is None:
            raise ValueError("[coordinator] get_summary requires a trained model")
        enriched = dict(raw)
        model_sec = dict(raw.get("model") or {})
        last_eng = getattr(session, "_last_train_engine", None)
        last_params = session._last_train_params or {}
        raw_ep = last_params.get("engine_params")
        ep_map = raw_ep if isinstance(raw_ep, Mapping) else {}
        method_upper = str(model_sec.get("method") or "").strip().upper()
        if method_upper == "CRT":
            crit = getattr(last_eng, "criterion", None) if last_eng is not None else None
            if crit is None:
                crit = ep_map.get("criterion")
            if crit is not None:
                model_sec["criterion"] = str(crit)
        elif method_upper in ("CHAID", "CHAID_EXHAUSTIVE"):
            chi2_m = getattr(last_eng, "chi2_method", None) if last_eng is not None else None
            if chi2_m is None:
                chi2_m = ep_map.get("chi2_method")
            if chi2_m is not None:
                model_sec["chi2_method"] = str(chi2_m)
            if method_upper == "CHAID":
                asm = getattr(last_eng, "allow_split_merged", None) if last_eng is not None else None
                if asm is None:
                    asm = ep_map.get("allow_split_merged")
                if asm is True:
                    model_sec["allow_split_merged"] = True
        enriched["model"] = model_sec
        dto = build_summary_dto(
            tree_id=tid, tree_name=self._tree_names[tid],
            raw=enriched, stamp=self._stamp_for(tid),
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

    def export_model_json(self, tree_id: str | None = None) -> str:
        """Export the active trained model structure and governance metadata as JSON."""
        tid = self._resolve_tree_id(tree_id)
        payload = self._sessions[tid].export_model_json()
        if payload is None:
            raise ValueError("[coordinator] no trained model available to export")
        return payload

    def export_model_xml(self, tree_id: str | None = None) -> str:
        """Export the active trained model structure and governance metadata as XML."""
        tid = self._resolve_tree_id(tree_id)
        payload = self._sessions[tid].export_model_xml()
        if payload is None:
            raise ValueError("[coordinator] no trained model available to export")
        return payload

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
        """Compute IFRS 9 ECL summary (enforces BANKING and binary guards before backend)."""
        tid = self._resolve_tree_id(tree_id)
        stamp = self._stamp_for(tid)
        if stamp.governance_mode != "BANKING":
            raise ValueError(
                "[coordinator] ECL_REQUIRES_BANKING: IFRS 9 ECL is restricted "
                f"to BANKING mode (current mode: {stamp.governance_mode})"
            )
        tree = self._sessions[tid].active_tree
        if tree is not None and len(tree.class_labels) != 2:
            raise ValueError(
                "[coordinator] ECL_REQUIRES_BINARY: IFRS 9 ECL is restricted "
                f"to binary (K=2) models (current K={len(tree.class_labels)})"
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
