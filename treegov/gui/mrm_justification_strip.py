"""Reusable tri-state MRM justification strip and modal dialog (Layer L2, DEC-31/77).

Architectural contract (docs/9.0 section 6.5.2):
- Pure Layer L2 module: zero treegov.core, numpy, pandas, or scipy imports.
- Zero inline hex colors and zero hardcoded light icons.
- Reuses ``MRM_PRUNE_CATEGORIES`` and ``MIN_BANKING_REASON_LEN`` from
  ``treegov.gui.node_context_menu`` without altering ``PruneBranchReasonDialog``.
- Tri-state enforcement:
  - ``BANKING``: mandatory category + reason >= 10 non-whitespace chars.
  - ``CUSTOM``: mandatory category + reason >= 10 non-whitespace chars + amber banner.
  - ``RESEARCH``: optional; defaults category to ``Other``; empty reason allowed.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.help_dialogs import localize_button_box
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr
from treegov.gui.icons import load_icon
from treegov.gui.node_context_menu import MIN_BANKING_REASON_LEN, MRM_PRUNE_CATEGORIES
from treegov.gui.theme import available_themes

__all__ = ["MrmJustificationStrip", "QuickJustificationDialog"]

_DEFAULT_THEME: str = available_themes()[0]
_DEFAULT_RESEARCH_CATEGORY: str = "Other"

_MRM_CATEGORY_I18N: dict[str, str] = {
    "Business Policy": "mrm_cat_business_policy",
    "Monotonicity": "mrm_cat_monotonicity",
    "Regulatory Alignment": "mrm_cat_regulatory_alignment",
    "Low Sample Stability": "mrm_cat_low_sample_stability",
    "Other": "mrm_cat_other",
}


def _category_label(cat: str) -> str:
    key = _MRM_CATEGORY_I18N.get(cat)
    return tr(key) if key else cat


def _normalize_mode(mode: str) -> str:
    norm = str(mode).strip().upper()
    return norm if norm in ("BANKING", "RESEARCH", "CUSTOM") else "BANKING"


class MrmJustificationStrip(QFrame):
    """Embeddable tri-state MRM governance justification control (DEC-31/77)."""

    validity_changed = Signal(bool)
    char_count_changed = Signal(int)

    def __init__(
        self,
        mode: str = "BANKING",
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._mode: str = _normalize_mode(mode)
        self._theme: str = theme
        self._last_valid: bool | None = None

        self.setObjectName("mrmJustificationStrip")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._build_ui()
        self._apply_mode_defaults()
        self._refresh_icons()
        self.retranslate()
        self._evaluate_validity()

    @property
    def mode(self) -> str:
        """Return the normalized active governance mode."""
        return self._mode

    @property
    def category_combo(self) -> QComboBox:
        """Expose the category QComboBox for focus and accessibility."""
        return self._combo_category

    @property
    def reason_edit(self) -> QPlainTextEdit:
        """Expose the justification QPlainTextEdit for focus and accessibility."""
        return self._txt_reason

    @property
    def custom_banner(self) -> QFrame:
        """Expose the amber non-regulatory CUSTOM banner frame."""
        return self._custom_banner

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        self._custom_banner = QFrame(self)
        self._custom_banner.setObjectName("customGovernanceBanner")
        banner_lay = QHBoxLayout(self._custom_banner)
        banner_lay.setContentsMargins(8, 4, 8, 4)
        banner_lay.setSpacing(6)
        self._lbl_custom_icon = QLabel(self._custom_banner)
        self._lbl_custom_text = QLabel(self._custom_banner)
        self._lbl_custom_text.setWordWrap(True)
        banner_lay.addWidget(self._lbl_custom_icon)
        banner_lay.addWidget(self._lbl_custom_text, 1)
        root.addWidget(self._custom_banner)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)

        self._lbl_category = QLabel(self)
        self._combo_category = QComboBox(self)
        self._combo_category.setObjectName("comboMrmCategory")
        for cat in MRM_PRUNE_CATEGORIES:
            self._combo_category.addItem(_category_label(cat), userData=cat)
        self._combo_category.currentIndexChanged.connect(self._evaluate_validity)
        form.addRow(self._lbl_category, self._combo_category)

        self._lbl_reason = QLabel(self)
        self._txt_reason = QPlainTextEdit(self)
        self._txt_reason.setObjectName("txtMrmReason")
        self._txt_reason.setMinimumHeight(60)
        self._txt_reason.setMaximumHeight(96)
        self._txt_reason.textChanged.connect(self._evaluate_validity)
        form.addRow(self._lbl_reason, self._txt_reason)
        root.addLayout(form)

        self._lbl_validation = QLabel(self)
        self._lbl_validation.setObjectName("lblMrmValidation")
        self._lbl_validation.setProperty("role", "secondary")
        self._lbl_validation.setWordWrap(True)
        root.addWidget(self._lbl_validation)

    def _apply_mode_defaults(self) -> None:
        self._custom_banner.setVisible(self._mode == "CUSTOM")
        if self._mode == "RESEARCH":
            idx = self._combo_category.findData(_DEFAULT_RESEARCH_CATEGORY)
            if idx >= 0:
                self._combo_category.setCurrentIndex(idx)

    def set_mode(self, mode: str) -> None:
        """Switch governance mode and re-evaluate banner and validity."""
        self._mode = _normalize_mode(mode)
        self._apply_mode_defaults()
        self._refresh_icons()
        self.retranslate()
        self._evaluate_validity()

    def set_category(self, category: str) -> None:
        """Select ``category`` in the combo box when present."""
        idx = self._combo_category.findData(str(category))
        if idx >= 0:
            self._combo_category.setCurrentIndex(idx)

    def set_reason(self, reason: str) -> None:
        """Set the justification text and revalidate."""
        self._txt_reason.setPlainText(str(reason))

    def _non_whitespace_len(self) -> int:
        return sum(1 for ch in self._txt_reason.toPlainText() if not ch.isspace())

    def char_count(self) -> int:
        """Return current non-whitespace justification character count."""
        return self._non_whitespace_len()

    def min_char_count(self) -> int:
        """Return the minimum non-whitespace character threshold for BANKING/CUSTOM."""
        return MIN_BANKING_REASON_LEN

    def is_valid(self) -> bool:
        """Return ``True`` when the justification satisfies the active mode."""
        if self._mode == "RESEARCH":
            return True
        cat = str(self._combo_category.currentData() or "").strip()
        return bool(cat) and self._non_whitespace_len() >= MIN_BANKING_REASON_LEN

    def payload(self) -> tuple[str, str]:
        """Return ``(category, reason)`` for coordinator and backend audit rows."""
        default_cat = (
            _DEFAULT_RESEARCH_CATEGORY
            if self._mode == "RESEARCH"
            else MRM_PRUNE_CATEGORIES[0]
        )
        cat = str(self._combo_category.currentData() or default_cat).strip() or default_cat
        reason = self._txt_reason.toPlainText().strip()
        return cat, reason

    def _update_validation_label(self) -> None:
        if self._mode == "RESEARCH":
            self._lbl_validation.setText(tr("mrm_strip_research_optional"))
            self._lbl_validation.setProperty("state", "ok")
        else:
            count = self._non_whitespace_len()
            self._lbl_validation.setText(
                tr("mrm_strip_counter_fmt").format(
                    n=count, min_n=MIN_BANKING_REASON_LEN, mode=self._mode
                )
            )
            self._lbl_validation.setProperty(
                "state", "ok" if count >= MIN_BANKING_REASON_LEN else "warn"
            )
        style = self._lbl_validation.style()
        if style is not None:
            style.unpolish(self._lbl_validation)
            style.polish(self._lbl_validation)

    def _evaluate_validity(self) -> None:
        self._update_validation_label()
        self.char_count_changed.emit(self._non_whitespace_len())
        valid = self.is_valid()
        if valid != self._last_valid:
            self._last_valid = valid
            self.validity_changed.emit(valid)

    def _refresh_icons(self) -> None:
        if self._mode == "CUSTOM":
            self._lbl_custom_icon.setPixmap(
                load_icon("gov-custom", theme=self._theme).pixmap(16, 16)
            )
        else:
            self._lbl_custom_icon.clear()

    def retheme(self, theme: str) -> None:
        """Reload banner icon for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate(self) -> None:
        """Refresh visible labels, category display names, and placeholders."""
        self._lbl_category.setText(tr("prune_dlg_category"))
        for idx in range(self._combo_category.count()):
            canonical = str(self._combo_category.itemData(idx) or "")
            if canonical:
                self._combo_category.setItemText(idx, _category_label(canonical))
        self._lbl_reason.setText(tr("prune_dlg_reason"))
        self._txt_reason.setPlaceholderText(tr("mrm_strip_reason_hint"))
        self._lbl_custom_text.setText(tr("mrm_strip_custom_banner"))
        self._update_validation_label()


class QuickJustificationDialog(QDialog):
    """Compact modal hosting ``MrmJustificationStrip`` for dialog-less edits."""

    def __init__(
        self,
        title: str,
        mode: str = "BANKING",
        *,
        action_summary: str = "",
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title: str = str(title)
        self._summary: str = str(action_summary)
        self._theme: str = theme
        self._bus_connected: bool = False

        self.setObjectName("quickJustificationDialog")
        self.setModal(True)
        self.setMinimumWidth(440)
        self._build_ui(mode)
        self._sync_ok(self._strip.is_valid())
        self.retranslate_ui()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True

    @property
    def strip(self) -> MrmJustificationStrip:
        """Return the embedded ``MrmJustificationStrip`` instance."""
        return self._strip

    def _build_ui(self, mode: str) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        self._lbl_summary = QLabel(self._summary, self)
        self._lbl_summary.setObjectName("lblQuickJustSummary")
        self._lbl_summary.setProperty("dialogHeader", True)
        self._lbl_summary.setWordWrap(True)
        self._lbl_summary.setVisible(bool(self._summary))
        lay.addWidget(self._lbl_summary)

        self._strip = MrmJustificationStrip(mode, theme=self._theme, parent=self)
        self._strip.validity_changed.connect(self._sync_ok)
        lay.addWidget(self._strip)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        if (ok_btn := self._buttons.button(QDialogButtonBox.StandardButton.Ok)) is not None:
            ok_btn.setProperty("primary", True)
            if (st := ok_btn.style()) is not None:
                st.unpolish(ok_btn)
                st.polish(ok_btn)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons)
        lay.addWidget(self._buttons)

    def _sync_ok(self, valid: bool) -> None:
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setEnabled(bool(valid))
            ok_btn.setProperty("primary", True)
            if (st := ok_btn.style()) is not None:
                st.unpolish(ok_btn)
                st.polish(ok_btn)
            ok_btn.update()

    def payload(self) -> tuple[str, str]:
        """Return ``(category, reason)`` from the embedded strip."""
        return self._strip.payload()

    def accept(self) -> None:
        if not self._strip.is_valid():
            self._sync_ok(False)
            return
        super().accept()

    def retheme(self, theme: str) -> None:
        """Propagate theme change to the embedded strip."""
        self._theme = theme
        self._strip.retheme(theme)

    def retranslate_ui(self) -> None:
        """Refresh window title, buttons, and embedded strip labels."""
        self.setWindowTitle(self._title)
        localize_button_box(self._buttons)
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText(tr("iedit_btn_apply"))
        self._strip.retranslate()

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
