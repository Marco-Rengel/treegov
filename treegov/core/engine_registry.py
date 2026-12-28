"""Declarative extensible registry of white-box tree engines (Phase 9.3, DEC-66).

Provides immutable, hashable engine descriptors (``EngineDescriptor`` and
``EngineParameterSpec``), typed parameter validation, factory instantiation,
and strict JSON-safe serialization (``allow_nan=False``) for the four official
TreeGov white-box engines (``CHAID``, ``CHAID_EXHAUSTIVE``, ``CRT``, ``QUEST``)
as well as future post-v1.0 white-box extensions.

Clean-room guarantees (DEC-09, DEC-29, DEC-40):
  - Pure stdlib module (lazy imports of built-in engine factories only).
  - Zero Qt/PySide6 or frontend imports.
  - Zero prohibited black-box ML library imports.
  - Zero production assert statements.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from numbers import Integral, Real
from threading import RLock
from typing import Any, Literal

from .types import register_method_name, unregister_method_name

__all__ = [
    "EngineDescriptor",
    "EngineParameterSpec",
    "EngineRegistry",
    "descriptor_to_dict",
    "get_engine_descriptor",
    "instantiate_engine",
    "list_engine_descriptors",
    "register_engine",
    "unregister_engine",
    "validate_engine_params",
]

_VALID_PARAM_TYPES: frozenset[str] = frozenset({"int", "float", "bool", "enum"})
_VALID_FAMILIES: frozenset[str] = frozenset(
    {"chi_square", "impurity", "unbiased_statistical", "specialized"}
)
_VALID_TARGET_TYPES: frozenset[str] = frozenset(
    {"BINARY", "CATEGORICAL", "CONTINUOUS"}
)
_VALID_PREDICTOR_TYPES: frozenset[str] = frozenset(
    {"CONTINUOUS", "ORDINAL", "NOMINAL"}
)
_VALID_ADVANCED_TABS: frozenset[str] = frozenset(
    {"stopping", "chaid", "crt", "quest", "engine", "pruning", "priors", "costs"}
)
_BUILTIN_ENGINE_IDS: frozenset[str] = frozenset(
    {"CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST"}
)


def _is_bool(value: object) -> bool:
    """Return True for Python bool or NumPy bool_ scalars."""
    return isinstance(value, bool) or type(value).__name__ == "bool_"


def _require_non_empty_str(value: object, context: str) -> str:
    """Validate that value is a non-empty, non-whitespace string."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"[engine_registry] {context} must be a non-empty string "
            f"(received {value!r})"
        )
    return value


def _validate_finite_bound(value: object, context: str) -> int | float:
    """Validate a finite numeric bound (rejecting booleans)."""
    if _is_bool(value) or not isinstance(value, Real):
        raise ValueError(
            f"[engine_registry] {context} must be a finite number "
            f"(received {value!r})"
        )
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(
            f"[engine_registry] {context} must be finite (received {value!r})"
        )
    if isinstance(value, Integral):
        return int(value)
    return fval


def _check_numeric_bounds(
    value: float,
    *,
    name: str,
    min_value: int | float | None,
    max_value: int | float | None,
    strict_min: bool,
    strict_max: bool,
) -> None:
    """Verify value satisfies configured lower and upper bounds."""
    if min_value is not None:
        lo = float(min_value)
        if strict_min:
            if not (value > lo):
                raise ValueError(
                    f"[engine_registry] parameter {name!r} must be > {min_value} "
                    f"(received {value!r})"
                )
        elif not (value >= lo):
            raise ValueError(
                f"[engine_registry] parameter {name!r} must be >= {min_value} "
                f"(received {value!r})"
            )
    if max_value is not None:
        hi = float(max_value)
        if strict_max:
            if not (value < hi):
                raise ValueError(
                    f"[engine_registry] parameter {name!r} must be < {max_value} "
                    f"(received {value!r})"
                )
        elif not (value <= hi):
            raise ValueError(
                f"[engine_registry] parameter {name!r} must be <= {max_value} "
                f"(received {value!r})"
            )


def _json_safe_value(value: object, context: str) -> Any:
    """Recursively convert value to finite JSON-native primitives."""
    if value is None or isinstance(value, str):
        return value
    if _is_bool(value):
        return bool(value)
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        fval = float(value)
        if not math.isfinite(fval):
            raise ValueError(
                f"[engine_registry] non-finite numeric value at {context}: "
                f"{value!r}"
            )
        return fval
    if isinstance(value, (tuple, list)):
        return [
            _json_safe_value(item, f"{context}[{idx}]")
            for idx, item in enumerate(value)
        ]
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(
                    f"[engine_registry] mapping key at {context} must be a "
                    f"string (received {key!r})"
                )
            out[key] = _json_safe_value(item, f"{context}.{key}")
        return out
    raise TypeError(
        f"[engine_registry] unsupported non-JSON value at {context}: "
        f"{type(value).__name__}"
    )


@dataclass(frozen=True, slots=True)
class EngineParameterSpec:
    """Declarative specification of one white-box engine hyperparameter."""

    name: str
    param_type: Literal["int", "float", "bool", "enum"]
    default: int | float | bool | str
    min_value: int | float | None = None
    max_value: int | float | None = None
    strict_min: bool = False
    strict_max: bool = False
    choices: tuple[str, ...] = ()
    step: float | None = None
    decimals: int | None = None
    ui_group: str = "engine"
    affects_fingerprint: bool = True
    description: str = ""
    citation: str = ""

    def __post_init__(self) -> None:
        _require_non_empty_str(self.name, "EngineParameterSpec.name")
        if self.param_type not in _VALID_PARAM_TYPES:
            raise ValueError(
                f"[engine_registry] invalid param_type {self.param_type!r} "
                f"(valid: {sorted(_VALID_PARAM_TYPES)})"
            )
        if not isinstance(self.strict_min, bool):
            raise ValueError("[engine_registry] strict_min must be a boolean")
        if not isinstance(self.strict_max, bool):
            raise ValueError("[engine_registry] strict_max must be a boolean")
        if not isinstance(self.affects_fingerprint, bool):
            raise ValueError(
                "[engine_registry] affects_fingerprint must be a boolean"
            )
        _require_non_empty_str(self.ui_group, "EngineParameterSpec.ui_group")
        if not isinstance(self.description, str):
            raise ValueError("[engine_registry] description must be a string")
        if not isinstance(self.citation, str):
            raise ValueError("[engine_registry] citation must be a string")
        if not isinstance(self.choices, tuple):
            raise ValueError("[engine_registry] choices must be a tuple")

        if self.step is not None:
            step_val = _validate_finite_bound(self.step, f"{self.name}.step")
            if float(step_val) <= 0.0:
                raise ValueError(
                    f"[engine_registry] {self.name}.step must be > 0 "
                    f"(received {self.step!r})"
                )
        if self.decimals is not None:
            if (
                _is_bool(self.decimals)
                or not isinstance(self.decimals, Integral)
                or int(self.decimals) < 0
            ):
                raise ValueError(
                    f"[engine_registry] {self.name}.decimals must be an "
                    f"integer >= 0 (received {self.decimals!r})"
                )

        if self.min_value is not None:
            _validate_finite_bound(self.min_value, f"{self.name}.min_value")
        if self.max_value is not None:
            _validate_finite_bound(self.max_value, f"{self.name}.max_value")
        if self.min_value is not None and self.max_value is not None:
            lo = float(self.min_value)
            hi = float(self.max_value)
            if (self.strict_min or self.strict_max) and not (lo < hi):
                raise ValueError(
                    f"[engine_registry] {self.name}: min_value ({lo}) must be "
                    f"< max_value ({hi}) under strict bounds"
                )
            if not (lo <= hi):
                raise ValueError(
                    f"[engine_registry] {self.name}: min_value ({lo}) must be "
                    f"<= max_value ({hi})"
                )

        if self.param_type == "enum":
            if not self.choices:
                raise ValueError(
                    f"[engine_registry] enum parameter {self.name!r} requires "
                    "non-empty choices"
                )
            for idx, choice in enumerate(self.choices):
                _require_non_empty_str(choice, f"{self.name}.choices[{idx}]")
            if len(set(self.choices)) != len(self.choices):
                raise ValueError(
                    f"[engine_registry] enum parameter {self.name!r} has "
                    "duplicate choices"
                )
            if self.min_value is not None or self.max_value is not None:
                raise ValueError(
                    f"[engine_registry] enum parameter {self.name!r} cannot "
                    "declare min_value or max_value"
                )
            if not isinstance(self.default, str) or self.default not in self.choices:
                raise ValueError(
                    f"[engine_registry] enum parameter {self.name!r} default "
                    f"{self.default!r} not in choices {self.choices!r}"
                )
        else:
            if self.choices:
                raise ValueError(
                    f"[engine_registry] non-enum parameter {self.name!r} "
                    "must have empty choices"
                )
            if self.param_type == "bool":
                if not isinstance(self.default, bool):
                    raise ValueError(
                        f"[engine_registry] bool parameter {self.name!r} "
                        f"default must be bool (received {self.default!r})"
                    )
                if self.min_value is not None or self.max_value is not None:
                    raise ValueError(
                        f"[engine_registry] bool parameter {self.name!r} "
                        "cannot declare min_value or max_value"
                    )
            elif self.param_type == "int":
                if _is_bool(self.default) or not isinstance(self.default, Integral):
                    raise ValueError(
                        f"[engine_registry] int parameter {self.name!r} "
                        f"default must be an integer (received {self.default!r})"
                    )
                _check_numeric_bounds(
                    float(self.default),
                    name=f"{self.name}.default",
                    min_value=self.min_value,
                    max_value=self.max_value,
                    strict_min=self.strict_min,
                    strict_max=self.strict_max,
                )
            elif self.param_type == "float":
                if _is_bool(self.default) or not isinstance(self.default, Real):
                    raise ValueError(
                        f"[engine_registry] float parameter {self.name!r} "
                        f"default must be a finite real (received {self.default!r})"
                    )
                fdef = float(self.default)
                if not math.isfinite(fdef):
                    raise ValueError(
                        f"[engine_registry] float parameter {self.name!r} "
                        f"default must be finite (received {self.default!r})"
                    )
                _check_numeric_bounds(
                    fdef,
                    name=f"{self.name}.default",
                    min_value=self.min_value,
                    max_value=self.max_value,
                    strict_min=self.strict_min,
                    strict_max=self.strict_max,
                )


@dataclass(frozen=True, slots=True)
class EngineDescriptor:
    """Immutable declarative capability and parameter contract for one engine."""

    engine_id: str
    display_name: str
    family: Literal["chi_square", "impurity", "unbiased_statistical", "specialized"]
    engine_cls_name: str
    base_kwargs: tuple[tuple[str, object], ...] = ()
    supports_pruning: bool = False
    supports_surrogates: bool = False
    supports_costs: bool = True
    supports_cost_sensitive_growth: bool = False
    supports_priors: bool = False
    supports_intervals: bool = False
    supports_interactive_split: bool = True
    supports_multiclass: bool = True
    supports_sample_weights: bool = True
    supported_target_types: tuple[str, ...] = ("BINARY", "CATEGORICAL")
    supported_predictor_types: tuple[str, ...] = (
        "CONTINUOUS",
        "ORDINAL",
        "NOMINAL",
    )
    advanced_tabs: tuple[str, ...] = ("stopping", "costs")
    parameters: tuple[EngineParameterSpec, ...] = ()
    citations: tuple[str, ...] = ()
    icon_name: str = "engine-crt"

    def __post_init__(self) -> None:
        eid = _require_non_empty_str(self.engine_id, "EngineDescriptor.engine_id")
        if eid != eid.strip().upper():
            raise ValueError(
                f"[engine_registry] engine_id must be trimmed uppercase "
                f"(received {self.engine_id!r})"
            )
        _require_non_empty_str(
            self.display_name, f"{eid}.display_name"
        )
        if self.family not in _VALID_FAMILIES:
            raise ValueError(
                f"[engine_registry] {eid}.family must be one of "
                f"{sorted(_VALID_FAMILIES)} (received {self.family!r})"
            )
        _require_non_empty_str(
            self.engine_cls_name, f"{eid}.engine_cls_name"
        )
        _require_non_empty_str(self.icon_name, f"{eid}.icon_name")

        for flag_name in (
            "supports_pruning",
            "supports_surrogates",
            "supports_costs",
            "supports_cost_sensitive_growth",
            "supports_priors",
            "supports_intervals",
            "supports_interactive_split",
            "supports_multiclass",
            "supports_sample_weights",
        ):
            if not isinstance(getattr(self, flag_name), bool):
                raise ValueError(
                    f"[engine_registry] {eid}.{flag_name} must be a boolean"
                )

        if not isinstance(self.base_kwargs, tuple):
            raise ValueError(
                f"[engine_registry] {eid}.base_kwargs must be a tuple of pairs"
            )
        seen_base: set[str] = set()
        for pair in self.base_kwargs:
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise ValueError(
                    f"[engine_registry] {eid}.base_kwargs entries must be "
                    "(key, value) 2-tuples"
                )
            bkey = _require_non_empty_str(pair[0], f"{eid}.base_kwargs key")
            if bkey in seen_base:
                raise ValueError(
                    f"[engine_registry] {eid}.base_kwargs has duplicate key "
                    f"{bkey!r}"
                )
            seen_base.add(bkey)

        if (
            not isinstance(self.supported_target_types, tuple)
            or not self.supported_target_types
        ):
            raise ValueError(
                f"[engine_registry] {eid}.supported_target_types must be a "
                "non-empty tuple"
            )
        if len(set(self.supported_target_types)) != len(
            self.supported_target_types
        ):
            raise ValueError(
                f"[engine_registry] {eid}.supported_target_types has duplicates"
            )
        bad_targets = set(self.supported_target_types) - _VALID_TARGET_TYPES
        if bad_targets:
            raise ValueError(
                f"[engine_registry] {eid}.supported_target_types has invalid "
                f"entries: {sorted(bad_targets)}"
            )

        if (
            not isinstance(self.supported_predictor_types, tuple)
            or not self.supported_predictor_types
        ):
            raise ValueError(
                f"[engine_registry] {eid}.supported_predictor_types must be a "
                "non-empty tuple"
            )
        if len(set(self.supported_predictor_types)) != len(
            self.supported_predictor_types
        ):
            raise ValueError(
                f"[engine_registry] {eid}.supported_predictor_types has duplicates"
            )
        bad_preds = set(self.supported_predictor_types) - _VALID_PREDICTOR_TYPES
        if bad_preds:
            raise ValueError(
                f"[engine_registry] {eid}.supported_predictor_types has invalid "
                f"entries: {sorted(bad_preds)}"
            )

        if not isinstance(self.advanced_tabs, tuple):
            raise ValueError(
                f"[engine_registry] {eid}.advanced_tabs must be a tuple"
            )
        if len(set(self.advanced_tabs)) != len(self.advanced_tabs):
            raise ValueError(
                f"[engine_registry] {eid}.advanced_tabs has duplicates"
            )
        bad_tabs = set(self.advanced_tabs) - _VALID_ADVANCED_TABS
        if bad_tabs:
            raise ValueError(
                f"[engine_registry] {eid}.advanced_tabs has invalid entries: "
                f"{sorted(bad_tabs)}"
            )

        if not isinstance(self.parameters, tuple):
            raise ValueError(
                f"[engine_registry] {eid}.parameters must be a tuple"
            )
        seen_params: set[str] = set()
        for pspec in self.parameters:
            if not isinstance(pspec, EngineParameterSpec):
                raise ValueError(
                    f"[engine_registry] {eid}.parameters must contain "
                    "EngineParameterSpec instances"
                )
            if pspec.name in seen_params:
                raise ValueError(
                    f"[engine_registry] {eid}.parameters has duplicate "
                    f"parameter {pspec.name!r}"
                )
            seen_params.add(pspec.name)

        if not isinstance(self.citations, tuple):
            raise ValueError(
                f"[engine_registry] {eid}.citations must be a tuple"
            )
        for idx, cite in enumerate(self.citations):
            _require_non_empty_str(cite, f"{eid}.citations[{idx}]")


# ---------------------------------------------------------------------------
# Lazy built-in engine factories (zero import cycles, pure white-box)
# ---------------------------------------------------------------------------


def _chaid_factory(**kwargs: object) -> Any:
    from .chaid_engine import ChaidEngine

    return ChaidEngine(**kwargs)


def _crt_factory(**kwargs: object) -> Any:
    from .crt_engine import CrtEngine

    return CrtEngine(**kwargs)


def _quest_factory(**kwargs: object) -> Any:
    from .quest_engine import QuestEngine

    return QuestEngine(**kwargs)


def _build_builtin_entries() -> list[tuple[EngineDescriptor, Callable[..., Any]]]:
    """Return the four official TreeGov white-box engine descriptors."""
    chaid_alpha_merge = EngineParameterSpec(
        name="alpha_merge",
        param_type="float",
        default=0.05,
        min_value=0.0,
        max_value=1.0,
        strict_min=True,
        strict_max=True,
        step=0.01,
        decimals=4,
        ui_group="chaid",
        description="Significance threshold for merging predictor categories.",
        citation="Kass (1980)",
    )
    chaid_alpha_split = EngineParameterSpec(
        name="alpha_split",
        param_type="float",
        default=0.05,
        min_value=0.0,
        max_value=1.0,
        strict_min=True,
        strict_max=True,
        step=0.01,
        decimals=4,
        ui_group="chaid",
        description="Bonferroni-adjusted significance threshold for splitting.",
        citation="Kass (1980)",
    )
    chaid_chi2_method = EngineParameterSpec(
        name="chi2_method",
        param_type="enum",
        default="pearson",
        choices=("pearson", "likelihood_ratio"),
        ui_group="chaid",
        description=(
            "Contingency test statistic: Pearson chi-square or Likelihood "
            "Ratio (G-squared)."
        ),
        citation="Pearson (1900); Agresti (2013) section 3.2.1; Biggs et al. (1991)",
    )
    chaid_allow_split_merged = EngineParameterSpec(
        name="allow_split_merged",
        param_type="bool",
        default=False,
        ui_group="chaid",
        description=(
            "Allow re-splitting of merged compound groups with >= 3 categories "
            "(classic CHAID only)."
        ),
        citation="Kass (1980) section 3.4",
    )
    chaid_bonferroni = EngineParameterSpec(
        name="bonferroni_adjust",
        param_type="bool",
        default=True,
        ui_group="chaid",
        description=(
            "Apply Kass combinatorial Bonferroni multiplicity adjustment to "
            "global split p-values."
        ),
        citation="Kass (1980)",
    )

    chaid_desc = EngineDescriptor(
        engine_id="CHAID",
        display_name="CHAID",
        family="chi_square",
        engine_cls_name="ChaidEngine",
        base_kwargs=(),
        supports_pruning=False,
        supports_surrogates=False,
        supports_costs=True,
        supports_cost_sensitive_growth=False,
        supports_priors=False,
        supports_intervals=True,
        supports_interactive_split=True,
        supports_multiclass=True,
        supports_sample_weights=True,
        supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
        supported_predictor_types=("CONTINUOUS", "ORDINAL", "NOMINAL"),
        advanced_tabs=("stopping", "chaid", "costs"),
        parameters=(
            chaid_alpha_merge,
            chaid_alpha_split,
            chaid_chi2_method,
            chaid_allow_split_merged,
            chaid_bonferroni,
        ),
        citations=(
            "Kass, G.V. (1980). Applied Statistics, 29(2), 119-127.",
            "Pearson, K. (1900). Philosophical Magazine, Ser. 5, 50(302), 157-175.",
            "Cochran, W.G. (1954). Biometrics, 10(4), 417-451.",
            "Agresti, A. (2013). Categorical Data Analysis (3rd ed.), section 3.2.1, Wiley.",
        ),
        icon_name="engine-chaid",
    )

    chaid_ex_desc = EngineDescriptor(
        engine_id="CHAID_EXHAUSTIVE",
        display_name="Exhaustive CHAID",
        family="chi_square",
        engine_cls_name="ChaidEngine",
        base_kwargs=(("exhaustive", True),),
        supports_pruning=False,
        supports_surrogates=False,
        supports_costs=True,
        supports_cost_sensitive_growth=False,
        supports_priors=False,
        supports_intervals=True,
        supports_interactive_split=True,
        supports_multiclass=True,
        supports_sample_weights=True,
        supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
        supported_predictor_types=("CONTINUOUS", "ORDINAL", "NOMINAL"),
        advanced_tabs=("stopping", "chaid", "costs"),
        parameters=(
            chaid_alpha_merge,
            chaid_alpha_split,
            chaid_chi2_method,
            chaid_bonferroni,
        ),
        citations=(
            "Biggs, D., de Ville, B. & Suen, E. (1991). Journal of Applied Statistics, 18(1), 49-62.",
            "Kass, G.V. (1980). Applied Statistics, 29(2), 119-127.",
            "Agresti, A. (2013). Categorical Data Analysis (3rd ed.), section 3.2.1, Wiley.",
        ),
        icon_name="engine-chaid-exhaustive",
    )

    crt_desc = EngineDescriptor(
        engine_id="CRT",
        display_name="C&RT",
        family="impurity",
        engine_cls_name="CrtEngine",
        base_kwargs=(),
        supports_pruning=True,
        supports_surrogates=True,
        supports_costs=True,
        supports_cost_sensitive_growth=True,
        supports_priors=True,
        supports_intervals=False,
        supports_interactive_split=True,
        supports_multiclass=True,
        supports_sample_weights=True,
        supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
        supported_predictor_types=("CONTINUOUS", "ORDINAL", "NOMINAL"),
        advanced_tabs=("stopping", "crt", "pruning", "priors", "costs"),
        parameters=(
            EngineParameterSpec(
                name="criterion",
                param_type="enum",
                default="gini",
                choices=("gini", "twoing", "ordered_twoing"),
                ui_group="crt",
                description="Binary classification impurity splitting criterion.",
                citation="Breiman et al. (1984) sections 4.3.1-4.3.3",
            ),
            EngineParameterSpec(
                name="min_impurity_decrease",
                param_type="float",
                default=1e-9,
                min_value=0.0,
                max_value=1.0,
                strict_min=False,
                strict_max=False,
                step=1e-4,
                decimals=9,
                ui_group="crt",
                description="Minimum impurity gain required to accept a split.",
                citation="Breiman et al. (1984) chapter 2",
            ),
            EngineParameterSpec(
                name="max_exhaustive_cardinality",
                param_type="int",
                default=10,
                min_value=2,
                max_value=20,
                step=1.0,
                ui_group="crt",
                description=(
                    "Maximum nominal cardinality evaluated exhaustively before "
                    "supervised-rate ordering."
                ),
                citation="Breiman et al. (1984) chapter 4",
            ),
            EngineParameterSpec(
                name="max_surrogates",
                param_type="int",
                default=3,
                min_value=0,
                max_value=20,
                step=1.0,
                ui_group="crt",
                description="Maximum number of surrogate splits stored per node.",
                citation="Breiman et al. (1984) section 5.3",
            ),
        ),
        citations=(
            "Breiman, L., Friedman, J.H., Olshen, R.A. & Stone, C.J. (1984). "
            "Classification and Regression Trees. Wadsworth.",
        ),
        icon_name="engine-crt",
    )

    quest_desc = EngineDescriptor(
        engine_id="QUEST",
        display_name="QUEST",
        family="unbiased_statistical",
        engine_cls_name="QuestEngine",
        base_kwargs=(),
        supports_pruning=True,
        supports_surrogates=False,
        supports_costs=True,
        supports_cost_sensitive_growth=True,
        supports_priors=True,
        supports_intervals=False,
        supports_interactive_split=True,
        supports_multiclass=True,
        supports_sample_weights=True,
        supported_target_types=("BINARY", "CATEGORICAL"),
        supported_predictor_types=("CONTINUOUS", "ORDINAL", "NOMINAL"),
        advanced_tabs=("stopping", "quest", "pruning", "priors", "costs"),
        parameters=(
            EngineParameterSpec(
                name="alpha",
                param_type="float",
                default=0.05,
                min_value=0.0,
                max_value=1.0,
                strict_min=True,
                strict_max=True,
                step=0.01,
                decimals=4,
                ui_group="quest",
                description="Stage-1 family-wise significance level for variable selection.",
                citation="Loh & Shih (1997)",
            ),
            EngineParameterSpec(
                name="bonferroni_family",
                param_type="int",
                default=2,
                min_value=1,
                max_value=10,
                step=1.0,
                ui_group="quest",
                description=(
                    "Bonferroni family multiplier in alpha / (bonferroni_family * J)."
                ),
                citation="Loh & Shih (1997)",
            ),
            EngineParameterSpec(
                name="max_exhaustive_cardinality",
                param_type="int",
                default=10,
                min_value=2,
                max_value=20,
                step=1.0,
                ui_group="quest",
                description=(
                    "Maximum nominal cardinality evaluated exhaustively in Stage 2."
                ),
                citation="Breiman et al. (1984); Loh & Shih (1997)",
            ),
            EngineParameterSpec(
                name="qda_root_restriction",
                param_type="bool",
                default=True,
                ui_group="quest",
                description=(
                    "Restrict univariate QDA cutpoint selection to roots inside "
                    "the inter-means interval."
                ),
                citation="Loh & Shih (1997)",
            ),
        ),
        citations=(
            "Loh, W.-Y. & Shih, Y.-S. (1997). Statistica Sinica, 7(4), 815-840.",
            "Brown, M.B. & Forsythe, A.B. (1974). JASA, 69(346), 364-367.",
            "Kish, L. (1965). Survey Sampling. Wiley.",
        ),
        icon_name="engine-quest",
    )

    return [
        (chaid_desc, _chaid_factory),
        (chaid_ex_desc, _chaid_factory),
        (crt_desc, _crt_factory),
        (quest_desc, _quest_factory),
    ]


class EngineRegistry:
    """Thread-safe declarative registry of white-box tree engines (DEC-66).

    Can be instantiated independently for isolated extensibility testing or
    accessed through the module-level default registry functions.
    """

    def __init__(
        self,
        *,
        include_builtins: bool = True,
        sync_types: bool = False,
    ) -> None:
        self._lock = RLock()
        self._descriptors: dict[str, EngineDescriptor] = {}
        self._factories: dict[str, Callable[..., Any] | None] = {}
        self._sync_types = bool(sync_types)
        if include_builtins:
            for desc, factory in _build_builtin_entries():
                self._descriptors[desc.engine_id] = desc
                self._factories[desc.engine_id] = factory

    def register(
        self,
        descriptor: EngineDescriptor,
        factory: Callable[..., Any] | None = None,
        *,
        overwrite: bool = False,
    ) -> None:
        """Register an EngineDescriptor and optional constructor factory."""
        if not isinstance(descriptor, EngineDescriptor):
            raise TypeError(
                "[engine_registry] descriptor must be an EngineDescriptor "
                f"(received {type(descriptor).__name__})"
            )
        if factory is not None and not callable(factory):
            raise TypeError(
                "[engine_registry] factory must be callable or None "
                f"(received {type(factory).__name__})"
            )
        if not isinstance(overwrite, bool):
            raise ValueError(
                f"[engine_registry] overwrite must be a boolean "
                f"(received {overwrite!r})"
            )
        with self._lock:
            eid = descriptor.engine_id
            if eid in self._descriptors and not overwrite:
                raise ValueError(
                    f"[engine_registry] engine {eid!r} is already registered "
                    "(pass overwrite=True to replace it)"
                )
            existing_factory = self._factories.get(eid)
            self._descriptors[eid] = descriptor
            if factory is not None:
                self._factories[eid] = factory
            elif overwrite and existing_factory is not None:
                self._factories[eid] = existing_factory
            else:
                self._factories[eid] = None
            if self._sync_types and eid not in _BUILTIN_ENGINE_IDS:
                register_method_name(eid)

    def unregister(self, engine_id: str) -> None:
        """Remove a non-builtin engine from the registry."""
        eid = _require_non_empty_str(engine_id, "engine_id")
        if eid in _BUILTIN_ENGINE_IDS:
            raise ValueError(
                f"[engine_registry] built-in engine {eid!r} cannot be unregistered"
            )
        with self._lock:
            if eid not in self._descriptors:
                raise KeyError(
                    f"[engine_registry] unknown engine: {eid!r}"
                )
            del self._descriptors[eid]
            self._factories.pop(eid, None)
            if self._sync_types:
                unregister_method_name(eid)

    def has(self, engine_id: str) -> bool:
        """Return True if engine_id is currently registered."""
        if not isinstance(engine_id, str):
            return False
        with self._lock:
            return engine_id in self._descriptors

    def get(self, engine_id: str) -> EngineDescriptor:
        """Return the immutable EngineDescriptor for engine_id."""
        if not isinstance(engine_id, str) or not engine_id.strip():
            raise ValueError(
                f"[engine_registry] unknown engine: {engine_id!r}"
            )
        with self._lock:
            desc = self._descriptors.get(engine_id)
            if desc is None:
                raise ValueError(
                    f"[engine_registry] unknown engine: {engine_id!r} "
                    f"(valid: {sorted(self._descriptors)})"
                )
            return desc

    def list_descriptors(self) -> tuple[EngineDescriptor, ...]:
        """Return all registered EngineDescriptor entries in registration order."""
        with self._lock:
            return tuple(self._descriptors.values())

    def validate_params(
        self,
        engine_id: str,
        params: Mapping[str, object] | None = None,
    ) -> dict[str, object]:
        """Validate and normalize engine parameters against EngineDescriptor."""
        desc = self.get(engine_id)
        if params is None:
            return {}
        if not isinstance(params, Mapping):
            raise TypeError(
                "[engine_registry] engine_params must be a Mapping or None"
            )

        param_map = {pspec.name: pspec for pspec in desc.parameters}
        base_map = dict(desc.base_kwargs)
        allowed_keys = set(param_map) | set(base_map)
        if desc.supports_intervals:
            allowed_keys.add("custom_intervals")

        unknown: list[str] = []
        for key in params:
            if not isinstance(key, str) or not key:
                raise ValueError(
                    f"[engine_registry] engine_params keys must be non-empty "
                    f"strings: {key!r}"
                )
            if key not in allowed_keys:
                unknown.append(key)
        if unknown:
            raise ValueError(
                f"[engine_registry] unknown engine_params for {desc.engine_id!r}: "
                f"{sorted(unknown)!r} (allowed: {sorted(param_map)!r})"
            )

        normalized: dict[str, object] = {}
        for key, raw_val in params.items():
            if key == "custom_intervals" and desc.supports_intervals:
                if raw_val is not None:
                    from .chaid_engine import validate_custom_intervals

                    normalized[key] = validate_custom_intervals(raw_val)
                continue
            if key in base_map and key not in param_map:
                expected = base_map[key]
                if raw_val != expected or (_is_bool(raw_val) != _is_bool(expected)):
                    raise ValueError(
                        f"[engine_registry] {desc.engine_id} requires "
                        f"{key}={expected!r} (received {raw_val!r})"
                    )
                continue
            pspec = param_map[key]
            normalized[key] = _validate_param_value(pspec, raw_val)
        return normalized

    def instantiate(
        self,
        engine_id: str,
        engine_params: Mapping[str, object] | None = None,
        *,
        custom_intervals: Mapping[str, tuple[float, ...]] | None = None,
        **extra_params: object,
    ) -> Any:
        """Validate parameters and instantiate the registered white-box engine."""
        desc = self.get(engine_id)
        with self._lock:
            factory = self._factories.get(desc.engine_id)
        if factory is None:
            raise ValueError(
                f"[engine_registry] engine {desc.engine_id!r} has no "
                "registered factory"
            )

        combined: dict[str, object] = {}
        if engine_params is not None:
            if not isinstance(engine_params, Mapping):
                raise TypeError(
                    "[engine_registry] engine_params must be a Mapping or None"
                )
            for key, val in engine_params.items():
                combined[key] = val
        for key, val in extra_params.items():
            if key in combined:
                raise ValueError(
                    f"[engine_registry] duplicate parameter {key!r} passed via "
                    "both engine_params and keyword arguments"
                )
            combined[key] = val

        validated = self.validate_params(desc.engine_id, combined or None)
        merged: dict[str, object] = dict(desc.base_kwargs)
        merged.update(validated)
        if (
            desc.supports_intervals
            and custom_intervals
            and "custom_intervals" not in merged
        ):
            merged["custom_intervals"] = custom_intervals
        return factory(**merged)


def _validate_param_value(pspec: EngineParameterSpec, value: object) -> object:
    """Validate and coerce one parameter value against its EngineParameterSpec."""
    if pspec.param_type == "bool":
        if not isinstance(value, bool):
            raise ValueError(
                f"[engine_registry] parameter {pspec.name!r} must be a boolean "
                f"(received {value!r})"
            )
        return value
    if pspec.param_type == "enum":
        if not isinstance(value, str) or value not in pspec.choices:
            raise ValueError(
                f"[engine_registry] parameter {pspec.name!r} must be one of "
                f"{pspec.choices!r} (received {value!r})"
            )
        return value
    if pspec.param_type == "int":
        if _is_bool(value) or not isinstance(value, Integral):
            raise ValueError(
                f"[engine_registry] parameter {pspec.name!r} must be an integer "
                f"(received {value!r})"
            )
        ival = int(value)
        _check_numeric_bounds(
            float(ival),
            name=pspec.name,
            min_value=pspec.min_value,
            max_value=pspec.max_value,
            strict_min=pspec.strict_min,
            strict_max=pspec.strict_max,
        )
        return ival
    # float
    if _is_bool(value) or not isinstance(value, Real):
        raise ValueError(
            f"[engine_registry] parameter {pspec.name!r} must be a finite real "
            f"(received {value!r})"
        )
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(
            f"[engine_registry] parameter {pspec.name!r} must be finite "
            f"(received {value!r})"
        )
    _check_numeric_bounds(
        fval,
        name=pspec.name,
        min_value=pspec.min_value,
        max_value=pspec.max_value,
        strict_min=pspec.strict_min,
        strict_max=pspec.strict_max,
    )
    return fval


def descriptor_to_dict(descriptor: EngineDescriptor) -> dict[str, Any]:
    """Serialize an EngineDescriptor to a strict JSON-safe dict (allow_nan=False)."""
    if not isinstance(descriptor, EngineDescriptor):
        raise TypeError(
            "[engine_registry] descriptor must be an EngineDescriptor "
            f"(received {type(descriptor).__name__})"
        )
    params_list: list[dict[str, Any]] = []
    for pspec in descriptor.parameters:
        params_list.append(
            {
                "name": pspec.name,
                "param_type": pspec.param_type,
                "default": _json_safe_value(
                    pspec.default, f"{descriptor.engine_id}.{pspec.name}.default"
                ),
                "min_value": _json_safe_value(
                    pspec.min_value,
                    f"{descriptor.engine_id}.{pspec.name}.min_value",
                ),
                "max_value": _json_safe_value(
                    pspec.max_value,
                    f"{descriptor.engine_id}.{pspec.name}.max_value",
                ),
                "strict_min": bool(pspec.strict_min),
                "strict_max": bool(pspec.strict_max),
                "choices": list(pspec.choices),
                "step": _json_safe_value(
                    pspec.step, f"{descriptor.engine_id}.{pspec.name}.step"
                ),
                "decimals": (
                    None if pspec.decimals is None else int(pspec.decimals)
                ),
                "ui_group": pspec.ui_group,
                "affects_fingerprint": bool(pspec.affects_fingerprint),
                "description": pspec.description,
                "citation": pspec.citation,
            }
        )
    base_kwargs_dict = {
        k: _json_safe_value(v, f"{descriptor.engine_id}.base_kwargs.{k}")
        for k, v in descriptor.base_kwargs
    }
    return {
        "engine_id": descriptor.engine_id,
        "display_name": descriptor.display_name,
        "family": descriptor.family,
        "engine_cls_name": descriptor.engine_cls_name,
        "base_kwargs": base_kwargs_dict,
        "supports_pruning": bool(descriptor.supports_pruning),
        "supports_surrogates": bool(descriptor.supports_surrogates),
        "supports_costs": bool(descriptor.supports_costs),
        "supports_cost_sensitive_growth": bool(
            descriptor.supports_cost_sensitive_growth
        ),
        "supports_priors": bool(descriptor.supports_priors),
        "supports_intervals": bool(descriptor.supports_intervals),
        "supports_interactive_split": bool(
            descriptor.supports_interactive_split
        ),
        "supports_multiclass": bool(descriptor.supports_multiclass),
        "supports_sample_weights": bool(descriptor.supports_sample_weights),
        "supported_target_types": list(descriptor.supported_target_types),
        "session_supported_target_types": [
            t
            for t in descriptor.supported_target_types
            if t in ("BINARY", "CATEGORICAL")
        ],
        "supported_predictor_types": list(descriptor.supported_predictor_types),
        "advanced_tabs": list(descriptor.advanced_tabs),
        "parameters": params_list,
        "citations": list(descriptor.citations),
        "icon_name": descriptor.icon_name,
    }


_DEFAULT_REGISTRY = EngineRegistry(include_builtins=True, sync_types=True)


def get_engine_descriptor(engine_id: str) -> EngineDescriptor:
    """Return the registered EngineDescriptor for engine_id."""
    return _DEFAULT_REGISTRY.get(engine_id)


def list_engine_descriptors() -> tuple[EngineDescriptor, ...]:
    """Return all registered EngineDescriptor entries in deterministic order."""
    return _DEFAULT_REGISTRY.list_descriptors()


def register_engine(
    descriptor: EngineDescriptor,
    factory: Callable[..., Any] | None = None,
    *,
    overwrite: bool = False,
) -> None:
    """Register a white-box EngineDescriptor (and optional factory) globally."""
    _DEFAULT_REGISTRY.register(descriptor, factory, overwrite=overwrite)


def unregister_engine(engine_id: str) -> None:
    """Remove a dynamically registered non-builtin engine from the global registry."""
    _DEFAULT_REGISTRY.unregister(engine_id)


def validate_engine_params(
    engine_id: str,
    params: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Validate and normalize engine parameters against the global registry."""
    return _DEFAULT_REGISTRY.validate_params(engine_id, params)


def instantiate_engine(
    engine_id: str,
    engine_params: Mapping[str, object] | None = None,
    *,
    custom_intervals: Mapping[str, tuple[float, ...]] | None = None,
    **extra_params: object,
) -> Any:
    """Validate parameters and instantiate a registered engine."""
    return _DEFAULT_REGISTRY.instantiate(
        engine_id,
        engine_params,
        custom_intervals=custom_intervals,
        **extra_params,
    )
