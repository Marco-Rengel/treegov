"""Layer L3 MRM dialog launchers and Load OOT workflow for WorkbenchShell.

Architectural contract (docs/8.0.c §5, docs/8.0.e §4-5, DEC-31, DEC-34, DEC-35):
- Pure Layer L3 helper: zero backend_v3, numpy, pandas, or scipy imports.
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

from pathlib import Path
from typing import Any

from PySide6.QtGui import QUndoCommand
from PySide6.QtWidgets import QFileDialog

from frontend_v3.batch_scoring_dialog import BatchScoringDialog
from frontend_v3.champion_challenger_dialog import ChampionChallengerDialog
from frontend_v3.ecl_dialog_v2 import ECLDialog
from frontend_v3.i18n import tr
from frontend_v3.manual_override_dialog_v2 import ManualOverrideDialog
from frontend_v3.prune_dialog_v2 import PruneDialog
from frontend_v3.univariate_dialog_v2 import UnivariateDialog
from frontend_v3.view_models import OOTReportDTO

__all__ = [
    "open_batch_scoring_dialog",
    "open_champion_challenger_dialog",
    "open_ecl_dialog",
    "open_load_oot_dialog",
    "open_manual_override_dialog",
    "open_prune_dialog",
    "open_univariate_dialog",
]


class _PruneTreeCommand(QUndoCommand):
    """Reversible QUndoCommand for Cost-Complexity Pruning via SessionCoordinator."""

    def __init__(
        self,
        coordinator: Any,
        tree_id: str,
        prev_alpha: float,
        new_alpha: float,
        on_applied: object,
    ) -> None:
        super().__init__(f"Prune tree alpha={new_alpha:.4f}")
        self._coord = coordinator
        self._tid = tree_id
        self._prev = float(prev_alpha)
        self._new = float(new_alpha)
        self._on_applied = on_applied

    def redo(self) -> None:
        snap = self._coord.prune_tree(self._new, tree_id=self._tid)
        if callable(self._on_applied):
            self._on_applied(self._new, snap)

    def undo(self) -> None:
        snap = self._coord.prune_tree(self._prev, tree_id=self._tid)
        if callable(self._on_applied):
            self._on_applied(self._prev, snap)


def _refresh_shell(shell: Any, tree_id: str) -> None:
    """Synchronize shell chrome, HUD, explorer, and all analytical panels."""
    from frontend_v3._shell_wiring import refresh_all_panels

    shell._sync_from_coordinator()
    refresh_all_panels(shell, tree_id)


def open_prune_dialog(shell: Any, *, modal: bool = True) -> PruneDialog | None:
    """Open Layer L2 PruneDialog and push reversible CCP prune to QUndoStack."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    try:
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
        shell._show_status_message(
            tr("msg_model_pruned").format(
                alpha=f"{applied_alpha:.4f}", n=n_nodes
            )
        )

    def _on_prune_requested(alpha: float) -> None:
        try:
            shell.undo_stack.push(
                _PruneTreeCommand(coord, tid, prev_alpha, alpha, _on_applied)
            )
        except (KeyError, ValueError, RuntimeError) as exc:
            shell._show_status_message(str(exc))

    dlg.prune_alpha_requested.connect(_on_prune_requested)
    if modal:
        dlg.exec()
    return dlg


def open_univariate_dialog(
    shell: Any, *, modal: bool = True
) -> UnivariateDialog | None:
    """Open Layer L2 UnivariateDialog over SessionCoordinator."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
    try:
        dlg = UnivariateDialog(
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
    shell: Any, *, modal: bool = True
) -> ChampionChallengerDialog | None:
    """Open Layer L2 ChampionChallengerDialog over SessionCoordinator."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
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
    if modal:
        dlg.exec()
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
    shell: Any, *, modal: bool = True
) -> ManualOverrideDialog | None:
    """Open Layer L2 6-column ManualOverrideDialog over SessionCoordinator."""
    coord = shell.coordinator
    tid = coord.active_tree_id
    if tid is None:
        return None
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
    if modal:
        dlg.exec()
    return dlg
