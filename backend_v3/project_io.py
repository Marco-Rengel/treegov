"""Reproducible multi-tree project persistence in ``.tgproj`` JSON format (EXT-11 / DEC-43).

Clean-room backend module (zero Qt imports, zero blocked black-box libraries).
Enforces strict schema validation, REM-03 tree-name uniqueness and non-emptiness,
fail-closed governance mode consistency via ``classify_governance_mode``, strict
JSON serialization with ``allow_nan=False`` (UTF-8 without BOM, LF), and atomic
disk writes via temporary file in the target directory plus ``os.replace``.
"""

from __future__ import annotations

import json
import math
import numbers
import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from .tree_builder import classify_governance_mode

__all__ = [
    "PROJECT_FILE_SUFFIX",
    "PROJECT_SCHEMA_VERSION",
    "SUPPORTED_SCHEMA_VERSIONS",
    "load_project",
    "save_project",
    "validate_project_manifest",
]

PROJECT_SCHEMA_VERSION: str = "1.0"
SUPPORTED_SCHEMA_VERSIONS: frozenset[str] = frozenset({"1.0"})
PROJECT_FILE_SUFFIX: str = ".tgproj"

_VALID_GOVERNANCE_MODES: frozenset[str] = frozenset(
    {"BANKING", "RESEARCH", "CUSTOM"}
)
_ISO8601_UTC_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$"
)
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_REQUIRED_TOP_KEYS: frozenset[str] = frozenset(
    {"schema_version", "dataset_ref", "trees", "utc_timestamp"}
)
_ALLOWED_TOP_KEYS: frozenset[str] = _REQUIRED_TOP_KEYS | frozenset(
    {"dataset_sha256"}
)
_REQUIRED_TREE_KEYS: frozenset[str] = frozenset(
    {
        "name",
        "engine",
        "train_params",
        "seed",
        "governance_mode",
        "apply_jeffreys",
        "pd_floor",
        "params_fingerprint",
        "manual_overrides",
    }
)


def _is_bool_like(value: object) -> bool:
    """Return True for builtin bool or NumPy bool_ scalars."""
    return isinstance(value, bool) or type(value).__name__ == "bool_"


def _validate_finite_json_value(value: object, context: str) -> object:
    """Recursively validate and normalize a value to finite JSON-native types."""
    if value is None or isinstance(value, str):
        return value
    if _is_bool_like(value):
        return bool(value)
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        fval = float(value)
        if not math.isfinite(fval):
            raise ValueError(
                f"[project_io] non-finite numeric value at {context}: {value!r}"
            )
        return fval
    if isinstance(value, Mapping):
        result: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(
                    f"[project_io] mapping key at {context} must be a string: "
                    f"{key!r}"
                )
            result[key] = _validate_finite_json_value(
                item, f"{context}.{key}"
            )
        return result
    if isinstance(value, (list, tuple)):
        return [
            _validate_finite_json_value(item, f"{context}[{idx}]")
            for idx, item in enumerate(value)
        ]
    raise TypeError(
        f"[project_io] unsupported JSON value type at {context}: "
        f"{type(value).__name__}"
    )


def _validate_manual_overrides(
    raw_overrides: object, context: str
) -> list[list[object]]:
    """Validate manual_overrides as a sequence of canonical 6-tuples."""
    if isinstance(raw_overrides, (str, bytes)) or not isinstance(
        raw_overrides, Sequence
    ):
        raise ValueError(
            f"[project_io] {context} must be a sequence of 6-element entries"
        )
    normalized: list[list[object]] = []
    for idx, entry in enumerate(raw_overrides):
        if isinstance(entry, (str, bytes)) or not isinstance(entry, Sequence):
            raise ValueError(
                f"[project_io] {context}[{idx}] must be a 6-element sequence"
            )
        if len(entry) != 6:
            raise ValueError(
                f"[project_io] {context}[{idx}] must have exactly 6 elements "
                f"(got {len(entry)})"
            )
        ts, node_id, action, params_str, fp_before, fp_after = entry
        if not isinstance(ts, str) or not ts.strip():
            raise ValueError(
                f"[project_io] {context}[{idx}][0] timestamp must be a "
                "non-empty string"
            )
        if _is_bool_like(node_id) or not isinstance(node_id, numbers.Integral):
            raise ValueError(
                f"[project_io] {context}[{idx}][1] node_id must be an integer"
            )
        if int(node_id) < 0:
            raise ValueError(
                f"[project_io] {context}[{idx}][1] node_id must be >= 0"
            )
        for pos, field_name, field_val in (
            (2, "action", action),
            (3, "params_str", params_str),
            (4, "fp_before", fp_before),
            (5, "fp_after", fp_after),
        ):
            if not isinstance(field_val, str):
                raise ValueError(
                    f"[project_io] {context}[{idx}][{pos}] {field_name} must "
                    "be a string"
                )
        if not action.strip():
            raise ValueError(
                f"[project_io] {context}[{idx}][2] action must be non-empty"
            )
        normalized.append(
            [ts, int(node_id), action, params_str, fp_before, fp_after]
        )
    return normalized


def _validate_tree_entry(
    tree_id: str,
    entry: object,
    seen_names: set[str],
) -> dict[str, object]:
    """Validate and normalize a single tree record inside ``trees``."""
    ctx = f"trees[{tree_id!r}]"
    if not isinstance(entry, Mapping):
        raise ValueError(f"[project_io] {ctx} must be a mapping")
    missing = sorted(_REQUIRED_TREE_KEYS - set(entry.keys()))
    if missing:
        raise ValueError(
            f"[project_io] {ctx} is missing required keys: {missing!r}"
        )

    # REM-03: non-empty, non-whitespace, and unique tree name across project.
    raw_name = entry["name"]
    if not isinstance(raw_name, str) or not raw_name.strip():
        raise ValueError(
            f"[project_io] {ctx}.name must be a non-empty string (REM-03)"
        )
    norm_name = raw_name.strip()
    fold_name = norm_name.casefold()
    if fold_name in seen_names:
        raise ValueError(
            f"[project_io] duplicate tree name {norm_name!r} across project "
            "(REM-03)"
        )
    seen_names.add(fold_name)

    engine = entry["engine"]
    if not isinstance(engine, str) or not engine.strip():
        raise ValueError(
            f"[project_io] {ctx}.engine must be a non-empty string"
        )

    raw_train_params = entry["train_params"]
    if not isinstance(raw_train_params, Mapping):
        raise ValueError(f"[project_io] {ctx}.train_params must be a mapping")
    train_params = _validate_finite_json_value(
        raw_train_params, f"{ctx}.train_params"
    )

    raw_seed = entry["seed"]
    if raw_seed is None:
        seed: int | None = None
    elif _is_bool_like(raw_seed) or not isinstance(raw_seed, numbers.Integral):
        raise ValueError(f"[project_io] {ctx}.seed must be an integer or None")
    else:
        seed = int(raw_seed)

    gov_mode = entry["governance_mode"]
    if not isinstance(gov_mode, str) or gov_mode not in _VALID_GOVERNANCE_MODES:
        raise ValueError(
            f"[project_io] {ctx}.governance_mode must be one of "
            f"{sorted(_VALID_GOVERNANCE_MODES)!r} (received: {gov_mode!r})"
        )

    raw_jeffreys = entry["apply_jeffreys"]
    if not _is_bool_like(raw_jeffreys):
        raise ValueError(
            f"[project_io] {ctx}.apply_jeffreys must be a boolean"
        )
    apply_jeffreys = bool(raw_jeffreys)

    raw_pd_floor = entry["pd_floor"]
    if raw_pd_floor is None:
        pd_floor: float | None = None
    elif _is_bool_like(raw_pd_floor) or not isinstance(
        raw_pd_floor, numbers.Real
    ):
        raise ValueError(
            f"[project_io] {ctx}.pd_floor must be a finite float in [0, 0.5) "
            "or None"
        )
    else:
        pd_floor_f = float(raw_pd_floor)
        if not math.isfinite(pd_floor_f) or not (0.0 <= pd_floor_f < 0.5):
            raise ValueError(
                f"[project_io] {ctx}.pd_floor must be finite in [0, 0.5) "
                f"(received: {raw_pd_floor!r})"
            )
        pd_floor = pd_floor_f

    effective_mode = classify_governance_mode(apply_jeffreys, pd_floor)
    if effective_mode != gov_mode:
        raise ValueError(
            f"[project_io] {ctx} governance_mode={gov_mode!r} is inconsistent "
            f"with apply_jeffreys={apply_jeffreys!r} and pd_floor={pd_floor!r} "
            f"(resolved: {effective_mode!r})"
        )

    params_fp = entry["params_fingerprint"]
    if not isinstance(params_fp, str) or not params_fp.strip():
        raise ValueError(
            f"[project_io] {ctx}.params_fingerprint must be a non-empty string"
        )

    overrides = _validate_manual_overrides(
        entry["manual_overrides"], f"{ctx}.manual_overrides"
    )

    normalized_entry: dict[str, object] = {
        "name": norm_name,
        "engine": engine.strip(),
        "train_params": train_params,
        "seed": seed,
        "governance_mode": gov_mode,
        "apply_jeffreys": apply_jeffreys,
        "pd_floor": pd_floor,
        "params_fingerprint": params_fp.strip(),
        "manual_overrides": overrides,
    }
    for optional_key in ("split_config", "split_configs", "spec", "partition"):
        if optional_key in entry:
            normalized_entry[optional_key] = _validate_finite_json_value(
                entry[optional_key], f"{ctx}.{optional_key}"
            )
    return normalized_entry


def validate_project_manifest(
    manifest: Mapping[str, object],
) -> dict[str, object]:
    """Validate and normalize a ``.tgproj`` project manifest dictionary."""
    if not isinstance(manifest, Mapping):
        raise TypeError("[project_io] manifest must be a Mapping")

    missing = sorted(_REQUIRED_TOP_KEYS - set(manifest.keys()))
    if missing:
        raise ValueError(
            f"[project_io] manifest is missing required keys: {missing!r}"
        )
    unknown = sorted(set(manifest.keys()) - _ALLOWED_TOP_KEYS)
    if unknown:
        raise ValueError(
            f"[project_io] manifest contains unknown top-level keys: {unknown!r}"
        )

    schema_version = manifest["schema_version"]
    if (
        not isinstance(schema_version, str)
        or schema_version not in SUPPORTED_SCHEMA_VERSIONS
    ):
        raise ValueError(
            f"[project_io] unsupported schema_version: {schema_version!r} "
            f"(supported: {sorted(SUPPORTED_SCHEMA_VERSIONS)!r})"
        )

    dataset_ref = manifest["dataset_ref"]
    if (
        not isinstance(dataset_ref, str)
        or not dataset_ref.strip()
        or "\x00" in dataset_ref
    ):
        raise ValueError(
            "[project_io] dataset_ref must be a non-empty string without null bytes"
        )

    raw_sha = manifest.get("dataset_sha256")
    if raw_sha is None:
        dataset_sha256: str | None = None
    elif not isinstance(raw_sha, str) or not _SHA256_RE.match(raw_sha):
        raise ValueError(
            "[project_io] dataset_sha256 must be None or a 64-char hex digest"
        )
    else:
        dataset_sha256 = raw_sha.lower()

    utc_timestamp = manifest["utc_timestamp"]
    if not isinstance(utc_timestamp, str) or not _ISO8601_UTC_RE.match(
        utc_timestamp
    ):
        raise ValueError(
            f"[project_io] utc_timestamp must be ISO-8601 UTC ending in 'Z' "
            f"(received: {utc_timestamp!r})"
        )

    raw_trees = manifest["trees"]
    if not isinstance(raw_trees, Mapping):
        raise ValueError("[project_io] trees must be a mapping indexed by tree_id")

    seen_names: set[str] = set()
    normalized_trees: dict[str, dict[str, object]] = {}
    for tree_id, entry in raw_trees.items():
        if not isinstance(tree_id, str) or not tree_id.strip():
            raise ValueError(
                f"[project_io] tree_id must be a non-empty string: {tree_id!r}"
            )
        norm_tid = tree_id.strip()
        if norm_tid in normalized_trees:
            raise ValueError(
                f"[project_io] duplicate normalized tree_id: {norm_tid!r}"
            )
        normalized_trees[norm_tid] = _validate_tree_entry(
            norm_tid, entry, seen_names
        )

    return {
        "schema_version": schema_version,
        "dataset_ref": dataset_ref,
        "dataset_sha256": dataset_sha256,
        "trees": normalized_trees,
        "utc_timestamp": utc_timestamp,
    }


def _reject_json_constant(token: str) -> object:
    """Reject non-standard JSON constants (NaN, Infinity, -Infinity) on load."""
    raise ValueError(
        f"[project_io] non-standard JSON constant forbidden in .tgproj: {token!r}"
    )


def _normalize_target_path(path: str | Path) -> Path:
    """Validate that ``path`` is a valid ``.tgproj`` target path."""
    if not isinstance(path, (str, Path)):
        raise TypeError("[project_io] path must be a str or Path")
    raw = str(path)
    if not raw.strip() or "\x00" in raw:
        raise ValueError("[project_io] path must be non-empty without null bytes")
    target = Path(path)
    if target.suffix.lower() != PROJECT_FILE_SUFFIX:
        raise ValueError(
            f"[project_io] project file must use '{PROJECT_FILE_SUFFIX}' suffix "
            f"(received: {target!s})"
        )
    return target


def save_project(manifest: Mapping[str, object], path: str | Path) -> Path:
    """Validate and atomically write a ``.tgproj`` manifest as UTF-8 LF JSON."""
    target = _normalize_target_path(path)
    if not target.parent.exists() or not target.parent.is_dir():
        raise FileNotFoundError(
            f"[project_io] destination directory does not exist: {target.parent}"
        )
    normalized = validate_project_manifest(manifest)
    payload_text = (
        json.dumps(normalized, allow_nan=False, ensure_ascii=False, indent=2)
        + "\n"
    )

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=str(target.parent),
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            handle.write(payload_text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        if tmp_path is not None and os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise

    return target


def load_project(path: str | Path) -> dict[str, object]:
    """Read and strictly validate a ``.tgproj`` JSON manifest from disk."""
    target = _normalize_target_path(path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(
            f"[project_io] project file not found: {target}"
        )
    raw_bytes = target.read_bytes()
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        raise ValueError(
            "[project_io] UTF-8 BOM is forbidden in .tgproj files (REM-04)"
        )
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"[project_io] project file is not valid UTF-8: {exc}"
        ) from exc
    try:
        data = json.loads(text, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"[project_io] malformed JSON in .tgproj file: {exc}"
        ) from exc
    if not isinstance(data, Mapping):
        raise ValueError(
            "[project_io] root JSON element in .tgproj must be an object"
        )
    return validate_project_manifest(data)
