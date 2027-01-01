"""JSON-native DTO conversion for the MCP layer (Phase 5.0).

Invariant I-3 (docs/5.0_design_mcp.md): json.dumps(payload,
allow_nan=False) must never raise for any tool output.
"""

import dataclasses
import enum
import math
import re
from typing import Any

import numpy as np
import pandas as pd

_LONE_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def _strip_surrogates(value: str) -> str:
    """Strip lone UTF-16 surrogates so JSON/UTF-8 serialization never fails."""
    return _LONE_SURROGATE_RE.sub("", value)


def _jsonable_key(key: Any) -> str | int | float | bool | None:
    """Normalize dict keys to JSON-native types (preserving Invariant I-3)."""
    if key is None:
        return None
    if isinstance(key, enum.Enum):
        return _strip_surrogates(key.name)
    if isinstance(key, np.bool_):
        return bool(key)
    if isinstance(key, str):
        return _strip_surrogates(key)
    if isinstance(key, (int, bool)):
        return key
    if isinstance(key, np.integer):
        return int(key)
    if isinstance(key, (float, np.floating)):
        fval = float(key)
        return fval if math.isfinite(fval) else None
    return _strip_surrogates(str(key))


def _jsonable(obj: Any) -> Any:
    """Recursively convert obj to JSON-native types.

    - dataclasses (frozen or not) -> dict
    - numpy scalars -> int / float / bool
    - enums -> their .name (JSON-native string)
    - numpy arrays / pandas Series -> list
    - pandas DataFrame -> list of dicts
    - NaN / Inf (float or numpy) -> None
    - dict / list / tuple / set -> recursively converted (including dict keys)
    - str / int / bool / None -> returned as-is (lone surrogates stripped)
    """
    if obj is None:
        return None
    if isinstance(obj, enum.Enum):
        return _jsonable(obj.name)
    if isinstance(obj, str):
        return _strip_surrogates(obj)
    if isinstance(obj, (int, bool)):
        return obj
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        if np.isnan(obj) or np.isinf(obj):
            return None
        return float(obj)
    if isinstance(obj, np.ndarray):
        return [_jsonable(x) for x in obj.tolist()]
    if isinstance(obj, pd.Series):
        return [_jsonable(x) for x in obj.tolist()]
    if isinstance(obj, pd.DataFrame):
        return [_jsonable(row) for row in obj.to_dict(orient="records")]
    if dataclasses.is_dataclass(obj):
        return _jsonable(dataclasses.asdict(obj))
    if isinstance(obj, dict):
        return {_jsonable_key(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_jsonable(x) for x in obj]

    # Fallback de seguridad: si es un tipo no reconocido, lo pasamos a str
    # para no romper el protocolo JSON. Se documenta con TODO(zona_gris).
    # TODO(zona_gris): evaluar si este fallback oculta tipos que deberían
    # ser convertidos explícitamente en el futuro.
    return _strip_surrogates(str(obj))
