"""Unified GainsRisksPanelV2 and GainsFormatDialog (Layer L2, DEC-25, DEC-02, DEC-51, ZG-05).

Architectural contract (docs/8.0.d §3, DEC-25, DEC-02, DEC-51, ZG-05, CB-S4-03, BR-07):
- Pure Layer L2 widget: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors (uses QSS roles/tokens) and zero hardcoded light icons.
- Zero WOE/IV or Profit/ROI controls (BR-07, CB-S4-06).
- Executive 9-column Gains Table (DEC-51): ``ResizeToContents`` with horizontal
  scrolling, tri-state localized headers (``BANKING`` / ``RESEARCH`` /
  ``CUSTOM``), right-aligned monospace numerics with dot decimal ``.``
  (DEC-10), compact ascending/descending sort selector (``#comboGainsSort``)
  with clean cumulative recalculation, ``Copy Table (TSV)`` button
  (``#btnCopyGainsTable``) with formula neutralization, and ``Ctrl+C -> TSV``.
- ``GainsFormatDialog`` enforces strict DEC-02 mutual enabling:
  - ``Nodes`` enables ``Cumulative Statistics`` and disables ``Increment`` /
    ``Display Chart``; ``Percentiles`` inverts that enabling.
  - ``Continuous`` target disables target event % / category controls.
- ``GainsRisksPanelV2`` composes 4 sub-views:
  (0) Gains Table, (1) Charts (reusing ``GainsCharts``), (2) Risks &
  Classification (executive Misclassification Matrix + Risk Estimate / SE /
  Accuracy + Copy TSV), (3) OOS / OOT Stability (localized readable metric
  titles, integer counts without ``.0000``, 4-decimal reals, ``ResizeToContents``
  + Copy TSV) with deterministic ``select_subview``.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QFont, QFontMetrics
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.clipboard_utils import (
    copy_table_to_tsv,
    install_table_copy_shortcut,
    sanitize_spreadsheet_cell,
)
from treegov.gui.gains_charts import GainsCharts, parse_leaf_node_id
from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr, tr_term
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import GainsRisksSnapshotDTO

__all__ = [
    "EXECUTIVE_GAINS_COLUMN_COUNT",
    "GAINS_INCREMENTS",
    "GAINS_SORT_OPTIONS",
    "GainsFormatDialog",
    "GainsRisksPanelV2",
    "SUBVIEW_KEYS",
]

EXECUTIVE_GAINS_COLUMN_COUNT: int = 9

GAINS_SORT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("rate_desc", "v2p_gains_sort_desc"),
    ("rate_asc", "v2p_gains_sort_asc"),
    ("gain_desc", "v2p_gains_sort_gain_desc"),
    ("gain_asc", "v2p_gains_sort_gain_asc"),
    ("lift_desc", "v2p_gains_sort_lift_desc"),
    ("size_desc", "v2p_gains_sort_size_desc"),
    ("node_asc", "v2p_gains_sort_node_asc"),
)

_VALID_SORT_KEYS: frozenset[str] = frozenset(k for k, _ in GAINS_SORT_OPTIONS)
_NATURAL_SPLIT_RE = re.compile(r"(\d+)")

GAINS_INCREMENTS: tuple[tuple[str, int], ...] = (
    ("1%", 100),
    ("2%", 50),
    ("5%", 20),
    ("10%", 10),
    ("20%", 5),
    ("25%", 4),
)

SUBVIEW_KEYS: tuple[str, ...] = ("gains", "charts", "risks", "oos_oot")

_DEFAULT_THEME: str = available_themes()[0]

_NODE_ALIASES: tuple[str, ...] = (
    "label",
    "node_id",
    "node",
    "segment",
    "bucket",
    "leaf",
    "id",
)
_NODE_N_ALIASES: tuple[str, ...] = (
    "n",
    "node_n",
    "node: n",
    "count",
    "cases",
    "size",
)
_NODE_PCT_ALIASES: tuple[str, ...] = (
    "pct_total",
    "pct_n",
    "node_pct",
    "node: %",
    "pop_pct",
    "pct",
)
_RESP_N_ALIASES: tuple[str, ...] = (
    "n_bad",
    "bad",
    "events",
    "resp_n",
    "resp: n",
    "n_events",
    "n_resp",
    "responders",
)
_MODEL_PD_ALIASES: tuple[str, ...] = (
    "pd",
    "pred_pd",
    "predicted_pd",
    "pd_final",
    "score",
)
_RESP_PCT_BANKING_ALIASES: tuple[str, ...] = (
    "pd",
    "bad_rate",
    "event_rate",
    "resp_pct",
    "resp: %",
    "rate",
)
_RESP_PCT_GENERIC_ALIASES: tuple[str, ...] = (
    "bad_rate",
    "event_rate",
    "pd",
    "resp_pct",
    "resp: %",
    "rate",
)
_GAIN_N_ALIASES: tuple[str, ...] = (
    "n_bad_cum",
    "cum_bad",
    "cum_events",
    "gain_n",
    "gain: n",
    "bad_cum",
)
_GAIN_PCT_ALIASES: tuple[str, ...] = (
    "bad_cum_pct",
    "cum_bad_pct",
    "gain_pct",
    "gain (%)",
    "capture_rate",
    "cum_capture_pct",
)
_INDEX_ALIASES: tuple[str, ...] = (
    "lift_cum",
    "lift",
    "index",
    "index_pct",
    "index (%)",
)
_CUM_POP_ALIASES: tuple[str, ...] = (
    "pop_cum_pct",
    "cum_pct",
    "cum_pop_pct",
    "cum. pop (%)",
    "n_cum_pct",
)
_N_CUM_ALIASES: tuple[str, ...] = ("n_cum", "cum_n")

_INT_METRIC_KEYS: frozenset[str] = frozenset(
    {
        "n_test",
        "n_eval_oot",
        "n_events",
        "hl_df",
        "hl_groups",
        "n_oot",
        "n_excluded",
        "n_excluded_routing",
        "n_excluded_population",
        "n_folds",
        "cv_k",
        "k",
    }
)

_STABILITY_METRIC_I18N: dict[str, str] = {
    "n_test": "v2p_metric_n_test",
    "n_eval_oot": "v2p_metric_n_eval_oot",
    "n_events": "v2p_metric_n_events",
    "auc": "v2p_metric_auc",
    "gini": "v2p_metric_gini",
    "ks": "v2p_metric_ks",
    "pr_auc": "v2p_metric_pr_auc",
    "hl_stat": "v2p_metric_hl_stat",
    "hl_df": "v2p_metric_hl_df",
    "hl_p": "v2p_metric_hl_p",
    "hl_groups": "v2p_metric_hl_groups",
    "brier": "v2p_metric_brier",
    "brier_ref": "v2p_metric_brier_ref",
    "brier_skill": "v2p_metric_brier_skill",
    "psi": "v2p_metric_psi",
    "psi_flag": "v2p_metric_psi_flag",
    "csi": "v2p_metric_csi",
    "csi_worst_flag": "v2p_metric_csi_worst_flag",
    "gini_train": "v2p_metric_gini_train",
    "gini_oos": "v2p_metric_gini_oos",
    "gini_oot": "v2p_metric_gini_oot",
    "gini_drop": "v2p_metric_gini_drop",
    "drop_oos": "v2p_metric_drop_oos",
    "drop_oot": "v2p_metric_drop_oot",
    "alert_oos": "v2p_metric_alert_oos",
    "alert_oot": "v2p_metric_alert_oot",
    "temporal_verified": "v2p_metric_temporal_verified",
    "n_oot": "v2p_metric_n_oot",
    "n_excluded": "v2p_metric_n_excluded",
    "n_excluded_routing": "v2p_metric_n_excluded_routing",
    "n_excluded_population": "v2p_metric_n_excluded_population",
    "accuracy": "v2p_metric_accuracy",
    "precision": "v2p_metric_precision",
    "recall": "v2p_metric_recall",
    "f1": "v2p_metric_f1",
    "n_folds": "v2p_metric_n_folds",
    "cv_k": "v2p_metric_n_folds",
    "k": "v2p_metric_n_folds",
}

_SKIP_OOT_COLLECTION_KEYS: frozenset[str] = frozenset(
    {
        "per_bin",
        "roc_points",
        "roc_per_class",
        "ks_pairs",
        "auc_pairs",
        "population_breakdown",
        "csi",
    }
)


def _qt_btn_label(text: str) -> str:
    """Escape literal ampersands for QPushButton so Qt never draws mnemonics."""
    return text.replace("&", "&&")


def _mono_numeric_font() -> QFont:
    """Return clean tabular monospace font for aligned numeric table cells."""
    font = QFont("Cascadia Mono")
    font.setFamilies(["Cascadia Mono", "Consolas", "Courier New"])
    font.setPointSizeF(9.0)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def _as_float(val: object) -> float | None:
    """Parse a finite numeric value without relying on system locale."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        fval = float(val)
        return fval if math.isfinite(fval) else None
    text = str(val).strip().rstrip("%").replace(",", "")
    if not text:
        return None
    try:
        fval = float(text)
    except (TypeError, ValueError):
        return None
    return fval if math.isfinite(fval) else None


def _fmt_int(val: object) -> str:
    """Format an integer count with thousands separator (locale-independent)."""
    fval = _as_float(val)
    if fval is None:
        return "—"
    return f"{int(round(fval)):,}"


def _fmt_plain_int(val: object) -> str:
    """Format an integer count without decimal places (e.g. 750, 50, 7)."""
    fval = _as_float(val)
    if fval is None:
        return "—"
    return str(int(round(fval)))


def _fmt_pct(val: object, *, decimals: int = 2) -> str:
    """Format a proportion [0, 1] or percentage (1, 100] with dot decimal."""
    fval = _as_float(val)
    if fval is None:
        return "—"
    pct = fval * 100.0 if 0.0 <= fval <= 1.0 else fval
    return f"{pct:.{decimals}f}%"


def _fmt_index(val: object, *, already_pct: bool = False) -> str:
    """Format cumulative lift as Index (%) with 1 decimal and dot separator."""
    fval = _as_float(val)
    if fval is None:
        return "—"
    idx = fval if already_pct else fval * 100.0
    return f"{idx:.1f}%"


def _fmt_matrix_cell(val: object) -> str:
    """Format confusion matrix counts cleanly (whole integers without .0)."""
    fval = _as_float(val)
    if fval is None:
        return "—"
    if abs(fval - round(fval)) < 1e-9:
        return f"{int(round(fval)):,}"
    return f"{fval:.4g}"


def _lookup_col(
    col_map: dict[str, int], aliases: tuple[str, ...]
) -> tuple[int | None, str | None]:
    """Resolve the first matching column index from a normalized key map."""
    for alias in aliases:
        if alias in col_map:
            return col_map[alias], alias
    return None, None


def _executive_gains_headers(mode: str) -> list[str]:
    """Return the 9 localized tri-state headers mandated by DEC-51."""
    return [
        tr("v2p_gains_col_node"),
        tr("v2p_gains_col_node_n"),
        tr("v2p_gains_col_node_pct"),
        tr_term("gains_resp_n", mode),
        tr_term("gains_resp_pct", mode),
        tr("v2p_gains_col_gain_n"),
        tr("v2p_gains_col_gain_pct"),
        tr("v2p_gains_col_index_pct"),
        tr("v2p_gains_col_cum_pop_pct"),
    ]


def _cell_at(row: tuple[object, ...], idx: int | None) -> object:
    if idx is None or idx < 0 or idx >= len(row):
        return None
    return row[idx]


def _rate_sort_value(raw: object) -> float | None:
    """Normalize PD/event rate to [0, 100] scale for consistent row sorting."""
    fval = _as_float(raw)
    if fval is None:
        return None
    return fval * 100.0 if 0.0 <= fval <= 1.0 else fval


def _natural_node_key(text: str) -> tuple[tuple[int, int | str], ...]:
    """Build a natural alphanumeric sort key (e.g. L1 < L2 < L10)."""
    parts: list[tuple[int, int | str]] = []
    for tok in _NATURAL_SPLIT_RE.split(text.strip().lower()):
        if not tok:
            continue
        if tok.isdigit():
            parts.append((0, int(tok)))
        else:
            parts.append((1, tok))
    return tuple(parts)


def _normalize_sort_order(sort_order: str) -> str:
    """Normalize legacy 'desc'/'asc' aliases and validate Gains sort key."""
    norm = str(sort_order or "rate_desc").strip().lower()
    if norm == "desc":
        return "rate_desc"
    if norm == "asc":
        return "rate_asc"
    return norm if norm in _VALID_SORT_KEYS else "rate_desc"


def _extract_executive_gains_rows(
    dto: GainsRisksSnapshotDTO,
    mode: str,
    *,
    sort_order: str = "rate_desc",
    locked_order: tuple[str, ...] | None = None,
) -> list[tuple[str, ...]]:
    """Map raw GainsRisksSnapshotDTO rows into the 9 executive DEC-51 columns.

    Supports flexible user sorting by PD/Rate (desc/asc), Gain % contribution
    (desc/asc), Index/Lift (desc), Node Size n (desc), and Node ID (A-Z).
    When the resulting order matches the DTO's row sequence, backend-supplied
    cumulative columns are preserved verbatim; whenever reordered, ``Gain: n``,
    ``Gain (%)``, ``Index (%)``, and ``Cum. Pop (%)`` are recalculated cleanly
    from the reordered rows.
    """
    col_map: dict[str, int] = {}
    for idx, raw_name in enumerate(dto.gains_columns):
        norm = str(raw_name).strip().lower()
        if "woe" in norm or norm == "iv":
            continue
        col_map.setdefault(norm, idx)
        col_map.setdefault(norm.replace(" ", "_"), idx)

    idx_node, _ = _lookup_col(col_map, _NODE_ALIASES)
    idx_n, _ = _lookup_col(col_map, _NODE_N_ALIASES)
    idx_node_pct, _ = _lookup_col(col_map, _NODE_PCT_ALIASES)
    idx_resp_n, _ = _lookup_col(col_map, _RESP_N_ALIASES)
    resp_pct_aliases = (
        _RESP_PCT_BANKING_ALIASES
        if mode == "BANKING"
        else _RESP_PCT_GENERIC_ALIASES
    )
    idx_resp_pct, _ = _lookup_col(col_map, resp_pct_aliases)
    idx_gain_n, _ = _lookup_col(col_map, _GAIN_N_ALIASES)
    idx_gain_pct, _ = _lookup_col(col_map, _GAIN_PCT_ALIASES)
    idx_lift, lift_key = _lookup_col(col_map, _INDEX_ALIASES)
    idx_cum_pop, _ = _lookup_col(col_map, _CUM_POP_ALIASES)
    idx_n_cum, _ = _lookup_col(col_map, _N_CUM_ALIASES)

    lift_is_pct = lift_key in ("index_pct", "index (%)")

    # Determine sample total for display-only Node: % / Cum. Pop (%) fallback.
    total_n: float = 0.0
    if idx_n_cum is not None:
        for row in dto.gains_rows:
            v = _as_float(_cell_at(row, idx_n_cum))
            if v is not None and v > total_n:
                total_n = v
    if total_n <= 0.0 and idx_n is not None:
        for row in dto.gains_rows:
            v = _as_float(_cell_at(row, idx_n))
            if v is not None and v > 0.0:
                total_n += v

    records: list[dict[str, object]] = []
    for orig_idx, row in enumerate(dto.gains_rows):
        raw_node = _cell_at(row, idx_node)
        raw_n = _cell_at(row, idx_n)
        raw_resp_n = _cell_at(row, idx_resp_n)
        raw_resp_pct = _cell_at(row, idx_resp_pct)
        raw_gain_pct = _cell_at(row, idx_gain_pct)
        raw_lift = _cell_at(row, idx_lift)
        n_val = _as_float(raw_n)
        resp_n_val = _as_float(raw_resp_n)
        rate_sort = _rate_sort_value(raw_resp_pct)
        if rate_sort is None and n_val is not None and n_val > 0.0 and resp_n_val is not None:
            rate_sort = (resp_n_val / n_val) * 100.0
        records.append(
            {
                "orig_idx": orig_idx,
                "node_str": "—" if raw_node is None else str(raw_node),
                "raw_n": raw_n,
                "n_val": n_val,
                "raw_node_pct": _cell_at(row, idx_node_pct),
                "raw_resp_n": raw_resp_n,
                "resp_n_val": resp_n_val,
                "raw_resp_pct": raw_resp_pct,
                "rate_sort": rate_sort,
                "raw_gain_n": _cell_at(row, idx_gain_n),
                "raw_gain_pct": raw_gain_pct,
                "raw_lift": raw_lift,
                "raw_cum_pop": _cell_at(row, idx_cum_pop),
                "raw_n_cum": _cell_at(row, idx_n_cum),
            }
        )

    recalc_total_n = sum(
        float(rec["n_val"])  # type: ignore[arg-type]
        for rec in records
        if rec["n_val"] is not None and float(rec["n_val"]) > 0.0  # type: ignore[arg-type]
    )
    if recalc_total_n <= 0.0:
        recalc_total_n = total_n
    recalc_total_resp = sum(
        float(rec["resp_n_val"])  # type: ignore[arg-type]
        for rec in records
        if rec["resp_n_val"] is not None and float(rec["resp_n_val"]) >= 0.0  # type: ignore[arg-type]
    )
    global_rate = (
        recalc_total_resp / recalc_total_n
        if recalc_total_n > 0.0 and recalc_total_resp > 0.0
        else None
    )

    for rec in records:
        n_val = rec["n_val"]
        resp_n_val = rec["resp_n_val"]
        if resp_n_val is not None and recalc_total_resp > 0.0:
            rec["gain_sort"] = (float(resp_n_val) / recalc_total_resp) * 100.0  # type: ignore[arg-type]
        else:
            rec["gain_sort"] = _rate_sort_value(rec["raw_gain_pct"])

        if (
            n_val is not None
            and float(n_val) > 0.0  # type: ignore[arg-type]
            and resp_n_val is not None
            and global_rate is not None
            and global_rate > 0.0
        ):
            rec["lift_sort"] = (float(resp_n_val) / float(n_val)) / global_rate  # type: ignore[arg-type]
        else:
            lift_f = _as_float(rec["raw_lift"])
            if lift_f is None:
                rec["lift_sort"] = None
            else:
                rec["lift_sort"] = lift_f / 100.0 if lift_is_pct else lift_f

    hold_locked = bool(
        (locked_order is not None and len(locked_order) > 0)
        or (dto.hold_training_order and dto.active_sample in ("Testing", "OOT"))
    )
    if hold_locked:
        eff_order = (
            tuple(str(x) for x in locked_order)
            if locked_order
            else tuple(str(x) for x in dto.training_label_order)
        )
        if eff_order and len(records) > 1:
            rank_map = {lbl: pos for pos, lbl in enumerate(eff_order)}
            fallback_pos = len(eff_order)
            records.sort(
                key=lambda rec: (
                    rank_map.get(str(rec["node_str"]), fallback_pos),
                    int(rec["orig_idx"]),  # type: ignore[arg-type]
                )
            )
    else:
        norm_sort = _normalize_sort_order(sort_order)
        if len(records) > 1:
            if norm_sort == "rate_asc":
                records.sort(
                    key=lambda rec: (
                        rec["rate_sort"] is None,
                        0.0 if rec["rate_sort"] is None else float(rec["rate_sort"]),  # type: ignore[arg-type]
                        int(rec["orig_idx"]),  # type: ignore[arg-type]
                    )
                )
            elif norm_sort == "gain_desc":
                records.sort(
                    key=lambda rec: (
                        rec["gain_sort"] is None,
                        0.0 if rec["gain_sort"] is None else -float(rec["gain_sort"]),  # type: ignore[arg-type]
                        int(rec["orig_idx"]),  # type: ignore[arg-type]
                    )
                )
            elif norm_sort == "gain_asc":
                records.sort(
                    key=lambda rec: (
                        rec["gain_sort"] is None,
                        0.0 if rec["gain_sort"] is None else float(rec["gain_sort"]),  # type: ignore[arg-type]
                        int(rec["orig_idx"]),  # type: ignore[arg-type]
                    )
                )
            elif norm_sort == "lift_desc":
                records.sort(
                    key=lambda rec: (
                        rec["lift_sort"] is None,
                        0.0 if rec["lift_sort"] is None else -float(rec["lift_sort"]),  # type: ignore[arg-type]
                        int(rec["orig_idx"]),  # type: ignore[arg-type]
                    )
                )
            elif norm_sort == "size_desc":
                records.sort(
                    key=lambda rec: (
                        rec["n_val"] is None,
                        0.0 if rec["n_val"] is None else -float(rec["n_val"]),  # type: ignore[arg-type]
                        int(rec["orig_idx"]),  # type: ignore[arg-type]
                    )
                )
            elif norm_sort == "node_asc":
                records.sort(
                    key=lambda rec: (
                        _natural_node_key(str(rec["node_str"])),
                        int(rec["orig_idx"]),  # type: ignore[arg-type]
                    )
                )
            else:
                records.sort(
                    key=lambda rec: (
                        rec["rate_sort"] is None,
                        0.0 if rec["rate_sort"] is None else -float(rec["rate_sort"]),  # type: ignore[arg-type]
                        int(rec["orig_idx"]),  # type: ignore[arg-type]
                    )
                )

    order_preserved = [int(rec["orig_idx"]) for rec in records] == list(  # type: ignore[arg-type]
        range(len(records))
    )

    cum_n = 0.0
    cum_resp = 0.0
    formatted: list[tuple[str, ...]] = []
    for rec in records:
        node_str = str(rec["node_str"])
        n_val = rec["n_val"]
        resp_n_val = rec["resp_n_val"]

        node_n_str = _fmt_int(rec["raw_n"])
        if idx_node_pct is not None:
            node_pct_str = _fmt_pct(rec["raw_node_pct"], decimals=2)
        elif n_val is not None and recalc_total_n > 0.0:
            node_pct_str = _fmt_pct(float(n_val) / recalc_total_n, decimals=2)  # type: ignore[arg-type]
        else:
            node_pct_str = "—"

        resp_n_str = _fmt_int(rec["raw_resp_n"])
        resp_pct_str = _fmt_pct(rec["raw_resp_pct"], decimals=2)

        if order_preserved:
            gain_n_str = _fmt_int(rec["raw_gain_n"])
            gain_pct_str = _fmt_pct(rec["raw_gain_pct"], decimals=2)
            index_str = _fmt_index(rec["raw_lift"], already_pct=lift_is_pct)
            if idx_cum_pop is not None:
                cum_pop_str = _fmt_pct(rec["raw_cum_pop"], decimals=2)
            elif idx_n_cum is not None and recalc_total_n > 0.0:
                nc_val = _as_float(rec["raw_n_cum"])
                cum_pop_str = (
                    _fmt_pct(nc_val / recalc_total_n, decimals=2)
                    if nc_val is not None
                    else "—"
                )
            else:
                cum_pop_str = "—"
        else:
            if n_val is not None:
                cum_n += float(n_val)  # type: ignore[arg-type]
            if resp_n_val is not None:
                cum_resp += float(resp_n_val)  # type: ignore[arg-type]

            gain_n_str = _fmt_int(cum_resp) if resp_n_val is not None else "—"
            gain_pct_str = (
                _fmt_pct(cum_resp / recalc_total_resp, decimals=2)
                if recalc_total_resp > 0.0 and resp_n_val is not None
                else "—"
            )
            cum_pop_str = (
                _fmt_pct(cum_n / recalc_total_n, decimals=2)
                if recalc_total_n > 0.0 and n_val is not None
                else "—"
            )
            if (
                cum_n > 0.0
                and global_rate is not None
                and global_rate > 0.0
                and resp_n_val is not None
            ):
                cum_rate = cum_resp / cum_n
                index_str = _fmt_index(cum_rate / global_rate, already_pct=False)
            else:
                index_str = "—"

        formatted.append(
            (
                node_str,
                node_n_str,
                node_pct_str,
                resp_n_str,
                resp_pct_str,
                gain_n_str,
                gain_pct_str,
                index_str,
                cum_pop_str,
            )
        )
    return formatted


def _compute_risk_summary(
    dto: GainsRisksSnapshotDTO,
) -> tuple[float | None, float | None, float | None]:
    """Compute display-only (risk_estimate, risk_se, accuracy) from DTO matrix."""
    total = 0.0
    correct = 0.0
    for r_idx, row in enumerate(dto.confusion_matrix):
        for c_idx, val in enumerate(row):
            fval = _as_float(val)
            if fval is not None and fval >= 0.0:
                total += fval
                if r_idx == c_idx:
                    correct += fval

    comp_acc = (correct / total) if total > 0.0 else None
    comp_risk = (1.0 - comp_acc) if comp_acc is not None else None
    comp_se = (
        math.sqrt(max(0.0, comp_risk * (1.0 - comp_risk)) / total)
        if comp_risk is not None and total > 0.0
        else None
    )

    risk_est = dto.risk_estimate if dto.risk_estimate is not None else comp_risk
    risk_se = dto.risk_se if dto.risk_se is not None else comp_se
    accuracy = (
        comp_acc
        if comp_acc is not None
        else ((1.0 - risk_est) if risk_est is not None else None)
    )
    return risk_est, risk_se, accuracy


def _humanize_metric_key(raw_key: str) -> str:
    """Resolve a technical OOS/CV/OOT key to a localized human-readable label."""
    norm = str(raw_key).strip().lower()
    i18n_key = _STABILITY_METRIC_I18N.get(norm)
    if i18n_key is not None:
        return tr(i18n_key)
    for suffix, fmt_key in (
        ("_mean", "v2p_metric_cv_mean_fmt"),
        ("_std", "v2p_metric_cv_std_fmt"),
    ):
        if norm.endswith(suffix) and len(norm) > len(suffix):
            base = norm[: -len(suffix)]
            base_i18n = _STABILITY_METRIC_I18N.get(base)
            base_label = (
                tr(base_i18n)
                if base_i18n is not None
                else " ".join(
                    tok.capitalize()
                    for tok in base.replace("-", "_").split("_")
                    if tok
                )
            )
            return tr(fmt_key).format(metric=base_label)
    tokens = [tok.capitalize() for tok in norm.replace("-", "_").split("_") if tok]
    return " ".join(tokens) if tokens else str(raw_key)


def _translate_stability_flag(raw_flag: object, mode: str) -> str:
    """Map stability flag to tri-state BANKING/RESEARCH/CUSTOM descriptor."""
    norm = str(raw_flag or "").strip().upper()
    mapping = {
        "STABLE": "stab_low",
        "OK": "stab_low",
        "MODERATE": "stab_mod",
        "WARNING": "stab_mod",
        "UNSTABLE": "stab_high",
        "CRITICAL": "stab_high",
        "UNDETERMINED": "stab_undet",
    }
    concept = mapping.get(norm)
    if concept is None:
        return str(raw_flag)
    return tr_term(concept, mode)


def _translate_degradation_alert(raw_alert: object, mode: str) -> str:
    """Localize degradation alert values (NONE / WARNING / CRITICAL)."""
    norm = str(raw_alert or "").strip().upper()
    alert_map = {
        "NONE": "v2p_alert_none",
        "WARNING": "v2p_alert_warning",
        "CRITICAL": "v2p_alert_critical",
    }
    i18n_key = alert_map.get(norm)
    if i18n_key is not None:
        return tr(i18n_key)
    return _translate_stability_flag(raw_alert, mode)


def _format_stability_value(
    raw_key: str, val: object, mode: str
) -> tuple[str, bool]:
    """Format a stability/validation metric value and indicate if numeric."""
    kl = str(raw_key).strip().lower()
    if val is None:
        return "—", False
    if isinstance(val, bool):
        return (tr("summary_yes") if val else tr("summary_no")), False
    if "alert" in kl:
        return _translate_degradation_alert(val, mode), False
    if "flag" in kl:
        return _translate_stability_flag(val, mode), False
    if kl in _INT_METRIC_KEYS:
        return _fmt_plain_int(val), True
    fval = _as_float(val)
    if fval is not None:
        return f"{fval:.4f}", True
    return str(val), False


def _flatten_oot_entries(
    entries: tuple[tuple[str, object], ...],
) -> list[tuple[str, object]]:
    """Unpack nested OOT dicts into clean scalar (key, value) rows for display."""
    flat: list[tuple[str, object]] = []
    for raw_k, raw_v in entries:
        kl = str(raw_k).strip().lower()
        if kl in _SKIP_OOT_COLLECTION_KEYS:
            continue
        if isinstance(raw_v, Mapping):
            if kl == "psi":
                if "psi" in raw_v:
                    flat.append(("psi", raw_v["psi"]))
                if "flag" in raw_v:
                    flat.append(("psi_flag", raw_v["flag"]))
            else:
                for sub_k, sub_v in raw_v.items():
                    skl = str(sub_k).strip().lower()
                    if skl in _SKIP_OOT_COLLECTION_KEYS or isinstance(
                        sub_v, (Mapping, list, tuple)
                    ):
                        continue
                    flat.append((str(sub_k), sub_v))
            continue
        if isinstance(raw_v, (list, tuple)):
            continue
        flat.append((str(raw_k), raw_v))
    return flat


def _copy_full_table_tsv(table: QTableWidget) -> bool:
    """Copy the full visible table with headers as formula-safe TSV."""
    row_count = table.rowCount()
    col_count = table.columnCount()
    if row_count <= 0 or col_count <= 0:
        return False

    vis_cols = [c for c in range(col_count) if not table.isColumnHidden(c)]
    vis_rows = [r for r in range(row_count) if not table.isRowHidden(r)]
    if not vis_cols or not vis_rows:
        return False

    headers: list[str] = []
    for c in vis_cols:
        hdr_item = table.horizontalHeaderItem(c)
        text = hdr_item.text() if hdr_item is not None else ""
        headers.append(sanitize_spreadsheet_cell(text))

    lines: list[str] = ["\t".join(headers)]
    for r in vis_rows:
        cells: list[str] = []
        for c in vis_cols:
            item = table.item(r, c)
            text = item.text() if item is not None else ""
            cells.append(sanitize_spreadsheet_cell(text))
        lines.append("\t".join(cells))

    clip = QApplication.clipboard()
    if clip is None:
        return False
    clip.setText("\n".join(lines))
    return True


def _dto_to_charts_payload(
    dto: GainsRisksSnapshotDTO,
    *,
    locked_order: tuple[str, ...] | None = None,
) -> dict[str, object] | None:
    """Build real GainsCharts payload directly from ``dto.gains_rows``.

    Sorts rows by descending event rate / PD to construct standard cumulative
    gains, response rate, and cumulative lift curves from real sample totals
    (``n_total``, ``n_bad``, ``bad_rate_global``). When ``hold_training_order``
    is active on Testing/OOT (or ``locked_order`` is provided), preserves the
    locked Training sequence so rank-order reversals remain visible.
    """
    if dto.gains_rows and dto.gains_columns:
        col_map: dict[str, int] = {}
        for idx, raw_name in enumerate(dto.gains_columns):
            norm = str(raw_name).strip().lower()
            if "woe" in norm or norm == "iv":
                continue
            col_map.setdefault(norm, idx)
            col_map.setdefault(norm.replace(" ", "_"), idx)

        idx_node, _ = _lookup_col(col_map, _NODE_ALIASES)
        idx_n, _ = _lookup_col(col_map, _NODE_N_ALIASES)
        idx_bad, _ = _lookup_col(col_map, _RESP_N_ALIASES)
        idx_pd, _ = _lookup_col(col_map, _MODEL_PD_ALIASES)
        idx_rate, _ = _lookup_col(col_map, _RESP_PCT_GENERIC_ALIASES)

        parsed: list[tuple[int, str, float, float, float, bool]] = []
        if idx_n is not None and idx_bad is not None:
            for orig_idx, row in enumerate(dto.gains_rows):
                n_val = _as_float(_cell_at(row, idx_n))
                bad_val = _as_float(_cell_at(row, idx_bad))
                if n_val is None or n_val <= 0.0 or bad_val is None or bad_val < 0.0:
                    continue
                raw_node = _cell_at(row, idx_node)
                node_lbl = (
                    str(raw_node).strip()
                    if raw_node is not None and str(raw_node).strip()
                    else f"#{orig_idx + 1}"
                )
                empirical_rate = bad_val / n_val
                raw_pd = (
                    _as_float(_cell_at(row, idx_pd))
                    if idx_pd is not None
                    else None
                )
                if raw_pd is not None:
                    sort_rate = raw_pd / 100.0 if raw_pd > 1.0 else raw_pd
                    has_model_pd = True
                else:
                    raw_rate = _as_float(_cell_at(row, idx_rate))
                    if raw_rate is None:
                        sort_rate = empirical_rate
                    else:
                        sort_rate = raw_rate / 100.0 if raw_rate > 1.0 else raw_rate
                    has_model_pd = False
                parsed.append(
                    (orig_idx, node_lbl, n_val, bad_val, sort_rate, has_model_pd)
                )

        if parsed:
            n_total = sum(item[2] for item in parsed)
            n_bad = sum(item[3] for item in parsed)
            if n_total <= 0.0 or n_bad <= 0.0:
                return None
            bad_rate_global = n_bad / n_total

            hold_locked = bool(
                (locked_order is not None and len(locked_order) > 0)
                or (dto.hold_training_order and dto.active_sample in ("Testing", "OOT"))
            )
            all_have_model_pd = all(item[5] for item in parsed)
            if hold_locked:
                eff_order = (
                    tuple(str(x) for x in locked_order)
                    if locked_order
                    else tuple(str(x) for x in dto.training_label_order)
                )
                if eff_order:
                    rank_map = {lbl: pos for pos, lbl in enumerate(eff_order)}
                    fallback_pos = len(eff_order)
                    parsed.sort(
                        key=lambda item: (
                            rank_map.get(item[1], fallback_pos),
                            item[0],
                        )
                    )
                elif all_have_model_pd:
                    parsed.sort(key=lambda item: (-item[4], item[0]))
            elif all_have_model_pd:
                # DEC-93C (T16-01): always order discrimination curves by
                # model-predicted PD descending (never observed bad_rate).
                parsed.sort(key=lambda item: (-item[4], item[0]))
            elif dto.active_sample in ("Testing", "OOT"):
                # Without a predicted PD column on Testing/OOT, never sort by
                # observed bad_rate; respect training_label_order or row order.
                if dto.training_label_order:
                    rank_map = {
                        str(lbl): pos
                        for pos, lbl in enumerate(dto.training_label_order)
                    }
                    fallback_pos = len(rank_map)
                    parsed.sort(
                        key=lambda item: (
                            rank_map.get(item[1], fallback_pos),
                            item[0],
                        )
                    )
            else:
                parsed.sort(key=lambda item: (-item[4], item[0]))
            cum_n = 0.0
            cum_bad = 0.0
            chart_rows: list[dict[str, object]] = []
            for _orig_idx, node_lbl, n_val, bad_val, _sort_rate, _has_pd in parsed:
                cum_n += n_val
                cum_bad += bad_val
                pop_cum_pct = cum_n / n_total
                bad_cum_pct = cum_bad / n_bad
                bad_rate = bad_val / n_val
                lift_cum = (cum_bad / cum_n) / bad_rate_global
                chart_rows.append(
                    {
                        "label": node_lbl,
                        "node_id": parse_leaf_node_id(node_lbl),
                        "n_cum": cum_n,
                        "n_bad_cum": cum_bad,
                        "pop_cum_pct": pop_cum_pct,
                        "bad_cum_pct": bad_cum_pct,
                        "bad_rate": bad_rate,
                        "lift_cum": lift_cum,
                    }
                )
            payload: dict[str, object] = {
                "rows": chart_rows,
                "n_total": n_total,
                "n_bad": n_bad,
                "bad_rate_global": bad_rate_global,
            }
            # DEC-93C (T16-03): forward authoritative backend metrics (incl.
            # weighted binary and multiclass Hand & Till K >= 3) when available.
            auth_gini: float | None = None
            auth_auc: float | None = None
            auth_ks: float | None = None
            if dto.active_sample == "Testing" and dto.oos_metrics:
                oos_map = {str(k).strip().lower(): v for k, v in dto.oos_metrics}
                auth_gini = _as_float(oos_map.get("gini"))
                auth_auc = _as_float(oos_map.get("auc"))
                auth_ks = _as_float(oos_map.get("ks"))
            elif dto.active_sample == "OOT" and dto.oot_stability:
                oot_map = {str(k).strip().lower(): v for k, v in dto.oot_stability}
                oot_m = oot_map.get("metrics")
                if isinstance(oot_m, Mapping):
                    m_map = {str(k).strip().lower(): v for k, v in oot_m.items()}
                    auth_gini = _as_float(m_map.get("gini"))
                    auth_auc = _as_float(m_map.get("auc"))
                    auth_ks = _as_float(m_map.get("ks"))
                if auth_gini is None:
                    auth_gini = _as_float(oot_map.get("gini"))
                if auth_auc is None:
                    auth_auc = _as_float(oot_map.get("auc"))
                if auth_ks is None:
                    auth_ks = _as_float(oot_map.get("ks"))
            if auth_gini is not None:
                payload["gini"] = auth_gini
            if auth_auc is not None:
                payload["auc"] = auth_auc
            if auth_ks is not None:
                payload["ks"] = auth_ks
            return payload

    if not dto.gains_curve:
        return None
    lift_map = dict(dto.lift_curve)
    fallback_rows: list[dict[str, float]] = []
    for pop_x, bad_y in dto.gains_curve:
        px = float(pop_x)
        by = float(bad_y)
        pop_pct = px / 100.0 if px > 1.0 else px
        bad_pct = by / 100.0 if by > 1.0 else by
        raw_lift = lift_map.get(pop_x)
        if raw_lift is not None:
            lift_v = float(raw_lift)
        elif pop_pct > 0.0:
            lift_v = bad_pct / pop_pct
        else:
            lift_v = 1.0
        fallback_rows.append(
            {
                "pop_cum_pct": pop_pct,
                "bad_cum_pct": bad_pct,
                "bad_rate": bad_pct,
                "lift_cum": lift_v,
            }
        )
    if not fallback_rows:
        return None
    n_points = float(len(fallback_rows))
    return {
        "rows": fallback_rows,
        "n_total": n_points,
        "n_bad": n_points,
        "bad_rate_global": 1.0,
    }


class GainsFormatDialog(QDialog):
    """Sanitized Gains format dialog enforcing strict DEC-02 mutual enabling."""

    def __init__(
        self,
        *,
        gains_by: str = "leaf",
        n_buckets: int = 10,
        show_cumulative: bool = True,
        display_chart: bool = False,
        hold_training_order: bool = False,
        target_type: str = "binary",
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._target_type: str = str(target_type).strip().lower()
        self._bus_connected: bool = False

        self.setModal(True)
        self.setMinimumWidth(400)
        self._build_ui(
            gains_by, n_buckets, show_cumulative, display_chart, hold_training_order
        )
        self.retranslate_ui()
        self._sync_controls()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _build_ui(
        self,
        gains_by: str,
        n_buckets: int,
        show_cumulative: bool,
        display_chart: bool,
        hold_training_order: bool,
    ) -> None:
        layout = QVBoxLayout(self)

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._rb_nodes = QRadioButton()
        self._rb_nodes.setObjectName("rbGainsNodes")
        self._rb_percentiles = QRadioButton()
        self._rb_percentiles.setObjectName("rbGainsPercentiles")
        self._mode_group.addButton(self._rb_nodes)
        self._mode_group.addButton(self._rb_percentiles)
        if str(gains_by).strip().lower() in ("percentile", "bucket"):
            self._rb_percentiles.setChecked(True)
        else:
            self._rb_nodes.setChecked(True)

        layout.addWidget(self._rb_nodes)
        layout.addWidget(self._rb_percentiles)

        form = QFormLayout()
        self._lbl_increment = QLabel()
        self._combo_increment = QComboBox()
        self._combo_increment.setObjectName("comboGainsIncrement")
        for label, buckets in GAINS_INCREMENTS:
            self._combo_increment.addItem(label, userData=buckets)
        idx = self._combo_increment.findData(int(n_buckets))
        if idx >= 0:
            self._combo_increment.setCurrentIndex(idx)
        form.addRow(self._lbl_increment, self._combo_increment)
        layout.addLayout(form)

        self._chk_cumulative = QCheckBox()
        self._chk_cumulative.setObjectName("chkGainsCumulative")
        self._chk_cumulative.setChecked(bool(show_cumulative))

        self._chk_display_chart = QCheckBox()
        self._chk_display_chart.setObjectName("chkGainsDisplayChart")
        self._chk_display_chart.setChecked(bool(display_chart))

        self._chk_target_pct = QCheckBox()
        self._chk_target_pct.setObjectName("chkGainsTargetPct")
        self._chk_target_pct.setChecked(self._target_type != "continuous")

        self._chk_hold_training_order = QCheckBox()
        self._chk_hold_training_order.setObjectName("chkGainsHoldTrainingOrder")
        self._chk_hold_training_order.setChecked(bool(hold_training_order))

        layout.addWidget(self._chk_cumulative)
        layout.addWidget(self._chk_display_chart)
        layout.addWidget(self._chk_target_pct)
        layout.addWidget(self._chk_hold_training_order)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        layout.addWidget(self._buttons)

        self._rb_nodes.toggled.connect(lambda _c: self._sync_controls())
        self._rb_percentiles.toggled.connect(lambda _c: self._sync_controls())

    def _sync_controls(self) -> None:
        is_nodes = self._rb_nodes.isChecked()
        is_continuous = self._target_type == "continuous"
        self._chk_cumulative.setEnabled(is_nodes)
        self._lbl_increment.setEnabled(not is_nodes)
        self._combo_increment.setEnabled(not is_nodes)
        self._chk_display_chart.setEnabled((not is_nodes) and (not is_continuous))
        self._chk_target_pct.setEnabled(not is_continuous)

    def format_options(self) -> dict[str, object]:
        return {
            "gains_by": "leaf" if self._rb_nodes.isChecked() else "percentile",
            "n_buckets": int(self._combo_increment.currentData() or 10),
            "show_cumulative": bool(self._chk_cumulative.isChecked()),
            "display_chart": bool(self._chk_display_chart.isChecked()),
            "hold_training_order": bool(self._chk_hold_training_order.isChecked()),
        }

    def retranslate_ui(self) -> None:
        self.setWindowTitle(tr("v2p_gains_fmt_title"))
        self._rb_nodes.setText(tr("v2p_gains_fmt_nodes"))
        self._rb_percentiles.setText(tr("v2p_gains_fmt_percentiles"))
        self._lbl_increment.setText(tr("v2p_gains_fmt_increment"))
        self._chk_cumulative.setText(tr("v2p_gains_fmt_cumulative"))
        self._chk_display_chart.setText(tr("v2p_gains_fmt_display_chart"))
        self._chk_target_pct.setText(tr("v2p_gains_fmt_target_pct"))
        self._chk_hold_training_order.setText(tr("v2p_gains_fmt_hold_training"))
        self._chk_hold_training_order.setToolTip(tr("v2p_gains_fmt_hold_training_tip"))
        localize_button_box(self._buttons)

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def done(self, result: int) -> None:
        self._detach_bus()
        super().done(result)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)


def _node_label_candidates(node_id: int) -> frozenset[str]:
    """Build normalized candidate labels matching a leaf ``node_id`` in Gains rows/charts."""
    nid = int(node_id)
    return frozenset({f"l{nid}", f"n{nid}", str(nid), f"node {nid}", f"nodo {nid}"})


class GainsRisksPanelV2(QWidget):
    """Unified 4-subview Gains & Risks panel consuming ``GainsRisksSnapshotDTO``."""

    format_changed = Signal(str, int)  # (gains_by, n_buckets)
    format_options_changed = Signal(dict)  # full options incl. hold_training_order (DEC-54)
    node_selected = Signal(int)  # bidirectional leaf sync -> TreeMap / TreeCanvas / HUD (DEC-81)

    def __init__(
        self,
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._dto: GainsRisksSnapshotDTO | None = None
        self._gains_by: str = "leaf"
        self._n_buckets: int = 10
        self._show_cumulative: bool = True
        self._hold_training_order: bool = False
        self._last_training_tree_id: str | None = None
        self._last_training_order: tuple[str, ...] = ()
        self._target_type: str = "binary"
        self._gains_sort_order: str = "rate_desc"
        self._highlighted_node_id: int | None = None
        self._syncing_node_selection: bool = False
        self._bus_connected: bool = False

        self._sub_buttons: list[QPushButton] = []
        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()
        self.select_subview(0)

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def gains_charts(self) -> GainsCharts:
        return self._charts

    @property
    def current_subview_index(self) -> int:
        return self._stack.currentIndex()

    @property
    def scope_chip(self) -> QLabel:
        """Return the UNIVARIATE scope provenance chip (DEC-60)."""
        return self._lbl_scope_chip

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Row 1: Dedicated spacious sub-view navigation bar (zero clipping at 1024..1920px).
        nav_bar = QHBoxLayout()
        nav_bar.setContentsMargins(0, 0, 0, 0)
        nav_bar.setSpacing(6)
        self._sub_group = QButtonGroup(self)
        self._sub_group.setExclusive(True)
        for idx, key in enumerate(SUBVIEW_KEYS):
            btn = QPushButton()
            btn.setObjectName(f"btnGainsSub_{key}")
            btn.setProperty("subTab", True)
            btn.setCheckable(True)
            btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(lambda _c=False, i=idx: self.select_subview(i))
            self._sub_group.addButton(btn, idx)
            self._sub_buttons.append(btn)
            nav_bar.addWidget(btn)

        self._lbl_scope_chip = QLabel()
        self._lbl_scope_chip.setObjectName("lblGainsScopeChip")
        self._lbl_scope_chip.setProperty("modelScope", "UNIVARIATE")
        self._lbl_scope_chip.setVisible(False)
        nav_bar.addWidget(self._lbl_scope_chip)
        nav_bar.addStretch(1)
        layout.addLayout(nav_bar)

        # Row 2: Slim contextual actions bar for Gains / Charts sub-views (DEC-81).
        self._actions_bar = QWidget(self)
        self._actions_bar.setObjectName("gainsActionsBar")
        act_row = QHBoxLayout(self._actions_bar)
        act_row.setContentsMargins(0, 0, 0, 0)
        act_row.setSpacing(6)

        self._lbl_order_locked = QLabel()
        self._lbl_order_locked.setObjectName("lblGainsOrderLocked")
        self._lbl_order_locked.setProperty("role", "info")
        self._lbl_order_locked.setVisible(False)
        act_row.addWidget(self._lbl_order_locked)

        self._combo_gains_sort = QComboBox()
        self._combo_gains_sort.setObjectName("comboGainsSort")
        self._combo_gains_sort.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        for sort_key, _i18n_key in GAINS_SORT_OPTIONS:
            self._combo_gains_sort.addItem("", userData=sort_key)
        self._combo_gains_sort.currentIndexChanged.connect(
            self._on_gains_sort_changed
        )
        act_row.addWidget(self._combo_gains_sort)
        act_row.addStretch(1)

        self._btn_copy_gains = QPushButton()
        self._btn_copy_gains.setObjectName("btnCopyGainsTable")
        self._btn_copy_gains.setEnabled(False)
        self._btn_copy_gains.clicked.connect(self._on_copy_gains_table)
        act_row.addWidget(self._btn_copy_gains)

        self._btn_copy_charts = QPushButton()
        self._btn_copy_charts.setObjectName("btnCopyChartsImage")
        self._btn_copy_charts.setEnabled(False)
        self._copy_charts_menu = QMenu(self._btn_copy_charts)
        self._copy_charts_menu.setObjectName("menuCopyChartsImage")
        self._act_copy_charts_full = self._copy_charts_menu.addAction("")
        self._act_copy_charts_full.triggered.connect(self._on_copy_charts_image)
        self._copy_charts_menu.addSeparator()
        self._act_copy_chart_by_kind: dict[str, object] = {}
        for kind in ("cumulative", "ks", "roc", "response", "lift"):
            act = self._copy_charts_menu.addAction("")
            act.triggered.connect(
                lambda _c=False, k=kind: self._on_copy_single_chart(k)
            )
            self._act_copy_chart_by_kind[kind] = act
        self._btn_copy_charts.setMenu(self._copy_charts_menu)
        act_row.addWidget(self._btn_copy_charts)

        self._btn_format = QPushButton()
        self._btn_format.setObjectName("btnGainsFormat")
        self._btn_format.clicked.connect(self.open_format_dialog)
        act_row.addWidget(self._btn_format)
        layout.addWidget(self._actions_bar)

        # Contextual RESEARCH non-prudential / CUSTOM amber banner.
        self._mode_banner = QFrame()
        self._mode_banner.setObjectName("gainsModeBanner")
        self._mode_banner.setVisible(False)
        mb_row = QHBoxLayout(self._mode_banner)
        mb_row.setContentsMargins(8, 4, 8, 4)
        self._lbl_mode_banner = QLabel()
        self._lbl_mode_banner.setWordWrap(True)
        mb_row.addWidget(self._lbl_mode_banner, 1)
        layout.addWidget(self._mode_banner)

        # 4-subview QStackedWidget.
        self._stack = QStackedWidget(self)
        self._stack.setObjectName("gainsSubStack")

        # Sub-view 0: Executive 9-column Gains Table (DEC-51).
        self._tbl_gains = self._make_table("tblGainsV2")
        self._tbl_gains.setAlternatingRowColors(True)
        self._tbl_gains.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._tbl_gains.setWordWrap(False)
        self._tbl_gains.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        gains_hdr = self._tbl_gains.horizontalHeader()
        gains_hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        gains_hdr.setStretchLastSection(False)
        self._tbl_gains.itemSelectionChanged.connect(
            self._on_gains_table_selection_changed
        )
        self._tbl_gains.cellClicked.connect(self._on_gains_table_cell_clicked)
        self._stack.addWidget(self._tbl_gains)

        # Sub-view 1: Executive KPI strip + 5 synchronized MRM curves (DEC-81).
        self._charts = GainsCharts(self)
        self._charts.setObjectName("gainsChartsV2")
        self._charts.point_selected.connect(self._on_chart_point_selected)
        charts_scroll = QScrollArea(self)
        charts_scroll.setObjectName("gainsChartsScroll")
        charts_scroll.setWidgetResizable(True)
        charts_scroll.setFrameShape(QFrame.Shape.NoFrame)
        charts_scroll.setWidget(self._charts)
        self._stack.addWidget(charts_scroll)

        # Sub-view 2: Risks & Classification (DEC-51 executive layout).
        risks_page = QWidget()
        r_lay = QVBoxLayout(risks_page)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.setSpacing(6)

        risks_hdr = QHBoxLayout()
        self._lbl_risks_title = QLabel()
        self._lbl_risks_title.setObjectName("lblRisksTitle")
        self._lbl_risks_title.setProperty("role", "accent")
        risks_hdr.addWidget(self._lbl_risks_title, 1)
        self._btn_copy_risks = QPushButton()
        self._btn_copy_risks.setObjectName("btnCopyRisksTable")
        self._btn_copy_risks.setEnabled(False)
        self._btn_copy_risks.clicked.connect(self._on_copy_risks_table)
        risks_hdr.addWidget(self._btn_copy_risks)
        r_lay.addLayout(risks_hdr)

        self._risk_summary_card = QFrame()
        self._risk_summary_card.setObjectName("summaryCard")
        self._risk_summary_card.setVisible(False)
        rc_lay = QHBoxLayout(self._risk_summary_card)
        rc_lay.setContentsMargins(8, 4, 8, 4)
        self._lbl_risk_est = QLabel()
        self._lbl_risk_est.setObjectName("lblRiskEstimate")
        self._lbl_risk_est.setProperty("numeric", "true")
        self._lbl_risk_est.setWordWrap(True)
        rc_lay.addWidget(self._lbl_risk_est, 1)
        r_lay.addWidget(self._risk_summary_card)

        self._tbl_confusion = self._make_table("tblConfusionV2")
        self._tbl_confusion.setAlternatingRowColors(True)
        self._tbl_confusion.setWordWrap(False)
        self._tbl_confusion.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        cm_hdr = self._tbl_confusion.horizontalHeader()
        cm_hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        cm_hdr.setStretchLastSection(False)
        r_lay.addWidget(self._tbl_confusion, 1)
        self._stack.addWidget(risks_page)

        # Sub-view 3: OOS / OOT Stability (DEC-51 executive layout).
        stab_page = QWidget()
        s_lay = QVBoxLayout(stab_page)
        s_lay.setContentsMargins(0, 0, 0, 0)
        s_lay.setSpacing(6)

        stab_hdr = QHBoxLayout()
        self._lbl_stab_title = QLabel()
        self._lbl_stab_title.setObjectName("lblStabilityTitle")
        self._lbl_stab_title.setProperty("role", "accent")
        stab_hdr.addWidget(self._lbl_stab_title, 1)
        self._btn_copy_stability = QPushButton()
        self._btn_copy_stability.setObjectName("btnCopyStabilityTable")
        self._btn_copy_stability.setEnabled(False)
        self._btn_copy_stability.clicked.connect(self._on_copy_stability_table)
        stab_hdr.addWidget(self._btn_copy_stability)
        s_lay.addLayout(stab_hdr)

        self._stability_unvalidated_banner = QFrame()
        self._stability_unvalidated_banner.setObjectName("stabilityUnvalidatedBanner")
        self._stability_unvalidated_banner.setProperty("severity", "warn")
        self._stability_unvalidated_banner.setVisible(False)
        su_lay = QHBoxLayout(self._stability_unvalidated_banner)
        su_lay.setContentsMargins(8, 4, 8, 4)
        self._lbl_stab_unvalidated = QLabel()
        self._lbl_stab_unvalidated.setObjectName("lblStabilityUnvalidated")
        self._lbl_stab_unvalidated.setWordWrap(True)
        su_lay.addWidget(self._lbl_stab_unvalidated, 1)
        s_lay.addWidget(self._stability_unvalidated_banner)

        self._lbl_stab_empty = QLabel()
        self._lbl_stab_empty.setProperty("role", "secondary")
        s_lay.addWidget(self._lbl_stab_empty)

        self._tbl_stability = self._make_table("tblStabilityV2")
        self._tbl_stability.setAlternatingRowColors(True)
        self._tbl_stability.setWordWrap(False)
        self._tbl_stability.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        st_hdr = self._tbl_stability.horizontalHeader()
        st_hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        st_hdr.setStretchLastSection(False)
        s_lay.addWidget(self._tbl_stability, 1)
        self._stack.addWidget(stab_page)

        layout.addWidget(self._stack, 1)

    def _make_table(self, object_name: str) -> QTableWidget:
        tbl = QTableWidget(0, 0)
        tbl.setObjectName(object_name)
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tbl.verticalHeader().setVisible(False)
        tbl.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        tbl.horizontalHeader().setStretchLastSection(False)
        install_table_copy_shortcut(tbl)
        return tbl

    # --- Public API --------------------------------------------------------

    def hold_training_order(self) -> bool:
        """Return whether Training sort order is locked across Testing/OOT."""
        return bool(self._hold_training_order)

    def gains_format_options(self) -> dict[str, object]:
        """Return current Gains format options for coordinator refreshes."""
        return {
            "gains_by": self._gains_by,
            "n_buckets": self._n_buckets,
            "hold_training_order": self._hold_training_order,
        }

    def _is_order_locked(self) -> bool:
        if self._dto is None:
            return False
        active = bool(self._dto.hold_training_order or self._hold_training_order)
        return active and self._dto.active_sample in ("Testing", "OOT")

    def _effective_locked_order(self) -> tuple[str, ...] | None:
        if not self._is_order_locked() or self._dto is None:
            return None
        if (
            self._last_training_order
            and self._last_training_tree_id == self._dto.tree_id
        ):
            return self._last_training_order
        if self._dto.training_label_order:
            return self._dto.training_label_order
        return None

    def _sync_order_lock_chrome(self) -> None:
        locked = self._is_order_locked()
        idx = self._stack.currentIndex()
        self._lbl_order_locked.setVisible(locked and idx in (0, 1))
        self._combo_gains_sort.setEnabled(not locked)
        self._combo_gains_sort.setToolTip(
            tr("v2p_gains_sort_locked_tip") if locked else ""
        )

    def select_subview(self, index_or_key: int | str) -> None:
        """Select one of the 4 sub-views deterministically (ZG-05)."""
        if isinstance(index_or_key, str):
            norm = index_or_key.strip().lower()
            idx = SUBVIEW_KEYS.index(norm) if norm in SUBVIEW_KEYS else 0
        else:
            idx = max(0, min(len(SUBVIEW_KEYS) - 1, int(index_or_key)))
        self._stack.setCurrentIndex(idx)
        self._sub_buttons[idx].setChecked(True)
        on_gains = idx == 0
        on_charts = idx == 1
        self._actions_bar.setVisible(idx in (0, 1))
        self._combo_gains_sort.setVisible(on_gains)
        self._btn_copy_gains.setVisible(on_gains)
        self._btn_copy_charts.setVisible(on_charts)
        self._btn_format.setVisible(idx in (0, 1))
        self._sync_order_lock_chrome()

    def set_snapshot(
        self,
        dto: GainsRisksSnapshotDTO | None,
        *,
        target_type: str = "binary",
    ) -> None:
        if dto is None:
            self._last_training_tree_id = None
            self._last_training_order = ()
        elif dto.tree_id != self._last_training_tree_id:
            self._last_training_tree_id = dto.tree_id
            self._last_training_order = ()
        if dto is not None:
            self._hold_training_order = bool(dto.hold_training_order)
        self._dto = dto
        self._target_type = target_type
        self._render()

    def clear(self) -> None:
        self._highlighted_node_id = None
        self.set_snapshot(None)

    def highlight_node(self, node_id: int | None) -> bool:
        """Highlight the matching leaf row in Gains Table and marker on all 5 Charts (DEC-80/81)."""
        self._highlighted_node_id = None if node_id is None else int(node_id)
        return self._apply_highlighted_node()

    def _apply_highlighted_node(self) -> bool:
        prev_sync = self._syncing_node_selection
        self._syncing_node_selection = True
        try:
            if self._highlighted_node_id is None:
                self._tbl_gains.clearSelection()
                self._charts._pinned_index = -1
                self._charts.set_active_index(-1)
                return False

            candidates = _node_label_candidates(self._highlighted_node_id)
            matched_row = -1
            for r in range(self._tbl_gains.rowCount()):
                item = self._tbl_gains.item(r, 0)
                if item is not None and item.text().strip().lower() in candidates:
                    matched_row = r
                    break
            if matched_row >= 0:
                self._tbl_gains.selectRow(matched_row)
                target_item = self._tbl_gains.item(matched_row, 0)
                if target_item is not None:
                    self._tbl_gains.scrollToItem(target_item)
            else:
                self._tbl_gains.clearSelection()

            matched_pt = -1
            for kind in ("cumulative", "ks", "roc", "response", "lift"):
                chart_view = self._charts._charts.get(kind)
                if chart_view is None:
                    continue
                meta_list = chart_view._point_meta
                if meta_list:
                    for idx, meta in enumerate(meta_list):
                        meta_nid = meta.get("node_id")
                        lbl = str(meta.get("node_label", "")).strip().lower()
                        if meta_nid == self._highlighted_node_id or lbl in candidates:
                            matched_pt = idx
                            break
                    break
            if matched_pt >= 0:
                self._charts._pinned_index = matched_pt
                self._charts.set_active_index(matched_pt)
            else:
                self._charts._pinned_index = -1
                self._charts.set_active_index(-1)
            return matched_row >= 0 or matched_pt >= 0
        finally:
            self._syncing_node_selection = prev_sync

    def _emit_selected_node(self, node_id: int) -> None:
        if self._syncing_node_selection:
            return
        self._syncing_node_selection = True
        try:
            self._highlighted_node_id = int(node_id)
            self._apply_highlighted_node()
            self.node_selected.emit(int(node_id))
        finally:
            self._syncing_node_selection = False

    def _on_gains_table_cell_clicked(self, row: int, _col: int) -> None:
        if self._syncing_node_selection:
            return
        item = self._tbl_gains.item(row, 0)
        if item is None:
            return
        nid = parse_leaf_node_id(item.text())
        if nid is not None:
            self._emit_selected_node(nid)

    def _on_gains_table_selection_changed(self) -> None:
        if self._syncing_node_selection:
            return
        sel_rows = sorted({idx.row() for idx in self._tbl_gains.selectedIndexes()})
        if len(sel_rows) != 1:
            return
        item = self._tbl_gains.item(sel_rows[0], 0)
        if item is None:
            return
        nid = parse_leaf_node_id(item.text())
        if nid is not None and nid != self._highlighted_node_id:
            self._emit_selected_node(nid)

    def _on_chart_point_selected(self, idx: int) -> None:
        if self._syncing_node_selection or idx < 0:
            return
        nid = self._charts.node_id_at(idx)
        if nid is None:
            nid = parse_leaf_node_id(self._charts.label_at(idx))
        if nid is not None:
            self._emit_selected_node(nid)

    def open_format_dialog(self) -> None:
        dlg = GainsFormatDialog(
            gains_by=self._gains_by,
            n_buckets=self._n_buckets,
            show_cumulative=self._show_cumulative,
            display_chart=self.current_subview_index == 1,
            hold_training_order=self._hold_training_order,
            target_type=self._target_type,
            theme=self._theme,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            opts = dlg.format_options()
            self._gains_by = str(opts["gains_by"])
            self._n_buckets = int(opts["n_buckets"])
            self._show_cumulative = bool(opts["show_cumulative"])
            self._hold_training_order = bool(opts.get("hold_training_order", False))
            if opts["display_chart"]:
                self.select_subview("charts")
            self._sync_order_lock_chrome()
            self.format_changed.emit(self._gains_by, self._n_buckets)
            self.format_options_changed.emit(self.gains_format_options())

    # --- Actions -----------------------------------------------------------

    def _on_gains_sort_changed(self, _index: int) -> None:
        order = self._combo_gains_sort.currentData()
        self._gains_sort_order = _normalize_sort_order(
            str(order) if order is not None else "rate_desc"
        )
        self._render_gains_table()

    def _on_copy_gains_table(self) -> None:
        _copy_full_table_tsv(self._tbl_gains)

    def _on_copy_charts_image(self) -> None:
        """Capture GainsCharts as a PNG pixmap and copy it to the system clipboard."""
        self._charts.copy_full_panel_image()

    def _on_copy_single_chart(self, kind: str) -> None:
        """Capture a single diagnostic chart PNG and copy it to the system clipboard."""
        self._charts.copy_chart_image(kind)

    def _on_copy_risks_table(self) -> None:
        copy_table_to_tsv(self._tbl_confusion)

    def _on_copy_stability_table(self) -> None:
        copy_table_to_tsv(self._tbl_stability)

    # --- Rendering ---------------------------------------------------------

    def _render_gains_table(self) -> None:
        prev_sync = self._syncing_node_selection
        self._syncing_node_selection = True
        try:
            self._tbl_gains.setRowCount(0)
            self._tbl_gains.setColumnCount(0)
            if self._dto is None:
                self._btn_copy_gains.setEnabled(False)
                self._sync_order_lock_chrome()
                return

            dto = self._dto
            mode = dto.stamp.governance_mode
            headers = _executive_gains_headers(mode)
            locked_order = self._effective_locked_order()
            exec_rows = _extract_executive_gains_rows(
                dto,
                mode,
                sort_order=self._gains_sort_order,
                locked_order=locked_order,
            )
            if dto.active_sample == "Training" and exec_rows:
                self._last_training_tree_id = dto.tree_id
                self._last_training_order = tuple(row[0] for row in exec_rows)
            mono_font = _mono_numeric_font()

            self._tbl_gains.setColumnCount(EXECUTIVE_GAINS_COLUMN_COUNT)
            self._tbl_gains.setHorizontalHeaderLabels(headers)
            gains_hdr = self._tbl_gains.horizontalHeader()
            gains_hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            gains_hdr.setStretchLastSection(False)
            self._tbl_gains.setRowCount(len(exec_rows))
            for r_idx, row_vals in enumerate(exec_rows):
                for c_idx, cell_text in enumerate(row_vals):
                    item = QTableWidgetItem(cell_text)
                    if c_idx == 0:
                        item.setTextAlignment(
                            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                        )
                    else:
                        item.setTextAlignment(
                            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                        )
                        item.setFont(mono_font)
                    self._tbl_gains.setItem(r_idx, c_idx, item)
            self._tbl_gains.resizeColumnsToContents()
            self._btn_copy_gains.setEnabled(len(exec_rows) > 0)
            self._sync_order_lock_chrome()
            if self._highlighted_node_id is not None:
                self._apply_highlighted_node()
        finally:
            self._syncing_node_selection = prev_sync

    def _render(self) -> None:
        for tbl in (self._tbl_gains, self._tbl_confusion, self._tbl_stability):
            tbl.setRowCount(0)
            tbl.setColumnCount(0)
        self._charts.set_data(None)
        self._mode_banner.setVisible(False)
        self._stability_unvalidated_banner.setVisible(False)
        self._risk_summary_card.setVisible(False)
        self._btn_copy_gains.setEnabled(False)
        self._btn_copy_charts.setEnabled(False)
        self._btn_copy_risks.setEnabled(False)
        self._btn_copy_stability.setEnabled(False)

        if self._dto is None:
            self._lbl_scope_chip.setVisible(False)
            self._lbl_stab_empty.setVisible(True)
            self._sync_order_lock_chrome()
            return

        dto = self._dto
        mode = dto.stamp.governance_mode
        mono_font = _mono_numeric_font()

        if dto.stamp.model_scope == "UNIVARIATE":
            pred = dto.stamp.univariate_predictor or "—"
            self._lbl_scope_chip.setText(
                tr("scope_univariate_chip_fmt").format(predictor=pred)
            )
            self._lbl_scope_chip.setToolTip(tr("scope_univariate_chip_tip"))
            self._lbl_scope_chip.setVisible(True)
        else:
            self._lbl_scope_chip.setVisible(False)

        # Contextual banner for RESEARCH and CUSTOM.
        if mode == "CUSTOM":
            inv = ", ".join(dto.stamp.relaxed_invariants) or "custom_parameters"
            self._mode_banner.setObjectName("customGovernanceBanner")
            self._lbl_mode_banner.setText(
                tr("v2p_gains_custom_banner").format(invariants=inv)
            )
            self._mode_banner.setVisible(True)
        elif mode == "RESEARCH":
            self._mode_banner.setObjectName("gainsModeBanner")
            self._lbl_mode_banner.setText(tr("v2p_gains_research_banner"))
            self._mode_banner.setVisible(True)

        # 0. Executive 9-column Gains Table (DEC-51, DEC-54, zero WOE/IV).
        self._render_gains_table()

        # 1. Charts (respects locked Training order when active on Testing/OOT).
        charts_payload = _dto_to_charts_payload(
            dto, locked_order=self._effective_locked_order()
        )
        self._charts.set_data(charts_payload)
        self._btn_copy_charts.setEnabled(
            bool(dto.gains_rows and charts_payload and charts_payload.get("rows"))
        )
        if self._highlighted_node_id is not None:
            self._apply_highlighted_node()

        # 2. Risks & Classification (executive header + Misclassification Matrix).
        risk_est, risk_se, accuracy = _compute_risk_summary(dto)
        if risk_est is not None or accuracy is not None:
            est_str = "—" if risk_est is None else f"{risk_est:.4f}"
            se_str = "—" if risk_se is None else f"{risk_se:.4f}"
            acc_str = (
                "—"
                if accuracy is None
                else f"{accuracy * 100.0:.2f}% ({accuracy:.4f})"
            )
            self._lbl_risk_est.setText(
                tr("v2p_gains_risk_summary_fmt").format(
                    est=est_str, se=se_str, acc=acc_str
                )
            )
            self._risk_summary_card.setVisible(True)

        if dto.confusion_matrix:
            if dto.confusion_labels:
                labels = list(dto.confusion_labels)
            elif len(dto.confusion_matrix) == 2:
                labels = [
                    tr_term("no_event", mode),
                    tr_term("event", mode),
                ]
            else:
                labels = [str(i) for i in range(len(dto.confusion_matrix))]
            self._tbl_confusion.setColumnCount(len(labels) + 1)
            self._tbl_confusion.setHorizontalHeaderLabels(
                [tr("v2p_gains_risks_corner")] + labels
            )
            cm_hdr = self._tbl_confusion.horizontalHeader()
            cm_hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            cm_hdr.setStretchLastSection(False)
            self._tbl_confusion.setRowCount(len(dto.confusion_matrix))
            for r_idx, row in enumerate(dto.confusion_matrix):
                row_lbl = labels[r_idx] if r_idx < len(labels) else str(r_idx)
                lbl_item = QTableWidgetItem(row_lbl)
                lbl_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )
                self._tbl_confusion.setItem(r_idx, 0, lbl_item)
                for c_idx, val in enumerate(row):
                    num_item = QTableWidgetItem(_fmt_matrix_cell(val))
                    num_item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                    num_item.setFont(mono_font)
                    self._tbl_confusion.setItem(r_idx, c_idx + 1, num_item)
            self._tbl_confusion.resizeColumnsToContents()
            self._btn_copy_risks.setEnabled(True)

        # 3. OOS / OOT Stability (localized readable labels, clean ints & 4dp reals).
        stab_rows: list[tuple[str, str, str, bool]] = []
        oos_scope = tr("v2p_stab_scope_oos")
        cv_scope = tr("v2p_stab_scope_cv")
        oot_scope = tr("v2p_stab_scope_oot")
        for k, v in dto.oos_metrics:
            disp, is_num = _format_stability_value(str(k), v, mode)
            stab_rows.append((oos_scope, _humanize_metric_key(str(k)), disp, is_num))
        for k, v in dto.cv_folds_summary:
            disp, is_num = _format_stability_value(str(k), v, mode)
            stab_rows.append((cv_scope, _humanize_metric_key(str(k)), disp, is_num))
        for k, v in _flatten_oot_entries(dto.oot_stability):
            metric_key = "n_eval_oot" if str(k).strip().lower() == "n_test" else str(k)
            disp, is_num = _format_stability_value(metric_key, v, mode)
            stab_rows.append((oot_scope, _humanize_metric_key(metric_key), disp, is_num))

        is_unvalidated = dto.validation_scheme == "none"
        self._stability_unvalidated_banner.setVisible(is_unvalidated)
        self._lbl_stab_unvalidated.setText(tr("unvalidated_stability_banner"))
        self._lbl_stab_empty.setVisible((not stab_rows) and (not is_unvalidated))
        if stab_rows:
            self._tbl_stability.setColumnCount(3)
            self._tbl_stability.setHorizontalHeaderLabels(
                [
                    tr("v2p_gains_stab_col_scope"),
                    tr("v2p_gains_stab_col_metric"),
                    tr("v2p_gains_stab_col_value"),
                ]
            )
            st_hdr = self._tbl_stability.horizontalHeader()
            st_hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            st_hdr.setStretchLastSection(False)
            self._tbl_stability.setRowCount(len(stab_rows))
            for r_idx, (scope, metric, val, is_num) in enumerate(stab_rows):
                scope_item = QTableWidgetItem(scope)
                scope_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )
                metric_item = QTableWidgetItem(metric)
                metric_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )
                val_item = QTableWidgetItem(val)
                if is_num:
                    val_item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                    val_item.setFont(mono_font)
                else:
                    val_item.setTextAlignment(
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                    )
                self._tbl_stability.setItem(r_idx, 0, scope_item)
                self._tbl_stability.setItem(r_idx, 1, metric_item)
                self._tbl_stability.setItem(r_idx, 2, val_item)
            self._tbl_stability.resizeColumnsToContents()
            self._btn_copy_stability.setEnabled(True)

    # --- Theme, i18n, and lifecycle (MAY-04) -------------------------------

    def _refresh_icons(self) -> None:
        copy_ico = load_icon("copy-tsv", theme=self._theme)
        self._btn_copy_gains.setIcon(copy_ico)
        self._btn_copy_charts.setIcon(copy_ico)
        self._btn_copy_risks.setIcon(copy_ico)
        self._btn_copy_stability.setIcon(copy_ico)
        self._btn_format.setIcon(load_icon("define-variable", theme=self._theme))

    def retheme(self, theme: str) -> None:
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        keys = (
            "v2p_gains_sub_table",
            "v2p_gains_sub_charts",
            "v2p_gains_sub_risks",
            "v2p_gains_sub_stability",
        )
        bold_font = QFont(self.font())
        bold_font.setWeight(QFont.Weight.Bold)
        fm = QFontMetrics(bold_font)
        for btn, k in zip(self._sub_buttons, keys, strict=True):
            raw_text = tr(k)
            btn.setText(_qt_btn_label(raw_text))
            btn.setMinimumWidth(0)
            btn.adjustSize()
            req_w = max(btn.sizeHint().width(), fm.horizontalAdvance(raw_text) + 32)
            btn.setMinimumWidth(req_w)

        self._combo_gains_sort.blockSignals(True)
        for idx, (_sort_key, i18n_key) in enumerate(GAINS_SORT_OPTIONS):
            self._combo_gains_sort.setItemText(idx, tr(i18n_key))
        self._combo_gains_sort.blockSignals(False)
        self._combo_gains_sort.updateGeometry()

        self._btn_copy_gains.setText(_qt_btn_label(tr("v2p_gains_btn_copy_tsv")))
        self._btn_copy_charts.setText(_qt_btn_label(tr("v2p_gains_copy_charts")))
        self._act_copy_charts_full.setText(tr("gains_copy_full_panel"))
        for kind, act in self._act_copy_chart_by_kind.items():
            act.setText(tr(f"gains_copy_chart_{kind}"))  # type: ignore[attr-defined]
        self._btn_format.setText(_qt_btn_label(tr("v2p_gains_btn_format")))
        self._lbl_order_locked.setText(tr("v2p_gains_order_locked_chip"))
        self._lbl_order_locked.setToolTip(tr("v2p_gains_fmt_hold_training_tip"))
        self._lbl_risks_title.setText(tr("v2p_gains_risks_title"))
        self._btn_copy_risks.setText(_qt_btn_label(tr("v2p_gains_btn_copy")))
        self._lbl_stab_title.setText(tr("v2p_gains_stab_title"))
        self._btn_copy_stability.setText(_qt_btn_label(tr("v2p_gains_btn_copy")))
        self._lbl_stab_empty.setText(tr("v2p_gains_no_oos_oot"))
        self._lbl_stab_unvalidated.setText(tr("unvalidated_stability_banner"))
        self._charts.retranslate_ui()
        self._render()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)
