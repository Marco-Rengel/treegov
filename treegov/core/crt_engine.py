"""Motor C&RT (Classification and Regression Trees) - (TreeGov, treegov.core, Paso 7).

Particion binaria guiada por la reduccion de impureza, sin inferencia
estadistica (sin p-valores: SplitConfig con p_value=None, tal como exige
types.py para method="CRT").

  - Clasificacion (binaria y multiclase): impureza de Gini
        I(t) = 1 - sum_k p_k^2
  - Regresion: impureza por varianza
        I(t) = (1/n) sum_i (y_i - media)^2 = E[y^2] - E[y]^2
  - Criterio: dI = I(padre) - (n_L/N)*I(L) - (n_R/N)*I(R); se acepta solo si
    dI > min_impurity_decrease.
  - Predictor CONTINUOUS / ORDINAL: umbrales en puntos medios entre valores
    distintos consecutivos del orden natural (ORDINAL se trata como continuo
    discreto: NUNCA se fusionan categorias no adyacentes). Si el ordinal es
    simbolico (etiquetas no numericas), el corte se reporta como dos grupos
    de etiquetas (branches), porque un threshold numerico careceria de
    significado para el aplicador del modelo.
  - Predictor NOMINAL:
        K <= max_exhaustive_cardinality: exhaustivo, 2^(K-1) - 1 particiones
            (categoria 0 fija a la izquierda -> mascara por bits vectorizada).
        K > max: heuristica por tasa/media de la categoria y cortes entre
            adyacentes del orden inducido (Breiman 1984, §4).
  - Surrogate splits (Breiman 1984, §5.3): replica de la asignacion izq/der
    del primario sobre los casos NO NULOS de ambos predictores, con filtro de
    asociacion positiva agreement > majority y tope max_surrogates.

Cita canonica:
  Breiman, L., Friedman, J.H., Olshen, R.A. & Stone, C.J. (1984).
  "Classification and Regression Trees". Wadsworth & Brooks/Cole,
  Monterey, CA. (Impurezas: caps. 2-4; surrogates: §5.3.)
  Chan, T.F., Golub, G.H. & LeVeque, R.J. (1983). "Algorithms for Computing
    the Sample Variance: Analysis and Recommendations". The American
    Statistician 37(3), 242-247.
  Heeringa, S.G., West, B.T. & Berglund, P.A. (2010). Applied Survey
    Data Analysis. Chapman & Hall/CRC, seccion 5.3 (ponderacion directa por
    masa de pesos para proporciones y varianzas; sin correccion de diseno
    complejo Rao-Scott ni reescalado DEFF).

Ponderacion por muestra (Fase 3.2.c): evaluate() y best_split() admiten un
parametro keyword-only `weights` (vector paralelo a x e y, estrictamente
positivo y finito). Internamente, con weights=None el motor trabaja con un
vector local de unos, de modo que el camino es unico: los "conteos" por
clase y los suficientes (n, sum, sumsq) se acumulan ponderando por el
vector local. Gini y varianza son invariantes a escala (proporciones y
cocientes), por lo que la escala global de los pesos no afecta al corte.
SplitConfig.child_ns y parent_n siguen siendo conteos FISICOS de filas.
Con weights=None el comportamiento es identico bit a bit al pre-3.2.

Politica NaN: x con NaN se EXCLUYE del calculo del corte (C&RT puro; los
NaN se enrutan en operacion via surrogates). parent_n = casos no nulos de
(x, y), por lo que sum(child_ns) == parent_n.

Dependencias permitidas: numpy, pandas, stdlib. No se usa scipy aqui.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from numbers import Integral

import numpy as np
import pandas as pd

from .log_config import get_logger
from .types import PredictorType, SplitConfig, TargetType

__all__ = ["CrtEngine", "SurrogateSplit"]


@dataclass(frozen=True)
class SurrogateSplit:
    """Replica of a primary split assignment (Breiman et al. 1984, section 5.3).

    split           : CRT SplitConfig of the surrogate predictor; statistic and
                      impurity_gain reflect genuine gain on y over non-null rows.
    agreement       : Weighted (or unweighted when weights is None) best
                      orientation agreement max(p_LL + p_RR, p_LR + p_RL).
    majority_to_beat: Weighted (or unweighted) primary majority mass max(p_L, p_R).
    n_used          : Physical row count with both primary and surrogate non-null.
    flipped         : True if best orientation inverts left/right of primary split.
    """

    split: SplitConfig
    agreement: float
    majority_to_beat: float
    n_used: int
    flipped: bool

    @property
    def association(self) -> float:
        """Breiman (1984, section 5.3) predictive association lambda."""
        denom = 1.0 - float(self.majority_to_beat)
        if denom <= 0.0:
            return 0.0
        return (float(self.agreement) - float(self.majority_to_beat)) / denom


# ---------------------------------------------------------------------------
# kernels vectorizados de impureza (formulas explicitas, Breiman 1984)
# ---------------------------------------------------------------------------


def _gini_impurity_from_probs(p: np.ndarray) -> np.ndarray:
    """Impureza de Gini 1 - sum_k p_k^2 sin cancelacion catastrofica.

    Cita: Breiman, Friedman, Olshen & Stone (1984), caps. 2 y 4.
    Usa la identidad exacta (con m = argmax_k p_k y q = sum_{k != m} p_k):
        1 - sum_k p_k^2 = q * (2 - q) - sum_{k != m} p_k^2
    que conserva precision completa incluso cuando p_m ≈ 1 - 1e-17.
    """
    k_cls = p.shape[-1]
    idx_max = np.argmax(p, axis=-1)
    mask_other = np.arange(k_cls) != idx_max[..., None]
    p_other = np.where(mask_other, p, 0.0)
    q = p_other.sum(axis=-1)
    return np.maximum(q * (2.0 - q) - (p_other * p_other).sum(axis=-1), 0.0)


def _generalized_gini_impurity_from_probs(
    p: np.ndarray, cost_mat: np.ndarray
) -> np.ndarray:
    """Generalized Gini impurity I_{G,C}(t) = sum_{j,i} C(j, i) p(j|t) p(i|t).

    Citation: Breiman, Friedman, Olshen & Stone (1984), section 4.4.2.
    """
    return np.maximum(((p @ cost_mat) * p).sum(axis=-1), 0.0)


def _validate_generalized_gini_concavity(
    cost_mat: np.ndarray,
    logger: logging.Logger,
    context: str,
) -> None:
    """Verify concavity of Generalized Gini p^T S p on the K-class simplex (K >= 3).

    For K >= 3, f(p) = p^T S p with S = 0.5 * (C + C^T) is concave on the
    probability simplex iff P S P is negative semidefinite, where
    P = I - (1/K) 1 1^T projects onto the tangent space 1^perp.
    """
    k_cls = int(cost_mat.shape[0])
    if k_cls < 3:
        return
    sym = 0.5 * (cost_mat + cost_mat.T)
    proj = np.eye(k_cls, dtype=float) - np.full((k_cls, k_cls), 1.0 / k_cls)
    eigs = np.linalg.eigvalsh(proj @ sym @ proj)
    max_eig = float(np.max(eigs))
    if max_eig > 1e-12:
        logger.warning(
            "[%s] Generalized Gini cost_matrix is non-concave on K=%d simplex "
            "(max tangent eigenvalue=%.6g > 0); use adjust_priors_by_costs=True",
            context,
            k_cls,
            max_eig,
        )
        raise ValueError(
            f"[{context}] Generalized Gini impurity is non-concave for this "
            f"K={k_cls} cost_matrix (max tangent eigenvalue={max_eig:.6g} > 0); "
            "set adjust_priors_by_costs=True to use Breiman altered priors"
        )


def _generalized_gini_dI(
    c_l: np.ndarray,
    c_r: np.ndarray,
    i_parent: float,
    n_total: float,
    cost_mat: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generalized Gini impurity gain dI_{G,C} (Breiman et al. 1984, section 4.4.2)."""
    n_l = c_l.sum(axis=1)
    n_r = c_r.sum(axis=1)
    valid = (n_l > 0.0) & (n_r > 0.0) & np.isfinite(n_l) & np.isfinite(n_r)
    p_l = np.divide(
        c_l,
        n_l[:, None],
        out=np.zeros_like(c_l, dtype=float),
        where=n_l[:, None] > 0.0,
    )
    p_r = np.divide(
        c_r,
        n_r[:, None],
        out=np.zeros_like(c_r, dtype=float),
        where=n_r[:, None] > 0.0,
    )
    imp_l = _generalized_gini_impurity_from_probs(p_l, cost_mat)
    imp_r = _generalized_gini_impurity_from_probs(p_r, cost_mat)
    d_i = i_parent - (n_l / n_total) * imp_l - (n_r / n_total) * imp_r
    d_i = np.where(valid, d_i, -np.inf)
    return d_i, n_l, n_r


def _gini_dI(
    c_l: np.ndarray, c_r: np.ndarray, i_parent: float, n_total: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """dI(corte) = I_padre - (nL/N) I_L - (nR/N) I_R con I = 1 - sum p_k^2.

    Cita: Breiman, Friedman, Olshen & Stone (1984), caps. 2-4 (reduccion de
    impureza de Gini en C&RT).

    c_l, c_r: (P, K) conteos por clase a cada lado de P cortes candidatos.
    Devuelve (dI, nL, nR) por corte. Normaliza probabilidades p_k = c_k / n
    antes de elevar al cuadrado para evitar overflow (pesos >= 1e154) o
    underflow (pesos <= 1e-155) en c^2 / n^2. Cortes degenerados con
    nL <= 0 o nR <= 0 reciben dI = -inf (nunca NaN).
    """
    n_l = c_l.sum(axis=1)
    n_r = c_r.sum(axis=1)
    valid = (n_l > 0.0) & (n_r > 0.0) & np.isfinite(n_l) & np.isfinite(n_r)
    p_l = np.divide(
        c_l, n_l[:, None],
        out=np.zeros_like(c_l, dtype=float),
        where=n_l[:, None] > 0.0,
    )
    p_r = np.divide(
        c_r, n_r[:, None],
        out=np.zeros_like(c_r, dtype=float),
        where=n_r[:, None] > 0.0,
    )
    imp_l = _gini_impurity_from_probs(p_l)
    imp_r = _gini_impurity_from_probs(p_r)
    d_i = i_parent - (n_l / n_total) * imp_l - (n_r / n_total) * imp_r
    d_i = np.where(valid, d_i, -np.inf)
    return d_i, n_l, n_r


def _twoing_gain(
    c_l: np.ndarray, c_r: np.ndarray, n_total: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Twoing splitting criterion (Breiman, Friedman, Olshen & Stone 1984, section 4.3.2).

    Explicit white-box formula:
        Phi(s, t) = (P_L * P_R / 4) * (sum_j |p(j | t_L) - p(j | t_R)|)^2

    Degenerate cuts (W_L <= 0 or W_R <= 0) return -inf (never NaN).
    For K = 2 under empirical priors, Phi(s, t) == 0.5 * dI_Gini(s, t).
    """
    n_l = c_l.sum(axis=1)
    n_r = c_r.sum(axis=1)
    valid = (n_l > 0.0) & (n_r > 0.0) & np.isfinite(n_l) & np.isfinite(n_r)
    p_l = np.divide(
        c_l,
        n_l[:, None],
        out=np.zeros_like(c_l, dtype=float),
        where=n_l[:, None] > 0.0,
    )
    p_r = np.divide(
        c_r,
        n_r[:, None],
        out=np.zeros_like(c_r, dtype=float),
        where=n_r[:, None] > 0.0,
    )
    l1_diff = np.abs(p_l - p_r).sum(axis=1)
    phi = 0.25 * (n_l / n_total) * (n_r / n_total) * (l1_diff * l1_diff)
    phi = np.where(valid, phi, -np.inf)
    return phi, n_l, n_r


def _ordered_twoing_gain(
    c_l: np.ndarray,
    c_r: np.ndarray,
    n_total: float,
    *,
    class_order: tuple[int, ...] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Ordered Twoing splitting criterion (Breiman et al. 1984, section 4.3.3).

    Restricts superclass bipartitions to the K - 1 contiguous cumulative cuts
    along the true ascending ordinal target order c_1 < c_2 < ... < c_K:

        Phi_ord(s, t) = max_{m=1..K-1} P_L * P_R * (CDF_L(m) - CDF_R(m))^2

    When ``class_order`` is provided, class columns are permuted into true
    domain order prior to computing cumulative probabilities.
    """
    n_l = c_l.sum(axis=1)
    n_r = c_r.sum(axis=1)
    valid = (n_l > 0.0) & (n_r > 0.0) & np.isfinite(n_l) & np.isfinite(n_r)
    if class_order is not None:
        order_idx = np.asarray(class_order, dtype=np.intp)
        c_l_ord = c_l[:, order_idx]
        c_r_ord = c_r[:, order_idx]
    else:
        c_l_ord = c_l
        c_r_ord = c_r
    p_l = np.divide(
        c_l_ord,
        n_l[:, None],
        out=np.zeros_like(c_l_ord, dtype=float),
        where=n_l[:, None] > 0.0,
    )
    p_r = np.divide(
        c_r_ord,
        n_r[:, None],
        out=np.zeros_like(c_r_ord, dtype=float),
        where=n_r[:, None] > 0.0,
    )
    cdf_l = np.cumsum(p_l, axis=1)[:, :-1]
    cdf_r = np.cumsum(p_r, axis=1)[:, :-1]
    max_diff_sq = ((cdf_l - cdf_r) ** 2).max(axis=1)
    phi = (n_l / n_total) * (n_r / n_total) * max_diff_sq
    phi = np.where(valid, phi, -np.inf)
    return phi, n_l, n_r


def _var_dI(
    n_l: np.ndarray, s_l: np.ndarray, q_l: np.ndarray,
    n_r: np.ndarray, s_r: np.ndarray, q_r: np.ndarray,
    i_parent: float, n_total: float,
) -> np.ndarray:
    """dI de varianza: I = E[y_c^2] - E[y_c]^2 (clip a 0 por redondeo).

    Citas: Breiman, Friedman, Olshen & Stone (1984), cap. 8 (reduccion de
    varianza en arboles de regresion C&RT); Chan, Golub & LeVeque (1983),
    The American Statistician 37(3):242-247 (centrado previo y_c = y - media_global
    para evitar cancelacion catastrofica cuando |media| >> sigma). Cortes con
    n_l <= 0 o n_r <= 0 devuelven -inf (nunca NaN).
    """
    valid = (n_l > 0.0) & (n_r > 0.0) & np.isfinite(n_l) & np.isfinite(n_r)
    m_l = np.divide(s_l, n_l, out=np.zeros_like(s_l, dtype=float), where=n_l > 0.0)
    m_r = np.divide(s_r, n_r, out=np.zeros_like(s_r, dtype=float), where=n_r > 0.0)
    e2_l = np.divide(q_l, n_l, out=np.zeros_like(q_l, dtype=float), where=n_l > 0.0)
    e2_r = np.divide(q_r, n_r, out=np.zeros_like(q_r, dtype=float), where=n_r > 0.0)
    v_l = np.maximum(e2_l - m_l * m_l, 0.0)
    v_r = np.maximum(e2_r - m_r * m_r, 0.0)
    d_i = i_parent - (n_l / n_total) * v_l - (n_r / n_total) * v_r
    return np.where(valid, d_i, -np.inf)


def _masks_exhaustivas(k_cats: int) -> np.ndarray:
    """(2^(k-1)-1, k) bool: True = la categoria va al grupo DERECHO.

    La categoria 0 queda fija a la izquierda (elimina particiones
    complementarias duplicadas). La mascara 0...0 se excluye (derecha vacia).
    """
    m = (1 << (k_cats - 1)) - 1
    idx = np.arange(1, m + 1, dtype=np.uint64)
    bits = ((idx[:, None] >> np.arange(k_cats - 1, dtype=np.uint64)[None, :]) & 1)
    return np.concatenate(
        [np.zeros((m, 1), dtype=bool), bits.astype(bool)], axis=1
    )


class CrtEngine:
    """Motor C&RT: un predictor -> mejor corte binario (o None).

    Determinista: argsort estable, argmax con primera ocurrencia, mascaras
    ordenadas por entero ascendente y empates de surrogates por orden de spec.
    """

    def __init__(
        self,
        *,
        criterion: str = "gini",
        min_impurity_decrease: float = 1e-9,
        max_exhaustive_cardinality: int = 10,
        max_surrogates: int = 3,
        logger: logging.Logger | None = None,
    ) -> None:
        if not isinstance(criterion, str) or criterion not in (
            "gini",
            "twoing",
            "ordered_twoing",
        ):
            raise ValueError(
                "[CRT] criterion must be 'gini', 'twoing', or 'ordered_twoing' "
                f"(received {criterion!r})"
            )
        if isinstance(min_impurity_decrease, bool) or not (
            math.isfinite(float(min_impurity_decrease))
            and float(min_impurity_decrease) >= 0.0
        ):
            raise ValueError(
                "min_impurity_decrease must be float >= 0 "
                f"(received {min_impurity_decrease!r})"
            )
        if (
            isinstance(max_exhaustive_cardinality, bool)
            or not isinstance(max_exhaustive_cardinality, Integral)
            or int(max_exhaustive_cardinality) < 2
        ):
            raise ValueError(
                "max_exhaustive_cardinality must be integer >= 2 "
                f"(received {max_exhaustive_cardinality!r})"
            )
        if (
            isinstance(max_surrogates, bool)
            or not isinstance(max_surrogates, Integral)
            or int(max_surrogates) < 0
        ):
            raise ValueError(
                f"max_surrogates must be integer >= 0 (received {max_surrogates!r})"
            )
        # Store criterion privately with a read-only property so default
        # criterion='gini' preserves Phase 9.2 params_fingerprint bit-for-bit.
        self._criterion: str = criterion
        self.min_impurity_decrease = float(min_impurity_decrease)
        self.max_exhaustive_cardinality = int(max_exhaustive_cardinality)
        self.max_surrogates = int(max_surrogates)
        self._log = logger if logger is not None else get_logger("crt")

    @property
    def criterion(self) -> str:
        """Classification splitting criterion ('gini', 'twoing', 'ordered_twoing')."""
        return self._criterion

    def _fingerprint_extras(self) -> dict[str, str]:
        """Return non-default Phase 9.3 parameters for SHA-256 fingerprint inclusion."""
        if self._criterion != "gini":
            return {"criterion": self._criterion}
        return {}

    def _score_cls_splits(
        self,
        c_l: np.ndarray,
        c_r: np.ndarray,
        i_parent: float,
        w_total: float,
        local_class_order: tuple[int, ...] | None = None,
        cost_mat: np.ndarray | None = None,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Dispatch classification candidate cuts to the active criterion kernel."""
        if self._criterion == "twoing":
            return _twoing_gain(c_l, c_r, w_total)
        if self._criterion == "ordered_twoing":
            return _ordered_twoing_gain(
                c_l, c_r, w_total, class_order=local_class_order
            )
        if cost_mat is not None:
            return _generalized_gini_dI(c_l, c_r, i_parent, w_total, cost_mat)
        return _gini_dI(c_l, c_r, i_parent, w_total)

    @staticmethod
    def _resolve_local_class_order(
        classes: np.ndarray,
        class_order: Sequence[object] | None,
        predictor: str,
    ) -> tuple[int, ...] | None:
        """Map observed class codes at a node into true ordinal target order."""
        if class_order is None:
            return None
        rank_map: dict[object, int] = {}
        for pos, val in enumerate(class_order):
            key = val.item() if isinstance(val, np.generic) else val
            rank_map[key] = pos
        ranks: list[tuple[int, int]] = []
        for idx, raw_cls in enumerate(classes):
            key = raw_cls.item() if isinstance(raw_cls, np.generic) else raw_cls
            if key not in rank_map:
                raise ValueError(
                    f"[CRT|{predictor!r}] observed target class {key!r} is "
                    f"missing from class_order {tuple(class_order)!r}"
                )
            ranks.append((rank_map[key], idx))
        ranks.sort(key=lambda item: item[0])
        return tuple(idx for _, idx in ranks)

    # ------------------------------------------------------------------
    # API publica
    # ------------------------------------------------------------------

    def evaluate(
        self,
        x: pd.Series,
        y: pd.Series,
        *,
        predictor: str,
        predictor_type: PredictorType,
        target_type: TargetType,
        weights: np.ndarray | None = None,
        class_order: Sequence[object] | None = None,
        effective_priors: Sequence[float] | None = None,
        root_class_weights: Sequence[float] | None = None,
        cost_matrix: Sequence[Sequence[float]] | None = None,
        adjust_priors_by_costs: bool = False,
    ) -> SplitConfig | None:
        """Mejor corte binario de UN predictor en UN nodo (o None).

        Convencion de hijos: izquierda = x <= threshold (o branches[0]);
        derecha = el resto.

        `weights` (keyword-only, default None): vector de pesos paralelo a
        `x` e `y`; array 1D de la misma longitud, valores finitos y
        estrictamente positivos. Con weights=None el motor usa un vector
        local de unos y el comportamiento es identico al pre-3.2.
        Cita: Heeringa, West & Berglund (2010), sec. 5.3 (masa ponderada
        directa sin correccion de Rao-Scott ni DEFF).
        """
        if not isinstance(predictor_type, PredictorType):
            raise TypeError(f"invalid predictor_type: {predictor_type!r}")
        if not isinstance(target_type, TargetType):
            raise TypeError(f"invalid target_type: {target_type!r}")
        if target_type == TargetType.CONTINUOUS and self._criterion != "gini":
            raise ValueError(
                "[CRT] criterion='twoing'/'ordered_twoing' is valid only for "
                "classification targets (BINARY/CATEGORICAL)"
            )

        xs = pd.Series(x) if not isinstance(x, pd.Series) else x
        ys = pd.Series(y) if not isinstance(y, pd.Series) else y
        if len(xs) != len(ys):
            raise ValueError(
                f"[CRT|{predictor!r}] x (n={len(xs)}) e y (n={len(ys)}) "
                "deben tener la misma longitud"
            )

        # -- validacion de pesos (paralelos a x e y) --
        if weights is not None:
            try:
                w_in = np.asarray(weights, dtype=float)
            except (TypeError, ValueError) as e:
                raise ValueError(
                    f"[CRT|{predictor!r}] weights no convertible a vector "
                    f"numerico: {e}"
                ) from e
            if w_in.ndim != 1 or w_in.size != len(xs):
                raise ValueError(
                    f"[CRT|{predictor!r}] weights debe ser un vector 1D de "
                    f"longitud {len(xs)} (shape={w_in.shape})"
                )
            if not np.all(np.isfinite(w_in)):
                raise ValueError(
                    f"[CRT|{predictor!r}] weights contiene NaN o infinitos"
                )
            if np.any(w_in <= 0.0):
                raise ValueError(
                    f"[CRT|{predictor!r}] weights contiene pesos no "
                    "estrictamente positivos"
                )

        mask = (xs.notna() & ys.notna()).to_numpy()
        n_dropped = int((~mask).sum())
        xd = xs[mask]
        yd = ys[mask]
        n_total = int(len(xd))
        if n_dropped:
            self._log.info(
                "[CRT|%r] %d filas excluidas por NaN (los surrogates las enrutan)",
                predictor, n_dropped,
            )
        if n_total == 0:
            self._log.warning("[CRT|%r] 0 casos validos tras dropna", predictor)
            return None

        # -- vector local de pesos (unos si weights=None): camino interno unico --
        w = w_in[mask] if weights is not None else np.ones(n_total)
        w_total = float(w.sum())
        self._log.debug(
            "[CRT|%r] ponderacion: %s",
            predictor,
            "sin pesos" if weights is None
            else f"con pesos (suma total={w_total:.6g})",
        )

        # -- impureza del padre y estructura del target --
        continuo_y = target_type == TargetType.CONTINUOUS
        w_eff = w
        if continuo_y:
            yv = yd.to_numpy(dtype=float)
            if not np.all(np.isfinite(yv)):
                raise ValueError(f"[CRT|{predictor!r}] y contains non-finite values")
            mean = float((w * yv).sum()) / w_total
            yv_c = yv - mean
            i_parent = max(float((w * yv_c * yv_c).sum()) / w_total, 0.0)
            ydata: tuple = ("reg", yv_c, 0, i_parent, n_total, None, None)
        else:
            codes, classes = pd.factorize(yd, sort=True)
            k_classes = len(classes)
            if k_classes < 2:
                self._log.warning(
                    "[CRT|%r] constant target (K=%d): no impurity to reduce",
                    predictor, k_classes,
                )
                return None
            if (
                self._criterion == "ordered_twoing"
                and class_order is None
                and not (
                    isinstance(yd.dtype, pd.CategoricalDtype) and yd.cat.ordered
                )
                and not pd.api.types.is_numeric_dtype(yd)
            ):
                self._log.warning(
                    "[CRT|%r] ordered_twoing applied to unordered text target "
                    "without explicit class_order; using class order %r",
                    predictor,
                    tuple(classes),
                )
            local_order = (
                self._resolve_local_class_order(classes, class_order, predictor)
                if self._criterion == "ordered_twoing"
                else None
            )
            yint = codes.astype(np.int64)
            counts = np.bincount(yint, weights=w, minlength=k_classes)

            local_cost_mat: np.ndarray | None = None
            if cost_matrix is not None or effective_priors is not None:
                c_global = (
                    np.asarray(cost_matrix, dtype=float)
                    if cost_matrix is not None
                    else None
                )
                k_global = (
                    len(effective_priors)
                    if effective_priors is not None
                    else (int(c_global.shape[0]) if c_global is not None else k_classes)
                )
                local_cls_ids: list[int] = []
                for idx_c, raw_c in enumerate(classes):
                    if isinstance(raw_c, (Integral, np.integer)) and not isinstance(
                        raw_c, (bool, np.bool_)
                    ) and 0 <= int(raw_c) < k_global:
                        local_cls_ids.append(int(raw_c))
                    else:
                        local_cls_ids.append(idx_c)

                resolved_priors: np.ndarray | None = None
                if effective_priors is not None:
                    resolved_priors = np.asarray(effective_priors, dtype=float)
                elif adjust_priors_by_costs and c_global is not None:
                    emp = np.zeros(k_global, dtype=float)
                    for pos_j, cid in enumerate(local_cls_ids):
                        emp[cid] = float(counts[pos_j]) / w_total
                    row_sums = c_global.sum(axis=1)
                    if np.any(row_sums <= 0.0):
                        raise ValueError(
                            "[CRT] adjust_priors_by_costs=True requires strictly "
                            "positive cost row sums C(j) > 0"
                        )
                    alt = row_sums * emp
                    alt_sum = float(alt.sum())
                    if alt_sum > 0.0:
                        resolved_priors = alt / alt_sum

                if c_global is not None and not adjust_priors_by_costs:
                    if self._criterion in ("twoing", "ordered_twoing"):
                        raise ValueError(
                            "[CRT] non-uniform cost_matrix with "
                            f"criterion={self._criterion!r} requires "
                            "adjust_priors_by_costs=True (Breiman et al. 1984 section 4.4)"
                        )
                    _validate_generalized_gini_concavity(
                        c_global, self._log, f"CRT|{predictor!r}"
                    )
                    local_cost_mat = c_global[np.ix_(local_cls_ids, local_cls_ids)]

                if resolved_priors is not None:
                    scales = np.empty(k_classes, dtype=float)
                    for pos_j, cid in enumerate(local_cls_ids):
                        root_w = (
                            float(root_class_weights[cid])
                            if root_class_weights is not None
                            else float(counts[pos_j])
                        )
                        if root_w <= 0.0:
                            raise ValueError(
                                f"[CRT|{predictor!r}] root class weight for class "
                                f"{cid} must be > 0"
                            )
                        scales[pos_j] = float(resolved_priors[cid]) / root_w
                    w_eff = w * scales[yint]
                    eff_counts = counts * scales
                    eff_total = float(eff_counts.sum())
                    p = eff_counts / eff_total
                else:
                    p = counts / w_total
            else:
                p = counts / w_total

            if local_cost_mat is not None:
                i_parent = float(
                    _generalized_gini_impurity_from_probs(p, local_cost_mat)
                )
            else:
                i_parent = float(_gini_impurity_from_probs(p))
            ydata = (
                "cls",
                yint,
                k_classes,
                i_parent,
                n_total,
                local_order,
                local_cost_mat,
            )

        if i_parent <= 0.0:
            self._log.info("[CRT|%r] zero parent impurity -> pure node", predictor)
            return None

        # -- mejor corte segun escala del predictor --
        if predictor_type == PredictorType.NOMINAL:
            cut = self._best_subset_split(xd, ydata, predictor, w_eff)
        else:
            cut = self._best_threshold_split(xd, ydata, predictor, w_eff)

        if cut is None:
            self._log.info("[CRT|%r] no valid cut (constant or trivial)",
                           predictor)
            return None

        threshold, branches, d_imax, n_left, n_right = cut
        if d_imax <= self.min_impurity_decrease:
            self._log.info(
                "[CRT|%r] dI_max=%.6g <= min_impurity_decrease=%.6g -> no split",
                predictor, d_imax, self.min_impurity_decrease,
            )
            return None

        if continuo_y:
            stat_name = "variance_gain"
        elif self._criterion == "twoing":
            stat_name = "twoing_gain"
        elif self._criterion == "ordered_twoing":
            stat_name = "ordered_twoing_gain"
        else:
            stat_name = "gini_gain"

        config = SplitConfig(
            predictor=predictor,
            method="CRT",
            statistic=d_imax,
            statistic_name=stat_name,
            df=(),
            parent_n=n_total,
            child_ns=(int(n_left), int(n_right)),
            threshold=threshold,
            branches=branches,
            impurity_gain=d_imax,
        )
        self._log.info(
            "[CRT|%r] split: %s=%.6g form=%s n=(%d, %d)",
            predictor, config.statistic_name, d_imax,
            f"thr={threshold:.6g}" if threshold is not None else "branches",
            n_left, n_right,
        )
        return config

    def score_split(
        self,
        x: pd.Series,
        y: pd.Series,
        *,
        predictor: str,
        predictor_type: PredictorType,
        target_type: TargetType,
        threshold: float | None = None,
        branches: tuple[tuple[object, ...], ...] | None = None,
        bin_edges: tuple[float, ...] = (),
        weights: np.ndarray | None = None,
        **growth_context: object,
    ) -> SplitConfig:
        """Score an analyst-supplied binary partition with C&RT's active criterion."""
        if not isinstance(predictor_type, PredictorType):
            raise TypeError(f"invalid predictor_type: {predictor_type!r}")
        if not isinstance(target_type, TargetType):
            raise TypeError(f"invalid target_type: {target_type!r}")
        if target_type == TargetType.CONTINUOUS and self._criterion != "gini":
            raise ValueError(
                "[CRT] criterion='twoing'/'ordered_twoing' is valid only for "
                "classification targets (BINARY/CATEGORICAL)"
            )
        if bin_edges:
            raise ValueError(f"[CRT|{predictor!r}] score_split does not accept bin_edges")
        if (threshold is None) == (branches is None):
            raise ValueError(
                f"[CRT|{predictor!r}] score_split requires exactly one of "
                "threshold or branches"
            )
        if branches is not None and len(branches) != 2:
            raise ValueError(
                f"[CRT|{predictor!r}] score_split requires exactly 2 branches"
            )

        xs = pd.Series(x) if not isinstance(x, pd.Series) else x
        ys = pd.Series(y) if not isinstance(y, pd.Series) else y
        if len(xs) != len(ys):
            raise ValueError(
                f"[CRT|{predictor!r}] x (n={len(xs)}) and y (n={len(ys)}) "
                "must have the same length"
            )
        w_in: np.ndarray | None = None
        if weights is not None:
            w_in = np.asarray(weights, dtype=float)
            if w_in.ndim != 1 or w_in.size != len(xs):
                raise ValueError(
                    f"[CRT|{predictor!r}] weights must be 1D of length {len(xs)}"
                )
            if not np.all(np.isfinite(w_in)) or np.any(w_in <= 0.0):
                raise ValueError(
                    f"[CRT|{predictor!r}] weights must be finite and strictly positive"
                )

        mask = (xs.notna() & ys.notna()).to_numpy()
        xd = xs[mask]
        yd = ys[mask]
        n_total = int(len(xd))
        if n_total == 0:
            raise ValueError(f"[CRT|{predictor!r}] no valid rows to score split")
        w = w_in[mask] if w_in is not None else np.ones(n_total, dtype=float)
        w_total = float(w.sum())

        if threshold is not None:
            th_val = float(threshold)
            if not math.isfinite(th_val):
                raise ValueError(f"[CRT|{predictor!r}] threshold must be finite")
            xv = xd.to_numpy(dtype=float)
            if not np.all(np.isfinite(xv)):
                raise ValueError(f"[CRT|{predictor!r}] x contains non-finite values")
            left_mask = xv <= th_val
            right_mask = ~left_mask
            out_threshold: float | None = th_val
        else:
            left_mask = xd.isin(list(branches[0])).to_numpy()  # type: ignore[index]
            right_mask = xd.isin(list(branches[1])).to_numpy()  # type: ignore[index]
            if np.any(left_mask & right_mask) or not np.all(left_mask | right_mask):
                raise ValueError(
                    f"[CRT|{predictor!r}] branches must form an exact disjoint partition"
                )
            out_threshold = None

        n_left = int(left_mask.sum())
        n_right = int(right_mask.sum())
        if n_left <= 0 or n_right <= 0:
            raise ValueError(
                f"[CRT|{predictor!r}] both child branches must be non-empty"
            )

        continuo_y = target_type == TargetType.CONTINUOUS
        if continuo_y:
            yv = yd.to_numpy(dtype=float)
            if not np.all(np.isfinite(yv)):
                raise ValueError(f"[CRT|{predictor!r}] y contains non-finite values")
            mean = float((w * yv).sum()) / w_total
            yv_c = yv - mean
            i_parent = max(float((w * yv_c * yv_c).sum()) / w_total, 0.0)
            w_l = np.array([float(w[left_mask].sum())], dtype=float)
            w_r = np.array([float(w[right_mask].sum())], dtype=float)
            s_l = np.array([float((w[left_mask] * yv_c[left_mask]).sum())], dtype=float)
            s_r = np.array([float((w[right_mask] * yv_c[right_mask]).sum())], dtype=float)
            q_l = np.array([float((w[left_mask] * yv_c[left_mask] ** 2).sum())], dtype=float)
            q_r = np.array([float((w[right_mask] * yv_c[right_mask] ** 2).sum())], dtype=float)
            d_i = float(_var_dI(w_l, s_l, q_l, w_r, s_r, q_r, i_parent, w_total)[0])
            stat_name = "variance_gain"
        else:
            class_order = growth_context.get("class_order")
            effective_priors = growth_context.get("effective_priors")
            root_class_weights = growth_context.get("root_class_weights")
            cost_matrix = growth_context.get("cost_matrix")
            adjust_priors_by_costs = bool(
                growth_context.get("adjust_priors_by_costs", False)
            )
            codes, classes = pd.factorize(yd, sort=True)
            k_classes = len(classes)
            if k_classes < 2:
                raise ValueError(
                    f"[CRT|{predictor!r}] cannot score split on a single-class target"
                )
            local_order = (
                self._resolve_local_class_order(
                    classes, class_order, predictor  # type: ignore[arg-type]
                )
                if self._criterion == "ordered_twoing"
                else None
            )
            yint = codes.astype(np.int64)
            counts = np.bincount(yint, weights=w, minlength=k_classes)
            w_eff = w
            local_cost_mat: np.ndarray | None = None
            if cost_matrix is not None or effective_priors is not None:
                c_global = (
                    np.asarray(cost_matrix, dtype=float)
                    if cost_matrix is not None
                    else None
                )
                k_global = (
                    len(effective_priors)  # type: ignore[arg-type]
                    if effective_priors is not None
                    else (int(c_global.shape[0]) if c_global is not None else k_classes)
                )
                local_cls_ids = [
                    int(raw_c)
                    if (
                        isinstance(raw_c, (Integral, np.integer))
                        and not isinstance(raw_c, (bool, np.bool_))
                        and 0 <= int(raw_c) < k_global
                    )
                    else idx_c
                    for idx_c, raw_c in enumerate(classes)
                ]
                resolved_priors: np.ndarray | None = None
                if effective_priors is not None:
                    resolved_priors = np.asarray(effective_priors, dtype=float)
                elif adjust_priors_by_costs and c_global is not None:
                    emp = np.zeros(k_global, dtype=float)
                    for pos_j, cid in enumerate(local_cls_ids):
                        emp[cid] = float(counts[pos_j]) / w_total
                    row_sums = c_global.sum(axis=1)
                    if np.any(row_sums <= 0.0):
                        raise ValueError(
                            "[CRT] adjust_priors_by_costs=True requires strictly "
                            "positive cost row sums C(j) > 0"
                        )
                    alt = row_sums * emp
                    alt_sum = float(alt.sum())
                    if alt_sum > 0.0:
                        resolved_priors = alt / alt_sum
                if c_global is not None and not adjust_priors_by_costs:
                    if self._criterion in ("twoing", "ordered_twoing"):
                        raise ValueError(
                            "[CRT] non-uniform cost_matrix with "
                            f"criterion={self._criterion!r} requires "
                            "adjust_priors_by_costs=True"
                        )
                    _validate_generalized_gini_concavity(
                        c_global, self._log, f"CRT|{predictor!r}"
                    )
                    local_cost_mat = c_global[np.ix_(local_cls_ids, local_cls_ids)]
                if resolved_priors is not None:
                    scales = np.empty(k_classes, dtype=float)
                    for pos_j, cid in enumerate(local_cls_ids):
                        root_w = (
                            float(root_class_weights[cid])  # type: ignore[index]
                            if root_class_weights is not None
                            else float(counts[pos_j])
                        )
                        if root_w <= 0.0:
                            raise ValueError(
                                f"[CRT|{predictor!r}] root class weight for class "
                                f"{cid} must be > 0"
                            )
                        scales[pos_j] = float(resolved_priors[cid]) / root_w
                    w_eff = w * scales[yint]
                    eff_counts = counts * scales
                    eff_total = float(eff_counts.sum())
                    p = eff_counts / eff_total
                else:
                    eff_total = w_total
                    p = counts / w_total
            else:
                eff_total = w_total
                p = counts / w_total

            i_parent = (
                float(_generalized_gini_impurity_from_probs(p, local_cost_mat))
                if local_cost_mat is not None
                else float(_gini_impurity_from_probs(p))
            )
            c_l = np.bincount(
                yint[left_mask], weights=w_eff[left_mask], minlength=k_classes
            ).astype(float).reshape(1, k_classes)
            c_r = np.bincount(
                yint[right_mask], weights=w_eff[right_mask], minlength=k_classes
            ).astype(float).reshape(1, k_classes)
            d_i_arr, _, _ = self._score_cls_splits(
                c_l, c_r, i_parent, eff_total,
                local_class_order=local_order, cost_mat=local_cost_mat,
            )
            d_i = float(d_i_arr[0])
            if self._criterion == "twoing":
                stat_name = "twoing_gain"
            elif self._criterion == "ordered_twoing":
                stat_name = "ordered_twoing_gain"
            else:
                stat_name = "gini_gain"

        if -1e-12 <= d_i < 0.0:
            d_i = 0.0
        if not math.isfinite(d_i) or d_i < 0.0:
            raise ValueError(
                f"[CRT|{predictor!r}] invalid split impurity gain ({d_i!r})"
            )
        return SplitConfig(
            predictor=predictor,
            method="CRT",
            statistic=d_i,
            statistic_name=stat_name,  # type: ignore[arg-type]
            df=(),
            parent_n=n_total,
            child_ns=(n_left, n_right),
            threshold=out_threshold,
            branches=branches,  # type: ignore[arg-type]
            impurity_gain=d_i,
        )

    def best_split(
        self,
        X: pd.DataFrame,
        y: pd.Series,
        spec: dict[str, PredictorType],
        *,
        target_type: TargetType,
        weights: np.ndarray | None = None,
        class_order: Sequence[object] | None = None,
        effective_priors: Sequence[float] | None = None,
        root_class_weights: Sequence[float] | None = None,
        cost_matrix: Sequence[Sequence[float]] | None = None,
        adjust_priors_by_costs: bool = False,
    ) -> SplitConfig | None:
        """Select predictor maximizing split gain; ties break by spec order."""
        best: SplitConfig | None = None
        for nombre, ptype in spec.items():
            if nombre not in X.columns:
                raise ValueError(f"[best_split] predictor missing in X: {nombre!r}")
            cfg = self.evaluate(
                X[nombre], y, predictor=nombre, predictor_type=ptype,
                target_type=target_type, weights=weights,
                class_order=class_order,
                effective_priors=effective_priors,
                root_class_weights=root_class_weights,
                cost_matrix=cost_matrix,
                adjust_priors_by_costs=adjust_priors_by_costs,
            )
            if cfg is not None and (
                best is None or float(cfg.statistic) > float(best.statistic)
            ):
                best = cfg
        self._log.info("[best_split] winner: %r",
                       None if best is None else best.predictor)
        return best

    def surrogate_splits(
        self,
        primary: SplitConfig,
        X: pd.DataFrame,
        y: pd.Series,
        spec: dict[str, PredictorType],
        *,
        target_type: TargetType,
        weights: np.ndarray | None = None,
        class_order: Sequence[object] | None = None,
    ) -> tuple[SurrogateSplit, ...]:
        """Compute up to max_surrogates backup splits replicating the primary split.

        Follows Breiman, Friedman, Olshen & Stone (1984, section 5.3). When
        ``weights`` is provided (DEC-70), quadrant masses (W_LL, W_LR, W_RL,
        W_RR), majority_to_beat, and agreement are computed using weighted
        probability mass (strictly scale-invariant under w -> c * w for c > 0).
        When ``weights`` is None, behavior is bit-for-bit identical to unweighted
        row counts. ``SurrogateSplit.n_used`` always reports physical row count.
        """
        if primary.predictor not in X.columns:
            raise ValueError(
                f"[surrogates] predictor del primario ausente: {primary.predictor!r}"
            )
        if weights is not None:
            try:
                w_in = np.asarray(weights, dtype=float)
            except (TypeError, ValueError) as e:
                raise ValueError(
                    f"[surrogates] weights no convertible a vector "
                    f"numerico: {e}"
                ) from e
            if w_in.ndim != 1 or w_in.size != len(y):
                raise ValueError(
                    f"[surrogates] weights debe ser un vector 1D de "
                    f"longitud {len(y)} (shape={w_in.shape})"
                )
            if not np.all(np.isfinite(w_in)):
                raise ValueError(
                    "[surrogates] weights contiene NaN o infinitos"
                )
            if np.any(w_in <= 0.0):
                raise ValueError(
                    "[surrogates] weights contiene pesos no "
                    "estrictamente positivos"
                )
            self._log.debug(
                "[surrogates|%r] ponderacion: con pesos (suma total=%.6g)",
                primary.predictor, float(w_in.sum()),
            )
        xp = X[primary.predictor]
        mask_p = xp.notna().to_numpy()
        if primary.threshold is not None:
            xp_arr = xp.to_numpy(dtype=float)
            if not np.all(np.isfinite(xp_arr[mask_p])):
                raise ValueError(
                    f"[surrogates|{primary.predictor!r}] x contiene no finitos (+/-inf)"
                )
            left_p = (xp_arr <= float(primary.threshold)) & mask_p
        elif primary.branches is not None and len(primary.branches) == 2:
            izq0 = set(primary.branches[0])
            left_p = xp.isin(list(izq0)).to_numpy() & mask_p
        else:
            raise ValueError(
                "[surrogates] el primario debe tener threshold o 2 branches"
            )

        hallados: list[tuple[float, int, SurrogateSplit]] = []
        for orden, (nombre, ptype) in enumerate(spec.items()):
            if nombre == primary.predictor:
                continue
            if nombre not in X.columns:
                raise ValueError(f"[surrogates] predictor ausente en X: {nombre!r}")
            cand = X[nombre]
            if ptype != PredictorType.NOMINAL and pd.api.types.is_numeric_dtype(cand):
                cand_valid = cand.dropna().to_numpy(dtype=float)
                if cand_valid.size > 0 and not np.all(np.isfinite(cand_valid)):
                    raise ValueError(
                        f"[surrogates|{nombre!r}] x contiene no finitos (+/-inf)"
                    )
            mask = mask_p & cand.notna().to_numpy()
            n_used = int(mask.sum())
            if n_used == 0:
                self._log.debug(
                    "[surrogates|%r] sin solape no nulo con el primario", nombre
                )
                continue
            left_sub = left_p[mask]
            if weights is None:
                n_lprim = int(left_sub.sum())
                majority = max(n_lprim, n_used - n_lprim) / n_used
                w_sub: np.ndarray | None = None
            else:
                w_sub = w_in[mask]
                w_total_sub = float(w_sub.sum())
                w_lprim = float(w_sub[left_sub].sum())
                w_rprim = float(w_sub[~left_sub].sum())
                majority = max(w_lprim, w_rprim) / w_total_sub

            mejor = self._best_agreement(
                cand[mask], left_sub, ptype, nombre, weights=w_sub
            )
            if mejor is None:
                continue
            thr_c, br_c, agreement, flipped = mejor
            if agreement <= majority:
                self._log.debug(
                    "[surrogates|%r] agreement=%.6g <= majority=%.6g: rejected",
                    nombre, agreement, majority,
                )
                continue
            embebido = self._embedded_split(
                nombre, cand, y, ptype, target_type, thr_c, br_c,
                weights=weights, class_order=class_order,
            )
            if embebido is None:
                continue
            hallados.append((agreement, orden, SurrogateSplit(
                split=embebido,
                agreement=float(agreement),
                majority_to_beat=float(majority),
                n_used=n_used,
                flipped=bool(flipped),
            )))

        # mayor agreement primero; empate -> orden de spec (estable)
        hallados.sort(key=lambda t: (-t[0], t[1]))
        resultado = tuple(s for _, _, s in hallados[: self.max_surrogates])
        self._log.info(
            "[surrogates|%r] %d surrogates aceptados de %d candidatos",
            primary.predictor, len(resultado), max(len(spec) - 1, 0),
        )
        return resultado

    # ------------------------------------------------------------------
    # cortes continuos / ordinales (puntos medios entre valores distintos)
    # ------------------------------------------------------------------

    def _best_threshold_split(
        self, xd: pd.Series, ydata: tuple, predictor: str,
        weights: np.ndarray,
    ) -> tuple[float | None, tuple | None, float, int, int] | None:
        """Barrido vectorizado de puntos medios entre valores distintos.

        Ordinal simbolico: se trabaja sobre los codigos del orden natural
        (factorize sort=True) y el corte se traduce a branches de etiquetas.
        Umbral: t = v_i + (v_{i+1} - v_i)/2 (forma estable ante overflow).

        `weights`: vector local de pesos (unos si el llamador no paso
        pesos); alimenta los acumulados de la formula de dI. Los n por
        lado devueltos son CONTEOS FISICOS de filas.
        """
        etiquetas: tuple | None = None
        if pd.api.types.is_numeric_dtype(xd):
            xv = xd.to_numpy(dtype=float)
            if not np.all(np.isfinite(xv)):
                raise ValueError(f"[CRT|{predictor!r}] x contiene no finitos")
        else:
            try:
                codes, uniques = pd.factorize(xd, sort=True)
            except TypeError as e:
                raise ValueError(
                    f"[CRT|{predictor!r}] categorias no factorizables: {e}"
                ) from e
            self._require_hashable(tuple(uniques), predictor)
            xv = codes.astype(float)
            etiquetas = tuple(uniques)

        orden = np.argsort(xv, kind="mergesort")
        xs = xv[orden]
        bordes = np.flatnonzero(xs[1:] != xs[:-1])  # corte entre i y i+1
        if bordes.size == 0:
            return None  # x constante

        d_i, n_l, n_r = self._sweep_values(xs, bordes, orden, ydata, weights)
        d_i = np.where(np.isfinite(d_i), d_i, -np.inf)
        bpos = int(np.argmax(d_i))  # primer maximo -> determinista
        if not math.isfinite(float(d_i[bpos])):
            return None
        n_left = int(n_l[bpos])
        n_right = int(n_r[bpos])

        if etiquetas is None:
            v_low = float(xs[bordes[bpos]])
            v_high = float(xs[bordes[bpos] + 1])
            threshold = v_low + (v_high - v_low) / 2.0
            return threshold, None, float(d_i[bpos]), n_left, n_right

        # ordinal simbolico: codigos 0..K-1 <-> etiquetas ordenadas; el indice
        # de categoria del corte es el CODIGO del valor en el borde elegido
        codigo_corte = int(xs[bordes[bpos]])  # 0..K-2
        izq = tuple(etiquetas[: codigo_corte + 1])
        der = tuple(etiquetas[codigo_corte + 1 :])
        return None, (izq, der), float(d_i[bpos]), n_left, n_right

    def _sweep_values(
        self, xs: np.ndarray, bordes: np.ndarray, orden: np.ndarray,
        ydata: tuple, weights: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """dI de todos los bordes sobre valores ya ordenados.

        Los acumulados de la formula (conteos por clase / suficientes) se
        ponderan por `weights`; los vectores n_l / n_r devueltos son
        CONTEOS FISICOS de filas a cada lado del corte. Los acumulados
        derechos se calculan por suma acumulada inversa para evitar
        cancelacion catastrofica (total - izq) bajo ratios de peso extremos.
        """
        kind, yvals, k_cls, i_parent, n, local_order, cost_mat = ydata
        w_sorted = weights[orden]
        w_total = float(w_sorted.sum())
        n_l = (bordes + 1).astype(float)
        n_r = n - n_l
        if kind == "cls":
            y_sorted = yvals[orden]
            one_hot = (
                y_sorted[:, None] == np.arange(k_cls)[None, :]
            ).astype(np.float64)
            w_oh = one_hot * w_sorted[:, None]
            cum = np.cumsum(w_oh, axis=0)
            cum_rev = np.cumsum(w_oh[::-1], axis=0)[::-1]
            c_l = cum[bordes]
            c_r = cum_rev[bordes + 1]
            d_i, _, _ = self._score_cls_splits(
                c_l, c_r, i_parent, w_total, local_order, cost_mat=cost_mat
            )
            return d_i, n_l, n_r
        y_sorted = yvals[orden]
        wys = w_sorted * y_sorted
        wy2s = wys * y_sorted
        cumw = np.cumsum(w_sorted)
        cum1 = np.cumsum(wys)
        cum2 = np.cumsum(wy2s)
        cumw_r = np.cumsum(w_sorted[::-1])[::-1]
        cum1_r = np.cumsum(wys[::-1])[::-1]
        cum2_r = np.cumsum(wy2s[::-1])[::-1]
        d_i = _var_dI(
            cumw[bordes], cum1[bordes], cum2[bordes],
            cumw_r[bordes + 1], cum1_r[bordes + 1], cum2_r[bordes + 1],
            i_parent, w_total,
        )
        return d_i, n_l, n_r

    # ------------------------------------------------------------------
    # cortes nominales (subconjuntos)
    # ------------------------------------------------------------------

    def _best_subset_split(
        self, xd: pd.Series, ydata: tuple, predictor: str,
        weights: np.ndarray,
    ) -> tuple | None:
        """Exhaustivo (K <= max) o heuristico por tasa (K > max).

        Convencion de ramas de la heuristica (coherente con el umbral del
        continuo, izquierda = x <= t): ordenadas por tasa DESCendente y
        cortadas en el borde optimo, el tramo de TASAS ALTAS va a la
        DERECHA (branches[1]) y el de tasas bajas a la IZQUIERDA (branches[0]).

        `weights`: vector local de pesos (unos si el llamador no paso
        pesos). La matriz categoria x clase (o los suficientes) acumula
        sumas de pesos; los n por lado devueltos son CONTEOS FISICOS.
        """
        try:
            codes, uniques = pd.factorize(xd, sort=True)
        except TypeError as e:
            raise ValueError(
                f"[CRT|{predictor!r}] categorias no factorizables: {e}"
            ) from e
        labels = tuple(uniques)
        self._require_hashable(labels, predictor)
        k_cats = len(labels)
        if k_cats < 2:
            return None

        kind, yvals, k_cls, i_parent, n, local_order, cost_mat = ydata
        cnt_fis = np.bincount(codes, minlength=k_cats).astype(float)
        w_total = float(weights.sum())
        if kind == "cls":
            idx = codes.astype(np.int64) * k_cls + yvals
            counts = np.bincount(idx, weights=weights,
                                 minlength=k_cats * k_cls)
            counts = counts.reshape(k_cats, k_cls)
            tasas, aviso = self._rates_cls(counts, predictor, k_cats)
        else:
            n_i = np.bincount(codes, weights=weights, minlength=k_cats)
            s_i = np.bincount(codes, weights=weights * yvals, minlength=k_cats)
            q_i = np.bincount(codes, weights=weights * yvals * yvals,
                              minlength=k_cats)
            counts = np.column_stack([n_i, s_i, q_i])
            tasas, aviso = s_i / n_i, False

        if aviso:
            self._log.warning(
                "[CRT|%r] heurística pragmática activada; se pierde "
                "optimalidad en multiclase; considere discretizar el predictor",
                predictor,
            )

        if k_cats <= self.max_exhaustive_cardinality:
            mejor = self._subset_exhaustivo(
                counts, kind, i_parent, w_total, k_cls, local_order,
                cost_mat=cost_mat,
            )
        else:
            mejor = self._subset_por_tasa(
                counts, tasas, kind, i_parent, w_total, k_cls, local_order,
                cost_mat=cost_mat,
            )
        if mejor is None:
            return None
        mask_der, d_imax, _, _ = mejor
        izq = tuple(labels[g] for g in range(k_cats) if not mask_der[g])
        der = tuple(labels[g] for g in range(k_cats) if mask_der[g])
        n_left = int(cnt_fis[~mask_der].sum())
        n_right = int(cnt_fis[mask_der].sum())
        return None, (izq, der), float(d_imax), n_left, n_right

    def _rates_cls(
        self, counts: np.ndarray, predictor: str, k_cats: int
    ) -> tuple[np.ndarray, bool]:
        """Tasa por categoria para el orden inducido.

        Binario: tasa de la clase de interes (indice canonico 0). Multiclase:
        tasa de la clase modal global; devuelve (tasas,
        aviso_heuristica_multiclase).
        """
        totales = counts.sum(axis=0)
        k_cls = counts.shape[1]
        aviso = False
        if k_cls == 2:
            clase = 0
        else:
            clase = int(np.argmax(totales))  # clase modal global
            aviso = k_cats > self.max_exhaustive_cardinality
        n_g = counts.sum(axis=1)
        return counts[:, clase] / n_g, aviso

    def _subset_exhaustivo(
        self,
        counts: np.ndarray,
        kind: str,
        i_parent: float,
        n: float,
        k_cls: int,
        local_order: tuple[int, ...] | None = None,
        cost_mat: np.ndarray | None = None,
    ) -> tuple[np.ndarray, float, float, float] | None:
        """Evaluate all 2^(K-1)-1 binary nominal partitions in vectorized form."""
        masks = _masks_exhaustivas(counts.shape[0])  # (M, k) True = right
        mf = masks.astype(float)
        mf_left = (~masks).astype(float)
        if kind == "cls":
            c_r = mf @ counts                       # (M, K)
            c_l = mf_left @ counts
            d_i, n_l, n_r = self._score_cls_splits(
                c_l, c_r, i_parent, n, local_order, cost_mat=cost_mat
            )
        else:
            n_r = mf @ counts[:, 0]
            s_r = mf @ counts[:, 1]
            q_r = mf @ counts[:, 2]
            n_l = mf_left @ counts[:, 0]
            s_l = mf_left @ counts[:, 1]
            q_l = mf_left @ counts[:, 2]
            d_i = _var_dI(
                n_l, s_l, q_l,
                n_r, s_r, q_r,
                i_parent, n,
            )
        d_i = np.where(np.isfinite(d_i), d_i, -np.inf)
        best = int(np.argmax(d_i))  # lowest integer mask on ties
        if not math.isfinite(float(d_i[best])):
            return None
        return masks[best], float(d_i[best]), float(n_l[best]), float(n_r[best])

    def _subset_por_tasa(
        self,
        counts: np.ndarray,
        tasas: np.ndarray,
        kind: str,
        i_parent: float,
        n: float,
        k_cls: int,
        local_order: tuple[int, ...] | None = None,
        cost_mat: np.ndarray | None = None,
    ) -> tuple[np.ndarray, float, float, float] | None:
        """Order categories by descending rate/mean and scan adjacent cuts."""
        orden = np.argsort(-tasas, kind="stable")
        mask = np.zeros(counts.shape[0], dtype=bool)
        co = counts[orden]
        cum = np.cumsum(co, axis=0)
        cum_rev = np.cumsum(co[::-1], axis=0)[::-1]
        if kind == "cls":
            c_l = cum[:-1]
            c_r = cum_rev[1:]
            d_i, n_l, n_r = self._score_cls_splits(
                c_l, c_r, i_parent, n, local_order, cost_mat=cost_mat
            )
        else:
            n_l = cum[:-1, 0]
            s_l = cum[:-1, 1]
            q_l = cum[:-1, 2]
            n_r = cum_rev[1:, 0]
            s_r = cum_rev[1:, 1]
            q_r = cum_rev[1:, 2]
            d_i = _var_dI(
                n_l, s_l, q_l,
                n_r, s_r, q_r,
                i_parent, n,
            )
        d_i = np.where(np.isfinite(d_i), d_i, -np.inf)
        bpos = int(np.argmax(d_i))
        if not math.isfinite(float(d_i[bpos])):
            return None
        mask[orden[: bpos + 1]] = True
        return mask, float(d_i[bpos]), float(n_l[bpos]), float(n_r[bpos])

    # ------------------------------------------------------------------
    # surrogates: agreement contra la asignacion del primario
    # ------------------------------------------------------------------

    def _best_agreement(
        self,
        cand: pd.Series,
        left_sub: np.ndarray,
        ptype: PredictorType,
        nombre: str,
        *,
        weights: np.ndarray | None = None,
    ) -> tuple | None:
        """Return (threshold|None, branches|None, agreement, flipped) for best surrogate cut.

        When ``weights`` is provided (DEC-70), computes quadrant masses via
        forward/reverse cumulative sums (continuous/ordinal) or direct mask
        products (nominal) to preserve exact mass conservation and scale
        invariance without catastrophic cancellation. When ``weights`` is None,
        executes the exact unweighted row-count calculation.
        """
        n_used = left_sub.size
        l_total = int(left_sub.sum())
        if ptype == PredictorType.NOMINAL:
            try:
                codes, uniques = pd.factorize(cand, sort=True)
            except TypeError as e:
                raise ValueError(
                    f"[surrogates|{nombre}] categories cannot be factorized: {e}"
                ) from e
            labels = tuple(uniques)
            self._require_hashable(labels, nombre)
            k_cats = len(labels)
            if k_cats < 2:
                return None
            if weights is None:
                n_g = np.bincount(codes, minlength=k_cats).astype(float)
                l_g = np.bincount(codes, weights=left_sub.astype(float),
                                  minlength=k_cats)
                mejor = self._agreement_nominal(
                    k_cats, n_g, l_g, l_total, n_used
                )
            else:
                w_total = float(weights.sum())
                w_g = np.bincount(codes, weights=weights, minlength=k_cats)
                w_lg = np.bincount(
                    codes,
                    weights=np.where(left_sub, weights, 0.0),
                    minlength=k_cats,
                )
                w_rg = np.bincount(
                    codes,
                    weights=np.where(left_sub, 0.0, weights),
                    minlength=k_cats,
                )
                mejor = self._agreement_nominal_weighted(
                    k_cats, w_g, w_lg, w_rg, w_total
                )
            if mejor is None:
                return None
            mask_der, agreement, flipped = mejor
            izq = tuple(labels[g] for g in range(k_cats) if not mask_der[g])
            der = tuple(labels[g] for g in range(k_cats) if mask_der[g])
            return None, (izq, der), agreement, flipped

        # continuo / ordinal (symbolic -> integer codes and branches)
        etiquetas: tuple | None = None
        if pd.api.types.is_numeric_dtype(cand):
            xv = cand.to_numpy(dtype=float)
            if not np.all(np.isfinite(xv)):
                raise ValueError(
                    f"[surrogates|{nombre!r}] x contains non-finite values (+/-inf)"
                )
        else:
            try:
                codes, uniques = pd.factorize(cand, sort=True)
            except TypeError as e:
                raise ValueError(
                    f"[surrogates|{nombre}] categories cannot be factorized: {e}"
                ) from e
            self._require_hashable(tuple(uniques), nombre)
            xv = codes.astype(float)
            etiquetas = tuple(uniques)
        orden = np.argsort(xv, kind="mergesort")
        xs = xv[orden]
        left_ord = left_sub[orden]
        bordes = np.flatnonzero(xs[1:] != xs[:-1])
        if bordes.size == 0:
            return None

        if weights is None:
            # 2x2 quadrants: primary (P_L/P_R) x candidate (C_L=left, C_R=right).
            # Conservation identity: q_ll + q_lr + q_rl + q_rr == n_used.
            cum_l = np.cumsum(left_ord.astype(float))
            n_izq = (bordes + 1).astype(float)        # |C_L|
            q_ll = cum_l[bordes]                      # |P_L ∩ C_L|
            q_rl = n_izq - q_ll                       # |P_R ∩ C_L|
            q_lr = l_total - q_ll                     # |P_L ∩ C_R|
            q_rr = (n_used - l_total) - q_rl          # |P_R ∩ C_R|
            same = q_ll + q_rr
            flip = q_lr + q_rl
            agr = np.maximum(same, flip)
            bpos = int(np.argmax(agr))
            flipped = bool(flip[bpos] > same[bpos])
            agreement = float(agr[bpos]) / n_used
        else:
            # Weighted 2x2 quadrant masses via forward (C_L) and reverse (C_R)
            # cumulative sums, avoiding catastrophic subtraction cancellation.
            w_ord = weights[orden]
            w_total = float(w_ord.sum())
            wl_ord = np.where(left_ord, w_ord, 0.0)
            wr_ord = np.where(left_ord, 0.0, w_ord)
            w_ll = np.cumsum(wl_ord)[bordes]
            w_rl = np.cumsum(wr_ord)[bordes]
            w_lr = np.cumsum(wl_ord[::-1])[::-1][bordes + 1]
            w_rr = np.cumsum(wr_ord[::-1])[::-1][bordes + 1]
            same = w_ll + w_rr
            flip = w_lr + w_rl
            agr = np.maximum(same, flip)
            bpos = int(np.argmax(agr))
            flipped = bool(flip[bpos] > same[bpos])
            agreement = float(agr[bpos]) / w_total

        if etiquetas is None:
            v_low = float(xs[bordes[bpos]])
            v_high = float(xs[bordes[bpos] + 1])
            return v_low + (v_high - v_low) / 2.0, None, agreement, flipped
        codigo_corte = int(xs[bordes[bpos]])  # 0..K-2
        return (None,
                (tuple(etiquetas[: codigo_corte + 1]),
                 tuple(etiquetas[codigo_corte + 1 :])),
                agreement, flipped)

    def _agreement_nominal_weighted(
        self,
        k_cats: int,
        w_g: np.ndarray,
        w_lg: np.ndarray,
        w_rg: np.ndarray,
        w_total: float,
    ) -> tuple[np.ndarray, float, bool] | None:
        """Weighted nominal surrogate agreement without subtraction cancellation (DEC-70)."""
        if k_cats <= self.max_exhaustive_cardinality:
            masks = _masks_exhaustivas(k_cats)
            mf_r = masks.astype(float)
            mf_l = (~masks).astype(float)
            w_ll = mf_l @ w_lg
            w_rl = mf_l @ w_rg
            w_lr = mf_r @ w_lg
            w_rr = mf_r @ w_rg
            same = w_ll + w_rr
            flip = w_lr + w_rl
            agr = np.maximum(same, flip)
            best = int(np.argmax(agr))
            return (
                masks[best],
                float(agr[best]) / w_total,
                bool(flip[best] > same[best]),
            )

        rates = np.divide(
            w_lg, w_g, out=np.zeros_like(w_lg, dtype=float), where=w_g > 0.0
        )
        orden = np.argsort(-rates, kind="stable")
        mejor: tuple[float, int, bool] | None = None
        acum_mask = np.zeros(k_cats, dtype=bool)
        for b in range(k_cats - 1):
            acum_mask[orden[b]] = True
            mf_r = acum_mask.astype(float)
            mf_l = (~acum_mask).astype(float)
            same = float(mf_l @ w_lg) + float(mf_r @ w_rg)
            flip = float(mf_r @ w_lg) + float(mf_l @ w_rg)
            agr = max(same, flip)
            if mejor is None or agr > mejor[0]:
                mejor = (agr, b, flip > same)
        if mejor is None:
            raise RuntimeError(
                "[CRT] weighted nominal surrogate agreement produced no candidate split"
            )
        agr, b, flipped = mejor
        mask = np.zeros(k_cats, dtype=bool)
        mask[orden[: b + 1]] = True
        return mask, agr / w_total, flipped

    def _agreement_nominal(
        self, k_cats: int, n_g: np.ndarray, l_g: np.ndarray,
        l_total: int, n_used: int,
    ) -> tuple[np.ndarray, float, bool] | None:
        """Agreement por particion binaria del nominal (exhaustivo K<=10,
        orden por tasa si K>10; aqui el objetivo es BINARIO por construccion,
        luego la heuristica por tasa es la exacta de Breiman 1984, §4)."""
        def _metricas(mask_der: np.ndarray) -> tuple[float, float]:
            # mascara True = grupo DERECHO del candidato (C_R).
            # cuadrantes: q_ll + q_lr + q_rl + q_rr == n_used (obligatorio)
            mf = mask_der.astype(float)
            n_der = float(mf @ n_g)                 # |C_R|
            q_lr = float(mf @ l_g)                  # |P_L ∩ C_R|
            q_rr = n_der - q_lr                     # |P_R ∩ C_R|
            q_ll = l_total - q_lr                   # |P_L ∩ C_L|
            q_rl = (n_used - n_der) - q_ll          # |P_R ∩ C_L|
            same = q_ll + q_rr
            flip = q_lr + q_rl
            return same, flip

        if k_cats <= self.max_exhaustive_cardinality:
            masks = _masks_exhaustivas(k_cats)
            mf = masks.astype(float)
            n_der = mf @ n_g                        # (M,) |C_R|
            q_lr = mf @ l_g                         # (M,) |P_L ∩ C_R|
            q_rr = n_der - q_lr                     # |P_R ∩ C_R|
            q_ll = l_total - q_lr                   # |P_L ∩ C_L|
            q_rl = (n_used - n_der) - q_ll          # |P_R ∩ C_L|
            same = q_ll + q_rr
            flip = q_lr + q_rl
            agr = np.maximum(same, flip)
            best = int(np.argmax(agr))
            return masks[best], float(agr[best]) / n_used, bool(flip[best] > same[best])

        tasas = l_g / n_g  # tasa de "cayo a la izquierda del primario"
        orden = np.argsort(-tasas, kind="stable")
        mejor: tuple[float, int, bool] | None = None
        acum_mask = np.zeros(k_cats, dtype=bool)
        for b in range(k_cats - 1):
            acum_mask[orden[b]] = True
            same, flip = _metricas(acum_mask)
            agr = max(same, flip)
            if mejor is None or agr > mejor[0]:
                mejor = (agr, b, flip > same)
        if mejor is None:
            raise RuntimeError(
                "[CRT] nominal surrogate agreement produced no candidate split"
            )
        agr, b, flipped = mejor
        mask = np.zeros(k_cats, dtype=bool)
        mask[orden[: b + 1]] = True
        return mask, agr / n_used, flipped

    # ------------------------------------------------------------------
    # SplitConfig embebido de un surrogate (ganancia genuina sobre y)
    # ------------------------------------------------------------------

    def _embedded_split(
        self,
        nombre: str,
        cand: pd.Series,
        y: pd.Series,
        ptype: PredictorType,
        target_type: TargetType,
        threshold: float | None,
        branches: tuple | None,
        weights: np.ndarray | None = None,
        class_order: Sequence[object] | None = None,
    ) -> SplitConfig | None:
        """SplitConfig CRT del surrogate: el MISMO corte fisico detectado por
        agreement, evaluado sobre y real en los casos no nulos del surrogate
        (statistic = impurity_gain genuino).

        `weights` (keyword-only, default None): vector de pesos paralelo a
        las filas originales de `cand` / `y`; se enmascara con el mismo
        dropna conjunto. La ganancia se calcula con pesos (medias,
        varianzas y proporciones ponderadas); `child_ns` sigue siendo el
        conteo FISICO de filas a cada lado. Con weights=None el
        comportamiento es identico al pre-3.2.
        Cita: Heeringa, West & Berglund (2010), sec. 5.3 (masa ponderada
        directa sin correccion de Rao-Scott ni DEFF).
        """
        ys = y if isinstance(y, pd.Series) else pd.Series(y)
        mask = (cand.notna() & ys.notna()).to_numpy()
        xd = cand[mask]
        yd = ys[mask]
        n = int(len(xd))
        if n == 0:
            return None
        # vector local de pesos (unos si weights=None)
        if weights is not None:
            w = np.asarray(weights, dtype=float)[mask]
        else:
            w = np.ones(n)
        w_total = float(w.sum())
        if threshold is not None:
            izq = xd.to_numpy(dtype=float) <= float(threshold)
        else:
            izq = xd.isin(list(branches[0])).to_numpy()  # type: ignore[index]
        n_l = int(izq.sum())
        n_r = n - n_l
        if n_l == 0 or n_r == 0:
            return None

        continuo_y = target_type == TargetType.CONTINUOUS
        if continuo_y:
            yv = yd.to_numpy(dtype=float)
            if not np.all(np.isfinite(yv)):
                raise ValueError(f"[surrogates|{nombre!r}] y contiene no finitos")
            mean = float((w * yv).sum()) / w_total
            yv_c = yv - mean
            i_parent = max(float((w * yv_c * yv_c).sum()) / w_total, 0.0)
            wl, wr = w[izq], w[~izq]
            yl, yr = yv_c[izq], yv_c[~izq]
            d_i = float(_var_dI(
                np.array([float(wl.sum())]),
                np.array([float((wl * yl).sum())]),
                np.array([float((wl * yl * yl).sum())]),
                np.array([float(wr.sum())]),
                np.array([float((wr * yr).sum())]),
                np.array([float((wr * yr * yr).sum())]),
                i_parent, w_total,
            )[0])
            stat_name: str = "variance_gain"
        else:
            codes, classes = pd.factorize(yd, sort=True)
            k_cls = len(classes)
            if k_cls < 2:
                return None
            counts = np.bincount(codes, weights=w, minlength=k_cls)
            p = counts / w_total
            i_parent = float(_gini_impurity_from_probs(p))
            local_order = (
                self._resolve_local_class_order(classes, class_order, nombre)
                if self._criterion == "ordered_twoing"
                else None
            )
            c_l = np.bincount(
                codes[izq], weights=w[izq], minlength=k_cls
            )[None, :]
            c_r = np.bincount(
                codes[~izq], weights=w[~izq], minlength=k_cls
            )[None, :]
            d_i = float(
                self._score_cls_splits(
                    c_l, c_r, i_parent, w_total, local_order
                )[0][0]
            )
            if self._criterion == "twoing":
                stat_name = "twoing_gain"
            elif self._criterion == "ordered_twoing":
                stat_name = "ordered_twoing_gain"
            else:
                stat_name = "gini_gain"

        if not math.isfinite(d_i):
            return None
        d_i = max(d_i, 0.0)
        return SplitConfig(
            predictor=nombre,
            method="CRT",
            statistic=d_i,
            statistic_name=stat_name,
            df=(),
            parent_n=n,
            child_ns=(n_l, n_r),
            threshold=threshold,
            branches=branches,
            impurity_gain=d_i,
        )

    # ------------------------------------------------------------------
    # utilidades
    # ------------------------------------------------------------------

    @staticmethod
    def _require_hashable(labels: tuple, predictor: str) -> None:
        for v in labels:
            try:
                hash(v)
            except TypeError:
                raise ValueError(
                    f"[CRT|{predictor!r}] categoria no hashable {v!r}: "
                    "no admitida en branches de SplitConfig"
                ) from None
