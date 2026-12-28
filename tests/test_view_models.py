"""Unit and AST architecture tests for treegov/gui/view_models.py (Layer L1)."""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from treegov.gui import view_models as vm

_ALL_DTO_CLASSES = (
    # 12 Core DTOs
    vm.GovernanceStamp,
    vm.ActionContext,
    vm.ProjectTreeSummaryDTO,
    vm.NodeViewDTO,
    vm.TreeViewSnapshot,
    vm.DataPageDTO,
    vm.GainsRisksSnapshotDTO,
    vm.SummaryDTO,
    vm.RulesViewDTO,
    vm.OverrideRowDTO,
    vm.TaskProgressDTO,
    vm.DialogBannerDTO,
    # 6 Specialized / Project DTOs
    vm.ECLSummaryDTO,
    vm.BatchScoreSummaryDTO,
    vm.ChampionChallengerDTO,
    vm.OOTReportDTO,
    vm.InterventionResultDTO,
    vm.ProjectManifestDTO,
)


def test_view_models_clean_room_ast_zero_qt_backend_scientific_imports() -> None:
    """Layer L1 must have zero Qt, treegov.core, numpy, pandas, or scipy imports."""
    vm_path = Path(vm.__file__).resolve()
    tree = ast.parse(vm_path.read_text(encoding="utf-8"), filename=str(vm_path))
    forbidden_roots = {
        "PySide6",
        "PyQt5",
        "PyQt6",
        "treegov.core",
        "numpy",
        "pandas",
        "scipy",
        "sklearn",
        "statsmodels",
        "xgboost",
        "lightgbm",
        "catboost",
        "torch",
    }
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in forbidden_roots or alias.name == "treegov.core" or alias.name.startswith("treegov.core."):
                    offenders.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            if root in forbidden_roots or node.module == "treegov.core" or node.module.startswith("treegov.core."):
                offenders.append(node.module)
    assert offenders == []


def test_all_18_dtos_are_frozen_and_slotted() -> None:
    assert len(_ALL_DTO_CLASSES) == 18
    for cls in _ALL_DTO_CLASSES:
        assert dataclasses.is_dataclass(cls)
        assert cls.__dataclass_params__.frozen is True
        assert hasattr(cls, "__slots__")

    stamp = vm.GovernanceStamp.from_summary_fields(
        apply_jeffreys=True, pd_floor=0.0005, params_fingerprint="abc123"
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        stamp.governance_mode = "RESEARCH"  # type: ignore[misc]
    assert not hasattr(stamp, "__dict__")


def test_governance_stamp_tristate_derivation_and_validation() -> None:
    banking = vm.GovernanceStamp.from_summary_fields(
        params_fingerprint="fp_b",
        apply_jeffreys=True,
        pd_floor=0.0005,
        manual_overrides_count=2,
        utc_timestamp="2026-11-29T19:00:00Z",
    )
    assert banking.governance_mode == "BANKING"
    assert banking.relaxed_invariants == ()
    assert "BANKING" in banking.canonical_label

    research = vm.GovernanceStamp.from_summary_fields(
        params_fingerprint="fp_r",
        apply_jeffreys=False,
        pd_floor=None,
        utc_timestamp="2026-11-29T19:00:00Z",
    )
    assert research.governance_mode == "RESEARCH"
    assert research.relaxed_invariants == (
        "jeffreys_disabled",
        "pd_floor_disabled",
    )
    assert "RESEARCH" in research.canonical_label

    custom_floor = vm.GovernanceStamp.from_summary_fields(
        params_fingerprint="fp_c1",
        apply_jeffreys=True,
        pd_floor=0.0003,
        utc_timestamp="2026-11-29T19:00:00Z",
    )
    assert custom_floor.governance_mode == "CUSTOM"
    assert custom_floor.relaxed_invariants == ("pd_floor_below_basel_min:0.0003",)
    assert "CUSTOM" in custom_floor.canonical_label

    custom_no_jeff = vm.GovernanceStamp.from_summary_fields(
        params_fingerprint="fp_c2",
        apply_jeffreys=False,
        pd_floor=0.001,
        utc_timestamp="2026-11-29T19:00:00Z",
    )
    assert custom_no_jeff.governance_mode == "CUSTOM"
    assert custom_no_jeff.relaxed_invariants == ("jeffreys_disabled",)

    # Conflicting explicit mode fails fast.
    with pytest.raises(ValueError, match="conflicts"):
        vm.GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            apply_jeffreys=False,
            pd_floor=None,
        )
    with pytest.raises(ValueError, match="invalid governance_mode"):
        vm.GovernanceStamp.from_summary_fields(governance_mode="UNKNOWN")
    with pytest.raises(ValueError, match="pd_floor"):
        vm.GovernanceStamp.from_summary_fields(
            apply_jeffreys=True, pd_floor=float("nan")
        )
