"""Manual Define Split interactive editing dialog (Layer L2, DEC-75/77).

Architectural contract (docs/9.0 section 6.5.4):
- Pure Layer L2 module: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero hardcoded light icons.
- Predictor selector + node id + engine arity indicator, QStackedWidget with
  three mode editors (Continuous, Ordinal REM-08, Nominal REM-09), read-only
  live preview table (``Node | Range / Categories | n``) fed by
  ``preview_callback``, embedded ``MrmJustificationStrip``, and ``Apply``
  strictly gated on ``SplitPreviewDTO.valid and strip.is_valid()``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout,
    QHeaderView, QLabel, QStackedWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from treegov.gui._define_split_editors import (
    ContinuousSplitEditor, NominalSplitEditor, OrdinalSplitEditor,
)
from treegov.gui.advanced_options_dialog import format_engine_display_name
from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.mrm_justification_strip import MrmJustificationStrip
from treegov.gui.theme import available_themes
from treegov.gui.view_models import (
    NodeCandidateDTO, NodeCandidatesSnapshotDTO, SplitPreviewDTO,
)

__all__ = ["DefineSplitDialog"]

_DEFAULT_THEME: str = available_themes()[0]
_BINARY_ENGINES: frozenset[str] = frozenset({"CRT", "QUEST"})
_PRED_TYPE_KEYS: dict[str, str] = {
    "CONTINUOUS": "pred_type_continuous",
    "ORDINAL": "pred_type_ordinal",
    "NOMINAL": "pred_type_nominal",
}


def _localized_pred_type(ptype: str) -> str:
    key = _PRED_TYPE_KEYS.get(str(ptype).strip().upper())
    return tr(key) if key else str(ptype)


def _localize_violation(raw_msg: str) -> str:
    """Translate raw backend English split violation strings to active language (DEC-78)."""
    low = str(raw_msg).strip().lower()
    if "strictly increasing" in low: return tr("iedit_def_non_increasing_err")
    if "min_child_weight" in low: return tr("iedit_def_err_min_child_weight")
    if "min_child_size" in low or "rama_insuficiente" in low or "minimum child" in low: return tr("iedit_def_err_min_child_size")
    if "empty" in low and ("group" in low or "branch" in low or "child" in low or "0 rows" in low): return tr("iedit_def_err_empty_branch")
    if "unassigned" in low or "missing categor" in low or "cover all" in low: return tr("iedit_nom_unassigned_fmt").format(n="?")
    if "duplicate" in low or "disjoint" in low or "overlap" in low: return tr("iedit_nom_duplicate_err")
    if "binary" in low or "exactly 2" in low or "exactly 1 threshold" in low: return tr("iedit_def_err_binary_required")
    if "at least 2" in low or "at least 1 threshold" in low: return tr("iedit_nom_arity_multi_err")
    if "bound" in low or "range" in low or "outside" in low or "finite" in low: return tr("iedit_def_err_out_of_bounds")
    return tr("iedit_def_err_invalid_spec")


def _branch_labels(spec: Mapping[str, object]) -> list[str]:
    if "thresholds" in spec:
        ts = list(spec["thresholds"])  # type: ignore[arg-type]
        if not ts:
            return []
        labels = [f"<= {ts[0]:g}"]
        for i in range(1, len(ts)):
            labels.append(f"({ts[i - 1]:g}, {ts[i]:g}]")
        labels.append(f"> {ts[-1]:g}")
        return labels
    groups = list(spec.get("groups", ()))  # type: ignore[arg-type]
    return ["{" + ", ".join(str(x) for x in g) + "}" for g in groups]


class DefineSplitDialog(QDialog):
    """Modal dialog for analyst-supplied Continuous, Ordinal, or Nominal splits."""

    def __init__(
        self,
        snapshot: NodeCandidatesSnapshotDTO,
        preview_callback: Callable[[str, Mapping[str, object]], SplitPreviewDTO],
        mode: str = "BANKING",
        *,
        initial_predictor: str | None = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._snapshot = snapshot
        self._preview_cb = preview_callback
        self._theme = theme
        self._is_binary = snapshot.engine.strip().upper() in _BINARY_ENGINES
        self._by_name: dict[str, NodeCandidateDTO] = {
            c.predictor: c for c in snapshot.candidates
        }
        self._bus_connected = False
        self._local_valid = False
        self._last_preview: SplitPreviewDTO | None = None

        self.setObjectName("defineSplitDialog")
        self.setModal(True)
        self.resize(780, 640)
        self.setMinimumSize(640, 540)
        self._build_ui(mode)
        self._populate_predictors(initial_predictor)
        self._refresh_icons()
        self.retranslate_ui()
        self._on_predictor_changed()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def strip(self) -> MrmJustificationStrip:
        """Return the embedded ``MrmJustificationStrip``."""
        return self._strip

    @property
    def stack(self) -> QStackedWidget:
        """Return the 3-mode editor QStackedWidget (0=Cont, 1=Ord, 2=Nom)."""
        return self._stack

    @property
    def preview_table(self) -> QTableWidget:
        """Return the live read-only preview QTableWidget."""
        return self._preview_tbl

    @property
    def is_binary_engine(self) -> bool:
        """Return ``True`` when the active engine requires binary splits."""
        return self._is_binary

    @property
    def continuous_editor(self) -> ContinuousSplitEditor:
        """Return the continuous cutpoints editor widget."""
        return self._ed_cont

    @property
    def ordinal_editor(self) -> OrdinalSplitEditor:
        """Return the ordinal boundary editor widget."""
        return self._ed_ord

    @property
    def nominal_editor(self) -> NominalSplitEditor:
        """Return the nominal group editor widget."""
        return self._ed_nom

    def _build_ui(self, mode: str) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        self._lbl_node = QLabel(self)
        self._lbl_node.setObjectName("lblDefineSplitNode")
        self._lbl_node.setProperty("dialogHeader", True)
        self._lbl_arity = QLabel(self)
        self._lbl_arity.setObjectName("lblDefineSplitArity")
        self._lbl_pred = QLabel(self)
        self._combo_pred = QComboBox(self)
        self._combo_pred.setObjectName("comboDefinePredictor")
        self._combo_pred.setMinimumWidth(180)
        self._combo_pred.currentIndexChanged.connect(self._on_predictor_changed)
        hdr.addWidget(self._lbl_node)
        hdr.addWidget(self._lbl_arity)
        hdr.addStretch(1)
        hdr.addWidget(self._lbl_pred)
        hdr.addWidget(self._combo_pred)
        root.addLayout(hdr)

        self._stack = QStackedWidget(self)
        self._stack.setObjectName("defineSplitStack")
        self._ed_cont = ContinuousSplitEditor(self._is_binary, self)
        self._ed_ord = OrdinalSplitEditor(self._is_binary, self, theme=self._theme)
        self._ed_nom = NominalSplitEditor(self._is_binary, self)
        for ed in (self._ed_cont, self._ed_ord, self._ed_nom):
            ed.changed.connect(self._refresh_preview)
            self._stack.addWidget(ed)
        root.addWidget(self._stack, 1)

        self._lbl_preview = QLabel(self)
        self._lbl_preview.setObjectName("lblDefinePreviewTitle")
        root.addWidget(self._lbl_preview)

        self._preview_tbl = QTableWidget(0, 3, self)
        self._preview_tbl.setObjectName("defineSplitPreviewTable")
        self._preview_tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._preview_tbl.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._preview_tbl.verticalHeader().setVisible(False)
        self._preview_tbl.verticalHeader().setDefaultSectionSize(24)
        self._preview_tbl.setMaximumHeight(130)
        hh = self._preview_tbl.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self._preview_tbl)

        self._lbl_error = QLabel(self)
        self._lbl_error.setObjectName("lblDefineSplitError")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        root.addWidget(self._lbl_error)

        self._strip = MrmJustificationStrip(mode, theme=self._theme, parent=self)
        self._strip.validity_changed.connect(self._sync_apply_state)
        self._strip.char_count_changed.connect(self._sync_apply_state)
        root.addWidget(self._strip)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(10)

        self._lbl_mrm_hint = QLabel(self)
        self._lbl_mrm_hint.setObjectName("lblDefineSplitMrmHint")
        self._lbl_mrm_hint.setWordWrap(True)
        footer.addWidget(self._lbl_mrm_hint, 1)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        if (ok_btn := self._buttons.button(QDialogButtonBox.StandardButton.Ok)) is not None:
            ok_btn.setObjectName("btnApplyDefineSplit")
            ok_btn.setProperty("primary", True)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        footer.addWidget(self._buttons, 0)
        root.addLayout(footer)

    def _populate_predictors(self, initial: str | None) -> None:
        self._combo_pred.blockSignals(True)
        try:
            self._combo_pred.clear()
            for cand in self._snapshot.candidates:
                self._combo_pred.addItem(
                    f"{cand.predictor} ({_localized_pred_type(cand.predictor_type)})",
                    userData=cand.predictor,
                )
            target = initial or self._snapshot.current_predictor
            if target and (idx := self._combo_pred.findData(target)) >= 0:
                self._combo_pred.setCurrentIndex(idx)
        finally:
            self._combo_pred.blockSignals(False)

    def selected_predictor(self) -> str:
        """Return the currently selected predictor name."""
        return str(self._combo_pred.currentData() or "")

    def select_predictor(self, predictor: str) -> None:
        """Switch the active predictor in the combo box when present."""
        if (idx := self._combo_pred.findData(str(predictor))) >= 0:
            self._combo_pred.setCurrentIndex(idx)

    def _on_predictor_changed(self, *_args: object) -> None:
        cand = self._by_name.get(self.selected_predictor())
        if cand is None:
            self._local_valid = False
            self._sync_apply_state()
            return
        if cand.predictor_type == "CONTINUOUS":
            self._stack.setCurrentIndex(0)
            self._ed_cont.load(cand)
        elif cand.predictor_type == "ORDINAL":
            self._stack.setCurrentIndex(1)
            self._ed_ord.load(cand)
        else:
            self._stack.setCurrentIndex(2)
            self._ed_nom.load(cand)
        self._refresh_preview()

    def build_split_spec(self) -> dict[str, object]:
        """Build the canonical ``split_spec`` dictionary for the active mode."""
        idx = self._stack.currentIndex()
        if idx == 0:
            return {"thresholds": self._ed_cont.thresholds()}
        if idx == 1:
            return {"groups": self._ed_ord.groups()}
        return {"groups": self._ed_nom.groups()}

    def _refresh_preview(self) -> None:
        pred = self.selected_predictor()
        if not pred or pred not in self._by_name:
            self._local_valid = False
            self._last_preview = None
            self._sync_apply_state()
            return
        idx = self._stack.currentIndex()
        local_err: str | None = None
        if idx == 0:
            local_err = self._ed_cont.validation_error()
        elif idx == 2:
            local_err = self._ed_nom.validation_error()
            self._ed_nom.sync_controls()

        spec = self.build_split_spec()
        self._local_valid = local_err is None
        try:
            prev = self._preview_cb(pred, spec)
        except (KeyError, ValueError, RuntimeError) as exc:
            prev = SplitPreviewDTO(
                valid=False, violations=(str(exc),), child_ns=(), child_weights=()
            )
        self._last_preview = prev

        labels = _branch_labels(spec)
        n_rows = max(len(labels), len(prev.child_ns))
        self._preview_tbl.setRowCount(n_rows)
        for r in range(n_rows):
            self._preview_tbl.setItem(r, 0, QTableWidgetItem(f"B{r + 1}"))
            self._preview_tbl.setItem(
                r, 1, QTableWidgetItem(labels[r] if r < len(labels) else "")
            )
            it_n = QTableWidgetItem(
                str(prev.child_ns[r]) if r < len(prev.child_ns) else "—"
            )
            it_n.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self._preview_tbl.setItem(r, 2, it_n)

        errs: list[str] = []
        if local_err:
            errs.append(local_err)
        empty_nom_err = tr("iedit_nom_empty_group_err")
        empty_branch_err = tr("iedit_def_err_empty_branch")
        for raw_v in prev.violations:
            loc_v = _localize_violation(raw_v)
            if local_err == empty_nom_err and loc_v == empty_branch_err:
                continue
            if loc_v not in errs:
                errs.append(loc_v)
        self._lbl_error.setVisible(bool(errs))
        self._lbl_error.setText(" · ".join(errs))
        self._sync_apply_state()

    def _sync_apply_state(self, *_args: object) -> None:
        split_ok = self._local_valid and self._last_preview is not None and self._last_preview.valid
        strip_ok = self._strip.is_valid()
        can_apply = split_ok and strip_ok
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setEnabled(can_apply)
            if can_apply:
                ok_btn.setToolTip("")
            elif not split_ok:
                ok_btn.setToolTip(tr("iedit_def_apply_tip_split_invalid"))
            else:
                ok_btn.setToolTip(
                    tr("iedit_def_apply_tip_mrm_fmt").format(
                        n=self._strip.char_count(), min_n=self._strip.min_char_count()
                    )
                )

        if not split_ok:
            self._lbl_mrm_hint.setProperty("state", "warn")
            self._lbl_mrm_hint.setText(tr("iedit_def_apply_tip_split_invalid"))
            self._lbl_mrm_hint.setVisible(True)
        else:
            self._lbl_mrm_hint.setVisible(False)
            self._lbl_mrm_hint.setText("")
        if (st := self._lbl_mrm_hint.style()) is not None:
            st.unpolish(self._lbl_mrm_hint); st.polish(self._lbl_mrm_hint)
        self._lbl_mrm_hint.update()

    def payload(self) -> tuple[str, dict[str, object], str, str]:
        """Return ``(predictor, split_spec, category, reason)``."""
        cat, reason = self._strip.payload()
        return self.selected_predictor(), self.build_split_spec(), cat, reason

    def accept(self) -> None:
        if not (
            self._local_valid
            and self._last_preview is not None
            and self._last_preview.valid
            and self._strip.is_valid()
        ):
            self._sync_apply_state()
            return
        super().accept()

    def _refresh_icons(self) -> None:
        self.setWindowIcon(load_icon("define-split", theme=self._theme))
        self._ed_ord.retheme(self._theme)
        self._ed_nom.retheme(self._theme)

    def retheme(self, theme: str) -> None:
        """Refresh dialog, editor, and strip icons for the active theme."""
        self._theme = theme
        self._refresh_icons()
        self._strip.retheme(theme)

    def retranslate_ui(self) -> None:
        """Update visible titles, headers, buttons, and embedded strip labels."""
        self.setWindowTitle(tr("iedit_def_title").format(node_id=self._snapshot.node_id))
        self._lbl_node.setText(
            tr("iedit_def_node_fmt").format(
                node_id=self._snapshot.node_id, n=self._snapshot.node_n
            )
        )
        arity_key = "iedit_def_arity_binary" if self._is_binary else "iedit_def_arity_multi"
        self._lbl_arity.setText(
            tr(arity_key).format(engine=format_engine_display_name(self._snapshot.engine))
        )
        self._lbl_pred.setText(tr("iedit_def_predictor_lbl"))
        for i in range(self._combo_pred.count()):
            pname = str(self._combo_pred.itemData(i) or "")
            if (cand := self._by_name.get(pname)) is not None:
                self._combo_pred.setItemText(
                    i, f"{cand.predictor} ({_localized_pred_type(cand.predictor_type)})"
                )
        self._lbl_preview.setText(tr("iedit_def_preview_title"))
        self._preview_tbl.setHorizontalHeaderLabels(
            [tr("iedit_col_node"), tr("iedit_col_range_cats"), tr("iedit_col_n")]
        )
        self._ed_cont.retranslate()
        self._ed_ord.retranslate()
        self._ed_nom.retranslate()
        localize_button_box(self._buttons)
        if (ok_btn := self._buttons.button(QDialogButtonBox.StandardButton.Ok)) is not None:
            ok_btn.setText(tr("iedit_btn_apply"))
        self._strip.retranslate()
        self._sync_apply_state()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()
        self._refresh_preview()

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
