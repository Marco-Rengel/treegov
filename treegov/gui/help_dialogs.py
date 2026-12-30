"""Institutional Help dialog suite for TreeGov (Layer L2/L3, DEC-81).

Architectural contract:
- Pure presentation layer: zero ``treegov.core`` / ``numpy`` / ``pandas`` / ``scipy``
  imports and zero inline hex colors (all styling flows through QSS tokens).
- Three bilingual modal dialogs wired from the ``Help`` menu:
  ``KeyboardShortcutsDialog`` (derived from the live ``ActionSpec`` catalog, so it
  can never drift from the real shortcuts), ``GovernanceGuideDialog`` (BANKING vs
  RESEARCH side by side) and ``AcademicReferencesDialog`` (searchable academic and
  regulatory sources with clickable DOI / official URLs).
- ``show_info_message`` / ``localize_message_box`` provide crisp, localized
  standard buttons (``Aceptar`` / ``OK``) for informational alerts.
"""

from __future__ import annotations

import html
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.action_registry import (
    INTERACTIVE_EDIT_SPECS,
    STANDARD_SHELL_SPECS,
    ActionSpec,
)
from treegov.gui.i18n import disconnect_language_bus, language_bus, tr, tr_term
from treegov.gui.icons import load_brand_icon
from treegov.gui.theme import PALETTES, available_themes

__all__ = [
    "ACADEMIC_REFERENCES",
    "AcademicReferencesDialog",
    "GovernanceGuideDialog",
    "KeyboardShortcutsDialog",
    "NodeColorsGuideDialog",
    "REGULATORY_REFERENCES",
    "Reference",
    "RegulatoryReference",
    "localize_button_box",
    "localize_message_box",
    "open_academic_references_dialog",
    "open_governance_guide_dialog",
    "open_keyboard_shortcuts_dialog",
    "open_node_colors_guide_dialog",
    "show_info_message",
]

# =========================================================================
# Localized standard message dialogs
# =========================================================================


def localize_button_box(box: QDialogButtonBox) -> QDialogButtonBox:
    """Apply localized captions to standard buttons in a ``QDialogButtonBox`` (DEC-81 Pass 3)."""
    captions = (
        (QDialogButtonBox.StandardButton.Ok, "btn_accept"),
        (QDialogButtonBox.StandardButton.Cancel, "dlg_btn_cancel"),
        (QDialogButtonBox.StandardButton.Close, "mrm2_btn_close"),
        (QDialogButtonBox.StandardButton.Reset, "btn_reset"),
    )
    for std, key in captions:
        btn = box.button(std)
        if btn is not None:
            btn.setText(tr(key))
    return box


def localize_message_box(box: QMessageBox) -> QMessageBox:
    """Apply localized captions to the standard buttons of ``box``."""
    captions = (
        (QMessageBox.StandardButton.Ok, "btn_accept"),
        (QMessageBox.StandardButton.Cancel, "dlg_btn_cancel"),
        (QMessageBox.StandardButton.Close, "mrm2_btn_close"),
    )
    for std, key in captions:
        btn = box.button(std)
        if btn is not None:
            btn.setText(tr(key))
    return box


def show_info_message(
    parent: QWidget | None,
    title: str,
    message: str,
    *,
    icon: QMessageBox.Icon = QMessageBox.Icon.Information,
) -> int:
    """Show a themed informational dialog with a localized ``Aceptar`` / ``OK`` button."""
    box = QMessageBox(icon, title, message, QMessageBox.StandardButton.Ok, parent)
    box.setObjectName("localizedInfoMessage")
    box.setDefaultButton(QMessageBox.StandardButton.Ok)
    localize_message_box(box)
    return box.exec()


# =========================================================================
# Shared dialog scaffolding
# =========================================================================


class _HelpDialog(QDialog):
    """Modal Help dialog base: brand icon, live retranslation and a Close button."""

    def __init__(
        self,
        object_name: str,
        *,
        theme: str | None = None,
        min_size: tuple[int, int] = (640, 420),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        resolved = theme if theme in available_themes() else available_themes()[0]
        self._theme: str = resolved
        self._bus_connected: bool = False
        self.setObjectName(object_name)
        self.setModal(True)
        self.setMinimumSize(*min_size)
        self.resize(min_size[0] + 80, min_size[1] + 60)
        self.setWindowIcon(load_brand_icon(theme=resolved))

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(18, 16, 18, 14)
        self._root.setSpacing(10)

    def _finish_layout(self) -> None:
        row = QHBoxLayout()
        row.addStretch(1)
        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("btnHelpClose")
        self._btn_close.setDefault(True)
        self._btn_close.clicked.connect(self.accept)
        row.addWidget(self._btn_close)
        self._root.addLayout(row)
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True
        self.retranslate_ui()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Refresh every localized caption (overridden by subclasses)."""
        self._btn_close.setText(tr("mrm2_btn_close"))

    def _detach_bus(self) -> None:
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def done(self, result: int) -> None:
        self._detach_bus()
        super().done(result)

    def closeEvent(self, event: Any) -> None:
        self._detach_bus()
        super().closeEvent(event)


def _intro_label(parent: QWidget) -> QLabel:
    lbl = QLabel(parent)
    lbl.setObjectName("lblHelpIntro")
    lbl.setWordWrap(True)
    return lbl


def _readonly_table(name: str, columns: int, parent: QWidget) -> QTableWidget:
    tbl = QTableWidget(0, columns, parent)
    tbl.setObjectName(name)
    tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    tbl.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    tbl.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    tbl.setShowGrid(False)
    tbl.setAlternatingRowColors(False)
    tbl.setWordWrap(True)
    tbl.verticalHeader().setVisible(False)
    tbl.horizontalHeader().setStretchLastSection(False)
    return tbl


# =========================================================================
# 1. Keyboard shortcuts
# =========================================================================

_SHORTCUT_CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "dec81_sc_cat_file",
        (
            "act_new_project", "act_open_project", "act_save_project",
            "act_save_project_as", "act_open_dataset", "act_new_tree", "act_exit",
        ),
    ),
    (
        "dec81_sc_cat_edit",
        (
            "act_undo", "act_redo", "act_copy", "act_copy_tree_image", "act_find_node",
            "act_select_terminal_all", "act_select_terminal_rule", "act_clear_selection",
        ),
    ),
    (
        "dec81_sc_cat_tree",
        (
            "act_define_variable", "act_advanced_options", "act_train_grow",
            "act_prune_tree", "act_zoom_in", "act_zoom_out", "act_zoom_fit",
            "act_zoom_100", "act_subtab_1", "act_subtab_2", "act_subtab_3",
            "act_subtab_4", "act_subtab_5",
        ),
    ),
    ("dec81_sc_cat_mrm", ("act_evaluate_oos", "act_view_audit_trail")),
    (
        "dec81_sc_cat_window",
        (
            "act_toggle_dock_project", "act_toggle_dock_hud",
            "act_window_close_tab", "act_window_next_tab", "act_window_prev_tab",
            "act_cycle_focus", "act_user_manual", "act_shortcuts_help",
        ),
    ),
)
_WHEEL_CATEGORY: str = "dec81_sc_cat_tree"


def _key_text(shortcut: str | Sequence[str]) -> str:
    seqs = (shortcut,) if isinstance(shortcut, str) else tuple(shortcut)
    return " / ".join(
        QKeySequence(s).toString(QKeySequence.SequenceFormat.NativeText) for s in seqs
    )


class KeyboardShortcutsDialog(_HelpDialog):
    """Read-only categorized reference of every active TreeGov keyboard shortcut."""

    def __init__(
        self, *, theme: str | None = None, mode: str = "BANKING",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("keyboardShortcutsDialog", theme=theme, min_size=(560, 480), parent=parent)
        self._mode = mode
        self._table = _readonly_table("tblKeyboardShortcuts", 2, self)
        self._root.addWidget(self._table, 1)
        self._finish_layout()

    def _specs_by_id(self) -> dict[str, ActionSpec]:
        return {s.action_id: s for s in (*STANDARD_SHELL_SPECS, *INTERACTIVE_EDIT_SPECS)}

    def _label(self, spec: ActionSpec) -> str:
        if spec.term_concept is not None:
            return tr_term(spec.term_concept, self._mode).replace("&", "")
        return tr(spec.text_key).replace("&", "") if spec.text_key else spec.action_id

    def shortcut_rows(self) -> list[tuple[str, str, str]]:
        """Return ``(category, action label, key text)`` for every documented shortcut."""
        specs = self._specs_by_id()
        listed = {aid for _k, ids in _SHORTCUT_CATEGORIES for aid in ids}
        rows: list[tuple[str, str, str]] = []
        for cat_key, ids in _SHORTCUT_CATEGORIES:
            cat = tr(cat_key)
            for aid in ids:
                spec = specs.get(aid)
                if spec is not None and spec.shortcut:
                    rows.append((cat, self._label(spec), _key_text(spec.shortcut)))
            if cat_key == _WHEEL_CATEGORY:
                rows.append((cat, tr("dec81_sc_wheel_action"), tr("dec81_sc_wheel_keys")))
        window_cat = tr("dec81_sc_cat_window")
        for spec in STANDARD_SHELL_SPECS:  # never silently drop a new shortcut
            if spec.shortcut and spec.action_id not in listed:
                rows.append((window_cat, self._label(spec), _key_text(spec.shortcut)))
        return rows

    def retranslate_ui(self) -> None:
        super().retranslate_ui()
        self.setWindowTitle(tr("dec81_sc_title"))
        self._table.clear()
        self._table.setRowCount(0)
        self._table.setHorizontalHeaderLabels(
            [tr("dec81_sc_col_action"), tr("dec81_sc_col_shortcut")]
        )
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        current = ""
        bold = self._table.font()
        bold.setBold(True)
        for cat, label, keys in self.shortcut_rows():
            if cat != current:
                current = cat
                r = self._table.rowCount()
                self._table.insertRow(r)
                head = QTableWidgetItem(cat)
                head.setFont(bold)
                head.setFlags(Qt.ItemFlag.ItemIsEnabled)
                head.setBackground(self.palette().alternateBase())
                self._table.setItem(r, 0, head)
                filler = QTableWidgetItem("")
                filler.setFlags(Qt.ItemFlag.ItemIsEnabled)
                filler.setBackground(self.palette().alternateBase())
                self._table.setItem(r, 1, filler)
                self._table.setSpan(r, 0, 1, 2)
            r = self._table.rowCount()
            self._table.insertRow(r)
            self._table.setItem(r, 0, QTableWidgetItem(label))
            key_item = QTableWidgetItem(keys)
            key_item.setTextAlignment(
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
            )
            self._table.setItem(r, 1, key_item)


# =========================================================================
# 2. Governance guide
# =========================================================================

_GOV_ROWS: tuple[tuple[str, str, str], ...] = (
    ("dec81_gg_row_purpose", "dec81_gg_banking_purpose", "dec81_gg_research_purpose"),
    ("dec81_gg_row_estimator", "dec81_gg_banking_estimator", "dec81_gg_research_estimator"),
    ("dec81_gg_row_floor", "dec81_gg_banking_floor", "dec81_gg_research_floor"),
    ("dec81_gg_row_immutable", "dec81_gg_both_immutable", "dec81_gg_both_immutable"),
    ("dec81_gg_row_fingerprint", "dec81_gg_both_fingerprint", "dec81_gg_both_fingerprint"),
    (
        "dec81_gg_row_interventions",
        "dec81_gg_banking_interventions",
        "dec81_gg_research_interventions",
    ),
)


class GovernanceGuideDialog(_HelpDialog):
    """Executive comparison of the two official GUI governance modes."""

    def __init__(self, *, theme: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__("governanceGuideDialog", theme=theme, min_size=(780, 460), parent=parent)
        self._intro = _intro_label(self)
        self._root.addWidget(self._intro)
        self._table = _readonly_table("tblGovernanceGuide", 3, self)
        self._root.addWidget(self._table, 1)
        self._footer = _intro_label(self)
        self._footer.setObjectName("lblGovGuideFooter")
        self._root.addWidget(self._footer)
        self._finish_layout()

    def retranslate_ui(self) -> None:
        super().retranslate_ui()
        self.setWindowTitle(tr("dec81_gg_title"))
        self._intro.setText(tr("dec81_gg_intro"))
        self._footer.setText(tr("dec81_gg_footer"))
        self._table.clear()
        self._table.setRowCount(len(_GOV_ROWS))
        self._table.setHorizontalHeaderLabels(
            [tr("dec81_gg_col_topic"), tr("dec81_gg_mode_banking"), tr("dec81_gg_mode_research")]
        )
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        bold = self._table.font()
        bold.setBold(True)
        for r, (topic, banking, research) in enumerate(_GOV_ROWS):
            head = QTableWidgetItem(tr(topic))
            head.setFont(bold)
            self._table.setItem(r, 0, head)
            self._table.setItem(r, 1, QTableWidgetItem(tr(banking)))
            self._table.setItem(r, 2, QTableWidgetItem(tr(research)))
        self._table.resizeRowsToContents()

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        self._table.resizeRowsToContents()


# =========================================================================
# 2b. Node colors guide (DEC-92A)
# =========================================================================

_BANKING_COLOR_ROWS: tuple[tuple[str, str, str, str], ...] = (
    ("ACCENT", "dec92_nc_blue_label", "dec92_nc_blue_band", "dec92_nc_blue_meaning"),
    ("STATUS_OK", "dec92_nc_green_label", "dec92_nc_green_band", "dec92_nc_green_meaning"),
    ("STATUS_WARN", "dec92_nc_amber_label", "dec92_nc_amber_band", "dec92_nc_amber_meaning"),
    ("STATUS_CRIT", "dec92_nc_red_label", "dec92_nc_red_band", "dec92_nc_red_meaning"),
)


def _swatch_icon(fill_color: str, border_color: str) -> QIcon:
    """Render a crisp 16x16 rounded color badge using theme palette tokens."""
    pm = QPixmap(16, 16)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(fill_color))
    painter.setPen(QColor(border_color))
    painter.drawRoundedRect(1, 1, 13, 13, 3, 3)
    painter.end()
    return QIcon(pm)


class NodeColorsGuideDialog(_HelpDialog):
    """Read-only visual reference for BANKING and RESEARCH node header colors (DEC-92A)."""

    def __init__(self, *, theme: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__("nodeColorsGuideDialog", theme=theme, min_size=(760, 500), parent=parent)
        self._intro = _intro_label(self)
        self._root.addWidget(self._intro)

        self._lbl_banking = QLabel(self)
        self._lbl_banking.setObjectName("lblNodeColorsBankingHeading")
        bold = self._lbl_banking.font()
        bold.setBold(True)
        self._lbl_banking.setFont(bold)
        self._root.addWidget(self._lbl_banking)

        self._banking_table = _readonly_table("tblNodeColorsBanking", 3, self)
        self._root.addWidget(self._banking_table, 2)

        self._lbl_examples = _intro_label(self)
        self._lbl_examples.setObjectName("lblNodeColorsExamples")
        self._root.addWidget(self._lbl_examples)

        self._lbl_research = QLabel(self)
        self._lbl_research.setObjectName("lblNodeColorsResearchHeading")
        self._lbl_research.setFont(bold)
        self._root.addWidget(self._lbl_research)

        self._research_table = _readonly_table("tblNodeColorsResearch", 3, self)
        self._research_table.setMaximumHeight(96)
        self._root.addWidget(self._research_table, 1)

        self._finish_layout()

    @property
    def banking_table(self) -> QTableWidget:
        """Return the BANKING color legend table."""
        return self._banking_table

    @property
    def research_table(self) -> QTableWidget:
        """Return the RESEARCH neutral legend table."""
        return self._research_table

    def _populate_tables(self) -> None:
        pal = PALETTES[self._theme]
        border = pal["BORDER_STRONG"]
        headers = [
            tr("dec92_nc_col_color"),
            tr("dec92_nc_col_band"),
            tr("dec92_nc_col_meaning"),
        ]
        bold = self._banking_table.font()
        bold.setBold(True)

        self._banking_table.clear()
        self._banking_table.setRowCount(len(_BANKING_COLOR_ROWS))
        self._banking_table.setHorizontalHeaderLabels(headers)
        bhdr = self._banking_table.horizontalHeader()
        bhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        bhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        bhdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for row_idx, (token, lbl_key, band_key, mean_key) in enumerate(_BANKING_COLOR_ROWS):
            swatch_item = QTableWidgetItem(_swatch_icon(pal[token], border), tr(lbl_key))
            swatch_item.setFont(bold)
            self._banking_table.setItem(row_idx, 0, swatch_item)
            self._banking_table.setItem(row_idx, 1, QTableWidgetItem(tr(band_key)))
            self._banking_table.setItem(row_idx, 2, QTableWidgetItem(tr(mean_key)))
        self._banking_table.resizeRowsToContents()

        self._research_table.clear()
        self._research_table.setRowCount(1)
        self._research_table.setHorizontalHeaderLabels(headers)
        rhdr = self._research_table.horizontalHeader()
        rhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        rhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        rhdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        neutral_item = QTableWidgetItem(
            _swatch_icon(pal["SURFACE_SUBTLE"], border), tr("dec92_nc_neutral_label")
        )
        neutral_item.setFont(bold)
        self._research_table.setItem(0, 0, neutral_item)
        self._research_table.setItem(0, 1, QTableWidgetItem(tr("dec92_nc_neutral_band")))
        self._research_table.setItem(0, 2, QTableWidgetItem(tr("dec92_nc_neutral_meaning")))
        self._research_table.resizeRowsToContents()

    def retheme(self, theme: str) -> None:
        """Update window icon and repaint all swatch badges from PALETTES[theme]."""
        if theme not in available_themes():
            raise ValueError(f"Unknown theme: {theme!r}")
        self._theme = theme
        self.setWindowIcon(load_brand_icon(theme=theme))
        self._populate_tables()

    def retranslate_ui(self) -> None:
        super().retranslate_ui()
        self.setWindowTitle(tr("dec92_nc_title"))
        self._intro.setText(tr("dec92_nc_intro"))
        self._lbl_banking.setText(tr("dec92_nc_section_banking"))
        self._lbl_examples.setText(tr("dec92_nc_examples"))
        self._lbl_research.setText(tr("dec92_nc_section_research"))
        self._populate_tables()

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        self._banking_table.resizeRowsToContents()
        self._research_table.resizeRowsToContents()


# =========================================================================
# 3. Academic & regulatory references
# =========================================================================


@dataclass(frozen=True, slots=True)
class Reference:
    """One academic source (language-neutral bibliographic data)."""

    category: str  # i18n key of the category heading
    authors: str
    year: int
    title: str
    venue: str
    url: str


@dataclass(frozen=True, slots=True)
class RegulatoryReference:
    """One regulatory framework with an official URL."""

    short_name: str
    title: str
    issuer: str
    year: int
    url: str
    desc_key: str


_DOI = "https://doi.org/"
_C_CHAID, _C_CRT, _C_QUEST, _C_STATS = (
    "dec81_ar_cat_chaid", "dec81_ar_cat_crt", "dec81_ar_cat_quest", "dec81_ar_cat_stats",
)

ACADEMIC_REFERENCES: tuple[Reference, ...] = (
    # --- CHAID & Exhaustive CHAID (5) ---
    Reference(
        _C_CHAID, "Kass, G. V.", 1980,
        "An Exploratory Technique for Investigating Large Quantities of Categorical Data",
        "Journal of the Royal Statistical Society C (Applied Statistics) 29(2), 119-127",
        _DOI + "10.2307/2986296",
    ),
    Reference(
        _C_CHAID, "Biggs, D., de Ville, B., & Suen, E.", 1991,
        "A Method of Choosing Multiway Partitions for Classification and Decision Trees",
        "Journal of Applied Statistics 18(1), 49-62",
        _DOI + "10.1080/02664769100000005",
    ),
    Reference(
        _C_CHAID, "Pearson, K.", 1900,
        "On the criterion that a given system of deviations from the probable in the "
        "case of a correlated system of variables is such that it can be reasonably "
        "supposed to have arisen from random sampling",
        "Philosophical Magazine Ser. 5, 50(302), 157-175",
        _DOI + "10.1080/14786440009463897",
    ),
    Reference(
        _C_CHAID, "Cochran, W. G.", 1954,
        "Some Methods for Strengthening the Common Chi-2 Tests",
        "Biometrics 10(4), 417-451",
        _DOI + "10.2307/3001616",
    ),
    Reference(
        _C_CHAID, "Agresti, A.", 2013,
        "Categorical Data Analysis (3rd ed.), section 3.2.1",
        "Wiley",
        "https://www.wiley.com/en-us/Categorical+Data+Analysis%2C+3rd+Edition-p-9780470463635",
    ),
    # --- C&RT & Pruning (3) ---
    Reference(
        _C_CRT, "Breiman, L., Friedman, J. H., Olshen, R. A., & Stone, C. J.", 1984,
        "Classification and Regression Trees",
        "Wadsworth / Chapman & Hall/CRC",
        _DOI + "10.1201/9781315139470",
    ),
    Reference(
        _C_CRT, "Chan, T. F., Golub, G. H., & LeVeque, R. J.", 1983,
        "Algorithms for Computing the Sample Variance: Analysis and Recommendations",
        "The American Statistician 37(3), 242-247",
        _DOI + "10.1080/00031305.1983.10483115",
    ),
    Reference(
        _C_CRT, "Graham, R. L.", 1969,
        "Bounds on Multiprocessing Timing Anomalies",
        "SIAM Journal on Applied Mathematics 17(2), 416-429",
        _DOI + "10.1137/0117039",
    ),
    # --- QUEST (5) ---
    Reference(
        _C_QUEST, "Loh, W.-Y., & Shih, Y.-S.", 1997,
        "Split Selection Methods for Classification Trees",
        "Statistica Sinica 7(4), 815-840",
        "https://www.statistica.sinica.edu.tw/old/v7n4/loh7412.htm",
    ),
    Reference(
        _C_QUEST, "Brown, M. B., & Forsythe, A. B.", 1974,
        "Robust Tests for the Equality of Variances",
        "Journal of the American Statistical Association 69(346), 364-367",
        _DOI + "10.1080/01621459.1974.10482955",
    ),
    Reference(
        _C_QUEST, "Levene, H.", 1960,
        "Robust tests for equality of variances",
        "In Contributions to Probability and Statistics, Stanford University Press, 278-292",
        "https://www.sup.org/books/title/?id=2716",
    ),
    Reference(
        _C_QUEST, "Fisher, R. A.", 1925,
        "Statistical Methods for Research Workers",
        "Oliver & Boyd, Edinburgh",
        _DOI + "10.1007/978-1-4612-4380-9_6",
    ),
    Reference(
        _C_QUEST, "Press, W. H., Teukolsky, S. A., Vetterling, W. T., & Flannery, B. P.", 2007,
        "Numerical Recipes: The Art of Scientific Computing (3rd ed.), section 5.6",
        "Cambridge University Press",
        "https://numerical.recipes/",
    ),
    # --- Validation, Inference & MRM Statistics (13) ---
    Reference(
        _C_STATS, "Brier, G. W.", 1950,
        "Verification of forecasts expressed in terms of probability",
        "Monthly Weather Review 78(1), 1-3",
        _DOI + "10.1175/1520-0493(1950)078%3C0001:VOFEIT%3E2.0.CO;2",
    ),
    Reference(
        _C_STATS, "Davis, J., & Goadrich, M.", 2006,
        "The relationship between Precision-Recall and ROC curves",
        "Proceedings of the 23rd International Conference on Machine Learning (ICML), 233-240",
        _DOI + "10.1145/1143844.1143874",
    ),
    Reference(
        _C_STATS, "Fagerland, M. W., Hosmer, D. W., & Bofin, A. M.", 2012,
        "Multinomial goodness-of-fit tests for logistic regression models",
        "Statistics in Medicine 31(30), 4238-4253",
        _DOI + "10.1002/sim.5348",
    ),
    Reference(
        _C_STATS, "Hand, D. J., & Till, R. J.", 2001,
        "A simple generalisation of the area under the ROC curve for multiple class classification problems",
        "Machine Learning 45(2), 171-186",
        _DOI + "10.1023/A:1010920819831",
    ),
    Reference(
        _C_STATS, "Hanley, J. A., & McNeil, B. J.", 1982,
        "The meaning and use of the area under a receiver operating characteristic (ROC) curve",
        "Radiology 143(1), 29-36",
        _DOI + "10.1148/radiology.143.1.7063747",
    ),
    Reference(
        _C_STATS, "Heeringa, S. G., West, B. T., & Berglund, P. A.", 2010,
        "Applied Survey Data Analysis",
        "Chapman & Hall/CRC",
        _DOI + "10.1201/9781420080674",
    ),
    Reference(
        _C_STATS, "Hosmer, D. W., & Lemeshow, S.", 1980,
        "A goodness-of-fit test for the multiple logistic regression model",
        "Communications in Statistics - Theory and Methods 9(10), 1043-1069",
        _DOI + "10.1080/03610928008827941",
    ),
    Reference(
        _C_STATS, "Hosmer, D. W., Lemeshow, S., & Sturdivant, R. X.", 2013,
        "Applied Logistic Regression (3rd ed.)",
        "Wiley",
        _DOI + "10.1002/9781118548387",
    ),
    Reference(
        _C_STATS, "Jeffreys, H.", 1946,
        "An invariant form for the prior probability in estimation problems",
        "Proceedings of the Royal Society of London A 186(1007), 453-461",
        _DOI + "10.1098/rspa.1946.0056",
    ),
    Reference(
        _C_STATS, "Kish, L.", 1965,
        "Survey Sampling",
        "Wiley",
        "https://www.wiley.com/en-us/Survey+Sampling-p-9780471109495",
    ),
    Reference(
        _C_STATS, "Kohavi, R.", 1995,
        "A study of cross-validation and bootstrap for accuracy estimation and model selection",
        "Proceedings of the 14th International Joint Conference on Artificial Intelligence (IJCAI), 1137-1143",
        "https://www.ijcai.org/Proceedings/95-2/Papers/016.pdf",
    ),
    Reference(
        _C_STATS, "Massey, F. J.", 1951,
        "The Kolmogorov-Smirnov Test for Goodness of Fit",
        "Journal of the American Statistical Association 46(253), 68-78",
        _DOI + "10.1080/01621459.1951.10500769",
    ),
    Reference(
        _C_STATS, "Siddiqi, N.", 2006,
        "Credit Risk Scorecards: Developing and Implementing Intelligent Credit Scoring",
        "Wiley",
        _DOI + "10.1002/9781119201731",
    ),
)

REGULATORY_REFERENCES: tuple[RegulatoryReference, ...] = (
    RegulatoryReference(
        "Federal Reserve SR 11-7",
        "Supervisory Guidance on Model Risk Management",
        "Board of Governors of the Federal Reserve System / OCC", 2011,
        "https://www.federalreserve.gov/supervisionreg/srletters/sr1107.htm",
        "dec81_ar_reg_sr117",
    ),
    RegulatoryReference(
        "BCBS CRE 32.4",
        "Basel Framework CRE32 - IRB approach: risk components",
        "Basel Committee on Banking Supervision", 2019,
        "https://www.bis.org/basel_framework/chapter/CRE/32.htm",
        "dec81_ar_reg_bcbs",
    ),
    RegulatoryReference(
        "EBA/GL/2017/16",
        "Guidelines on PD estimation, LGD estimation and the treatment of defaulted exposures",
        "European Banking Authority", 2017,
        "https://www.eba.europa.eu/regulation-and-policy/model-validation/"
        "guidelines-on-pd-lgd-estimation-and-treatment-of-defaulted-assets",
        "dec81_ar_reg_eba",
    ),
    RegulatoryReference(
        "IFRS 9",
        "IFRS 9 Financial Instruments",
        "IFRS Foundation / IASB", 2014,
        "https://www.ifrs.org/issued-standards/list-of-standards/ifrs-9-financial-instruments/",
        "dec81_ar_reg_ifrs9",
    ),
)

_CATEGORY_ORDER: tuple[str, ...] = (_C_CHAID, _C_CRT, _C_QUEST, _C_STATS)


def _link(url: str) -> str:
    esc = html.escape(url, quote=True)
    if url.startswith(_DOI):
        raw_doi = url[len(_DOI):].replace("%3C", "<").replace("%3E", ">")
        label = "doi:" + html.escape(raw_doi)
    else:
        label = html.escape(tr("dec81_ar_open_source"))
    return f'<a href="{esc}">{label}</a>'


class AcademicReferencesDialog(_HelpDialog):
    """Searchable academic + regulatory bibliography with clickable official links."""

    def __init__(self, *, theme: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__("academicReferencesDialog", theme=theme, min_size=(720, 520), parent=parent)
        self._filter_text: str = ""
        self._visible_academic: int = 0
        self._visible_regulatory: int = 0
        self._intro = _intro_label(self)
        self._root.addWidget(self._intro)

        bar = QHBoxLayout()
        self._edt_filter = QLineEdit(self)
        self._edt_filter.setObjectName("edtReferenceFilter")
        self._edt_filter.setClearButtonEnabled(True)
        self._edt_filter.textChanged.connect(self.set_filter)
        bar.addWidget(self._edt_filter, 1)
        self._lbl_counter = QLabel(self)
        self._lbl_counter.setObjectName("lblReferenceCounter")
        self._lbl_counter.setProperty("role", "secondary")
        bar.addWidget(self._lbl_counter)
        self._root.addLayout(bar)

        self._browser = QTextBrowser(self)
        self._browser.setObjectName("academicReferencesBrowser")
        self._browser.setOpenExternalLinks(True)
        self._browser.setReadOnly(True)
        self._root.addWidget(self._browser, 1)
        self._finish_layout()

    # --- Public API ---------------------------------------------------------

    @property
    def academic_count(self) -> int:
        return len(ACADEMIC_REFERENCES)

    @property
    def regulatory_count(self) -> int:
        return len(REGULATORY_REFERENCES)

    @property
    def visible_count(self) -> int:
        """Number of references (academic + regulatory) matching the filter."""
        return self._visible_academic + self._visible_regulatory

    def set_filter(self, text: str) -> None:
        self._filter_text = str(text).strip().lower()
        self._render()

    # --- Rendering ----------------------------------------------------------

    def _matches(self, *parts: str) -> bool:
        if not self._filter_text:
            return True
        hay = " ".join(parts).lower()
        return all(tok in hay for tok in self._filter_text.split())

    def _render(self) -> None:
        chunks: list[str] = []
        shown_academic = 0
        for cat in _CATEGORY_ORDER:
            cat_label = tr(cat)
            entries = [
                r for r in ACADEMIC_REFERENCES
                if r.category == cat
                and self._matches(cat_label, r.authors, str(r.year), r.title, r.venue)
            ]
            if not entries:
                continue
            shown_academic += len(entries)
            chunks.append(f"<h3>{html.escape(cat_label)}</h3>")
            for r in entries:
                chunks.append(
                    f"<p>{html.escape(r.authors)} ({r.year}). "
                    f"<b>{html.escape(r.title)}</b>. <i>{html.escape(r.venue)}</i>. "
                    f"{_link(r.url)}</p>"
                )
        reg_label = tr("dec81_ar_cat_regulatory")
        reg_entries = [
            g for g in REGULATORY_REFERENCES
            if self._matches(reg_label, g.short_name, g.title, g.issuer, str(g.year),
                             tr(g.desc_key))
        ]
        if reg_entries:
            chunks.append(f"<h3>{html.escape(reg_label)}</h3>")
            for g in reg_entries:
                chunks.append(
                    f"<p><b>{html.escape(g.short_name)}</b> - {html.escape(g.title)} "
                    f"({html.escape(g.issuer)}, {g.year}). "
                    f"{html.escape(tr(g.desc_key))} {_link(g.url)}</p>"
                )
        self._visible_academic = shown_academic
        self._visible_regulatory = len(reg_entries)
        if not chunks:
            chunks.append(f"<p>{html.escape(tr('dec81_ar_no_match'))}</p>")
        self._browser.setHtml("".join(chunks))
        self._lbl_counter.setText(
            tr("dec81_ar_counter_fmt").format(
                shown=self.visible_count,
                total=self.academic_count + self.regulatory_count,
            )
        )

    def retranslate_ui(self) -> None:
        super().retranslate_ui()
        self.setWindowTitle(tr("dec81_ar_title"))
        self._intro.setText(tr("dec81_ar_intro"))
        self._edt_filter.setPlaceholderText(tr("dec81_ar_search_placeholder"))
        self._render()


# =========================================================================
# Shell entry points
# =========================================================================


def _shell_theme(shell: Any) -> str:
    return str(getattr(shell, "current_theme", available_themes()[0]))


def open_keyboard_shortcuts_dialog(shell: Any, *, modal: bool = True) -> KeyboardShortcutsDialog:
    """Open Help > Keyboard Shortcuts Reference (F1)."""
    dlg = KeyboardShortcutsDialog(
        theme=_shell_theme(shell), mode=str(getattr(shell, "current_mode", "BANKING")),
        parent=shell,
    )
    if modal:
        dlg.exec()
    return dlg


def open_governance_guide_dialog(shell: Any, *, modal: bool = True) -> GovernanceGuideDialog:
    """Open Help > Governance Modes Guide."""
    dlg = GovernanceGuideDialog(theme=_shell_theme(shell), parent=shell)
    if modal:
        dlg.exec()
    return dlg


def open_node_colors_guide_dialog(shell: Any, *, modal: bool = True) -> NodeColorsGuideDialog:
    """Open Help > Node Colors Guide (DEC-92A)."""
    dlg = NodeColorsGuideDialog(theme=_shell_theme(shell), parent=shell)
    if modal:
        dlg.exec()
    return dlg


def open_academic_references_dialog(shell: Any, *, modal: bool = True) -> AcademicReferencesDialog:
    """Open Help > Academic & Regulatory References."""
    dlg = AcademicReferencesDialog(theme=_shell_theme(shell), parent=shell)
    if modal:
        dlg.exec()
    return dlg
