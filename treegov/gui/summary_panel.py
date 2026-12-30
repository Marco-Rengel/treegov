"""Tri-state SummaryPanelV2 consuming SummaryDTO (Layer L2, DEC-26, DEC-51, BR-01).

Architectural contract (docs/8.0.d §4.2-§4.3, DEC-26, DEC-51, BR-01, CB-S4-02, MAY-04):
- Pure Layer L2 widget: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors (palette resolved strictly via ``PALETTES[theme]``)
  and zero hardcoded light icons.
- Strict tri-state rendering derived from ``SummaryDTO.stamp.governance_mode``:
  - ``BANKING``: formal SR 11-7 / BCBS CRE 32.4 / IFRS 9 header + explicit
    prudential vs. PIT accounting separation note.
  - ``RESEARCH``: clean neutral exploratory summary without Basel/PD jargon.
  - ``CUSTOM``: amber ``#customGovernanceBanner`` enumerating ``relaxed_invariants``.
- Presents a read-only styled executive HTML report in
  ``QTextBrowser#summaryReportView`` (100% escaped with
  ``html.escape(..., quote=True)``, ``REM-10``, bold block header and 4 bold
  section headings) while retaining ``self._plain_report_text`` so the
  ``Copy Report`` button (``#btnCopySummaryReport``) copies clean plain text
  ready for Word/Excel/MRM validation records, and preserving
  ``format_summary_markdown(dto)`` intact.
"""

from __future__ import annotations

import ast
import html
import math

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.advanced_options_dialog import format_engine_display_name
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.theme import PALETTES, available_themes
from treegov.gui.view_models import SummaryDTO

__all__ = [
    "SummaryPanelV2",
    "format_summary_html",
    "format_summary_markdown",
    "format_summary_report",
]

_DEFAULT_THEME: str = available_themes()[0]

_HEADER_KEY_BY_MODE: dict[str, str] = {
    "BANKING": "v2p_sum_header_banking",
    "RESEARCH": "v2p_sum_header_research",
    "CUSTOM": "v2p_sum_header_custom",
}

_METRIC_KEYS: frozenset[str] = frozenset(
    {
        "gini",
        "ks",
        "auc",
        "pr_auc",
        "accuracy",
        "brier",
        "brier_skill",
        "risk_estimate",
        "risk_se",
        "hl_stat",
        "hl_p",
        "psi",
        "gini_drop",
        "oos_metrics",
        "cv_report",
        "oot_report",
    }
)

_METRIC_LABELS: dict[str, str] = {
    "gini": "Gini",
    "ks": "KS",
    "auc": "AUC",
    "pr_auc": "PR-AUC",
    "accuracy": "Accuracy",
    "brier": "Brier",
    "brier_skill": "Brier Skill",
    "risk_estimate": "Risk Estimate",
    "risk_se": "Risk SE",
    "hl_stat": "Hosmer-Lemeshow Stat",
    "hl_p": "Hosmer-Lemeshow p-value",
    "psi": "PSI",
    "gini_drop": "Gini Drop",
}

_PRUDENTIAL_KEYS: frozenset[str] = frozenset(
    {"pd_floor", "apply_jeffreys", "prudential_disclaimer"}
)

_RULE_LINE: str = "=" * 72
_SUB_RULE: str = "-" * 72


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _esc(val: object) -> str:
    """Escape dynamic text for safe HTML rendering (REM-10)."""
    return html.escape(str(val), quote=True)


def _is_empty(val: str | None) -> bool:
    if val is None:
        return True
    return val.strip() in ("", "None", "[]", "()", "{}")


def _parse_literal(raw: str | None) -> object:
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped:
        return None
    try:
        return ast.literal_eval(stripped)
    except (ValueError, SyntaxError):
        return stripped


def _is_truthy_str(raw: str | None) -> bool:
    return raw is not None and raw.strip().lower() in ("true", "1", "yes")


def _is_falsy_str(raw: str | None) -> bool:
    return raw is not None and raw.strip().lower() in ("false", "0", "no")


def _format_weight_balance(raw: str | None) -> str | None:
    parsed = _parse_literal(raw)
    if not isinstance(parsed, dict):
        return None
    drift = parsed.get("max_abs_mass_drift")
    parts: list[str] = []
    if isinstance(drift, (int, float)) and not isinstance(drift, bool) and math.isfinite(float(drift)):
        parts.append(
            tr("v2p_sum_rpt_weight_drift_fmt").format(pct=f"{float(drift) * 100.0:.2f}")
        )
    warn = parsed.get("warning")
    if warn:
        parts.append(str(warn))
    return " · ".join(parts) if parts else None


def _format_auto_prune(raw: str | None) -> str | None:
    parsed = _parse_literal(raw)
    if not isinstance(parsed, dict):
        return None
    se_m = parsed.get("se_multiplier", 1.0)
    basis = str(parsed.get("eval_basis", "holdout"))
    alpha = parsed.get("selected_alpha", 0.0)
    leaves = parsed.get("selected_n_leaves", 0)
    risk = parsed.get("selected_risk")
    se_lbl = (
        tr("wiz2_adv_prune_min_risk")
        if isinstance(se_m, (int, float)) and float(se_m) <= 1e-12
        else f"{float(se_m):g}-SE"  # type: ignore[arg-type]
    )
    risk_txt = (
        f", risk={float(risk):.4f}"
        if isinstance(risk, (int, float)) and not isinstance(risk, bool) and math.isfinite(float(risk))
        else ""
    )
    return (
        f"{se_lbl} ({basis}): alpha={float(alpha):.4f}, "  # type: ignore[arg-type]
        f"leaves={int(leaves)}{risk_txt}"  # type: ignore[arg-type]
    )


def _format_priors_value(raw: str | None, adjust_by_costs: bool) -> str | None:
    if _is_empty(raw):
        return None
    stripped = str(raw).strip()
    low = stripped.lower()
    if low == "training":
        base = tr("wiz2_adv_priors_training")
    elif low == "equal":
        base = tr("wiz2_adv_priors_equal")
    else:
        parsed = _parse_literal(stripped)
        if isinstance(parsed, (list, tuple)) and parsed:
            nums = ", ".join(
                f"{float(v):.4f}" if isinstance(v, (int, float)) else str(v)
                for v in parsed
            )
            base = f"{tr('wiz2_adv_priors_custom')} [{nums}]"
        else:
            base = stripped
    if adjust_by_costs:
        return f"{base} ({tr('v2p_sum_rpt_priors_adj_costs')})"
    return base


def _clean_list_str(raw: str) -> str:
    """Format stringified Python lists/tuples cleanly without quotes/brackets."""
    stripped = raw.strip()
    if (stripped.startswith("[") and stripped.endswith("]")) or (
        stripped.startswith("(") and stripped.endswith(")")
    ):
        try:
            parsed = ast.literal_eval(stripped)
            if isinstance(parsed, (list, tuple)):
                return ", ".join(str(x) for x in parsed)
        except (ValueError, SyntaxError):
            pass
    return stripped


def _fmt_metric_value(raw: str) -> str:
    """Format numeric metric with dot decimal (DEC-10) when finite float."""
    stripped = raw.strip()
    try:
        fval = float(stripped)
    except ValueError:
        return stripped
    if not math.isfinite(fval):
        return "—"
    if "." not in stripped and "e" not in stripped.lower():
        return f"{int(round(fval)):,}"
    return f"{fval:.4f}"


def _format_kv_block(rows: list[tuple[str, str]]) -> list[str]:
    """Render aligned key-value lines with consistent label column width."""
    if not rows:
        return []
    width = max(24, min(36, max(len(k) for k, _ in rows)))
    return [f"  {k:<{width}} : {v}" for k, v in rows]


def _pairs_to_map(
    pairs: tuple[tuple[str, str], ...]
) -> dict[str, str]:
    return {str(k).strip().lower(): str(v) for k, v in pairs}


def _collect_metrics(dto: SummaryDTO) -> list[tuple[str, str]]:
    """Extract available performance metrics from SummaryDTO without inventing values."""
    collected: list[tuple[str, str]] = []
    seen: set[str] = set()

    def _add_metric(key_id: str, label: str, val_text: str) -> None:
        if key_id not in seen:
            seen.add(key_id)
            collected.append((label, val_text))

    for source in (dto.validation_info, dto.model_params):
        for raw_k, raw_v in source:
            kl = str(raw_k).strip().lower()
            if kl not in _METRIC_KEYS or _is_empty(raw_v):
                continue
            if kl == "oos_metrics":
                parsed = _parse_literal(raw_v)
                if isinstance(parsed, dict):
                    for mk, mv in parsed.items():
                        mkl = str(mk).strip().lower()
                        if mkl in _METRIC_LABELS and mv is not None:
                            _add_metric(
                                mkl, _METRIC_LABELS[mkl], _fmt_metric_value(str(mv))
                            )
                continue
            if kl == "cv_report":
                parsed = _parse_literal(raw_v)
                if isinstance(parsed, dict):
                    mean_map = parsed.get("metrics_mean")
                    std_map = parsed.get("metrics_std")
                    if isinstance(mean_map, dict):
                        for mk, mv in mean_map.items():
                            mkl = str(mk).strip().lower()
                            if mkl not in _METRIC_LABELS or mv is None:
                                continue
                            val_txt = _fmt_metric_value(str(mv))
                            if isinstance(std_map, dict) and mk in std_map and std_map[mk] is not None:
                                sv = std_map[mk]
                                if isinstance(sv, (int, float)) and not isinstance(sv, bool) and math.isfinite(float(sv)):
                                    val_txt = f"{val_txt} ± {float(sv):.4f}"
                            _add_metric(mkl, _METRIC_LABELS[mkl], val_txt)
                    else:
                        for mk, mv in parsed.items():
                            mkl = str(mk).strip().lower()
                            if mkl in _METRIC_LABELS and mv is not None:
                                _add_metric(
                                    mkl, _METRIC_LABELS[mkl], _fmt_metric_value(str(mv))
                                )
                continue
            if kl == "oot_report":
                parsed = _parse_literal(raw_v)
                if isinstance(parsed, dict):
                    psi_obj = parsed.get("psi")
                    if isinstance(psi_obj, dict) and psi_obj.get("psi") is not None:
                        psi_str = _fmt_metric_value(str(psi_obj["psi"]))
                        flag = psi_obj.get("flag")
                        _add_metric(
                            "psi",
                            _METRIC_LABELS["psi"],
                            f"{psi_str} ({flag})" if flag else psi_str,
                        )
                    elif psi_obj is not None and not isinstance(psi_obj, dict):
                        _add_metric("psi", _METRIC_LABELS["psi"], _fmt_metric_value(str(psi_obj)))

                    drop_obj = parsed.get("drop")
                    if isinstance(drop_obj, dict) and drop_obj.get("drop_oot") is not None:
                        drop_str = _fmt_metric_value(str(drop_obj["drop_oot"]))
                        alert = drop_obj.get("alert_oot")
                        _add_metric(
                            "gini_drop",
                            _METRIC_LABELS["gini_drop"],
                            f"{drop_str} ({alert})" if alert else drop_str,
                        )
                    elif parsed.get("gini_drop") is not None:
                        _add_metric(
                            "gini_drop",
                            _METRIC_LABELS["gini_drop"],
                            _fmt_metric_value(str(parsed["gini_drop"])),
                        )

                    oot_m = parsed.get("metrics")
                    if isinstance(oot_m, dict):
                        for mk in ("gini", "ks", "auc", "brier"):
                            mv = oot_m.get(mk)
                            if mv is not None:
                                _add_metric(
                                    f"oot_{mk}",
                                    f"OOT {_METRIC_LABELS[mk]}",
                                    _fmt_metric_value(str(mv)),
                                )
                    else:
                        for mk, mv in parsed.items():
                            mkl = str(mk).strip().lower()
                            if mkl in _METRIC_LABELS and mv is not None:
                                _add_metric(
                                    mkl, _METRIC_LABELS[mkl], _fmt_metric_value(str(mv))
                                )
                continue
            label = _METRIC_LABELS.get(kl, str(raw_k))
            _add_metric(kl, label, _fmt_metric_value(str(raw_v)))
    return collected


def _build_summary_sections(
    dto: SummaryDTO,
) -> tuple[str, list[tuple[str, list[tuple[str, str]], str | None]]]:
    """Build the canonical header and 4 executive sections from SummaryDTO."""
    stamp = dto.stamp
    mode = stamp.governance_mode
    ds = _pairs_to_map(dto.dataset_info)
    mp = _pairs_to_map(dto.model_params)
    vi = _pairs_to_map(dto.validation_info)
    ga = _pairs_to_map(dto.governance_audit)

    header_title = tr(_HEADER_KEY_BY_MODE[mode])

    # --- Section 1: MODEL & PROJECT ----------------------------------------
    sec1_rows: list[tuple[str, str]] = [(tr("v2p_sum_rpt_tree"), dto.tree_name)]
    scope_disp = (
        tr("scope_univariate_val_fmt").format(
            predictor=stamp.univariate_predictor or "—"
        )
        if stamp.model_scope == "UNIVARIATE"
        else tr("scope_multivariate_val")
    )
    sec1_rows.append((tr("v2p_sum_rpt_model_scope"), scope_disp))
    consumed_mp: set[str] = {
        "fingerprint",
        "governance_mode",
        "model_scope",
        "univariate_predictor",
        "cost_matrix_active",
        "criterion",
        "chi2_method",
        "allow_split_merged",
    }
    consumed_ds: set[str] = {"path", "cost_matrix", "population_ok_values"}

    method = mp.get("method") or mp.get("engine")
    if not _is_empty(method):
        sec1_rows.append(
            (tr("v2p_sum_rpt_method"), format_engine_display_name(str(method)))
        )
        consumed_mp.update({"method", "engine"})

    criterion = mp.get("criterion")
    if not _is_empty(criterion):
        crit_map = {
            "gini": tr("wiz2_adv_crt_gini"),
            "twoing": tr("wiz2_adv_crt_twoing"),
            "ordered_twoing": tr("wiz2_adv_crt_ordered_twoing"),
        }
        sec1_rows.append(
            (tr("v2p_sum_rpt_criterion"), crit_map.get(str(criterion).strip().lower(), str(criterion)))
        )

    chi2_method = mp.get("chi2_method")
    if not _is_empty(chi2_method):
        chi2_map = {
            "pearson": tr("wiz2_adv_chi2_pearson"),
            "likelihood_ratio": tr("wiz2_adv_chi2_lr"),
        }
        sec1_rows.append(
            (tr("v2p_sum_rpt_chi2_method"), chi2_map.get(str(chi2_method).strip().lower(), str(chi2_method)))
        )

    if _is_truthy_str(mp.get("allow_split_merged")):
        sec1_rows.append((tr("wiz2_adv_allow_split_merged"), tr("summary_yes")))

    target = ds.get("target")
    if not _is_empty(target):
        t_disp = str(target)
        t_cls = mp.get("target_class")
        if not _is_empty(t_cls):
            t_disp = tr("v2p_sum_rpt_target_class_fmt").format(
                target=t_disp, cls=t_cls
            )
            consumed_mp.add("target_class")
        sec1_rows.append((tr("v2p_sum_rpt_target"), t_disp))
        consumed_ds.add("target")
    if "class_labels" in mp:
        consumed_mp.add("class_labels")

    n_nodes = mp.get("n_nodes")
    n_leaves = mp.get("n_terminal") or mp.get("n_leaves")
    max_depth = mp.get("max_depth")
    if any(not _is_empty(x) for x in (n_nodes, n_leaves, max_depth)):
        struct_str = (
            f"{n_nodes if not _is_empty(n_nodes) else '—'} / "
            f"{n_leaves if not _is_empty(n_leaves) else '—'} / "
            f"{max_depth if not _is_empty(max_depth) else '—'}"
        )
        sec1_rows.append((tr("v2p_sum_rpt_structure"), struct_str))
        consumed_mp.update({"n_nodes", "n_terminal", "n_leaves", "max_depth"})

    active_sample = mp.get("active_sample") or vi.get("active_sample")
    if not _is_empty(active_sample):
        sec1_rows.append((tr("v2p_sum_rpt_active_sample"), str(active_sample)))
        consumed_mp.add("active_sample")

    n_rows = ds.get("n_rows") or ds.get("rows")
    if not _is_empty(n_rows):
        sec1_rows.append((tr("v2p_sum_rpt_dataset_rows"), str(n_rows)))
        consumed_ds.update({"n_rows", "rows"})

    n_cols = ds.get("n_cols")
    if not _is_empty(n_cols):
        sec1_rows.append((tr("v2p_sum_rpt_dataset_cols"), str(n_cols)))
        consumed_ds.add("n_cols")

    preds = ds.get("predictors")
    if not _is_empty(preds):
        sec1_rows.append((tr("v2p_sum_rpt_predictors"), _clean_list_str(str(preds))))
        consumed_ds.add("predictors")

    w_col = ds.get("weights_col")
    if not _is_empty(w_col):
        sec1_rows.append((tr("v2p_sum_rpt_weights"), str(w_col)))
    consumed_ds.add("weights_col")

    pop_col = ds.get("population_col")
    if not _is_empty(pop_col):
        sec1_rows.append((tr("v2p_sum_rpt_population"), str(pop_col)))
    consumed_ds.add("population_col")

    sec1_rows.append((tr("v2p_sum_rpt_fingerprint"), stamp.params_fingerprint))

    for k, v in dto.model_params:
        kl = str(k).strip().lower()
        if kl not in consumed_mp and kl not in _METRIC_KEYS and not _is_empty(v):
            sec1_rows.append((str(k), str(v)))
    for k, v in dto.dataset_info:
        kl = str(k).strip().lower()
        if kl not in consumed_ds and kl not in _METRIC_KEYS and not _is_empty(v):
            sec1_rows.append((str(k), str(v)))

    # --- Section 2: VALIDATION & PARTITION ---------------------------------
    sec2_rows: list[tuple[str, str]] = []
    consumed_vi: set[str] = {
        "active_sample",
        "has_oos",
        "has_cv",
        "is_unvalidated",
        "validation_warning",
    }

    scheme = vi.get("scheme") or dto.validation_scheme
    is_unvalidated = (
        str(dto.validation_scheme).strip().lower() == "none"
        or str(scheme or "").strip().lower() == "none"
    )
    if is_unvalidated:
        sec2_rows.append(
            (tr("unvalidated_summary_status_lbl"), tr("unvalidated_summary_status_val"))
        )
    if not _is_empty(scheme):
        scheme_low = str(scheme).strip().lower()
        if scheme_low == "holdout":
            scheme_disp = tr("v2p_sum_scheme_holdout")
        elif scheme_low == "cv":
            scheme_disp = tr("v2p_sum_scheme_cv")
        elif scheme_low == "none":
            scheme_disp = tr("v2p_sum_scheme_none")
        else:
            scheme_disp = str(scheme)
        sec2_rows.append((tr("v2p_sum_rpt_scheme"), scheme_disp))
        consumed_vi.add("scheme")

    train_frac = vi.get("train_frac")
    if not _is_empty(train_frac):
        sec2_rows.append((tr("v2p_sum_rpt_train_frac"), str(train_frac)))
        consumed_vi.add("train_frac")

    cv_k = vi.get("cv_k")
    if not _is_empty(cv_k):
        sec2_rows.append((tr("v2p_sum_rpt_cv_k"), str(cv_k)))
    consumed_vi.add("cv_k")

    seed = vi.get("seed")
    if not _is_empty(seed):
        sec2_rows.append((tr("v2p_sum_rpt_seed"), str(seed)))
        consumed_vi.add("seed")

    n_train = vi.get("n_train")
    n_test = vi.get("n_test")
    n_oot = vi.get("n_oot")
    if any(not _is_empty(x) for x in (n_train, n_test, n_oot)):
        counts_str = (
            f"{n_train if not _is_empty(n_train) else '—'} / "
            f"{n_test if not _is_empty(n_test) else '—'} / "
            f"{n_oot if not _is_empty(n_oot) else '—'}"
        )
        sec2_rows.append((tr("v2p_sum_rpt_counts"), counts_str))
        consumed_vi.update({"n_train", "n_test", "n_oot"})

    n_excl = vi.get("n_excluded_population")
    if not _is_empty(n_excl) and str(n_excl).strip() != "0":
        sec2_rows.append((tr("v2p_sum_rpt_excluded_pop"), str(n_excl)))
    consumed_vi.add("n_excluded_population")

    strat_by = vi.get("stratify_by")
    wb_str = _format_weight_balance(vi.get("weight_balance"))
    if not _is_empty(strat_by) and (
        str(strat_by).strip().lower() != "count" or wb_str is not None
    ):
        strat_disp = (
            tr("wiz2_s3_stratify_weight")
            if str(strat_by).strip().lower() == "weight"
            else tr("wiz2_s3_stratify_count")
        )
        sec2_rows.append((tr("v2p_sum_rpt_stratify_by"), strat_disp))
    if wb_str is not None:
        sec2_rows.append((tr("v2p_sum_rpt_weight_balance"), wb_str))
    consumed_vi.update({"stratify_by", "weight_balance"})

    for k, v in dto.validation_info:
        kl = str(k).strip().lower()
        if kl not in consumed_vi and kl not in _METRIC_KEYS and not _is_empty(v):
            sec2_rows.append((str(k), str(v)))

    # --- Section 3: GOVERNANCE & CALIBRATION -------------------------------
    if mode == "BANKING":
        gov_disp = tr("v2p_gov_label_banking")
    elif mode == "RESEARCH":
        gov_disp = tr("v2p_gov_label_research")
    else:
        details = ", ".join(stamp.relaxed_invariants) or "custom_parameters"
        gov_disp = tr("v2p_gov_label_custom_fmt").format(details=details)
    sec3_rows: list[tuple[str, str]] = [
        (tr("v2p_sum_rpt_gov_mode"), gov_disp),
    ]
    consumed_ga: set[str] = set(_PRUDENTIAL_KEYS)

    if mode == "BANKING":
        sec3_rows.append(
            (
                tr("v2p_sum_rpt_jeffreys"),
                tr("summary_yes") if stamp.apply_jeffreys else tr("summary_no"),
            )
        )
        floor_str = "—" if stamp.pd_floor is None else f"{stamp.pd_floor:g}"
        sec3_rows.append((tr("v2p_sum_rpt_pd_floor"), floor_str))
        sec3_rows.append(
            (tr("v2p_sum_rpt_overrides"), str(stamp.manual_overrides_count))
        )
    elif mode == "CUSTOM":
        inv = ", ".join(stamp.relaxed_invariants) or "custom_parameters"
        sec3_rows.append((tr("v2p_sum_rpt_relaxed"), inv))
        sec3_rows.append(
            (
                tr("v2p_sum_rpt_jeffreys"),
                tr("summary_yes") if stamp.apply_jeffreys else tr("summary_no"),
            )
        )
        floor_str = "—" if stamp.pd_floor is None else f"{stamp.pd_floor:g}"
        sec3_rows.append((tr("v2p_sum_rpt_pd_floor"), floor_str))
        sec3_rows.append(
            (tr("v2p_sum_rpt_overrides"), str(stamp.manual_overrides_count))
        )
    else:
        # RESEARCH: strictly omit Jeffreys / PD Floor / Basel prudential rows.
        sec3_rows.append(
            (tr("v2p_sum_rpt_manual_edits"), str(stamp.manual_overrides_count))
        )

    for ga_key, label_key in (
        ("min_parent_size", "v2p_sum_rpt_min_parent_size"),
        ("min_child_size", "v2p_sum_rpt_min_child_size"),
        ("min_child_weight", "v2p_sum_rpt_min_child_weight"),
        ("max_depth_param", "v2p_sum_rpt_max_depth_param"),
    ):
        val = ga.get(ga_key)
        if not _is_empty(val):
            sec3_rows.append((tr(label_key), str(val)))
        consumed_ga.add(ga_key)

    bonf_raw = ga.get("bonferroni_adjust")
    if _is_falsy_str(bonf_raw):
        sec3_rows.append((tr("v2p_sum_rpt_bonferroni_warn"), tr("wiz2_adv_bonferroni_warn")))
    consumed_ga.add("bonferroni_adjust")

    adj_costs = _is_truthy_str(ga.get("adjust_priors_by_costs"))
    priors_raw = ga.get("priors")
    if not _is_empty(priors_raw) and (
        str(priors_raw).strip().lower() != "training" or adj_costs
    ):
        priors_disp = _format_priors_value(priors_raw, adj_costs)
        if priors_disp is not None:
            sec3_rows.append((tr("v2p_sum_rpt_priors"), priors_disp))
    consumed_ga.update({"priors", "adjust_priors_by_costs"})

    cm_active = _is_truthy_str(ga.get("cost_matrix_active")) or _is_truthy_str(
        mp.get("cost_matrix_active")
    )
    if cm_active:
        sec3_rows.append(
            (tr("v2p_sum_rpt_cost_matrix"), tr("v2p_sum_rpt_cost_matrix_active"))
        )
    consumed_ga.add("cost_matrix_active")

    ap_disp = _format_auto_prune(ga.get("auto_prune"))
    if ap_disp is not None:
        sec3_rows.append((tr("v2p_sum_rpt_auto_prune"), ap_disp))
    consumed_ga.add("auto_prune")

    raw_warns = _parse_literal(ga.get("mrm_warnings"))
    if isinstance(raw_warns, (list, tuple)) and raw_warns:
        warn_joined = " ; ".join(str(w) for w in raw_warns if str(w).strip())
        if warn_joined:
            sec3_rows.append((tr("v2p_sum_rpt_mrm_warnings"), warn_joined))
    consumed_ga.add("mrm_warnings")

    for k, v in dto.governance_audit:
        kl = str(k).strip().lower()
        if kl in consumed_ga or _is_empty(v):
            continue
        if mode == "RESEARCH" and ("pd" in kl or "jeffreys" in kl or "basel" in kl):
            continue
        sec3_rows.append((str(k), str(v)))

    if mode == "BANKING":
        note = dto.prudential_disclaimer or tr("v2p_sum_prudential_note")
        sec3_rows.append((tr("v2p_sum_rpt_note"), note))

    # --- Section 4: PERFORMANCE METRICS ------------------------------------
    metrics = _collect_metrics(dto)

    sections: list[tuple[str, list[tuple[str, str]], str | None]] = [
        (tr("v2p_sum_rpt_sec_model"), sec1_rows, None),
        (tr("v2p_sum_rpt_sec_validation"), sec2_rows, "—"),
        (tr("v2p_sum_rpt_sec_governance"), sec3_rows, None),
        (tr("v2p_sum_rpt_sec_metrics"), metrics, tr("v2p_sum_rpt_no_metrics")),
    ]
    return header_title, sections


def format_summary_report(dto: SummaryDTO) -> str:
    """Format SummaryDTO as a clean 4-section plain-text report (DEC-26, DEC-51)."""
    stamp = dto.stamp
    header_title, sections = _build_summary_sections(dto)

    lines: list[str] = [
        _RULE_LINE,
        header_title,
        f"{tr('v2p_sum_rpt_utc'):<24} : {stamp.utc_timestamp}",
        f"{tr('v2p_sum_rpt_fingerprint'):<24} : {stamp.params_fingerprint}",
        _RULE_LINE,
        "",
    ]
    for title, rows, empty_msg in sections:
        lines.extend([title, _SUB_RULE])
        if rows:
            lines.extend(_format_kv_block(rows))
        elif empty_msg:
            lines.append(f"  {empty_msg}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def format_summary_html(
    dto: SummaryDTO, *, theme: str = _DEFAULT_THEME
) -> str:
    """Render SummaryDTO as escaped executive HTML using PALETTES[theme] (DEC-51, REM-10)."""
    pal = PALETTES.get(theme, PALETTES[_DEFAULT_THEME])
    stamp = dto.stamp
    mode = stamp.governance_mode
    header_title, sections = _build_summary_sections(dto)

    bg = pal["SURFACE_ELEVATED"]
    fg = pal["FG"]
    fg_sec = pal["FG_SECONDARY"]
    border = pal["BORDER"]
    accent = pal["ACCENT"]
    mode_bg = pal.get(f"MODE_{mode}_BG", pal["SURFACE"])
    mode_fg = pal.get(f"MODE_{mode}_FG", fg)
    mode_border = pal.get(f"MODE_{mode}_BORDER", border)

    parts: list[str] = [
        f"<div style=\"background-color:{bg}; color:{fg}; "
        "font-family:'Segoe UI','Inter',Arial,sans-serif; font-size:9.5pt; "
        'padding:6px 8px;">',
        f"<table width=\"100%\" cellspacing=\"0\" cellpadding=\"6\" "
        f"style=\"background-color:{mode_bg}; border:1px solid {mode_border}; "
        'margin-bottom:8px;">',
        "<tr><td>",
        f"<div style=\"color:{mode_fg}; font-size:10.5pt;\">"
        f"<b>{_esc(header_title)}</b></div>",
        f"<div style=\"color:{fg_sec}; font-size:8.5pt; margin-top:3px; "
        "font-family:'Cascadia Mono','Consolas','Courier New',monospace;\">"
        f"{_esc(tr('v2p_sum_rpt_utc'))}: {_esc(stamp.utc_timestamp)}"
        f" &nbsp;&middot;&nbsp; "
        f"{_esc(tr('v2p_sum_rpt_fingerprint'))}: {_esc(stamp.params_fingerprint)}"
        "</div>",
        "</td></tr></table>",
    ]

    for title, rows, empty_msg in sections:
        parts.append(
            f"<div style=\"margin-top:10px; margin-bottom:4px; padding-bottom:3px; "
            f"border-bottom:1px solid {border}; color:{accent}; font-size:10pt;\">"
            f"<b>{_esc(title)}</b></div>"
        )
        if rows:
            parts.append(
                '<table width="100%" cellspacing="0" cellpadding="2" '
                'style="border-collapse:collapse;">'
            )
            for key, val in rows:
                parts.append(
                    "<tr>"
                    f"<td width=\"34%\" valign=\"top\" "
                    f"style=\"color:{fg_sec}; padding:2px 8px 2px 2px;\">"
                    f"{_esc(key)}</td>"
                    f"<td valign=\"top\" "
                    f"style=\"color:{fg}; padding:2px 2px;\">"
                    f"{_esc(val)}</td>"
                    "</tr>"
                )
            parts.append("</table>")
        elif empty_msg:
            parts.append(
                f"<div style=\"color:{fg_sec}; padding:2px 4px;\">"
                f"{_esc(empty_msg)}</div>"
            )

    parts.append("</div>")
    return "".join(parts)


def format_summary_markdown(dto: SummaryDTO) -> str:
    """Serialize a SummaryDTO into a tri-state Markdown audit record."""
    stamp = dto.stamp
    mode = stamp.governance_mode
    scope_md = (
        tr("scope_univariate_val_fmt").format(
            predictor=stamp.univariate_predictor or "—"
        )
        if stamp.model_scope == "UNIVARIATE"
        else tr("scope_multivariate_val")
    )
    lines: list[str] = [
        f"# {tr(_HEADER_KEY_BY_MODE[mode])}",
        "",
        f"- **Tree:** {dto.tree_name}",
        f"- **{tr('v2p_sum_rpt_model_scope')}:** {scope_md}",
        f"- **Governance Status:** {stamp.canonical_label}",
        f"- **Params Fingerprint:** `{stamp.params_fingerprint}`",
        f"- **UTC Timestamp:** `{stamp.utc_timestamp}`",
        "",
    ]
    if mode == "BANKING":
        note = dto.prudential_disclaimer or tr("v2p_sum_prudential_note")
        lines.extend([f"> {note}", ""])
    elif mode == "CUSTOM":
        inv = ", ".join(stamp.relaxed_invariants) or "custom_parameters"
        lines.extend(
            [f"> WARNING: CUSTOM — Non-regulatory (relaxed invariants: {inv})", ""]
        )
    if str(dto.validation_scheme).strip().lower() == "none":
        lines.extend(
            [
                f"- **{tr('unvalidated_summary_status_lbl')}:** "
                f"{tr('unvalidated_summary_status_val')}",
                f"> [!WARNING] {tr('unvalidated_summary_banner')}",
                "",
            ]
        )

    sections: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
        (tr("v2p_sum_sec_dataset"), dto.dataset_info),
        (tr("v2p_sum_sec_model"), dto.model_params),
        (tr("v2p_sum_sec_validation"), dto.validation_info),
        (tr("v2p_sum_sec_governance"), dto.governance_audit),
    )
    for title, rows in sections:
        filtered = [
            (k, v)
            for k, v in rows
            if not (mode == "RESEARCH" and str(k).lower() in _PRUDENTIAL_KEYS)
        ]
        if not filtered:
            continue
        lines.extend([f"## {title}", "", "| Field | Value |", "|---|---|"])
        for k, v in filtered:
            v_disp = (
                format_engine_display_name(v)
                if str(k).strip().lower() in ("method", "engine")
                else v
            )
            lines.append(f"| {k} | {v_disp} |")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


class SummaryPanelV2(QWidget):
    """Tri-state executive HTML summary panel consuming ``SummaryDTO`` (L2)."""

    def __init__(
        self,
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._dto: SummaryDTO | None = None
        self._plain_report_text: str = ""
        self._report_html: str = ""
        self._bus_connected: bool = False

        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def report_view(self) -> QTextBrowser:
        """Return the read-only executive HTML summary report browser."""
        return self._report_view

    @property
    def scope_chip(self) -> QLabel:
        """Return the UNIVARIATE scope provenance chip (DEC-60)."""
        return self._lbl_scope_chip

    def report_text(self) -> str:
        """Return the clean plain-text summary report (no HTML tags)."""
        return self._plain_report_text

    def report_html(self) -> str:
        """Return the rendered escaped HTML report string."""
        return self._report_html

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Compact top bar with tri-state header + UNIVARIATE scope chip + Copy Report button (DEC-51, DEC-60).
        hdr_row = QHBoxLayout()
        self._lbl_header = QLabel()
        self._lbl_header.setObjectName("lblSummaryHeader")
        self._lbl_header.setProperty("governanceMode", "BANKING")
        self._lbl_scope_chip = QLabel()
        self._lbl_scope_chip.setObjectName("lblSummaryScopeChip")
        self._lbl_scope_chip.setProperty("modelScope", "UNIVARIATE")
        self._lbl_scope_chip.setVisible(False)
        self._btn_copy_report = QPushButton()
        self._btn_copy_report.setObjectName("btnCopySummaryReport")
        self._btn_copy_report.clicked.connect(self._on_copy_report)
        hdr_row.addWidget(self._lbl_header, 1)
        hdr_row.addWidget(self._lbl_scope_chip, 0)
        hdr_row.addWidget(self._btn_copy_report)
        layout.addLayout(hdr_row)

        # Amber CUSTOM banner (visible only in CUSTOM mode).
        self._custom_banner = QFrame()
        self._custom_banner.setObjectName("customGovernanceBanner")
        self._custom_banner.setVisible(False)
        cb_row = QHBoxLayout(self._custom_banner)
        cb_row.setContentsMargins(8, 4, 8, 4)
        self._lbl_custom_icon = QLabel()
        self._lbl_custom_text = QLabel()
        self._lbl_custom_text.setWordWrap(True)
        cb_row.addWidget(self._lbl_custom_icon)
        cb_row.addWidget(self._lbl_custom_text, 1)
        layout.addWidget(self._custom_banner)

        # Persistent amber warning banner when validation_scheme == "none" (DEC-55).
        self._unvalidated_banner = QFrame()
        self._unvalidated_banner.setObjectName("summaryUnvalidatedBanner")
        self._unvalidated_banner.setProperty("severity", "warn")
        self._unvalidated_banner.setVisible(False)
        ub_row = QHBoxLayout(self._unvalidated_banner)
        ub_row.setContentsMargins(8, 4, 8, 4)
        self._lbl_unvalidated_text = QLabel()
        self._lbl_unvalidated_text.setObjectName("lblSummaryUnvalidated")
        self._lbl_unvalidated_text.setWordWrap(True)
        ub_row.addWidget(self._lbl_unvalidated_text, 1)
        layout.addWidget(self._unvalidated_banner)

        # Prudential separation note (visible only in BANKING mode).
        self._lbl_prudential = QLabel()
        self._lbl_prudential.setObjectName("lblSummaryPrudentialNote")
        self._lbl_prudential.setProperty("role", "secondary")
        self._lbl_prudential.setWordWrap(True)
        self._lbl_prudential.setVisible(False)
        layout.addWidget(self._lbl_prudential)

        # Read-only executive HTML report view (DEC-51, REM-10).
        self._report_view = QTextBrowser()
        self._report_view.setObjectName("summaryReportView")
        self._report_view.setReadOnly(True)
        self._report_view.setOpenExternalLinks(False)
        self._report_view.setOpenLinks(False)
        layout.addWidget(self._report_view, 1)

    def set_summary(self, dto: SummaryDTO | None) -> None:
        """Render a SummaryDTO in strict tri-state executive HTML report mode."""
        self._dto = dto
        self._render()

    def clear(self) -> None:
        self.set_summary(None)

    def _render(self) -> None:
        self._report_view.clear()
        self._plain_report_text = ""
        self._report_html = ""
        if self._dto is None:
            self._lbl_header.setText("")
            self._lbl_scope_chip.setVisible(False)
            self._custom_banner.setVisible(False)
            self._unvalidated_banner.setVisible(False)
            self._lbl_prudential.setVisible(False)
            self._btn_copy_report.setEnabled(False)
            return

        stamp = self._dto.stamp
        mode = stamp.governance_mode
        self._lbl_header.setProperty("governanceMode", mode)
        self._lbl_header.setText(
            f"{tr(_HEADER_KEY_BY_MODE[mode])} · FP={stamp.params_fingerprint}"
        )
        _repolish(self._lbl_header)

        if stamp.model_scope == "UNIVARIATE":
            pred = stamp.univariate_predictor or "—"
            self._lbl_scope_chip.setText(
                tr("scope_univariate_chip_fmt").format(predictor=pred)
            )
            self._lbl_scope_chip.setToolTip(tr("scope_univariate_chip_tip"))
            self._lbl_scope_chip.setVisible(True)
            _repolish(self._lbl_scope_chip)
        else:
            self._lbl_scope_chip.setVisible(False)

        is_unvalidated = str(self._dto.validation_scheme).strip().lower() == "none"
        self._lbl_unvalidated_text.setText(tr("unvalidated_summary_banner"))
        self._unvalidated_banner.setVisible(is_unvalidated)

        if mode == "BANKING":
            self._custom_banner.setVisible(False)
            self._lbl_prudential.setText(
                self._dto.prudential_disclaimer or tr("v2p_sum_prudential_note")
            )
            self._lbl_prudential.setVisible(True)
        elif mode == "CUSTOM":
            inv = ", ".join(stamp.relaxed_invariants) or "custom_parameters"
            self._lbl_custom_text.setText(
                tr("v2p_gains_custom_banner").format(invariants=inv)
            )
            self._custom_banner.setVisible(True)
            self._lbl_prudential.setVisible(False)
        else:
            self._custom_banner.setVisible(False)
            self._lbl_prudential.setVisible(False)

        self._plain_report_text = format_summary_report(self._dto)
        self._report_html = format_summary_html(self._dto, theme=self._theme)
        self._report_view.setHtml(self._report_html)
        self._btn_copy_report.setEnabled(True)

    def _on_copy_report(self) -> None:
        if self._dto is None:
            return
        text = self._plain_report_text or format_summary_report(self._dto)
        clip = QApplication.clipboard()
        if clip is not None:
            clip.setText(text)

    def _refresh_icons(self) -> None:
        self._btn_copy_report.setIcon(load_icon("copy-tsv", theme=self._theme))
        self._lbl_custom_icon.setPixmap(
            load_icon("gov-custom", theme=self._theme).pixmap(16, 16)
        )

    def retheme(self, theme: str) -> None:
        self._theme = theme
        self._refresh_icons()
        self._render()

    def retranslate_ui(self) -> None:
        self._btn_copy_report.setText(tr("v2p_sum_copy_report"))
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
