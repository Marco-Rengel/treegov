"""Layer L3 MRM dialog launchers and Load OOT workflow for WorkbenchShell.

Architectural contract (docs/8.0.c §5, docs/8.0.e §4-5, DEC-31, DEC-34, DEC-35):
- Pure Layer L3 helper: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors, zero hardcoded light icons, zero production asserts.
- Wires the 7 MRM dialogs / flows over ``SessionCoordinator``:
  1. ``open_prune_dialog`` (reversible CCP pruning via ``QUndoStack``)
  2. ``open_univariate_dialog`` (Univariate Trees diagnostics)
  3. ``open_load_oot_dialog`` (OOT file selection + auto-navigation to
     Gains & Risks > OOS / OOT Stability)
  4. ``open_batch_scoring_dialog`` (Batch Scoring)
  5. ``open_champion_challenger_dialog`` (Champion-Challenger with mixed
     governance amber warning)
  6. ``open_ecl_dialog`` (BANKING-only IFRS 9 / ECL)
  7. ``open_manual_override_dialog`` (6-column Manual Override Audit Trail)
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QLocale
from PySide6.QtGui import QUndoCommand
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.batch_scoring_dialog import BatchScoringDialog
from treegov.gui.champion_challenger_dialog import ChampionChallengerDialog
from treegov.gui.ecl_dialog import ECLDialog
from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import tr
from treegov.gui.manual_override_dialog import ManualOverrideDialog
from treegov.gui.prune_dialog import PruneDialog
from treegov.gui.univariate_dialog import UnivariateDialog
from treegov.gui.univariate_export_dialog import UnivariateExportDialog
from treegov.gui.view_models import OOTReportDTO

__all__ = [
    "close_all_auxiliary_windows",
    "open_batch_scoring_dialog",
    "open_champion_challenger_dialog",
    "open_ecl_dialog",
    "open_grow_and_prune_dialog",
    "open_load_oot_dialog",
    "open_manual_override_dialog",
    "open_prune_dialog",
    "open_univariate_dialog",
    "open_univariate_export_dialog",
]


def close_all_auxiliary_windows(shell: Any) -> int:
    """Cleanly close open non-modal MRM auxiliary windows and reset shell refs (DEC-79)."""
    closed = 0
    for attr in (
        "_univariate_window",
        "_open_champion_challenger_dialog",
        "_open_manual_override_dialog",
        "_open_user_manual_dialog",
    ):
        win = getattr(shell, attr, None)
        setattr(shell, attr, None)
        if win is not None:
            try:
                win.close()
                closed += 1
            except RuntimeError:
                pass
    return closed


class _PruneTreeCommand(QUndoCommand):
    """Reversible QUndoCommand for Cost-Complexity Pruning via SessionCoordinator."""

    def __init__(
        self,
        coordinator: Any,
        tree_id: str,
        prev_alpha: float,
        new_alpha: float,
        on_applied: object,
        *,
        prev_was_pruned: bool = False,
    ) -> None:
        super().__init__(f"Prune tree alpha={new_alpha:.4f}")
        self._coord = coordinator
        self._tid = tree_id
        self._prev = float(prev_alpha)
        self._prev_was_pruned = bool(prev_was_pruned)
        self._new = float(new_alpha)
        self._on_applied = on_applied

    def redo(self) -> None:
        try:
            snap = self._coord.prune_tree(self._new, tree_id=self._tid)
        except (KeyError, ValueError, RuntimeError):
            return
        if callable(self._on_applied):
            self._on_applied(self._new, snap)

    def undo(self) -> None:
        try:
            if not self._prev_was_pruned:
                snap = self._coord.unprune_tree(tree_id=self._tid)
                if callable(self._on_applied):
                    self._on_applied(0.0, snap)
                return
            snap = self._coord.prune_tree(self._prev, tree_id=self._tid)
        except (KeyError, ValueError, RuntimeError):
            return
        if callable(self._on_applied):
            self._on_applied(self._prev, snap)


class _UnpruneTreeCommand(QUndoCommand):
    """Reversible QUndoCommand restoring the exact unpruned tree T_0."""

    def __init__(
        self,
        coordinator: Any,
        tree_id: str,
        prev_alpha: float,
        on_applied: object,
        *,
        prev_was_pruned: bool = True,
    ) -> None:
        super().__init__("Restore unpruned tree")
        self._coord = coordinator
        self._tid = tree_id
        self._prev = float(prev_alpha)
        self._prev_was_pruned = bool(prev_was_pruned)
        self._on_applied = on_applied

    def redo(self) -> None:
        try:
            snap = self._coord.unprune_tree(tree_id=self._tid)
        except (KeyError, ValueError, RuntimeError):
            return
        if callable(self._on_applied):
            self._on_applied(0.0, snap)

    def undo(self) -> None:
        try:
            if self._prev_was_pruned:
                snap = self._coord.prune_tree(self._prev, tree_id=self._tid)
                if callable(self._on_applied):
                    self._on_applied(self._prev, snap)
                return
            snap = self._coord.unprune_tree(tree_id=self._tid)
        except (KeyError, ValueError, RuntimeError):
            return
        if callable(self._on_applied):
            self._on_applied(0.0, snap)


class _AutoPruneTreeCommand(QUndoCommand):
    """Reversible QUndoCommand for Breiman m-SE auto-pruning via SessionCoordinator."""

    def __init__(
        self,
        coordinator: Any,
        tree_id: str,
        prev_alpha: float,
        se_multiplier: float,
        on_applied: object,
        *,
        prev_was_pruned: bool = False,
    ) -> None:
        super().__init__(f"Auto-prune tree ({se_multiplier:.2f}-SE)")
        self._coord = coordinator
        self._tid = tree_id
        self._prev = float(prev_alpha)
        self._prev_was_pruned = bool(prev_was_pruned)
        self._se = float(se_multiplier)
        self._on_applied = on_applied

    def redo(self) -> None:
        try:
            dto = self._coord.auto_prune(self._tid, se_multiplier=self._se)
            snap = self._coord.get_tree_snapshot(self._tid)
        except (KeyError, ValueError, RuntimeError):
            return
        if callable(self._on_applied):
            self._on_applied(dto.selected_alpha, snap)

    def undo(self) -> None:
        try:
            if not self._prev_was_pruned:
                snap = self._coord.unprune_tree(tree_id=self._tid)
                if callable(self._on_applied):
                    self._on_applied(0.0, snap)
                return
            snap = self._coord.prune_tree(self._prev, tree_id=self._tid)
        except (KeyError, ValueError, RuntimeError):
            return
        if callable(self._on_applied):
            self._on_applied(self._prev, snap)


def _refresh_shell(shell: Any, tree_id: str) -> None:
    """Synchronize shell chrome, HUD, explorer, and all analytical panels."""
    from treegov.gui._shell_wiring import refresh_all_panels

    shell._sync_from_coordinator()
    refresh_all_panels(shell, tree_id)


def open_prune_dialog(shell: Any, *, modal: bool = True) -> PruneDialog | None:
    """Open Layer L2 PruneDialog and push reversible CCP prune to QUndoStack."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    try:
        prev_was_pruned = bool(coord.is_pruned(tid))
        prev_alpha = float(coord.get_prune_alpha(tid))
        dlg = PruneDialog(
            coord,
            tree_id=tid,
            theme=shell.current_theme,
            parent=shell,
        )
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None

    def _on_applied(applied_alpha: float, snap: Any) -> None:
        _refresh_shell(shell, tid)
        n_nodes = len(snap.nodes) if hasattr(snap, "nodes") else 0
        if not coord.is_pruned(tid):
            shell._show_status_message(
                tr("msg_model_unpruned").format(n=n_nodes)
            )
            return
        clean_alpha = 0.0 if float(applied_alpha) == 0.0 else float(applied_alpha)
        shell._show_status_message(
            tr("msg_model_pruned").format(
                alpha=f"{clean_alpha:.4f}", n=n_nodes
            )
        )

    def _on_prune_requested(alpha: float) -> None:
        try:
            shell.undo_stack.push(
                _PruneTreeCommand(
                    coord,
                    tid,
                    prev_alpha,
                    alpha,
                    _on_applied,
                    prev_was_pruned=prev_was_pruned,
                )
            )
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_unprune_requested() -> None:
        try:
            shell.undo_stack.push(
                _UnpruneTreeCommand(
                    coord,
                    tid,
                    prev_alpha,
                    _on_applied,
                    prev_was_pruned=prev_was_pruned,
                )
            )
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    def _on_auto_prune_requested(se_mult: float) -> None:
        try:
            shell.undo_stack.push(
                _AutoPruneTreeCommand(
                    coord,
                    tid,
                    prev_alpha,
                    se_mult,
                    _on_applied,
                    prev_was_pruned=prev_was_pruned,
                )
            )
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    dlg.prune_alpha_requested.connect(_on_prune_requested)
    dlg.unprune_requested.connect(_on_unprune_requested)
    dlg.auto_prune_requested.connect(_on_auto_prune_requested)
    if modal:
        dlg.exec()
    return dlg


def open_grow_and_prune_dialog(
    shell: Any,
    *,
    se_multiplier: float | None = None,
    modal: bool = True,
) -> bool:
    """Apply automated Breiman m-SE pruning (Grow Tree and Prune, DEC-69/71)."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return False
    ctx = coord.build_action_context(tid)
    if not ctx.supports_pruning:
        shell._show_status_message(tr("act_grow_prune_unsupported_engine_tip"))
        return False
    if ctx.validation_scheme == "none":
        shell._show_status_message(tr("act_grow_prune_unvalidated_tip"))
        return False

    chosen_se = 1.0 if se_multiplier is None else float(se_multiplier)
    if se_multiplier is None and modal:
        dlg = QDialog(shell)
        dlg.setObjectName("growAndPruneDialog")
        dlg.setModal(True)
        dlg.setWindowTitle(tr("menu_model_grow_and_prune"))
        lay = QVBoxLayout(dlg)
        grp = QButtonGroup(dlg)
        grp.setExclusive(True)
        rb_min = QRadioButton(tr("wiz2_adv_prune_min_risk"), dlg)
        rb_min.setObjectName("rbGrowPruneMinRisk")
        rb_se = QRadioButton(tr("wiz2_adv_prune_se_rule"), dlg)
        rb_se.setObjectName("rbGrowPruneSeRule")
        grp.addButton(rb_min)
        grp.addButton(rb_se)
        rb_se.setChecked(True)

        row = QHBoxLayout()
        lbl = QLabel(tr("wiz2_adv_prune_se_mult"), dlg)
        spin = QDoubleSpinBox(dlg)
        spin.setObjectName("spinGrowPruneSe")
        spin.setLocale(QLocale.c())
        spin.setDecimals(2)
        spin.setRange(0.0, 2.5)
        spin.setSingleStep(0.25)
        spin.setValue(1.0)
        row.addWidget(lbl)
        row.addWidget(spin)
        row.addStretch(1)
        rb_min.toggled.connect(lambda checked: spin.setEnabled(not checked))

        hint = QLabel(tr("wiz2_adv_prune_se_hint"), dlg)
        hint.setProperty("role", "secondary")
        hint.setWordWrap(True)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            dlg,
        )
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        localize_button_box(btns)

        lay.addWidget(rb_min)
        lay.addWidget(rb_se)
        lay.addLayout(row)
        lay.addWidget(hint)
        lay.addWidget(btns)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return False
        chosen_se = 0.0 if rb_min.isChecked() else float(spin.value())

    prev_was_pruned = bool(coord.is_pruned(tid))
    prev_alpha = float(coord.get_prune_alpha(tid))

    def _on_done(applied_alpha: float, result_obj: Any) -> None:
        _refresh_shell(shell, tid)
        n_nodes = len(result_obj.nodes) if hasattr(result_obj, "nodes") else 0
        if not coord.is_pruned(tid):
            shell._show_status_message(
                tr("msg_model_unpruned").format(n=n_nodes)
            )
            return
        n_leaves = (
            sum(1 for nd in result_obj.nodes if nd.is_leaf)
            if hasattr(result_obj, "nodes")
            else 0
        )
        clean_alpha = 0.0 if float(applied_alpha) == 0.0 else float(applied_alpha)
        shell._show_status_message(
            tr("msg_model_auto_pruned").format(
                se=f"{chosen_se:g}",
                alpha=f"{clean_alpha:.4f}",
                leaves=n_leaves,
            )
        )

    try:
        shell.undo_stack.push(
            _AutoPruneTreeCommand(
                coord,
                tid,
                prev_alpha,
                chosen_se,
                _on_done,
                prev_was_pruned=prev_was_pruned,
            )
        )
        return True
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return False


def open_univariate_export_dialog(
    shell: Any,
    predictors: Sequence[str],
    *,
    tree_id: str | None = None,
    project_study: bool = False,
    max_depth: int | None = None,
    eval_meta: Mapping[str, object] | None = None,
    parent: QWidget | None = None,
    modal: bool = True,
) -> UnivariateExportDialog | None:
    """Open Layer L2 UnivariateExportDialog (DEC-58) over SessionCoordinator."""
    coord = shell.coordinator
    tid = coord.active_tree_id if tree_id is None else tree_id
    if not project_study and tid is None:
        return None
    try:
        dlg = UnivariateExportDialog(
            coord,
            predictors=tuple(predictors),
            tree_id=tid,
            project_study=project_study,
            max_depth=max_depth,
            eval_meta=eval_meta,
            theme=shell.current_theme,
            parent=parent if parent is not None else shell,
        )
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None

    def _on_exported(res: object) -> None:
        if isinstance(res, Mapping):
            out_name = Path(str(res.get("output_path", ""))).name
            n_rows = int(res.get("n_rows", 0))  # type: ignore[arg-type]
            shell._show_status_message(
                tr("uni_exp_status_done_fmt").format(name=out_name, n=n_rows)
            )

    dlg.export_completed.connect(_on_exported)
    if modal:
        dlg.exec()
    return dlg


def open_univariate_dialog(
    shell: Any, *, modal: bool = False
) -> UnivariateDialog | None:
    """Open standalone non-modal Univariate Screening Studio window (DEC-56..61)."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    has_study = bool(
        hasattr(coord, "has_project_univariate_study")
        and coord.has_project_univariate_study()
    )
    if tid is None and not has_study:
        return None

    existing = getattr(shell, "_univariate_window", None)
    if isinstance(existing, UnivariateDialog):
        try:
            if existing._coordinator is coord:
                existing.retheme(shell.current_theme)
                if existing.isMinimized():
                    existing.showNormal()
                existing.show()
                existing.raise_()
                existing.activateWindow()
                return existing
            existing.close()
        except RuntimeError:
            pass
        setattr(shell, "_univariate_window", None)

    try:
        dlg = UnivariateDialog(
            coord,
            tree_id=tid,
            theme=shell.current_theme,
            parent=None,
        )
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None

    def _on_open_trees(raw_preds: object) -> None:
        preds = (
            tuple(str(p) for p in raw_preds)
            if isinstance(raw_preds, Sequence)
            and not isinstance(raw_preds, (str, bytes))
            else ()
        )
        if not preds:
            return
        if len(preds) > 10 and hasattr(shell, "_confirm_destructive"):
            confirmed = shell._confirm_destructive(
                tr("uni_bulk_open_title"),
                tr("uni_bulk_open_body").format(n=len(preds)),
            )
            if not confirmed:
                return
        try:
            if hasattr(coord, "promote_project_univariate_trees") and (
                hasattr(coord, "has_project_univariate_study")
                and coord.has_project_univariate_study()
            ):
                created_ids = coord.promote_project_univariate_trees(
                    preds,
                    max_depth=dlg.current_max_depth(),
                )
            else:
                created_ids = coord.promote_univariate_trees(
                    preds,
                    tree_id=tid,
                    max_depth=dlg.current_max_depth(),
                )
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))
            return
        if created_ids:
            last_tid = created_ids[-1]
            _refresh_shell(shell, last_tid)
            shell.workspace.analysis_subtabs.setCurrentIndex(0)
            if shell.isMinimized():
                shell.showNormal()
            shell.raise_()
            shell.activateWindow()
            shell._show_status_message(
                tr("uni_promoted_status_fmt").format(n=len(created_ids))
            )

    def _on_export_features(raw_preds: object) -> None:
        preds = (
            tuple(str(p) for p in raw_preds)
            if isinstance(raw_preds, Sequence)
            and not isinstance(raw_preds, (str, bytes))
            else ()
        )
        if not preds:
            return
        use_proj = bool(
            hasattr(coord, "has_project_univariate_study")
            and coord.has_project_univariate_study()
        )
        open_univariate_export_dialog(
            shell,
            preds,
            tree_id=tid,
            project_study=use_proj,
            max_depth=dlg.current_max_depth(),
            eval_meta=dlg.eval_meta,
            parent=dlg,
            modal=True,
        )

    def _on_window_closed() -> None:
        if getattr(shell, "_univariate_window", None) is dlg:
            setattr(shell, "_univariate_window", None)

    dlg.open_trees_requested.connect(_on_open_trees)
    dlg.export_features_requested.connect(_on_export_features)
    dlg.window_closed.connect(_on_window_closed)
    setattr(shell, "_univariate_window", dlg)
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    return dlg


def open_load_oot_dialog(
    shell: Any,
    path: str | Path | None = None,
    *,
    time_col: str | None = None,
) -> OOTReportDTO | None:
    """Select OOT file, run SessionCoordinator.load_oot, refresh, and auto-navigate."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None

    if path is None:
        chosen, _ = QFileDialog.getOpenFileName(
            shell,
            tr("mrm2_oot_dialog_title"),
            "",
            tr("mrm2_oot_file_filter"),
        )
        if not chosen:
            return None
        target_path = str(chosen)
    else:
        target_path = str(path)

    try:
        dto = coord.load_oot(target_path, tree_id=tid, time_col=time_col)
        _refresh_shell(shell, tid)
        shell._workspace.select_subtab(2)
        shell._workspace.gains_risks_panel.select_subview("oos_oot")
        psi_str = "—" if dto.psi is None else f"{dto.psi:.4f}"
        msg = tr("mrm2_oot_loaded_fmt").format(
            n=dto.n_oot, psi=psi_str, status=dto.psi_status
        )
        if not dto.temporal_verified:
            msg = f"{msg} {tr('mrm2_oot_unverified_warn')}"
        shell._show_status_message(msg)
        return dto
    except (KeyError, ValueError, RuntimeError, OSError) as exc:
        shell._show_status_message(str(exc))
        if path is None:
            QMessageBox.warning(
                shell,
                tr("mrm2_oot_error_title"),
                tr("mrm2_oot_error_body").format(error=str(exc)),
            )
        return None


def open_batch_scoring_dialog(
    shell: Any, *, modal: bool = True
) -> BatchScoringDialog | None:
    """Open Layer L2 BatchScoringDialog over SessionCoordinator."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    try:
        dlg = BatchScoringDialog(
            coord,
            tree_id=tid,
            theme=shell.current_theme,
            parent=shell,
        )
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None
    if modal:
        dlg.exec()
    return dlg


def open_champion_challenger_dialog(
    shell: Any, *, modal: bool = False
) -> ChampionChallengerDialog | None:
    """Open non-modal Layer L2 ChampionChallengerDialog over SessionCoordinator (DEC-78)."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    existing = getattr(shell, "_open_champion_challenger_dialog", None)
    if isinstance(existing, ChampionChallengerDialog) and existing.isVisible():
        existing.show()
        existing.raise_()
        existing.activateWindow()
        return existing
    try:
        dlg = ChampionChallengerDialog(
            coord,
            tree_id=tid,
            theme=shell.current_theme,
            parent=shell,
        )
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None
    setattr(shell, "_open_champion_challenger_dialog", dlg)

    def _clear_cc_ref(_result: int = 0) -> None:
        if getattr(shell, "_open_champion_challenger_dialog", None) is dlg:
            setattr(shell, "_open_champion_challenger_dialog", None)

    dlg.finished.connect(_clear_cc_ref)
    if modal:
        dlg.exec()
    else:
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
    return dlg


def open_ecl_dialog(shell: Any, *, modal: bool = True) -> ECLDialog | None:
    """Open Layer L2 ECLDialog (strictly gated to BANKING governance mode)."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    try:
        stamp = coord.get_governance_stamp(tid)
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None
    if stamp.governance_mode != "BANKING":
        shell._show_status_message(tr("ecl_disabled_custom_tooltip"))
        return None
    dlg = ECLDialog(
        coord,
        tree_id=tid,
        stamp=stamp,
        theme=shell.current_theme,
        parent=shell,
    )
    if modal:
        dlg.exec()
    return dlg


def open_manual_override_dialog(
    shell: Any, *, modal: bool = False
) -> ManualOverrideDialog | None:
    """Open non-modal Layer L2 6-column ManualOverrideDialog over SessionCoordinator (DEC-78)."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    existing = getattr(shell, "_open_manual_override_dialog", None)
    if isinstance(existing, ManualOverrideDialog) and existing.isVisible():
        try:
            existing.set_override_rows(coord.get_override_rows(tid))
        except (KeyError, ValueError, RuntimeError):
            pass
        existing.show()
        existing.raise_()
        existing.activateWindow()
        return existing
    try:
        dlg = ManualOverrideDialog(
            coord,
            tree_id=tid,
            theme=shell.current_theme,
            parent=shell,
        )
    except (KeyError, ValueError, RuntimeError) as exc:
        shell._show_status_message(str(exc))
        return None
    setattr(shell, "_open_manual_override_dialog", dlg)

    def _clear_ref(_result: int = 0) -> None:
        if getattr(shell, "_open_manual_override_dialog", None) is dlg:
            setattr(shell, "_open_manual_override_dialog", None)

    dlg.finished.connect(_clear_ref)
    if modal:
        dlg.exec()
    else:
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
    return dlg
