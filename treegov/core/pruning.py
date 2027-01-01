"""Poda coste-complejidad (TreeGov, treegov.core, Fase 1.2).

Breiman, Friedman, Olshen & Stone (1984), "Classification and Regression
Trees", §3.3 & §10.2: para cada nodo interno t con subarbol vivo T_t,

    g(t) = (r(t) - R(T_t)) / (|T_t| - 1)
    r(t)   = min(k_t, n_t - k_t)          # errores por regla de mayoria
    R(T_t) = suma de r(hoja) sobre las hojas vivas del subarbol
    |T_t|  = nº de hojas vivas del subarbol

NOTA de convencion: r(t) se usa en forma de CONTEO (no la forma ponderada
p(t) * r(t) de Breiman et al. 1984, §3.3). Como el factor de escala es comun
a todos los nodos en un mismo arbol, la secuencia de poda (el orden de g) es
identica; solo cambian las unidades de alpha (aqui: errores enteros o masa
ponderada).

Reglas:
  * En cada paso se podan TODOS los nodos cuyo g empata con el minimo
    (convencion de Breiman et al. 1984, §10.2; empates simultaneos).
  * La secuencia termina cuando queda solo la raiz; el ultimo PruneStep
    corresponde a la poda final de la raiz.
  * prune(alpha): devuelve T(alpha) = el ultimo arbol cuyos pasos aplicados
    tienen alpha_k <= alpha (el "mas podado que aun resiste alpha"). Si
    alpha >= alpha del ultimo paso, el resultado es la raiz sola.
    Sobre un modelo de raiz sola: no hay pasos, se devuelve el mismo modelo.
  * La poda REINDEXA los ids (0..m-1, BFS) y reconstruye un TreeModel
    estrictamente valido; hojas nuevas reciben leaf_reason="podado".
  * prune() siempre parte del modelo original recibido: es idempotente por
    contrato (jamás apila podas sobre un arbol ya podado).

Validacion cruzada k-fold y regla 1-SE: aplazadas a Fase 1.3 (documentado;
la API no contiene parametros muertos).

Dependencias: stdlib + numpy/pandas solo via estructuras del modelo.

Fase 3.1 (multiclass): r(t) is defined as n - max(n_events), the
number of rows that do not belong to the modal class. For K=2 this
reduces exactly to min(k, n-k). See docs/3.1_design_multiclass.md §1.

Fase 3.9 (weighted pruning): if ``TreeNode.w_events`` is populated,
r(t) uses the direct weighted mass, r_w(t) = sum(w_events) - max(w_events)
(Breiman, Friedman, Olshen & Stone 1984, §3.3 & §10.2; Heeringa, West &
Berglund 2010, §5.3 — direct weight-mass weighting without Rao-Scott/DEFF
corrections; see docs/3.9_design_interactive_weighted_pruning.md),
coherent with the weighted-Gini growth (Phase 3.2). If ``w_events``
is empty (hand-built nodes), the original count form applies. With
unit weights both forms coincide numerically (parity).
"""

from __future__ import annotations

import logging
import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, replace
from numbers import Real

import numpy as np
import pandas as pd

from .log_config import get_logger
from .tree_builder import (
    TreeModel,
    TreeNode,
    _is_uniform_cost_matrix,
    predict_node_class,
)
from .validation import predict_leaf_assignment

__all__ = ["PruneStep", "PruneRiskStep", "AutoPruneResult", "Pruner"]


@dataclass(frozen=True)
class PruneStep:
    """One weak-link step in the cost-complexity pruning sequence."""

    alpha: float
    n_leaves: int      # leaves after applying this step
    r_subtree: float   # total subtree resubstitution risk after this step


@dataclass(frozen=True)
class PruneRiskStep:
    """One candidate subtree evaluated under validation risk and standard error (DEC-69)."""

    alpha: float
    n_leaves: int
    r_subtree: float
    val_risk: float
    val_se: float
    within_se_rule: bool = False


@dataclass(frozen=True)
class AutoPruneResult:
    """Result of automated m-SE cost-complexity subtree selection (Breiman et al. 1984)."""

    selected_alpha: float
    selected_n_leaves: int
    selected_risk: float
    min_risk_alpha: float
    min_risk: float
    min_risk_se: float
    se_multiplier: float
    threshold_risk: float
    eval_basis: str
    pruned_model: TreeModel
    steps: tuple[PruneRiskStep, ...]


def validate_se_multiplier(se_multiplier: float) -> float:
    """Validate se_multiplier as a finite non-boolean float in [0.0, 2.5]."""
    if (
        isinstance(se_multiplier, (bool, np.bool_))
        or not isinstance(se_multiplier, (Real, np.integer, np.floating))
    ):
        raise ValueError(
            "[pruning] se_multiplier must be a finite float in [0.0, 2.5] "
            f"(received {se_multiplier!r})"
        )
    fval = float(se_multiplier)
    if not math.isfinite(fval) or not (0.0 <= fval <= 2.5):
        raise ValueError(
            "[pruning] se_multiplier must lie in [0.0, 2.5] "
            f"(received {se_multiplier!r})"
        )
    return fval


class Pruner:
    """Secuencia de poda coste-complejidad y seleccion por alpha manual."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._log = logger if logger is not None else get_logger("pruning")

    # ------------------------------------------------------------------
    # estado vivo mutable (solo dentro de una corrida)
    # ------------------------------------------------------------------

    @staticmethod
    def _estado_vivo(model: TreeModel):
        """Mapas mutables: children (lista de hijos vivos) por nodo."""
        return {nd.node_id: list(nd.child_ids) for nd in model.nodes}

    @staticmethod
    def _errores_nodo(nd: TreeNode) -> float:
        """Errores del nodo como hoja (regla de mayoria; Breiman, Friedman,
        Olshen & Stone 1984, §3.3 & §10.2).

        Fase 3.9: si ``w_events`` esta poblado, usa la masa ponderada directa
        r_w(t) = sum(w_events) - max(w_events) (Heeringa, West & Berglund
        2010, §5.3, sin correccion Rao-Scott/DEFF; ver
        docs/3.9_design_interactive_weighted_pruning.md), coherente con el
        crecimiento ponderado del arbol. Si esta vacio (nodos construidos a
        mano en tests), usa el conteo fisico original r(t) = n - max(n_events).
        Con pesos unitarios ambas formas coinciden numericamente (paridad
        pre-3.9).
        """
        if nd.w_events:
            return float(sum(nd.w_events) - max(nd.w_events))
        return float(nd.n - max(nd.n_events))

    @staticmethod
    def _errores_nodo_modelo(model: TreeModel, nd: TreeNode) -> float:
        """Node resubstitution risk honoring active cost_matrix and class priors (DEC-68).

        When uniform costs and 'training' priors are active, reduces identically
        to ``_errores_nodo(nd)`` (sum(w_events) - max(w_events)).
        """
        non_uniform_costs = bool(model.cost_matrix) and not _is_uniform_cost_matrix(
            model.cost_matrix
        )
        if not non_uniform_costs and model.priors_mode == "training":
            return Pruner._errores_nodo(nd)

        root = model.nodes[model.root_id]
        k_cls = len(model.class_labels)
        root_w = (
            tuple(float(v) for v in root.w_events)
            if root.w_events
            else tuple(float(v) for v in root.n_events)
        )
        w_root_total = math.fsum(root_w)
        if w_root_total <= 0.0:
            return 0.0

        if model.priors_mode == "training":
            base_priors = tuple(v / w_root_total for v in root_w)
        elif model.priors_mode == "equal":
            base_priors = tuple(1.0 / k_cls for _ in range(k_cls))
        else:
            base_priors = tuple(float(v) for v in model.priors_vector)

        nd_w = (
            tuple(float(v) for v in nd.w_events)
            if nd.w_events
            else tuple(float(v) for v in nd.n_events)
        )
        scaled_mass = [
            base_priors[j] * (nd_w[j] / root_w[j]) * w_root_total
            if root_w[j] > 0.0
            else 0.0
            for j in range(k_cls)
        ]
        if non_uniform_costs:
            expected_costs = [
                math.fsum(
                    float(model.cost_matrix[j][i]) * scaled_mass[j]
                    for j in range(k_cls)
                )
                for i in range(k_cls)
            ]
            return float(min(expected_costs))
        return float(math.fsum(scaled_mass) - max(scaled_mass))

    @staticmethod
    def _hojas_errores(model: TreeModel, children, nid: int) -> tuple[int, float]:
        """(n_hojas, errores) del subarbol vivo enraizado en nid."""
        if not children[nid]:
            return 1, Pruner._errores_nodo_modelo(model, model.nodes[nid])
        hojas = 0
        err = 0.0
        for cid in children[nid]:
            h_, e_ = Pruner._hojas_errores(model, children, cid)
            hojas += h_
            err += e_
        return hojas, err

    @staticmethod
    def _eliminar_descendientes(children: dict[int, list[int]], nid: int) -> None:
        """Elimina TODAS las claves del subarbol de nid (excepto el propio
        nid). Sin esto, los descendientes quedan inalcanzables pero vivos y
        producen pasos espurios en la secuencia de poda."""
        hijos = children.get(nid, [])
        children[nid] = []
        for cid in hijos:
            Pruner._eliminar_descendientes(children, cid)
            children.pop(cid, None)

    def _paso(self, model: TreeModel, children) -> tuple[float, list[int]] | None:
        """Devuelve (alpha_k, nodos a podar) o None si no hay interno valido.

        Un nodo es interno vivo si tiene hijos en el estado vivo; los
        descendientes de nodos ya podados no estan en el mapa (ver
        _eliminar_descendientes)"""
        g_map: dict[int, float] = {}
        for nid, hijos in children.items():
            if not hijos:
                continue
            hojas, err_sub = self._hojas_errores(model, children, nid)
            if hojas <= 1:
                continue
            r_t = self._errores_nodo_modelo(model, model.nodes[nid])
            raw_g = (r_t - err_sub) / (hojas - 1)
            clamped_g = max(0.0, raw_g)
            g_map[nid] = 0.0 if clamped_g == 0.0 else float(clamped_g)
        if not g_map:
            return None
        root_nd = model.nodes[model.root_id]
        root_mass = (
            math.fsum(root_nd.w_events) if root_nd.w_events else float(root_nd.n)
        )
        inv_mass = 1.0 / root_mass if root_mass > 0.0 else 1.0
        alpha_k = min(g_map.values())
        alpha_k = 0.0 if alpha_k <= 0.0 else float(alpha_k)
        norm_alpha = alpha_k * inv_mass
        podar = [
            nid
            for nid, g in g_map.items()
            if math.isclose(g * inv_mass, norm_alpha, rel_tol=1e-12, abs_tol=1e-15)
        ]
        return alpha_k, podar

    def sequence(self, model: TreeModel) -> tuple[PruneStep, ...]:
        """Secuencia completa de poda (el ultimo paso es la raiz sola)."""
        if len(model.nodes) == 1:
            return ()
        children = self._estado_vivo(model)
        pasos: list[PruneStep] = []
        while True:
            paso = self._paso(model, children)
            if paso is None:
                break
            alpha_k, podables = paso
            for nid in podables:
                self._eliminar_descendientes(children, nid)
            # medir el arbol vivo resultante
            if not children[model.root_id]:
                n_hojas, err = 1, self._errores_nodo_modelo(
                    model, model.nodes[model.root_id]
                )
            else:
                n_hojas, err = self._hojas_errores(
                    model, children, model.root_id
                )
            alpha_out = 0.0 if alpha_k <= 0.0 else float(alpha_k)
            err_out = 0.0 if err <= 0.0 else float(err)
            pasos.append(PruneStep(alpha_out, int(n_hojas), err_out))
            self._log.debug(
                "[prune] paso: alpha=%.6g -> %d hojas, R=%.6g (podados: %s)",
                alpha_k, n_hojas, err, podables,
            )
        return tuple(pasos)

    # ------------------------------------------------------------------

    def prune(self, model: TreeModel, alpha: float) -> TreeModel:
        """T(alpha) con reindexado BFS; idempotente por contrato."""
        if isinstance(alpha, bool) or not math.isfinite(float(alpha)) \
                or float(alpha) < 0.0:
            raise ValueError(f"[pruning] alpha invalido: {alpha!r}")
        alpha = 0.0 if float(alpha) == 0.0 else float(alpha)

        root_nd = model.nodes[model.root_id]
        root_mass = (
            math.fsum(root_nd.w_events) if root_nd.w_events else float(root_nd.n)
        )
        inv_mass = 1.0 / root_mass if root_mass > 0.0 else 1.0
        children = self._estado_vivo(model)
        podados: set[int] = set()
        while True:
            paso = self._paso(model, children)
            if paso is None:
                break
            alpha_k, podables = paso
            norm_ak = alpha_k * inv_mass
            norm_a = alpha * inv_mass
            if norm_ak > norm_a and not math.isclose(
                norm_ak, norm_a, rel_tol=1e-12, abs_tol=1e-15
            ):
                break  # next step exceeds alpha: stop here
            for nid in podables:
                self._eliminar_descendientes(children, nid)
                podados.add(nid)
        if not podados:
            self._log.info(
                "[pruning] alpha=%.6g: ningun paso aplicable -> modelo intacto",
                alpha,
            )
            return model
        return self._rebuild(model, children, alpha)

    # ------------------------------------------------------------------

    def _rebuild(
        self,
        model: TreeModel,
        children: dict[int, list[int]],
        alpha: float,
    ) -> TreeModel:
        """Nuevo TreeModel con ids reindexados 0..m-1 por BFS desde la raiz.

        Los metadatos se heredan del nodo original (n, n_events, pd_jeffreys,
        pd_final, class_labels, w_events); depth/parent_id se recalculan;
        las hojas creadas por la poda reciben leaf_reason="podado"; las
        preexistentes conservan su razon. Nota B18: w_events (Fase 3.2.e)
        se propaga por consistencia; sin efecto numerico.
        """
        mapa: dict[int, int] = {}
        orden: list[int] = []
        cola: deque[int] = deque([model.root_id])
        while cola:
            nid = cola.popleft()
            if nid in mapa:
                continue
            mapa[nid] = len(orden)
            orden.append(nid)
            for cid in children[nid]:
                cola.append(cid)

        nuevos: list[TreeNode] = []
        # depth/parent: por nivel BFS. hijos vivor -> child_ids del mapa.
        depth_v: dict[int, int] = {model.root_id: 0}
        parent_v: dict[int, int | None] = {model.root_id: None}
        for pos, nid in enumerate(orden):
            pid = parent_v[nid]
            for cid in children[nid]:
                depth_v[cid] = depth_v[nid] + 1
                parent_v[cid] = nid
            nd = model.nodes[nid]
            es_hoja = not children[nid]
            nuevos.append(TreeNode(
                node_id=mapa[nid],
                depth=depth_v[nid],
                parent_id=(None if pid is None else mapa[pid]),
                n=nd.n,
                n_events=nd.n_events,
                pd_jeffreys=nd.pd_jeffreys,
                pd_final=nd.pd_final,
                class_labels=nd.class_labels,
                is_leaf=es_hoja,
                split=None if es_hoja else nd.split,
                child_ids=tuple(mapa[c] for c in children[nid]),
                leaf_reason=(
                    "podado" if (es_hoja and nd.child_ids) else nd.leaf_reason
                ),
                w_events=nd.w_events,
                surrogates=() if es_hoja else nd.surrogates,
                predicted_class_index=nd.predicted_class_index,
            ))
        fp = f"{model.params_fingerprint}-p{alpha:.12g}"
        modelo = TreeModel(
            root_id=0, nodes=tuple(nuevos), method=model.method,
            params_fingerprint=fp,
            class_labels=model.class_labels,
            target_class=model.target_class,
            target_class_index=model.target_class_index,
            cost_matrix=model.cost_matrix,
            priors_mode=model.priors_mode,
            priors_vector=model.priors_vector,
            adjust_priors_by_costs=model.adjust_priors_by_costs,
        )
        self._log.info(
            "[pruning] alpha=%.6g: %d -> %d nodos (%d hojas)",
            alpha, len(model.nodes), len(nuevos),
            sum(1 for nd in nuevos if nd.is_leaf),
        )
        return modelo

    # ------------------------------------------------------------------
    # Phase 9.3 (DEC-69): Automated m-SE Cost-Complexity Pruning
    # ------------------------------------------------------------------

    @staticmethod
    def select_by_se_rule(
        steps: Sequence[PruneRiskStep],
        *,
        se_multiplier: float = 1.0,
    ) -> tuple[PruneRiskStep, PruneRiskStep, float]:
        """Select optimal subtree via Breiman et al. (1984, section 3.4.3) m-SE rule.

        Given candidate steps ``(alpha, n_leaves, r_subtree, val_risk, val_se)``:
          1. Locate minimum validation risk step ``min_step`` (tie-break: smallest
             ``n_leaves``, then largest ``alpha``).
          2. Compute risk ceiling ``tau = min_step.val_risk + se_multiplier * min_step.val_se``.
          3. Choose the smallest subtree (fewest ``n_leaves``; tie-break: largest
             ``alpha``) satisfying ``step.val_risk <= tau + 1e-12``.

        Returns ``(selected_step, min_step, threshold_risk)``.
        """
        mult = validate_se_multiplier(se_multiplier)
        if not steps:
            raise ValueError("[pruning] select_by_se_rule requires at least one step")
        for idx, step in enumerate(steps):
            if not math.isfinite(float(step.val_risk)) or float(step.val_risk) < 0.0:
                raise ValueError(
                    f"[pruning] step[{idx}].val_risk must be finite and >= 0 "
                    f"(received {step.val_risk!r})"
                )
            if not math.isfinite(float(step.val_se)) or float(step.val_se) < 0.0:
                raise ValueError(
                    f"[pruning] step[{idx}].val_se must be finite and >= 0 "
                    f"(received {step.val_se!r})"
                )

        min_val_risk = min(float(s.val_risk) for s in steps)
        min_candidates = [
            s for s in steps if float(s.val_risk) <= min_val_risk + 1e-12
        ]
        min_step = min(
            min_candidates, key=lambda s: (int(s.n_leaves), -float(s.alpha))
        )
        threshold_risk = float(min_step.val_risk) + mult * float(min_step.val_se)
        eligible = [
            s for s in steps if float(s.val_risk) <= threshold_risk + 1e-12
        ]
        selected_step = min(
            eligible, key=lambda s: (int(s.n_leaves), -float(s.alpha))
        )
        return selected_step, min_step, float(threshold_risk)

    @staticmethod
    def compute_validation_losses(
        model: TreeModel,
        X_val: pd.DataFrame,
        y_val: np.ndarray,
        *,
        weights: np.ndarray | None = None,
        cost_matrix: Sequence[Sequence[float]] | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Compute per-observation losses L_i(T) and weights on routed validation rows.

        ``y_val`` must carry canonical class indices ``0..K-1`` (index 0 = target_class).
        """
        y_arr = np.asarray(y_val, dtype=np.int64)
        k_cls = len(model.class_labels)
        if y_arr.ndim != 1 or len(y_arr) != len(X_val):
            raise ValueError(
                "[pruning] y_val must be a 1-D vector matching len(X_val)"
            )
        if len(y_arr) == 0:
            raise ValueError("[pruning] validation sample cannot be empty")
        if ((y_arr < 0) | (y_arr >= k_cls)).any():
            raise ValueError(
                f"[pruning] y_val must contain canonical class indices in 0..{k_cls - 1}"
            )
        if weights is not None:
            w_arr = np.asarray(weights, dtype=float)
            if w_arr.ndim != 1 or w_arr.size != len(X_val):
                raise ValueError(
                    "[pruning] weights must be a 1-D vector matching len(X_val)"
                )
            if not np.all(np.isfinite(w_arr)) or not np.all(w_arr > 0.0):
                raise ValueError(
                    "[pruning] weights must be finite and strictly positive"
                )
        else:
            w_arr = np.ones(len(X_val), dtype=float)

        assign = predict_leaf_assignment(model, X_val, unseen_policy="exclude")
        routed = assign >= 0
        if not np.any(routed):
            raise ValueError(
                "[pruning] no validation rows could be routed for auto-pruning"
            )
        leaf_ids = assign[routed]
        y_r = y_arr[routed]
        w_r = w_arr[routed]

        eff_cm = cost_matrix if cost_matrix is not None else (model.cost_matrix or None)
        has_eff_cm = eff_cm is not None and np.asarray(eff_cm, dtype=float).size > 0
        non_uniform_cm = has_eff_cm and not _is_uniform_cost_matrix(eff_cm)

        explicit_cm_differs = False
        if cost_matrix is not None:
            cm_arr = np.asarray(cost_matrix, dtype=float)
            model_cm = model.cost_matrix or None
            if model_cm is None:
                explicit_cm_differs = non_uniform_cm
            else:
                m_arr = np.asarray(model_cm, dtype=float)
                explicit_cm_differs = (
                    cm_arr.shape != m_arr.shape
                    or not np.allclose(cm_arr, m_arr, rtol=1e-12, atol=1e-12)
                )

        k_cls = len(model.class_labels)
        root_nd = model.nodes[model.root_id]
        root_weights = (
            root_nd.w_events
            if root_nd.w_events
            else tuple(float(c) for c in root_nd.n_events)
        )
        base_priors: tuple[float, ...] | None = None
        if model.priors_mode == "equal":
            base_priors = tuple(1.0 / k_cls for _ in range(k_cls))
        elif model.priors_mode == "custom" and len(model.priors_vector) == k_cls:
            base_priors = tuple(float(v) for v in model.priors_vector)

        leaf_pred: dict[int, int] = {}
        for nd in model.nodes:
            if not nd.is_leaf:
                continue
            if nd.predicted_class_index is not None and not explicit_cm_differs:
                leaf_pred[nd.node_id] = int(nd.predicted_class_index)
                continue
            if explicit_cm_differs and base_priors is not None:
                nd_weights = (
                    nd.w_events
                    if nd.w_events
                    else tuple(float(c) for c in nd.n_events)
                )
                joint = np.array(
                    [
                        base_priors[j] * (float(nd_weights[j]) / float(root_weights[j]))
                        if float(root_weights[j]) > 0.0
                        else 0.0
                        for j in range(k_cls)
                    ],
                    dtype=float,
                )
                j_sum = float(joint.sum())
                pred_probs: Sequence[float] = (
                    tuple(float(v / j_sum) for v in joint)
                    if j_sum > 0.0
                    else nd.pd_final
                )
            else:
                pred_probs = nd.pd_final
            if non_uniform_cm:
                leaf_pred[nd.node_id] = predict_node_class(pred_probs, eff_cm)
            else:
                leaf_pred[nd.node_id] = int(np.argmax(pred_probs))

        y_pred = np.fromiter(
            (leaf_pred[int(lid)] for lid in leaf_ids),
            dtype=np.int64,
            count=int(leaf_ids.size),
        )
        if non_uniform_cm:
            c_mat = np.asarray(eff_cm, dtype=float)
            losses = c_mat[y_r, y_pred].astype(float)
        else:
            losses = (y_pred != y_r).astype(float)
        return losses, w_r

    @staticmethod
    def risk_and_se_from_losses(
        losses: np.ndarray, weights: np.ndarray
    ) -> tuple[float, float]:
        """Compute scale-invariant weighted risk R and standard error SE(R).

        Formulas (Breiman et al. 1984, section 3.4.3 eq. 3.6 & section 11.5 eq. 11.4):
            R     = (sum_i w_i * L_i) / W
            SE(R) = sqrt( sum_i w_i^2 * (L_i - R)^2 / W^2 )

        For unweighted 0-1 loss (w_i = 1, L_i in {0, 1}), reduces identically to
        sqrt(R * (1 - R) / N).
        """
        l_arr = np.asarray(losses, dtype=float)
        w_arr = np.asarray(weights, dtype=float)
        if l_arr.size == 0 or l_arr.size != w_arr.size:
            raise ValueError("[pruning] losses and weights must be non-empty and equal length")
        w_sum = float(w_arr.sum())
        if w_sum <= 0.0 or not math.isfinite(w_sum):
            raise ValueError("[pruning] total validation weight must be finite and > 0")
        risk = float((w_arr * l_arr).sum() / w_sum)
        diff = l_arr - risk
        var_num = float(((w_arr * diff) ** 2).sum())
        se = math.sqrt(max(var_num, 0.0)) / w_sum
        return float(risk), float(se)

    def evaluate_holdout_sequence(
        self,
        model: TreeModel,
        X_val: pd.DataFrame,
        y_val: np.ndarray,
        *,
        weights: np.ndarray | None = None,
        cost_matrix: Sequence[Sequence[float]] | None = None,
        se_multiplier: float = 1.0,
    ) -> AutoPruneResult:
        """Evaluate every cost-complexity subtree on a held-out sample and apply m-SE rule.

        ``y_val`` must carry canonical class indices ``0..K-1`` (index 0 = target_class).
        """
        mult = validate_se_multiplier(se_multiplier)
        base_seq = self.sequence(model)

        n_leaves_max = sum(1 for nd in model.nodes if nd.is_leaf)
        r_max = math.fsum(
            self._errores_nodo_modelo(model, nd)
            for nd in model.nodes
            if nd.is_leaf
        )

        candidates: list[tuple[float, int, float, TreeModel]] = [
            (0.0, int(n_leaves_max), float(r_max), model)
        ]
        for step in base_seq:
            pruned_sub = self.prune(model, step.alpha)
            candidates.append(
                (
                    float(step.alpha),
                    int(step.n_leaves),
                    float(step.r_subtree),
                    pruned_sub,
                )
            )

        raw_steps: list[PruneRiskStep] = []
        models_by_idx: list[TreeModel] = []
        for alpha_m, n_leaves_m, r_sub_m, sub_model in candidates:
            losses, w_r = self.compute_validation_losses(
                sub_model,
                X_val,
                y_val,
                weights=weights,
                cost_matrix=cost_matrix,
            )
            val_risk, val_se = self.risk_and_se_from_losses(losses, w_r)
            raw_steps.append(
                PruneRiskStep(
                    alpha=alpha_m,
                    n_leaves=n_leaves_m,
                    r_subtree=r_sub_m,
                    val_risk=val_risk,
                    val_se=val_se,
                    within_se_rule=False,
                )
            )
            models_by_idx.append(sub_model)

        selected_raw, min_raw, threshold_risk = self.select_by_se_rule(
            raw_steps, se_multiplier=mult
        )
        annotated_steps = tuple(
            replace(
                st,
                within_se_rule=(float(st.val_risk) <= threshold_risk + 1e-12),
            )
            for st in raw_steps
        )
        selected_idx = raw_steps.index(selected_raw)
        selected_model = models_by_idx[selected_idx]
        return AutoPruneResult(
            selected_alpha=float(selected_raw.alpha),
            selected_n_leaves=int(selected_raw.n_leaves),
            selected_risk=float(selected_raw.val_risk),
            min_risk_alpha=float(min_raw.alpha),
            min_risk=float(min_raw.val_risk),
            min_risk_se=float(min_raw.val_se),
            se_multiplier=float(mult),
            threshold_risk=float(threshold_risk),
            eval_basis="holdout",
            pruned_model=selected_model,
            steps=annotated_steps,
        )
