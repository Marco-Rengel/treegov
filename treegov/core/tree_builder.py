"""Recursive decision-tree builder (TreeGov, treegov.core, Phase 1).

Assembles any of the 4 engines (ChaidEngine / ChaidEngine exhaustive /
CrtEngine / QuestEngine) into a complete, deterministic, auditable tree.

Hard rules:
  - BFS growth with a FIFO queue: ids 0, 1, 2, ... are assigned by level
    and expansion order (deterministic; never a stack).
  - Multi-way routing: branches (K >= 2 groups, engine's natural order) or
    threshold (left: x <= t, right: x > t). CHAID may produce K > 2;
    C&RT and QUEST are strictly binary.
  - min_child_size is an ABSOLUTE FLOOR per branch: if ANY branch of the
    proposed split would end up with fewer than min_child_size rows, the
    whole split is rejected (no fallback merge; it is documented and the
    node stays a leaf).
  - If the engine raises, TreeBuilder PROPAGATES the exception (fail-fast):
    it is never translated into a leaf (an error is never disguised as an
    analytical decision).
  - Per-node PD vector, by GovernanceMode (Phase 2.1, types.GovernanceMode):
      BANKING (default): multivariate Jeffreys (k_c + 0.5) / (n + K * 0.5)
          per class c (Jeffreys 1946; symmetric Dirichlet(0.5, ...) prior),
          then component-wise soft floor + renormalization [BCBS CRE 32.4];
      RESEARCH: raw empirical proportions k_c / n, no floor.
    For K = 2 the Jeffreys formula reduces exactly to the binary
    (k + 0.5) / (n + 1.0). The OPERATIONAL PD lives on leaves
    (is_leaf=True) only; internal-node PDs are exposed for traceability.
  - Phase 3.1 (multiclass): the target may have K >= 2 classes. Classes
    are reordered internally so that the class of interest (target_class)
    is always index 0 of n_events / pd_jeffreys / pd_final / class_labels;
    the remaining classes follow in ascending order. The invariant
    sum(pd_final) == 1 holds for every node (enforced by TreeModel).
    class_labels are human-readable labels in canonical order
    (index 0 = target_class).
  - Phase 3.2.e (sample weights): TreeBuilder accepts `weights`
    (per-row masses), `min_child_weight` (weighted-mass floor per
    branch, cumulative with `min_child_size`, which still measures
    PHYSICAL ROWS) and `weight_col` (fingerprint traceability only).
    Each node records `w_events` (weighted mass per class), purely
    informative for routing; it feeds weighted pruning (Phase 3.9) and the
    Jeffreys PD (Heeringa, West & Berglund 2010, §5.3 — direct weight-mass
    weighting without complex-survey Rao-Scott or DEFF corrections).
    Node impurity (`TreeNode.gini_impurity`) follows Breiman, Friedman,
    Olshen & Stone (1984, §4.3) on raw empirical counts.
    With `weights=None` behavior is bit-identical to pre-3.2.
  - Structural determinism: two build() calls with the same data and
    parameters produce identical TreeModel objects (==). params_fingerprint
    is a stable sha256 (json with sorted keys; no memory addresses).
    The event_log does NOT live in TreeModel: it lives in SessionState
    (session_state).

Allowed dependencies: numpy, pandas, stdlib + treegov.core engines.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from numbers import Integral, Real

import numpy as np
import pandas as pd

from .engine_registry import get_engine_descriptor
from .log_config import get_logger
from .types import (
    GovernanceMode,
    PredictorType,
    SplitConfig,
    SurrogateRule,
    TargetType,
)

__all__ = [
    "BASEL_PD_FLOOR_MIN",
    "BuildContext",
    "GrowSeed",
    "classify_governance_mode",
    "compute_altered_priors",
    "predict_node_class",
    "route_rows",
    "SurrogateRule",
    "TreeNode",
    "TreeModel",
    "TreeBuilder",
]

BASEL_PD_FLOOR_MIN: float = 0.0005


@dataclass(frozen=True)
class BuildContext:
    """Immutable full-training context shared across prepare and grow_from."""

    ordered_classes: tuple[object, ...]
    class_labels: tuple[str, ...]
    k_classes: int
    ycodes: np.ndarray
    y_index: pd.Index
    weights: np.ndarray
    base_priors: tuple[float, ...]
    effective_priors: tuple[float, ...]
    root_class_weights: tuple[float, ...]
    active_cost_matrix: tuple[tuple[float, ...], ...]
    non_uniform_costs: bool
    has_prior_or_cost_growth: bool
    track_predicted_class: bool
    natural_code_order: tuple[int, ...]
    use_ordered_twoing: bool
    method_name: str
    fingerprint: str


@dataclass(frozen=True)
class GrowSeed:
    """Initial frontier entry for TreeBuilder.grow_from."""

    node_id: int
    parent_id: int | None
    depth: int
    row_idx: np.ndarray
    forced_split: SplitConfig | None = None


def route_rows(
    X: pd.DataFrame, idx: np.ndarray, cfg: SplitConfig
) -> list[np.ndarray]:
    """Route row indices ``idx`` according to ``cfg`` (threshold, bins, or branches).

    Raises ValueError if any row is left unrouted or if numeric values are non-finite.
    """
    col = X[cfg.predictor]
    if cfg.bin_edges:
        vals = col.iloc[idx].to_numpy(dtype=float)
        if not np.all(np.isfinite(vals)):
            raise ValueError(
                f"[tree_builder] non-finite values in predictor {cfg.predictor!r}"
            )
        bin_idx = np.digitize(vals, cfg.bin_edges, right=True)
        n_bins = len(cfg.bin_edges) + 1
        mapa = np.full(n_bins, -1, dtype=int)
        ramas = cfg.branches or ()
        for j, grupo in enumerate(ramas):
            for lbl in grupo:
                mapa[int(str(lbl)[4:])] = j
        partes = [idx[mapa[bin_idx] == j] for j in range(len(ramas))]
    elif cfg.threshold is not None:
        vals = col.iloc[idx].to_numpy(dtype=float)
        if not np.all(np.isfinite(vals)):
            raise ValueError(
                f"[tree_builder] non-finite values in predictor {cfg.predictor!r}"
            )
        izq = vals <= float(cfg.threshold)
        partes = [idx[izq], idx[~izq]]
    else:
        partes = []
        for grupo in cfg.branches or ():
            mask = col.iloc[idx].isin(list(grupo)).to_numpy()
            partes.append(idx[mask])
    total = sum(len(p) for p in partes)
    if total != len(idx):
        raise ValueError(
            f"[tree_builder] incomplete partition: {total} != {len(idx)} "
            f"(predictor {cfg.predictor!r})"
        )
    return partes


def _is_uniform_cost_matrix(
    cm: Sequence[Sequence[float]] | None,
) -> bool:
    """Return True if cost_matrix is empty/None or unit off-diagonal (0 diagonal, 1 off-diagonal)."""
    if cm is None:
        return True
    cm_arr = np.asarray(cm, dtype=float)
    if cm_arr.size == 0:
        return True
    k_cls = len(cm)
    for i in range(k_cls):
        row = cm[i]
        if len(row) != k_cls:
            return False
        for j in range(k_cls):
            val = float(row[j])
            if i == j:
                if abs(val) > 1e-12:
                    return False
            elif abs(val - 1.0) > 1e-12:
                return False
    return True


def _validate_cost_matrix(
    cm: Sequence[Sequence[float]] | None,
    *,
    expected_k: int | None = None,
) -> tuple[tuple[float, ...], ...]:
    """Validate and normalize a K x K misclassification cost matrix."""
    if cm is None:
        return ()
    if np.asarray(cm, dtype=float).size == 0:
        return ()
    k_cls = len(cm)
    if k_cls < 2:
        raise ValueError(
            f"[tree_builder] cost_matrix must be at least 2x2 (received {k_cls} rows)"
        )
    if expected_k is not None and k_cls != expected_k:
        raise ValueError(
            f"[tree_builder] cost_matrix shape {k_cls}x{k_cls} does not match "
            f"K={expected_k} target classes"
        )
    rows: list[tuple[float, ...]] = []
    has_positive_off_diag = False
    for i, row in enumerate(cm):
        if len(row) != k_cls:
            raise ValueError(
                f"[tree_builder] cost_matrix must be square ({k_cls}x{k_cls}); "
                f"row {i} has length {len(row)}"
            )
        norm_row: list[float] = []
        for j, val in enumerate(row):
            if (
                isinstance(val, (bool, np.bool_))
                or not isinstance(val, (Real, np.integer, np.floating))
            ):
                raise ValueError(
                    f"[tree_builder] cost_matrix[{i}][{j}] must be a finite float "
                    f"(received {val!r})"
                )
            fval = float(val)
            if not math.isfinite(fval):
                raise ValueError(
                    f"[tree_builder] cost_matrix[{i}][{j}] must be finite "
                    f"(received {val!r})"
                )
            if fval < 0.0:
                raise ValueError(
                    f"[tree_builder] cost_matrix[{i}][{j}] must be >= 0 (received {fval})"
                )
            if i == j and fval != 0.0:
                raise ValueError(
                    f"[tree_builder] cost_matrix[{i}][{i}] diagonal must be 0.0 "
                    f"(received {fval})"
                )
            if i != j and fval > 0.0:
                has_positive_off_diag = True
            norm_row.append(fval)
        rows.append(tuple(norm_row))
    if not has_positive_off_diag:
        raise ValueError(
            "[tree_builder] cost_matrix must have at least one strictly positive "
            "off-diagonal entry"
        )
    return tuple(rows)


def compute_altered_priors(
    base_priors: Sequence[float],
    cost_matrix: Sequence[Sequence[float]] | None,
) -> tuple[float, ...]:
    """Compute Breiman et al. (1984, section 4.4) altered class priors.

    Formula:
        C(j)     = sum_i C(j, i)
        pi'(j)   = (C(j) * pi(j)) / sum_k (C(k) * pi(k))

    When ``cost_matrix`` is empty or uniform, returns ``base_priors`` unchanged.
    """
    k_cls = len(base_priors)
    if k_cls < 2:
        raise ValueError(
            f"[tree_builder] base_priors must have at least 2 classes (got {k_cls})"
        )
    priors = [float(p) for p in base_priors]
    if any(not math.isfinite(p) or p <= 0.0 for p in priors):
        raise ValueError(
            "[tree_builder] base_priors entries must be finite and strictly positive"
        )
    if (
        cost_matrix is None
        or np.asarray(cost_matrix, dtype=float).size == 0
        or _is_uniform_cost_matrix(cost_matrix)
    ):
        total_base = math.fsum(priors)
        return tuple(p / total_base for p in priors)
    cm = _validate_cost_matrix(cost_matrix, expected_k=k_cls)
    row_costs = [math.fsum(row) for row in cm]
    for j, c_j in enumerate(row_costs):
        if c_j <= 0.0:
            raise ValueError(
                f"[tree_builder] altered priors require strictly positive row "
                f"cost sum C({j}) > 0 (got {c_j})"
            )
    weighted = [row_costs[j] * priors[j] for j in range(k_cls)]
    denom = math.fsum(weighted)
    if denom <= 0.0 or not math.isfinite(denom):
        raise ValueError("[tree_builder] invalid altered priors normalization denominator")
    return tuple(w_j / denom for w_j in weighted)


def predict_node_class(
    pd_vec: Sequence[float],
    cost_matrix: Sequence[Sequence[float]] | None = None,
) -> int:
    """Return Bayes minimum-expected-cost predicted class index (Breiman et al. 1984).

    Formula:
        y_hat(t) = argmin_i sum_j C(j, i) * p(j | t)

    Ties break deterministically by smallest canonical class index. Under empty
    or uniform unit costs, reduces identically to ``argmax_i p(i | t)``.
    """
    probs = np.asarray(pd_vec, dtype=float)
    if probs.ndim != 1 or probs.size < 2 or not np.all(np.isfinite(probs)):
        raise ValueError(
            "[tree_builder] pd_vec must be a finite 1-D probability vector of length >= 2"
        )
    if cost_matrix is None or np.asarray(cost_matrix, dtype=float).size == 0 or _is_uniform_cost_matrix(cost_matrix):
        return int(np.argmax(probs))
    cm = _validate_cost_matrix(cost_matrix, expected_k=int(probs.size))
    c_arr = np.asarray(cm, dtype=float)
    expected_costs = probs @ c_arr  # expected_costs[i] = sum_j p(j|t) * C(j, i)
    return int(np.argmin(expected_costs))


def classify_governance_mode(
    apply_jeffreys: bool, pd_floor: float | None
) -> str:
    """Clasifica el modo de gobernanza efectivo segun BCBS CRE 32.4.

    - BANKING: apply_jeffreys is True y pd_floor >= BASEL_PD_FLOOR_MIN (0.0005).
    - RESEARCH: apply_jeffreys is False y pd_floor is None.
    - CUSTOM: cualquier combinacion intermedia (incluyendo pd_floor == 0.0 o
      0.0 < pd_floor < 0.0005 como el piso legado 0.0003 de Basilea II).
    """
    if (
        apply_jeffreys is True
        and pd_floor is not None
        and not isinstance(pd_floor, bool)
        and math.isfinite(float(pd_floor))
        and float(pd_floor) >= BASEL_PD_FLOOR_MIN
    ):
        return GovernanceMode.BANKING.name
    if apply_jeffreys is False and pd_floor is None:
        return GovernanceMode.RESEARCH.name
    return "CUSTOM"


@dataclass(frozen=True)
class TreeNode:
    """Tree node. Immutable and hashable (split is itself hashable).

    Phase 3.1 (multiclass): n_events, pd_jeffreys and pd_final are
    K-length tuples in canonical class order -- index 0 is always the
    class of interest (target_class), the remaining classes follow in
    ascending order -- and class_labels[c] is the human-readable label
    of class c. sum(pd_final) == 1 for every node (TreeModel enforces
    it with tolerance 1e-12). pd_final is operational only on leaves
    (is_leaf=True); on internal nodes it is exposed for traceability.
    """

    node_id: int
    depth: int
    parent_id: int | None
    n: int
    n_events: tuple[int, ...]        # per-class counts, canonical order
    # Multivariate Jeffreys (k_c + 0.5) / (n + K*0.5) in BANKING mode;
    # raw k_c / n in RESEARCH mode
    pd_jeffreys: tuple[float, ...]
    pd_final: tuple[float, ...]      # component-wise soft floor +
                                     # renormalization if pd_floor is set;
                                     # pd_jeffreys otherwise.
                                     # Operational on leaves only
    class_labels: tuple[str, ...]    # label of class c, same canonical order
    is_leaf: bool
    split: SplitConfig | None
    child_ids: tuple[int, ...]
    leaf_reason: str | None  # None en internos; "max_depth" | "min_child" |
                             # "sin_split" | "rama_insuficiente" en hojas
    # Phase 3.2.e: per-class WEIGHTED mass, canonical order. Purely
    # informative (no routing/pruning effect). Empty tuple for hand-built
    # nodes (tests); TreeBuilder.build always populates it. Placed last
    # because dataclass rules forbid a defaulted field between non-defaulted
    # ones (logical position: right after n_events).
    w_events: tuple[float, ...] = ()
    # Phase 9.1 (DEC-53): optional surrogate split rules persisted on internal
    # nodes when the active engine provides surrogate_splits (Breiman 1984 §5.3).
    surrogates: tuple[SurrogateRule, ...] = ()
    # Phase 9.3 (DEC-68): Bayes cost/prior-optimal predicted canonical class
    # index when non-uniform cost_matrix or non-"training" priors are active.
    # None defaults to argmax(pd_final) for full backward compatibility.
    predicted_class_index: int | None = None

    @property
    def gini_impurity(self) -> float:
        """Empirical node Gini impurity I_G(t) = 1 - sum_k (n_k / n)^2.

        Uses raw empirical counts (n_events / n) per Breiman, Friedman,
        Olshen & Stone (1984, §4.3), avoiding Jeffreys/floor distortion.
        """
        if self.n <= 0 or not self.n_events:
            return 0.0
        return max(
            1.0 - sum((k / self.n) ** 2 for k in self.n_events),
            0.0,
        )


@dataclass(frozen=True)
class TreeModel:
    """Arbol completo e inmutable. Determinista; sin timestamps.

    Phase 3.1: class_labels / target_class / target_class_index record the
    analyst's explicit class-of-interest choice. Canonical-order invariant:
    index 0 of every per-class vector is target_class, so target_class_index
    is always 0 (verified in __post_init__).
    """

    root_id: int
    nodes: tuple[TreeNode, ...]  # indexado por node_id (0..len-1)
    method: str
    params_fingerprint: str
    class_labels: tuple[str, ...]  # canonical order: index 0 = target_class
    target_class: int | str        # class of interest, as entered by analyst
    target_class_index: int        # always 0 by construction (invariant)
    # Phase 9.3 (DEC-68): immutable cost/prior configuration metadata for
    # downstream cost-weighted pruning and reporting.
    cost_matrix: tuple[tuple[float, ...], ...] = ()
    priors_mode: str = "training"
    priors_vector: tuple[float, ...] = ()
    adjust_priors_by_costs: bool = False

    def __post_init__(self) -> None:
        if not self.nodes:
            raise ValueError("[TreeModel] sin nodos")
        if self.target_class_index != 0:
            raise ValueError(
                f"[TreeModel] target_class_index debe ser 0 (invariante de "
                f"orden canonico): {self.target_class_index!r}"
            )
        ids = [nd.node_id for nd in self.nodes]
        if ids != list(range(len(ids))):
            raise ValueError("[TreeModel] node_id debe ser 0..n-1 en orden")
        raiz = self.nodes[self.root_id]
        if raiz.parent_id is not None:
            raise ValueError("[TreeModel] la raiz tiene parent_id")
        K = len(self.class_labels)
        for nd in self.nodes:
            # Phase 3.1 invariants: coherent per-class vector lengths and
            # pd_final normalized to 1 (tolerance for float drift: 1e-12).
            if not (len(nd.pd_final) == len(nd.pd_jeffreys)
                    == len(nd.n_events) == len(nd.class_labels) == K):
                raise ValueError(
                    f"[TreeModel] nodo {nd.node_id}: longitudes incoherentes "
                    f"(pd_final={len(nd.pd_final)}, "
                    f"pd_jeffreys={len(nd.pd_jeffreys)}, "
                    f"n_events={len(nd.n_events)}, "
                    f"class_labels={len(nd.class_labels)}, modelo={K})"
                )
            if abs(sum(nd.pd_final) - 1.0) > 1e-12:
                raise ValueError(
                    f"[TreeModel] nodo {nd.node_id}: sum(pd_final) = "
                    f"{sum(nd.pd_final)} != 1.0"
                )
            for c, k_c in enumerate(nd.n_events):
                if k_c > nd.n:
                    raise ValueError(
                        f"[TreeModel] nodo {nd.node_id}: "
                        f"n_events[{c}]={k_c} > n={nd.n}"
                    )
            # Phase 3.2.e: w_events (si presente) debe tener longitud K y
            # valores >= 0; la tupla vacia es valida (nodos a mano en tests)
            if nd.w_events:
                if len(nd.w_events) != K or any(v < 0 for v in nd.w_events):
                    raise ValueError(
                        f"[TreeModel] nodo {nd.node_id}: w_events invalido "
                        f"(len={len(nd.w_events)}, modelo={K})"
                    )
            if nd.predicted_class_index is not None and (
                isinstance(nd.predicted_class_index, bool)
                or not isinstance(nd.predicted_class_index, Integral)
                or not (0 <= int(nd.predicted_class_index) < K)
            ):
                raise ValueError(
                    f"[TreeModel] node {nd.node_id}: invalid predicted_class_index "
                    f"{nd.predicted_class_index!r} for K={K}"
                )
            if nd.is_leaf:
                if nd.split is not None or nd.child_ids:
                    raise ValueError(
                        f"[TreeModel] nodo {nd.node_id} hoja pero con split/hijos"
                    )
                if nd.surrogates:
                    raise ValueError(
                        f"[TreeModel] node {nd.node_id} is a leaf with non-empty surrogates"
                    )
            else:
                if nd.split is None or len(nd.child_ids) < 2:
                    raise ValueError(
                        f"[TreeModel] nodo {nd.node_id} interno sin split/hijos"
                    )
                for cid in nd.child_ids:
                    if not (0 <= cid < len(self.nodes)):
                        raise ValueError(
                            f"[TreeModel] nodo {nd.node_id} referencia hijo invalido {cid}"
                        )
                    hijo = self.nodes[cid]
                    if hijo.parent_id != nd.node_id:
                        raise ValueError(
                            f"[TreeModel] nodo {cid}: parent_id incoherente"
                        )
                    if hijo.depth != nd.depth + 1:
                        raise ValueError(
                            f"[TreeModel] nodo {cid}: depth incoherente "
                            f"(padre {nd.depth}, hijo {hijo.depth})"
                        )
        # alcanzabilidad: BFS desde la raiz debe visitar TODOS los nodos
        from collections import deque as _dq
        visitados = {self.root_id}
        cola = _dq([self.root_id])
        while cola:
            cur = cola.popleft()
            for cid in self.nodes[cur].child_ids:
                if cid in visitados:
                    raise ValueError(f"[TreeModel] ciclo/referencia repetida: {cid}")
                visitados.add(cid)
                cola.append(cid)
        if len(visitados) != len(self.nodes):
            raise ValueError(
                f"[TreeModel] {len(self.nodes) - len(visitados)} nodos inalcanzables "
                "desde la raiz"
            )

    @property
    def has_surrogates(self) -> bool:
        """Return True if any internal node stores surrogate split rules."""
        return any(bool(nd.surrogates) for nd in self.nodes)


class TreeBuilder:
    """Crecimiento BFS con cola FIFO; ids secuenciales por nivel."""

    def __init__(
        self,
        engine,
        *,
        target_type: TargetType,
        target_class: int | str,
        class_labels: tuple[str, ...],
        max_depth: int | None = 4,
        min_parent_size: int | None = None,
        min_child_size: int = 50,
        pd_floor: float | None = 0.0005,
        apply_jeffreys: bool = True,
        seed: int | None = None,
        logger: logging.Logger | None = None,
        weights: np.ndarray | None = None,
        min_child_weight: float | None = None,
        weight_col: str | None = None,
        population_col: str | None = None,
        population_ok_values: tuple[str, ...] = (),
        validation_scheme: str = "holdout",
        train_frac: float | None = None,
        cv_k: int | None = None,
        stratify_by: str = "count",
        cost_matrix: Sequence[Sequence[float]] | None = None,
        priors_mode: str = "training",
        priors_vector: Sequence[float] = (),
        adjust_priors_by_costs: bool = False,
        binary_target_encoded: bool = False,
        class_order: Sequence[object] | None = None,
    ) -> None:
        """max_depth=None -> modo grow_full (crece hasta min_child_size).

        Ese modo existe para alimentar la poda coste-complejidad
        (Breiman et al. 1984, §3) de treegov.core.pruning; sin poda, usar el
        default 4 (pre-pruning).

        pd_floor=None + apply_jeffreys=False -> modo RESEARCH (PD cruda
        k/n, sin floor); los defaults son el modo BANKING (BCBS CRE 32.4).

        target_class (Phase 3.1): mandatory class of interest. It is not
        used numerically by the engines; it fixes the canonical class
        ordering (index 0 of every per-class vector) and is recorded in
        the fingerprint. Mandatory by design (3.1 §1bis.1): no silent
        default may decide the semantics of the PD vector.

        class_labels: Human-readable label per class in canonical
        order (index 0 = target_class). Mandatory.

        weights (Phase 3.2.e, keyword-only): per-row sample weights of
        X_train (1D, finite, strictly positive). The engines receive the
        sub-vector per node and compute weighted splits; the per-class
        weighted mass is recorded in `TreeNode.w_events` (no routing effect;
        used by weighted pruning in Phase 3.9) and feeds the Jeffreys PD
        (Jeffreys 1946; BCBS CRE 32.4; Heeringa, West & Berglund 2010, §5.3 —
        direct weight-mass weighting without Rao-Scott/DEFF corrections).
        With weights=None the behavior is bit-identical to pre-3.2.

        min_child_weight (keyword-only): minimum ACCUMULATED WEIGHT per
        branch; if any branch falls below, the whole split is rejected
        ("rama_insuficiente", same absolute-floor criterion as
        min_child_size). min_child_size measures PHYSICAL ROWS,
        min_child_weight measures WEIGHTED MASS: they can be combined and
        are cumulative. None (default) disables the check.

        weight_col (keyword-only): name of the weight column in the CSV,
        recorded in the fingerprint for traceability only; not used
        numerically.

        population_col (keyword-only): nombre de la columna de poblacion
        en el CSV (Fase 3.3). Solo se registra en el fingerprint para
        trazabilidad; no se usa numericamente aqui. El filtrado de filas
        se hace aguas arriba, en Session.

        population_ok_values (keyword-only): whitelist de valores OK de
        la columna de poblacion. Solo se registra en el fingerprint; no
        se usa numericamente aqui.
        """
        if not hasattr(engine, "best_split"):
            raise TypeError("engine debe exponer best_split(X, y, spec, ...)")
        if target_class is None:
            raise ValueError("target_class no puede ser None")
        if not isinstance(class_labels, (tuple, list)) or not class_labels:
            raise ValueError(
                "[tree_builder] class_labels invalido: debe ser una "
                "secuencia (tuple o list) no vacia de strings"
            )
        if any(not isinstance(lbl, str) or not lbl for lbl in class_labels):
            raise ValueError(
                "[tree_builder] class_labels invalido: todas las "
                "etiquetas deben ser strings no vacios"
            )
        if len(set(class_labels)) != len(class_labels):
            raise ValueError(
                "[tree_builder] class_labels invalido: etiquetas duplicadas"
            )
        class_labels = tuple(class_labels)
        if max_depth is not None and (
            isinstance(max_depth, bool) or not isinstance(max_depth, Integral)
            or int(max_depth) < 0
        ):
            raise ValueError(f"max_depth must be integer >= 0 or None: {max_depth!r}")
        if min_parent_size is not None and (
            isinstance(min_parent_size, bool)
            or not isinstance(min_parent_size, Integral)
            or int(min_parent_size) < 2
        ):
            raise ValueError(
                "[tree_builder] min_parent_size must be an integer >= 2 or None "
                f"(received {min_parent_size!r})"
            )
        if not isinstance(stratify_by, str) or stratify_by not in ("count", "weight"):
            raise ValueError(
                "[tree_builder] stratify_by must be 'count' or 'weight' "
                f"(received {stratify_by!r})"
            )
        if not isinstance(priors_mode, str) or priors_mode not in (
            "training",
            "equal",
            "custom",
        ):
            raise ValueError(
                "[tree_builder] priors_mode must be 'training', 'equal', or 'custom' "
                f"(received {priors_mode!r})"
            )
        if not isinstance(adjust_priors_by_costs, bool):
            raise ValueError(
                "[tree_builder] adjust_priors_by_costs must be a boolean "
                f"(received {adjust_priors_by_costs!r})"
            )
        norm_priors_vec: tuple[float, ...] = ()
        if priors_mode == "custom":
            if not priors_vector:
                raise ValueError(
                    "[tree_builder] priors_mode='custom' requires a non-empty priors_vector"
                )
            parsed_priors: list[float] = []
            for idx_p, p_val in enumerate(priors_vector):
                if (
                    isinstance(p_val, (bool, np.bool_))
                    or not isinstance(p_val, (Real, np.integer, np.floating))
                ):
                    raise ValueError(
                        f"[tree_builder] priors_vector[{idx_p}] must be a finite float "
                        f"(received {p_val!r})"
                    )
                pf = float(p_val)
                if not math.isfinite(pf) or pf <= 0.0:
                    raise ValueError(
                        f"[tree_builder] priors_vector[{idx_p}] must be finite and > 0 "
                        f"(received {p_val!r})"
                    )
                parsed_priors.append(pf)
            p_sum = math.fsum(parsed_priors)
            if abs(p_sum - 1.0) > 1e-9:
                raise ValueError(
                    f"[tree_builder] priors_vector must sum to 1.0 +/- 1e-9 (sum={p_sum:.12g})"
                )
            norm_priors_vec = tuple(parsed_priors)
        elif priors_vector:
            raise ValueError(
                f"[tree_builder] priors_vector must be empty when priors_mode={priors_mode!r}"
            )
        norm_cost_matrix = _validate_cost_matrix(cost_matrix)
        if (isinstance(min_child_size, bool)
                or not isinstance(min_child_size, Integral)
                or int(min_child_size) < 1):
            raise ValueError(
                f"min_child_size debe ser entero >= 1: {min_child_size!r}"
            )
        if pd_floor is not None and (
            isinstance(pd_floor, bool)
            or not math.isfinite(float(pd_floor))
            or not (0.0 <= float(pd_floor) < 0.5)
        ):
            raise ValueError(
                f"pd_floor debe ser un float finito en [0, 0.5) o None: "
                f"{pd_floor!r}"
            )
        if not isinstance(apply_jeffreys, bool):
            raise ValueError(
                f"apply_jeffreys debe ser bool: {apply_jeffreys!r}"
            )
        if weights is not None:
            w_arr = np.asarray(weights, dtype=float)
            if w_arr.ndim != 1:
                raise ValueError(
                    f"weights debe ser 1D (recibido shape={w_arr.shape})"
                )
            if not np.all(np.isfinite(w_arr)) or not np.all(w_arr > 0.0):
                raise ValueError(
                    "weights deben ser finitos y estrictamente positivos"
                )
        if min_child_weight is not None and (
            isinstance(min_child_weight, bool)
            or not math.isfinite(float(min_child_weight))
            or not float(min_child_weight) > 0.0
        ):
            raise ValueError(
                f"min_child_weight must be a finite float > 0 or None: "
                f"{min_child_weight!r}"
            )
        if weight_col is not None and (
            not isinstance(weight_col, str) or not weight_col
        ):
            raise ValueError(
                f"weight_col debe ser None o un string no vacio: {weight_col!r}"
            )
        if population_col is None:
            if population_ok_values:
                raise ValueError(
                    "population_ok_values debe estar vacio cuando "
                    "population_col es None"
                )
            pop_col_norm: str | None = None
            pop_ok_norm: tuple[str, ...] = ()
        else:
            if not isinstance(population_col, str) or not population_col:
                raise ValueError(
                    f"population_col debe ser None o un string no vacio: "
                    f"{population_col!r}"
                )
            if not population_ok_values:
                raise ValueError(
                    "population_ok_values no puede estar vacio si "
                    "population_col esta declarado"
                )
            for v in population_ok_values:
                if not isinstance(v, str) or not v:
                    raise ValueError(
                        f"population_ok_values debe contener strings no "
                        f"vacios; recibido {v!r}"
                    )
            pop_col_norm = population_col
            pop_ok_norm = tuple(population_ok_values)
        self._engine = engine
        self._target_type = target_type
        self._target_class = target_class
        self._class_labels = class_labels
        # None -> modo grow_full (el docstring lo promete desde Fase 1.2;
        # antes int(None) lanzaba TypeError: bug corregido en Fase 2.1)
        self.max_depth = None if max_depth is None else int(max_depth)
        self.min_parent_size: int | None = (
            None if min_parent_size is None else int(min_parent_size)
        )
        self.min_child_size = int(min_child_size)
        self.pd_floor = None if pd_floor is None else float(pd_floor)
        self.apply_jeffreys = apply_jeffreys
        self.seed = seed
        self._weights = None if weights is None else np.asarray(weights, dtype=float)
        self._min_child_weight = (
            None if min_child_weight is None else float(min_child_weight)
        )
        self._weight_col = weight_col
        self._population_col = pop_col_norm
        self._population_ok_values = pop_ok_norm
        self._validation_scheme = validation_scheme
        self._train_frac: float | None = (
            None if train_frac is None else float(train_frac)
        )
        self._cv_k = cv_k
        self._stratify_by = stratify_by
        self._cost_matrix: tuple[tuple[float, ...], ...] = norm_cost_matrix
        self._priors_mode: str = priors_mode
        self._priors_vector: tuple[float, ...] = norm_priors_vec
        self._adjust_priors_by_costs: bool = adjust_priors_by_costs
        self._binary_target_encoded: bool = bool(binary_target_encoded)
        self._class_order: tuple[object, ...] | None = (
            None if class_order is None else tuple(class_order)
        )
        self._last_ordered_twoing_warning: str | None = None
        self._log = logger if logger is not None else get_logger("builder")

    # ------------------------------------------------------------------

    def prepare(
        self,
        X: pd.DataFrame,
        y: pd.Series,
        spec: dict[str, PredictorType],
    ) -> BuildContext:
        """Validate target/weights/priors/costs on the full training matrix."""
        if not spec:
            raise ValueError("[tree_builder] spec vacio")
        if len(X) != len(y) or len(X) == 0:
            raise ValueError("[tree_builder] X e y invalidos o de distinta longitud")

        yv = pd.Series(y)
        if yv.isna().any():
            raise ValueError(
                "[tree_builder] el target contiene NaN; imputar o excluir "
                "las filas antes de construir el arbol"
            )
        observed = tuple(sorted(pd.unique(yv)))
        if self._binary_target_encoded:
            if len(observed) < 2:
                raise ValueError(
                    "[tree_builder] constant target (K=1 observed class); a "
                    "tree requires at least 2 classes"
                )
            if set(observed) != {0, 1}:
                raise ValueError(
                    f"[tree_builder] binary_target_encoded=True requires "
                    f"observed classes {{0, 1}}, got {observed!r}"
                )
            ordered_classes: tuple[object, ...] = (1, 0)
        else:
            if self._target_class not in observed:
                raise ValueError(
                    f"[tree_builder] target_class={self._target_class!r} no esta "
                    f"entre las clases observadas: {observed!r}"
                )
            other_classes = tuple(c for c in observed if c != self._target_class)
            ordered_classes = (self._target_class,) + other_classes
        K = len(ordered_classes)
        if self._target_type == TargetType.BINARY and K > 2:
            raise ValueError("target_type BINARY no puede tener K > 2 clases")
        if self._target_type == TargetType.CATEGORICAL and K < 3:
            raise ValueError("target_type CATEGORICAL requiere K >= 3")
        if K < 2:
            raise ValueError(
                "[tree_builder] target constante (K=1 clase observada); un "
                "arbol exige al menos 2 clases"
            )
        if self.pd_floor is not None and self.pd_floor >= 1.0 / K:
            raise ValueError(
                f"[tree_builder] pd_floor={self.pd_floor!r} must be strictly "
                f"less than 1/K ({1.0 / K:.6g}) for K={K} classes"
            )
        class_to_index = {c: i for i, c in enumerate(ordered_classes)}
        use_ordered_twoing = (
            getattr(self._engine, "criterion", None) == "ordered_twoing"
        )
        is_ordered_cat = (
            isinstance(yv.dtype, pd.CategoricalDtype) and yv.cat.ordered
        )
        is_unordered_string = (
            not is_ordered_cat and not pd.api.types.is_numeric_dtype(yv)
        )
        if is_ordered_cat:
            natural_domain = tuple(
                c for c in yv.cat.categories if c in class_to_index
            )
        elif self._class_order is not None and set(self._class_order) >= set(observed):
            natural_domain = tuple(
                c for c in self._class_order if c in class_to_index
            )
        else:
            natural_domain = observed
        self._last_ordered_twoing_warning: str | None = None
        if use_ordered_twoing and is_unordered_string:
            warn_msg = (
                f"Ordered Twoing on unordered text target: applied class order "
                f"{natural_domain!r}"
            )
            self._last_ordered_twoing_warning = warn_msg
            self._log.warning("[tree_builder] %s", warn_msg)
        natural_code_order = tuple(class_to_index[c] for c in natural_domain)
        ycodes = yv.map(class_to_index).to_numpy(dtype=np.int64)
        if len(self._class_labels) != K:
            raise ValueError(
                f"[tree_builder] class_labels tiene "
                f"{len(self._class_labels)} entradas pero el target "
                f"tiene {K} clases observadas"
            )
        class_labels_tuple = self._class_labels

        if self._weights is None:
            w = np.ones(len(X))
        else:
            w = self._weights
            if w.size != len(X):
                raise ValueError(
                    f"[tree_builder] weights (n={w.size}) e X (n={len(X)}) "
                    "difieren en longitud"
                )
        self._log.info(
            "[builder] ponderado=%s weight_col=%s min_child_weight=%s",
            self._weights is not None, self._weight_col, self._min_child_weight,
        )

        method_name = self._method_name()
        try:
            eng_desc = get_engine_descriptor(method_name)
            supports_priors = bool(eng_desc.supports_priors)
            supports_cost_growth = bool(eng_desc.supports_cost_sensitive_growth)
        except KeyError:
            supports_priors = False
            supports_cost_growth = False

        if self._priors_mode != "training" or self._adjust_priors_by_costs:
            if not supports_priors:
                raise ValueError(
                    f"[tree_builder] engine {method_name!r} does not support "
                    "class priors or adjust_priors_by_costs (supported engines: CRT, QUEST)"
                )

        if self._cost_matrix:
            _validate_cost_matrix(self._cost_matrix, expected_k=K)
        if self._priors_mode == "custom" and len(self._priors_vector) != K:
            raise ValueError(
                f"[tree_builder] priors_vector length ({len(self._priors_vector)}) "
                f"does not match K={K} observed classes"
            )

        non_uniform_costs = bool(self._cost_matrix) and not _is_uniform_cost_matrix(
            self._cost_matrix
        )
        root_w_counts = (
            np.bincount(ycodes, minlength=K).astype(float)
            if self._weights is None
            else np.bincount(ycodes, weights=w, minlength=K).astype(float)
        )
        root_w_total = float(root_w_counts.sum())
        if self._priors_mode == "training":
            base_priors = tuple(float(c / root_w_total) for c in root_w_counts)
        elif self._priors_mode == "equal":
            base_priors = tuple(1.0 / K for _ in range(K))
        else:
            base_priors = self._priors_vector

        if self._adjust_priors_by_costs and non_uniform_costs:
            effective_priors = compute_altered_priors(base_priors, self._cost_matrix)
        else:
            effective_priors = base_priors

        has_prior_or_cost_growth = (
            (non_uniform_costs and supports_cost_growth)
            or (self._priors_mode != "training" and supports_priors)
        )
        track_predicted_class = non_uniform_costs or self._priors_mode != "training"
        root_class_weights_tuple = tuple(float(c) for c in root_w_counts)
        active_cost_matrix = self._cost_matrix if non_uniform_costs else ()
        fingerprint = self._fingerprint(spec, class_labels_tuple)
        return BuildContext(
            ordered_classes=ordered_classes,
            class_labels=class_labels_tuple,
            k_classes=K,
            ycodes=ycodes,
            y_index=yv.index,
            weights=w,
            base_priors=base_priors,
            effective_priors=effective_priors,
            root_class_weights=root_class_weights_tuple,
            active_cost_matrix=active_cost_matrix,
            non_uniform_costs=non_uniform_costs,
            has_prior_or_cost_growth=has_prior_or_cost_growth,
            track_predicted_class=track_predicted_class,
            natural_code_order=natural_code_order,
            use_ordered_twoing=use_ordered_twoing,
            method_name=method_name,
            fingerprint=fingerprint,
        )

    def grow_from(
        self,
        ctx: BuildContext,
        X: pd.DataFrame,
        spec: dict[str, PredictorType],
        *,
        seeds: Sequence[GrowSeed],
        depth_limit: int | None,
        first_node_id: int,
    ) -> tuple[TreeNode, ...]:
        """Run FIFO BFS growth from ``seeds`` using full-training ``ctx``."""
        K = ctx.k_classes
        ycodes = ctx.ycodes
        y_index = ctx.y_index
        w = ctx.weights
        class_labels_tuple = ctx.class_labels
        base_priors = ctx.base_priors
        effective_priors = ctx.effective_priors
        root_class_weights_tuple = ctx.root_class_weights
        active_cost_matrix = ctx.active_cost_matrix
        non_uniform_costs = ctx.non_uniform_costs
        has_prior_or_cost_growth = ctx.has_prior_or_cost_growth
        track_predicted_class = ctx.track_predicted_class
        natural_code_order = ctx.natural_code_order
        use_ordered_twoing = ctx.use_ordered_twoing

        nodos: list[TreeNode] = []
        cola: deque[GrowSeed] = deque(seeds)
        next_id = int(first_node_id)

        while cola:
            seed = cola.popleft()  # FIFO BFS
            node_id = seed.node_id
            parent_id = seed.parent_id
            depth = seed.depth
            idx = seed.row_idx
            forced_split = seed.forced_split

            Yn = ycodes[idx]
            n = int(len(idx))
            counts = np.bincount(Yn, minlength=K)
            n_events_tuple = tuple(int(c) for c in counts)
            if self._weights is None:
                w_counts = counts.astype(float)
            else:
                w_counts = np.bincount(Yn, weights=w[idx], minlength=K)
            w_events_tuple = tuple(float(c) for c in w_counts)
            if self.apply_jeffreys:
                if self._weights is None:
                    denom = float(n) + 0.5 * K
                    pd_j_tuple = tuple(
                        float((int(c) + 0.5) / denom) for c in counts
                    )
                else:
                    w_node = w[idx]
                    w_sum = float(w_counts.sum())
                    if w_sum > 0.0:
                        w_max = float(np.max(w_node))
                        w_rel = w_node / w_max if w_max > 0.0 else w_node
                        w_rel_sum = float(w_rel.sum())
                        w_rel_sq_sum = float(np.sum(w_rel * w_rel))
                        n_eff = (
                            (w_rel_sum * w_rel_sum) / w_rel_sq_sum
                            if w_rel_sq_sum > 0.0
                            else float(n)
                        )
                        p_w = w_counts / w_sum
                        denom = n_eff + 0.5 * K
                        pd_j_tuple = tuple(
                            float((n_eff * float(p_c) + 0.5) / denom)
                            for p_c in p_w
                        )
                    else:
                        pd_j_tuple = tuple(1.0 / K for _ in range(K))
            else:
                n_tot_w = float(w_counts.sum())
                pd_j_tuple = tuple(
                    float(k_c / n_tot_w) if n_tot_w > 0 else 0.0
                    for k_c in w_counts
                )
            if self.pd_floor is not None:
                if K == 2:
                    p0 = max(self.pd_floor, pd_j_tuple[0])
                    p1 = 1.0 - p0
                    if p1 < self.pd_floor:
                        p1 = self.pd_floor
                        p0 = 1.0 - p1
                    pd_f_tuple = (float(p0), float(p1))
                else:
                    # Iterative lower-bounded proportional (KL / I-projection)
                    # rescaling: pin components <= pd_floor and proportionally
                    # rescale only free components to sum to
                    # 1 - n_pinned * pd_floor, preserving relative odds.
                    probs = np.array(pd_j_tuple, dtype=float)
                    floor = self.pd_floor
                    pinned = np.zeros(K, dtype=bool)
                    for _ in range(K):
                        newly_pinned = (~pinned) & (probs <= floor)
                        if not np.any(newly_pinned):
                            break
                        pinned |= newly_pinned
                        probs[pinned] = floor
                        free = ~pinned
                        rem_mass = 1.0 - float(pinned.sum()) * floor
                        free_sum = float(probs[free].sum())
                        if free_sum > 0.0:
                            probs[free] = probs[free] * (rem_mass / free_sum)
                        elif np.any(free):
                            probs[free] = rem_mass / float(free.sum())
                    pd_f_tuple = tuple(float(x) for x in probs)
            else:
                pd_f_tuple = pd_j_tuple

            pred_cls_idx: int | None = None
            if track_predicted_class:
                if self._priors_mode == "training":
                    pred_probs: Sequence[float] = pd_f_tuple
                else:
                    joint = np.array(
                        [
                            base_priors[j] * (float(w_counts[j]) / root_class_weights_tuple[j])
                            if root_class_weights_tuple[j] > 0.0
                            else 0.0
                            for j in range(K)
                        ],
                        dtype=float,
                    )
                    j_sum = float(joint.sum())
                    pred_probs = (
                        tuple(float(v / j_sum) for v in joint)
                        if j_sum > 0.0
                        else pd_f_tuple
                    )
                pred_cls_idx = predict_node_class(
                    pred_probs, active_cost_matrix if non_uniform_costs else None
                )

            razon: str | None = None
            cfg: SplitConfig | None = None
            partes: list[np.ndarray] | None = None

            if forced_split is not None:
                cfg = forced_split
            elif depth_limit is not None and depth >= depth_limit:
                razon = (
                    "profundidad_maxima"
                    if depth == 0 and depth_limit == 0
                    else "max_depth"
                )
            elif self.min_parent_size is not None and n < self.min_parent_size:
                razon = "min_parent"
            elif n < 2 * self.min_child_size:
                razon = "min_child"
            else:
                split_kwargs: dict[str, object] = {
                    "target_type": self._target_type,
                    "weights": None if self._weights is None else w[idx],
                }
                if use_ordered_twoing:
                    split_kwargs["class_order"] = natural_code_order
                if has_prior_or_cost_growth:
                    split_kwargs["effective_priors"] = effective_priors
                    split_kwargs["root_class_weights"] = root_class_weights_tuple
                    split_kwargs["cost_matrix"] = (
                        active_cost_matrix if non_uniform_costs else None
                    )
                    split_kwargs["adjust_priors_by_costs"] = bool(
                        self._adjust_priors_by_costs
                    )
                cfg = self._engine.best_split(
                    X.iloc[idx],
                    pd.Series(ycodes[idx], index=y_index[idx]),
                    spec,
                    **split_kwargs,
                )
                if cfg is None:
                    razon = "sin_split"

            if razon is None and cfg is not None:
                partes = route_rows(X, idx, cfg)
                if any(len(p) < self.min_child_size for p in partes):
                    razon = "rama_insuficiente"
                    cfg = None
                elif self._min_child_weight is not None:
                    pesos_rama = [float(w[p].sum()) for p in partes]
                    if any(pr < self._min_child_weight for pr in pesos_rama):
                        razon = "rama_insuficiente"
                        cfg = None

            if razon is not None:
                nodos.append(TreeNode(
                    node_id=node_id, depth=depth, parent_id=parent_id,
                    n=n, n_events=n_events_tuple, pd_jeffreys=pd_j_tuple,
                    pd_final=pd_f_tuple, class_labels=class_labels_tuple,
                    is_leaf=True, split=None, child_ids=(), leaf_reason=razon,
                    w_events=w_events_tuple,
                    predicted_class_index=pred_cls_idx,
                ))
                self._log.debug(
                    "[builder] nodo %d HOJA (%s) n=%d n_events=%s pd=%s",
                    node_id, razon, n, n_events_tuple, pd_f_tuple,
                )
                continue

            k_child = len(partes)  # type: ignore[arg-type]
            child_ids = tuple(range(next_id, next_id + k_child))
            next_id += k_child
            surrogates_tuple: tuple[SurrogateRule, ...] = ()
            if (
                hasattr(self._engine, "surrogate_splits")
                and getattr(self._engine, "max_surrogates", 0) > 0
            ):
                surr_kwargs: dict[str, object] = {
                    "target_type": self._target_type,
                    "weights": None if self._weights is None else w[idx],
                }
                if use_ordered_twoing:
                    surr_kwargs["class_order"] = natural_code_order
                raw_surrogates = self._engine.surrogate_splits(
                    cfg,
                    X.iloc[idx],
                    pd.Series(ycodes[idx], index=y_index[idx]),
                    spec,
                    **surr_kwargs,
                )
                surrogates_tuple = tuple(
                    SurrogateRule(
                        split=item.split,
                        agreement=float(item.agreement),
                        majority_agreement=float(item.majority_to_beat),
                        n_used=int(item.n_used),
                        invert=bool(item.flipped),
                    )
                    for item in raw_surrogates
                )
            nodos.append(TreeNode(
                node_id=node_id, depth=depth, parent_id=parent_id,
                n=n, n_events=n_events_tuple, pd_jeffreys=pd_j_tuple,
                pd_final=pd_f_tuple, class_labels=class_labels_tuple,
                is_leaf=False, split=cfg, child_ids=child_ids, leaf_reason=None,
                w_events=w_events_tuple, surrogates=surrogates_tuple,
                predicted_class_index=pred_cls_idx,
            ))
            self._log.info(
                "[builder] nodo %d divide con %r en %d ramas (ids %s)",
                node_id, cfg.predictor, k_child, child_ids,  # type: ignore[union-attr]
            )
            for cid, part in zip(child_ids, partes):  # type: ignore[arg-type]
                cola.append(GrowSeed(cid, node_id, depth + 1, part))

        return tuple(nodos)

    def build(
        self,
        X: pd.DataFrame,
        y: pd.Series,
        spec: dict[str, PredictorType],
    ) -> TreeModel:
        """Build the complete tree by delegating to prepare() and grow_from()."""
        ctx = self.prepare(X, y, spec)
        nodos = self.grow_from(
            ctx,
            X,
            spec,
            seeds=(GrowSeed(0, None, 0, np.arange(len(X))),),
            depth_limit=self.max_depth,
            first_node_id=1,
        )
        modelo = TreeModel(
            root_id=0, nodes=nodos, method=ctx.method_name,
            params_fingerprint=ctx.fingerprint,
            class_labels=ctx.class_labels,
            target_class=self._target_class,
            target_class_index=0,
            cost_matrix=ctx.active_cost_matrix,
            priors_mode=self._priors_mode,
            priors_vector=self._priors_vector if self._priors_mode == "custom" else (),
            adjust_priors_by_costs=bool(
                self._adjust_priors_by_costs and ctx.non_uniform_costs
            ),
        )
        self._log.info(
            "[builder] arbol %s: %d nodos (%d hojas), fingerprint=%s",
            ctx.method_name, len(nodos), sum(nd.is_leaf for nd in nodos), ctx.fingerprint,
        )
        return modelo

    # ------------------------------------------------------------------

    def _partition(
        self, X: pd.DataFrame, idx: np.ndarray, cfg: SplitConfig
    ) -> list[np.ndarray]:
        """Delegate row partitioning to the module-level ``route_rows`` helper."""
        return route_rows(X, idx, cfg)

    def _method_name(self) -> str:
        explicit_id = getattr(self._engine, "engine_id", None)
        if isinstance(explicit_id, str) and explicit_id.strip():
            return explicit_id.strip()
        cls = type(self._engine).__name__
        if cls == "ChaidEngine":
            return "CHAID_EXHAUSTIVE" if getattr(self._engine, "exhaustive", False) else "CHAID"
        if cls == "CrtEngine":
            return "CRT"
        if cls == "QuestEngine":
            return "QUEST"
        return cls

    def _governance_label(self) -> str:
        """Etiqueta del modo de gobernanza EFECTIVO (para el fingerprint).

        Delega en ``classify_governance_mode`` (BCBS CRE 32.4: BANKING exige
        Jeffreys + pd_floor >= BASEL_PD_FLOOR_MIN; RESEARCH = cruda sin floor;
        CUSTOM = cualquier combinacion intermedia).
        """
        return classify_governance_mode(self.apply_jeffreys, self.pd_floor)

    def _fingerprint(
        self, spec: dict[str, PredictorType], class_labels: tuple[str, ...]
    ) -> str:
        """sha256 (16 hex) del dict canonico determinista.

        Incluye los hiperparametros PUBLICOS del motor (engine_params):
        dos ChaidEngine con alpha_merge distinto NO comparten fingerprint.
        Incluye el modo de gobernanza (Fase 2.1): dos arboles con distinto
        modo NO comparten fingerprint (trazabilidad MRM).

        Phase 3.1: the payload also records target_class,
        target_class_index, class_labels and n_classes. Two trees equal in
        everything except the class of interest do NOT share a fingerprint
        (MRM evidence that the class choice was explicit).
        """
        engine_params = {
            k: str(v) for k, v in sorted(vars(self._engine).items())
            if not k.startswith("_") and not callable(v)
        }
        extras_fn = getattr(self._engine, "_fingerprint_extras", None)
        if callable(extras_fn):
            for k, v in sorted(extras_fn().items()):
                engine_params[str(k)] = str(v)
        payload = {
            "method": self._method_name(),
            "engine_params": engine_params,
            "spec": {k: v.name for k, v in sorted(spec.items())},
            "max_depth": self.max_depth if self.max_depth is not None else "None",
            "min_child_size": self.min_child_size,
            "governance_mode": self._governance_label(),
            "apply_jeffreys": self.apply_jeffreys,
            "pd_floor": self.pd_floor,  # None serializa como null (json)
            "seed": self.seed,
            "target_type": self._target_type.name,
            "target_class": str(self._target_class),
            "target_class_index": 0,
            "class_labels": list(class_labels),
            "n_classes": len(class_labels),
            # Phase 3.2.e: weighting mode in the fingerprint (changes
            # pre-3.2 fingerprints; documented precedent: Phase 3.1)
            "weighted": self._weights is not None,
            "weight_col": self._weight_col,
            "min_child_weight": self._min_child_weight,
            "population_col": self._population_col,
            "population_ok_values": sorted(self._population_ok_values),
        }
        if self.min_parent_size is not None:
            payload["min_parent_size"] = self.min_parent_size
        if self._validation_scheme != "holdout":
            payload["validation_scheme"] = self._validation_scheme
        elif self._train_frac is not None:
            payload["train_frac"] = self._train_frac
        if self._cv_k is not None:
            payload["cv_k"] = self._cv_k
        if self._stratify_by != "count":
            payload["stratify_by"] = self._stratify_by
        if self._cost_matrix and not _is_uniform_cost_matrix(self._cost_matrix):
            payload["cost_matrix"] = [
                [float(v) for v in row] for row in self._cost_matrix
            ]
        if self._priors_mode != "training":
            payload["priors_mode"] = self._priors_mode
            if self._priors_mode == "custom":
                payload["priors_vector"] = [float(v) for v in self._priors_vector]
        if (
            self._adjust_priors_by_costs
            and self._cost_matrix
            and not _is_uniform_cost_matrix(self._cost_matrix)
        ):
            payload["adjust_priors_by_costs"] = True
        blob = json.dumps(payload, sort_keys=True).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()[:16]
