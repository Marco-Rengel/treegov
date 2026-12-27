"""Inspector and tri-state MRM Governance HUD dock widget (Layer L3).

Architectural contract (docs/8.0.b section 3.1-3.2, docs/8.0.e section 6):
- ``PropertiesHudWidget(QFrame)`` with ``objectName="hudPanel"``,
  compact initial ``sizeHint()`` (235 px) and flexible mouse resizing
  (``minimumWidth=180``, unconstrained maximum width per DEC-61).
- Consumes strictly immutable Layer L1 DTOs (``GovernanceStamp``,
  ``NodeViewDTO``, ``ProjectTreeSummaryDTO``, ``SummaryDTO``).
- Zero inline hex colors: uses QSS dynamic properties ``governanceMode`` and
  ``severity`` (with ``unpolish``/``polish``) on ``QProgressBar#hudPdBar``.
- Audit Trail button obeys DEC-31 / CB-S2-08 strictly: always visible in
  BANKING (even with 0 overrides) and CUSTOM; hidden in RESEARCH when
  ``manual_overrides_count == 0`` and revealed as ``Edit History (Manual Edits)...``
  when ``manual_overrides_count > 0``.
- Compact ``QGridLayout`` key-value rows (column 0 sized to caption, column 1
  stretched with consistent alignment) and 100% localized EN/ES labels.
- Displays logical dataset filenames only (no raw local filesystem paths, MAY-03).
- Detaches ``language_bus`` idempotently on close (MAY-04).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from frontend_v3.i18n import disconnect_language_bus, language_bus, tr, tr_term
from frontend_v3.icons import load_icon
from frontend_v3.theme import available_themes
from frontend_v3.view_models import (
    GovernanceStamp,
    NodeViewDTO,
    ProjectTreeSummaryDTO,
    SampleLiteral,
    SummaryDTO,
)

__all__ = ["PropertiesHudWidget"]

_DEFAULT_THEME: str = available_themes()[0]

_PILL_KEY_BY_MODE: dict[str, str] = {
    "BANKING": "gov_pill_banking",
    "RESEARCH": "gov_pill_research",
    "CUSTOM": "gov_pill_custom",
}

_LEAF_REASON_I18N: dict[str, str] = {
    "rama_insuficiente": "leaf_reason_rama_insuficiente",
    "profundidad_maxima": "leaf_reason_profundidad_maxima",
    "nodo_puro": "leaf_reason_nodo_puro",
    "sin_split_significativo": "leaf_reason_sin_split_significativo",
    "sin_predictores": "leaf_reason_sin_predictores",
    "podado": "leaf_reason_podado",
    "min_child_size": "leaf_reason_min_child_size",
    "min_child_weight": "leaf_reason_min_child_weight",
}


def _repolish(widget: QWidget) -> None:
    """Re-evaluate QSS rules after mutating a dynamic property."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _format_short_fingerprint(full_fp: str) -> str:
    """Format canonical fingerprint while ALWAYS keeping -p / -iN suffixes visible (DEC-78)."""
    if "-" in full_fp:
        base, rest = full_fp.split("-", 1)
        suffix = f"-{rest}"
        return f"{base[:12]}…{suffix}" if len(base) > 12 else full_fp
    return full_fp[:12] if len(full_fp) > 12 else full_fp


def _severity_for_rate(rate: float | None) -> str:
    """Map event rate / PD to semantic traffic-light severity."""
    if rate is None:
        return "unknown"
    if rate < 0.05:
        return "ok"
    if rate < 0.15:
        return "warn"
    return "crit"


def _parse_stat_and_pvalue(stat_label: str | None) -> tuple[str, str]:
    """Split a formatted split_stat_label into statistic and p-value parts."""
    if not stat_label:
        return "", ""
    parts = [part.strip() for part in stat_label.split(",") if part.strip()]
    stat_parts: list[str] = []
    p_parts: list[str] = []
    for part in parts:
        lower = part.lower()
        if (
            lower.startswith(("p_adj", "p=", "p =", "p-val"))
            or "p-val" in lower
            or "p_adj" in lower
            or "adj. p" in lower
        ):
            p_parts.append(part)
        else:
            stat_parts.append(part)
    if not p_parts:
        return stat_label, ""
    return ", ".join(stat_parts), ", ".join(p_parts)


def _make_kv_grid(parent: QWidget | None = None) -> QGridLayout:
    """Create a compact two-column key-value grid with tight caption column."""
    grid = QGridLayout(parent) if parent is not None else QGridLayout()
    grid.setContentsMargins(6, 4, 6, 6)
    grid.setHorizontalSpacing(6)
    grid.setVerticalSpacing(3)
    grid.setColumnStretch(0, 0)
    grid.setColumnStretch(1, 1)
    return grid


def _make_pair(*, numeric: bool = False, wrap: bool = False) -> tuple[QLabel, QLabel]:
    """Create a styled ``(caption_label, value_label)`` pair for HUD grids."""
    cap = QLabel()
    cap.setProperty("role", "secondary")
    cap.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
    cap.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    val = QLabel()
    if numeric:
        val.setProperty("numeric", True)
    if wrap:
        val.setWordWrap(True)
    val.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return cap, val


class PropertiesHudWidget(QFrame):
    """Collapsible right-dock HUD rendering governance, dataset, node, and rule cards."""

    audit_trail_requested = Signal()

    def __init__(
        self,
        *,
        theme: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        resolved = _DEFAULT_THEME if theme is None else theme
        if resolved not in available_themes():
            raise ValueError(
                f"Unknown theme: {resolved!r} (available: {available_themes()})"
            )
        self._theme: str = resolved
        self._stamp: GovernanceStamp | None = None
        self._governance_active: bool = True
        self._has_model: bool = False
        self._is_stale_eval: bool = False
        self._validation_scheme: str = "holdout"
        self._engine_label: str = ""
        self._dataset_name: str | None = None
        self._dataset_rows: int | None = None
        self._dataset_cols: int | None = None
        self._active_sample: SampleLiteral = "Training"
        self._node: NodeViewDTO | None = None
        self._full_fingerprint: str = ""
        self._bus_connected: bool = False

        self.setObjectName("hudPanel")
        self.setMinimumWidth(180)

        self._build_ui()
        self.retheme(self._theme)
        self.retranslate_ui()
        self._render_all()

        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area = scroll

        content = QWidget(scroll)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 4, 6, 6)
        layout.setSpacing(4)

        # 1. MRM Governance Card
        self._grp_gov = QGroupBox(content)
        self._grp_gov.setObjectName("hudGovCard")
        gov_lay = QVBoxLayout(self._grp_gov)
        gov_lay.setContentsMargins(6, 4, 6, 6)
        gov_lay.setSpacing(3)

        pill_row = QHBoxLayout()
        pill_row.setContentsMargins(0, 0, 0, 0)
        self._lbl_gov_pill = QLabel()
        self._lbl_gov_pill.setObjectName("hudGovPill")
        self._lbl_gov_pill.setProperty("governanceMode", "BANKING")
        pill_row.addWidget(self._lbl_gov_pill, 0)

        self._lbl_stale = QLabel()
        self._lbl_stale.setObjectName("hudStaleBadge")
        self._lbl_stale.setProperty("severity", "warn")
        self._lbl_stale.setVisible(False)
        pill_row.addWidget(self._lbl_stale, 0)
        pill_row.addStretch(1)
        gov_lay.addLayout(pill_row)

        self._lbl_scope_chip = QLabel()
        self._lbl_scope_chip.setObjectName("hudUnivariateScopeChip")
        self._lbl_scope_chip.setProperty("modelScope", "UNIVARIATE")
        self._lbl_scope_chip.setWordWrap(True)
        self._lbl_scope_chip.setVisible(False)
        gov_lay.addWidget(self._lbl_scope_chip)

        self._lbl_unvalidated = QLabel()
        self._lbl_unvalidated.setObjectName("hudUnvalidatedBadge")
        self._lbl_unvalidated.setProperty("severity", "warn")
        self._lbl_unvalidated.setWordWrap(True)
        self._lbl_unvalidated.setVisible(False)
        gov_lay.addWidget(self._lbl_unvalidated)

        self._lbl_research_chip = QLabel()
        self._lbl_research_chip.setObjectName("hudResearchChip")
        self._lbl_research_chip.setProperty("role", "secondary")
        self._lbl_research_chip.setWordWrap(True)
        self._lbl_research_chip.setVisible(False)
        gov_lay.addWidget(self._lbl_research_chip)

        self._gov_grid = _make_kv_grid()
        self._gov_grid.setContentsMargins(0, 2, 0, 2)

        self._lbl_engine_cap, self._lbl_engine_val = _make_pair()
        self._lbl_engine_val.setObjectName("hudEngineValue")

        self._lbl_fp_cap, self._lbl_fp_val = _make_pair()
        self._lbl_fp_val.setObjectName("hudFingerprint")
        self._lbl_fp_val.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._btn_copy_fp = QToolButton()
        self._btn_copy_fp.setObjectName("hudCopyFingerprintBtn")
        self._btn_copy_fp.setAutoRaise(True)
        self._btn_copy_fp.clicked.connect(self._copy_fingerprint)

        fp_val_host = QWidget()
        fp_val_lay = QHBoxLayout(fp_val_host)
        fp_val_lay.setContentsMargins(0, 0, 0, 0)
        fp_val_lay.setSpacing(4)
        fp_val_lay.addWidget(self._lbl_fp_val, 0)
        fp_val_lay.addWidget(self._btn_copy_fp, 0)
        fp_val_lay.addStretch(1)

        self._lbl_jeffreys_cap, self._lbl_jeffreys_val = _make_pair(numeric=True)
        self._lbl_floor_cap, self._lbl_floor_val = _make_pair(numeric=True)
        self._lbl_overrides_cap, self._lbl_overrides_val = _make_pair(numeric=True)

        self._gov_grid.addWidget(self._lbl_engine_cap, 0, 0)
        self._gov_grid.addWidget(self._lbl_engine_val, 0, 1)
        self._gov_grid.addWidget(self._lbl_fp_cap, 1, 0)
        self._gov_grid.addWidget(fp_val_host, 1, 1)
        self._gov_grid.addWidget(self._lbl_jeffreys_cap, 2, 0)
        self._gov_grid.addWidget(self._lbl_jeffreys_val, 2, 1)
        self._gov_grid.addWidget(self._lbl_floor_cap, 3, 0)
        self._gov_grid.addWidget(self._lbl_floor_val, 3, 1)
        self._gov_grid.addWidget(self._lbl_overrides_cap, 4, 0)
        self._gov_grid.addWidget(self._lbl_overrides_val, 4, 1)
        gov_lay.addLayout(self._gov_grid)

        self._custom_warn_card = QFrame()
        self._custom_warn_card.setObjectName("hudCustomWarningCard")
        self._custom_warn_card.setProperty("severity", "warn")
        warn_lay = QVBoxLayout(self._custom_warn_card)
        warn_lay.setContentsMargins(6, 4, 6, 4)
        self._lbl_custom_warn = QLabel()
        self._lbl_custom_warn.setWordWrap(True)
        warn_lay.addWidget(self._lbl_custom_warn)
        self._custom_warn_card.setVisible(False)
        gov_lay.addWidget(self._custom_warn_card)

        self._btn_audit = QPushButton()
        self._btn_audit.setObjectName("hudAuditButton")
        self._btn_audit.clicked.connect(self.audit_trail_requested.emit)
        gov_lay.addWidget(self._btn_audit)
        layout.addWidget(self._grp_gov)

        # 2. Dataset / Project Card
        self._grp_dataset = QGroupBox(content)
        self._grp_dataset.setObjectName("hudDatasetCard")
        ds_grid = _make_kv_grid(self._grp_dataset)
        self._lbl_file_cap, self._lbl_file_val = _make_pair(wrap=True)
        self._lbl_rows_cap, self._lbl_rows_val = _make_pair(numeric=True)
        self._lbl_cols_cap, self._lbl_cols_val = _make_pair(numeric=True)
        self._lbl_sample_cap, self._lbl_sample_val = _make_pair()
        ds_grid.addWidget(self._lbl_file_cap, 0, 0)
        ds_grid.addWidget(self._lbl_file_val, 0, 1)
        ds_grid.addWidget(self._lbl_rows_cap, 1, 0)
        ds_grid.addWidget(self._lbl_rows_val, 1, 1)
        ds_grid.addWidget(self._lbl_cols_cap, 2, 0)
        ds_grid.addWidget(self._lbl_cols_val, 2, 1)
        ds_grid.addWidget(self._lbl_sample_cap, 3, 0)
        ds_grid.addWidget(self._lbl_sample_val, 3, 1)
        layout.addWidget(self._grp_dataset)

        # 3. Active Node Card
        self._grp_node = QGroupBox(content)
        self._grp_node.setObjectName("hudNodeCard")
        node_lay = QVBoxLayout(self._grp_node)
        node_lay.setContentsMargins(6, 4, 6, 6)
        node_lay.setSpacing(3)
        node_grid = _make_kv_grid()
        node_grid.setContentsMargins(0, 0, 0, 0)
        self._lbl_pop_cap, self._lbl_pop_val = _make_pair(numeric=True)
        self._lbl_events_cap, self._lbl_events_val = _make_pair(numeric=True)
        self._lbl_rate_cap, self._lbl_rate_val = _make_pair(numeric=True)
        self._lbl_imp_cap, self._lbl_imp_val = _make_pair(numeric=True)
        node_grid.addWidget(self._lbl_pop_cap, 0, 0)
        node_grid.addWidget(self._lbl_pop_val, 0, 1)
        node_grid.addWidget(self._lbl_events_cap, 1, 0)
        node_grid.addWidget(self._lbl_events_val, 1, 1)
        node_grid.addWidget(self._lbl_rate_cap, 2, 0)
        node_grid.addWidget(self._lbl_rate_val, 2, 1)
        node_grid.addWidget(self._lbl_imp_cap, 3, 0)
        node_grid.addWidget(self._lbl_imp_val, 3, 1)
        node_lay.addLayout(node_grid)

        self._pd_bar = QProgressBar()
        self._pd_bar.setObjectName("hudPdBar")
        self._pd_bar.setRange(0, 1000)
        self._pd_bar.setValue(0)
        self._pd_bar.setTextVisible(False)
        self._pd_bar.setFixedHeight(12)
        self._pd_bar.setProperty("severity", "unknown")
        node_lay.addWidget(self._pd_bar)
        layout.addWidget(self._grp_node)

        # 4. Split Rule Card
        self._grp_rule = QGroupBox(content)
        self._grp_rule.setObjectName("hudRuleCard")
        rule_lay = QVBoxLayout(self._grp_rule)
        rule_lay.setContentsMargins(6, 4, 6, 6)
        rule_lay.setSpacing(3)
        self._lbl_rule_empty = QLabel()
        self._lbl_rule_empty.setProperty("role", "secondary")
        self._lbl_rule_empty.setWordWrap(True)
        rule_lay.addWidget(self._lbl_rule_empty)

        self._rule_form_host = QWidget()
        rule_grid = _make_kv_grid(self._rule_form_host)
        rule_grid.setContentsMargins(0, 0, 0, 0)
        self._lbl_var_cap, self._lbl_var_val = _make_pair()
        self._lbl_cond_cap, self._lbl_cond_val = _make_pair(wrap=True)
        self._lbl_stat_cap, self._lbl_stat_val = _make_pair(numeric=True)
        self._lbl_p_cap, self._lbl_p_val = _make_pair(numeric=True)
        rule_grid.addWidget(self._lbl_var_cap, 0, 0)
        rule_grid.addWidget(self._lbl_var_val, 0, 1)
        rule_grid.addWidget(self._lbl_cond_cap, 1, 0)
        rule_grid.addWidget(self._lbl_cond_val, 1, 1)
        rule_grid.addWidget(self._lbl_stat_cap, 2, 0)
        rule_grid.addWidget(self._lbl_stat_val, 2, 1)
        rule_grid.addWidget(self._lbl_p_cap, 3, 0)
        rule_grid.addWidget(self._lbl_p_val, 3, 1)
        rule_lay.addWidget(self._rule_form_host)
        layout.addWidget(self._grp_rule)

        layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def sizeHint(self) -> QSize:
        """Return compact initial preferred width while allowing free mouse expansion."""
        return QSize(235, 480)

    def minimumSizeHint(self) -> QSize:
        """Return compact minimum size hint for right dock layout."""
        return QSize(180, 200)

    @property
    def current_mode(self) -> str:
        """Return active governance mode rendered by the HUD."""
        return "BANKING" if self._stamp is None else self._stamp.governance_mode

    @property
    def audit_button(self) -> QPushButton:
        """Return the Audit Trail / Edit History button."""
        return self._btn_audit

    @property
    def pd_bar(self) -> QProgressBar:
        """Return the traffic-light QProgressBar#hudPdBar."""
        return self._pd_bar

    @property
    def scope_chip(self) -> QLabel:
        """Return the UNIVARIATE scope provenance chip (DEC-60)."""
        return self._lbl_scope_chip

    def set_governance_active(self, active: bool) -> None:
        """Toggle neutral empty-state HUD chrome vs. active tri-state governance."""
        self._governance_active = bool(active)
        self._render_governance()
        self._render_node()

    def set_governance(
        self,
        stamp: GovernanceStamp | None,
        *,
        is_stale_eval: bool = False,
        has_model: bool = True,
        validation_scheme: str | None = None,
        engine_label: str | None = None,
    ) -> None:
        """Update the MRM Governance card from an immutable GovernanceStamp."""
        self._stamp = stamp
        self._is_stale_eval = bool(is_stale_eval)
        self._has_model = bool(has_model and stamp is not None)
        if validation_scheme is not None:
            self._validation_scheme = str(validation_scheme).strip().lower()
        if engine_label is not None:
            self._engine_label = str(engine_label).strip()
        elif not self._has_model:
            self._engine_label = ""
        self._render_governance()
        self._render_node()

    def set_dataset_info(
        self,
        logical_name: str | None,
        rows: int | None,
        cols: int | None,
        active_sample: SampleLiteral = "Training",
    ) -> None:
        """Update the Dataset / Project card (logical basename only, MAY-03)."""
        self._dataset_name = Path(logical_name).name if logical_name else None
        self._dataset_rows = rows
        self._dataset_cols = cols
        self._active_sample = active_sample
        self._render_dataset()
        self._render_node()

    def set_tree_summary(
        self,
        summary: ProjectTreeSummaryDTO | None,
        *,
        summary_dto: SummaryDTO | None = None,
    ) -> None:
        """Update governance/staleness and dataset info from tree summary DTOs."""
        if summary_dto is not None:
            eng_lbl = (
                (summary.engine_detail or summary.engine)
                if summary is not None
                else None
            )
            self.set_governance(
                summary_dto.stamp,
                is_stale_eval=False if summary is None else summary.is_stale_eval,
                has_model=True,
                validation_scheme=summary_dto.validation_scheme,
                engine_label=eng_lbl,
            )
            info_map = dict(summary_dto.dataset_info)
            raw_file = (
                info_map.get("csv_path")
                or info_map.get("file")
                or self._dataset_name
            )
            if raw_file:
                self._dataset_name = Path(str(raw_file)).name
            self._render_dataset()
            return

        if summary is None:
            self.clear()
            return

        self._is_stale_eval = summary.is_stale_eval
        self._has_model = summary.flow_state in {"TRAINED", "OOT_READY"}
        self._validation_scheme = str(summary.validation_scheme).strip().lower()
        self._engine_label = str(summary.engine_detail or summary.engine or "").strip()
        self._render_governance()

    def set_node(self, node: NodeViewDTO | None) -> None:
        """Update the Active Node and Split Rule cards from a NodeViewDTO."""
        self._node = node
        self._render_node()
        self._render_rule()

    def clear(self) -> None:
        """Reset all 4 HUD cards (Governance, Dataset, Node, Split Rule) to clean empty state."""
        self._stamp = None
        self._has_model = False
        self._is_stale_eval = False
        self._validation_scheme = "holdout"
        self._engine_label = ""
        self._full_fingerprint = ""
        self._dataset_name = None
        self._dataset_rows = None
        self._dataset_cols = None
        self._active_sample = "Training"
        self._node = None
        self._render_all()

    reset = clear

    def _copy_fingerprint(self) -> None:
        text = self._full_fingerprint or self._lbl_fp_val.text().strip()
        if not text or text == tr("summary_none"):
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)

    def _render_all(self) -> None:
        self._render_governance()
        self._render_dataset()
        self._render_node()
        self._render_rule()

    def _render_governance(self) -> None:
        none_txt = tr("summary_none")
        if not self._governance_active:
            self._lbl_gov_pill.setVisible(False)
            self._lbl_stale.setVisible(False)
            self._lbl_scope_chip.setVisible(False)
            self._lbl_unvalidated.setVisible(False)
            self._lbl_research_chip.setVisible(False)
            self._custom_warn_card.setVisible(False)
            self._set_prudential_rows_visible(True)
            self._lbl_engine_val.setText(none_txt)
            self._full_fingerprint = ""
            self._lbl_fp_val.setText(none_txt)
            self._lbl_fp_val.setToolTip("")
            self._lbl_jeffreys_val.setText(none_txt)
            self._lbl_floor_val.setText(none_txt)
            self._lbl_overrides_val.setText("0")
            self._btn_audit.setVisible(False)
            self._btn_audit.setEnabled(False)
            return

        mode = self.current_mode
        pill_key = _PILL_KEY_BY_MODE.get(mode, "gov_pill_custom")

        self._lbl_gov_pill.setVisible(True)
        self._lbl_gov_pill.setText(tr(pill_key))
        self._lbl_gov_pill.setProperty("governanceMode", mode)
        _repolish(self._lbl_gov_pill)

        self._lbl_stale.setText(tr("hud_stale_badge"))
        self._lbl_stale.setVisible(self._is_stale_eval and self._has_model)

        is_unvalidated = self._has_model and self._validation_scheme == "none"
        self._lbl_unvalidated.setText(tr("unvalidated_badge"))
        self._lbl_unvalidated.setToolTip(tr("unvalidated_hud_tip"))
        self._lbl_unvalidated.setVisible(is_unvalidated)
        if is_unvalidated:
            _repolish(self._lbl_unvalidated)

        if self._stamp is None:
            self._lbl_scope_chip.setVisible(False)
            self._lbl_engine_val.setText(none_txt)
            self._full_fingerprint = ""
            self._lbl_fp_val.setText(none_txt)
            self._lbl_fp_val.setToolTip("")
            self._lbl_jeffreys_val.setText(none_txt)
            self._lbl_floor_val.setText(none_txt)
            self._lbl_overrides_val.setText("0")
            self._lbl_research_chip.setVisible(False)
            self._custom_warn_card.setVisible(False)
            self._set_prudential_rows_visible(True)
            self._btn_audit.setText(tr_term("act_audit_trail", "BANKING"))
            self._btn_audit.setVisible(True)
            self._btn_audit.setEnabled(False)
            return

        stamp = self._stamp
        self._lbl_engine_val.setText(
            self._engine_label if (self._has_model and self._engine_label) else none_txt
        )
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
        full_fp = stamp.params_fingerprint or ""
        self._full_fingerprint = full_fp
        if full_fp:
            self._lbl_fp_val.setText(_format_short_fingerprint(full_fp))
            self._lbl_fp_val.setToolTip(full_fp)
        else:
            self._lbl_fp_val.setText(none_txt)
            self._lbl_fp_val.setToolTip("")
        self._lbl_overrides_val.setText(str(stamp.manual_overrides_count))

        if mode == "RESEARCH":
            self._set_prudential_rows_visible(False)
            self._lbl_research_chip.setText(tr("hud_research_chip"))
            self._lbl_research_chip.setVisible(True)
            self._custom_warn_card.setVisible(False)
        else:
            self._set_prudential_rows_visible(True)
            self._lbl_jeffreys_val.setText(
                tr("summary_yes") if stamp.apply_jeffreys else tr("summary_no")
            )
            self._lbl_floor_val.setText(
                none_txt if stamp.pd_floor is None else f"{stamp.pd_floor:.6g}"
            )
            self._lbl_research_chip.setVisible(False)
            if mode == "CUSTOM":
                inv = ", ".join(stamp.relaxed_invariants) or "custom_parameters"
                self._lbl_custom_warn.setText(
                    tr("banner_custom_body").format(invariants=inv)
                )
                self._custom_warn_card.setVisible(True)
                _repolish(self._custom_warn_card)
            else:
                self._custom_warn_card.setVisible(False)

        self._btn_audit.setText(tr_term("act_audit_trail", mode))
        if mode == "RESEARCH":
            show_audit = stamp.manual_overrides_count > 0
            self._btn_audit.setVisible(show_audit)
            self._btn_audit.setEnabled(show_audit and self._has_model)
        else:
            self._btn_audit.setVisible(True)
            self._btn_audit.setEnabled(self._has_model)

    def _set_prudential_rows_visible(self, visible: bool) -> None:
        self._lbl_jeffreys_cap.setVisible(visible)
        self._lbl_jeffreys_val.setVisible(visible)
        self._lbl_floor_cap.setVisible(visible)
        self._lbl_floor_val.setVisible(visible)

    def _render_dataset(self) -> None:
        none_txt = tr("summary_none")
        self._lbl_file_val.setText(self._dataset_name or none_txt)
        self._lbl_rows_val.setText(
            none_txt if self._dataset_rows is None else f"{self._dataset_rows:,}"
        )
        self._lbl_cols_val.setText(
            none_txt if self._dataset_cols is None else str(self._dataset_cols)
        )
        sample_labels = {
            "Training": tr("menu_view_sample_train"),
            "Testing": tr("sample_lock_testing"),
            "OOT": tr("sample_lock_oot"),
        }
        self._lbl_sample_val.setText(
            sample_labels.get(self._active_sample, self._active_sample)
        )

    def _render_node(self) -> None:
        none_txt = tr("summary_none")
        mode = self.current_mode if self._governance_active else "RESEARCH"
        self._lbl_rate_cap.setText(f"{tr_term('bad_rate', mode)}:")

        if self._node is None:
            self._lbl_pop_val.setText(none_txt)
            self._lbl_events_val.setText(none_txt)
            self._lbl_rate_val.setText(none_txt)
            self._lbl_imp_val.setText(none_txt)
            self._pd_bar.setValue(0)
            self._pd_bar.setProperty("severity", "unknown")
            _repolish(self._pd_bar)
            return

        node = self._node
        idx = node.target_class_index
        use_sample = (
            self._active_sample in {"Testing", "OOT"}
            or node.sample_n is not None
            or bool(node.sample_class_counts)
            or node.sample_event_rate is not None
        )
        n_display = (
            int(node.sample_n)
            if use_sample and node.sample_n is not None
            else int(node.n)
        )
        if use_sample and node.sample_event_rate is not None:
            rate = float(node.sample_event_rate)
        elif use_sample and 0 <= idx < len(node.sample_class_rates):
            rate = float(node.sample_class_rates[idx])
        else:
            rate = float(node.event_rates[idx]) if 0 <= idx < len(node.event_rates) else 0.0

        if use_sample and 0 <= idx < len(node.sample_class_counts):
            events = int(node.sample_class_counts[idx])
        elif use_sample and node.sample_n is not None and node.sample_event_rate is not None:
            events = int(round(node.sample_n * node.sample_event_rate))
        else:
            events = int(node.n_events[idx]) if 0 <= idx < len(node.n_events) else 0

        pct_display = (
            float(node.sample_pct_pop)
            if use_sample and node.sample_pct_pop is not None
            else float(node.pct_total * 100.0)
        )

        self._lbl_pop_val.setText(f"{n_display:,} ({pct_display:.1f}%)")
        self._lbl_events_val.setText(f"{events:,}")
        self._lbl_rate_val.setText(f"{rate * 100.0:.2f}%")
        self._lbl_imp_val.setText(f"{node.gini_impurity:.4f}")

        bar_val = max(0, min(1000, int(round(rate * 1000.0))))
        self._pd_bar.setValue(bar_val)
        self._pd_bar.setProperty("severity", _severity_for_rate(rate))
        _repolish(self._pd_bar)

    def _render_rule(self) -> None:
        none_txt = tr("summary_none")
        if self._node is None:
            self._lbl_rule_empty.setVisible(True)
            self._rule_form_host.setVisible(False)
            return

        node = self._node
        self._lbl_rule_empty.setVisible(False)
        self._rule_form_host.setVisible(True)
        stat_txt, p_txt = _parse_stat_and_pvalue(node.split_stat_label)
        self._lbl_var_val.setText(node.split_feature or none_txt)
        reason_key = _LEAF_REASON_I18N.get(node.leaf_reason or "")
        reason_text = tr(reason_key) if reason_key else node.leaf_reason
        cond_text = node.edge_label_from_parent or reason_text or none_txt
        self._lbl_cond_val.setText(cond_text)
        self._lbl_stat_val.setText(stat_txt or none_txt)
        self._lbl_p_val.setText(p_txt or none_txt)

    def retheme(self, theme: str) -> None:
        """Reload SVG icons against the active palette theme."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self._btn_copy_fp.setIcon(load_icon("copy-tsv", theme=self._theme))
        self._btn_audit.setIcon(load_icon("audit-shield", theme=self._theme))

    def retranslate_ui(self, _lang: str | None = None) -> None:
        """Refresh all localized captions and mode-dependent terminology."""
        self._grp_gov.setTitle(tr("panel_governance"))
        self._lbl_engine_cap.setText(tr("hud_lbl_engine"))
        self._lbl_fp_cap.setText(f"{tr('governance_fingerprint')}:")
        self._btn_copy_fp.setToolTip(tr("menu_edit_copy"))
        self._lbl_jeffreys_cap.setText(tr("summary_field_apply_jeffreys"))
        self._lbl_floor_cap.setText(tr("summary_field_pd_floor"))
        self._lbl_overrides_cap.setText(f"{tr('summary_section_overrides')}:")

        self._grp_dataset.setTitle(tr("hud_group_dataset"))
        self._lbl_file_cap.setText(tr("hud_lbl_file"))
        self._lbl_rows_cap.setText(tr("hud_lbl_rows"))
        self._lbl_cols_cap.setText(tr("hud_lbl_cols"))
        self._lbl_sample_cap.setText(f"{tr('menu_view_sample')}:")

        self._grp_node.setTitle(tr("hud_group_node"))
        self._lbl_pop_cap.setText(tr("hud_lbl_pop"))
        self._lbl_events_cap.setText(tr("hud_lbl_events"))
        self._lbl_imp_cap.setText(tr("hud_lbl_impurity"))

        self._grp_rule.setTitle(tr("hud_group_rule"))
        self._lbl_rule_empty.setText(tr("tree_prop_empty"))
        self._lbl_var_cap.setText(tr("hud_lbl_rule_var"))
        self._lbl_cond_cap.setText(tr("hud_lbl_rule_cond"))
        self._lbl_stat_cap.setText(tr("hud_lbl_rule_stat"))
        self._lbl_p_cap.setText(tr("hud_lbl_rule_p"))

        self._render_all()

    def _on_language_changed(self, lang: str) -> None:
        self.retranslate_ui(lang)

    def _detach_bus(self) -> None:
        """Idempotently detach from language_bus on widget close (MAY-04)."""
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)
