"""E2E wiring helpers for WorkbenchShell: ModelWizard, panel sync, and 7 exports (Layer L3).

Architectural contract (docs/8.0.d §6, DEC-28, DEC-35, MAY-04):
- Pure Layer L3 helper: zero backend_v3, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero hardcoded light icons.
- Orchestrates ModelWizard launch, SessionCoordinator pipeline execution,
  full 5-panel synchronization, and the 7 File > Export destinations.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog

from frontend_v3._shell_mrm_wiring import (
    open_batch_scoring_dialog, open_champion_challenger_dialog, open_ecl_dialog,
    open_load_oot_dialog, open_manual_override_dialog, open_prune_dialog,
    open_univariate_dialog,
)
from frontend_v3.advanced_options_dialog import AdvancedOptionsDialog
from frontend_v3.define_variable_dialog import DefineVariableDialog
from frontend_v3.export_utils_v2 import (
    export_gains_chart, export_gains_table, export_model_artifact, export_risk_table,
    export_rules_file, export_summary_file, export_tree_html5,
)
from frontend_v3.i18n import tr
from frontend_v3.model_wizard import ModelWizard
from frontend_v3.terminal_rule_dialog import TerminalRuleSelectionDialog

__all__ = [
    "apply_wizard_spec", "build_dataset_meta_from_coordinator", "export_destination",
    "launch_model_wizard", "open_advanced_options_dialog", "open_batch_scoring_dialog",
    "open_champion_challenger_dialog", "open_define_variable_dialog", "open_ecl_dialog",
    "open_load_oot_dialog", "open_manual_override_dialog", "open_prune_dialog",
    "open_select_terminal_rule_dialog", "open_univariate_dialog", "refresh_all_panels",
    "show_cv_results", "wire_v2_panels",
]

_EXPORT_DIALOG_SPECS: dict[str, tuple[str, str, str]] = {
    "act_export_model": ("menu_export_model", "model.json", "JSON (*.json);;XML (*.xml)"),
    "act_export_tree_html": ("menu_export_tree_html", "tree.html", "HTML5 (*.html)"),
    "act_export_gains": ("menu_export_gains", "gains.csv", "CSV (*.csv);;TSV (*.tsv);;HTML (*.html)"),
    "act_export_chart": ("menu_export_chart", "gains_chart.png", "PNG (*.png);;SVG (*.svg)"),
    "act_export_risk": ("menu_export_risk", "risk_table.csv", "CSV (*.csv);;TSV (*.tsv);;HTML (*.html)"),
    "act_export_rules": ("menu_export_rules", "rules.sql", "SQL (*.sql);;Python (*.py);;Markdown (*.md)"),
    "act_export_summary": ("menu_export_summary", "summary.md", "Markdown (*.md);;HTML (*.html);;Text (*.txt)"),
}


def _to_native_key(raw: object) -> int | float | str:
    val = raw.item() if hasattr(raw, "item") and callable(raw.item) else raw
    if isinstance(val, int) and not isinstance(val, bool):
        return int(val)
    return float(val) if isinstance(val, float) else str(val)


def _adapt_target_profile(raw: Mapping[object, object]) -> dict[str, object]:
    """Adapt structured or flat ``{val: count}`` target profile for ModelWizard."""
    is_struct = "classes" in raw and isinstance(raw.get("counts"), Mapping)
    raw_counts: Mapping[object, object] = raw["counts"] if is_struct else raw  # type: ignore[assignment]
    explicit_default = raw.get("default_interest") if is_struct else None
    counts = {
        _to_native_key(k): int(v)
        for k, v in raw_counts.items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }
    if not counts:
        return {"classes": (), "counts": {}, "default_interest": None}
    try:
        ordered = tuple(sorted(counts.keys()))  # type: ignore[type-var]
    except TypeError:
        ordered = tuple(sorted(counts.keys(), key=str))
    if explicit_default is not None:
        norm_def = _to_native_key(explicit_default)
        default_interest: object = norm_def if norm_def in counts else ordered[-1]
    else:
        min_cnt = min(counts.values())
        default_interest = [cls for cls in ordered if counts[cls] == min_cnt][-1]
    return {"classes": ordered, "counts": counts, "default_interest": default_interest}


def _adapt_weight_valid(raw: Mapping[str, object]) -> bool:
    """Adapt ``Session.describe_weight_column`` (or mock ``valid`` flag) to bool."""
    if "valid" in raw:
        return bool(raw["valid"])
    return (
        bool(raw.get("exists", False))
        and int(raw.get("n_nonpositive", 0)) == 0  # type: ignore[arg-type]
        and int(raw.get("n_nan", 0)) == 0  # type: ignore[arg-type]
    )


def _adapt_population_profile(raw: Mapping[str, object]) -> dict[str, object]:
    """Adapt ``Session.describe_population_column`` to ``{values, counts}``."""
    raw_counts, raw_vals = raw.get("counts"), raw.get("values", ())
    if isinstance(raw_counts, Mapping) and isinstance(raw_vals, (list, tuple)):
        return {
            "values": tuple(str(v) for v in raw_vals),
            "counts": {str(k): int(v) for k, v in raw_counts.items()},
        }
    if not raw.get("exists", True) or not isinstance(raw_vals, (list, tuple)):
        return {"values": (), "counts": {}}
    pairs = [
        (str(e[0]), int(e[1]))
        for e in raw_vals
        if isinstance(e, (list, tuple)) and len(e) >= 2
    ]
    return {"values": tuple(v for v, _ in pairs), "counts": {v: c for v, c in pairs}}


def build_dataset_meta_from_coordinator(
    coordinator: Any, tree_id: str
) -> dict[str, object]:
    """Assemble plain dataset metadata dict via SessionCoordinator (L4)."""
    columns, types = coordinator.describe_dataset(tree_id)
    page = coordinator.get_data_page(tree_id, offset=0, limit=1)
    try:
        ref = coordinator.build_project_manifest().dataset_ref
        fname = Path(ref).name if ref else "dataset.csv"
    except ValueError:
        fname = "dataset.csv"
    profiles = (
        coordinator.describe_column_profiles(tree_id)
        if hasattr(coordinator, "describe_column_profiles")
        else {}
    )
    return {
        "filename": fname,
        "n_rows": int(page.total_rows),
        "n_cols": len(columns),
        "columns": tuple(columns),
        "types": dict(types),
        "column_profiles": profiles,
    }


def wire_v2_panels(shell: Any) -> None:
    """Connect TreeCanvas, TreeMapV2, DataViewerV2, RulesPanelV2, and GainsRisksPanelV2."""
    ws = shell._workspace
    tc = ws.tree_canvas
    tm = shell._tree_map
    coord = shell.coordinator

    def _on_prune(node_id: int, category: str, reason: str) -> None:
        try:
            coord.intervene_prune_branch(node_id, category, reason)
            refresh_all_panels(shell)
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_inspect(node_ids: tuple[int, ...]) -> None:
        try:
            coord.get_data_page(node_ids=node_ids, offset=0, limit=200)
            ws.select_subtab(4)
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_view_rules(node_ids: tuple[int, ...]) -> None:
        try:
            rp = ws.rules_panel
            coord.get_rules(
                fmt=rp.selected_format(), node_ids=node_ids,
                unseen_policy=rp.selected_unseen_policy(),
            )
            ws.select_subtab(3)
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_data_page(offset: int, limit: int) -> None:
        try: coord.get_data_page(offset=offset, limit=limit)
        except (KeyError, ValueError, RuntimeError) as exc: shell._show_status_message(str(exc))

    def _on_rules_opts(fmt: str, unseen_policy: str) -> None:
        try: coord.get_rules(fmt=fmt, unseen_policy=unseen_policy)
        except (KeyError, ValueError, RuntimeError) as exc: shell._show_status_message(str(exc))

    def _on_gains_fmt(gains_by: str, n_buckets: int) -> None:
        try: coord.get_gains_risks(gains_by=gains_by, n_buckets=n_buckets)
        except (KeyError, ValueError, RuntimeError) as exc: shell._show_status_message(str(exc))

    tc.viewport_changed.connect(tm.update_viewport)
    tc.selection.selection_changed.connect(tm.set_selected_nodes)
    tc.orientation_changed.connect(tm.set_orientation)
    tc.collapsed_changed.connect(tm.set_collapsed_nodes)
    tc.selection_conflict.connect(shell._show_status_message)
    tc.zoom_changed.connect(shell._menus.sync_zoom_combo)
    tc.prune_branch_requested.connect(_on_prune)
    tc.inspect_cases_requested.connect(_on_inspect)
    tc.view_rules_requested.connect(_on_view_rules)
    tm.node_clicked.connect(
        lambda nid: (tc.selection.select_single(nid), tc.center_on_node(nid))
    )
    tm.pan_requested.connect(tc.center_on_scene_point)
    ws.data_viewer.page_requested.connect(_on_data_page)
    ws.rules_panel.options_changed.connect(_on_rules_opts)
    ws.rules_panel.export_requested.connect(
        lambda _fmt: shell._on_export("act_export_rules")
    )
    ws.gains_risks_panel.format_changed.connect(_on_gains_fmt)


def refresh_all_panels(shell: Any, tree_id: str | None = None) -> None:
    """Refresh TreeCanvas, TreeMapV2, Summary, GainsRisks, Rules, and DataViewer."""
    coord = shell.coordinator
    tid = coord.active_tree_id if tree_id is None else tree_id
    if tid is None:
        return
    ws = shell._workspace
    try:
        snap = coord.get_tree_snapshot(tid)
        ws.render_tree_snapshot(snap)
        shell._tree_map.set_snapshot(snap)
        if snap.nodes:
            shell._properties_hud.set_node(snap.nodes[0])
    except (KeyError, ValueError, RuntimeError):
        ws.clear_model_views()
        shell._tree_map.set_snapshot(None)

    for fn in (
        lambda: coord.get_summary(tid),
        lambda: coord.get_gains_risks(tid),
        lambda: coord.get_rules(
            tid,
            fmt=ws.rules_panel.selected_format(),
            unseen_policy=ws.rules_panel.selected_unseen_policy(),
        ),
        lambda: coord.get_data_page(tid, offset=0, limit=200),
    ):
        try:
            fn()
        except (KeyError, ValueError, RuntimeError):
            pass


def apply_wizard_spec(
    shell: Any, tree_id: str, spec: Mapping[str, object]
) -> None:
    """Run wizard pipeline, evaluate OOS or K-fold CV, and refresh all v2 surfaces."""
    coord = shell.coordinator
    try:
        snap = coord.run_wizard_pipeline(tree_id, spec)
        if str(spec.get("scheme", "holdout")).strip().lower() in ("holdout", "cv"):
            try:
                coord.evaluate_oos(tree_id)
            except (KeyError, ValueError, RuntimeError):
                pass
        shell._governance_active = True
        if hasattr(snap, "stamp"):
            shell._mode = snap.stamp.governance_mode
        shell._sync_from_coordinator()
        refresh_all_panels(shell, tree_id)
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))


def show_cv_results(shell: Any) -> None:
    """Ensure K-fold CV metrics are populated and open the OOS / OOT Stability view."""
    try:
        dto = shell.coordinator.get_gains_risks()
        if not dto.cv_folds_summary:
            shell.coordinator.evaluate_oos()
        shell._workspace.select_subtab(2)
        shell._workspace.gains_risks_panel.select_subview("oos_oot")
        shell._show_status_message(tr("cv_report_title"))
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))


def launch_model_wizard(shell: Any) -> ModelWizard | None:
    """Ensure a dataset is loaded, open ModelWizard in active theme, and wire Finish."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None or coord.build_action_context(tid).flow_state == "EMPTY":
        path, _ = QFileDialog.getOpenFileName(
            shell, tr("dlg_open_dataset_title"), "", tr("dlg_open_dataset_filter")
        )
        if not path:
            return None
        tid = coord.open_dataset(path, tree_name=shell._next_default_tree_name())

    meta = build_dataset_meta_from_coordinator(coord, tid)

    def _weight_ok(col: str) -> bool:
        try:
            info = coord.describe_variable(col, role="weight", tree_id=tid)
            return _adapt_weight_valid(info)
        except (KeyError, ValueError, RuntimeError):
            return False

    wiz = ModelWizard(
        meta,
        target_provider=lambda col: _adapt_target_profile(coord.describe_variable(col, role="target", tree_id=tid)),
        weight_validator=_weight_ok,
        population_provider=lambda col: _adapt_population_profile(coord.describe_variable(col, role="population", tree_id=tid)),
        quantile_provider=lambda col, k: coord.compute_variable_intervals(col, k, tree_id=tid),
        theme=shell.current_theme,
        parent=shell,
    )
    wiz.finished_with_spec.connect(lambda spec: apply_wizard_spec(shell, tid, spec))
    shell._active_wizard = wiz
    wiz.show()
    return wiz


def export_destination(
    shell: Any, action_id: str, path: str | Path | None = None
) -> Path | None:
    """Execute one of the 7 safe File > Export destinations (DEC-28 / REM-10)."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    if action_id not in _EXPORT_DIALOG_SPECS:
        raise ValueError(f"Unknown export action_id: {action_id!r}")

    if path is None:
        title_key, default_name, filt = _EXPORT_DIALOG_SPECS[action_id]
        chosen, _ = QFileDialog.getSaveFileName(shell, tr(title_key), default_name, filt)
        if not chosen:
            return None
        target = Path(chosen)
    else:
        target = Path(path)

    ws = shell._workspace
    try:
        if action_id == "act_export_model":
            manifest = coord.build_project_manifest()
            payload = json.dumps(
                {
                    "schema_version": manifest.schema_version,
                    "dataset_ref": Path(manifest.dataset_ref).name,
                    "utc_timestamp": manifest.utc_timestamp,
                    "trees": {k: dict(v) for k, v in manifest.trees},
                },
                indent=2,
                allow_nan=False,
            )
            out = export_model_artifact(payload, target)
        elif action_id == "act_export_tree_html":
            out = export_tree_html5(coord.get_tree_snapshot(tid), target)
        elif action_id == "act_export_gains":
            out = export_gains_table(coord.get_gains_risks(tid), target)
        elif action_id == "act_export_chart":
            snap = coord.get_tree_snapshot(tid)
            out = export_gains_chart(ws.gains_risks_panel.gains_charts, snap.stamp, target)
        elif action_id == "act_export_risk":
            out = export_risk_table(coord.get_gains_risks(tid), target)
        elif action_id == "act_export_rules":
            ext = target.suffix.lower()
            fmt = "python" if ext == ".py" else ("markdown" if ext == ".md" else "sql")
            dto = coord.get_rules(
                tid, fmt=fmt, unseen_policy=ws.rules_panel.selected_unseen_policy()
            )
            out = export_rules_file(
                dto, target, include_audit_block=ws.rules_panel.include_audit_block()
            )
        else:
            out = export_summary_file(coord.get_summary(tid), target)

        shell._show_status_message(tr("v2p_export_saved").format(name=out.name))
        return out
    except (KeyError, ValueError, RuntimeError, OSError) as exc:
        shell._show_status_message(tr("v2p_export_failed").format(error=exc))
        return None


def open_select_terminal_rule_dialog(shell: Any) -> tuple[int, ...]:
    """Open TerminalRuleSelectionDialog and apply matched leaves to TreeCanvas."""
    tc = shell._workspace.tree_canvas
    snap = tc._snapshot
    if snap is None or not snap.nodes: return ()
    dlg = TerminalRuleSelectionDialog(
        snap.nodes, governance_mode=snap.stamp.governance_mode,
        theme=shell.current_theme, parent=shell,
    )
    if dlg.exec() != QDialog.DialogCode.Accepted: return ()
    matched = dlg.matching_node_ids()
    tc.selection.clear_selection()
    for idx, nid in enumerate(matched):
        tc.selection.select_single(nid) if idx == 0 else tc.selection.toggle_node(nid)
    if matched: tc.center_on_node(matched[0])
    shell._workspace.select_subtab(0)
    return matched


def open_advanced_options_dialog(shell: Any) -> bool:
    """Open AdvancedOptionsDialog for the active tree and retrain on confirm (REM-06)."""
    coord = shell.coordinator
    if (tid := coord.active_tree_id) is None: return False
    cfg = coord.get_tree_config(tid)
    dlg = AdvancedOptionsDialog(
        str(cfg.get("engine", "CHAID")).strip().upper(),
        max_depth=int(cfg.get("max_depth", 4)),
        min_child_size=int(cfg.get("min_child_size", 50)),
        min_child_weight=cfg.get("min_child_weight"),  # type: ignore[arg-type]
        has_weight_col=bool(cfg.get("weight_col")),
        engine_params=cfg.get("engine_params") if isinstance(cfg.get("engine_params"), Mapping) else None,
        theme=shell.current_theme, parent=shell,
    )
    if dlg.exec() != QDialog.DialogCode.Accepted: return False
    if coord.build_action_context(tid).flow_state in {"TRAINED", "OOT_READY"}:
        if not shell._confirm_destructive(tr("menu_tree_advanced_options"), tr("dlg_edit_trained_body")):
            return False
    updated = {**cfg, **dlg.all_params()}
    if updated.get("target") and updated.get("predictors"):
        apply_wizard_spec(shell, tid, updated)
    return True


def open_define_variable_dialog(shell: Any, column: str | None = None) -> bool:
    """Open DefineVariableDialog for a column and retrain if level changes (REM-06)."""
    coord = shell.coordinator
    if (tid := coord.active_tree_id) is None: return False
    meta = build_dataset_meta_from_coordinator(coord, tid)
    cols = [str(c) for c in meta.get("columns", ())]  # type: ignore[union-attr]
    if not cols: return False
    cfg = coord.get_tree_config(tid)
    candidates = [c for c in cols if c != str(cfg.get("target", ""))] or cols
    chosen = column if (column and column in cols) else candidates[0]
    if column is None and len(candidates) > 1:
        picked, ok = QInputDialog.getItem(
            shell, tr("defvar_pick_title"), tr("defvar_pick_label"), candidates, 0, False
        )
        if not ok or not picked: return False
        chosen = picked
    raw_prof = meta.get("column_profiles", {}).get(chosen, {}) if isinstance(meta.get("column_profiles"), Mapping) else {}
    types_map = meta.get("types")
    inferred = str(types_map.get(chosen, "CONTINUOUS")) if isinstance(types_map, Mapping) else "CONTINUOUS"
    spec_map = dict(cfg.get("spec")) if isinstance(cfg.get("spec"), Mapping) else {}
    current_lvl = str(spec_map.get(chosen, inferred)).upper()
    prof_m = raw_prof if isinstance(raw_prof, Mapping) else {}
    profile = {
        "name": chosen, "inferred_type": inferred.upper(), "current_level": current_lvl,
        "n_unique": prof_m.get("n_unique"), "n_missing": prof_m.get("n_missing"),
        "n_total": meta.get("n_rows"), "is_integer": bool(prof_m.get("is_integer", False)),
        "min_val": prof_m.get("min_val"), "max_val": prof_m.get("max_val"),
    }
    dlg = DefineVariableDialog(profile, theme=shell.current_theme, parent=shell)
    if dlg.exec() != QDialog.DialogCode.Accepted: return False
    if (new_lvl := dlg.selected_level()) == current_lvl: return True
    if coord.build_action_context(tid).flow_state in {"TRAINED", "OOT_READY"}:
        if not shell._confirm_destructive(tr("menu_tree_define_variable"), tr("dlg_edit_trained_body")):
            return False
    if cfg.get("target"):
        updated = dict(cfg)
        preds = [str(p) for p in updated.get("predictors", ())]  # type: ignore[union-attr]
        if new_lvl == "IGNORE":
            preds = [p for p in preds if p != chosen]; spec_map.pop(chosen, None)
        else:
            if chosen not in preds: preds.append(chosen)
            spec_map[chosen] = new_lvl.lower()
        updated["predictors"], updated["spec"] = preds, spec_map
        if preds: apply_wizard_spec(shell, tid, updated)
    return True
