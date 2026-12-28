"""Particion train/test estratificada exacta y CV k-fold (TreeGov, treegov.core, Fase 1).

Metodo de asignacion proporcional de Hamilton-Hare (largest remainder) por
estrato: cuotas ideales Q_k = n_k * train_frac, asignacion base floor(Q_k),
y el resto R = round(N*frac) - sum(floors) se reparte (+1 por estrato) a las
clases con mayor fraccion residual (empate -> menor orden de clase:
determinista).

Referencias metodologicas y regulatorias:
  - Kohavi, R. (1995). "A study of cross-validation and bootstrap for
    accuracy estimation and model selection". IJCAI, 1137-1143 (holdout y
    validacion cruzada k-fold estratificados).
  - Metodo de asignacion proporcional de Hamilton-Hare (largest remainder);
    ver docs/methodology.md §7 y §7.2.
  - SR 11-7 / OCC 2011-12 (separacion estricta train/test sin fugas de
    informacion para validacion independiente fuera de muestra).

Extraido del orquestador (treegov.py) en la Fase 1 para poder reutilizarlo
dentro del flujo transaccional (session_state.py). Determinista con
np.random.default_rng(seed).
"""

from __future__ import annotations

import logging
from typing import Literal

import numpy as np
import pandas as pd

from .log_config import get_logger

__all__ = ["stratified_split", "stratified_kfold"]

_VALID_STRATIFY_BY: frozenset[str] = frozenset({"count", "weight"})


def _validate_weights_vector(weights: np.ndarray, n_total: int) -> np.ndarray:
    """Validate a 1D strictly positive finite sample-weight vector."""
    w = np.asarray(weights, dtype=float)
    if w.ndim != 1:
        raise ValueError(f"[splitting] weights must be 1D: ndim={w.ndim}")
    if len(w) != n_total:
        raise ValueError(
            f"[splitting] weights length {len(w)} != len(y) {n_total}"
        )
    if not np.isfinite(w).all():
        raise ValueError("[splitting] weights contain non-finite values")
    if not (w > 0.0).all():
        raise ValueError("[splitting] weights must be strictly positive")
    return w


def _validate_stratify_by(
    stratify_by: object, weights: np.ndarray | None
) -> str:
    """Validate stratify_by mode and fail-fast if weight mode lacks weights."""
    if not isinstance(stratify_by, str) or stratify_by not in _VALID_STRATIFY_BY:
        raise ValueError(
            f"[splitting] stratify_by must be 'count' or 'weight' "
            f"(received {stratify_by!r})"
        )
    if stratify_by == "weight" and weights is None:
        raise ValueError(
            "[splitting] stratify_by='weight' requires a non-None weights array"
        )
    return stratify_by


def stratified_split(
    y: pd.Series,
    train_frac: float,
    seed: int,
    log: logging.Logger | None = None,
    *,
    weights: np.ndarray | None = None,
    stratify_by: Literal["count", "weight"] = "count",
) -> tuple[np.ndarray, np.ndarray]:
    """Return disjoint positional (train, test) indices covering 0..N-1.

    Supports two stratification modes (DEC-70):
      - ``stratify_by="count"`` (default): exact Hamilton-Hare (largest
        remainder) stratification on physical row counts per class (Kohavi 1995;
        bit-for-bit identical to pre-9.3 behavior).
      - ``stratify_by="weight"``: scale-invariant deterministic per-class
        weighted mass balancing (LPT descending-weight order with normalized
        relative mass deficit tracking and Check B2 >= 2 physical rows reserve
        on both train and test; requires non-None strictly positive ``weights``).
    """
    if log is None:
        log = get_logger("splitting")
    if isinstance(train_frac, bool) or not isinstance(
        train_frac, (int, float, np.integer, np.floating)
    ):
        raise ValueError(
            f"[splitting] train_frac must be numeric: {train_frac!r}"
        )
    tf = float(train_frac)
    if not (0.0 < tf < 1.0):
        raise ValueError(f"[splitting] train_frac out of (0, 1): {train_frac!r}")
    if not isinstance(seed, (int, np.integer)) or isinstance(seed, bool):
        raise ValueError(f"[splitting] seed must be an integer: {seed!r}")

    mode = _validate_stratify_by(stratify_by, weights)

    ys = pd.Series(y)
    if ys.isna().any():
        raise ValueError("[splitting] y contains NaN/missing values")
    yv = ys.to_numpy()
    classes = np.unique(yv)
    n_clases = len(classes)
    n_total = len(yv)
    if n_total == 0:
        raise ValueError("[splitting] y is empty")

    w: np.ndarray | None = (
        _validate_weights_vector(weights, n_total)
        if weights is not None
        else None
    )

    rng = np.random.default_rng(seed)

    if mode == "weight":
        if w is None:
            raise ValueError(
                "[splitting] stratify_by='weight' requires a non-None weights array"
            )
        train_list: list[int] = []
        test_list: list[int] = []
        test_frac = 1.0 - tf
        for clase in classes:
            idx_c = np.flatnonzero(yv == clase)
            n_c = len(idx_c)
            if n_c < 4:
                raise ValueError(
                    f"[splitting] check B2: class {clase!r} has {n_c} rows "
                    "(minimum 4 required to guarantee >= 2 rows on each side)"
                )
            w_c = w[idx_c]
            w_norm = w_c / float(w_c.sum())
            tie_keys = rng.random(n_c)
            order = sorted(
                range(n_c),
                key=lambda pos: (-float(w_norm[pos]), float(tie_keys[pos]), int(idx_c[pos])),
            )
            m_tr = 0.0
            m_te = 0.0
            n_tr = 0
            n_te = 0
            for step, pos in enumerate(order):
                rem = n_c - step
                wi = float(w_norm[pos])
                row_idx = int(idx_c[pos])
                if n_tr < 2 and rem <= (2 - n_tr):
                    go_train = True
                elif n_te < 2 and rem <= (2 - n_te):
                    go_train = False
                else:
                    d_tr = (tf - m_tr) / tf
                    d_te = (test_frac - m_te) / test_frac
                    go_train = d_tr >= d_te
                if go_train:
                    train_list.append(row_idx)
                    m_tr += wi
                    n_tr += 1
                else:
                    test_list.append(row_idx)
                    m_te += wi
                    n_te += 1
        idx_train = np.sort(np.asarray(train_list, dtype=int))
        idx_test = np.sort(np.asarray(test_list, dtype=int))
    else:
        n_train_obj = int(round(n_total * tf))
        permutadas: list[np.ndarray] = []
        partes: list[np.ndarray] = []
        fracs: list[float] = []
        totals: list[int] = []
        for clase in classes:
            idx_c = np.flatnonzero(yv == clase)
            idx_c = idx_c[rng.permutation(len(idx_c))]
            permutadas.append(idx_c)
            q = len(idx_c) * tf
            f = int(np.floor(q))
            partes.append(idx_c[: min(f, len(idx_c))])
            fracs.append(q - f)
            totals.append(len(idx_c))

        r = n_train_obj - sum(len(p) for p in partes)
        if not (0 <= r <= n_clases):
            raise ValueError(
                f"[splitting] invalid stratification remainder: r={r}, "
                f"n_classes={n_clases}"
            )
        orden = sorted(range(n_clases), key=lambda i: (-fracs[i], i))
        for i in orden[:r]:
            partes[i] = permutadas[i][: min(len(partes[i]) + 1, totals[i])]

        idx_train = np.sort(np.concatenate(partes))
        mask = np.zeros(n_total, dtype=bool)
        mask[idx_train] = True
        idx_test = np.flatnonzero(~mask)

    # Check B2 (weighted mode only): each class must have >= 2 physical rows
    # in both train and test. Unweighted mode preserves pre-3.2 parity.
    if w is not None:
        for clase in classes:
            n_tr = int(np.sum(yv[idx_train] == clase))
            n_te = int(np.sum(yv[idx_test] == clase))
            if n_tr < 2 or n_te < 2:
                raise ValueError(
                    f"[splitting] check B2: class {clase!r} has "
                    f"{n_tr} rows in train and {n_te} in test "
                    "(minimum 2 required on each side)"
                )

    log.info(
        "[splitting] N=%d -> train=%d (%.2f%%) test=%d (seed=%d, classes=%d, stratify_by=%s)",
        n_total, len(idx_train), 100.0 * len(idx_train) / n_total,
        len(idx_test), seed, n_clases, mode,
    )
    return idx_train, idx_test


def stratified_kfold(
    y: pd.Series,
    k: int,
    seed: int,
    log: logging.Logger | None = None,
    *,
    weights: np.ndarray | None = None,
    stratify_by: Literal["count", "weight"] = "count",
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return k disjoint stratified (train_idx, val_idx) fold pairs.

    Supports two stratification modes (DEC-70):
      - ``stratify_by="count"`` (default): round-robin stratified assignment on
        physical row counts per class (Kohavi 1995; bit-for-bit identical to
        pre-9.3 behavior).
      - ``stratify_by="weight"``: scale-invariant deterministic Longest-
        Processing-Time (LPT; Graham 1969) assignment balancing weighted class
        mass across folds while guaranteeing >= 1 physical row per class in
        each fold whenever n_c >= k.
    """
    if log is None:
        log = get_logger("splitting")
    if isinstance(k, bool) or not isinstance(k, (int, np.integer)):
        raise ValueError(f"[splitting] k must be an integer: {k!r}")
    k_int = int(k)
    if not 2 <= k_int <= 20:
        raise ValueError(f"[splitting] k out of [2, 20]: {k!r}")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise ValueError(f"[splitting] seed must be an integer: {seed!r}")

    mode = _validate_stratify_by(stratify_by, weights)

    ys = pd.Series(y)
    if ys.isna().any():
        raise ValueError("[splitting] y contains NaN/missing values")
    yv = ys.to_numpy()
    n_total = len(yv)
    if n_total == 0:
        raise ValueError("[splitting] y is empty")

    w: np.ndarray | None = (
        _validate_weights_vector(weights, n_total)
        if weights is not None
        else None
    )

    rng = np.random.default_rng(seed)
    partes: list[list[int]] = [[] for _ in range(k_int)]
    classes = np.unique(yv)
    for clase in classes:
        idx_c = np.flatnonzero(yv == clase)
        n_c = len(idx_c)
        if n_c < k_int:
            raise ValueError(
                f"[splitting] class {clase!r} has {n_c} rows; "
                f"at least k={k_int} required to stratify"
            )
        if mode == "weight":
            if w is None:
                raise ValueError(
                    "[splitting] stratify_by='weight' requires a non-None weights array"
                )
            w_c = w[idx_c]
            w_norm = w_c / float(w_c.sum())
            tie_keys = rng.random(n_c)
            order = sorted(
                range(n_c),
                key=lambda pos: (-float(w_norm[pos]), float(tie_keys[pos]), int(idx_c[pos])),
            )
            fold_mass = [0.0] * k_int
            fold_cnt = [0] * k_int
            for step, pos in enumerate(order):
                rem = n_c - step
                empty_folds = [f for f in range(k_int) if fold_cnt[f] == 0]
                if empty_folds and rem <= len(empty_folds):
                    chosen = min(
                        empty_folds,
                        key=lambda f: (fold_mass[f], fold_cnt[f], f),
                    )
                else:
                    chosen = min(
                        range(k_int),
                        key=lambda f: (fold_mass[f], fold_cnt[f], f),
                    )
                partes[chosen].append(int(idx_c[pos]))
                fold_mass[chosen] += float(w_norm[pos])
                fold_cnt[chosen] += 1
        else:
            idx_c = idx_c[rng.permutation(n_c)]
            for pos, idx in enumerate(idx_c):
                partes[pos % k_int].append(int(idx))

    todos = np.arange(n_total, dtype=int)
    folds: list[tuple[np.ndarray, np.ndarray]] = []
    for parte in partes:
        idx_val = np.asarray(sorted(parte), dtype=int)
        idx_train = np.setdiff1d(todos, idx_val, assume_unique=False)
        folds.append((idx_train, idx_val))

    log.info(
        "[splitting] stratified_kfold N=%d k=%d (seed=%d, classes=%d, stratify_by=%s)",
        n_total, k_int, int(seed), len(classes), mode,
    )
    return folds
