"""Contrato comun entre motores de particion (DecisionTree_Modeler, Fase 0).

Lenguaje compartido de treegov.core (y futuro treegov.gui): enums de dominio y
el dataclass inmutable SplitConfig, evidencia auditable (MRM) de cada particion
candidata emitida por CHAID / CHAID Exhaustivo / C&RT / QUEST.

Pureza: SOLO stdlib. Prohibido numpy/pandas/scipy/PySide6 aqui dentro.
"""

from __future__ import annotations

import math
from collections.abc import Hashable
from dataclasses import dataclass
from enum import Enum, auto
from numbers import Integral, Real
from typing import Literal

__all__ = [
    "TargetType",
    "PredictorType",
    "CutKind",
    "MethodName",
    "StatisticName",
    "SplitConfig",
    "SurrogateRule",
    "GovernanceMode",
    "is_allowed_method",
    "register_method_name",
    "unregister_method_name",
]


class TargetType(Enum):
    """Naturaleza de la variable objetivo."""

    BINARY = auto()       # dos clases (p. ej. default 0/1)
    CATEGORICAL = auto()  # 3+ clases sin continuidad
    CONTINUOUS = auto()   # numerica (F-test en CHAID, varianza en C&RT)


class PredictorType(Enum):
    """Naturaleza del predictor; fija la regla de fusion y el multiplicador de Kass."""

    CONTINUOUS = auto()  # numerico -> busqueda de umbral (C&RT/QUEST)
    ORDINAL = auto()     # orden intrinseco: fusiones solo entre adyacentes; Kass = C(c-1, r-1)
    NOMINAL = auto()     # sin orden: cualquier par fusionable; Kass = S(c, r) Stirling 2da especie


class CutKind(Enum):
    """Forma geometrica del corte (derivado, no rol: 'surrogate' no es un kind)."""

    THRESHOLD = auto()        # continuo: x <= t / x > t
    CATEGORY_GROUPS = auto()  # categorico: pertenencia a rama por grupos de categorias


class GovernanceMode(Enum):
    """Modo de gobernanza de la PD por hoja (TreeGov, Fase 2.1).

    BANKING (defecto): estimador de Jeffreys (Jeffreys 1946) + PD Floor
        prudencial IRB (BCBS CRE 32.4: >= 0.0005 / 5 bps para exposiciones
        no soberanas), trazabilidad MRM bajo SR 11-7 / OCC 2011-12.
        Nota de separacion contable: el piso prudencial BCBS CRE 32.4 es
        distinto de las PD puntuales sin sesgo (PIT) exigidas para provisiones
        bajo IFRS 9 §5.5 / Apendice A (ver treegov/core/ecl.py y
        docs/methodology.md §6.3 y §9).
    RESEARCH: PD empirica cruda (k/n), sin suavizado bayesiano ni floor,
        para dominios no bancarios (salud, ciencias sociales, marketing)
        donde la restriccion regulatoria no aplica.
    """

    BANKING = auto()
    RESEARCH = auto()


MethodName = Literal["CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST"]
_ALLOWED_METHODS: frozenset[str] = frozenset({"CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST"})
_REGISTERED_METHODS: set[str] = set()


def register_method_name(method: str) -> None:
    """Register an additional white-box engine_id accepted by SplitConfig (DEC-66)."""
    if (
        not isinstance(method, str)
        or not method.strip()
        or method != method.strip().upper()
    ):
        raise ValueError(
            f"[types] method name must be a non-empty uppercase string: {method!r}"
        )
    _REGISTERED_METHODS.add(method)


def unregister_method_name(method: str) -> None:
    """Remove a dynamically registered engine_id (built-in methods remain allowed)."""
    _REGISTERED_METHODS.discard(method)


def is_allowed_method(method: object) -> bool:
    """Return True if method is a built-in or registered white-box engine_id."""
    return isinstance(method, str) and (
        method in _ALLOWED_METHODS or method in _REGISTERED_METHODS
    )


StatisticName = Literal[
    "chi2",
    "g2",
    "f",
    "gini_gain",
    "twoing_gain",
    "ordered_twoing_gain",
    "variance_gain",
]
# Expected degrees-of-freedom arity per statistic:
# chi2 / g2 -> (df,); F -> (df1, df2); impurity gains -> ()
_DF_LEN: dict[str, int] = {
    "chi2": 1,
    "g2": 1,
    "f": 2,
    "gini_gain": 0,
    "twoing_gain": 0,
    "ordered_twoing_gain": 0,
    "variance_gain": 0,
}

_EPS: float = 1e-12


def _fmt(x: float) -> str:
    """Formato compacto para el repr de auditoria."""
    return format(x, ".6g")


@dataclass(frozen=True, repr=False)
class SplitConfig:
    """Particion candidata sobre UN predictor, en UN nodo. Inmutable y hashable.

    Evidencia auditable inmutable conforme a principios MRM (SR 11-7 /
    OCC 2011-12) sobre el contrato comun de los motores (Kass 1980;
    Biggs et al. 1991; Breiman et al. 1984; Loh & Shih 1997). Los nodos
    resultantes se integran con gobernanza prudencial (BCBS CRE 32.4) o
    separacion contable (IFRS 9 §5.5 / Apendice A) en las capas superiores.

    Invariantes verificados en __post_init__ (solo lee y lanza; nunca asigna):
      - exactamente uno de threshold / branches esta definido;
      - coherencia metodo <-> statistic_name <-> campos estadisticos;
      - branches = particion real (grupos no vacios, categorias hashables y disjuntas);
      - len(child_ns) == nº de ramas; sum(child_ns) <= parent_n.
    """

    predictor: str
    method: MethodName
    statistic: float
    statistic_name: StatisticName
    df: tuple[int, ...]
    parent_n: int
    child_ns: tuple[int, ...]
    p_value: float | None = None
    p_value_adjusted: float | None = None
    bonferroni_multiplier: int | None = None
    n_merges: int | None = None
    threshold: float | None = None
    branches: tuple[tuple[Hashable, ...], ...] | None = None
    impurity_gain: float | None = None
    # Fase 3.10.b (H14): cortes del binning automatico de predictores
    # continuos en CHAID (11 bins por cuantiles 1/11..10/11; ver
    # 3.10.b_design_chaid_binning.md §4.2). () = split categorico clasico.
    bin_edges: tuple[float, ...] = ()

    # ---------------- validaciones estructurales ----------------

    def __post_init__(self) -> None:
        r = self._require

        r(is_allowed_method(self.method),
          f"unknown method: {self.method!r} "
          f"(valid: {sorted(_ALLOWED_METHODS | _REGISTERED_METHODS)})")
        r(self.statistic_name in _DF_LEN,
          f"unknown statistic_name: {self.statistic_name!r}")

        head = f"[{self.method}|{self.predictor!r}]"

        if isinstance(self.method, str) and self.method.startswith("CHAID"):
            r(self.statistic_name in ("chi2", "g2", "f"),
              f"{head} CHAID uses chi2, g2, or f, not {self.statistic_name!r}")
            r(self.p_value is not None, f"{head} CHAID requires p_value")
            r(self.p_value_adjusted is not None, f"{head} CHAID requires p_value_adjusted")
            r(self.bonferroni_multiplier is not None, f"{head} CHAID requires bonferroni_multiplier")
            r(self.n_merges is not None, f"{head} CHAID requires n_merges")
            r(self.impurity_gain is None, f"{head} CHAID cannot carry impurity_gain")
            r(self.threshold is None, f"{head} CHAID splits by branches, not threshold")
            r(self.branches is not None, f"{head} CHAID requires branches")
        elif self.method == "CRT":
            r(
                self.statistic_name in (
                    "gini_gain",
                    "twoing_gain",
                    "ordered_twoing_gain",
                    "variance_gain",
                ),
                f"{head} CRT uses gini_gain, twoing_gain, ordered_twoing_gain, "
                f"or variance_gain, not {self.statistic_name!r}",
            )
            r(self.impurity_gain is not None, f"{head} CRT requires impurity_gain")
            r(self.p_value is None and self.p_value_adjusted is None,
              f"{head} CRT does not admit p-values")
            r(self.bonferroni_multiplier is None and self.n_merges is None,
              f"{head} CRT does not admit merge/Bonferroni fields")
        elif self.method == "QUEST":
            r(self.statistic_name in ("chi2", "f"),
              f"{head} QUEST reports selection statistic (chi2 or f)")
            r(self.impurity_gain is None, f"{head} QUEST does not use impurity_gain")

        # --- estadistico y grados de libertad ---
        stat = float(self.statistic)
        r(math.isfinite(stat), f"{head} statistic no finito: {self.statistic!r}")
        r(stat > -_EPS, f"{head} statistic negativo: {stat}")
        r(len(self.df) == _DF_LEN[self.statistic_name],
          f"{head} df={self.df} incompatible con {self.statistic_name} "
          f"(esperados {_DF_LEN[self.statistic_name]} grados de libertad)")
        r(all(isinstance(d, Integral) and d > 0 for d in self.df),
          f"{head} df debe contener enteros > 0: {self.df!r}")

        # --- p-valores y Bonferroni ---
        for nombre, p in (("p_value", self.p_value),
                          ("p_value_adjusted", self.p_value_adjusted)):
            if p is not None:
                pv = float(p)
                r(math.isfinite(pv) and -_EPS <= pv <= 1.0 + _EPS,
                  f"{head} {nombre} fuera de [0, 1]: {p!r}")
        if self.p_value is not None and self.p_value_adjusted is not None:
            r(float(self.p_value_adjusted) >= float(self.p_value) - _EPS,
              f"{head} p_value_adjusted ({self.p_value_adjusted}) < p_value "
              f"({self.p_value}): Bonferroni nunca reduce el p-valor")

        if self.bonferroni_multiplier is not None:
            r(isinstance(self.bonferroni_multiplier, Integral)
              and self.bonferroni_multiplier >= 1,
              f"{head} bonferroni_multiplier debe ser entero >= 1: "
              f"{self.bonferroni_multiplier!r}")
        if self.n_merges is not None:
            r(isinstance(self.n_merges, Integral) and self.n_merges >= 0,
              f"{head} n_merges debe ser entero >= 0: {self.n_merges!r}")
        if self.impurity_gain is not None:
            ig = float(self.impurity_gain)
            r(math.isfinite(ig) and ig > -_EPS,
              f"{head} invalid impurity_gain: {self.impurity_gain!r}")
            if self.statistic_name in (
                "gini_gain",
                "twoing_gain",
                "ordered_twoing_gain",
                "variance_gain",
            ):
                r(abs(ig - stat) <= 1e-9,
                  f"{head} impurity_gain ({ig}) must match statistic ({stat})")

        # --- forma geometrica: exactamente uno de threshold / branches ---
        r((self.threshold is None) != (self.branches is None),
          f"{head} exactamente uno de threshold/branches debe estar definido "
          f"(threshold={self.threshold!r}, branches={'definido' if self.branches is not None else None})")

        if self.threshold is not None:
            th = float(self.threshold)
            r(math.isfinite(th), f"{head} threshold no finito: {self.threshold!r}")

        if self.branches is not None:
            r(len(self.branches) >= 2,
              f"{head} branches debe tener >= 2 ramas: {len(self.branches)}")
            for i, grupo in enumerate(self.branches):
                r(len(grupo) > 0, f"{head} rama {i} vacia")
                for v in grupo:
                    try:
                        hash(v)
                    except TypeError:
                        raise ValueError(
                            f"{head} categoria no hashable {v!r} en rama {i} "
                            f"(un SplitConfig debe ser hashable)") from None
            cats = [v for g in self.branches for v in g]
            r(len(set(cats)) == len(cats),
              f"{head} categorias duplicadas entre ramas (no es una particion)")

        # --- coherencia de tamanios ---
        r(isinstance(self.parent_n, Integral) and self.parent_n > 0,
          f"{head} parent_n debe ser entero > 0: {self.parent_n!r}")
        r(len(self.child_ns) >= 2, f"{head} child_ns debe tener >= 2 hijos")
        r(all(isinstance(c, Integral) and c > 0 for c in self.child_ns),
          f"{head} child_ns debe contener enteros > 0: {self.child_ns!r}")
        expected_k = len(self.branches) if self.branches is not None else 2
        r(len(self.child_ns) == expected_k,
          f"{head} len(child_ns)={len(self.child_ns)} != nº ramas={expected_k}")
        r(sum(int(c) for c in self.child_ns) <= int(self.parent_n),
          f"{head} sum(child_ns)={sum(self.child_ns)} excede parent_n={self.parent_n}")

        # --- bin_edges: binning automatico de continuas (Fase 3.10.b) ---
        r(isinstance(self.bin_edges, tuple),
          f"{head} bin_edges debe ser tuple: {type(self.bin_edges).__name__!r}")
        es: list[float] = []
        for e in self.bin_edges:
            r(isinstance(e, Real) and not isinstance(e, bool),
              f"{head} bin_edges debe contener reales: {e!r}")
            fe = float(e)
            r(math.isfinite(fe), f"{head} bin_edges no finito: {e!r}")
            es.append(fe)
        r(all(es[i] < es[i + 1] for i in range(len(es) - 1)),
          f"{head} bin_edges debe ser estrictamente creciente: {self.bin_edges!r}")
        if self.bin_edges:
            r(isinstance(self.method, str) and self.method.startswith("CHAID"),
              f"{head} bin_edges solo aplica a CHAID (binning de continuas)")
            r(self.branches is not None,
              f"{head} bin_edges exige branches (routing por rangos)")

    @staticmethod
    def _require(cond: bool, msg: str) -> None:
        if not cond:
            raise ValueError(msg)

    # ---------------- derivados y representacion ----------------

    @property
    def cut_kind(self) -> CutKind:
        """THRESHOLD si hay umbral; CATEGORY_GROUPS si hay grupos de categorias."""
        return CutKind.THRESHOLD if self.threshold is not None else CutKind.CATEGORY_GROUPS

    def __repr__(self) -> str:
        partes: list[str] = [f"SplitConfig[{self.method}] {self.predictor!r}"]
        partes.append(f"{self.statistic_name}={_fmt(float(self.statistic))}")
        if self.df:
            partes.append(f"df={self.df}")
        if self.p_value is not None:
            partes.append(f"p={_fmt(float(self.p_value))}")
        if self.p_value_adjusted is not None:
            partes.append(f"p_adj={_fmt(float(self.p_value_adjusted))}")
        if self.bonferroni_multiplier is not None:
            partes.append(f"M={self.bonferroni_multiplier}")
        if self.n_merges:
            partes.append(f"merges={self.n_merges}")
        if self.threshold is not None:
            partes.append(f"thr={_fmt(float(self.threshold))}")
        if self.branches is not None:
            partes.append(f"groups={len(self.branches)}")
        partes.append(f"n={self.parent_n}")
        partes.append(f"children={self.child_ns}")
        return " ".join(partes)


@dataclass(frozen=True)
class SurrogateRule:
    """Immutable surrogate split rule persisted on an internal TreeNode (DEC-53).

    Captures a backup binary split replicating the primary split assignment per
    Breiman, Friedman, Olshen & Stone (1984, section 5.3). Stored additively on
    ``TreeNode.surrogates`` without altering ``TreeModel.params_fingerprint``.
    """

    split: SplitConfig
    agreement: float
    majority_agreement: float
    n_used: int
    invert: bool

    def __post_init__(self) -> None:
        if not isinstance(self.split, SplitConfig):
            raise ValueError(
                f"[SurrogateRule] split must be a SplitConfig "
                f"(got {type(self.split).__name__})"
            )
        for field_name, val in (
            ("agreement", self.agreement),
            ("majority_agreement", self.majority_agreement),
        ):
            if isinstance(val, bool) or not isinstance(val, Real):
                raise ValueError(
                    f"[SurrogateRule] {field_name} must be a finite real in [0, 1]: {val!r}"
                )
            fval = float(val)
            if not math.isfinite(fval) or not (-_EPS <= fval <= 1.0 + _EPS):
                raise ValueError(
                    f"[SurrogateRule] {field_name} out of [0, 1]: {val!r}"
                )
        if (
            isinstance(self.n_used, bool)
            or not isinstance(self.n_used, Integral)
            or int(self.n_used) <= 0
        ):
            raise ValueError(
                f"[SurrogateRule] n_used must be an integer > 0: {self.n_used!r}"
            )
        if not isinstance(self.invert, bool):
            raise ValueError(
                f"[SurrogateRule] invert must be a boolean: {self.invert!r}"
            )
