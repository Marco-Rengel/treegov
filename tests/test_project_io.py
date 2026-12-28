"""Unit tests for reproducible .tgproj project persistence (EXT-11 / DEC-43)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from treegov.core.project_io import (
    PROJECT_SCHEMA_VERSION,
    load_project,
    save_project,
    validate_project_manifest,
)


def _sample_manifest() -> dict[str, object]:
    return {
        "schema_version": PROJECT_SCHEMA_VERSION,
        "dataset_ref": "data/portfolio.csv",
        "dataset_sha256": "a" * 64,
        "utc_timestamp": "2026-11-29T19:00:00Z",
        "trees": {
            "tree-1": {
                "name": "Champion CRT",
                "engine": "CRT",
                "train_params": {
                    "max_depth": 4,
                    "min_child_size": 50,
                    "min_child_weight": None,
                },
                "split_config": {"predictor": "age", "threshold": 42.5},
                "seed": 42,
                "governance_mode": "BANKING",
                "apply_jeffreys": True,
                "pd_floor": 0.0005,
                "params_fingerprint": "0123456789abcdef",
                "manual_overrides": [
                    [
                        "2026-11-29T18:55:00Z",
                        0,
                        "prune_branch",
                        "{'reason': 'Policy review'}",
                        "0123456789abcdef",
                        "0123456789abcdef-i1",
                    ]
                ],
            },
            "tree-2": {
                "name": "Exploratory CHAID",
                "engine": "CHAID",
                "train_params": {"max_depth": 3, "min_child_size": 25},
                "seed": 42,
                "governance_mode": "RESEARCH",
                "apply_jeffreys": False,
                "pd_floor": None,
                "params_fingerprint": "fedcba9876543210",
                "manual_overrides": [],
            },
        },
    }


def test_project_io_roundtrip_utf8_no_bom_and_lf(tmp_path: Path) -> None:
    manifest = _sample_manifest()
    target = tmp_path / "credit_model.tgproj"

    saved_path = save_project(manifest, target)
    assert saved_path == target
    assert target.exists()

    raw = target.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    assert json.loads(text)["schema_version"] == PROJECT_SCHEMA_VERSION
    assert PROJECT_SCHEMA_VERSION == "2.0"

    loaded = load_project(target)
    assert loaded == manifest


def test_project_io_rejects_nan_and_infinity(tmp_path: Path) -> None:
    target = tmp_path / "bad_float.tgproj"
    for bad_val in (float("nan"), float("inf"), float("-inf")):
        manifest = _sample_manifest()
        manifest["trees"]["tree-1"]["train_params"]["min_child_weight"] = bad_val  # type: ignore[index]
        with pytest.raises(ValueError, match="non-finite"):
            save_project(manifest, target)
        assert not target.exists()

    # Corrupt JSON on disk containing NaN/Infinity must also be rejected on load.
    raw_bad = tmp_path / "corrupt.tgproj"
    raw_bad.write_text(
        '{"schema_version": "1.0", "dataset_ref": "a.csv", '
        '"utc_timestamp": "2026-11-29T19:00:00Z", "trees": {"t1": '
        '{"name": "T1", "engine": "CRT", "train_params": {"x": NaN}, '
        '"seed": 1, "governance_mode": "RESEARCH", "apply_jeffreys": false, '
        '"pd_floor": null, "params_fingerprint": "abcd", "manual_overrides": []}}}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="non-standard JSON constant"):
        load_project(raw_bad)


def test_project_io_enforces_rem03_names_and_governance_consistency(
    tmp_path: Path,
) -> None:
    # Empty or whitespace-only tree name rejected (REM-03).
    m_empty = _sample_manifest()
    m_empty["trees"]["tree-1"]["name"] = "   "  # type: ignore[index]
    with pytest.raises(ValueError, match="REM-03"):
        validate_project_manifest(m_empty)

    # Case-insensitive duplicate tree name rejected (REM-03).
    m_dup = _sample_manifest()
    m_dup["trees"]["tree-2"]["name"] = "champion crt"  # type: ignore[index]
    with pytest.raises(ValueError, match="duplicate tree name"):
        validate_project_manifest(m_dup)

    # Governance mismatch (BANKING with pd_floor < 0.0005) rejected fail-closed.
    m_bad_gov = _sample_manifest()
    m_bad_gov["trees"]["tree-1"]["pd_floor"] = 0.0001  # type: ignore[index]
    with pytest.raises(ValueError, match="inconsistent"):
        validate_project_manifest(m_bad_gov)

    # UTF-8 BOM on disk rejected (REM-04).
    bom_path = tmp_path / "bom.tgproj"
    bom_path.write_bytes(b"\xef\xbb\xbf{}")
    with pytest.raises(ValueError, match="BOM"):
        load_project(bom_path)

    # Non-.tgproj suffix rejected.
    with pytest.raises(ValueError, match=r"\.tgproj"):
        save_project(_sample_manifest(), tmp_path / "wrong.json")


def test_project_io_atomic_write_preserves_existing_file_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "atomic.tgproj"
    original = _sample_manifest()
    save_project(original, target)
    before_bytes = target.read_bytes()

    updated = _sample_manifest()
    updated["dataset_ref"] = "data/updated.csv"

    def _boom(src: str | os.PathLike, dst: str | os.PathLike) -> None:
        raise OSError("simulated atomic replace failure")

    monkeypatch.setattr("treegov.core.project_io.os.replace", _boom)
    with pytest.raises(OSError, match="simulated atomic replace failure"):
        save_project(updated, target)

    # Existing file untouched and temporary file cleaned up.
    assert target.read_bytes() == before_bytes
    leftovers = [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
    assert leftovers == []


def test_project_io_v1_backward_compatible_load(tmp_path: Path) -> None:
    v1_manifest = _sample_manifest()
    v1_manifest["schema_version"] = "1.0"
    target = tmp_path / "legacy_v1.tgproj"
    save_project(v1_manifest, target)
    loaded = load_project(target)
    assert loaded["schema_version"] == "1.0"
    assert loaded == v1_manifest
