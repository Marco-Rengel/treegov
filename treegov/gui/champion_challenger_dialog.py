"""Layer L2 Champion-Challenger comparison dialog over SessionCoordinator (DEC-34).

Architectural contract (docs/8.0.e section 5.2, DEC-08, DEC-10, DEC-34, DEC-35):
- Pure Layer L2 modal QDialog: zero treegov.core, numpy, pandas, or scipy imports.
- Compares two trained trees in the multi-tree project (or trains an on-the-fly
  challenger via ``SessionCoordinator``) and renders ``ChampionChallengerDTO``.
- Displays an explicit amber warning banner (``mixed_governance_warning``)
  whenever the compared trees have different ``governance_mode`` values (e.g.,
  ``BANKING`` vs. ``RESEARCH`` or ``CUSTOM``).
- Formats integers cleanly without ``.0000`` and real metrics to 4 decimals
  with ``.`` separator, exposes Copy Table (TSV) via ``clipboard_utils``, and
  detaches ``language_bus`` idempotently on close/done (MAY-04).
"""

from __future__ import annotations

import csv
import io
import math
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.advanced_options_dialog import format_engine_display_name
from treegov.gui.clipboard_utils import (
    format_table_to_tsv,
    install_table_copy_shortcut,
)
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr, tr_term
from treegov.gui.icons import load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import (
    ChampionChallengerDTO,
    GovernanceStamp,
    ProjectTreeSummaryDTO,
)

__all__ = ["ChampionChallengerDialog"]

_DEFAULT_THEME: str = available_themes()[0]
_ON_THE_FLY_TAG: str = "__on_the_fly__"
_POLICIES: tuple[str, ...] = ("exclude", "error", "majority")
_ENGINES: tuple[tuple[str, str], ...] = (
    ("CRT", "C&RT"),
    ("CHAID", "CHAID"),
    ("CHAID_EXHAUSTIVE", "Exhaustive CHAID"),
    ("QUEST", "QUEST"),
)
_INT_METRIC_NAMES: frozenset[str] = frozenset(
    {"n_test", "n_events", "hl_df", "hl_groups", "n_common", "n_total"}
)


def _csv_safe_cell(value: str) -> str:
    """Protect non-numeric string cells against spreadsheet formula injection."""
    if not value:
        return value
    if value[0] in ("=", "+", "-", "@", "\t", "\r"):
        try:
            float(value)
        except ValueError:
            return f"'{value}"
    return value


def _write_text_atomic(text: str, output_path: str | Path) -> Path:
    """Write UTF-8 (no BOM) text with LF line endings atomically."""
    target = Path(output_path)
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(normalized)
        os.replace(tmp_path, target)
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise
    return target


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after updating dynamic properties."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _format_metric(name: str, value: float | None) -> str:
    """Format metric values cleanly: ints without .0000, reals to 4 decimals."""
    if value is None or isinstance(value, bool):
        return "—"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(num):
        return "—"
    if name.strip().lower() in _INT_METRIC_NAMES and num.is_integer():
        return str(int(num))
    return f"{num:.4f}"


def _parse_params_text(text: str) -> dict[str, object] | None:
    """Parse comma-separated key=value overrides without statistical logic."""
    cleaned = text.strip()
    if not cleaned:
        return None
    parsed: dict[str, object] = {}
    for pair in cleaned.split(","):
        key, sep, raw_val = pair.partition("=")
        key = key.strip()
        val = raw_val.strip()
        if not sep or not key:
            raise ValueError("Invalid challenger parameters syntax")
        low = val.lower()
        if low == "true":
            parsed[key] = True
        elif low == "false":
            parsed[key] = False
        elif low == "none":
            parsed[key] = None
        else:
            try:
                parsed[key] = int(val)
            except ValueError:
                try:
                    parsed[key] = float(val)
                except ValueError:
                    parsed[key] = val
    return parsed


class ChampionChallengerDialog(QDialog):
    """Modal Layer L2 Champion-Challenger dialog with mixed-governance alert."""

    comparison_completed = Signal(object)

    def __init__(
        self,
        coordinator: Any,
        *,
        tree_id: str | None = None,
        stamp: GovernanceStamp | None = None,
        tree_summaries: Sequence[ProjectTreeSummaryDTO] | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._active_tree_id = (
            tree_id
            if tree_id is not None
            else getattr(coordinator, "active_tree_id", None)
        )
        self._trained_trees = self._resolve_trained_trees(tree_summaries)
        self._stamp = self._resolve_stamp(stamp)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._result_dto: ChampionChallengerDTO | None = None
        self._mixed_warning: bool = False
        self._bus_connected = False

        self.setObjectName("championChallengerDialogV2")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setModal(False)
        self.resize(780, 560)

        self._build_ui()
        self._populate_tree_selectors()
        self._refresh_icons()
        self.retranslate_ui()
        self._update_mixed_governance_banner()
        self._sync_run_button()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _resolve_stamp(self, stamp: GovernanceStamp | None) -> GovernanceStamp:
        if stamp is not None:
            return stamp
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_governance_stamp"
        ):
            try:
                return self._coordinator.get_governance_stamp(self._active_tree_id)
            except (KeyError, ValueError, RuntimeError):
                pass
        active_dto = next(
            (t for t in self._trained_trees if t.tree_id == self._active_tree_id),
            self._trained_trees[0] if self._trained_trees else None,
        )
        if active_dto is not None:
            is_bank = active_dto.governance_mode == "BANKING"
            return GovernanceStamp.from_summary_fields(
                governance_mode=active_dto.governance_mode,
                params_fingerprint=active_dto.params_fingerprint,
                apply_jeffreys=is_bank,
                pd_floor=0.0005 if is_bank else None,
            )
        return GovernanceStamp.from_summary_fields(
            governance_mode="RESEARCH",
            params_fingerprint="",
            apply_jeffreys=False,
            pd_floor=None,
        )

    def _resolve_trained_trees(
        self, supplied: Sequence[ProjectTreeSummaryDTO] | None
    ) -> tuple[ProjectTreeSummaryDTO, ...]:
        raw: Sequence[ProjectTreeSummaryDTO] = ()
        if supplied is not None:
            raw = supplied
        elif self._coordinator is not None and hasattr(
            self._coordinator, "list_tree_summaries"
        ):
            raw = self._coordinator.list_tree_summaries()
        return tuple(
            dto for dto in raw if dto.flow_state in {"TRAINED", "OOT_READY"}
        )

    @property
    def result_dto(self) -> ChampionChallengerDTO | None:
        """Return the last ChampionChallengerDTO produced by execution."""
        return self._result_dto

    @property
    def mixed_governance_warning(self) -> bool:
        """Return True when Champion and Challenger have different governance modes."""
        return self._mixed_warning

    @property
    def mixed_governance_banner(self) -> QFrame:
        """Return the amber mixed-governance warning banner widget."""
        return self._mixed_banner

    @property
    def table(self) -> QTableWidget:
        """Return the 4-column comparative metrics QTableWidget."""
        return self._table

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # Mode context banner (RESEARCH / CUSTOM)
        self._mode_banner = QFrame(self)
        self._mode_banner.setObjectName("ccModeBanner")
        self._mode_banner.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        mode_lay = QHBoxLayout(self._mode_banner)
        mode_lay.setContentsMargins(8, 5, 8, 5)
        self._lbl_mode_msg = QLabel(self._mode_banner)
        self._lbl_mode_msg.setWordWrap(True)
        mode_lay.addWidget(self._lbl_mode_msg, 1)
        self._mode_banner.setVisible(False)
        layout.addWidget(self._mode_banner)

        # Explicit amber mixed-governance warning banner (DEC-34)
        self._mixed_banner = QFrame(self)
        self._mixed_banner.setObjectName("ccMixedGovBanner")
        self._mixed_banner.setProperty("severity", "warn")
        self._mixed_banner.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        mixed_lay = QHBoxLayout(self._mixed_banner)
        mixed_lay.setContentsMargins(8, 6, 8, 6)
        self._lbl_mixed_icon = QLabel(self._mixed_banner)
        self._lbl_mixed_msg = QLabel(self._mixed_banner)
        self._lbl_mixed_msg.setObjectName("ccMixedGovLabel")
        self._lbl_mixed_msg.setWordWrap(True)
        mixed_lay.addWidget(self._lbl_mixed_icon, 0)
        mixed_lay.addWidget(self._lbl_mixed_msg, 1)
        self._mixed_banner.setVisible(False)
        layout.addWidget(self._mixed_banner)

        form = QFormLayout()
        layout.addLayout(form)

        self._champ_combo = QComboBox(self)
        self._champ_combo.setObjectName("ccChampionCombo")
        self._lbl_champ = QLabel(self)
        form.addRow(self._lbl_champ, self._champ_combo)

        self._chall_combo = QComboBox(self)
        self._chall_combo.setObjectName("ccChallengerCombo")
        self._lbl_chall = QLabel(self)
        form.addRow(self._lbl_chall, self._chall_combo)

        self._engine_combo = QComboBox(self)
        self._engine_combo.setObjectName("ccEngineCombo")
        for code, label in _ENGINES:
            self._engine_combo.addItem(label, code)
        self._lbl_engine = QLabel(self)
        form.addRow(self._lbl_engine, self._engine_combo)

        self._params_edit = QLineEdit(self)
        self._params_edit.setObjectName("ccParamsEdit")
        self._lbl_params = QLabel(self)
        form.addRow(self._lbl_params, self._params_edit)

        self._eval_edit = QLineEdit(self)
        self._eval_edit.setObjectName("ccEvalEdit")
        default_csv = getattr(self._coordinator, "dataset_path", None)
        if default_csv:
            self._eval_edit.setText(os.path.normpath(str(default_csv)))
        self._btn_browse_eval = QPushButton(self)
        self._btn_browse_eval.setObjectName("btnBrowseCcEval")
        self._btn_browse_eval.clicked.connect(self._browse_eval)
        eval_row = QHBoxLayout()
        eval_row.setContentsMargins(0, 0, 0, 0)
        eval_row.addWidget(self._eval_edit, 1)
        eval_row.addWidget(self._btn_browse_eval)
        eval_box = QWidget(self)
        eval_box.setLayout(eval_row)
        self._lbl_eval = QLabel(self)
        form.addRow(self._lbl_eval, eval_box)

        self._policy_combo = QComboBox(self)
        self._policy_combo.setObjectName("ccPolicyCombo")
        for policy in _POLICIES:
            self._policy_combo.addItem("", policy)
        self._lbl_policy = QLabel(self)
        form.addRow(self._lbl_policy, self._policy_combo)

        self._n_groups_spin = QSpinBox(self)
        self._n_groups_spin.setObjectName("ccNGroupsSpin")
        self._n_groups_spin.setLocale(QLocale.c())
        self._n_groups_spin.setRange(3, 20)
        self._n_groups_spin.setValue(10)
        self._lbl_n_groups = QLabel(self)
        form.addRow(self._lbl_n_groups, self._n_groups_spin)

        self._lbl_error = QLabel(self)
        self._lbl_error.setObjectName("ccErrorLabel")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        self._lbl_summary = QLabel(self)
        self._lbl_summary.setObjectName("ccResultSummaryLabel")
        self._lbl_summary.setProperty("numeric", True)
        self._lbl_summary.setWordWrap(True)
        self._lbl_summary.setVisible(False)
        layout.addWidget(self._lbl_summary)

        self._lbl_empty_results = QLabel(self)
        self._lbl_empty_results.setObjectName("ccEmptyResultsLabel")
        self._lbl_empty_results.setProperty("role", "secondary")
        self._lbl_empty_results.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_empty_results.setWordWrap(True)
        layout.addWidget(self._lbl_empty_results, 1)

        self._table = QTableWidget(0, 4, self)
        self._table.setObjectName("ccMetricsTable")
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setMinimumSectionSize(110)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col_i in (1, 2, 3):
            header.setSectionResizeMode(col_i, QHeaderView.ResizeMode.Interactive)
            self._table.setColumnWidth(col_i, 125 if col_i < 3 else 205)
        self._table.setVisible(False)
        self._copy_shortcut = install_table_copy_shortcut(self._table)
        layout.addWidget(self._table, 1)

        btn_row = QHBoxLayout()
        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopyCcTsv")
        self._btn_copy.setEnabled(False)
        self._btn_copy.clicked.connect(self._on_copy_tsv)
        btn_row.addWidget(self._btn_copy)

        self._btn_export = QPushButton(self)
        self._btn_export.setObjectName("btnExportCcReport")
        self._btn_export.setEnabled(False)
        self._btn_export.clicked.connect(self._on_export_report)
        btn_row.addWidget(self._btn_export)
        btn_row.addStretch(1)

        self._btn_run = QPushButton(self)
        self._btn_run.setObjectName("btnRunCcComparison")
        self._btn_run.setProperty("primary", True)
        self._btn_run.clicked.connect(self.execute_comparison)
        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnCloseCc")
        self._btn_close.clicked.connect(self.reject)
        btn_row.addWidget(self._btn_run)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

        self._champ_combo.currentIndexChanged.connect(self._on_selector_changed)
        self._chall_combo.currentIndexChanged.connect(self._on_selector_changed)
        self._params_edit.textChanged.connect(self._on_selector_changed)
        self._eval_edit.textChanged.connect(self._sync_run_button)

    def _populate_tree_selectors(self) -> None:
        self._champ_combo.clear()
        self._chall_combo.clear()
        for dto in self._trained_trees:
            eng_disp = format_engine_display_name(dto.engine)
            label = f"{dto.name} [{dto.governance_mode}] ({eng_disp})"
            self._champ_combo.addItem(label, dto.tree_id)
            self._chall_combo.addItem(label, dto.tree_id)
        self._chall_combo.addItem("", _ON_THE_FLY_TAG)

        # Default Champion to active tree; Challenger to a distinct trained tree if available.
        champ_idx = 0
        if self._active_tree_id is not None:
            found = self._champ_combo.findData(self._active_tree_id)
            if found >= 0:
                champ_idx = found
        if self._champ_combo.count() > 0:
            self._champ_combo.setCurrentIndex(champ_idx)

        if len(self._trained_trees) >= 2:
            chall_idx = 1 if champ_idx == 0 else 0
            self._chall_combo.setCurrentIndex(chall_idx)
        else:
            fly_idx = self._chall_combo.findData(_ON_THE_FLY_TAG)
            if fly_idx >= 0:
                self._chall_combo.setCurrentIndex(fly_idx)

    def _tree_by_id(self, tree_id: object) -> ProjectTreeSummaryDTO | None:
        for dto in self._trained_trees:
            if dto.tree_id == tree_id:
                return dto
        return None

    def _inferred_modes(self) -> tuple[str, str]:
        champ_dto = self._tree_by_id(self._champ_combo.currentData())
        champ_mode = (
            champ_dto.governance_mode
            if champ_dto is not None
            else self._stamp.governance_mode
        )
        chall_data = self._chall_combo.currentData()
        if chall_data == _ON_THE_FLY_TAG:
            chall_mode = champ_mode
            try:
                overrides = _parse_params_text(self._params_edit.text()) or {}
            except ValueError:
                overrides = {}
            if "apply_jeffreys" in overrides or "pd_floor" in overrides:
                aj = bool(
                    overrides.get("apply_jeffreys", self._stamp.apply_jeffreys)
                )
                pf = overrides.get("pd_floor", self._stamp.pd_floor)
                if pf is None or isinstance(pf, (int, float)):
                    try:
                        chall_mode = GovernanceStamp.from_summary_fields(
                            apply_jeffreys=aj,
                            pd_floor=None if pf is None else float(pf),
                        ).governance_mode
                    except ValueError:
                        chall_mode = "CUSTOM"
            return champ_mode, chall_mode
        chall_dto = self._tree_by_id(chall_data)
        chall_mode = (
            chall_dto.governance_mode if chall_dto is not None else champ_mode
        )
        return champ_mode, chall_mode

    def _on_selector_changed(self) -> None:
        is_fly = self._chall_combo.currentData() == _ON_THE_FLY_TAG
        for widget in (
            self._lbl_engine,
            self._engine_combo,
            self._lbl_params,
            self._params_edit,
        ):
            widget.setVisible(is_fly)
        self._update_mixed_governance_banner()
        self._sync_run_button()

    def _update_mixed_governance_banner(
        self,
        *,
        champ_mode_override: str | None = None,
        chall_mode_override: str | None = None,
    ) -> None:
        inferred_champ, inferred_chall = self._inferred_modes()
        champ_mode = champ_mode_override or inferred_champ
        chall_mode = chall_mode_override or inferred_chall
        self._mixed_warning = champ_mode != chall_mode
        self._mixed_banner.setVisible(self._mixed_warning)
        if self._mixed_warning:
            self._lbl_mixed_msg.setText(
                tr("mrm2_cc_mixed_gov_warn").format(
                    champ_mode=champ_mode, chall_mode=chall_mode
                )
            )
            self._mixed_banner.setProperty("severity", "warn")
            _repolish(self._mixed_banner)

    def _sync_run_button(self) -> None:
        champ_id = self._champ_combo.currentData()
        chall_id = self._chall_combo.currentData()
        has_eval = bool(self._eval_edit.text().strip())
        same_tree = (
            chall_id != _ON_THE_FLY_TAG
            and champ_id is not None
            and champ_id == chall_id
        )
        if same_tree:
            self._lbl_error.setText(tr("mrm2_cc_same_tree_err"))
            self._lbl_error.setVisible(True)
            self._btn_run.setEnabled(False)
            return
        self._lbl_error.setVisible(False)
        self._btn_run.setEnabled(
            self._coordinator is not None and has_eval and champ_id is not None
        )

    def _browse_eval(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("cc_eval_dialog_title"),
            "",
            tr("scoring_csv_filter"),
        )
        if path:
            self._eval_edit.setText(os.path.normpath(path))

    def execute_comparison(self) -> ChampionChallengerDTO | None:
        """Run comparison via SessionCoordinator and populate metrics table."""
        if self._coordinator is None:
            return None
        champ_id = self._champ_combo.currentData()
        chall_id = self._chall_combo.currentData()
        eval_csv = self._eval_edit.text().strip()
        if not eval_csv or champ_id is None:
            return None
        if chall_id != _ON_THE_FLY_TAG and chall_id == champ_id:
            self._lbl_error.setText(tr("mrm2_cc_same_tree_err"))
            self._lbl_error.setVisible(True)
            return None

        self._lbl_error.setVisible(False)
        policy = str(self._policy_combo.currentData())
        n_groups = int(self._n_groups_spin.value())

        try:
            if chall_id != _ON_THE_FLY_TAG:
                dto = self._coordinator.compare_project_trees(
                    str(champ_id),
                    str(chall_id),
                    eval_csv=eval_csv,
                    unseen_policy=policy,
                    n_groups=n_groups,
                )
            else:
                try:
                    params = _parse_params_text(self._params_edit.text())
                except ValueError:
                    self._lbl_error.setText(tr("cc_params_invalid"))
                    self._lbl_error.setVisible(True)
                    return None
                dto = self._coordinator.compare_champion_challenger(
                    eval_csv,
                    tree_id=str(champ_id),
                    challenger_engine=str(self._engine_combo.currentData()),
                    challenger_params=params,
                    unseen_policy=policy,
                    n_groups=n_groups,
                )
        except (KeyError, ValueError, RuntimeError, OSError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)
            return None

        self.render_result(dto)
        self.comparison_completed.emit(dto)
        return dto

    def render_result(self, dto: ChampionChallengerDTO) -> None:
        """Render an immutable ChampionChallengerDTO in the table and banners."""
        self._result_dto = dto
        self._update_mixed_governance_banner(
            champ_mode_override=dto.champion_mode,
            chall_mode_override=dto.challenger_mode,
        )
        self._mixed_warning = bool(dto.mixed_governance_warning)
        self._mixed_banner.setVisible(self._mixed_warning)

        self._lbl_summary.setText(
            tr("mrm2_cc_summary_fmt").format(
                champ_fp=dto.champion_fingerprint,
                champ_mode=dto.champion_mode,
                champ_cov=f"{dto.champion_coverage * 100.0:.2f}%",
                chall_fp=dto.challenger_fingerprint,
                chall_mode=dto.challenger_mode,
                chall_cov=f"{dto.challenger_coverage * 100.0:.2f}%",
                common=int(dto.n_common_routed),
                total=int(dto.n_total),
            )
        )
        self._lbl_summary.setVisible(True)

        self._table.setSortingEnabled(False)
        self._table.setRowCount(len(dto.metrics))
        for row_idx, (name, champ_v, chall_v, delta_v) in enumerate(dto.metrics):
            values = (
                str(name),
                _format_metric(name, champ_v),
                _format_metric(name, chall_v),
                _format_metric(name, delta_v),
            )
            for col_idx, text in enumerate(values):
                item = QTableWidgetItem(text)
                if col_idx > 0:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self._table.setItem(row_idx, col_idx, item)
        self._table.resizeColumnsToContents()
        for col_i in (1, 2, 3):
            min_w = 125 if col_i < 3 else 195
            self._table.setColumnWidth(
                col_i, max(min_w, self._table.columnWidth(col_i) + 16)
            )
        self._lbl_empty_results.setVisible(False)
        self._table.setVisible(True)
        has_metrics = len(dto.metrics) > 0
        self._btn_copy.setEnabled(has_metrics)
        self._btn_export.setEnabled(has_metrics)

    def _report_headers(self) -> tuple[str, str, str, str]:
        if self._result_dto is not None:
            modes = {
                str(self._result_dto.champion_mode).upper(),
                str(self._result_dto.challenger_mode).upper(),
            }
            mode = "BANKING" if modes == {"BANKING"} else "RESEARCH"
        else:
            mode = self._stamp.governance_mode
        if mode in ("RESEARCH", "CUSTOM"):
            return (
                tr("cc_col_metric"),
                tr("mrm2_cc_col_model_a"),
                tr("mrm2_cc_col_model_b"),
                tr("cc_col_delta"),
            )
        return (
            tr("cc_col_metric"),
            tr("cc_col_champion"),
            tr("cc_col_challenger"),
            tr("cc_col_delta"),
        )

    def format_report_csv(self) -> str:
        """Format the active comparison result as formula-safe CSV text."""
        if self._result_dto is None:
            return ""
        dto = self._result_dto
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        meta_rows = [
            ("champion_fingerprint", dto.champion_fingerprint),
            ("champion_mode", dto.champion_mode),
            ("champion_coverage", f"{dto.champion_coverage * 100.0:.2f}%"),
            ("challenger_fingerprint", dto.challenger_fingerprint),
            ("challenger_mode", dto.challenger_mode),
            ("challenger_coverage", f"{dto.challenger_coverage * 100.0:.2f}%"),
            ("common_routed", str(int(dto.n_common_routed))),
            ("total_rows", str(int(dto.n_total))),
            ("mixed_governance_warning", str(bool(dto.mixed_governance_warning))),
        ]
        writer.writerow(["Field", "Value"])
        for k, v in meta_rows:
            writer.writerow([_csv_safe_cell(str(k)), _csv_safe_cell(str(v))])
        writer.writerow([])
        writer.writerow([_csv_safe_cell(h) for h in self._report_headers()])
        for name, champ_v, chall_v, delta_v in dto.metrics:
            writer.writerow(
                [
                    _csv_safe_cell(str(name)),
                    _csv_safe_cell(_format_metric(name, champ_v)),
                    _csv_safe_cell(_format_metric(name, chall_v)),
                    _csv_safe_cell(_format_metric(name, delta_v)),
                ]
            )
        return buf.getvalue()

    def format_report_markdown(self) -> str:
        """Format the active comparison result as a Markdown report."""
        if self._result_dto is None:
            return ""
        dto = self._result_dto
        h0, h1, h2, h3 = self._report_headers()
        lines = [
            f"# {self.windowTitle()}",
            "",
            f"- **Champion Fingerprint:** `{dto.champion_fingerprint}` ({dto.champion_mode}, coverage `{dto.champion_coverage * 100.0:.2f}%`)",
            f"- **Challenger Fingerprint:** `{dto.challenger_fingerprint}` ({dto.challenger_mode}, coverage `{dto.challenger_coverage * 100.0:.2f}%`)",
            f"- **Common Routed:** `{int(dto.n_common_routed)}` / `{int(dto.n_total)}`",
        ]
        if dto.mixed_governance_warning:
            lines.append("- **Warning:** `MIXED_GOVERNANCE_COMPARISON`")
        lines.extend(
            [
                "",
                f"| {h0} | {h1} | {h2} | {h3} |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for name, champ_v, chall_v, delta_v in dto.metrics:
            lines.append(
                f"| {name} | {_format_metric(name, champ_v)} | "
                f"{_format_metric(name, chall_v)} | {_format_metric(name, delta_v)} |"
            )
        return "\n".join(lines) + "\n"

    def export_report_to_path(self, output_path: str | Path) -> Path:
        """Export the comparison report as CSV or Markdown based on extension."""
        if self._result_dto is None:
            raise ValueError("No comparison result available to export")
        target = Path(output_path)
        text = (
            self.format_report_markdown()
            if target.suffix.lower() == ".md"
            else self.format_report_csv()
        )
        return _write_text_atomic(text, target)

    def _on_export_report(self) -> None:
        if self._result_dto is None:
            return
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            tr("mrm2_cc_export_dialog_title"),
            "champion_challenger_report.csv",
            tr("mrm2_cc_export_filter"),
        )
        if not path:
            return
        out_path = Path(path)
        if not out_path.suffix:
            out_path = out_path.with_suffix(
                ".md" if "md" in selected_filter.lower() else ".csv"
            )
        try:
            self.export_report_to_path(out_path)
        except OSError as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)

    def _on_copy_tsv(self) -> None:
        tsv = format_table_to_tsv(self._table)
        if not tsv:
            return
        if self._mixed_warning:
            tsv = f"# MIXED_GOVERNANCE_COMPARISON\n{tsv}"
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(tsv)

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("split-view", theme=self._theme))
        self._btn_copy.setIcon(load_icon("copy-tsv", theme=self._theme))
        self._btn_export.setIcon(load_icon("export", theme=self._theme))
        self._lbl_mixed_icon.setPixmap(
            load_icon("warning-amber", theme=self._theme).pixmap(16, 16)
        )

    def retheme(self, theme: str) -> None:
        """Reload dialog icons for the active theme."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Refresh visible texts for current language and active governance mode."""
        mode = self._stamp.governance_mode
        self.setWindowTitle(tr_term("act_cc", mode).rstrip("."))
        self._lbl_champ.setText(tr("mrm2_cc_champion_tree"))
        self._lbl_chall.setText(tr("mrm2_cc_challenger_tree"))
        self._lbl_engine.setText(tr("cc_engine_label"))
        self._lbl_params.setText(tr("cc_params_label"))
        self._lbl_eval.setText(tr("cc_eval_label"))
        self._lbl_policy.setText(tr("scoring_policy_label"))
        self._lbl_n_groups.setText(tr("cc_n_groups_label"))
        self._btn_browse_eval.setText(tr("scoring_btn_browse"))
        self._btn_copy.setText(tr("mrm2_btn_copy_tsv"))
        self._btn_export.setText(tr("mrm2_cc_btn_export_report"))
        self._btn_run.setText(tr("scoring_btn_execute"))
        self._btn_close.setText(tr("mrm2_btn_close"))

        fly_idx = self._chall_combo.findData(_ON_THE_FLY_TAG)
        if fly_idx >= 0:
            self._chall_combo.setItemText(fly_idx, tr("mrm2_cc_on_the_fly"))

        for idx in range(self._policy_combo.count()):
            policy = str(self._policy_combo.itemData(idx))
            self._policy_combo.setItemText(idx, tr(f"unseen_policy_{policy}"))

        if mode == "RESEARCH":
            self._table.setHorizontalHeaderLabels(
                [
                    tr("cc_col_metric"),
                    tr("mrm2_cc_col_model_a"),
                    tr("mrm2_cc_col_model_b"),
                    tr("cc_col_delta"),
                ]
            )
            self._mode_banner.setProperty("severity", "unknown")
            self._lbl_mode_msg.setText(tr("mrm2_cc_research_banner"))
            self._mode_banner.setVisible(True)
            _repolish(self._mode_banner)
        elif mode == "CUSTOM":
            self._table.setHorizontalHeaderLabels(
                [
                    tr("cc_col_metric"),
                    tr("mrm2_cc_col_model_a"),
                    tr("mrm2_cc_col_model_b"),
                    tr("cc_col_delta"),
                ]
            )
            inv = ", ".join(self._stamp.relaxed_invariants) or "custom"
            self._mode_banner.setProperty("severity", "warn")
            self._lbl_mode_msg.setText(
                tr("mrm2_cc_custom_banner").format(invariants=inv)
            )
            self._mode_banner.setVisible(True)
            _repolish(self._mode_banner)
        else:
            self._table.setHorizontalHeaderLabels(
                [
                    tr("cc_col_metric"),
                    tr("cc_col_champion"),
                    tr("cc_col_challenger"),
                    tr("cc_col_delta"),
                ]
            )
            self._mode_banner.setVisible(False)

        self._table.resizeColumnsToContents()
        for col_i in (1, 2, 3):
            min_w = 125 if col_i < 3 else 195
            self._table.setColumnWidth(
                col_i, max(min_w, self._table.columnWidth(col_i) + 16)
            )
        self._lbl_empty_results.setText(tr("mrm2_cc_empty_hint"))
        self._on_selector_changed()
        if self._result_dto is not None:
            self.render_result(self._result_dto)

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
