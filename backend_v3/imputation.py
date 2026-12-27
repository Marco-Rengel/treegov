"""Anti-leakage train-only imputation (TreeGov, backend_v3).

Regulatory and methodological grounding:
  - SR 11-7 / OCC 2011-12: strict separation between development and
    validation folds (train-only anti-leakage).
  - docs/methodology.md §5 (anti-leakage rule, DEC-78 ordinal mode imputation,
    and deterministic tie-breaking) and §5.4 (outlier policy: arithmetic mean
    is sensitive to finite extreme values; TreeGov performs no silent
    winsorizing and enforces fail-fast rejection of +/-inf while the analyst
    manages domain capping upstream).

Policy (DEC-78):
  - PredictorType.CONTINUOUS -> training-set arithmetic mean (numeric dtype).
  - PredictorType.ORDINAL    -> training-set mode for ALL ordinal columns
    (both numeric-coded and symbolic), preserving exact observed ordinal
    categories without fabricating fractional means. Numeric ordinal columns
    still reject +/-inf fail-fast in fit() and transform().
  - PredictorType.NOMINAL    -> training-set mode. Tie-breaking: smallest
    orderable label; if labels are not mutually comparable, first by
    sequential order of appearance.

Hard guards:
  - Spec column missing in X_train      -> ValueError
  - Column 100% NaN in X_train          -> ValueError
  - Non-finite values (+/-inf) in col   -> ValueError (in fit and transform)
  - Spec column missing in X            -> ValueError (in transform)
  - transform() or spec before fit()    -> RuntimeError
  - Extra columns in X not in spec are left untouched.
"""

from __future__ import annotations

import logging
from collections.abc import Hashable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .log_config import get_logger
from .types import PredictorType

__all__ = ["ImputationSpec", "TrainOnlyImputer"]


@dataclass(frozen=True)
class ImputationSpec:
    """Reglas de imputacion ajustadas SOLO con train (evidencia auditable)."""

    means: dict[str, float]
    modes: dict[str, Hashable]
    fitted_n: int


class TrainOnlyImputer:
    """Aprende medias/modos de train y los aplica sin recalcular."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._log = logger if logger is not None else get_logger("imputation")
        self._spec: ImputationSpec | None = None

    @classmethod
    def from_spec(
        cls, spec: ImputationSpec, logger: logging.Logger | None = None
    ) -> TrainOnlyImputer:
        """Reconstruct a fitted TrainOnlyImputer directly from a persisted ImputationSpec."""
        if not isinstance(spec, ImputationSpec):
            raise TypeError(
                f"[imputer] expected ImputationSpec, got {type(spec).__name__}"
            )
        inst = cls(logger=logger)
        inst._spec = spec
        return inst

    @property
    def spec(self) -> ImputationSpec:
        """Fitted imputation specification (raises RuntimeError before fit)."""
        if self._spec is None:
            raise RuntimeError("TrainOnlyImputer: transform/spec before fit()")
        return self._spec

    def fit(
        self, X_train: pd.DataFrame, spec: dict[str, PredictorType]
    ) -> ImputationSpec:
        """Compute imputation rules exclusively on X_train (DEC-78)."""
        means: dict[str, float] = {}
        modes: dict[str, Hashable] = {}
        for col, ptype in spec.items():
            if col not in X_train.columns:
                raise ValueError(f"[imputer] column missing in train: {col!r}")
            if not isinstance(ptype, PredictorType):
                raise TypeError(f"[imputer] invalid PredictorType for {col!r}: {ptype!r}")
            s = X_train[col].dropna()
            if len(s) == 0:
                raise ValueError(
                    f"[imputer] column {col!r} is 100% NaN in train: cannot impute"
                )
            is_num = pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)
            if is_num and ptype in (PredictorType.CONTINUOUS, PredictorType.ORDINAL):
                vals = s.to_numpy(dtype=float)
                if not np.all(np.isfinite(vals)):
                    raise ValueError(
                        f"[imputer] column {col!r} contains non-finite values (+/-inf)"
                    )
            if ptype in (PredictorType.NOMINAL, PredictorType.ORDINAL) or not is_num:
                modes[col] = self._mode(s)
            else:
                means[col] = float(s.to_numpy(dtype=float).mean())
        self._spec = ImputationSpec(
            means=means, modes=modes, fitted_n=int(len(X_train))
        )
        self._log.info(
            "[imputer] fit on train (n=%d): %d means, %d modes",
            len(X_train), len(means), len(modes),
        )
        return self._spec

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        """Apply train-fitted imputation rules to X (train/test/OOS/OOT/batch)."""
        spec = self.spec  # RuntimeError if not fitted
        out = X.copy()
        rules = [(c, v) for c, v in spec.means.items()] + [
            (c, v) for c, v in spec.modes.items()
        ]
        for col, fill in rules:
            if col not in out.columns:
                raise ValueError(f"[imputer] column missing in transform: {col!r}")
            is_num = (
                pd.api.types.is_numeric_dtype(out[col])
                and not pd.api.types.is_bool_dtype(out[col])
            )
            if col in spec.means or is_num:
                vals = out[col].dropna().to_numpy(dtype=float)
                if vals.size > 0 and not np.all(np.isfinite(vals)):
                    raise ValueError(
                        f"[imputer] column {col!r} contains non-finite values (+/-inf) in transform"
                    )
            n_na = int(out[col].isna().sum())
            if n_na:
                out[col] = out[col].fillna(fill)
                self._log.debug(
                    "[imputer] %r: imputed %d missing values with %r (train-only)",
                    col, n_na, fill,
                )
        return out

    @staticmethod
    def _mode(s: pd.Series) -> Hashable:
        """Deterministic O(N) mode via C-vectorized value_counts.

        Tie-breaking: smallest orderable label; if labels are not mutually
        comparable, first by sequential order of appearance in ``s``.
        """
        vc = s.value_counts()
        top = vc.max()
        candidates = vc[vc == top].index.tolist()
        try:
            winner = sorted(candidates)[0]
        except TypeError:
            cand_set = set(candidates)
            winner = None
            for v in s:
                if v in cand_set:
                    winner = v
                    break
            if winner is None:
                raise RuntimeError("[imputer] unreachable empty mode candidate set")
        if isinstance(winner, np.generic):
            return winner.item()
        return winner
