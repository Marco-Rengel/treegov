"""Layer L2 Project-Level Master-Detail Univariate Screening Studio (DEC-56..59).

Architectural contract (docs/9.0 §4.1-§4.5, DEC-08, DEC-10, DEC-35, DEC-56..59):
- Pure Layer L2 modal QDialog: zero backend_v3, numpy, pandas, or scipy imports.
- Operates at the Project / Dataset level via SessionCoordinator's session-independent
  univariate study cache, usable immediately from DATA_LOADED without requiring
  a prior multivariate model and completely decoupled from active univariate child tabs.
- Master-Detail horizontal QSplitter layout (~58% / 42%, scalable to 1,000+ variables):
  - Row 1: Compact study configuration (Target, Engine, Max depth, Validation,
    Governance, Compute).
  - Row 2: Instant in-memory filter bar (name search, Leaves >= 2, Gini >= threshold,
    Type filter, Monotonic only) + filtered selection shortcuts (All, None, Top N) +
    live counter ("Showing X of Y · Z selected").
  - Left Master Table: 9 sortable columns with palette-driven Gini visual bar
    delegate (zero inline hex literals) and clean semantic monotonicity text.
  - Right Live Inspector: header summary, Bins/Leaves mini-table (Node, Split Rule,
    n, % Pop, Events, PD %, Logit), and live single-predictor Rule Preview
    (SQL / Python / Decision / Markdown) with 1-click Copy Rule.
  - Bottom Bulk Actions: Copy Table (TSV), Export Bins (CSV), Bulk Rules...
    (copy or save SQL/Python/Decision/Markdown), Export Features..., Open in
    Workbench, Close.
- Zero inline hex colors, zero hardcoded light icons, zero production asserts,
  zero WOE/IV, and idempotent language_bus detachment (MAY-04).
"""

from __future__ import annotations

import math
import os
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QLocale, QModelIndex, QRect, Qt, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QKeySequence,
    QPainter,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from frontend_v3.clipboard_utils import (
    copy_table_to_tsv,
    format_table_to_tsv,
    install_table_copy_shortcut,
)
from frontend_v3.i18n import disconnect_language_bus, language_bus, tr
from frontend_v3.icons import load_icon
from frontend_v3.rules_panel_v2 import _RulesSyntaxHighlighter
from frontend_v3.theme import PALETTES, available_themes
from frontend_v3.view_models import (
    GovernanceStamp,
    UnivariateBinRowDTO,
    UnivariateRowDTO,
)

__all__ = ["UnivariateDialog", "UnivariateDialogV2"]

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
            # Let style draw standard background (selection / alternating row)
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


class UnivariateDialog(QDialog):
    """Modal Layer L2 Master-Detail Univariate Screening Studio (DEC-56..59)."""

    open_trees_requested = Signal(object)
    export_features_requested = Signal(object)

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
        self._updating_table = False
        self._bus_connected = False

        self.setObjectName("univariateDialogV2")
        self.setModal(True)
        self.resize(1120, 680)
        self.setMinimumSize(920, 540)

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
    def inspector_bins_table(self) -> QTableWidget:
        """Return the right-pane Bins / Leaves QTableWidget."""
        return self._bins_table

    @property
    def inspector_rule_preview(self) -> QPlainTextEdit:
        """Return the right-pane Rule Preview QPlainTextEdit."""
        return self._rule_preview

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

    def current_max_depth(self) -> int:
        """Return the active Max depth spinbox value."""
        return int(self._spin_depth.value())

    def current_study_config(self) -> dict[str, object]:
        """Return the active Row-1 study configuration values."""
        return {
            "target_col": str(self._combo_target.currentData() or self._combo_target.currentText() or ""),
            "method": str(self._combo_engine.currentData() or "CHAID_EXHAUSTIVE"),
            "max_depth": int(self._spin_depth.value()),
            "validation_scheme": str(self._combo_validation.currentData() or "holdout"),
            "governance_mode": str(self._combo_governance.currentData() or "BANKING"),
        }

    # --- UI construction --------------------------------------------------

    def _build_ui(self, *, max_depth: int) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Row 1: Compact Study Configuration Bar
        cfg_bar = QFrame(self)
        cfg_bar.setObjectName("uniStudyConfigBar")
        cfg_row = QHBoxLayout(cfg_bar)
        cfg_row.setContentsMargins(8, 6, 8, 6)
        cfg_row.setSpacing(8)

        self._lbl_target = QLabel(cfg_bar)
        self._combo_target = QComboBox(cfg_bar)
        self._combo_target.setObjectName("uniTargetCombo")
        self._combo_target.setMinimumWidth(130)

        self._lbl_engine = QLabel(cfg_bar)
        self._combo_engine = QComboBox(cfg_bar)
        self._combo_engine.setObjectName("uniEngineCombo")
        for code, label in _ENGINES:
            self._combo_engine.addItem(label, code)
        self._combo_engine.setCurrentIndex(1)  # Default CHAID_EXHAUSTIVE

        self._lbl_depth = QLabel(cfg_bar)
        self._spin_depth = QSpinBox(cfg_bar)
        self._spin_depth.setObjectName("univariateDepthSpin")
        self._spin_depth.setLocale(QLocale.c())
        self._spin_depth.setRange(1, 6)
        self._spin_depth.setValue(max(1, min(6, int(max_depth))))

        self._lbl_validation = QLabel(cfg_bar)
        self._combo_validation = QComboBox(cfg_bar)
        self._combo_validation.setObjectName("uniValidationCombo")
        for code, _key in _VALIDATIONS:
            self._combo_validation.addItem("", code)

        self._lbl_governance = QLabel(cfg_bar)
        self._combo_governance = QComboBox(cfg_bar)
        self._combo_governance.setObjectName("uniGovernanceCombo")
        for mode in _GOVERNANCE_MODES:
            self._combo_governance.addItem(mode, mode)

        self._btn_refresh = QPushButton(cfg_bar)
        self._btn_refresh.setObjectName("btnRefreshUnivariate")
        self._btn_refresh.setProperty("primary", True)
        self._btn_refresh.setEnabled(self._coordinator is not None)
        self._btn_refresh.clicked.connect(self._load_from_coordinator)

        cfg_row.addWidget(self._lbl_target)
        cfg_row.addWidget(self._combo_target)
        cfg_row.addWidget(self._lbl_engine)
        cfg_row.addWidget(self._combo_engine)
        cfg_row.addWidget(self._lbl_depth)
        cfg_row.addWidget(self._spin_depth)
        cfg_row.addWidget(self._lbl_validation)
        cfg_row.addWidget(self._combo_validation)
        cfg_row.addWidget(self._lbl_governance)
        cfg_row.addWidget(self._combo_governance)
        cfg_row.addStretch(1)
        cfg_row.addWidget(self._btn_refresh)
        layout.addWidget(cfg_bar)

        # Row 2: Instant In-Memory Filter & Filtered Selection Bar
        flt_bar = QFrame(self)
        flt_bar.setObjectName("uniFilterBar")
        flt_row = QHBoxLayout(flt_bar)
        flt_row.setContentsMargins(8, 5, 8, 5)
        flt_row.setSpacing(8)

        self._edt_search = QLineEdit(flt_bar)
        self._edt_search.setObjectName("uniFilterSearch")
        self._edt_search.setClearButtonEnabled(True)
        self._edt_search.setMinimumWidth(160)
        self._edt_search.setMaximumWidth(220)
        self._edt_search.textChanged.connect(self._apply_filters)

        self._chk_leaves_ge2 = QCheckBox(flt_bar)
        self._chk_leaves_ge2.setObjectName("chkUniLeavesGe2")
        self._chk_leaves_ge2.toggled.connect(self._apply_filters)

        self._lbl_min_gini = QLabel(flt_bar)
        self._spin_min_gini = QDoubleSpinBox(flt_bar)
        self._spin_min_gini.setObjectName("spinUniMinGini")
        self._spin_min_gini.setLocale(QLocale.c())
        self._spin_min_gini.setDecimals(2)
        self._spin_min_gini.setRange(0.0, 1.0)
        self._spin_min_gini.setSingleStep(0.05)
        self._spin_min_gini.setValue(0.0)
        self._spin_min_gini.setFixedWidth(68)
        self._spin_min_gini.valueChanged.connect(self._apply_filters)

        self._lbl_type_filter = QLabel(flt_bar)
        self._combo_type_filter = QComboBox(flt_bar)
        self._combo_type_filter.setObjectName("comboUniTypeFilter")
        for code, _key in _TYPE_FILTERS:
            self._combo_type_filter.addItem("", code)
        self._combo_type_filter.currentIndexChanged.connect(self._apply_filters)

        self._chk_monotonic_only = QCheckBox(flt_bar)
        self._chk_monotonic_only.setObjectName("chkUniMonotonicOnly")
        self._chk_monotonic_only.toggled.connect(self._apply_filters)

        self._lbl_quick_sel = QLabel(flt_bar)
        self._lbl_quick_sel.setProperty("role", "secondary")

        self._btn_select_all = QPushButton(flt_bar)
        self._btn_select_all.setObjectName("btnUniSelectAll")
        self._btn_select_all.clicked.connect(self.select_all)

        self._btn_select_none = QPushButton(flt_bar)
        self._btn_select_none.setObjectName("btnUniSelectNone")
        self._btn_select_none.clicked.connect(self.select_none)

        self._spin_top_n = QSpinBox(flt_bar)
        self._spin_top_n.setObjectName("univariateTopNSpin")
        self._spin_top_n.setLocale(QLocale.c())
        self._spin_top_n.setRange(1, 999)
        self._spin_top_n.setValue(5)
        self._spin_top_n.setFixedWidth(56)

        self._btn_select_top_n = QPushButton(flt_bar)
        self._btn_select_top_n.setObjectName("btnUniSelectTopN")
        self._btn_select_top_n.clicked.connect(self._on_select_top_n)

        self._lbl_selected_count = QLabel(flt_bar)
        self._lbl_selected_count.setObjectName("univariateSelectedCountLabel")
        self._lbl_selected_count.setProperty("role", "secondary")

        flt_row.addWidget(self._edt_search)
        flt_row.addWidget(self._chk_leaves_ge2)
        flt_row.addWidget(self._lbl_min_gini)
        flt_row.addWidget(self._spin_min_gini)
        flt_row.addWidget(self._lbl_type_filter)
        flt_row.addWidget(self._combo_type_filter)
        flt_row.addWidget(self._chk_monotonic_only)
        flt_row.addSpacing(6)
        flt_row.addWidget(self._lbl_quick_sel)
        flt_row.addWidget(self._btn_select_all)
        flt_row.addWidget(self._btn_select_none)
        flt_row.addWidget(self._spin_top_n)
        flt_row.addWidget(self._btn_select_top_n)
        flt_row.addStretch(1)
        flt_row.addWidget(self._lbl_selected_count)
        layout.addWidget(flt_bar)

        # Evaluation & Warning Banners
        self._eval_banner = QFrame(self)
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

        self._in_sample_banner = QFrame(self)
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

        self._lbl_error = QLabel(self)
        self._lbl_error.setObjectName("univariateErrorLabel")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        # Central Master-Detail Horizontal QSplitter (~58% / 42%)
        self._splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._splitter.setObjectName("uniMasterDetailSplitter")
        self._splitter.setChildrenCollapsible(False)

        # Left Pane: Master Screening Table
        left_pane = QWidget(self._splitter)
        left_lay = QVBoxLayout(left_pane)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(4)

        self._lbl_empty = QLabel(left_pane)
        self._lbl_empty.setObjectName("univariateEmptyLabel")
        self._lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_empty.setWordWrap(True)
        self._lbl_empty.setVisible(False)
        left_lay.addWidget(self._lbl_empty)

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
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_COL_SPLITS, QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)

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

        # Inspector Header Card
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

        # Inspector Bins / Leaves Mini-Table
        self._lbl_insp_bins_title = QLabel(self._inspector_pane)
        self._lbl_insp_bins_title.setObjectName("lblUniInspBinsTitle")
        self._lbl_insp_bins_title.setProperty("role", "accent")
        insp_lay.addWidget(self._lbl_insp_bins_title)

        self._bins_table = QTableWidget(0, len(_BIN_HEADERS), self._inspector_pane)
        self._bins_table.setObjectName("uniInspectorBinsTable")
        self._bins_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._bins_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._bins_table.setAlternatingRowColors(True)
        self._bins_table.verticalHeader().setVisible(False)
        bins_hdr = self._bins_table.horizontalHeader()
        for col in range(len(_BIN_HEADERS)):
            bins_hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        bins_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        install_table_copy_shortcut(self._bins_table)
        insp_lay.addWidget(self._bins_table, 5)

        # Inspector Rule Preview + Format Combo + Copy Rule Button
        rule_hdr = QHBoxLayout()
        rule_hdr.setContentsMargins(0, 2, 0, 0)
        rule_hdr.setSpacing(6)
        self._lbl_insp_rule_title = QLabel(self._inspector_pane)
        self._lbl_insp_rule_title.setObjectName("lblUniInspRuleTitle")
        self._lbl_insp_rule_title.setProperty("role", "accent")

        self._combo_rule_fmt = QComboBox(self._inspector_pane)
        self._combo_rule_fmt.setObjectName("comboUniInspRuleFmt")
        for code, _key, _ext in _RULE_FORMATS:
            self._combo_rule_fmt.addItem("", code)
        self._combo_rule_fmt.currentIndexChanged.connect(
            self._refresh_inspector_rule_preview
        )

        self._btn_copy_rule = QPushButton(self._inspector_pane)
        self._btn_copy_rule.setObjectName("btnUniCopyRule")
        self._btn_copy_rule.setEnabled(False)
        self._btn_copy_rule.clicked.connect(self._on_copy_inspector_rule)

        rule_hdr.addWidget(self._lbl_insp_rule_title, 1)
        rule_hdr.addWidget(self._combo_rule_fmt, 0)
        rule_hdr.addWidget(self._btn_copy_rule, 0)
        insp_lay.addLayout(rule_hdr)

        self._rule_preview = QPlainTextEdit(self._inspector_pane)
        self._rule_preview.setObjectName("uniInspectorRulePreview")
        self._rule_preview.setReadOnly(True)
        self._rule_preview.setFont(_mono_font(8.8))
        self._rule_preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._rule_highlighter = _RulesSyntaxHighlighter(
            self._rule_preview.document(), fmt="sql", theme=self._theme
        )
        insp_lay.addWidget(self._rule_preview, 4)

        self._splitter.addWidget(self._inspector_pane)
        self._splitter.setSizes([650, 450])
        self._splitter.setStretchFactor(0, 58)
        self._splitter.setStretchFactor(1, 42)
        layout.addWidget(self._splitter, 1)

        # Inline status feedback strip
        self._lbl_status = QLabel(self)
        self._lbl_status.setObjectName("univariateStatusLabel")
        self._lbl_status.setProperty("role", "secondary")
        self._lbl_status.setVisible(False)
        layout.addWidget(self._lbl_status)

        # Bottom Bulk Actions Bar
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        self._btn_copy = QPushButton(self)
        self._btn_copy.setObjectName("btnCopyUnivariateTsv")
        self._btn_copy.clicked.connect(self._on_copy_tsv)

        self._btn_export_bins = QPushButton(self)
        self._btn_export_bins.setObjectName("btnExportUnivariateBins")
        self._btn_export_bins.setEnabled(False)
        self._btn_export_bins.clicked.connect(self._on_export_bins_csv_clicked)

        self._btn_bulk_rules = QPushButton(self)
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

        self._btn_export_features = QPushButton(self)
        self._btn_export_features.setObjectName("btnExportUnivariateFeatures")
        self._btn_export_features.setEnabled(False)
        self._btn_export_features.clicked.connect(self._on_export_features_clicked)

        self._btn_open_selected = QPushButton(self)
        self._btn_open_selected.setObjectName("btnOpenSelectedUnivariate")
        self._btn_open_selected.setEnabled(False)
        self._btn_open_selected.clicked.connect(self._on_open_selected_clicked)

        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnCloseUnivariate")
        self._btn_close.clicked.connect(self.accept)

        btn_row.addWidget(self._btn_copy)
        btn_row.addWidget(self._btn_export_bins)
        btn_row.addWidget(self._btn_bulk_rules)
        btn_row.addStretch(1)
        btn_row.addWidget(self._btn_export_features)
        btn_row.addWidget(self._btn_open_selected)
        btn_row.addWidget(self._btn_close)
        layout.addLayout(btn_row)

    # --- Coordinator bootstrap & study computation ------------------------

    def _populate_target_combo(self, columns: Sequence[str]) -> None:
        self._combo_target.blockSignals(True)
        try:
            self._combo_target.clear()
            for col in columns:
                self._combo_target.addItem(str(col), str(col))
        finally:
            self._combo_target.blockSignals(False)

    def _apply_study_config_to_controls(self, cfg: Mapping[str, object]) -> None:
        target_col = str(cfg.get("target_col") or "")
        if target_col:
            idx = self._combo_target.findData(target_col)
            if idx < 0:
                self._combo_target.addItem(target_col, target_col)
                idx = self._combo_target.findData(target_col)
            if idx >= 0:
                self._combo_target.setCurrentIndex(idx)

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

        gov = str(cfg.get("governance_mode") or "BANKING").strip().upper()
        gov_idx = self._combo_governance.findData(gov)
        if gov_idx < 0 and gov == "CUSTOM":
            self._combo_governance.addItem("CUSTOM", "CUSTOM")
            gov_idx = self._combo_governance.findData("CUSTOM")
        if gov_idx >= 0:
            self._combo_governance.setCurrentIndex(gov_idx)

    def _init_from_coordinator(self) -> None:
        if self._coordinator is None:
            return
        if hasattr(self._coordinator, "get_project_dataset_columns"):
            try:
                cols = self._coordinator.get_project_dataset_columns()
                self._populate_target_combo(cols)
            except (KeyError, ValueError, RuntimeError):
                pass

        cached = (
            self._coordinator.get_cached_project_univariate_study()
            if hasattr(self._coordinator, "get_cached_project_univariate_study")
            else None
        )
        if isinstance(cached, Mapping):
            cfg = cached.get("config")
            if isinstance(cfg, Mapping):
                self._apply_study_config_to_controls(cfg)
            rows = cached.get("rows", ())
            meta = cached.get("meta")
            self.set_data(
                rows if isinstance(rows, Sequence) else (),
                eval_meta=meta if isinstance(meta, Mapping) else None,
            )
            sel = cached.get("selected", ())
            if isinstance(sel, Sequence) and not isinstance(sel, (str, bytes)):
                for pred in sel:
                    self.set_predictor_checked(str(pred), True)
            return

        if hasattr(self._coordinator, "get_default_univariate_study_config"):
            try:
                defaults = self._coordinator.get_default_univariate_study_config()
            except (KeyError, ValueError, RuntimeError):
                defaults = {}
            self._apply_study_config_to_controls(defaults)
            if defaults.get("has_multivariate_model"):
                self._load_from_coordinator()
            else:
                self.set_data(())
            return

        self._load_from_coordinator()

    def _load_from_coordinator(self) -> None:
        if self._coordinator is None:
            return
        self._lbl_error.setVisible(False)
        self._lbl_status.setVisible(False)
        cfg = self.current_study_config()
        depth = int(cfg["max_depth"])  # type: ignore[arg-type]
        try:
            if hasattr(self._coordinator, "run_project_univariate_study"):
                rows, meta = self._coordinator.run_project_univariate_study(
                    target_col=str(cfg["target_col"]) or None,
                    method=str(cfg["method"]),
                    max_depth=depth,
                    validation_scheme=str(cfg["validation_scheme"]),
                    governance_mode=str(cfg["governance_mode"]),
                )
                if hasattr(self._coordinator, "get_project_univariate_stamp"):
                    self._stamp = self._coordinator.get_project_univariate_stamp()
                self.set_data(rows, eval_meta=meta)
                cached = (
                    self._coordinator.get_cached_project_univariate_study()
                    if hasattr(self._coordinator, "get_cached_project_univariate_study")
                    else None
                )
                if isinstance(cached, Mapping):
                    sel = cached.get("selected", ())
                    if isinstance(sel, Sequence) and not isinstance(sel, (str, bytes)):
                        for pred in sel:
                            self.set_predictor_checked(str(pred), True)
            elif hasattr(self._coordinator, "get_univariate_rows"):
                rows, meta = self._coordinator.get_univariate_rows(
                    self._tree_id, max_depth=depth
                )
                self.set_data(rows, eval_meta=meta)
            else:
                raw = self._coordinator.get_univariate_trees(
                    self._tree_id, max_depth=depth
                )
                self.set_data(raw)
        except (KeyError, ValueError, RuntimeError) as exc:
            self._lbl_error.setText(str(exc))
            self._lbl_error.setVisible(True)
            self.set_data(())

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
                    splits_text = dto.split_summary
                elif dto.cut_points:
                    splits_text = _format_cuts(dto.cut_points)
                else:
                    splits_text = tr("mrm2_uni_no_cuts")
                splits_item = QTableWidgetItem(splits_text)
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
            self._table.sortItems(_COL_GINI, Qt.SortOrder.DescendingOrder)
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
        self._update_eval_banners()
        self._apply_filters()

    def _row_matches_filters(self, dto: UnivariateRowDTO) -> bool:
        search = self._edt_search.text().strip().casefold()
        if search:
            if (
                search not in dto.predictor.casefold()
                and search not in dto.split_summary.casefold()
            ):
                return False
        if self._chk_leaves_ge2.isChecked() and dto.n_leaves < 2:
            return False
        min_gini = float(self._spin_min_gini.value())
        if min_gini > 0.0:
            if dto.status == "error" or dto.gini < min_gini - 1e-12:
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
        """Check the top N visible (filtered) valid predictors ranked by Gini."""
        limit = int(self._spin_top_n.value()) if n is None else max(1, int(n))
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

        ranked = sorted(visible_dtos, key=lambda d: (-d.gini, d.predictor))
        chosen = {dto.predictor for dto in ranked[:limit]}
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
        finally:
            self._updating_table = False
        self._sync_selection_actions()

    def _on_select_top_n(self) -> None:
        self.select_top_n(int(self._spin_top_n.value()))

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_table:
            return
        if item.column() == _COL_SELECT:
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
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        dto = self._rows_by_predictor.get(pred)
        if dto is None or dto.status == "error":
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        if not hasattr(self._coordinator, "get_project_univariate_rules_bundle"):
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        if (
            hasattr(self._coordinator, "has_project_univariate_study")
            and not self._coordinator.has_project_univariate_study()
        ):
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return
        try:
            text = self._coordinator.get_project_univariate_rules_bundle(
                [pred], fmt=fmt
            )
        except (KeyError, ValueError, RuntimeError):
            self._rule_preview.clear()
            self._btn_copy_rule.setEnabled(False)
            return

        self._rule_preview.setPlainText(text)
        self._rule_highlighter.rehighlight()
        self._btn_copy_rule.setEnabled(bool(text.strip()))

    def _on_copy_inspector_rule(self) -> None:
        text = self._rule_preview.toPlainText()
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
        """Build unified rules bundle across all checked predictors."""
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
        self._lbl_status.setVisible(bool(message))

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

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("evaluate-oos", theme=self._theme))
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

    def retheme(self, theme: str) -> None:
        """Reload icons, Gini delegate, and syntax highlighter for active theme."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self._gini_delegate.set_theme(theme)
        self._table.viewport().update()
        fmt = str(self._combo_rule_fmt.currentData() or "sql")
        self._rule_highlighter.configure(fmt=fmt, theme=theme)
        self._refresh_icons()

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
        finally:
            self._updating_table = False

    def retranslate_ui(self) -> None:
        """Refresh all localized strings without losing rows, filters, or selection."""
        self.setWindowTitle(tr("univariate_title"))

        # Row 1: Config controls
        self._lbl_target.setText(tr("uni_cfg_target"))
        self._lbl_engine.setText(tr("uni_cfg_engine"))
        self._lbl_depth.setText(tr("mrm2_uni_depth_label"))
        self._lbl_validation.setText(tr("uni_cfg_validation"))
        self._lbl_governance.setText(tr("uni_cfg_governance"))
        self._btn_refresh.setText(tr("uni_btn_compute"))

        self._combo_validation.blockSignals(True)
        try:
            for idx, (_code, key) in enumerate(_VALIDATIONS):
                self._combo_validation.setItemText(idx, tr(key))
        finally:
            self._combo_validation.blockSignals(False)

        # Row 2: Instant filters & selection
        self._edt_search.setPlaceholderText(tr("uni_filter_search_ph"))
        self._chk_leaves_ge2.setText(tr("uni_filter_leaves_ge2"))
        self._lbl_min_gini.setText(tr("uni_filter_min_gini"))
        self._lbl_type_filter.setText(tr("uni_filter_type_label"))
        self._combo_type_filter.blockSignals(True)
        try:
            for idx, (_code, key) in enumerate(_TYPE_FILTERS):
                self._combo_type_filter.setItemText(idx, tr(key))
        finally:
            self._combo_type_filter.blockSignals(False)
        self._chk_monotonic_only.setText(tr("uni_filter_monotonic_only"))
        self._lbl_quick_sel.setText(tr("uni_quick_select_label"))
        self._btn_select_all.setText(tr("uni_btn_select_all"))
        self._btn_select_none.setText(tr("uni_btn_select_none"))
        self._btn_select_top_n.setText(tr("uni_btn_select_top_n"))

        # Master table & Inspector
        self._lbl_empty.setText(tr("univariate_empty"))
        self._table.setHorizontalHeaderLabels([tr(key) for key in _HEADERS])
        self._retranslate_table_cells()

        self._lbl_insp_bins_title.setText(tr("uni_insp_bins_title"))
        self._bins_table.setHorizontalHeaderLabels([tr(key) for key in _BIN_HEADERS])
        self._lbl_insp_rule_title.setText(tr("uni_insp_rule_title"))
        self._combo_rule_fmt.blockSignals(True)
        try:
            for idx, (_code, key, _ext) in enumerate(_RULE_FORMATS):
                self._combo_rule_fmt.setItemText(idx, tr(key))
        finally:
            self._combo_rule_fmt.blockSignals(False)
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

        self._update_eval_banners()
        self._refresh_inspector_for_current_row()
        self._sync_selection_actions()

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


UnivariateDialogV2 = UnivariateDialog
