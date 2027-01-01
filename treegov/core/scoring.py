"""Batch scoring and Champion-Challenger comparison for TreeGov models.

Applies a frozen ``TreeModel`` and its ``ImputationSpec`` to any supported
Group 1 tabular input file in chunks (``.csv``, ``.csv.gz``, ``.tsv``,
``.txt``, ``.xlsx``, ``.parquet``, ``.feather``) without retraining or
refitting imputation, preserves raw input columns, and publishes atomic
``.csv`` or ``.parquet`` output files (DEC-85).
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ._io_tabular import SUPPORTED_BATCH_OUTPUT_SUFFIXES, iter_tabular_chunks
from .imputation import ImputationSpec, TrainOnlyImputer
from .tree_builder import TreeModel
from .types import PredictorType
from .validation import compute_oos_metrics, predict_leaf_assignment, predict_pd

__all__ = [
    "ScoringBundle",
    "BatchScoreSummary",
    "ChampionChallengerRequest",
    "ChampionChallengerResult",
    "score_batch_to_csv",
    "compare_champion_challenger",
]

_FORMULA_PREFIXES: tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")
_PURE_NEGATIVE_NUMBER_RE = re.compile(
    r"^-(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$"
)


@dataclass(frozen=True)
class ScoringBundle:
    """Immutable context required to reproduce scoring for a trained model."""

    model: TreeModel
    imputation: ImputationSpec
    predictor_spec: tuple[tuple[str, PredictorType], ...]
    target_classes: tuple
    target_class: int | str


@dataclass(frozen=True)
class BatchScoreSummary:
    """Bounded summary of a completed batch scoring execution."""

    input_path: str
    output_path: str
    model_fingerprint: str
    unseen_policy: str
    chunksize: int
    total_rows: int
    scored_rows: int
    excluded_rows: int
    majority_fallback_rows: int
    imputation_counts: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class ChampionChallengerRequest:
    """Immutable request to compare two models on a labeled dataset."""

    champion: ScoringBundle
    challenger: ScoringBundle
    dataset: pd.DataFrame
    target: str
    weight_col: str | None = None
    unseen_policy: str = "exclude"
    n_groups: int = 10


@dataclass(frozen=True)
class ChampionChallengerResult:
    """Comparative metrics computed on the common routable intersection."""

    champion_fingerprint: str
    challenger_fingerprint: str
    n_total: int
    n_common_routed: int
    champion_coverage: float
    challenger_coverage: float
    metrics: tuple[tuple[str, float | None, float | None, float | None], ...]
    champion_governance_mode: str = ""
    challenger_governance_mode: str = ""


def _format_category(value: object) -> str:
    """Represent a category as a readable literal rather than a NumPy scalar."""
    if isinstance(value, np.generic):
        value = value.item()
    return repr(value)


def _is_finite_negative_number(text: str) -> bool:
    """Return True strictly for finite pure negative numeric literals."""
    if not _PURE_NEGATIVE_NUMBER_RE.match(text):
        return False
    try:
        return math.isfinite(float(text))
    except ValueError:
        return False


def _sanitize_csv_formula_cell(value: object) -> object:
    """Prefix non-numeric spreadsheet formula strings with a leading quote."""
    if not isinstance(value, str) or not value:
        return value
    if _is_finite_negative_number(value):
        return value
    stripped = value.lstrip(" \t\r\n")
    if value[0] in _FORMULA_PREFIXES or (
        stripped and stripped[0] in _FORMULA_PREFIXES
    ):
        return f"'{value}"
    return value


def _sanitize_csv_chunk(df: pd.DataFrame) -> pd.DataFrame:
    """Protect headers and string/object/categorical columns against CSV formula injection."""
    safe = df.copy()
    sanitized_columns = [
        _sanitize_csv_formula_cell(col) if isinstance(col, str) else col
        for col in safe.columns
    ]
    if safe.shape[1] == 0:
        safe.columns = sanitized_columns
        return safe
    new_cols: list[pd.Series] = []
    for idx in range(safe.shape[1]):
        series = safe.iloc[:, idx]
        if isinstance(series.dtype, pd.CategoricalDtype):
            new_cols.append(series.astype(object).map(_sanitize_csv_formula_cell))
        elif pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(
            series
        ):
            new_cols.append(series.map(_sanitize_csv_formula_cell))
        else:
            new_cols.append(series)
    out = pd.concat(new_cols, axis=1)
    out.columns = sanitized_columns
    return out


def _generate_rule_path(model: TreeModel, leaf_id: int) -> str:
    """Return the canonical root-to-leaf rule path in readable format.

    Thresholds use ``<=``/``>``, CHAID bins use ``(a, b]`` intervals, and
    categorical splits display only the set for the traversed branch.
    """
    parent_by_id: dict[int, int] = {}
    for node in model.nodes:
        for child_id in node.child_ids:
            parent_by_id[child_id] = node.node_id

    path_ids = [int(leaf_id)]
    current = int(leaf_id)
    while current != model.root_id:
        if current not in parent_by_id:
            raise ValueError(
                f"[scoring] node {current} is disconnected from root {model.root_id}"
            )
        current = parent_by_id[current]
        path_ids.append(current)
    path_ids.reverse()

    conditions: list[str] = []
    for parent_id, child_id in zip(path_ids, path_ids[1:]):
        parent = model.nodes[parent_id]
        if parent.split is None:
            raise ValueError(f"[scoring] internal node {parent_id} has no SplitConfig")
        split = parent.split
        try:
            branch_index = parent.child_ids.index(child_id)
        except ValueError:
            raise ValueError(
                f"[scoring] node {child_id} is not a child of {parent_id}"
            ) from None
        predictor = split.predictor

        if split.threshold is not None:
            threshold = str(float(split.threshold))
            if branch_index == 0:
                conditions.append(f"{predictor} <= {threshold}")
            elif branch_index == 1:
                conditions.append(f"{predictor} > {threshold}")
            else:
                raise ValueError(
                    f"[scoring] threshold split has invalid branch index {branch_index}"
                )
            continue

        if split.bin_edges:
            if split.branches is None:
                raise ValueError("[scoring] split has bin_edges without branches")
            branch = split.branches[branch_index]
            bins = sorted(int(str(label).split("_", 1)[1]) for label in branch)
            if not bins:
                raise ValueError("[scoring] CHAID branch has no bins")
            lo, hi = bins[0], bins[-1]
            edges = split.bin_edges
            if hi == len(edges):
                lower = str(float(edges[lo - 1]))
                conditions.append(f"{predictor} > {lower}")
            elif lo == 0:
                upper = str(float(edges[hi]))
                conditions.append(f"{predictor} <= {upper}")
            else:
                lower = str(float(edges[lo - 1]))
                upper = str(float(edges[hi]))
                conditions.append(f"{predictor} in ({lower}, {upper}]")
            continue

        if split.branches is not None:
            values = ", ".join(
                _format_category(value) for value in split.branches[branch_index]
            )
            conditions.append(f"{predictor} in {{{values}}}")
            continue

        raise ValueError(
            f"[scoring] split on {predictor!r} has no threshold, bins, or categories"
        )

    conditions.append(f"Hoja {int(leaf_id)}")
    return " → ".join(conditions)


def _apply_imputation(spec: ImputationSpec, work_df: pd.DataFrame) -> pd.DataFrame:
    """Apply frozen train-only imputation and categorical normalization (DEC-83)."""
    return TrainOnlyImputer.from_spec(spec).transform(work_df)


def _score_chunk(
    bundle: ScoringBundle,
    chunk: pd.DataFrame,
    *,
    predictor_columns: tuple[str, ...],
    unseen_policy: str,
    include_rules: bool,
    row_offset: int,
    rule_cache: dict[int, str],
    imputation_totals: dict[str, int],
    parquet_types: bool,
) -> tuple[pd.DataFrame, int, int, int]:
    """Score a single chunk and return (scored_df, n_scored, n_excluded, n_fallback)."""
    n_rows = len(chunk)
    work_df = chunk.copy()
    original_na = work_df.loc[:, predictor_columns].isna()
    work_df = _apply_imputation(bundle.imputation, work_df)
    imputed_mask = original_na & work_df.loc[:, predictor_columns].notna()
    for col in predictor_columns:
        imputation_totals[col] += int(imputed_mask[col].sum())

    if unseen_policy == "majority":
        base_assignment = predict_leaf_assignment(
            bundle.model, work_df, unseen_policy="exclude"
        )
    else:
        base_assignment = None
    leaf_assignment = predict_leaf_assignment(
        bundle.model, work_df, unseen_policy=unseen_policy
    )
    pd_vectors = predict_pd(
        bundle.model, work_df, unseen_policy=unseen_policy
    )

    excluded_mask = leaf_assignment < 0
    if base_assignment is None:
        fallback_mask = np.zeros(n_rows, dtype=bool)
    else:
        fallback_mask = (base_assignment < 0) & ~excluded_mask

    out = chunk.copy()
    out["treegov_row_id"] = np.arange(
        row_offset, row_offset + n_rows, dtype=np.int64
    )
    out["treegov_model_fingerprint"] = bundle.model.params_fingerprint
    if parquet_types:
        out["treegov_leaf_id"] = pd.array(
            [int(lid) if lid >= 0 else pd.NA for lid in leaf_assignment],
            dtype="Int64",
        )
    else:
        out["treegov_leaf_id"] = [
            int(leaf_id) if leaf_id >= 0 else "" for leaf_id in leaf_assignment
        ]
    out["treegov_pd"] = pd_vectors[:, 0]
    out["treegov_pd_vector"] = [
        ""
        if np.isnan(pd_vec[0])
        else json.dumps([float(x) for x in pd_vec])
        for pd_vec in pd_vectors
    ]

    if include_rules:
        rule_paths: list[str] = []
        for leaf_id in leaf_assignment:
            leaf_id = int(leaf_id)
            if leaf_id < 0:
                rule_paths.append("")
                continue
            if leaf_id not in rule_cache:
                rule_cache[leaf_id] = _generate_rule_path(
                    bundle.model, leaf_id
                )
            rule_paths.append(rule_cache[leaf_id])
        out["treegov_rule_path"] = rule_paths
    else:
        out["treegov_rule_path"] = ""

    statuses = np.full(n_rows, "SCORED", dtype=object)
    statuses[excluded_mask] = "EXCLUDED_UNSEEN"
    statuses[fallback_mask] = "MAJORITY_FALLBACK"
    out["treegov_route_status"] = statuses
    out["treegov_imputed_columns"] = [
        json.dumps([
            str(col)
            for col, was_imputed in zip(predictor_columns, row_mask)
            if bool(was_imputed)
        ])
        for row_mask in imputed_mask.to_numpy()
    ]
    return (
        out,
        int((~excluded_mask).sum()),
        int(excluded_mask.sum()),
        int(fallback_mask.sum()),
    )


def score_batch_to_csv(
    bundle: ScoringBundle,
    input_csv: str,
    output_csv: str,
    *,
    unseen_policy: str = "exclude",
    chunksize: int = 50000,
    include_rules: bool = True,
) -> BatchScoreSummary:
    """Score a Group 1 tabular input file in chunks and atomically publish CSV or Parquet.

    ``scored_rows`` includes rows routed to the majority fallback leaf;
    ``majority_fallback_rows`` identifies that subset. Therefore,
    ``total_rows == scored_rows + excluded_rows``.
    """
    if unseen_policy not in ("error", "majority", "exclude"):
        raise ValueError(f"[scoring] invalid unseen_policy: {unseen_policy!r}")
    if not isinstance(chunksize, int) or isinstance(chunksize, bool) or chunksize <= 0:
        raise ValueError("[scoring] chunksize must be a positive integer")

    input_path = Path(input_csv)
    output_path = Path(output_csv)
    out_suffix = output_path.suffix.lower()
    if out_suffix not in SUPPORTED_BATCH_OUTPUT_SUFFIXES:
        supported_out = ", ".join(SUPPORTED_BATCH_OUTPUT_SUFFIXES)
        raise ValueError(
            f"[scoring] unsupported output format {out_suffix!r} "
            f"(supported: {supported_out})"
        )
    if input_path.resolve() == output_path.resolve():
        raise ValueError("[scoring] input and output paths must be distinct files")
    if os.path.exists(output_csv):
        raise FileExistsError(
            f"[scoring] output file already exists: {output_csv}. "
            "Remove it or choose another destination."
        )

    predictor_columns = tuple(col for col, _ in bundle.predictor_spec)
    imputation_totals = {col: 0 for col in predictor_columns}
    reserved_columns = {
        "treegov_row_id",
        "treegov_model_fingerprint",
        "treegov_leaf_id",
        "treegov_pd",
        "treegov_pd_vector",
        "treegov_rule_path",
        "treegov_route_status",
        "treegov_imputed_columns",
    }

    str_mode_dtypes = {
        col: str
        for col, fill in bundle.imputation.modes.items()
        if isinstance(fill, str)
    }

    total_rows = 0
    scored_rows = 0
    excluded_rows = 0
    majority_fallback_rows = 0
    first_chunk = True
    tmp_path: str | None = None
    rule_cache: dict[int, str] = {}
    is_parquet = out_suffix == ".parquet"

    if is_parquet:
        import pyarrow as pa
        import pyarrow.parquet as pq

        pq_writer = None
        fd, tmp_path = tempfile.mkstemp(
            suffix=".tmp",
            dir=str(output_path.parent),
        )
        os.close(fd)
        try:
            for chunk in iter_tabular_chunks(
                input_csv,
                chunksize=chunksize,
                dtype=str_mode_dtypes or None,
            ):
                if first_chunk:
                    collisions = reserved_columns.intersection(chunk.columns)
                    if collisions:
                        raise ValueError(
                            "[scoring] reserved columns present in input file: "
                            f"{sorted(collisions)!r}"
                        )
                missing = [col for col in predictor_columns if col not in chunk.columns]
                if missing:
                    raise ValueError(
                        f"[scoring] missing predictor columns: {missing!r}"
                    )

                out, n_sc, n_ex, n_fb = _score_chunk(
                    bundle,
                    chunk,
                    predictor_columns=predictor_columns,
                    unseen_policy=unseen_policy,
                    include_rules=include_rules,
                    row_offset=total_rows,
                    rule_cache=rule_cache,
                    imputation_totals=imputation_totals,
                    parquet_types=True,
                )
                table = pa.Table.from_pandas(out, preserve_index=False)
                if pq_writer is None:
                    pq_writer = pq.ParquetWriter(tmp_path, table.schema)
                elif table.schema != pq_writer.schema:
                    table = table.cast(pq_writer.schema)
                pq_writer.write_table(table)

                first_chunk = False
                total_rows += len(chunk)
                scored_rows += n_sc
                excluded_rows += n_ex
                majority_fallback_rows += n_fb

            if pq_writer is not None:
                pq_writer.close()
                pq_writer = None
            else:
                pq.write_table(pa.table({}), tmp_path)

            os.replace(tmp_path, output_csv)
        except BaseException:
            if pq_writer is not None:
                pq_writer.close()
            if tmp_path is not None and os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
    else:
        try:
            with tempfile.NamedTemporaryFile(
                delete=False,
                mode="w",
                newline="",
                suffix=".tmp",
                dir=str(output_path.parent),
                encoding="utf-8",
            ) as tmp_file:
                tmp_path = tmp_file.name
                for chunk in iter_tabular_chunks(
                    input_csv,
                    chunksize=chunksize,
                    dtype=str_mode_dtypes or None,
                ):
                    if first_chunk:
                        collisions = reserved_columns.intersection(chunk.columns)
                        if collisions:
                            raise ValueError(
                                "[scoring] reserved columns present in input file: "
                                f"{sorted(collisions)!r}"
                            )
                    missing = [
                        col for col in predictor_columns if col not in chunk.columns
                    ]
                    if missing:
                        raise ValueError(
                            f"[scoring] missing predictor columns: {missing!r}"
                        )

                    out, n_sc, n_ex, n_fb = _score_chunk(
                        bundle,
                        chunk,
                        predictor_columns=predictor_columns,
                        unseen_policy=unseen_policy,
                        include_rules=include_rules,
                        row_offset=total_rows,
                        rule_cache=rule_cache,
                        imputation_totals=imputation_totals,
                        parquet_types=False,
                    )
                    _sanitize_csv_chunk(out).to_csv(
                        tmp_file, header=first_chunk, index=False
                    )
                    first_chunk = False
                    total_rows += len(chunk)
                    scored_rows += n_sc
                    excluded_rows += n_ex
                    majority_fallback_rows += n_fb

            os.replace(tmp_path, output_csv)
        except BaseException:
            if tmp_path is not None and os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise

    return BatchScoreSummary(
        input_path=str(input_csv),
        output_path=str(output_csv),
        model_fingerprint=bundle.model.params_fingerprint,
        unseen_policy=unseen_policy,
        chunksize=chunksize,
        total_rows=total_rows,
        scored_rows=scored_rows,
        excluded_rows=excluded_rows,
        majority_fallback_rows=majority_fallback_rows,
        imputation_counts=tuple(
            (col, imputation_totals[col]) for col in predictor_columns
        ),
    )


def compare_champion_challenger(
    req: ChampionChallengerRequest,
) -> ChampionChallengerResult:
    """Compare champion and challenger models on the exact same cohort rows.

    Each model applies its own frozen imputation. Coverage is measured across
    the full cohort; discrimination and calibration metrics are computed on the
    common routable intersection.
    """
    if req.target not in req.dataset.columns:
        raise ValueError(f"[scoring] missing target column in dataset: {req.target!r}")

    champ = req.champion
    chall = req.challenger
    y_original = req.dataset[req.target]
    if y_original.isna().any():
        raise ValueError("[scoring] target contains NaN in Champion-Challenger")

    observed_classes = set(pd.unique(y_original))
    for role, bundle in (("champion", champ), ("challenger", chall)):
        if observed_classes != set(bundle.target_classes):
            raise ValueError(
                f"[scoring] target classes do not match {role}: "
                f"{sorted(observed_classes)!r} vs "
                f"{sorted(bundle.target_classes)!r}"
            )
    if champ.target_class != chall.target_class:
        raise ValueError(
            "[scoring] champion and challenger have different target_class values"
        )
    if champ.target_class not in champ.target_classes:
        raise ValueError("[scoring] target_class is outside target_classes")

    X = req.dataset.drop(columns=[req.target])
    if req.weight_col is not None:
        if req.weight_col not in req.dataset.columns:
            raise ValueError(
                f"[scoring] missing weight_col in dataset: {req.weight_col!r}"
            )
        w = req.dataset[req.weight_col].to_numpy(dtype=float)
    else:
        w = None

    canonical_classes = (champ.target_class,) + tuple(
        sorted(c for c in champ.target_classes if c != champ.target_class)
    )
    class_to_internal = {value: idx for idx, value in enumerate(canonical_classes)}
    y_internal = np.array(
        [class_to_internal[value] for value in y_original], dtype=int
    )

    X_champ = _apply_imputation(champ.imputation, X.copy())
    X_chall = _apply_imputation(chall.imputation, X.copy())
    asign_champ = predict_leaf_assignment(
        champ.model, X_champ, unseen_policy=req.unseen_policy
    )
    asign_chall = predict_leaf_assignment(
        chall.model, X_chall, unseen_policy=req.unseen_policy
    )
    valid_mask = (asign_champ >= 0) & (asign_chall >= 0)
    n_common = int(valid_mask.sum())
    if n_common == 0:
        raise ValueError(
            "[scoring] no rows are routable by both champion and challenger"
        )

    X_champ_valid = X_champ.loc[valid_mask]
    X_chall_valid = X_chall.loc[valid_mask]
    y_valid = y_internal[valid_mask]
    w_valid = w[valid_mask] if w is not None else None
    if int(np.unique(y_valid).size) < 2:
        raise ValueError(
            "[scoring] common routed intersection contains fewer than 2 target "
            "classes (0-event or single-class slice); cannot compare models"
        )

    pd_champ = predict_pd(
        champ.model, X_champ_valid, unseen_policy=req.unseen_policy
    )
    pd_chall = predict_pd(
        chall.model, X_chall_valid, unseen_policy=req.unseen_policy
    )
    n_classes = len(canonical_classes)
    if n_classes == 2:
        pd_champ_use = pd_champ[:, 0]
        pd_chall_use = pd_chall[:, 0]
        # Binary compute_oos_metrics expects 1 for the target class of interest;
        # canonical ordering places it at index 0.
        y_eval = (y_valid == 0).astype(int)
    else:
        pd_champ_use = pd_champ
        pd_chall_use = pd_chall
        y_eval = y_valid

    m_champ = compute_oos_metrics(
        pd_champ_use, y_eval, n_groups=req.n_groups, weights=w_valid
    )
    m_chall = compute_oos_metrics(
        pd_chall_use, y_eval, n_groups=req.n_groups, weights=w_valid
    )

    def _finite_or_none(val: float | None) -> float | None:
        if val is None:
            return None
        fval = float(val)
        return fval if math.isfinite(fval) else None

    def metric_row(
        name: str, champion_value: float | None, challenger_value: float | None
    ) -> tuple[str, float | None, float | None, float | None]:
        champ_v = _finite_or_none(champion_value)
        chall_v = _finite_or_none(challenger_value)
        delta = (
            chall_v - champ_v
            if champ_v is not None and chall_v is not None
            else None
        )
        return name, champ_v, chall_v, delta

    metrics = (
        metric_row("AUC", m_champ.auc, m_chall.auc),
        metric_row("Gini", m_champ.gini, m_chall.gini),
        metric_row("KS", m_champ.ks, m_chall.ks),
        metric_row("PR-AUC", m_champ.pr_auc, m_chall.pr_auc),
        metric_row("Brier", m_champ.brier, m_chall.brier),
        metric_row("Brier Skill", m_champ.brier_skill, m_chall.brier_skill),
    )
    return ChampionChallengerResult(
        champion_fingerprint=champ.model.params_fingerprint,
        challenger_fingerprint=chall.model.params_fingerprint,
        n_total=int(len(req.dataset)),
        n_common_routed=n_common,
        champion_coverage=float((asign_champ >= 0).mean()),
        challenger_coverage=float((asign_chall >= 0).mean()),
        metrics=metrics,
    )
