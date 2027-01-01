"""E2E wiring helpers for WorkbenchShell: ModelWizard, panel sync, and 7 exports (Layer L3).

Architectural contract (docs/8.0.d §6, DEC-28, DEC-35, MAY-04):
- Pure Layer L3 helper: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero hardcoded light icons.
- Orchestrates ModelWizard launch, SessionCoordinator pipeline execution,
  full 5-panel synchronization, and the 7 File > Export destinations.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from treegov.gui import __version__ as _APP_VERSION
from treegov.gui._shell_mrm_wiring import (
    close_all_auxiliary_windows, open_batch_scoring_dialog,
    open_champion_challenger_dialog, open_ecl_dialog, open_load_oot_dialog,
    open_manual_override_dialog, open_prune_dialog, open_univariate_dialog,
    open_univariate_export_dialog,
)
from treegov.gui.advanced_options_dialog import AdvancedOptionsDialog
from treegov.gui.define_variable_dialog import DefineVariableDialog
from treegov.gui.export_utils import (
    export_gains_chart, export_gains_table, export_model_artifact, export_risk_table,
    export_rules_file, export_summary_file, export_tree_html5,
)
from treegov.gui.i18n import tr
from treegov.gui.help_dialogs import (
    localize_button_box, open_academic_references_dialog,
    open_governance_guide_dialog, open_keyboard_shortcuts_dialog,
    open_node_colors_guide_dialog,
)
from treegov.gui.icons import load_brand_icon, load_brand_lockup_pixmap
from treegov.gui.model_wizard import ModelWizard
from treegov.gui.terminal_rule_dialog import TerminalRuleSelectionDialog
from treegov.gui.theme import available_themes
from treegov.gui.user_manual_dialog import UserManualDialog

__all__ = [
    "AboutTreeGovDialog", "apply_wizard_spec",
    "open_academic_references_dialog", "open_governance_guide_dialog",
    "open_keyboard_shortcuts_dialog", "open_node_colors_guide_dialog",
    "build_dataset_meta_from_coordinator", "close_all_auxiliary_windows",
    "close_all_trees", "close_project", "close_univariate_trees",
    "export_destination", "launch_model_wizard", "open_about_dialog",
    "open_advanced_options_dialog", "open_batch_scoring_dialog",
    "open_champion_challenger_dialog",
    "open_define_variable_dialog", "open_ecl_dialog", "open_load_oot_dialog",
    "open_manual_override_dialog", "open_prune_dialog",
    "open_rename_project_dialog",
    "open_select_terminal_rule_dialog", "open_univariate_dialog",
    "open_univariate_export_dialog", "open_user_manual_dialog",
    "refresh_all_panels", "show_cv_results",
    "show_tree_tab_context_menu", "wire_v2_panels",
]

_EXPORT_DIALOG_SPECS: dict[str, tuple[str, str, str]] = {
    "act_export_model": ("menu_export_model", "model.json", "JSON (*.json);;XML (*.xml)"),
    "act_export_tree_html": ("menu_export_tree_html", "tree.html", "HTML5 (*.html)"),
    "act_export_gains": ("menu_export_gains", "gains.csv", "CSV (*.csv);;TSV (*.tsv);;HTML (*.html)"),
    "act_export_chart": ("menu_export_chart", "gains_chart.png", "PNG (*.png);;SVG (*.svg)"),
    "act_export_risk": ("menu_export_risk", "risk_table.csv", "CSV (*.csv);;TSV (*.tsv);;HTML (*.html)"),
    "act_export_rules": ("menu_export_rules", "rules.sql", "SQL (*.sql);;Python (*.py);;Decision (*.txt);;Markdown (*.md)"),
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
    profiles: dict[str, dict[str, object]] = {}
    if hasattr(coordinator, "describe_all_variables"):
        try:
            for dto in coordinator.describe_all_variables(tree_id, promote_target=False):
                profiles[dto.name] = {
                    "name": dto.name,
                    "role": dto.role,
                    "inferred_type": dto.inferred_type,
                    "current_level": dto.current_level,
                    "n_total": dto.n_total,
                    "n_valid": dto.n_valid,
                    "n_missing": dto.n_missing,
                    "n_unique": dto.n_unique,
                    "is_integer": dto.is_integer,
                    "min_val": dto.min_val,
                    "max_val": dto.max_val,
                    "valid_values": dto.valid_values,
                    "values_truncated": dto.values_truncated,
                }
        except (KeyError, ValueError, RuntimeError):
            profiles = {}
    if not profiles and hasattr(coordinator, "describe_column_profiles"):
        profiles = coordinator.describe_column_profiles(tree_id)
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
        from treegov.gui._shell_interactive_wiring import push_structural_edit

        push_structural_edit(
            shell,
            "remove_branch",
            node_id,
            category=category,
            reason=reason,
            label=tr("ctx_prune_branch"),
        )

    def _on_inspect(node_ids: tuple[int, ...]) -> None:
        try:
            coord.get_data_page(node_ids=node_ids, offset=0, limit=200)
            ws.select_subtab(4)
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_view_rules(node_ids: tuple[int, ...]) -> None:
        try:
            opts = ws.rules_panel.current_options()
            coord.get_rules(
                fmt=str(opts["fmt"]),
                node_ids=node_ids,
                unseen_policy=str(opts["unseen_policy"]),
                include_surrogates=bool(opts["include_surrogates"]),
                table_name=str(opts["table_name"]),
                use_labels=bool(opts["use_labels"]),
            )
            ws.select_subtab(3)
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_data_page(offset: int, limit: int) -> None:
        try:
            nids = ws.data_viewer.current_node_ids()
            sample = ws.data_viewer.current_sample()
            coord.get_data_page(
                node_ids=nids if nids else None,
                sample=sample,  # type: ignore[arg-type]
                offset=offset,
                limit=limit,
            )
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_rules_opts(opts: Mapping[str, object]) -> None:
        try:
            coord.get_rules(
                fmt=str(opts.get("fmt", "sql")),
                unseen_policy=str(opts.get("unseen_policy", "exclude")),
                include_surrogates=bool(opts.get("include_surrogates", False)),
                table_name=str(opts.get("table_name", "scoring_table")),
                use_labels=bool(opts.get("use_labels", True)),
            )
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_gains_fmt(opts: Mapping[str, object]) -> None:
        try:
            coord.get_gains_risks(
                gains_by=str(opts.get("gains_by", "leaf")),
                n_buckets=int(opts.get("n_buckets", 10)),  # type: ignore[arg-type]
                hold_training_order=bool(opts.get("hold_training_order", False)),
            )
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    tc.viewport_changed.connect(tm.update_viewport)
    tc.selection.selection_changed.connect(tm.set_selected_nodes)
    tc.selection.selection_changed.connect(
        lambda ids: ws.gains_risks_panel.highlight_node(ids[0] if len(ids) == 1 else None)
    )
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
    ws.rules_panel.rules_options_changed.connect(_on_rules_opts)
    ws.rules_panel.export_requested.connect(
        lambda _fmt: shell._on_export("act_export_rules")
    )
    ws.gains_risks_panel.format_options_changed.connect(_on_gains_fmt)

    def _on_gains_node_selected(nid: int) -> None:
        if tc.selection.selected_ids() == (nid,):
            return
        if tc.selection.select_single(nid):
            tc.center_on_node(nid)

    ws.gains_risks_panel.node_selected.connect(_on_gains_node_selected)

    def _on_project_loaded(active_tid: str) -> None:
        has_trained = any(
            s.flow_state in {"TRAINED", "OOT_READY"}
            for s in coord.list_tree_summaries()
        )
        shell._governance_active = has_trained
        shell._sync_from_coordinator()
        if active_tid:
            refresh_all_panels(shell, active_tid)

    if hasattr(coord, "project_loaded"):
        coord.project_loaded.connect(_on_project_loaded)

    shell._project_explorer.project_rename_requested.connect(
        lambda: open_rename_project_dialog(shell)
    )
    shell._project_explorer.project_save_as_requested.connect(
        shell._on_save_project_as
    )

    from treegov.gui._shell_interactive_wiring import install_interactive_editing

    install_interactive_editing(shell)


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

    gains_opts = ws.gains_risks_panel.gains_format_options()
    rules_opts = ws.rules_panel.current_options()
    for fn in (
        lambda: coord.get_summary(tid),
        lambda: coord.get_gains_risks(
            tid,
            gains_by=str(gains_opts["gains_by"]),
            n_buckets=int(gains_opts["n_buckets"]),  # type: ignore[arg-type]
            hold_training_order=bool(gains_opts["hold_training_order"]),
        ),
        lambda: coord.get_rules(
            tid,
            fmt=str(rules_opts["fmt"]),
            unseen_policy=str(rules_opts["unseen_policy"]),
            include_surrogates=bool(rules_opts["include_surrogates"]),
            table_name=str(rules_opts["table_name"]),
            use_labels=bool(rules_opts["use_labels"]),
        ),
        lambda: coord.get_data_page(tid, offset=0, limit=200),
    ):
        try:
            fn()
        except (KeyError, ValueError, RuntimeError):
            pass


def apply_wizard_spec(
    shell: Any,
    tree_id: str,
    spec: Mapping[str, object],
    *,
    interactive: bool = False,
) -> bool:
    """Run wizard pipeline, evaluate OOS or K-fold CV (skipped when scheme='none'), and refresh."""
    coord = shell.coordinator
    try:
        scheme = str(spec.get("scheme", "holdout")).strip().lower()
        snap = coord.run_wizard_pipeline(tree_id, spec)
        if hasattr(shell, "_stack_for_tree"):
            shell._stack_for_tree(tree_id).clear()
        if scheme in ("holdout", "cv"):
            try:
                coord.evaluate_oos(tree_id)
            except (KeyError, ValueError, RuntimeError) as exc:
                logger.warning(
                    "[shell_wiring] evaluate_oos failed after wizard train (tree_id=%s): %s",
                    tree_id,
                    exc,
                    exc_info=True,
                )
                shell._show_status_message(f"OOS evaluation warning: {exc}")
        elif scheme == "none" and coord.active_sample == "Testing":
            coord.set_active_sample("Training")
        shell._governance_active = True
        if hasattr(snap, "stamp"):
            shell._mode = snap.stamp.governance_mode
        shell._sync_from_coordinator()
        refresh_all_panels(shell, tree_id)
        return True
    except (KeyError, ValueError, RuntimeError, TypeError) as exc:
        shell._show_status_message(str(exc))
        if interactive:
            QMessageBox.warning(
                shell,
                tr("wizard_train_error_title"),
                tr("wizard_train_error_body").format(error=str(exc)),
            )
        return False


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


def launch_model_wizard(shell: Any, *, new_tree: bool = False) -> ModelWizard | None:
    """Ensure a dataset is loaded, open ModelWizard in active theme, and wire Finish.

    When ``new_tree=True`` (``New Tree...`` / ``Ctrl+N``, DEC-72), the wizard
    opens directly without eagerly creating an empty ghost tab; canceling leaves
    zero extra tabs, while Finish trains into an active untrained placeholder or
    creates a fresh tree tab atomically upon Finish.
    """
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None or coord.build_action_context(tid).flow_state == "EMPTY":
        path, _ = QFileDialog.getOpenFileName(
            shell, tr("dlg_open_dataset_title"), "", tr("dlg_open_dataset_filter")
        )
        if not path:
            return None
        try:
            tid = coord.open_dataset(path, tree_name=shell._next_default_tree_name())
        except (ValueError, OSError) as exc:
            shell._show_status_message(str(exc))
            return None

    meta = build_dataset_meta_from_coordinator(coord, tid)

    def _weight_ok(col: str) -> bool:
        try:
            info = coord.describe_variable(col, role="weight", tree_id=tid)
            return _adapt_weight_valid(info)
        except (KeyError, ValueError, RuntimeError):
            return False

    engine_descs = (
        coord.list_engine_descriptors()
        if hasattr(coord, "list_engine_descriptors")
        else None
    )
    wiz = ModelWizard(
        meta,
        target_provider=lambda col: _adapt_target_profile(coord.describe_variable(col, role="target", tree_id=tid)),
        weight_validator=_weight_ok,
        population_provider=lambda col: _adapt_population_profile(coord.describe_variable(col, role="population", tree_id=tid)),
        quantile_provider=lambda col, k: coord.compute_variable_intervals(col, k, tree_id=tid),
        engine_descriptors=engine_descs,
        theme=shell.current_theme,
        parent=shell,
    )

    def _on_finished(spec: dict[str, object]) -> None:
        target_tid = tid
        if new_tree:
            cur_tid = coord.active_tree_id
            if (
                cur_tid is not None
                and coord.build_action_context(cur_tid).flow_state == "LOADED"
            ):
                target_tid = cur_tid
            else:
                target_tid = coord.create_tree_session(shell._next_default_tree_name())
                coord.select_active_tree(target_tid)
        apply_wizard_spec(shell, target_tid, spec, interactive=True)

    wiz.finished_with_spec.connect(_on_finished)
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
            if target.suffix.lower() == ".xml":
                payload = coord.export_model_xml(tid)
            else:
                payload = coord.export_model_json(tid)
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
            sel_fmt = ws.rules_panel.selected_format()
            if ext == ".py":
                fmt = "python"
            elif ext == ".md":
                fmt = "markdown"
            elif ext == ".txt":
                fmt = "decision"
            else:
                fmt = sel_fmt if sel_fmt in ("sql", "sql_select", "sql_assign") else "sql"
            use_surr = (
                ws.rules_panel.include_surrogates()
                if fmt in ("sql", "sql_select", "sql_assign", "python")
                else False
            )
            dto = coord.get_rules(
                tid,
                fmt=fmt,
                unseen_policy=ws.rules_panel.selected_unseen_policy(),
                include_surrogates=use_surr,
                table_name=ws.rules_panel.table_name(),
                use_labels=ws.rules_panel.use_labels(),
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
    tc.selection.set_selection(matched)
    if matched: tc.center_on_node(matched[0])
    shell._workspace.select_subtab(0)
    return matched


def open_advanced_options_dialog(shell: Any) -> bool:
    """Open AdvancedOptionsDialog for the active tree and retrain on confirm (REM-06)."""
    coord = shell.coordinator
    if (tid := coord.active_tree_id) is None: return False
    cfg = coord.get_tree_config(tid)
    eng_id = str(cfg.get("engine", "CHAID")).strip().upper()
    eng_arg: object = eng_id
    if hasattr(coord, "get_engine_descriptor"):
        try:
            eng_arg = coord.get_engine_descriptor(eng_id)
        except (KeyError, ValueError):
            eng_arg = eng_id

    cls_labels_arg: tuple[str, ...] | None = None
    raw_lbls = cfg.get("class_labels")
    target_cls = cfg.get("target_class")
    if isinstance(raw_lbls, Mapping) and raw_lbls:
        if target_cls in raw_lbls:
            rest_k = [k for k in raw_lbls if k != target_cls]
            try:
                rest_sorted = sorted(rest_k)  # type: ignore[type-var]
            except TypeError:
                rest_sorted = sorted(rest_k, key=str)
            cls_labels_arg = (str(raw_lbls[target_cls]),) + tuple(
                str(raw_lbls[k]) for k in rest_sorted
            )
        else:
            cls_labels_arg = tuple(str(v) for v in raw_lbls.values())

    raw_mp = cfg.get("min_parent_size")
    dlg = AdvancedOptionsDialog(
        eng_arg,  # type: ignore[arg-type]
        max_depth=int(cfg.get("max_depth", 4)),  # type: ignore[arg-type]
        min_parent_size=None if raw_mp is None else int(raw_mp),  # type: ignore[arg-type]
        min_child_size=int(cfg.get("min_child_size", 50)),  # type: ignore[arg-type]
        min_child_weight=cfg.get("min_child_weight"),  # type: ignore[arg-type]
        has_weight_col=bool(cfg.get("weight_col")),
        engine_params=cfg.get("engine_params") if isinstance(cfg.get("engine_params"), Mapping) else None,
        class_labels=cls_labels_arg,
        cost_matrix=cfg.get("cost_matrix"),  # type: ignore[arg-type]
        priors_mode=str(cfg.get("priors_mode", "training") or "training"),
        priors_vector=cfg.get("priors_vector"),  # type: ignore[arg-type]
        adjust_priors_by_costs=bool(cfg.get("adjust_priors_by_costs", False)),
        auto_prune=bool(cfg.get("auto_prune", False)),
        se_multiplier=float(cfg.get("se_multiplier", 1.0)),  # type: ignore[arg-type]
        validation_scheme=str(cfg.get("scheme", "holdout") or "holdout"),
        theme=shell.current_theme, parent=shell,
    )
    if dlg.exec() != QDialog.DialogCode.Accepted: return False
    if coord.build_action_context(tid).flow_state in {"TRAINED", "OOT_READY"}:
        if not shell._confirm_destructive(tr("menu_tree_advanced_options"), tr("dlg_edit_trained_body")):
            return False
    updated = {**cfg, **dlg.all_params()}
    if updated.get("target") and updated.get("predictors"):
        return apply_wizard_spec(shell, tid, updated)
    return True


def open_define_variable_dialog(shell: Any, column: str | None = None) -> bool:
    """Open multi-variable DefineVariableDialog and retrain on confirm (DEC-52, REM-06)."""
    coord = shell.coordinator
    if (tid := coord.active_tree_id) is None:
        return False
    try:
        profiles = coord.describe_all_variables(tid, promote_target=True)
    except (KeyError, ValueError, RuntimeError):
        return False
    if not profiles:
        return False

    cfg = coord.get_tree_config(tid)
    engine = str(cfg.get("engine", "")).strip().upper()
    dlg = DefineVariableDialog(
        profiles,
        selected_column=column,
        promote_target_first=True,
        engine=engine,
        quantile_provider=lambda col, k: coord.compute_variable_intervals(
            col, k, tree_id=tid
        ),
        theme=shell.current_theme,
        parent=shell,
    )
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    if not dlg.has_changes():
        return True
    if coord.build_action_context(tid).flow_state in {"TRAINED", "OOT_READY"}:
        if not shell._confirm_destructive(
            tr("menu_tree_define_variable"), tr("dlg_edit_trained_body")
        ):
            return False

    if cfg.get("target"):
        updated = dict(cfg)
        target_col = str(updated["target"])
        weight_col = updated.get("weight_col")
        pop_col = updated.get("population_col")
        reserved = {c for c in (target_col, weight_col, pop_col) if c}

        spec_map = (
            {str(k): str(v).upper() for k, v in updated["spec"].items()}
            if isinstance(updated.get("spec"), Mapping)
            else {}
        )
        preds = [str(p) for p in updated.get("predictors", ())]  # type: ignore[union-attr]
        for col_name, new_lvl in dlg.edited_levels().items():
            if col_name in reserved:
                continue
            if new_lvl == "IGNORE":
                preds = [p for p in preds if p != col_name]
                spec_map.pop(col_name, None)
            else:
                if col_name not in preds:
                    preds.append(col_name)
                spec_map[col_name] = new_lvl

        raw_ints = updated.get("intervals")
        intervals_map: dict[str, list[float]] = (
            {str(k): list(v) for k, v in raw_ints.items() if v}
            if isinstance(raw_ints, Mapping)
            else {}
        )
        for col_name, cuts in dlg.edited_intervals().items():
            if col_name in reserved or col_name not in spec_map or spec_map[col_name] != "CONTINUOUS":
                intervals_map.pop(col_name, None)
            elif cuts:
                intervals_map[col_name] = list(cuts)
            else:
                intervals_map.pop(col_name, None)

        updated["predictors"] = preds
        updated["spec"] = spec_map
        updated["intervals"] = intervals_map or None
        if preds:
            apply_wizard_spec(shell, tid, updated)
    return True


def close_project(shell: Any, *, force: bool = False) -> bool:
    """Close current project, auxiliary windows, coordinator state, and reset HUD (DEC-79)."""
    coord = shell.coordinator
    summaries = coord.list_tree_summaries()
    is_dirty = any(s.is_dirty for s in summaries) or any(
        s.flow_state in {"TRAINED", "OOT_READY"} for s in summaries
    )
    if not force and is_dirty and hasattr(shell, "_confirm_destructive"):
        if not shell._confirm_destructive(
            tr("menu_file_close_project"), tr("dlg_close_project_body")
        ):
            return False
    close_all_auxiliary_windows(shell)
    coord.close_project()
    shell._governance_active = False
    shell._undo_stack.clear()
    shell._properties_hud.clear()
    shell._sync_from_coordinator()
    return True


def close_univariate_trees(shell: Any, *, force: bool = False) -> int:
    """Close only UNIVARIATE [U] trees while preserving multivariate trees (DEC-79)."""
    coord = shell.coordinator
    uni_ids = [
        s.tree_id
        for s in coord.list_tree_summaries()
        if coord.is_univariate_tree(s.tree_id)
    ]
    if not uni_ids:
        shell._show_status_message(tr("msg_no_univariate_trees"))
        return 0
    if not force and hasattr(shell, "_confirm_destructive"):
        if not shell._confirm_destructive(
            tr("menu_window_close_univariate"),
            tr("dlg_close_univariate_body").format(n=len(uni_ids)),
        ):
            return 0
    for tid in uni_ids:
        coord.delete_tree(tid)
    if not coord.list_tree_summaries():
        shell._governance_active = False
        shell._properties_hud.clear()
    shell._sync_from_coordinator()
    if coord.active_tree_id is not None:
        refresh_all_panels(shell, coord.active_tree_id)
    return len(uni_ids)


def close_all_trees(shell: Any, *, force: bool = False) -> int:
    """Close all open trees while keeping the loaded dataset reference available (DEC-79)."""
    coord = shell.coordinator
    summaries = coord.list_tree_summaries()
    if not summaries:
        return 0
    if not force and hasattr(shell, "_confirm_destructive"):
        if not shell._confirm_destructive(
            tr("menu_window_close_all"),
            tr("dlg_close_all_trees_body").format(n=len(summaries)),
        ):
            return 0
    for dto in list(summaries):
        coord.delete_tree(dto.tree_id)
    shell._governance_active = False
    shell._undo_stack.clear()
    shell._properties_hud.clear()
    shell._sync_from_coordinator()
    return len(summaries)


def show_tree_tab_context_menu(shell: Any, global_pos: Any) -> QMenu:
    """Build and display right-click context menu on _tree_tabs.tabBar() (DEC-79/81)."""
    reg = shell.action_registry
    coord = shell.coordinator
    has_uni = any(
        coord.is_univariate_tree(s.tree_id) for s in coord.list_tree_summaries()
    )
    busy = bool(getattr(shell, "_last_ctx", None) and shell._last_ctx.busy)
    reg["act_close_univariate_trees"].setEnabled(has_uni and not busy)
    menu = QMenu(shell)
    menu.setObjectName("treeTabContextMenu")
    for aid in (
        "act_window_close_tab",
        "act_window_close_others",
        None,
        "act_close_univariate_trees",
        "act_close_all_trees",
    ):
        menu.addSeparator() if aid is None else menu.addAction(reg[aid])
    menu.exec(global_pos)
    return menu


class AboutTreeGovDialog(QDialog):
    """Official branded executive Help > About TreeGov modal dialog (DEC-65)."""

    _AUTHOR_NAME = "Marco Rengel"
    _CONTACT_EMAIL = "marcrengel@gmail.com"
    _REPO_URL = "https://github.com/Marco-Rengel/treegov"
    _REPO_DISPLAY = "github.com/Marco-Rengel/treegov"

    def __init__(
        self,
        *,
        theme: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        resolved_theme = (
            theme if theme in available_themes() else available_themes()[0]
        )
        self._theme = resolved_theme
        self.setObjectName("aboutTreeGovDialog")
        self.setModal(True)
        self.setFixedWidth(480)
        self.setWindowTitle(tr("about_title"))
        self.setWindowIcon(load_brand_icon(theme=self._theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 16)
        root.setSpacing(12)

        # Theme-aware NumFOCUS flat vector lockup (DEC-79: 100% transparent in Light & Dark).
        banner_frame = QFrame(self)
        banner_frame.setObjectName("aboutBannerFrame")
        banner_lay = QHBoxLayout(banner_frame)
        banner_lay.setContentsMargins(18, 14, 18, 14)
        banner_lay.setSpacing(0)
        banner_lay.addStretch(1)
        self._lbl_logo = QLabel(banner_frame)
        self._lbl_logo.setObjectName("aboutLogoLabel")
        self._lbl_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_logo.setPixmap(
            load_brand_lockup_pixmap(self._theme, width=320)
        )
        banner_lay.addWidget(self._lbl_logo)
        banner_lay.addStretch(1)
        root.addWidget(banner_frame)

        # Version pill + concise executive tagline.
        version_row = QHBoxLayout()
        version_row.setContentsMargins(0, 0, 0, 0)
        self._lbl_version = QLabel(
            tr("about_version_license").format(version=_APP_VERSION), self
        )
        self._lbl_version.setObjectName("aboutVersionLabel")
        self._lbl_version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_row.addStretch(1)
        version_row.addWidget(self._lbl_version)
        version_row.addStretch(1)
        root.addLayout(version_row)

        self._lbl_desc = QLabel(tr("about_description"), self)
        self._lbl_desc.setObjectName("aboutDescription")
        self._lbl_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_desc.setWordWrap(True)
        root.addWidget(self._lbl_desc)

        # 2-column institutional metadata card.
        meta_card = QFrame(self)
        meta_card.setObjectName("aboutMetaCard")
        grid = QGridLayout(meta_card)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)

        meta_rows: tuple[tuple[str, str, str, bool, bool], ...] = (
            ("Author", tr("about_meta_author"), self._AUTHOR_NAME, False, False),
            (
                "Contact",
                tr("about_meta_contact"),
                f'<a href="mailto:{self._CONTACT_EMAIL}">{self._CONTACT_EMAIL}</a>',
                True,
                False,
            ),
            (
                "Repository",
                tr("about_meta_repository"),
                f'<a href="{self._REPO_URL}">{self._REPO_DISPLAY}</a>',
                True,
                False,
            ),
            ("Mrm", tr("about_meta_mrm"), tr("about_mrm_frameworks"), False, True),
        )
        for row_idx, (suffix, key_txt, val_txt, is_link, wrap) in enumerate(meta_rows):
            key_lbl = QLabel(key_txt, meta_card)
            key_lbl.setObjectName(f"aboutKey{suffix}")
            key_lbl.setProperty("metaRole", "key")
            key_lbl.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
            )

            val_lbl = QLabel(val_txt, meta_card)
            val_lbl.setObjectName(f"aboutVal{suffix}")
            val_lbl.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
            )
            if is_link:
                val_lbl.setTextFormat(Qt.TextFormat.RichText)
                val_lbl.setOpenExternalLinks(True)
                val_lbl.setTextInteractionFlags(
                    Qt.TextInteractionFlag.TextBrowserInteraction
                )
            if wrap:
                val_lbl.setWordWrap(True)

            grid.addWidget(key_lbl, row_idx, 0)
            grid.addWidget(val_lbl, row_idx, 1)

        root.addWidget(meta_card)

        # Footer row: subtle copyright left + crisp Close button right.
        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(0, 4, 0, 0)
        self._lbl_copyright = QLabel(tr("about_copyright"), self)
        self._lbl_copyright.setObjectName("aboutCopyrightLabel")
        self._lbl_copyright.setProperty("role", "secondary")
        self._lbl_copyright.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self._btn_close = QPushButton(tr("mrm2_btn_close"), self)
        self._btn_close.setObjectName("btnAboutClose")
        self._btn_close.setDefault(True)
        self._btn_close.setAutoDefault(True)
        self._btn_close.clicked.connect(self.accept)
        footer_row.addWidget(self._lbl_copyright, 1)
        footer_row.addWidget(self._btn_close)
        root.addLayout(footer_row)
        self._btn_close.setFocus()


def open_rename_project_dialog(
    shell: Any, *, modal: bool = True
) -> QDialog | str | None:
    """Open localized modal dialog to rename the active project display name (DEC-81 Pass 3)."""
    coord = shell.coordinator
    current_name = coord.project_display_name or shell._logical_dataset_name() or ""
    dlg = QDialog(shell)
    dlg.setObjectName("renameProjectDialog")
    dlg.setModal(True)
    dlg.setMinimumWidth(380)
    dlg.setWindowTitle(tr("dlg_rename_project_title"))
    dlg.setWindowIcon(load_brand_icon(theme=shell.current_theme))

    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(16, 14, 16, 12)
    lay.setSpacing(8)

    lbl = QLabel(tr("dlg_rename_project_label"), dlg)
    edt = QLineEdit(current_name, dlg)
    edt.setObjectName("edtProjectName")
    edt.setMaxLength(140)
    edt.selectAll()
    lbl_err = QLabel(dlg)
    lbl_err.setObjectName("lblRenameProjectError")
    lbl_err.setProperty("severity", "crit")
    lbl_err.setWordWrap(True)
    lbl_err.setVisible(False)

    btns = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
        dlg,
    )
    localize_button_box(btns)
    ok_btn = btns.button(QDialogButtonBox.StandardButton.Ok)
    if ok_btn is not None:
        ok_btn.setProperty("primary", True)
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)

    def _validate() -> bool:
        val = edt.text().strip()
        if not val:
            lbl_err.setText(tr("dlg_rename_project_err_empty"))
            lbl_err.setVisible(True)
            if ok_btn is not None:
                ok_btn.setEnabled(False)
            return False
        if len(val) > 120:
            lbl_err.setText(tr("dlg_rename_project_err_max_len").format(max_len=120))
            lbl_err.setVisible(True)
            if ok_btn is not None:
                ok_btn.setEnabled(False)
            return False
        lbl_err.setVisible(False)
        lbl_err.setText("")
        if ok_btn is not None:
            ok_btn.setEnabled(True)
        return True

    edt.textChanged.connect(lambda _t: _validate())
    _validate()
    lay.addWidget(lbl)
    lay.addWidget(edt)
    lay.addWidget(lbl_err)
    lay.addWidget(btns)

    if not modal:
        return dlg
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    new_name = edt.text().strip()
    if not new_name or len(new_name) > 120:
        return None
    coord.set_project_display_name(new_name)
    shell._sync_from_coordinator()
    return new_name


def open_about_dialog(shell: Any) -> int:
    """Display the official branded Help > About TreeGov modal dialog (DEC-65)."""
    theme = getattr(shell, "current_theme", available_themes()[0])
    dlg = AboutTreeGovDialog(theme=theme, parent=shell)
    return dlg.exec()


def open_user_manual_dialog(shell: Any, *, modal: bool = False) -> UserManualDialog:
    """Open or raise the non-modal offline bilingual User Manual viewer (DEC-87)."""
    theme = str(getattr(shell, "current_theme", available_themes()[0]))
    existing = getattr(shell, "_open_user_manual_dialog", None)
    if isinstance(existing, UserManualDialog):
        try:
            if existing.isVisible():
                if existing.current_theme != theme:
                    existing.retheme(theme)
                if existing.isMinimized():
                    existing.showNormal()
                existing.show()
                existing.raise_()
                existing.activateWindow()
                return existing
        except RuntimeError:
            pass
        setattr(shell, "_open_user_manual_dialog", None)

    dlg = UserManualDialog(theme=theme, parent=shell)
    setattr(shell, "_open_user_manual_dialog", dlg)

    def _clear_manual_ref(_result: int = 0) -> None:
        if getattr(shell, "_open_user_manual_dialog", None) is dlg:
            setattr(shell, "_open_user_manual_dialog", None)

    dlg.finished.connect(_clear_manual_ref)
    if modal:
        dlg.exec()
    else:
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
    return dlg
