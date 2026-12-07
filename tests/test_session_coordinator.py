"""Headless offscreen tests for frontend_v3/session_coordinator.py (Layer L4)."""

from __future__ import annotations

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from frontend_v3.app import create_app  # noqa: E402
from frontend_v3.session_coordinator import SessionCoordinator  # noqa: E402
from frontend_v3.view_models import (  # noqa: E402
    DataPageDTO,
    ECLSummaryDTO,
    InterventionResultDTO,
    ProjectManifestDTO,
    RulesViewDTO,
    SummaryDTO,
    TaskProgressDTO,
    TreeViewSnapshot,
)


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = create_app([])
    return app


def _make_dataset_csv(tmp_path: Path, name: str = "credit.csv", n: int = 200) -> Path:
    rng = np.random.default_rng(99)
    age = rng.integers(20, 65, size=n)
    income = rng.normal(48_000, 10_000, size=n).round(2)
    seg = rng.choice(["A", "B", "C"], size=n)
    prob = np.where((age >= 42) | (seg == "C"), 0.72, 0.18)
    y = (rng.random(n) < prob).astype(int)
    path = tmp_path / name
    pd.DataFrame(
        {"age": age, "income": income, "seg": seg, "target": y}
    ).to_csv(path, index=False)
    return path


def _make_ecl_csv(tmp_path: Path) -> Path:
    path = tmp_path / "ecl_portfolio.csv"
    pd.DataFrame(
        {
            "exposure_id": [f"E{i:03d}" for i in range(24)],
            "ead": [1000.0 + 40.0 * i for i in range(24)],
            "lgd": [0.45] * 24,
            "days_past_due": [[0, 45, 95, 10][i % 4] for i in range(24)],
            "pd_initial": [0.02] * 24,
            "pd_current": [0.02 + 0.01 * (i % 4) for i in range(24)],
            "pd_lifetime": [0.10 + 0.04 * (i % 4) for i in range(24)],
        }
    ).to_csv(path, index=False)
    return path


def _wizard_cfg(*, banking: bool = True, engine: str = "CRT") -> dict[str, object]:
    return {
        "target": "target",
        "predictors": ["age", "income", "seg"],
        "target_class": 1,
        "class_labels": {0: "Non-event", 1: "Event"},
        "train_frac": 0.7,
        "seed": 42,
        "scheme": "holdout",
        "engine": engine,
        "target_type": "binary",
        "max_depth": 3,
        "min_child_size": 10,
        "apply_jeffreys": banking,
        "pd_floor": 0.0005 if banking else None,
    }


def test_coordinator_multitree_lifecycle_rem03_and_isolation(
    tmp_path: Path,
) -> None:
    _get_app()
    csv_path = _make_dataset_csv(tmp_path)
    coord = SessionCoordinator()

    t_bank = coord.open_dataset(str(csv_path), tree_name="Banking Champion")
    t_res = coord.create_tree_session("Research Explorer")

    # REM-03: empty, whitespace-only, and duplicate names rejected.
    with pytest.raises(ValueError, match="REM-03"):
        coord.rename_tree(t_res, "   ")
    with pytest.raises(ValueError, match="REM-03"):
        coord.rename_tree(t_res, "banking champion")

    assert coord.rename_tree(t_res, "Research Sandbox") == "Research Sandbox"

    # Train BANKING and RESEARCH trees independently in parallel registry.
    snap_b = coord.run_wizard_pipeline(t_bank, _wizard_cfg(banking=True))
    snap_r = coord.run_wizard_pipeline(
        t_res, _wizard_cfg(banking=False, engine="CHAID")
    )
    assert isinstance(snap_b, TreeViewSnapshot)
    assert isinstance(snap_r, TreeViewSnapshot)
    assert snap_b.stamp.governance_mode == "BANKING"
    assert snap_r.stamp.governance_mode == "RESEARCH"
    assert snap_b.stamp.params_fingerprint != snap_r.stamp.params_fingerprint

    # Duplicate, select, summarize, and delete work cleanly.
    t_dup = coord.duplicate_tree(t_bank, "Banking Copy")
    summaries = coord.list_tree_summaries()
    assert len(summaries) == 3
    assert {s.name for s in summaries} == {
        "Banking Champion",
        "Research Sandbox",
        "Banking Copy",
    }
    coord.select_active_tree(t_res)
    assert coord.active_tree_id == t_res
    coord.delete_tree(t_dup)
    assert len(coord.list_tree_summaries()) == 2


def test_coordinator_e2e_views_ext01_ext04_and_interventions(
    tmp_path: Path,
) -> None:
    _get_app()
    csv_path = _make_dataset_csv(tmp_path)
    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path), tree_name="Main Tree")

    snap_train = coord.run_wizard_pipeline(tid, _wizard_cfg(banking=True))
    assert isinstance(snap_train, TreeViewSnapshot)
    assert snap_train.active_sample == "Training"
    assert snap_train.sample_locked is False

    # Testing projection via EXT-01 populates sample_n and sample_event_rate.
    snap_test = coord.get_tree_snapshot(tid, sample="Testing")
    assert snap_test.active_sample == "Testing"
    assert snap_test.sample_locked is True
    assert snap_test.sample_projection_available is True
    root_test = snap_test.nodes[snap_test.root_id]
    assert root_test.sample_n is not None and root_test.sample_n > 0
    assert root_test.sample_event_rate is not None

    # Paginated data page via EXT-04.
    page1 = coord.get_data_page(tid, sample="Training", offset=0, limit=15)
    page2 = coord.get_data_page(tid, sample="Training", offset=15, limit=15)
    assert isinstance(page1, DataPageDTO)
    assert len(page1.rows) == 15
    assert len(page2.rows) == 15
    assert page1.rows != page2.rows

    summary = coord.get_summary(tid)
    assert isinstance(summary, SummaryDTO)
    assert summary.stamp.governance_mode == "BANKING"
    assert summary.prudential_disclaimer is None

    rules = coord.get_rules(tid, fmt="sql")
    assert isinstance(rules, RulesViewDTO)
    assert "SELECT" in rules.raw_code
    assert rules.audit_block_locked is True

    # BANKING intervention enforces DEC-31 justification >= 10 chars.
    with pytest.raises(ValueError, match="at least 10"):
        coord.intervene_prune_branch(0, "MRM_POLICY", "too short", tree_id=tid)

    res = coord.intervene_prune_branch(
        0, "MRM_POLICY", "Approved by risk committee for stability", tree_id=tid
    )
    assert isinstance(res, InterventionResultDTO)
    assert res.override_row.category == "MRM_POLICY"
    assert "Approved by risk committee" in res.override_row.justification
    assert len(coord.get_override_rows(tid)) == 1


def test_coordinator_ecl_guard_cc_homogeneity_and_tgproj_roundtrip(
    tmp_path: Path,
) -> None:
    _get_app()
    csv_path = _make_dataset_csv(tmp_path)
    ecl_csv = _make_ecl_csv(tmp_path)
    coord = SessionCoordinator()

    t_bank = coord.open_dataset(str(csv_path), tree_name="Banking Tree")
    coord.run_wizard_pipeline(t_bank, _wizard_cfg(banking=True))

    t_res = coord.create_tree_session("Research Tree")
    coord.run_wizard_pipeline(t_res, _wizard_cfg(banking=False))

    # ECL allowed in BANKING and blocked in RESEARCH.
    ecl_dto = coord.calculate_ecl(str(ecl_csv), tree_id=t_bank)
    assert isinstance(ecl_dto, ECLSummaryDTO)
    assert ecl_dto.total_ecl > 0
    assert ecl_dto.stamp.governance_mode == "BANKING"

    with pytest.raises(ValueError, match="ECL_REQUIRES_BANKING"):
        coord.calculate_ecl(str(ecl_csv), tree_id=t_res)

    # Champion-Challenger detects mixed governance mode via EXT-09.
    cc_dto = coord.compare_champion_challenger(
        str(csv_path),
        tree_id=t_bank,
        challenger_engine="CHAID",
        challenger_params={"apply_jeffreys": False, "pd_floor": None},
    )
    assert cc_dto.champion_mode == "BANKING"
    assert cc_dto.challenger_mode == "RESEARCH"
    assert cc_dto.mixed_governance_warning is True

    # .tgproj round-trip persistence via EXT-11.
    proj_path = tmp_path / "workspace.tgproj"
    saved_manifest = coord.save_project(proj_path)
    assert isinstance(saved_manifest, ProjectManifestDTO)
    assert proj_path.exists()

    coord2 = SessionCoordinator()
    loaded_manifest = coord2.open_project(proj_path)
    assert loaded_manifest.schema_version == "1.0"
    assert len(loaded_manifest.trees) == 2
    assert {s.name for s in coord2.list_tree_summaries()} == {
        "Banking Tree",
        "Research Tree",
    }


def test_coordinator_task_worker_runs_and_cleans_up_qthread(
    tmp_path: Path,
) -> None:
    app = _get_app()
    csv_path = _make_dataset_csv(tmp_path)
    coord = SessionCoordinator()
    tid = coord.open_dataset(str(csv_path), tree_name="Async Tree")

    started_events: list[TaskProgressDTO] = []
    progress_events: list[TaskProgressDTO] = []
    finished_events: list[tuple[str, object]] = []
    errors: list[tuple[str, str, str]] = []

    coord.task_started.connect(started_events.append)
    coord.task_progress.connect(progress_events.append)
    coord.task_finished.connect(
        lambda task_id, res: finished_events.append((task_id, res))
    )
    coord.error_occurred.connect(
        lambda task_id, code, msg: errors.append((task_id, code, msg))
    )

    task_id = coord.run_wizard_pipeline(
        tid, _wizard_cfg(banking=True), async_run=True
    )
    assert isinstance(task_id, str)
    assert coord.wait_for_tasks(timeout_ms=5000) is True
    app.processEvents()

    assert errors == []
    assert len(started_events) == 1
    assert len(progress_events) == 1
    assert len(finished_events) == 1
    assert finished_events[0][0] == task_id
    assert isinstance(finished_events[0][1], TreeViewSnapshot)
    assert coord.active_task_count == 0
    coord.deleteLater()
    app.processEvents()
