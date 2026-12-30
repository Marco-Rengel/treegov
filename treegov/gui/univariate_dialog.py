"""Layer L2 Standalone Project-Level Univariate Screening Studio (DEC-56..61).

Architectural contract (docs/9.0 §4.1-§4.6, DEC-08, DEC-10, DEC-35, DEC-56..61):
- Pure Layer L2 standalone QMainWindow (non-modal, minimize/maximize/resize):
  zero treegov.core, numpy, pandas, or scipy imports.
- Operates at the Project / Dataset level via SessionCoordinator's session-independent
  univariate study cache, usable immediately from DATA_LOADED without requiring
  a prior multivariate model and completely decoupled from active univariate child tabs.
- Left Collapsible Configuration Dock (~295 px, mouse-resizable):
  1. Target & Event of Interest: Target combo, Event / Interest class selector
     (value + count + %, auto-selecting minority class), editable Event label,
     and automatic MRM amber majority-class warning banner (> 50%).
  2. Candidate Predictors (visible immediately on open, engineered for 1,000+ vars):
     instant search, All / None toggles, measurement-level icons, crisp checkboxes,
     and live "X of Y selected" counter.
  3. Study Parameters: Engine, Max depth (QLocale.c()), Validation, Governance,
     and primary "Run Screening" action.
- Right Main Master-Detail Studio Area:
  - Compact top bar (collapsible dock toggle + study summary).
  - Flat single-line statistical summary strip (Evaluated | With splits >= 2 | Monotonic | Best Gini).
  - Modern filter bar with toggleable filter pills (Leaves >= 2, Monotonic only,
    Top N), Gini >= threshold, Type combo, Select All / Clear, and live counter.
  - Horizontal Master-Detail QSplitter:
    - 9-column sortable master table with crisp vector checkboxes and palette-driven
      Gini visual bar delegate.
    - Live Inspector with non-truncated Split Rule Bins/Leaves table and Rule Preview
      with Clean rule / MRM header toggle (default Clean rule; Copy Rule and Bulk
      Rules always preserve full MRM GovernanceStamp headers).
  - Bottom Bulk Actions + QStatusBar with QProgressBar.
- Zero inline hex colors, zero hardcoded light icons, zero production asserts,
  zero WOE/IV, and idempotent language_bus detachment (MAY-04).
"""

from __future__ import annotations

import math
import os
import tempfile
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QLocale,
    QModelIndex,
    QObject,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QThread,
    Signal,
)
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPen,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.clipboard_utils import (
    copy_table_to_tsv,
    format_table_to_tsv,
    install_table_copy_shortcut,
)
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr, tr_term
from treegov.gui.icons import load_brand_icon, load_icon
from treegov.gui.rules_panel import _RulesSyntaxHighlighter
from treegov.gui.theme import PALETTES, available_themes
from treegov.gui.view_models import (
    GovernanceStamp,
    UnivariateBinRowDTO,
    UnivariateRowDTO,
)

__all__ = ["UnivariateDialog", "UnivariateDialogV2", "UnivariateStudioWindow"]

_DEFAULT_THEME: str = available_themes()[0]

_COL_SELECT = 0
_COL_PREDICTOR = 1
_COL_TYPE = 2
_COL_GINI = 3
_COL_KS = 4
_COL_AUC = 5
_COL_LEAVES = 6
_COL_MONOTONICITY = 7
_COL_SPLITS = 8

_HEADERS: tuple[str, ...] = (
    "univariate_col_select",
    "univariate_col_predictor",
    "univariate_col_type",
    "univariate_col_gini",
    "univariate_col_ks",
    "univariate_col_auc",
    "univariate_col_leaves",
    "univariate_col_monotonicity",
    "univariate_col_splits",
)

_BIN_HEADERS: tuple[str, ...] = (
    "uni_bin_col_node",
    "uni_bin_col_split",
    "uni_bin_col_n",
    "uni_bin_col_pct_pop",
    "uni_bin_col_events",
    "uni_bin_col_pd",
    "uni_bin_col_logit",
)

_ENGINES: tuple[tuple[str, str], ...] = (
    ("CHAID", "CHAID"),
    ("CHAID_EXHAUSTIVE", "Exhaustive CHAID"),
    ("CRT", "C&RT"),
    ("QUEST", "QUEST"),
)

_VALIDATIONS: tuple[tuple[str, str], ...] = (
    ("holdout", "uni_val_holdout"),
    ("cv", "uni_val_cv"),
    ("none", "uni_val_none"),
)

_GOVERNANCE_MODES: tuple[str, ...] = ("BANKING", "RESEARCH")

_TYPE_FILTERS: tuple[tuple[str, str], ...] = (
    ("ALL", "uni_filter_type_all"),
    ("CONTINUOUS", "uni_type_continuous"),
    ("ORDINAL", "uni_type_ordinal"),
    ("NOMINAL", "uni_type_nominal"),
)

_RULE_FORMATS: tuple[tuple[str, str, str], ...] = (
    ("sql", "uni_rule_fmt_sql", ".sql"),
    ("python", "uni_rule_fmt_python", ".py"),
    ("decision", "uni_rule_fmt_decision", ".txt"),
    ("markdown", "uni_rule_fmt_markdown", ".md"),
)

_TYPE_KEY_MAP: dict[str, str] = {
    "CONTINUOUS": "uni_type_continuous",
    "ORDINAL": "uni_type_ordinal",
    "NOMINAL": "uni_type_nominal",
}

_TYPE_ICON_MAP: dict[str, str] = {
    "CONTINUOUS": "type-continuous",
    "ORDINAL": "type-ordinal",
    "NOMINAL": "type-nominal",
}

_MONO_KEY_MAP: dict[str, str] = {
    "MONOTONIC_INC": "uni_mono_inc",
    "MONOTONIC_DEC": "uni_mono_dec",
    "FLAT": "uni_mono_flat",
    "NON_MONOTONIC": "uni_mono_non",
    "SINGLE_LEAF": "uni_mono_single",
    "NOT_APPLICABLE": "uni_mono_na",
}

_ROLE_PREDICTOR = int(Qt.ItemDataRole.UserRole)
_ROLE_STATUS = int(Qt.ItemDataRole.UserRole) + 1
_ROLE_RAW_CODE = int(Qt.ItemDataRole.UserRole) + 2
_ROLE_GINI_NORM = int(Qt.ItemDataRole.UserRole) + 3
_ROLE_CAND_NAME = int(Qt.ItemDataRole.UserRole) + 10
_ROLE_CAND_TYPE = int(Qt.ItemDataRole.UserRole) + 11


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after updating dynamic properties."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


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


def _strip_mrm_header_for_preview(full_text: str, fmt: str) -> str:
    """Extract clean rule body from an MRM-governed bundle for immediate preview."""
    if not full_text:
        return ""
    lines = full_text.splitlines()
    norm = fmt.strip().lower()
    if norm == "sql":
        for idx, ln in enumerate(lines):
            if ln.strip().upper().startswith("SELECT"):
                return "\n".join(lines[idx:]).strip() + "\n"
    elif norm == "python":
        for idx, ln in enumerate(lines):
            if ln.startswith("def "):
                return "\n".join(lines[idx:]).strip() + "\n"
    elif norm == "decision":
        for idx, ln in enumerate(lines):
            if ln.startswith("=== Predictor:") or ln.startswith("IF ") or ln.startswith("Rule "):
                return "\n".join(lines[idx:]).strip() + "\n"
    elif norm == "markdown":
        for idx, ln in enumerate(lines):
            if ln.startswith("## Predictor:"):
                return "\n".join(lines[idx:]).strip() + "\n"
    return full_text


class _NumericTableItem(QTableWidgetItem):
    """QTableWidgetItem sorting numerically by float key instead of text."""

    def __init__(self, text: str, sort_value: float) -> None:
        super().__init__(text)
        self._sort_value = sort_value

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, _NumericTableItem):
            return self._sort_value < other._sort_value
        return super().__lt__(other)


class _CheckTableItem(QTableWidgetItem):
    """QTableWidgetItem sorting by check state (checked first on descending)."""

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, _CheckTableItem):
            mine = 1 if self.checkState() == Qt.CheckState.Checked else 0
            theirs = 1 if other.checkState() == Qt.CheckState.Checked else 0
            return mine < theirs
        return super().__lt__(other)


class _CrispCheckDelegate(QStyledItemDelegate):
    """Palette-driven crisp vector checkbox delegate for Light and Dark themes."""

    def __init__(
        self, *, theme: str = _DEFAULT_THEME, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME

    def set_theme(self, theme: str) -> None:
        if theme in available_themes():
            self._theme = theme

    def paint(  # noqa: N802 (Qt override)
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        style = opt.widget.style() if opt.widget is not None else QApplication.style()
        has_check = bool(
            opt.features & QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
        )
        if style is not None:
            style.drawControl(
                QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget
            )
        if not has_check or style is None:
            return

        check_rect = style.subElementRect(
            QStyle.SubElement.SE_ItemViewItemCheckIndicator, opt, opt.widget
        )
        if check_rect.isEmpty():
            return

        pal = PALETTES.get(self._theme, PALETTES[_DEFAULT_THEME])
        is_enabled = bool(opt.state & QStyle.StateFlag.State_Enabled)
        is_selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        is_checked = opt.checkState == Qt.CheckState.Checked

        box_size = min(15, max(12, min(check_rect.width(), check_rect.height())))
        cx = check_rect.center().x()
        cy = check_rect.center().y()
        box = QRectF(
            float(cx - box_size / 2.0),
            float(cy - box_size / 2.0),
            float(box_size),
            float(box_size),
        )

        painter.save()
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            if is_checked:
                fill_hex = pal["ACCENT"] if is_enabled else pal["DISABLED"]
                border_hex = (
                    pal["ACCENT_FG"] if (is_selected and is_enabled) else fill_hex
                )
                painter.setPen(QPen(QColor(border_hex), 1.5))
                painter.setBrush(QColor(fill_hex))
                painter.drawRoundedRect(box, 3.0, 3.0)

                chk_pen = QPen(
                    QColor(pal["ACCENT_FG"]),
                    1.9,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
                painter.setPen(chk_pen)
                x0, y0, w, h = box.x(), box.y(), box.width(), box.height()
                poly = QPolygonF(
                    [
                        QPointF(x0 + w * 0.22, y0 + h * 0.53),
                        QPointF(x0 + w * 0.43, y0 + h * 0.74),
                        QPointF(x0 + w * 0.78, y0 + h * 0.28),
                    ]
                )
                painter.drawPolyline(poly)
            else:
                border_hex = (
                    pal["ACCENT_FG"]
                    if (is_selected and is_enabled)
                    else (pal["FG_SECONDARY"] if is_enabled else pal["BORDER_STRONG"])
                )
                bg_hex = pal["SURFACE_ELEVATED"] if is_enabled else pal["SURFACE_SUBTLE"]
                painter.setPen(QPen(QColor(border_hex), 1.5))
                painter.setBrush(QColor(bg_hex))
                painter.drawRoundedRect(box, 3.0, 3.0)
        finally:
            painter.restore()


class _GiniBarDelegate(QStyledItemDelegate):
    """Palette-driven subtle proportional bar delegate for the Gini column."""

    def __init__(
        self, *, theme: str = _DEFAULT_THEME, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME

    def set_theme(self, theme: str) -> None:
        if theme in available_themes():
            self._theme = theme

    def paint(  # noqa: N802 (Qt override)
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        pal = PALETTES.get(self._theme, PALETTES[_DEFAULT_THEME])
        raw_ratio = index.data(_ROLE_GINI_NORM)
        ratio = 0.0
        if isinstance(raw_ratio, (int, float)) and not isinstance(raw_ratio, bool):
            fval = float(raw_ratio)
            if math.isfinite(fval):
                ratio = max(0.0, min(1.0, abs(fval)))

        is_selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save()
        try:
            opt = QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            text = opt.text
            opt.text = ""
            style = opt.widget.style() if opt.widget is not None else QApplication.style()
            if style is not None:
                style.drawControl(
                    QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget
                )

            if ratio > 0.0:
                inner = option.rect.adjusted(3, 4, -3, -4)
                bar_w = max(2, int(round(inner.width() * ratio)))
                bar_rect = QRect(inner.left(), inner.top(), bar_w, inner.height())
                bar_color = QColor(
                    pal["ACCENT_HOVER"] if is_selected else pal["ACCENT_SUBTLE"]
                )
                painter.fillRect(bar_rect, bar_color)
                edge_rect = QRect(inner.left(), inner.top(), 2, inner.height())
                edge_color = QColor(
                    pal["ACCENT_FG"] if is_selected else pal["ACCENT"]
                )
                painter.fillRect(edge_rect, edge_color)

            text_color = QColor(pal["ACCENT_FG"] if is_selected else pal["FG"])
            painter.setPen(text_color)
            painter.setFont(opt.font)
            text_rect = option.rect.adjusted(6, 0, -6, 0)
            painter.drawText(
                text_rect,
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                text,
            )
        finally:
            painter.restore()


def _format_metric(value: object) -> tuple[str, float]:
    """Format a real metric to 4 decimals with '.' and return numeric sort key."""
    if value is None or isinstance(value, bool):
        return "—", float("-inf")
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(value), float("-inf")
    if not math.isfinite(num):
        return "—", float("-inf")
    return f"{num:.4f}", num


def _format_cut_value(raw: object) -> str:
    """Format cut thresholds cleanly: exact integers without .0000, reals to 4dp."""
    if isinstance(raw, bool):
        return str(raw)
    if isinstance(raw, int):
        return str(raw)
    if isinstance(raw, float):
        if not math.isfinite(raw):
            return "—"
        if raw.is_integer():
            return str(int(raw))
        return f"{raw:.4f}"
    return str(raw)


def _localize_split_summary(raw_summary: str) -> str:
    """Translate core 'No split (1 leaf)' summary strictly in the GUI display layer."""
    if raw_summary == "No split (1 leaf)":
        return tr("uni_no_split_1_leaf")
    return raw_summary


def _format_cuts(cut_points: object) -> str:
    """Format predictor cut_points sequence into readable semicolon-separated text."""
    if not isinstance(cut_points, Sequence) or isinstance(cut_points, (str, bytes)):
        return tr("mrm2_uni_no_cuts")
    parts: list[str] = []
    for entry in cut_points:
        if (
            isinstance(entry, Sequence)
            and not isinstance(entry, (str, bytes))
            and len(entry) >= 2
        ):
            var, thr = entry[0], entry[1]
            parts.append(f"{var}: {_format_cut_value(thr)}")
        else:
            parts.append(_format_cut_value(entry))
    return "; ".join(parts) if parts else tr("mrm2_uni_no_cuts")


def _coerce_row_dto(
    entry: UnivariateRowDTO | Mapping[str, object],
    *,
    default_mode: str,
) -> UnivariateRowDTO:
    """Coerce a UnivariateRowDTO or raw mapping into a normalized UnivariateRowDTO."""
    if isinstance(entry, UnivariateRowDTO):
        return entry

    predictor = str(entry.get("predictor", ""))
    raw_ptype = str(entry.get("predictor_type", "CONTINUOUS")).strip().upper()
    ptype = raw_ptype if raw_ptype in ("CONTINUOUS", "ORDINAL", "NOMINAL") else "CONTINUOUS"

    _, gini_key = _format_metric(entry.get("gini"))
    gini_val = 0.0 if gini_key == float("-inf") else gini_key
    _, ks_key = _format_metric(entry.get("ks"))
    ks_val = 0.0 if ks_key == float("-inf") else ks_key
    _, auc_key = _format_metric(entry.get("auc"))
    auc_val = None if auc_key == float("-inf") else auc_key
    _, gstd_key = _format_metric(entry.get("gini_std"))
    gstd_val = None if gstd_key == float("-inf") else gstd_key
    _, kstd_key = _format_metric(entry.get("ks_std"))
    kstd_val = None if kstd_key == float("-inf") else kstd_key

    raw_cuts = entry.get("cut_points", ())
    cuts_list: list[tuple[str, float]] = []
    if isinstance(raw_cuts, Sequence) and not isinstance(raw_cuts, (str, bytes)):
        for item in raw_cuts:
            if (
                isinstance(item, Sequence)
                and not isinstance(item, (str, bytes))
                and len(item) >= 2
            ):
                _, thr = _format_metric(item[1])
                if thr != float("-inf"):
                    cuts_list.append((str(item[0]), thr))
            else:
                _, thr = _format_metric(item)
                if thr != float("-inf"):
                    cuts_list.append((predictor, thr))

    raw_summary = str(entry.get("split_summary", "") or "").strip()
    split_summary = (
        raw_summary if raw_summary else (_format_cuts(cuts_list) if cuts_list else "")
    )

    raw_leaves = entry.get("n_leaves")
    if isinstance(raw_leaves, int) and not isinstance(raw_leaves, bool):
        n_leaves = raw_leaves
    else:
        n_leaves = len(cuts_list) + 1 if cuts_list else 0

    raw_depth = entry.get("max_depth_actual", 0)
    max_depth_actual = (
        int(raw_depth)
        if isinstance(raw_depth, int) and not isinstance(raw_depth, bool)
        else 0
    )

    raw_mono = str(entry.get("monotonicity_flag", "NOT_APPLICABLE")).strip().upper()
    mono = raw_mono if raw_mono in _MONO_KEY_MAP else "NOT_APPLICABLE"
    raw_basis = str(entry.get("eval_basis", "oos")).strip().lower()
    eval_basis = raw_basis if raw_basis in ("oos", "cv_kfold", "in_sample") else "oos"
    is_unvalidated = bool(entry.get("is_unvalidated", eval_basis == "in_sample"))
    raw_warn = entry.get("validation_warning")
    val_warn = None if raw_warn is None else str(raw_warn)
    raw_mode = str(entry.get("governance_mode", default_mode)).strip().upper()
    gov_mode = raw_mode if raw_mode in ("BANKING", "RESEARCH", "CUSTOM") else "CUSTOM"
    raw_status = str(entry.get("status", "ok")).strip().lower()
    status = raw_status if raw_status in ("ok", "no_split", "error") else "ok"
    raw_err = entry.get("error_detail")
    err_detail = None if raw_err is None else str(raw_err)

    return UnivariateRowDTO(
        predictor=predictor,
        predictor_type=ptype,  # type: ignore[arg-type]
        gini=gini_val,
        ks=ks_val,
        auc=auc_val,
        gini_std=gstd_val,
        ks_std=kstd_val,
        n_leaves=n_leaves,
        max_depth_actual=max_depth_actual,
        cut_points=tuple(cuts_list),
        split_summary=split_summary,
        monotonicity_flag=mono,  # type: ignore[arg-type]
        eval_basis=eval_basis,  # type: ignore[arg-type]
        is_unvalidated=is_unvalidated,
        validation_warning=val_warn,
        governance_mode=gov_mode,  # type: ignore[arg-type]
        params_fingerprint=str(entry.get("params_fingerprint", "") or ""),
        status=status,  # type: ignore[arg-type]
        error_detail=err_detail,
    )


def _mono_font(point_size: float = 9.0) -> QFont:
    font = QFont("Cascadia Mono")
    font.setFamilies(["Cascadia Mono", "Consolas", "Courier New"])
    font.setPointSizeF(point_size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


class _UnivariateStudyWorker(QObject):
    """Non-blocking background worker for project-level univariate screening (DEC-63)."""

    progress = Signal(int, int, str)
    succeeded = Signal(object, object)
    cancelled = Signal()
    failed = Signal(str)
    finished = Signal()

    def __init__(
        self,
        coordinator: Any,
        *,
        tree_id: str | None,
        study_kwargs: Mapping[str, Any],
        depth: int,
        cancel_event: threading.Event,
    ) -> None:
        super().__init__()
        self._coordinator = coordinator
        self._tree_id = tree_id
        self._study_kwargs = dict(study_kwargs)
        self._depth = int(depth)
        self._cancel_event = cancel_event

    def run(self) -> None:
        def _on_progress(done: int, total: int, predictor: str) -> None:
            self.progress.emit(int(done), int(total), str(predictor))

        def _is_cancelled() -> bool:
            return self._cancel_event.is_set()

        try:
            if _is_cancelled():
                self.cancelled.emit()
                return
            if hasattr(self._coordinator, "run_project_univariate_study"):
                rows, meta = self._coordinator.run_project_univariate_study(
                    **self._study_kwargs,
                    progress_callback=_on_progress,
                    cancel_check=_is_cancelled,
                )
            elif hasattr(self._coordinator, "get_univariate_rows"):
                rows, meta = self._coordinator.get_univariate_rows(
                    self._tree_id, max_depth=self._depth
                )
            else:
                raw = self._coordinator.get_univariate_trees(
                    self._tree_id, max_depth=self._depth
                )
                rows, meta = raw, None

            if _is_cancelled():
                self.cancelled.emit()
                return
            self.succeeded.emit(rows, meta)
        except Exception as exc:  # noqa: BLE001
            if (
                self._cancel_event.is_set()
                or type(exc).__name__ == "UnivariateCancelledError"
            ):
                self.cancelled.emit()
            else:
                self.failed.emit(str(exc))
        finally:
            self.finished.emit()


class UnivariateDialog(QMainWindow):
    """Standalone non-modal Layer L2 Univariate Screening Studio (DEC-56..61)."""

    open_trees_requested = Signal(object)
    export_features_requested = Signal(object)
    window_closed = Signal()

    def __init__(
        self,
        coordinator: Any | None = None,
        *,
        tree_id: str | None = None,
        stamp: GovernanceStamp | None = None,
        rows: Sequence[UnivariateRowDTO | Mapping[str, object]] | None = None,
        eval_meta: Mapping[str, object] | None = None,
        max_depth: int = 3,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._tree_id = tree_id
        self._stamp = self._resolve_stamp(stamp)
        self._theme = theme if theme in available_themes() else _DEFAULT_THEME
        self._rows: tuple[UnivariateRowDTO, ...] = ()
        self._rows_by_predictor: dict[str, UnivariateRowDTO] = {}
        self._eval_meta: dict[str, object] = dict(eval_meta) if eval_meta else {}
        self._inspected_predictor: str | None = None
        self._current_full_rule_text: str = ""
        self._target_class_info: list[dict[str, object]] = []
        self._candidate_entries: list[tuple[str, str]] = []
        self._updating_table = False
        self._updating_candidates = False
        self._updating_class_labels = False
        self._user_edited_class_labels = False
        self._target_has_existing_labels = False
        self._top_n_active = False
        self._top_n_limit: int | None = None
        self._syncing_config_dock = False
        self._bus_connected = False
        self._worker_thread: QThread | None = None
        self._worker: _UnivariateStudyWorker | None = None
        self._cancel_event: threading.Event | None = None
        self._screening_running: bool = False
        self._progress_history: list[tuple[int, int, str]] = []

        self.setObjectName("univariateDialogV2")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1280, 760)
        self.setMinimumSize(960, 580)

        self._build_ui(max_depth=max_depth)
        self._refresh_icons()

        if rows is not None:
            self.set_data(rows, eval_meta=eval_meta)
        elif coordinator is not None:
            self._init_from_coordinator()
        else:
            self.set_data((), eval_meta=eval_meta)

        self.retranslate_ui()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _resolve_stamp(self, stamp: GovernanceStamp | None) -> GovernanceStamp:
        if stamp is not None:
            return stamp
        if self._coordinator is not None:
            if (
                hasattr(self._coordinator, "has_project_univariate_study")
                and self._coordinator.has_project_univariate_study()
                and hasattr(self._coordinator, "get_project_univariate_stamp")
            ):
                try:
                    return self._coordinator.get_project_univariate_stamp()
                except (KeyError, ValueError, RuntimeError):
                    pass
            if hasattr(self._coordinator, "get_governance_stamp"):
                try:
                    return self._coordinator.get_governance_stamp(self._tree_id)
                except (KeyError, ValueError, RuntimeError):
                    pass
        return GovernanceStamp.from_summary_fields(
            governance_mode="BANKING",
            params_fingerprint="",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )

    # --- Public read-only accessors ---------------------------------------

    @property
    def table(self) -> QTableWidget:
        """Return the master univariate metrics QTableWidget."""
        return self._table

    @property
    def inspector_tabs(self) -> QTabWidget:
        """Return the right-pane 2-tab inspector QTabWidget."""
        return self._inspector_tabs

    @property
    def inspector_bins_table(self) -> QTableWidget:
        """Return the right-pane Bins / Leaves QTableWidget."""
        return self._bins_table

    @property
    def inspector_rule_preview(self) -> QPlainTextEdit:
        """Return the right-pane Rule Preview QPlainTextEdit."""
        return self._rule_preview

    @property
    def candidate_list(self) -> QListWidget:
        """Return the pre-screening candidate predictors QListWidget."""
        return self._cand_list

    @property
    def class_labels_table(self) -> QTableWidget:
        """Return the compact Value | Label QTableWidget for all target classes."""
        return self._tbl_class_labels

    @property
    def config_dock(self) -> QDockWidget:
        """Return the collapsible left configuration QDockWidget."""
        return self._config_dock

    @property
    def rows(self) -> tuple[UnivariateRowDTO, ...]:
        """Return the full loaded UnivariateRowDTO sequence."""
        return self._rows

    @property
    def eval_meta(self) -> dict[str, object]:
        """Return a shallow copy of the active evaluation metadata."""
        return dict(self._eval_meta)

    @property
    def inspected_predictor(self) -> str | None:
        """Return the predictor currently displayed in the right inspector."""
        return self._inspected_predictor

    @property
    def current_theme(self) -> str:
        """Return the active theme name applied to this studio window."""
        return self._theme

    def active_metric(self) -> str:
        """Return active screening metric identifier ('gini' or 'ks')."""
        val = str(self._combo_metric.currentData() or "gini").strip().lower()
        return "ks" if val == "ks" else "gini"

    def _metric_value(self, dto: UnivariateRowDTO) -> float:
        return float(dto.ks) if self.active_metric() == "ks" else float(dto.gini)

    def _on_metric_changed(self) -> None:
        self._update_kpi_metric_caption()
        self._update_kpi_strip()
        if self._table.rowCount() > 0:
            sort_col = _COL_KS if self.active_metric() == "ks" else _COL_GINI
            self._table.horizontalHeader().setSortIndicator(
                sort_col, Qt.SortOrder.DescendingOrder
            )
            self._table.sortItems(sort_col, Qt.SortOrder.DescendingOrder)
        self._apply_filters()
        if self._top_n_active and self._table.rowCount() > 0:
            self.select_top_n(
                self._top_n_limit
                if self._top_n_limit is not None
                else int(self._spin_top_n.value())
            )

    def _update_kpi_metric_caption(self) -> None:
        key = "uni_kpi_best_ks" if self.active_metric() == "ks" else "uni_kpi_best_gini"
        self._lbl_kpi_gini_cap.setText(f"{tr(key)}:")

    def current_max_depth(self) -> int:
        """Return the active Max depth spinbox value."""
        return int(self._spin_depth.value())

    def selected_target_class(self) -> object | None:
        """Return the currently selected class of interest, or None."""
        idx = self._combo_target_class.currentIndex()
        if idx < 0:
            return None
        return self._combo_target_class.itemData(idx)

    def class_labels_map(self) -> dict[object, str]:
        """Return the full class value -> human label mapping from #tblUniClassLabels."""
        out: dict[object, str] = {}
        for row_idx in range(self._tbl_class_labels.rowCount()):
            val_item = self._tbl_class_labels.item(row_idx, 0)
            lbl_item = self._tbl_class_labels.item(row_idx, 1)
            if val_item is None:
                continue
            raw_val = val_item.data(Qt.ItemDataRole.UserRole)
            val = val_item.text() if raw_val is None else raw_val
            lbl_txt = lbl_item.text().strip() if lbl_item is not None else ""
            out[val] = lbl_txt if lbl_txt else str(val)
        return out

    def set_class_label(self, class_value: object, label: str) -> bool:
        """Programmatically set the editable label for ``class_value`` in #tblUniClassLabels."""
        for row_idx in range(self._tbl_class_labels.rowCount()):
            val_item = self._tbl_class_labels.item(row_idx, 0)
            lbl_item = self._tbl_class_labels.item(row_idx, 1)
            if val_item is None or lbl_item is None:
                continue
            raw_val = val_item.data(Qt.ItemDataRole.UserRole)
            if raw_val == class_value or str(raw_val) == str(class_value):
                lbl_item.setText(str(label))
                return True
        return False

    def target_label_text(self) -> str:
        """Return the trimmed label of the currently selected Event / Interest class."""
        sel_val = self.selected_target_class()
        if sel_val is None:
            return ""
        labels = self.class_labels_map()
        if sel_val in labels:
            return labels[sel_val].strip()
        for k, v in labels.items():
            if str(k) == str(sel_val):
                return v.strip()
        return ""

    def is_majority_warning_visible(self) -> bool:
        """Return True when the MRM amber majority-class warning banner is shown."""
        return not self._majority_banner.isHidden()

    def is_rule_mrm_header_visible(self) -> bool:
        """Return True when the rule preview displays the full MRM header."""
        return self._btn_rule_mrm.isChecked()

    def set_rule_mrm_header_visible(self, show_header: bool) -> None:
        """Toggle rule preview between Clean rule (False) and MRM header (True)."""
        if show_header:
            self._btn_rule_mrm.setChecked(True)
        else:
            self._btn_rule_clean.setChecked(True)
        self._render_inspector_rule_text()

    def _selected_target_col(self) -> str:
        """Return the explicitly selected target column name, or '' for placeholder."""
        return str(self._combo_target.currentData() or "").strip()

    def selected_engine(self) -> str:
        """Return the explicitly selected engine code, or '' for placeholder."""
        return str(self._combo_engine.currentData() or "").strip()

    def select_engine(self, engine_code: str) -> bool:
        """Programmatically select a modeling engine code in ``_combo_engine``."""
        norm = str(engine_code or "").strip().upper()
        idx = self._combo_engine.findData(norm)
        if idx >= 0:
            self._combo_engine.setCurrentIndex(idx)
            return True
        return False

    def _on_engine_changed(self) -> None:
        self._update_candidate_counter()
        self._update_study_summary_label()

    def _active_governance_mode(self) -> str:
        """Return active governance mode normalized to BANKING, RESEARCH, or CUSTOM."""
        raw = str(
            self._combo_governance.currentData()
            or self._eval_meta.get("governance_mode")
            or self._stamp.governance_mode
            or "BANKING"
        ).strip().upper()
        return raw if raw in ("BANKING", "RESEARCH", "CUSTOM") else "BANKING"

    def current_study_config(self) -> dict[str, object]:
        """Return the active study configuration including all class labels, MRM params, and candidates."""
        selected_cands = self.selected_candidate_predictors()
        cls_labels = self.class_labels_map()
        return {
            "target_col": self._selected_target_col(),
            "target_class": self.selected_target_class(),
            "target_label": self.target_label_text() or None,
            "class_labels": cls_labels if cls_labels else None,
            "predictors": selected_cands if selected_cands else None,
            "method": self.selected_engine(),
            "max_depth": int(self._spin_depth.value()),
            "validation_scheme": str(
                self._combo_validation.currentData() or "holdout"
            ),
            "train_frac": round(int(self._spin_train_pct.value()) / 100.0, 4),
            "cv_k": int(self._spin_cv_k.value()),
            "seed": int(self._spin_seed.value()),
            "min_child_size": int(self._spin_min_child_size.value()),
            "governance_mode": str(
                self._combo_governance.currentData() or "BANKING"
            ),
        }

    def is_screening_running(self) -> bool:
        """Return True while a background univariate screening QThread is active."""
        return self._screening_running

    def is_more_parameters_expanded(self) -> bool:
        """Return True when the Parameters tab controls are accessible (always visible)."""
        return True

    def set_more_parameters_expanded(self, expanded: bool) -> None:
        """Select the Parameters tab when expanded is requested."""
        if expanded:
            self._config_tabs.setCurrentIndex(1)

    def cancel_screening(self) -> None:
        """Request cooperative cancellation of the active background screening run."""
        if self._cancel_event is not None and not self._cancel_event.is_set():
            self._cancel_event.set()
            self._btn_cancel.setEnabled(False)
            self._show_inline_status(tr("uni_status_cancelling"))

    def wait_for_screening(self, timeout_ms: int = 30000) -> bool:
        """Pump Qt events until any active background screening completes cleanly."""
        deadline = time.monotonic() + (max(0, int(timeout_ms)) / 1000.0)
        while self._screening_running:
            QApplication.processEvents()
            if not self._screening_running:
                break
            if time.monotonic() >= deadline:
                return False
            QThread.msleep(5)
        QApplication.processEvents()
        return True

    # --- UI construction --------------------------------------------------

    def _build_ui(self, *, max_depth: int) -> None:
        self._build_left_config_dock(max_depth=max_depth)
        self._build_central_studio()
        self._build_status_bar()
        self.resizeDocks([self._config_dock], [275], Qt.Orientation.Horizontal)

    def _build_left_config_dock(self, *, max_depth: int) -> None:
        self._config_dock = QDockWidget(self)
        self._config_dock.setObjectName("dockUniConfig")
        self._config_dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea)
        self._config_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self._config_dock.setMinimumWidth(260)
        self._config_dock.setMaximumWidth(520)

        self._dock_config_title = QLabel(self._config_dock)
        self._dock_config_title.setObjectName("dockHeaderTitle")
        self._dock_config_title.setTextFormat(Qt.TextFormat.PlainText)
        self._config_dock.setTitleBarWidget(self._dock_config_title)

        cfg_frame = QFrame(self._config_dock)
        cfg_frame.setObjectName("univariateConfigPanel")
        cfg_lay = QVBoxLayout(cfg_frame)
        cfg_lay.setContentsMargins(8, 6, 8, 8)
        cfg_lay.setSpacing(8)

        # Understated 2-tab configuration drawer: Variables | Parameters (DEC-81 Pass 4)
        self._config_tabs = QTabWidget(cfg_frame)
        self._config_tabs.setObjectName("uniConfigTabs")
        self._config_tabs.setDocumentMode(True)

        # --- Tab 1: Variables (Target, Class Labels, Candidate Predictors) ---
        tab_vars = QWidget(self._config_tabs)
        tab_vars.setObjectName("uniTabVariables")
        vars_lay = QVBoxLayout(tab_vars)
        vars_lay.setContentsMargins(2, 8, 2, 4)
        vars_lay.setSpacing(7)

        self._lbl_sec_target = QLabel(tab_vars)
        self._lbl_sec_target.setProperty("role", "accent")
        vars_lay.addWidget(self._lbl_sec_target)

        tgt_grid = QGridLayout()
        tgt_grid.setContentsMargins(0, 0, 0, 0)
        tgt_grid.setHorizontalSpacing(6)
        tgt_grid.setVerticalSpacing(6)
        tgt_grid.setColumnStretch(0, 0)
        tgt_grid.setColumnStretch(1, 1)

        self._lbl_target = QLabel(tab_vars)
        self._combo_target = QComboBox(tab_vars)
        self._combo_target.setObjectName("comboUniTarget")
        self._combo_target.currentIndexChanged.connect(self._on_target_changed)

        self._lbl_target_class = QLabel(tab_vars)
        self._combo_target_class = QComboBox(tab_vars)
        self._combo_target_class.setObjectName("uniTargetClassCombo")
        self._combo_target_class.currentIndexChanged.connect(
            self._on_target_class_changed
        )

        tgt_grid.addWidget(self._lbl_target, 0, 0)
        tgt_grid.addWidget(self._combo_target, 0, 1)
        tgt_grid.addWidget(self._lbl_target_class, 1, 0)
        tgt_grid.addWidget(self._combo_target_class, 1, 1)
        vars_lay.addLayout(tgt_grid)

        self._lbl_class_labels = QLabel(tab_vars)
        self._lbl_class_labels.setProperty("role", "secondary")
        vars_lay.addWidget(self._lbl_class_labels)

        self._tbl_class_labels = QTableWidget(0, 2, tab_vars)
        self._tbl_class_labels.setObjectName("tblUniClassLabels")
        self._tbl_class_labels.verticalHeader().setVisible(False)
        self._tbl_class_labels.verticalHeader().setDefaultSectionSize(28)
        self._tbl_class_labels.setAlternatingRowColors(True)
        self._tbl_class_labels.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._tbl_class_labels.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._tbl_class_labels.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        cls_hdr = self._tbl_class_labels.horizontalHeader()
        cls_hdr.setMinimumSectionSize(54)
        cls_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        cls_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        cls_hdr.setStretchLastSection(True)
        self._tbl_class_labels.itemChanged.connect(self._on_class_label_item_changed)
        self._adjust_class_labels_table_height()
        vars_lay.addWidget(self._tbl_class_labels)

        self._majority_banner = QFrame(tab_vars)
        self._majority_banner.setObjectName("univariateMajorityWarning")
        self._majority_banner.setProperty("severity", "warn")
        maj_lay = QHBoxLayout(self._majority_banner)
        maj_lay.setContentsMargins(8, 5, 8, 5)
        maj_lay.setSpacing(6)
        self._lbl_maj_icon = QLabel(self._majority_banner)
        self._lbl_maj_icon.setFixedSize(16, 16)
        self._lbl_majority_msg = QLabel(self._majority_banner)
        self._lbl_majority_msg.setObjectName("univariateMajorityWarningLabel")
        self._lbl_majority_msg.setWordWrap(True)
        maj_lay.addWidget(self._lbl_maj_icon, 0, Qt.AlignmentFlag.AlignTop)
        maj_lay.addWidget(self._lbl_majority_msg, 1)
        self._majority_banner.setVisible(False)
        vars_lay.addWidget(self._majority_banner)

        cand_hdr = QHBoxLayout()
        cand_hdr.setContentsMargins(0, 4, 0, 0)
        cand_hdr.setSpacing(6)
        self._lbl_sec_candidates = QLabel(tab_vars)
        self._lbl_sec_candidates.setProperty("role", "accent")
        self._lbl_cand_count = QLabel(tab_vars)
        self._lbl_cand_count.setObjectName("lblUniCandCount")
        self._lbl_cand_count.setProperty("role", "secondary")
        cand_hdr.addWidget(self._lbl_sec_candidates, 1)
        cand_hdr.addWidget(self._lbl_cand_count, 0)
        vars_lay.addLayout(cand_hdr)

        self._edt_cand_search = QLineEdit(tab_vars)
        self._edt_cand_search.setObjectName("uniCandSearch")
        self._edt_cand_search.setClearButtonEnabled(True)
        self._edt_cand_search.textChanged.connect(self._filter_candidate_list)
        vars_lay.addWidget(self._edt_cand_search)

        cand_btns = QHBoxLayout()
        cand_btns.setContentsMargins(0, 0, 0, 0)
        cand_btns.setSpacing(4)
        self._btn_cand_all = QPushButton(tab_vars)
        self._btn_cand_all.setObjectName("btnUniCandAll")
        self._btn_cand_all.clicked.connect(self.select_all_candidates)

        self._btn_cand_none = QPushButton(tab_vars)
        self._btn_cand_none.setObjectName("btnUniCandNone")
        self._btn_cand_none.clicked.connect(self.select_no_candidates)

        cand_btns.addWidget(self._btn_cand_all, 1)
        cand_btns.addWidget(self._btn_cand_none, 1)
        vars_lay.addLayout(cand_btns)

        self._cand_list = QListWidget(tab_vars)
        self._cand_list.setObjectName("uniCandidateList")
        self._cand_list.setMinimumHeight(140)
        self._cand_list.setUniformItemSizes(True)
        self._cand_list.setIconSize(QSize(14, 14))
        self._cand_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._cand_check_delegate = _CrispCheckDelegate(
            theme=self._theme, parent=self._cand_list
        )
        self._cand_list.setItemDelegate(self._cand_check_delegate)
        self._cand_list.itemChanged.connect(self._on_candidate_item_changed)
        self._cand_list.setEnabled(False)
        self._edt_cand_search.setEnabled(False)
        self._btn_cand_all.setEnabled(False)
        self._btn_cand_none.setEnabled(False)
        vars_lay.addWidget(self._cand_list, 1)

        # --- Tab 2: Parameters (Engine, Validation, Governance & Stopping) ---
        tab_params = QWidget(self._config_tabs)
        tab_params.setObjectName("uniTabParameters")
        params_lay = QVBoxLayout(tab_params)
        params_lay.setContentsMargins(2, 10, 2, 6)
        params_lay.setSpacing(10)

        self._params_form = QFormLayout()
        self._params_form.setContentsMargins(0, 0, 0, 0)
        self._params_form.setHorizontalSpacing(8)
        self._params_form.setVerticalSpacing(8)
        self._params_form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )

        self._lbl_engine = QLabel(tab_params)
        self._combo_engine = QComboBox(tab_params)
        self._combo_engine.setObjectName("uniEngineCombo")
        self._combo_engine.addItem(tr("uni_engine_placeholder"), "")
        for code, label in _ENGINES:
            self._combo_engine.addItem(label, code)
        self._combo_engine.setCurrentIndex(0)  # Explicit MRM choice (DEC-81)
        self._combo_engine.currentIndexChanged.connect(self._on_engine_changed)

        self._lbl_depth = QLabel(tab_params)
        self._spin_depth = QSpinBox(tab_params)
        self._spin_depth.setObjectName("univariateDepthSpin")
        self._spin_depth.setLocale(QLocale.c())
        self._spin_depth.setRange(1, 6)
        self._spin_depth.setValue(max(1, min(6, int(max_depth))))

        self._lbl_validation = QLabel(tab_params)
        self._combo_validation = QComboBox(tab_params)
        self._combo_validation.setObjectName("uniValidationCombo")
        for code, _key in _VALIDATIONS:
            self._combo_validation.addItem("", code)
        self._combo_validation.currentIndexChanged.connect(
            self._on_validation_changed
        )

        self._lbl_train_pct = QLabel(tab_params)
        self._spin_train_pct = QSpinBox(tab_params)
        self._spin_train_pct.setObjectName("spinUniTrainPct")
        self._spin_train_pct.setLocale(QLocale.c())
        self._spin_train_pct.setRange(50, 90)
        self._spin_train_pct.setSingleStep(5)
        self._spin_train_pct.setSuffix("%")
        self._spin_train_pct.setValue(70)
        self._spin_train_pct.valueChanged.connect(self._refresh_validation_combo_labels)

        self._lbl_cv_k = QLabel(tab_params)
        self._spin_cv_k = QSpinBox(tab_params)
        self._spin_cv_k.setObjectName("spinUniCvFolds")
        self._spin_cv_k.setLocale(QLocale.c())
        self._spin_cv_k.setRange(3, 10)
        self._spin_cv_k.setValue(5)
        self._spin_cv_k.valueChanged.connect(self._refresh_validation_combo_labels)

        self._lbl_governance = QLabel(tab_params)
        self._combo_governance = QComboBox(tab_params)
        self._combo_governance.setObjectName("uniGovernanceCombo")
        for mode in _GOVERNANCE_MODES:
            self._combo_governance.addItem(mode, mode)
        init_gov = str(self._stamp.governance_mode or "BANKING").strip().upper()
        init_gov_idx = self._combo_governance.findData(init_gov)
        if init_gov_idx < 0 and init_gov == "CUSTOM":
            self._combo_governance.addItem("CUSTOM", "CUSTOM")
            init_gov_idx = self._combo_governance.findData("CUSTOM")
        if init_gov_idx >= 0:
            self._combo_governance.setCurrentIndex(init_gov_idx)
        self._combo_governance.currentIndexChanged.connect(self._on_governance_changed)

        self._params_form.addRow(self._lbl_engine, self._combo_engine)
        self._params_form.addRow(self._lbl_depth, self._spin_depth)
        self._params_form.addRow(self._lbl_validation, self._combo_validation)
        self._params_form.addRow(self._lbl_train_pct, self._spin_train_pct)
        self._params_form.addRow(self._lbl_cv_k, self._spin_cv_k)
        self._params_form.addRow(self._lbl_governance, self._combo_governance)
        params_lay.addLayout(self._params_form)

        # Subtle horizontal divider before stopping & reproducibility parameters
        self._params_divider = QFrame(tab_params)
        self._params_divider.setObjectName("uniParamsDivider")
        self._params_divider.setProperty("barDivider", True)
        self._params_divider.setFixedHeight(1)
        params_lay.addWidget(self._params_divider)

        stop_form = QFormLayout()
        stop_form.setContentsMargins(0, 0, 0, 0)
        stop_form.setHorizontalSpacing(8)
        stop_form.setVerticalSpacing(8)
        stop_form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )

        self._lbl_min_child_size = QLabel(tab_params)
        self._spin_min_child_size = QSpinBox(tab_params)
        self._spin_min_child_size.setObjectName("spinUniMinChildSize")
        self._spin_min_child_size.setLocale(QLocale.c())
        self._spin_min_child_size.setRange(1, 100000)
        self._spin_min_child_size.setValue(50)

        self._lbl_seed = QLabel(tab_params)
        self._spin_seed = QSpinBox(tab_params)
        self._spin_seed.setObjectName("spinUniSeed")
        self._spin_seed.setLocale(QLocale.c())
        self._spin_seed.setRange(0, 999999)
        self._spin_seed.setValue(42)

        stop_form.addRow(self._lbl_min_child_size, self._spin_min_child_size)
        stop_form.addRow(self._lbl_seed, self._spin_seed)
        params_lay.addLayout(stop_form)
        params_lay.addStretch(1)

        self._config_tabs.addTab(tab_vars, "")
        self._config_tabs.addTab(tab_params, "")
        cfg_lay.addWidget(self._config_tabs, 1)
        self._sync_validation_param_states()

        # Fixed minimalist Run Footer (always visible below the 2 tabs)
        self._lbl_run_hint = QLabel(cfg_frame)
        self._lbl_run_hint.setObjectName("lblUniRunHint")
        self._lbl_run_hint.setProperty("role", "secondary")
        self._lbl_run_hint.setWordWrap(True)
        self._lbl_run_hint.setVisible(False)
        cfg_lay.addWidget(self._lbl_run_hint)

        run_row = QHBoxLayout()
        run_row.setContentsMargins(0, 0, 0, 0)
        run_row.setSpacing(6)
        self._btn_refresh = QPushButton(cfg_frame)
        self._btn_refresh.setObjectName("btnRefreshUnivariate")
        self._btn_refresh.setProperty("primary", True)
        self._btn_refresh.setMinimumHeight(32)
        self._btn_refresh.setEnabled(self._coordinator is not None)
        self._btn_refresh.clicked.connect(self._load_from_coordinator)

        self._btn_cancel = QPushButton(cfg_frame)
        self._btn_cancel.setObjectName("btnCancelUnivariate")
        self._btn_cancel.setMinimumHeight(32)
        self._btn_cancel.setEnabled(False)
        self._btn_cancel.clicked.connect(self.cancel_screening)

        run_row.addWidget(self._btn_refresh, 1)
        run_row.addWidget(self._btn_cancel, 0)
        cfg_lay.addLayout(run_row)

        self._config_dock.setWidget(cfg_frame)
        self._config_dock.visibilityChanged.connect(self._on_config_dock_visibility)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self._config_dock)

    def _make_kpi_pair(
        self, parent: QWidget, value_obj_name: str
    ) -> tuple[QLabel, QLabel]:
        cap = QLabel(parent)
        cap.setProperty("role", "secondary")
        val = QLabel("0", parent)
        val.setObjectName(value_obj_name)
        val.setProperty("numeric", True)
        return cap, val

    def _make_kpi_divider(self, parent: QWidget) -> QFrame:
        div = QFrame(parent)
        div.setProperty("kpiDivider", True)
        div.setFixedSize(1, 14)
        return div

    def _build_central_studio(self) -> None:
        central = QWidget(self)
        central.setObjectName("uniCentralWidget")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(7)

        # Row 1: Compact Header + Study Summary + Right-Aligned Flat KPI Metrics (DEC-64)
        top_bar = QFrame(central)
        top_bar.setObjectName("uniTopBar")
        top_row = QHBoxLayout(top_bar)
        top_row.setContentsMargins(8, 4, 8, 4)
        top_row.setSpacing(8)

        self._btn_toggle_config = QPushButton(top_bar)
        self._btn_toggle_config.setObjectName("btnUniToggleConfig")
        self._btn_toggle_config.setCheckable(True)
        self._btn_toggle_config.setChecked(True)
        self._btn_toggle_config.toggled.connect(self._on_toggle_config_clicked)

        self._lbl_study_summary = QLabel(top_bar)
        self._lbl_study_summary.setObjectName("lblUniStudySummary")
        self._lbl_study_summary.setProperty("role", "secondary")

        self._kpi_strip = QFrame(top_bar)
        self._kpi_strip.setObjectName("univariateKpiStrip")
        kpi_row = QHBoxLayout(self._kpi_strip)
        kpi_row.setContentsMargins(0, 0, 0, 0)
        kpi_row.setSpacing(5)

        self._lbl_kpi_eval_cap, self._lbl_kpi_eval_val = self._make_kpi_pair(
            self._kpi_strip, "lblKpiEvaluatedVal"
        )
        self._lbl_kpi_splits_cap, self._lbl_kpi_splits_val = self._make_kpi_pair(
            self._kpi_strip, "lblKpiSplitsVal"
        )
        self._lbl_kpi_mono_cap, self._lbl_kpi_mono_val = self._make_kpi_pair(
            self._kpi_strip, "lblKpiMonotonicVal"
        )
        self._lbl_kpi_gini_cap, self._lbl_kpi_gini_val = self._make_kpi_pair(
            self._kpi_strip, "lblKpiBestGiniVal"
        )
        kpi_pairs = (
            (self._lbl_kpi_eval_cap, self._lbl_kpi_eval_val),
            (self._lbl_kpi_splits_cap, self._lbl_kpi_splits_val),
            (self._lbl_kpi_mono_cap, self._lbl_kpi_mono_val),
            (self._lbl_kpi_gini_cap, self._lbl_kpi_gini_val),
        )
        for idx, (cap, val) in enumerate(kpi_pairs):
            if idx > 0:
                kpi_row.addSpacing(3)
                kpi_row.addWidget(self._make_kpi_divider(self._kpi_strip), 0)
                kpi_row.addSpacing(3)
            kpi_row.addWidget(cap, 0)
            kpi_row.addWidget(val, 0)

        top_row.addWidget(self._btn_toggle_config, 0)
        top_row.addWidget(self._lbl_study_summary, 1)
        top_row.addWidget(self._kpi_strip, 0)
        layout.addWidget(top_bar)

        # Row 2: Responsive Two-Row Filter | Selection Bar (DEC-64 / DEC-79)
        flt_bar = QFrame(central)
        flt_bar.setObjectName("uniFilterBar")
        flt_outer = QVBoxLayout(flt_bar)
        flt_outer.setContentsMargins(8, 4, 8, 4)
        flt_outer.setSpacing(4)

        flt_row_top = QHBoxLayout()
        flt_row_top.setContentsMargins(0, 0, 0, 0)
        flt_row_top.setSpacing(6)

        self._lbl_filter_group = QLabel(flt_bar)
        self._lbl_filter_group.setObjectName("lblUniFilterGroup")
        self._lbl_filter_group.setProperty("role", "secondary")

        self._edt_search = QLineEdit(flt_bar)
        self._edt_search.setObjectName("uniFilterSearch")
        self._edt_search.setClearButtonEnabled(True)
        self._edt_search.setMinimumWidth(120)
        self._edt_search.setMaximumWidth(210)
        self._edt_search.textChanged.connect(self._apply_filters)

        self._chk_leaves_ge2 = QPushButton(flt_bar)
        self._chk_leaves_ge2.setObjectName("chkUniLeavesGe2")
        self._chk_leaves_ge2.setCheckable(True)
        self._chk_leaves_ge2.setProperty("filterChip", True)
        self._chk_leaves_ge2.toggled.connect(self._apply_filters)

        self._chk_monotonic_only = QPushButton(flt_bar)
        self._chk_monotonic_only.setObjectName("chkUniMonotonicOnly")
        self._chk_monotonic_only.setCheckable(True)
        self._chk_monotonic_only.setProperty("filterChip", True)
        self._chk_monotonic_only.toggled.connect(self._apply_filters)

        # Compact metric selector (Gini / KS) + >= + threshold spinbox (DEC-80)
        self._combo_metric = QComboBox(flt_bar)
        self._combo_metric.setObjectName("comboUniMetric")
        self._combo_metric.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        self._combo_metric.addItem("Gini", "gini")
        self._combo_metric.addItem("KS", "ks")
        self._combo_metric.currentIndexChanged.connect(self._on_metric_changed)

        self._lbl_min_gini = QLabel("≥", flt_bar)
        self._spin_min_gini = QDoubleSpinBox(flt_bar)
        self._spin_min_gini.setObjectName("spinUniMinGini")
        self._spin_min_gini.setLocale(QLocale.c())
        self._spin_min_gini.setDecimals(2)
        self._spin_min_gini.setRange(0.0, 1.0)
        self._spin_min_gini.setSingleStep(0.05)
        self._spin_min_gini.setValue(0.0)
        self._spin_min_gini.setFixedWidth(64)
        self._spin_min_gini.valueChanged.connect(self._apply_filters)

        self._lbl_type_filter = QLabel(flt_bar)
        self._combo_type_filter = QComboBox(flt_bar)
        self._combo_type_filter.setObjectName("comboUniTypeFilter")
        self._combo_type_filter.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        for code, _key in _TYPE_FILTERS:
            self._combo_type_filter.addItem("", code)
        self._combo_type_filter.currentIndexChanged.connect(self._apply_filters)

        flt_row_top.addWidget(self._lbl_filter_group)
        flt_row_top.addWidget(self._edt_search)
        flt_row_top.addWidget(self._chk_leaves_ge2)
        flt_row_top.addWidget(self._chk_monotonic_only)
        flt_row_top.addWidget(self._combo_metric)
        flt_row_top.addWidget(self._lbl_min_gini)
        flt_row_top.addWidget(self._spin_min_gini)
        flt_row_top.addWidget(self._lbl_type_filter)
        flt_row_top.addWidget(self._combo_type_filter)
        flt_row_top.addStretch(1)
        flt_outer.addLayout(flt_row_top)

        flt_row_bot = QHBoxLayout()
        flt_row_bot.setContentsMargins(0, 0, 0, 0)
        flt_row_bot.setSpacing(6)

        self._bar_divider = QFrame(flt_bar)
        self._bar_divider.setObjectName("uniBarDivider")
        self._bar_divider.setProperty("barDivider", True)
        self._bar_divider.setFixedHeight(1)
        flt_outer.addWidget(self._bar_divider)

        self._lbl_select_group = QLabel(flt_bar)
        self._lbl_select_group.setObjectName("lblUniSelectGroup")
        self._lbl_select_group.setProperty("role", "secondary")

        self._btn_select_top_n = QPushButton(flt_bar)
        self._btn_select_top_n.setObjectName("btnUniSelectTopN")
        self._btn_select_top_n.setProperty("filterChip", True)
        self._btn_select_top_n.clicked.connect(self._on_select_top_n)

        self._spin_top_n = QSpinBox(flt_bar)
        self._spin_top_n.setObjectName("spinUniTopN")
        self._spin_top_n.setLocale(QLocale.c())
        self._spin_top_n.setRange(1, 999)
        self._spin_top_n.setValue(5)
        self._spin_top_n.setMinimumWidth(54)

        self._btn_select_all = QPushButton(flt_bar)
        self._btn_select_all.setObjectName("btnUniSelectAll")
        self._btn_select_all.clicked.connect(self.select_all)

        self._btn_select_none = QPushButton(flt_bar)
        self._btn_select_none.setObjectName("btnUniSelectNone")
        self._btn_select_none.clicked.connect(self.select_none)

        self._lbl_selected_count = QLabel(flt_bar)
        self._lbl_selected_count.setObjectName("univariateSelectedCountLabel")
        self._lbl_selected_count.setProperty("role", "secondary")

        flt_row_bot.addWidget(self._lbl_select_group)
        flt_row_bot.addWidget(self._btn_select_top_n)
        flt_row_bot.addWidget(self._spin_top_n)
        flt_row_bot.addWidget(self._btn_select_all)
        flt_row_bot.addWidget(self._btn_select_none)
        flt_row_bot.addStretch(1)
        flt_row_bot.addWidget(self._lbl_selected_count)
        flt_outer.addLayout(flt_row_bot)
        layout.addWidget(flt_bar)

        # Evaluation & Warning Banners
        self._eval_banner = QFrame(central)
        self._eval_banner.setObjectName("univariateEvalBanner")
        self._eval_banner.setProperty("severity", "ok")
        eval_lay = QHBoxLayout(self._eval_banner)
        eval_lay.setContentsMargins(8, 4, 8, 4)
        self._lbl_eval_banner = QLabel(self._eval_banner)
        self._lbl_eval_banner.setObjectName("univariateEvalBannerLabel")
        self._lbl_eval_banner.setWordWrap(True)
        eval_lay.addWidget(self._lbl_eval_banner, 1)
        self._eval_banner.setVisible(False)
        layout.addWidget(self._eval_banner)

        self._in_sample_banner = QFrame(central)
        self._in_sample_banner.setObjectName("univariateInSampleBanner")
        self._in_sample_banner.setProperty("severity", "warn")
        warn_lay = QHBoxLayout(self._in_sample_banner)
        warn_lay.setContentsMargins(8, 4, 8, 4)
        warn_lay.setSpacing(6)
        self._lbl_warn_icon = QLabel(self._in_sample_banner)
        self._lbl_warn_icon.setFixedSize(16, 16)
        self._lbl_in_sample_msg = QLabel(self._in_sample_banner)
        self._lbl_in_sample_msg.setObjectName("univariateInSampleLabel")
        self._lbl_in_sample_msg.setWordWrap(True)
        warn_lay.addWidget(self._lbl_warn_icon, 0)
        warn_lay.addWidget(self._lbl_in_sample_msg, 1)
        self._in_sample_banner.setVisible(False)
        layout.addWidget(self._in_sample_banner)

        self._lbl_error = QLabel(central)
        self._lbl_error.setObjectName("univariateErrorLabel")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        # Master-Detail Horizontal QSplitter
        self._splitter = QSplitter(Qt.Orientation.Horizontal, central)
        self._splitter.setObjectName("uniMasterDetailSplitter")
        self._splitter.setChildrenCollapsible(False)

        # Master Screening Table Pane
        left_pane = QWidget(self._splitter)
        left_lay = QVBoxLayout(left_pane)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(4)

        self._lbl_empty = QLabel(left_pane)
        self._lbl_empty.setObjectName("univariateEmptyLabel")
        self._lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_empty.setWordWrap(True)
        self._lbl_empty.setVisible(False)
        left_lay.addWidget(self._lbl_empty, 1)

        self._table = QTableWidget(0, len(_HEADERS), left_pane)
        self._table.setObjectName("univariateTableV2")
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        for col in range(len(_HEADERS) - 1):
            resize_mode = (
                QHeaderView.ResizeMode.Interactive
                if col == _COL_MONOTONICITY
                else QHeaderView.ResizeMode.ResizeToContents
            )
            header.setSectionResizeMode(col, resize_mode)
        header.setSectionResizeMode(_COL_SPLITS, QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)

        self._table_check_delegate = _CrispCheckDelegate(
            theme=self._theme, parent=self._table
        )
        self._table.setItemDelegateForColumn(_COL_SELECT, self._table_check_delegate)
        self._gini_delegate = _GiniBarDelegate(theme=self._theme, parent=self._table)
        self._table.setItemDelegateForColumn(_COL_GINI, self._gini_delegate)

        self._table.itemChanged.connect(self._on_item_changed)
        self._table.cellDoubleClicked.connect(self._on_cell_double_clicked)
        self._table.currentCellChanged.connect(self._on_current_cell_changed)
        self._table.itemSelectionChanged.connect(self._refresh_inspector_for_current_row)

        self._copy_shortcut = QShortcut(
            QKeySequence.StandardKey.Copy,
            self._table,
            context=Qt.ShortcutContext.WidgetWithChildrenShortcut,
        )
        self._copy_shortcut.activated.connect(self._on_copy_tsv)
        left_lay.addWidget(self._table, 1)
        self._splitter.addWidget(left_pane)

        # Right Pane: Live Inspector (Header + Bins/Leaves + Rule Preview)
        self._inspector_pane = QFrame(self._splitter)
        self._inspector_pane.setObjectName("uniInspectorPane")
        insp_lay = QVBoxLayout(self._inspector_pane)
        insp_lay.setContentsMargins(8, 8, 8, 8)
        insp_lay.setSpacing(6)

        self._insp_header = QFrame(self._inspector_pane)
        self._insp_header.setObjectName("uniInspectorHeader")
        ih_lay = QVBoxLayout(self._insp_header)
        ih_lay.setContentsMargins(8, 6, 8, 6)
        ih_lay.setSpacing(3)

        ih_top = QHBoxLayout()
        ih_top.setContentsMargins(0, 0, 0, 0)
        self._lbl_insp_predictor = QLabel(self._insp_header)
        self._lbl_insp_predictor.setObjectName("lblUniInspPredictor")
        self._lbl_insp_type = QLabel(self._insp_header)
        self._lbl_insp_type.setObjectName("lblUniInspType")
        self._lbl_insp_type.setProperty("role", "info")
        self._lbl_insp_type.setVisible(False)
        ih_top.addWidget(self._lbl_insp_predictor, 1)
        ih_top.addWidget(self._lbl_insp_type, 0)
        ih_lay.addLayout(ih_top)

        self._lbl_insp_metrics = QLabel(self._insp_header)
        self._lbl_insp_metrics.setObjectName("lblUniInspMetrics")
        self._lbl_insp_metrics.setProperty("numeric", True)
        ih_lay.addWidget(self._lbl_insp_metrics)

        self._lbl_insp_mono = QLabel(self._insp_header)
        self._lbl_insp_mono.setObjectName("lblUniInspMono")
        self._lbl_insp_mono.setProperty("role", "secondary")
        ih_lay.addWidget(self._lbl_insp_mono)
        insp_lay.addWidget(self._insp_header)

        # Clean 2-tab Inspector: Bins / Leaves | Rule Preview (DEC-81 Pass 5)
        self._inspector_tabs = QTabWidget(self._inspector_pane)
        self._inspector_tabs.setObjectName("uniInspectorTabs")
        self._inspector_tabs.setDocumentMode(True)

        # Tab 1: Bins / Leaves (100% of available vertical height)
        bins_tab = QWidget(self._inspector_tabs)
        bins_tab.setObjectName("uniInspectorTabBins")
        bins_lay = QVBoxLayout(bins_tab)
        bins_lay.setContentsMargins(6, 6, 6, 6)
        bins_lay.setSpacing(4)

        self._bins_table = QTableWidget(0, len(_BIN_HEADERS), bins_tab)
        self._bins_table.setObjectName("uniInspectorBinsTable")
        self._bins_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._bins_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._bins_table.setAlternatingRowColors(True)
        self._bins_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._bins_table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self._bins_table.verticalHeader().setVisible(False)
        bins_hdr = self._bins_table.horizontalHeader()
        bins_hdr.setMinimumSectionSize(40)
        for col in range(len(_BIN_HEADERS)):
            bins_hdr.setSectionResizeMode(
                col,
                QHeaderView.ResizeMode.Stretch
                if col == 1
                else QHeaderView.ResizeMode.ResizeToContents,
            )
        bins_hdr.setStretchLastSection(False)
        install_table_copy_shortcut(self._bins_table)
        bins_lay.addWidget(self._bins_table, 1)

        # Tab 2: Rule Preview (toolbar + 100% vertical height code viewer)
        rule_tab = QWidget(self._inspector_tabs)
        rule_tab.setObjectName("uniInspectorTabRule")
        rule_lay = QVBoxLayout(rule_tab)
        rule_lay.setContentsMargins(6, 6, 6, 6)
        rule_lay.setSpacing(6)

        rule_hdr = QHBoxLayout()
        rule_hdr.setContentsMargins(0, 0, 0, 0)
        rule_hdr.setSpacing(5)

        self._combo_rule_fmt = QComboBox(rule_tab)
        self._combo_rule_fmt.setObjectName("comboUniInspRuleFmt")
        self._combo_rule_fmt.setMinimumWidth(115)
        self._combo_rule_fmt.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        for code, _key, _ext in _RULE_FORMATS:
            self._combo_rule_fmt.addItem("", code)
        self._combo_rule_fmt.currentIndexChanged.connect(
            self._refresh_inspector_rule_preview
        )

        self._rule_mode_group = QButtonGroup(rule_tab)
        self._rule_mode_group.setExclusive(True)
        self._btn_rule_clean = QPushButton(rule_tab)
        self._btn_rule_clean.setObjectName("btnUniRuleModeClean")
        self._btn_rule_clean.setCheckable(True)
        self._btn_rule_clean.setChecked(True)
        self._btn_rule_clean.setProperty("filterChip", True)

        self._btn_rule_mrm = QPushButton(rule_tab)
        self._btn_rule_mrm.setObjectName("btnUniRuleModeMrm")
        self._btn_rule_mrm.setCheckable(True)
        self._btn_rule_mrm.setProperty("filterChip", True)

        self._rule_mode_group.addButton(self._btn_rule_clean)
        self._rule_mode_group.addButton(self._btn_rule_mrm)
        self._btn_rule_clean.toggled.connect(lambda _c: self._render_inspector_rule_text())
        self._btn_rule_mrm.toggled.connect(lambda _c: self._render_inspector_rule_text())

        self._btn_copy_rule = QPushButton(rule_tab)
        self._btn_copy_rule.setObjectName("btnUniCopyRule")
        self._btn_copy_rule.setEnabled(False)
        self._btn_copy_rule.clicked.connect(self._on_copy_inspector_rule)

        rule_hdr.addWidget(self._combo_rule_fmt, 0)
        rule_hdr.addWidget(self._btn_rule_clean, 0)
        rule_hdr.addWidget(self._btn_rule_mrm, 0)
        rule_hdr.addStretch(1)
        rule_hdr.addWidget(self._btn_copy_rule, 0)
        rule_lay.addLayout(rule_hdr)

        self._rule_preview = QPlainTextEdit(rule_tab)
        self._rule_preview.setObjectName("uniInspectorRulePreview")
        self._rule_preview.setReadOnly(True)
        self._rule_preview.setFont(_mono_font(8.8))
        self._rule_preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._rule_highlighter = _RulesSyntaxHighlighter(
            self._rule_preview.document(), fmt="sql", theme=self._theme
        )
        rule_lay.addWidget(self._rule_preview, 1)

        self._inspector_tabs.addTab(bins_tab, "")
        self._inspector_tabs.addTab(rule_tab, "")
        insp_lay.addWidget(self._inspector_tabs, 1)

        self._splitter.addWidget(self._inspector_pane)
        self._splitter.setSizes([512, 473])
        self._splitter.setStretchFactor(0, 52)
        self._splitter.setStretchFactor(1, 48)
        layout.addWidget(self._splitter, 1)

        # Bottom Bulk Actions Bar
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        self._btn_copy = QPushButton(central)
        self._btn_copy.setObjectName("btnCopyUnivariateTsv")
        self._btn_copy.clicked.connect(self._on_copy_tsv)

        self._btn_export_bins = QPushButton(central)
        self._btn_export_bins.setObjectName("btnExportUnivariateBins")
        self._btn_export_bins.setEnabled(False)
        self._btn_export_bins.clicked.connect(self._on_export_bins_csv_clicked)

        self._btn_bulk_rules = QPushButton(central)
        self._btn_bulk_rules.setObjectName("btnUniBulkRules")
        self._btn_bulk_rules.setEnabled(False)
        self._bulk_rules_menu = QMenu(self._btn_bulk_rules)
        self._bulk_rules_menu.setObjectName("menuUniBulkRules")
        self._bulk_copy_actions: dict[str, Any] = {}
        self._bulk_save_actions: dict[str, Any] = {}
        for code, _key, _ext in _RULE_FORMATS:
            act_copy = self._bulk_rules_menu.addAction("")
            act_copy.triggered.connect(
                lambda _c=False, fmt=code: self._on_bulk_copy_rules(fmt)
            )
            self._bulk_copy_actions[code] = act_copy
        self._bulk_rules_menu.addSeparator()
        for code, _key, _ext in _RULE_FORMATS:
            act_save = self._bulk_rules_menu.addAction("")
            act_save.triggered.connect(
                lambda _c=False, fmt=code: self._on_bulk_save_rules(fmt)
            )
            self._bulk_save_actions[code] = act_save
        self._btn_bulk_rules.setMenu(self._bulk_rules_menu)

        self._btn_export_features = QPushButton(central)
        self._btn_export_features.setObjectName("btnExportUnivariateFeatures")
        self._btn_export_features.setEnabled(False)
        self._btn_export_features.clicked.connect(self._on_export_features_clicked)

        self._btn_open_selected = QPushButton(central)
        self._btn_open_selected.setObjectName("btnOpenSelectedUnivariate")
        self._btn_open_selected.setEnabled(False)
        self._btn_open_selected.clicked.connect(self._on_open_selected_clicked)

        self._btn_close = QPushButton(central)
        self._btn_close.setObjectName("btnCloseUnivariate")
        self._btn_close.clicked.connect(self.close)

        btn_row.addWidget(self._btn_copy)
        btn_row.addWidget(self._btn_export_bins)
        btn_row.addWidget(self._btn_bulk_rules)
        btn_row.addStretch(1)
        btn_row.addWidget(self._btn_export_features)
        btn_row.addWidget(self._btn_open_selected)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

        self.setCentralWidget(central)

    def _build_status_bar(self) -> None:
        sb = self.statusBar()
        self._lbl_status = QLabel(sb)
        self._lbl_status.setObjectName("univariateStatusLabel")
        self._lbl_status.setProperty("role", "secondary")
        sb.addWidget(self._lbl_status, 1)

        self._progress_bar = QProgressBar(sb)
        self._progress_bar.setObjectName("uniStatusProgress")
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedWidth(180)
        self._progress_bar.setFixedHeight(12)
        self._progress_bar.setVisible(False)
        sb.addPermanentWidget(self._progress_bar)

    # --- Left dock collapse sync ------------------------------------------

    def _on_toggle_config_clicked(self, checked: bool) -> None:
        if self._syncing_config_dock:
            return
        self._syncing_config_dock = True
        try:
            self._config_dock.setVisible(bool(checked))
        finally:
            self._syncing_config_dock = False

    def _on_config_dock_visibility(self, visible: bool) -> None:
        if self._syncing_config_dock:
            return
        self._syncing_config_dock = True
        try:
            self._btn_toggle_config.setChecked(not self._config_dock.isHidden())
        finally:
            self._syncing_config_dock = False

    # --- Target Event, Majority Guard & Candidate Selector ----------------

    def _populate_target_combo(self, columns: Sequence[str]) -> None:
        self._combo_target.blockSignals(True)
        try:
            self._combo_target.clear()
            self._combo_target.addItem(tr("uni_target_placeholder"), None)
            for col in columns:
                self._combo_target.addItem(str(col), str(col))
            self._combo_target.setCurrentIndex(0)
        finally:
            self._combo_target.blockSignals(False)

    def _adjust_class_labels_table_height(self) -> None:
        """Fit 2-5 rows cleanly without excess chrome; scroll automatically for >5 rows."""
        n_rows = self._tbl_class_labels.rowCount()
        vis_rows = max(2, min(5, n_rows))
        hdr_h = max(24, self._tbl_class_labels.horizontalHeader().sizeHint().height())
        row_h = max(28, self._tbl_class_labels.verticalHeader().defaultSectionSize())
        frame = 2 * self._tbl_class_labels.frameWidth() + 4
        self._tbl_class_labels.setFixedHeight(hdr_h + vis_rows * row_h + frame)

    def _populate_class_labels_table(
        self, labels_map: Mapping[object, str] | None = None
    ) -> None:
        self._updating_class_labels = True
        try:
            self._tbl_class_labels.setRowCount(0)
            self._tbl_class_labels.setRowCount(len(self._target_class_info))
            for row_idx, entry in enumerate(self._target_class_info):
                val = entry.get("value")
                lbl_txt = str(val)
                if labels_map is not None:
                    if val in labels_map and str(labels_map[val]).strip():
                        lbl_txt = str(labels_map[val]).strip()
                    else:
                        for k, v in labels_map.items():
                            if str(k) == str(val) and str(v).strip():
                                lbl_txt = str(v).strip()
                                break

                val_item = QTableWidgetItem(str(val))
                val_item.setData(Qt.ItemDataRole.UserRole, val)
                val_item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                )
                lbl_item = QTableWidgetItem(lbl_txt)
                lbl_item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsEditable
                )
                self._tbl_class_labels.setItem(row_idx, 0, val_item)
                self._tbl_class_labels.setItem(row_idx, 1, lbl_item)
        finally:
            self._updating_class_labels = False
        self._adjust_class_labels_table_height()

    def _describe_target_safe(
        self,
        target_col: str,
        *,
        target_class: object | None = None,
    ) -> Mapping[str, object] | None:
        if (
            not target_col
            or self._coordinator is None
            or not hasattr(self._coordinator, "describe_project_target")
        ):
            return None
        gov_mode = str(self._combo_governance.currentData() or "BANKING")
        try:
            return self._coordinator.describe_project_target(
                target_col,
                governance_mode=gov_mode,
                target_class=target_class,
            )
        except TypeError:
            try:
                return self._coordinator.describe_project_target(target_col)
            except (KeyError, ValueError, RuntimeError):
                return None
        except (KeyError, ValueError, RuntimeError):
            return None

    def _refresh_target_classes(
        self,
        target_col: str,
        *,
        preferred_class: object | None = None,
        preferred_label: str | None = None,
        preferred_class_labels: Mapping[object, str] | None = None,
    ) -> None:
        self._target_class_info = []
        self._target_has_existing_labels = False
        self._combo_target_class.blockSignals(True)
        info: Mapping[str, object] | None = None
        try:
            self._combo_target_class.clear()
            info = self._describe_target_safe(
                target_col, target_class=preferred_class
            )
            if not isinstance(info, Mapping):
                self._majority_banner.setVisible(False)
                self._populate_class_labels_table({})
                return
            classes = info.get("classes", ())
            if not isinstance(classes, Sequence):
                self._majority_banner.setVisible(False)
                self._populate_class_labels_table({})
                return
            recommended = info.get("recommended_class")
            target_pick = (
                preferred_class if preferred_class is not None else recommended
            )
            chosen_idx = 0
            for entry in classes:
                if not isinstance(entry, Mapping):
                    continue
                val = entry.get("value")
                cnt = int(entry.get("count", 0))  # type: ignore[arg-type]
                pct = float(entry.get("pct", 0.0))  # type: ignore[arg-type]
                is_maj = bool(entry.get("is_majority", pct > 50.0))
                is_mod = bool(entry.get("is_modal", False))
                self._target_class_info.append(
                    {
                        "value": val,
                        "label": entry.get("label"),
                        "count": cnt,
                        "pct": pct,
                        "is_majority": is_maj,
                        "is_modal": is_mod,
                    }
                )
                label_txt = f"{val}  ({cnt:,} · {pct:.1f}%)"
                self._combo_target_class.addItem(label_txt, val)
                if target_pick is not None and val == target_pick:
                    chosen_idx = len(self._target_class_info) - 1
            if self._combo_target_class.count() > 0:
                self._combo_target_class.setCurrentIndex(chosen_idx)
        finally:
            self._combo_target_class.blockSignals(False)

        # DEC-81 Pass 2: Zero class-label inheritance from multivariate trees.
        # Always initialize with raw neutral dataset values str(val) unless
        # explicitly edited or provided within this Univariate Studio session.
        self._target_has_existing_labels = False
        merged_labels: dict[object, str] = {
            entry["value"]: str(entry["value"]) for entry in self._target_class_info
        }

        has_pref_map = isinstance(preferred_class_labels, Mapping) and bool(
            preferred_class_labels
        )
        if has_pref_map and preferred_class_labels is not None:
            for val in list(merged_labels):
                if val in preferred_class_labels and str(preferred_class_labels[val]).strip():
                    merged_labels[val] = str(preferred_class_labels[val]).strip()
                else:
                    for k, v in preferred_class_labels.items():
                        if str(k) == str(val) and str(v).strip():
                            merged_labels[val] = str(v).strip()
                            break

        sel_val = self.selected_target_class()
        if (
            sel_val is not None
            and preferred_label is not None
            and str(preferred_label).strip()
        ):
            merged_labels[sel_val] = str(preferred_label).strip()

        self._user_edited_class_labels = bool(
            has_pref_map
            or (preferred_label is not None and bool(str(preferred_label).strip()))
        )
        self._populate_class_labels_table(merged_labels)
        self._update_majority_warning()
        self._update_study_summary_label()

    def _refresh_default_class_labels_if_unedited(self) -> None:
        if self._user_edited_class_labels or not self._target_class_info:
            return
        neutral = {
            entry["value"]: str(entry["value"]) for entry in self._target_class_info
        }
        self._populate_class_labels_table(neutral)

    def _on_target_changed(self) -> None:
        self._user_edited_class_labels = False
        target_col = self._selected_target_col()
        self._refresh_target_classes(target_col)
        self._populate_candidate_list(target_col)

    def _on_target_class_changed(self) -> None:
        self._refresh_default_class_labels_if_unedited()
        self._update_majority_warning()
        self._update_study_summary_label()

    def _refresh_governance_terminology(self) -> None:
        """Apply strict BANKING vs. RESEARCH terminology via tr_term (DEC-64)."""
        mode = self._active_governance_mode()
        self._bins_table.setHorizontalHeaderLabels(
            [
                tr("uni_bin_col_node"),
                tr("uni_bin_col_split"),
                tr("uni_bin_col_n"),
                tr("uni_bin_col_pct_pop"),
                tr_term("uni_bin_events_col", mode),
                tr_term("uni_bin_rate_col", mode),
                tr("uni_bin_col_logit"),
            ]
        )
        self._combo_governance.setToolTip(tr_term("uni_gov_tooltip", mode))

    def _on_governance_changed(self) -> None:
        self._refresh_default_class_labels_if_unedited()
        self._refresh_governance_terminology()
        self._update_study_summary_label()

    def _on_validation_changed(self) -> None:
        self._sync_validation_param_states()
        self._update_study_summary_label()

    def _refresh_validation_combo_labels(self) -> None:
        """Display explicit train/test split (e.g. 70% / 30%) and k-fold count (DEC-81)."""
        train_pct = int(self._spin_train_pct.value())
        test_pct = max(0, 100 - train_pct)
        cv_k = int(self._spin_cv_k.value())
        self._combo_validation.blockSignals(True)
        try:
            for idx, (code, key) in enumerate(_VALIDATIONS):
                if code == "holdout":
                    txt = tr("uni_val_holdout_fmt").format(
                        train=train_pct, test=test_pct
                    )
                elif code == "cv":
                    txt = tr("uni_val_cv_fmt").format(k=cv_k)
                else:
                    txt = tr(key)
                self._combo_validation.setItemText(idx, txt)
        finally:
            self._combo_validation.blockSignals(False)
        self._update_study_summary_label()

    def _sync_validation_param_states(self) -> None:
        """Strictly show and enable only active validation-branch MRM parameters (DEC-47, DEC-63, DEC-81)."""
        scheme = str(self._combo_validation.currentData() or "holdout").strip().lower()
        is_holdout = scheme == "holdout"
        is_cv = scheme == "cv"
        self._params_form.setRowVisible(self._spin_train_pct, is_holdout)
        self._lbl_train_pct.setVisible(is_holdout)
        self._spin_train_pct.setVisible(is_holdout)
        self._lbl_train_pct.setEnabled(is_holdout)
        self._spin_train_pct.setEnabled(is_holdout)
        self._params_form.setRowVisible(self._spin_cv_k, is_cv)
        self._lbl_cv_k.setVisible(is_cv)
        self._spin_cv_k.setVisible(is_cv)
        self._lbl_cv_k.setEnabled(is_cv)
        self._spin_cv_k.setEnabled(is_cv)

    def _on_class_label_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_class_labels or item.column() != 1:
            return
        self._user_edited_class_labels = True
        self._update_study_summary_label()

    def _update_majority_warning(self) -> None:
        idx = self._combo_target_class.currentIndex()
        if idx < 0 or idx >= len(self._target_class_info):
            self._majority_banner.setVisible(False)
            return
        entry = self._target_class_info[idx]
        pct = float(entry.get("pct", 0.0))  # type: ignore[arg-type]
        n_classes = len(self._target_class_info)
        is_maj = bool(entry.get("is_majority", pct > 50.0))
        is_modal = bool(entry.get("is_modal", False))
        show_warn = is_maj if n_classes <= 2 else (is_maj or is_modal)
        self._majority_banner.setVisible(show_warn)
        if show_warn:
            if n_classes >= 3 and not is_maj:
                msg = tr("uni_modal_warning_fmt").format(pct=pct)
            elif n_classes >= 3:
                msg = tr("uni_modal_majority_warning_fmt").format(pct=pct)
            else:
                msg = tr("uni_majority_warning_fmt").format(pct=pct)
            self._lbl_majority_msg.setText(msg)
            _repolish(self._majority_banner)

    def _populate_candidate_list(
        self,
        target_col: str,
        *,
        checked_subset: Sequence[str] | None = None,
    ) -> None:
        has_target = bool(str(target_col or "").strip())
        if not has_target:
            self._candidate_entries = []
            self._updating_candidates = True
            try:
                self._cand_list.clear()
            finally:
                self._updating_candidates = False
            self._cand_list.setEnabled(False)
            self._edt_cand_search.setEnabled(False)
            self._btn_cand_all.setEnabled(False)
            self._btn_cand_none.setEnabled(False)
            self._update_candidate_counter()
            return

        self._cand_list.setEnabled(True)
        self._edt_cand_search.setEnabled(True)
        self._btn_cand_all.setEnabled(True)
        self._btn_cand_none.setEnabled(True)

        entries: list[tuple[str, str]] = []
        if self._coordinator is not None:
            if hasattr(self._coordinator, "get_project_candidate_predictors"):
                try:
                    raw = self._coordinator.get_project_candidate_predictors(target_col)
                    entries = [(str(c), str(t).upper()) for c, t in raw]
                except (KeyError, ValueError, RuntimeError):
                    entries = []
            elif hasattr(self._coordinator, "get_project_dataset_columns"):
                try:
                    cols = self._coordinator.get_project_dataset_columns()
                    entries = [
                        (str(c), "CONTINUOUS")
                        for c in cols
                        if str(c) != target_col
                    ]
                except (KeyError, ValueError, RuntimeError):
                    entries = []

        self._candidate_entries = entries
        checked_set = (
            {str(p) for p in checked_subset} if checked_subset is not None else None
        )
        icon_cache = {
            t_code: load_icon(icon_name, theme=self._theme, size=14)
            for t_code, icon_name in _TYPE_ICON_MAP.items()
        }

        self._updating_candidates = True
        try:
            self._cand_list.setUpdatesEnabled(False)
            self._cand_list.clear()
            for col_name, ptype in entries:
                item = QListWidgetItem(col_name)
                item.setData(_ROLE_CAND_NAME, col_name)
                item.setData(_ROLE_CAND_TYPE, ptype)
                item.setToolTip(
                    f"{col_name} ({tr(_TYPE_KEY_MAP.get(ptype, 'uni_type_continuous'))})"
                )
                item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                is_checked = True if checked_set is None else (col_name in checked_set)
                item.setCheckState(
                    Qt.CheckState.Checked if is_checked else Qt.CheckState.Unchecked
                )
                icon = icon_cache.get(ptype)
                if icon is not None:
                    item.setIcon(icon)
                self._cand_list.addItem(item)
        finally:
            self._cand_list.setUpdatesEnabled(True)
            self._updating_candidates = False

        self._filter_candidate_list()
        self._update_candidate_counter()

    def _filter_candidate_list(self) -> None:
        query = self._edt_cand_search.text().strip().casefold()
        for idx in range(self._cand_list.count()):
            item = self._cand_list.item(idx)
            if item is None:
                continue
            name = str(item.data(_ROLE_CAND_NAME) or item.text())
            item.setHidden(bool(query) and query not in name.casefold())

    def all_candidate_predictors(self) -> tuple[str, ...]:
        """Return all candidate predictor names listed in Section 2."""
        return tuple(c for c, _t in self._candidate_entries)

    def selected_candidate_predictors(self) -> tuple[str, ...]:
        """Return checked pre-screening candidate predictor names in order."""
        out: list[str] = []
        for idx in range(self._cand_list.count()):
            item = self._cand_list.item(idx)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                out.append(str(item.data(_ROLE_CAND_NAME) or item.text()))
        return tuple(out)

    def set_candidate_checked(self, predictor: str, checked: bool = True) -> bool:
        """Check or uncheck a candidate predictor in the pre-screening list."""
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        found = False
        self._updating_candidates = True
        try:
            for idx in range(self._cand_list.count()):
                item = self._cand_list.item(idx)
                if item is None:
                    continue
                if str(item.data(_ROLE_CAND_NAME) or item.text()) == predictor:
                    item.setCheckState(state)
                    found = True
                    break
        finally:
            self._updating_candidates = False
        if found:
            self._update_candidate_counter()
        return found

    def select_all_candidates(self) -> None:
        """Check all currently visible candidate predictors in the pre-screening list."""
        self._updating_candidates = True
        try:
            for idx in range(self._cand_list.count()):
                item = self._cand_list.item(idx)
                if item is not None and not item.isHidden():
                    item.setCheckState(Qt.CheckState.Checked)
        finally:
            self._updating_candidates = False
        self._update_candidate_counter()

    def select_no_candidates(self) -> None:
        """Uncheck all currently visible candidate predictors in the pre-screening list."""
        self._updating_candidates = True
        try:
            for idx in range(self._cand_list.count()):
                item = self._cand_list.item(idx)
                if item is not None and not item.isHidden():
                    item.setCheckState(Qt.CheckState.Unchecked)
        finally:
            self._updating_candidates = False
        self._update_candidate_counter()

    def _on_candidate_item_changed(self, _item: QListWidgetItem) -> None:
        if self._updating_candidates:
            return
        self._update_candidate_counter()

    def _update_candidate_counter(self) -> None:
        total = self._cand_list.count()
        selected = sum(
            1
            for idx in range(total)
            if (it := self._cand_list.item(idx)) is not None
            and it.checkState() == Qt.CheckState.Checked
        )
        self._lbl_cand_count.setText(
            tr("uni_cand_count_fmt").format(selected=selected, total=total)
        )
        has_target = bool(self._selected_target_col())
        has_engine = bool(self.selected_engine())
        can_run = (
            self._coordinator is not None
            and has_target
            and has_engine
            and (total == 0 or selected > 0)
            and not self._screening_running
        )
        self._btn_refresh.setEnabled(can_run)
        if not has_target and not has_engine:
            self._btn_refresh.setToolTip(tr("uni_target_required_tip"))
            self._lbl_run_hint.setText(tr("uni_run_hint_target_engine"))
            self._lbl_run_hint.setVisible(self._coordinator is not None)
        elif not has_target:
            self._btn_refresh.setToolTip(tr("uni_target_required_tip"))
            self._lbl_run_hint.setText(tr("uni_run_hint_target"))
            self._lbl_run_hint.setVisible(self._coordinator is not None)
        elif not has_engine:
            self._btn_refresh.setToolTip(tr("uni_engine_required_tip"))
            self._lbl_run_hint.setText(tr("uni_run_hint_engine"))
            self._lbl_run_hint.setVisible(self._coordinator is not None)
        elif total > 0 and selected == 0:
            self._btn_refresh.setToolTip(tr("uni_cand_none_selected_tip"))
            self._lbl_run_hint.setText(tr("uni_run_hint_candidates"))
            self._lbl_run_hint.setVisible(self._coordinator is not None)
        else:
            self._btn_refresh.setToolTip("")
            self._lbl_run_hint.setText("")
            self._lbl_run_hint.setVisible(False)

    # --- Coordinator bootstrap & study computation ------------------------

    def _apply_study_config_to_controls(self, cfg: Mapping[str, object]) -> None:
        target_col = str(cfg.get("target_col") or "").strip()
        self._combo_target.blockSignals(True)
        try:
            if target_col:
                idx = self._combo_target.findData(target_col)
                if idx < 0:
                    self._combo_target.addItem(target_col, target_col)
                    idx = self._combo_target.findData(target_col)
                if idx >= 0:
                    self._combo_target.setCurrentIndex(idx)
            elif self._combo_target.count() > 0:
                self._combo_target.setCurrentIndex(0)
        finally:
            self._combo_target.blockSignals(False)

        gov = str(cfg.get("governance_mode") or "BANKING").strip().upper()
        self._combo_governance.blockSignals(True)
        try:
            gov_idx = self._combo_governance.findData(gov)
            if gov_idx < 0 and gov == "CUSTOM":
                self._combo_governance.addItem("CUSTOM", "CUSTOM")
                gov_idx = self._combo_governance.findData("CUSTOM")
            if gov_idx >= 0:
                self._combo_governance.setCurrentIndex(gov_idx)
        finally:
            self._combo_governance.blockSignals(False)
        self._refresh_governance_terminology()

        eff_target = self._selected_target_col()
        pref_cls = cfg.get("target_class")
        pref_lbl = cfg.get("target_label")
        raw_pref_map = cfg.get("class_labels")
        pref_map = raw_pref_map if isinstance(raw_pref_map, Mapping) else None
        self._refresh_target_classes(
            eff_target,
            preferred_class=pref_cls,
            preferred_label=None if pref_lbl is None else str(pref_lbl),
            preferred_class_labels=pref_map,
        )

        raw_preds = cfg.get("predictors")
        checked_subset = (
            tuple(str(p) for p in raw_preds)
            if isinstance(raw_preds, Sequence)
            and not isinstance(raw_preds, (str, bytes))
            else None
        )
        self._populate_candidate_list(eff_target, checked_subset=checked_subset)

        method = str(cfg.get("method") or "CHAID_EXHAUSTIVE").strip().upper()
        eng_idx = self._combo_engine.findData(method)
        if eng_idx >= 0:
            self._combo_engine.setCurrentIndex(eng_idx)

        raw_depth = cfg.get("max_depth", 3)
        if isinstance(raw_depth, int) and not isinstance(raw_depth, bool):
            self._spin_depth.setValue(max(1, min(6, raw_depth)))

        scheme = str(cfg.get("validation_scheme") or "holdout").strip().lower()
        val_idx = self._combo_validation.findData(scheme)
        if val_idx >= 0:
            self._combo_validation.setCurrentIndex(val_idx)

        raw_tf = cfg.get("train_frac")
        if isinstance(raw_tf, (int, float)) and not isinstance(raw_tf, bool):
            pct = int(round(float(raw_tf) * 100.0))
            self._spin_train_pct.setValue(max(50, min(90, pct)))

        raw_cv_k = cfg.get("cv_k")
        if isinstance(raw_cv_k, int) and not isinstance(raw_cv_k, bool):
            self._spin_cv_k.setValue(max(3, min(10, raw_cv_k)))

        raw_seed = cfg.get("seed")
        if isinstance(raw_seed, int) and not isinstance(raw_seed, bool):
            self._spin_seed.setValue(max(0, min(999999, raw_seed)))

        raw_mcs = cfg.get("min_child_size")
        if isinstance(raw_mcs, int) and not isinstance(raw_mcs, bool):
            self._spin_min_child_size.setValue(max(1, min(100000, raw_mcs)))

        self._sync_validation_param_states()

    def _init_from_coordinator(self) -> None:
        """Initialize freshly with blank placeholder target (MRM discipline, DEC-79)."""
        if self._coordinator is None:
            return
        if hasattr(self._coordinator, "get_project_dataset_columns"):
            try:
                cols = self._coordinator.get_project_dataset_columns()
                self._populate_target_combo(cols)
            except (KeyError, ValueError, RuntimeError):
                pass
        else:
            self._populate_target_combo(())

        self._combo_target.blockSignals(True)
        try:
            if self._combo_target.count() > 0:
                self._combo_target.setCurrentIndex(0)
        finally:
            self._combo_target.blockSignals(False)

        self._combo_engine.blockSignals(True)
        try:
            if self._combo_engine.count() > 0:
                self._combo_engine.setCurrentIndex(0)
        finally:
            self._combo_engine.blockSignals(False)

        self._refresh_target_classes("")
        self._populate_candidate_list("")
        self.set_data(())
        self._update_candidate_counter()

    def _load_from_coordinator(self) -> None:
        if self._coordinator is None or self._screening_running:
            return
        self._lbl_error.setVisible(False)
        cfg = self.current_study_config()
        if not str(cfg.get("target_col") or "").strip():
            self._lbl_error.setText(tr("uni_target_required_tip"))
            self._lbl_error.setVisible(True)
            return
        if not str(cfg.get("method") or "").strip():
            self._lbl_error.setText(tr("uni_engine_required_tip"))
            self._lbl_error.setVisible(True)
            return
        depth = int(cfg["max_depth"])  # type: ignore[arg-type]
        selected_cands = self.selected_candidate_predictors()
        total_cands = self._cand_list.count()
        if total_cands > 0 and not selected_cands:
            self._lbl_error.setText(tr("uni_cand_none_selected_tip"))
            self._lbl_error.setVisible(True)
            return

        preds_arg: list[str] | None = (
            list(selected_cands) if total_cands > 0 else None
        )
        cls_labels_arg = (
            dict(cfg["class_labels"])
            if isinstance(cfg.get("class_labels"), Mapping)
            else None
        )
        study_kwargs: dict[str, Any] = {
            "target_col": str(cfg["target_col"]) or None,
            "target_class": cfg.get("target_class"),
            "target_label": (
                str(cfg["target_label"])
                if cfg.get("target_label") is not None
                else None
            ),
            "class_labels": cls_labels_arg,
            "predictors": preds_arg,
            "method": str(cfg["method"]),
            "max_depth": depth,
            "validation_scheme": str(cfg["validation_scheme"]),
            "train_frac": float(cfg["train_frac"]),  # type: ignore[arg-type]
            "cv_k": int(cfg["cv_k"]),  # type: ignore[arg-type]
            "seed": int(cfg["seed"]),  # type: ignore[arg-type]
            "min_child_size": int(cfg["min_child_size"]),  # type: ignore[arg-type]
            "governance_mode": str(cfg["governance_mode"]),
        }

        n_cands = len(selected_cands) if selected_cands else max(1, total_cands)
        self._screening_running = True
        self._progress_history = []
        self._btn_refresh.setEnabled(False)
        self._btn_cancel.setEnabled(True)
        self._progress_bar.setRange(0, max(1, n_cands))
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(True)
        self._show_inline_status(tr("uni_status_running_fmt").format(n=n_cands))

        cancel_event = threading.Event()
        thread = QThread(self)
        worker = _UnivariateStudyWorker(
            self._coordinator,
            tree_id=self._tree_id,
            study_kwargs=study_kwargs,
            depth=depth,
            cancel_event=cancel_event,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(
            self._on_worker_progress, Qt.ConnectionType.QueuedConnection
        )
        worker.succeeded.connect(
            self._on_worker_succeeded, Qt.ConnectionType.QueuedConnection
        )
        worker.cancelled.connect(
            self._on_worker_cancelled, Qt.ConnectionType.QueuedConnection
        )
        worker.failed.connect(
            self._on_worker_failed, Qt.ConnectionType.QueuedConnection
        )
        worker.finished.connect(thread.quit)
        thread.finished.connect(
            self._on_worker_finished, Qt.ConnectionType.QueuedConnection
        )

        self._cancel_event = cancel_event
        self._worker_thread = thread
        self._worker = worker
        thread.start()

    def _on_worker_progress(self, done: int, total: int, predictor: str) -> None:
        if not self._screening_running:
            return
        self._progress_history.append((int(done), int(total), str(predictor)))
        eff_total = max(1, int(total))
        self._progress_bar.setRange(0, eff_total)
        self._progress_bar.setValue(min(int(done), eff_total))
        self._show_inline_status(
            tr("uni_status_progress_fmt").format(
                done=int(done), total=eff_total, predictor=str(predictor)
            )
        )

    def _on_worker_succeeded(self, rows: object, meta: object) -> None:
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_project_univariate_stamp"
        ):
            try:
                self._stamp = self._coordinator.get_project_univariate_stamp()
            except (KeyError, ValueError, RuntimeError):
                pass
        self.set_data(
            rows if isinstance(rows, Sequence) else (),
            eval_meta=meta if isinstance(meta, Mapping) else None,
        )
        if self._coordinator is not None and hasattr(
            self._coordinator, "get_cached_project_univariate_study"
        ):
            cached = self._coordinator.get_cached_project_univariate_study()
            if isinstance(cached, Mapping):
                sel = cached.get("selected", ())
                if isinstance(sel, Sequence) and not isinstance(sel, (str, bytes)):
                    for pred in sel:
                        self.set_predictor_checked(str(pred), True)
        n_splits = sum(
            1 for r in self._rows if r.status != "error" and r.n_leaves >= 2
        )
        self._show_inline_status(
            tr("uni_status_completed_fmt").format(
                n=len(self._rows), splits=n_splits
            )
        )

    def _on_worker_cancelled(self) -> None:
        self._show_inline_status(tr("uni_status_cancelled"))

    def _on_worker_failed(self, message: str) -> None:
        self._lbl_error.setText(str(message))
        self._lbl_error.setVisible(True)
        self.set_data(())
        self._show_inline_status(tr("uni_status_failed"))

    def _on_worker_finished(self) -> None:
        thread = self._worker_thread
        if thread is not None:
            try:
                if thread.isRunning():
                    thread.quit()
                thread.wait(2000)
                thread.deleteLater()
            except RuntimeError:
                pass
        self._worker_thread = None
        self._worker = None
        self._cancel_event = None
        self._screening_running = False
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
        self._btn_cancel.setEnabled(False)
        self._update_candidate_counter()

    def _stop_screening_worker(self, timeout_ms: int = 5000) -> None:
        """Cooperatively cancel and join any active background QThread (DEC-63)."""
        if self._cancel_event is not None:
            self._cancel_event.set()
        thread = self._worker_thread
        if thread is not None:
            try:
                if thread.isRunning():
                    thread.quit()
                thread.wait(timeout_ms)
                thread.deleteLater()
            except RuntimeError:
                pass
        self._worker_thread = None
        self._worker = None
        self._cancel_event = None
        self._screening_running = False

    # --- KPI Strip & Study Summary ----------------------------------------

    def _update_kpi_strip(self) -> None:
        total = len(self._rows)
        valid = [r for r in self._rows if r.status != "error"]
        with_splits = sum(1 for r in valid if r.n_leaves >= 2)
        monotonic = sum(
            1
            for r in valid
            if r.monotonicity_flag in ("MONOTONIC_INC", "MONOTONIC_DEC")
        )
        self._lbl_kpi_eval_val.setText(f"{total:,}")
        self._lbl_kpi_splits_val.setText(f"{with_splits:,}")
        self._lbl_kpi_mono_val.setText(f"{monotonic:,}")
        self._update_kpi_metric_caption()
        if valid:
            metric = self.active_metric()
            metric_lbl = "KS" if metric == "ks" else "Gini"
            best_row = max(valid, key=lambda r: (self._metric_value(r), r.predictor))
            best_val = self._metric_value(best_row)
            self._lbl_kpi_gini_val.setText(f"{best_val:.4f}")
            self._lbl_kpi_gini_val.setToolTip(
                f"{best_row.predictor}: {metric_lbl} = {best_val:.4f}"
            )
        else:
            self._lbl_kpi_gini_val.setText("—")
            self._lbl_kpi_gini_val.setToolTip("")

    def _update_study_summary_label(self) -> None:
        target = str(
            self._eval_meta.get("target") or self._selected_target_col() or ""
        )
        label = str(
            self._eval_meta.get("target_label")
            or self.target_label_text()
            or (
                str(self.selected_target_class())
                if self.selected_target_class() is not None
                else "—"
            )
        )
        engine = (
            self._combo_engine.currentText()
            if self.selected_engine()
            else str(self._eval_meta.get("method") or "—")
        )
        val_txt = self._combo_validation.currentText() or str(
            self._eval_meta.get("validation_scheme") or ""
        )
        if target:
            self._lbl_study_summary.setText(
                tr("uni_study_summary_fmt").format(
                    target=target,
                    label=label,
                    engine=engine,
                    validation=val_txt,
                )
            )
        else:
            self._lbl_study_summary.setText("")

    # --- Master table population & instant in-memory filtering ------------

    def set_data(
        self,
        rows: Sequence[UnivariateRowDTO | Mapping[str, object]],
        *,
        eval_meta: Mapping[str, object] | None = None,
    ) -> None:
        """Populate the 9-column sortable master table from DTOs or raw dicts."""
        coerced = tuple(
            _coerce_row_dto(r, default_mode=self._stamp.governance_mode)
            for r in rows
        )
        self._rows = coerced
        self._rows_by_predictor = {dto.predictor: dto for dto in coerced}
        if eval_meta is not None:
            self._eval_meta = dict(eval_meta)
        elif coerced:
            first = coerced[0]
            self._eval_meta = {
                "max_depth": self.current_max_depth(),
                "eval_basis": first.eval_basis,
                "is_unvalidated": first.is_unvalidated,
                "validation_warning": first.validation_warning,
                "governance_mode": first.governance_mode,
            }
        if self._coordinator is None and self._eval_meta.get("governance_mode"):
            meta_gov = str(self._eval_meta["governance_mode"]).strip().upper()
            meta_gov_idx = self._combo_governance.findData(meta_gov)
            if meta_gov_idx >= 0:
                self._combo_governance.blockSignals(True)
                try:
                    self._combo_governance.setCurrentIndex(meta_gov_idx)
                finally:
                    self._combo_governance.blockSignals(False)

        self._updating_table = True
        try:
            self._table.setSortingEnabled(False)
            self._table.setRowCount(0)
            self._table.setRowCount(len(coerced))

            for row_idx, dto in enumerate(coerced):
                is_error = dto.status == "error"

                chk_item = _CheckTableItem("")
                chk_item.setData(_ROLE_PREDICTOR, dto.predictor)
                chk_item.setData(_ROLE_STATUS, dto.status)
                if is_error:
                    chk_item.setFlags(Qt.ItemFlag.ItemIsSelectable)
                    chk_item.setCheckState(Qt.CheckState.Unchecked)
                else:
                    chk_item.setFlags(
                        Qt.ItemFlag.ItemIsEnabled
                        | Qt.ItemFlag.ItemIsSelectable
                        | Qt.ItemFlag.ItemIsUserCheckable
                    )
                    chk_item.setCheckState(Qt.CheckState.Unchecked)

                pred_item = QTableWidgetItem(dto.predictor)
                pred_item.setData(_ROLE_PREDICTOR, dto.predictor)
                pred_item.setData(_ROLE_STATUS, dto.status)
                pred_item.setToolTip(dto.predictor)

                type_key = _TYPE_KEY_MAP.get(dto.predictor_type, "uni_type_continuous")
                type_item = QTableWidgetItem(tr(type_key))
                type_item.setData(_ROLE_RAW_CODE, dto.predictor_type)

                gini_txt, gini_key = _format_metric(None if is_error else dto.gini)
                gini_item = _NumericTableItem(gini_txt, gini_key)
                gini_item.setData(
                    _ROLE_GINI_NORM,
                    0.0 if (is_error or gini_key == float("-inf")) else abs(gini_key),
                )
                if dto.gini_std is not None and math.isfinite(dto.gini_std):
                    gini_item.setToolTip(f"{gini_txt} ± {dto.gini_std:.4f}")

                ks_txt, ks_key = _format_metric(None if is_error else dto.ks)
                ks_item = _NumericTableItem(ks_txt, ks_key)
                if dto.ks_std is not None and math.isfinite(dto.ks_std):
                    ks_item.setToolTip(f"{ks_txt} ± {dto.ks_std:.4f}")

                auc_txt, auc_key = _format_metric(None if is_error else dto.auc)
                auc_item = _NumericTableItem(auc_txt, auc_key)

                if is_error:
                    leaves_item = _NumericTableItem("—", float("-inf"))
                else:
                    leaves_item = _NumericTableItem(
                        str(int(dto.n_leaves)), float(dto.n_leaves)
                    )

                for num_item in (gini_item, ks_item, auc_item, leaves_item):
                    num_item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )

                mono_key = _MONO_KEY_MAP.get(dto.monotonicity_flag, "uni_mono_na")
                mono_item = QTableWidgetItem(tr(mono_key))
                mono_item.setData(_ROLE_RAW_CODE, dto.monotonicity_flag)
                mono_item.setToolTip(tr(mono_key))

                if is_error and dto.error_detail:
                    splits_text = f"Error: {dto.error_detail}"
                elif dto.split_summary:
                    splits_text = _localize_split_summary(dto.split_summary)
                elif dto.cut_points:
                    splits_text = _format_cuts(dto.cut_points)
                else:
                    splits_text = tr("mrm2_uni_no_cuts")
                splits_item = QTableWidgetItem(splits_text)
                splits_item.setData(_ROLE_RAW_CODE, dto.split_summary)
                splits_item.setToolTip(splits_text)

                self._table.setItem(row_idx, _COL_SELECT, chk_item)
                self._table.setItem(row_idx, _COL_PREDICTOR, pred_item)
                self._table.setItem(row_idx, _COL_TYPE, type_item)
                self._table.setItem(row_idx, _COL_GINI, gini_item)
                self._table.setItem(row_idx, _COL_KS, ks_item)
                self._table.setItem(row_idx, _COL_AUC, auc_item)
                self._table.setItem(row_idx, _COL_LEAVES, leaves_item)
                self._table.setItem(row_idx, _COL_MONOTONICITY, mono_item)
                self._table.setItem(row_idx, _COL_SPLITS, splits_item)

            self._table.setSortingEnabled(True)
            sort_col = _COL_KS if self.active_metric() == "ks" else _COL_GINI
            self._table.sortItems(sort_col, Qt.SortOrder.DescendingOrder)
        finally:
            self._updating_table = False

        has_data = len(coerced) > 0
        self._table.setVisible(has_data)
        self._lbl_empty.setVisible(not has_data)
        self._btn_copy.setEnabled(has_data)
        self._btn_select_all.setEnabled(has_data)
        self._btn_select_none.setEnabled(has_data)
        self._btn_select_top_n.setEnabled(has_data)
        self._spin_top_n.setEnabled(has_data)
        self._update_kpi_strip()
        self._refresh_governance_terminology()
        self._update_study_summary_label()
        self._update_eval_banners()
        self._apply_filters()
        self._ensure_monotonicity_column_width()

    def _row_matches_filters(self, dto: UnivariateRowDTO) -> bool:
        search = self._edt_search.text().strip().casefold()
        if search:
            loc_summary = _localize_split_summary(dto.split_summary).casefold()
            if (
                search not in dto.predictor.casefold()
                and search not in dto.split_summary.casefold()
                and search not in loc_summary
            ):
                return False
        if self._chk_leaves_ge2.isChecked() and dto.n_leaves < 2:
            return False
        min_metric = float(self._spin_min_gini.value())
        if min_metric > 0.0:
            if dto.status == "error" or self._metric_value(dto) < min_metric - 1e-12:
                return False
        type_filter = str(self._combo_type_filter.currentData() or "ALL")
        if type_filter != "ALL" and dto.predictor_type != type_filter:
            return False
        if self._chk_monotonic_only.isChecked():
            if dto.monotonicity_flag not in ("MONOTONIC_INC", "MONOTONIC_DEC"):
                return False
        return True

    def _apply_filters(self) -> None:
        """Apply all in-memory filter controls instantaneously without recalculation."""
        first_visible: int | None = None
        current_row = self._table.currentRow()
        current_still_visible = False

        for row_idx in range(self._table.rowCount()):
            pred_item = self._table.item(row_idx, _COL_PREDICTOR)
            if pred_item is None:
                continue
            pred = str(pred_item.data(_ROLE_PREDICTOR) or pred_item.text())
            dto = self._rows_by_predictor.get(pred)
            visible = True if dto is None else self._row_matches_filters(dto)
            self._table.setRowHidden(row_idx, not visible)
            if visible:
                if first_visible is None:
                    first_visible = row_idx
                if row_idx == current_row:
                    current_still_visible = True

        if not current_still_visible:
            if first_visible is not None:
                self._table.setCurrentCell(first_visible, _COL_PREDICTOR)
            else:
                self._clear_inspector()
        else:
            self._refresh_inspector_for_current_row()

        self._sync_selection_actions()

    def visible_predictors(self) -> tuple[str, ...]:
        """Return currently visible (filtered) predictor names in visual row order."""
        out: list[str] = []
        for row_idx in range(self._table.rowCount()):
            if self._table.isRowHidden(row_idx):
                continue
            pred_item = self._table.item(row_idx, _COL_PREDICTOR)
            if pred_item is None:
                continue
            pred = str(pred_item.data(_ROLE_PREDICTOR) or pred_item.text())
            if pred:
                out.append(pred)
        return tuple(out)

    # --- Selection controls (over filtered rows) --------------------------

    def selected_predictors(self) -> tuple[str, ...]:
        """Return checked valid predictor names in current visual row order."""
        selected: list[str] = []
        for row_idx in range(self._table.rowCount()):
            chk_item = self._table.item(row_idx, _COL_SELECT)
            pred_item = self._table.item(row_idx, _COL_PREDICTOR)
            if chk_item is None or pred_item is None:
                continue
            status = str(chk_item.data(_ROLE_STATUS) or "ok")
            if status == "error":
                continue
            if chk_item.checkState() == Qt.CheckState.Checked:
                pred = str(pred_item.data(_ROLE_PREDICTOR) or pred_item.text())
                if pred:
                    selected.append(pred)
        return tuple(selected)

    def set_predictor_checked(self, predictor: str, checked: bool = True) -> bool:
        """Check or uncheck a single predictor row by name."""
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        found = False
        self._updating_table = True
        try:
            for row_idx in range(self._table.rowCount()):
                chk_item = self._table.item(row_idx, _COL_SELECT)
                if chk_item is None:
                    continue
                if str(chk_item.data(_ROLE_PREDICTOR) or "") == predictor:
                    if str(chk_item.data(_ROLE_STATUS) or "ok") != "error":
                        chk_item.setCheckState(state)
                        found = True
                    break
        finally:
            self._updating_table = False
        if found:
            self._sync_selection_actions()
        return found

    def select_all(self) -> None:
        """Check all currently visible (filtered) valid predictor rows."""
        self._top_n_active = False
        self._updating_table = True
        try:
            for row_idx in range(self._table.rowCount()):
                if self._table.isRowHidden(row_idx):
                    continue
                chk_item = self._table.item(row_idx, _COL_SELECT)
                if chk_item is None:
                    continue
                if str(chk_item.data(_ROLE_STATUS) or "ok") != "error":
                    chk_item.setCheckState(Qt.CheckState.Checked)
        finally:
            self._updating_table = False
        self._sync_selection_actions()

    def select_none(self) -> None:
        """Uncheck all currently visible (filtered) predictor rows."""
        self._top_n_active = False
        self._updating_table = True
        try:
            for row_idx in range(self._table.rowCount()):
                if self._table.isRowHidden(row_idx):
                    continue
                chk_item = self._table.item(row_idx, _COL_SELECT)
                if chk_item is not None:
                    chk_item.setCheckState(Qt.CheckState.Unchecked)
        finally:
            self._updating_table = False
        self._sync_selection_actions()

    def select_top_n(self, n: int | None = None) -> None:
        """Check the top N visible (filtered) valid predictors ranked by active metric."""
        limit = int(self._spin_top_n.value()) if n is None else max(1, int(n))
        self._top_n_active = True
        self._top_n_limit = limit
        visible_dtos: list[UnivariateRowDTO] = []
        for row_idx in range(self._table.rowCount()):
            if self._table.isRowHidden(row_idx):
                continue
            pred_item = self._table.item(row_idx, _COL_PREDICTOR)
            if pred_item is None:
                continue
            pred = str(pred_item.data(_ROLE_PREDICTOR) or pred_item.text())
            dto = self._rows_by_predictor.get(pred)
            if dto is not None and dto.status != "error":
                visible_dtos.append(dto)

        ranked = sorted(
            visible_dtos, key=lambda d: (-self._metric_value(d), d.predictor)
        )
        chosen = {dto.predictor for dto in ranked[:limit]}
        first_checked_item: QTableWidgetItem | None = None
        self._updating_table = True
        try:
            for row_idx in range(self._table.rowCount()):
                if self._table.isRowHidden(row_idx):
                    continue
                chk_item = self._table.item(row_idx, _COL_SELECT)
                if chk_item is None:
                    continue
                pred = str(chk_item.data(_ROLE_PREDICTOR) or "")
                is_valid = str(chk_item.data(_ROLE_STATUS) or "ok") != "error"
                state = (
                    Qt.CheckState.Checked
                    if (is_valid and pred in chosen)
                    else Qt.CheckState.Unchecked
                )
                chk_item.setCheckState(state)
                if state == Qt.CheckState.Checked and first_checked_item is None:
                    first_checked_item = chk_item
        finally:
            self._updating_table = False
        self._sync_selection_actions()
        self._table.scrollToTop()
        if first_checked_item is not None:
            self._table.scrollToItem(
                first_checked_item, QAbstractItemView.ScrollHint.EnsureVisible
            )

    def _on_select_top_n(self) -> None:
        self.select_top_n(int(self._spin_top_n.value()))

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_table:
            return
        if item.column() == _COL_SELECT:
            self._top_n_active = False
            self._sync_selection_actions()

    def _on_cell_double_clicked(self, row: int, col: int) -> None:
        if col == _COL_SELECT:
            return
        pred_item = self._table.item(row, _COL_PREDICTOR)
        if pred_item is None:
            return
        status = str(pred_item.data(_ROLE_STATUS) or "ok")
        if status == "error":
            return
        pred = str(pred_item.data(_ROLE_PREDICTOR) or pred_item.text())
        if pred:
            self.open_trees_requested.emit((pred,))

    def _sync_selection_actions(self) -> None:
        selected = self.selected_predictors()
        n_sel = len(selected)
        n_total = len(self._rows)
        n_shown = sum(
            1 for r in range(self._table.rowCount()) if not self._table.isRowHidden(r)
        )
        has_sel = n_sel > 0
        has_study = bool(
            self._coordinator is not None
            and hasattr(self._coordinator, "has_project_univariate_study")
            and self._coordinator.has_project_univariate_study()
        )
        self._btn_open_selected.setEnabled(has_sel)
        self._btn_export_features.setEnabled(has_sel)
        self._btn_export_bins.setEnabled(has_sel and has_study)
        self._btn_bulk_rules.setEnabled(has_sel and has_study)
        self._lbl_selected_count.setText(
            tr("uni_checked_count_fmt").format(selected=n_sel, shown=n_shown)
        )
        self._lbl_selected_count.setToolTip(
            tr("uni_showing_selected_fmt").format(
                shown=n_shown, total=n_total, selected=n_sel
            )
        )
        if self._coordinator is not None and hasattr(
            self._coordinator, "set_project_univariate_selection"
        ):
            self._coordinator.set_project_univariate_selection(selected)

    # --- Live Right Inspector (Bins/Leaves + Rule Preview) ----------------

    def _on_current_cell_changed(
        self, current_row: int, _col: int, _prev_row: int, _prev_col: int
    ) -> None:
        if current_row >= 0 and not self._table.isRowHidden(current_row):
            self._refresh_inspector_for_row(current_row)

    def _refresh_inspector_for_current_row(self) -> None:
        row = self._table.currentRow()
        if row < 0 or self._table.isRowHidden(row):
            self._clear_inspector()
            return
        self._refresh_inspector_for_row(row)

    def _clear_inspector(self) -> None:
        self._inspected_predictor = None
        self._current_full_rule_text = ""
        self._lbl_insp_predictor.setText(tr("uni_insp_empty"))
        self._lbl_insp_type.setVisible(False)
        self._lbl_insp_metrics.setText("")
        self._lbl_insp_mono.setText("")
        self._bins_table.setRowCount(0)
        self._rule_preview.clear()
        self._btn_copy_rule.setEnabled(False)

    def _refresh_inspector_for_row(self, row: int) -> None:
        pred_item = self._table.item(row, _COL_PREDICTOR)
        if pred_item is None:
            self._clear_inspector()
            return
        pred = str(pred_item.data(_ROLE_PREDICTOR) or pred_item.text())
        dto = self._rows_by_predictor.get(pred)
        if dto is None:
            self._clear_inspector()
            return

        self._inspected_predictor = pred
        self._lbl_insp_predictor.setText(dto.predictor)
        type_key = _TYPE_KEY_MAP.get(dto.predictor_type, "uni_type_continuous")
        self._lbl_insp_type.setText(tr(type_key))
        self._lbl_insp_type.setVisible(True)

        g_txt, _ = _format_metric(None if dto.status == "error" else dto.gini)
        k_txt, _ = _format_metric(None if dto.status == "error" else dto.ks)
        a_txt, _ = _format_metric(None if dto.status == "error" else dto.auc)
        self._lbl_insp_metrics.setText(
            f"Gini: {g_txt}  ·  KS: {k_txt}  ·  AUC: {a_txt}  ·  "
            f"{tr('univariate_col_leaves')}: {dto.n_leaves}"
        )
        mono_key = _MONO_KEY_MAP.get(dto.monotonicity_flag, "uni_mono_na")
        self._lbl_insp_mono.setText(
            f"{tr('univariate_col_monotonicity')}: {tr(mono_key)}"
        )

        self._populate_inspector_bins(pred, dto)
        self._refresh_inspector_rule_preview()

    def _populate_inspector_bins(
        self, predictor: str, dto: UnivariateRowDTO
    ) -> None:
        self._bins_table.setRowCount(0)
        if dto.status == "error" or self._coordinator is None:
            return
        if not hasattr(self._coordinator, "get_project_univariate_bins"):
            return
        if (
            hasattr(self._coordinator, "has_project_univariate_study")
            and not self._coordinator.has_project_univariate_study()
        ):
            return
        try:
            bins: tuple[UnivariateBinRowDTO, ...] = (
                self._coordinator.get_project_univariate_bins([predictor])
            )
        except (KeyError, ValueError, RuntimeError):
            return

        mono_f = _mono_font(8.8)
        mono_fm = QFontMetrics(mono_f)
        self._bins_table.setRowCount(len(bins))
        for idx, b in enumerate(bins):
            node_item = QTableWidgetItem(str(int(b.node_id)))
            node_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            node_item.setFont(mono_f)

            split_item = QTableWidgetItem(b.split_rule)
            split_item.setToolTip(b.split_rule)

            n_item = QTableWidgetItem(f"{int(b.n):,}")
            pct_item = QTableWidgetItem(f"{float(b.pct_pop):.2f}%")
            ev_item = QTableWidgetItem(f"{int(b.n_events):,}")
            pd_item = QTableWidgetItem(f"{float(b.pd) * 100.0:.2f}%")
            logit_txt = (
                "—"
                if b.logit_pd is None or not math.isfinite(b.logit_pd)
                else f"{b.logit_pd:.4f}"
            )
            logit_item = QTableWidgetItem(logit_txt)
            logit_item.setSizeHint(
                QSize(max(88, mono_fm.horizontalAdvance(logit_txt) + 28), 24)
            )

            for num_item in (n_item, pct_item, ev_item, pd_item, logit_item):
                num_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                num_item.setFont(mono_f)

            self._bins_table.setItem(idx, 0, node_item)
            self._bins_table.setItem(idx, 1, split_item)
            self._bins_table.setItem(idx, 2, n_item)
            self._bins_table.setItem(idx, 3, pct_item)
            self._bins_table.setItem(idx, 4, ev_item)
            self._bins_table.setItem(idx, 5, pd_item)
            self._bins_table.setItem(idx, 6, logit_item)

        # Keep numeric columns tight, Split Rule stretched (>= 110px), and Logit unclipped
        self._bins_table.resizeColumnsToContents()
        bins_hdr = self._bins_table.horizontalHeader()
        numeric_w = sum(
            bins_hdr.sectionSize(c) for c in range(len(_BIN_HEADERS)) if c != 1
        )
        if self._bins_table.columnWidth(1) < 110:
            self._bins_table.setMinimumWidth(max(360, numeric_w + 116))

    def _refresh_inspector_rule_preview(self) -> None:
        pred = self._inspected_predictor
        fmt = str(self._combo_rule_fmt.currentData() or "sql")
        self._rule_preview.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth
            if fmt in ("markdown", "decision")
            else QPlainTextEdit.LineWrapMode.NoWrap
        )
        self._rule_highlighter.configure(fmt=fmt, theme=self._theme, rehighlight=False)

        if not pred or self._coordinator is None:
            self._current_full_rule_text = ""
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        dto = self._rows_by_predictor.get(pred)
        if dto is None or dto.status == "error":
            self._current_full_rule_text = ""
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        if not hasattr(self._coordinator, "get_project_univariate_rules_bundle"):
            self._current_full_rule_text = ""
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        if (
            hasattr(self._coordinator, "has_project_univariate_study")
            and not self._coordinator.has_project_univariate_study()
        ):
            self._current_full_rule_text = ""
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        try:
            text = self._coordinator.get_project_univariate_rules_bundle(
                [pred], fmt=fmt
            )
        except (KeyError, ValueError, RuntimeError):
            self._current_full_rule_text = ""
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return

        self._current_full_rule_text = text
        self._render_inspector_rule_text()

    def _render_inspector_rule_text(self) -> None:
        full_text = self._current_full_rule_text
        if not full_text:
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        fmt = str(self._combo_rule_fmt.currentData() or "sql")
        display_text = (
            full_text
            if self._btn_rule_mrm.isChecked()
            else _strip_mrm_header_for_preview(full_text, fmt)
        )
        self._rule_preview.setPlainText(display_text)
        self._rule_highlighter.rehighlight()
        self._btn_copy_rule.setEnabled(bool(full_text.strip()))

    def _on_copy_inspector_rule(self) -> None:
        """Copy the complete MRM-governed rule (always retaining GovernanceStamp header)."""
        text = self._current_full_rule_text or self._rule_preview.toPlainText()
        if not text:
            return
        clip = QApplication.clipboard()
        if clip is not None:
            clip.setText(text)
        self._show_inline_status(tr("uni_status_rule_copied"))

    # --- Bulk Actions (Bins CSV, Bulk Rules, Features, Workbench) ---------

    def export_selected_bins_csv(
        self, output_path: str | Path, *, overwrite: bool = True
    ) -> dict[str, object] | None:
        """Export consolidated bins CSV for all checked predictors."""
        preds = self.selected_predictors()
        if (
            not preds
            or self._coordinator is None
            or not hasattr(self._coordinator, "export_project_univariate_bins_csv")
        ):
            return None
        res = self._coordinator.export_project_univariate_bins_csv(
            str(output_path), predictors=list(preds), overwrite=overwrite
        )
        self._show_inline_status(
            tr("uni_status_bins_exported_fmt").format(
                name=Path(str(output_path)).name,
                n=int(res.get("n_rows", 0)),  # type: ignore[arg-type]
            )
        )
        return res

    def _on_export_bins_csv_clicked(self) -> None:
        preds = self.selected_predictors()
        if not preds:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("uni_export_bins_title"),
            "univariate_bins.csv",
            tr("uni_exp_filter_csv"),
        )
        if not path:
            return
        try:
            self.export_selected_bins_csv(path, overwrite=True)
        except (KeyError, ValueError, RuntimeError, OSError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)

    def build_bulk_rules(self, fmt: str = "sql") -> str:
        """Build unified rules bundle with full MRM header across checked predictors."""
        preds = self.selected_predictors()
        if (
            not preds
            or self._coordinator is None
            or not hasattr(self._coordinator, "get_project_univariate_rules_bundle")
        ):
            return ""
        return self._coordinator.get_project_univariate_rules_bundle(
            list(preds), fmt=fmt
        )

    def copy_bulk_rules(self, fmt: str = "sql") -> str:
        """Copy unified bulk rules for all checked predictors to clipboard."""
        text = self.build_bulk_rules(fmt=fmt)
        if text:
            clip = QApplication.clipboard()
            if clip is not None:
                clip.setText(text)
            self._show_inline_status(
                tr("uni_status_bulk_rules_copied_fmt").format(
                    fmt=fmt.upper(), n=len(self.selected_predictors())
                )
            )
        return text

    def save_bulk_rules(self, output_path: str | Path, fmt: str = "sql") -> Path | None:
        """Save unified bulk rules for all checked predictors atomically (UTF-8 LF)."""
        text = self.build_bulk_rules(fmt=fmt)
        if not text:
            return None
        written = _write_text_atomic(text, output_path)
        self._show_inline_status(
            tr("uni_status_bulk_rules_saved_fmt").format(
                name=written.name, n=len(self.selected_predictors())
            )
        )
        return written

    def _on_bulk_copy_rules(self, fmt: str) -> None:
        try:
            self.copy_bulk_rules(fmt=fmt)
        except (KeyError, ValueError, RuntimeError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)

    def _on_bulk_save_rules(self, fmt: str) -> None:
        ext_map = {code: ext for code, _key, ext in _RULE_FORMATS}
        ext = ext_map.get(fmt, ".txt")
        filter_map = {
            "sql": tr("uni_exp_filter_sql"),
            "python": tr("uni_filter_python"),
            "decision": tr("uni_filter_decision"),
            "markdown": tr("uni_filter_markdown"),
        }
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("uni_save_bulk_rules_title"),
            f"univariate_rules_bundle{ext}",
            filter_map.get(fmt, tr("uni_filter_decision")),
        )
        if not path:
            return
        try:
            self.save_bulk_rules(path, fmt=fmt)
        except (KeyError, ValueError, RuntimeError, OSError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)

    def _on_open_selected_clicked(self) -> None:
        preds = self.selected_predictors()
        if preds:
            self.open_trees_requested.emit(preds)

    def _on_export_features_clicked(self) -> None:
        preds = self.selected_predictors()
        if preds:
            self.export_features_requested.emit(preds)

    def _on_copy_tsv(self) -> None:
        """Copy all visible data rows (excluding checkbox column 0) as formula-safe TSV."""
        if self._table.rowCount() <= 0:
            return
        self._table.setColumnHidden(_COL_SELECT, True)
        prev_sel = self._table.selectedRanges()
        self._table.clearSelection()
        try:
            tsv = format_table_to_tsv(self._table, sanitize_formulas=True)
            if tsv:
                clip = QApplication.clipboard()
                if clip is not None:
                    clip.setText(tsv)
            else:
                copy_table_to_tsv(self._table)
        finally:
            self._table.setColumnHidden(_COL_SELECT, False)
            for rng in prev_sel:
                self._table.setRangeSelected(rng, True)

    def _show_inline_status(self, message: str) -> None:
        self._lbl_status.setText(message)

    # --- Banners, Theme, i18n, and Lifecycle ------------------------------

    def _update_eval_banners(self) -> None:
        basis = str(self._eval_meta.get("eval_basis") or "")
        is_unval = bool(
            self._eval_meta.get("is_unvalidated", basis == "in_sample")
        )
        if not basis and self._rows:
            basis = self._rows[0].eval_basis
            is_unval = self._rows[0].is_unvalidated

        if not self._rows and not basis:
            self._eval_banner.setVisible(False)
            self._in_sample_banner.setVisible(False)
            return

        if is_unval or basis == "in_sample":
            self._eval_banner.setVisible(False)
            self._in_sample_banner.setVisible(True)
            self._lbl_in_sample_msg.setText(tr("uni_banner_in_sample"))
            _repolish(self._in_sample_banner)
            return

        self._in_sample_banner.setVisible(False)
        self._eval_banner.setVisible(True)
        if basis == "cv_kfold":
            cv_k = self._eval_meta.get("cv_k")
            if isinstance(cv_k, int) and cv_k >= 2:
                self._lbl_eval_banner.setText(
                    tr("uni_banner_cv_k_fmt").format(k=cv_k)
                )
            else:
                self._lbl_eval_banner.setText(tr("uni_banner_cv"))
        else:
            self._lbl_eval_banner.setText(tr("uni_banner_oos"))
        _repolish(self._eval_banner)

    def _refresh_candidate_icons(self) -> None:
        icon_cache = {
            t_code: load_icon(icon_name, theme=self._theme, size=14)
            for t_code, icon_name in _TYPE_ICON_MAP.items()
        }
        self._updating_candidates = True
        try:
            for idx in range(self._cand_list.count()):
                item = self._cand_list.item(idx)
                if item is None:
                    continue
                ptype = str(item.data(_ROLE_CAND_TYPE) or "CONTINUOUS")
                icon = icon_cache.get(ptype)
                if icon is not None:
                    item.setIcon(icon)
        finally:
            self._updating_candidates = False

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_brand_icon(theme=self._theme))
        self._btn_toggle_config.setIcon(load_icon("dock-left", theme=self._theme))
        self._btn_refresh.setIcon(
            load_icon("train", theme=self._theme, color_token="ACCENT_FG")
        )
        self._btn_copy.setIcon(load_icon("copy-tsv", theme=self._theme))
        self._btn_copy_rule.setIcon(load_icon("copy-tsv", theme=self._theme))
        self._btn_export_bins.setIcon(load_icon("export", theme=self._theme))
        self._btn_bulk_rules.setIcon(load_icon("export", theme=self._theme))
        self._btn_export_features.setIcon(load_icon("export", theme=self._theme))
        self._btn_open_selected.setIcon(load_icon("new-model", theme=self._theme))
        warn_icon = load_icon(
            "warning-amber", theme=self._theme, color_token="STATUS_WARN_FG"
        )
        self._lbl_warn_icon.setPixmap(warn_icon.pixmap(16, 16))
        self._lbl_maj_icon.setPixmap(warn_icon.pixmap(16, 16))
        self._refresh_candidate_icons()

    def _ensure_monotonicity_column_width(self) -> None:
        """Ensure the Monotonicity column header text (e.g. 'Monotonicidad') is never clipped."""
        self._table.resizeColumnToContents(_COL_MONOTONICITY)
        header = self._table.horizontalHeader()
        hdr_item = self._table.horizontalHeaderItem(_COL_MONOTONICITY)
        hdr_text = (
            hdr_item.text()
            if hdr_item is not None and hdr_item.text()
            else tr("univariate_col_monotonicity")
        )
        hdr_font = QFont(header.font())
        hdr_font.setWeight(QFont.Weight.DemiBold)
        min_w = QFontMetrics(hdr_font).horizontalAdvance(hdr_text) + 28
        if header.sectionSize(_COL_MONOTONICITY) < min_w:
            header.resizeSection(_COL_MONOTONICITY, min_w)

    def set_theme(self, theme: str) -> None:
        """Apply active theme live to delegates, icons, highlighter, tables, and inspector."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self._gini_delegate.set_theme(theme)
        self._table_check_delegate.set_theme(theme)
        self._cand_check_delegate.set_theme(theme)
        fmt = str(self._combo_rule_fmt.currentData() or "sql")
        self._rule_highlighter.configure(fmt=fmt, theme=theme)
        self._refresh_icons()
        _repolish(self)
        for widget in (
            self._config_tabs,
            self._inspector_tabs,
            self._eval_banner,
            self._in_sample_banner,
            self._majority_banner,
            self._inspector_pane,
            self._insp_header,
        ):
            _repolish(widget)
        self._table.viewport().update()
        self._table.horizontalHeader().viewport().update()
        self._cand_list.viewport().update()
        self._bins_table.viewport().update()
        self._tbl_class_labels.viewport().update()
        self._rule_preview.viewport().update()
        self._inspector_pane.update()
        self._ensure_monotonicity_column_width()
        self.update()

    def retheme(self, theme: str) -> None:
        """Alias of ``set_theme`` for panel-level theme synchronization."""
        self.set_theme(theme)

    def _retranslate_table_cells(self) -> None:
        """Retranslate localized Type and Monotonicity cell texts in-place."""
        self._updating_table = True
        try:
            for row_idx in range(self._table.rowCount()):
                type_item = self._table.item(row_idx, _COL_TYPE)
                if type_item is not None:
                    code = str(type_item.data(_ROLE_RAW_CODE) or "")
                    if code in _TYPE_KEY_MAP:
                        type_item.setText(tr(_TYPE_KEY_MAP[code]))
                mono_item = self._table.item(row_idx, _COL_MONOTONICITY)
                if mono_item is not None:
                    code = str(mono_item.data(_ROLE_RAW_CODE) or "")
                    if code in _MONO_KEY_MAP:
                        label = tr(_MONO_KEY_MAP[code])
                        mono_item.setText(label)
                        mono_item.setToolTip(label)
                splits_item = self._table.item(row_idx, _COL_SPLITS)
                if splits_item is not None:
                    raw_sum = str(splits_item.data(_ROLE_RAW_CODE) or "")
                    if raw_sum == "No split (1 leaf)":
                        loc_sum = _localize_split_summary(raw_sum)
                        splits_item.setText(loc_sum)
                        splits_item.setToolTip(loc_sum)
        finally:
            self._updating_table = False

    def retranslate_ui(self) -> None:
        """Refresh all localized strings without losing rows, filters, or selection."""
        self.setWindowTitle(tr("univariate_title"))

        # Left Configuration Dock (2-tab calm drawer)
        dock_title = tr("uni_dock_config_title")
        self._config_dock.setWindowTitle(dock_title)
        self._dock_config_title.setText(dock_title)
        self._btn_toggle_config.setText(tr("uni_btn_toggle_config"))
        self._config_tabs.setTabText(0, tr("uni_tab_variables"))
        self._config_tabs.setTabText(1, tr("uni_tab_parameters"))

        self._lbl_sec_target.setText(tr("uni_sec_target"))
        self._lbl_target.setText(tr("uni_cfg_target"))
        if (
            self._combo_target.count() > 0
            and str(self._combo_target.itemData(0) or "") == ""
        ):
            self._combo_target.blockSignals(True)
            try:
                self._combo_target.setItemText(0, tr("uni_target_placeholder"))
            finally:
                self._combo_target.blockSignals(False)
        self._lbl_target_class.setText(tr("uni_cfg_target_class"))
        self._lbl_class_labels.setText(tr("uni_cfg_class_labels"))
        self._tbl_class_labels.setHorizontalHeaderLabels(
            [tr("uni_cls_col_value"), tr("uni_cls_col_label")]
        )
        self._refresh_default_class_labels_if_unedited()

        self._lbl_sec_candidates.setText(tr("uni_sec_candidates"))
        self._edt_cand_search.setPlaceholderText(tr("uni_cand_search_ph"))
        self._btn_cand_all.setText(tr("uni_btn_select_all"))
        self._btn_cand_none.setText(tr("uni_btn_select_none"))

        self._lbl_engine.setText(tr("uni_cfg_engine"))
        if (
            self._combo_engine.count() > 0
            and str(self._combo_engine.itemData(0) or "") == ""
        ):
            self._combo_engine.blockSignals(True)
            try:
                self._combo_engine.setItemText(0, tr("uni_engine_placeholder"))
            finally:
                self._combo_engine.blockSignals(False)
        self._lbl_depth.setText(tr("mrm2_uni_depth_label"))
        self._lbl_validation.setText(tr("uni_cfg_validation"))
        self._lbl_governance.setText(tr("uni_cfg_governance"))
        self._lbl_train_pct.setText(tr("uni_param_train_pct"))
        self._lbl_cv_k.setText(tr("uni_param_cv_k"))
        self._lbl_seed.setText(tr("uni_param_seed"))
        self._lbl_min_child_size.setText(tr("uni_param_min_child_size"))
        self._btn_refresh.setText(tr("uni_btn_compute"))
        self._btn_cancel.setText(tr("uni_btn_cancel"))

        self._refresh_validation_combo_labels()

        # Flat Statistical Summary Strip
        self._lbl_kpi_eval_cap.setText(f"{tr('uni_kpi_evaluated')}:")
        self._lbl_kpi_splits_cap.setText(f"{tr('uni_kpi_with_splits')}:")
        self._lbl_kpi_mono_cap.setText(f"{tr('uni_kpi_monotonic')}:")
        self._update_kpi_metric_caption()

        # Row 2 Filter | Selection Bar
        self._lbl_filter_group.setText(tr("uni_bar_filter_label"))
        self._lbl_select_group.setText(tr("uni_bar_select_label"))
        self._edt_search.setPlaceholderText(tr("uni_filter_search_ph"))
        self._chk_leaves_ge2.setText(tr("uni_filter_leaves_ge2"))
        self._chk_monotonic_only.setText(tr("uni_filter_monotonic_only"))
        self._lbl_min_gini.setText("≥")
        self._lbl_type_filter.setText(tr("uni_filter_type_label"))
        self._combo_type_filter.blockSignals(True)
        try:
            for idx, (_code, key) in enumerate(_TYPE_FILTERS):
                self._combo_type_filter.setItemText(idx, tr(key))
        finally:
            self._combo_type_filter.blockSignals(False)
        self._btn_select_top_n.setText(tr("uni_btn_select_top_n"))
        self._btn_select_all.setText(tr("uni_btn_select_all_results"))
        self._btn_select_none.setText(tr("uni_btn_clear_results"))

        # Master table & Inspector
        self._lbl_empty.setText(
            tr("uni_empty_ready")
            if self._cand_list.count() > 0
            else tr("univariate_empty")
        )
        self._table.setHorizontalHeaderLabels([tr(key) for key in _HEADERS])
        self._retranslate_table_cells()
        self._ensure_monotonicity_column_width()

        self._inspector_tabs.setTabText(0, tr("uni_insp_bins_title"))
        self._refresh_governance_terminology()
        self._inspector_tabs.setTabText(1, tr("uni_insp_rule_title"))
        self._combo_rule_fmt.blockSignals(True)
        try:
            for idx, (_code, key, _ext) in enumerate(_RULE_FORMATS):
                self._combo_rule_fmt.setItemText(idx, tr(key))
        finally:
            self._combo_rule_fmt.blockSignals(False)
        self._btn_rule_clean.setText(tr("uni_rule_mode_clean"))
        self._btn_rule_clean.setToolTip(tr("uni_rule_mode_clean_tip"))
        self._btn_rule_mrm.setText(tr("uni_rule_mode_mrm"))
        self._btn_rule_mrm.setToolTip(tr("uni_rule_mode_mrm_tip"))
        self._btn_copy_rule.setText(tr("uni_btn_copy_rule"))

        # Bottom bulk actions
        self._btn_copy.setText(tr("mrm2_btn_copy_tsv"))
        self._btn_export_bins.setText(tr("uni_btn_export_bins"))
        self._btn_bulk_rules.setText(tr("uni_btn_bulk_rules"))
        for code, key, _ext in _RULE_FORMATS:
            fmt_name = tr(key)
            self._bulk_copy_actions[code].setText(
                tr("uni_bulk_copy_fmt").format(fmt=fmt_name)
            )
            self._bulk_save_actions[code].setText(
                tr("uni_bulk_save_fmt").format(fmt=fmt_name)
            )
        self._btn_export_features.setText(tr("uni_btn_export_features"))
        self._btn_open_selected.setText(tr("uni_btn_open_selected"))
        self._btn_close.setText(tr("mrm2_btn_close"))

        self._update_majority_warning()
        self._update_candidate_counter()
        self._update_study_summary_label()
        self._update_eval_banners()
        self._refresh_inspector_for_current_row()
        self._sync_selection_actions()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def closeEvent(self, event: QCloseEvent) -> None:
        self._stop_screening_worker()
        self._detach_bus()
        self.window_closed.emit()
        super().closeEvent(event)


UnivariateDialogV2 = UnivariateDialog
UnivariateStudioWindow = UnivariateDialog
