"""Step 1 of 5 in ModelWizard: Growing Algorithm selection (Layer L2).

Architectural contract (docs/8.0.c section 4, DEC-43):
- Pure Layer L2 QWizardPage: zero backend_v3, numpy, pandas, or scipy imports.
- Dedicated uncluttered screen exposing the 4 real TreeGov engines:
  CHAID, CHAID_EXHAUSTIVE, CRT (default), and QUEST.
- Uses themed SVG icons via ``load_icon(..., theme=self._theme)`` with zero
  inline hex colors and zero hardcoded light icons.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QVBoxLayout,
    QWidget,
    QWizardPage,
)

from frontend_v3.advanced_options_dialog import ENGINE_DISPLAY_NAMES
from frontend_v3.i18n import tr
from frontend_v3.icons import load_brand_pixmap, load_icon
from frontend_v3.theme import available_themes

__all__ = ["AlgorithmStep"]

_DEFAULT_THEME: str = available_themes()[0]

_ENGINE_SPECS: tuple[tuple[str, str, str], ...] = (
    ("CHAID", "step1_desc_chaid", "engine-chaid"),
    ("CHAID_EXHAUSTIVE", "step1_desc_chaid_exhaustive", "engine-chaid-exhaustive"),
    ("CRT", "step1_desc_crt", "engine-crt"),
    ("QUEST", "step1_desc_quest", "engine-quest"),
)


class AlgorithmStep(QWizardPage):
    """Step 1 of 5: Spacious vertical selector for the tree growing algorithm."""

    engine_changed = Signal(str)

    def __init__(
        self,
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._radios: dict[str, QRadioButton] = {}
        self._descs: dict[str, QLabel] = {}

        self._build_ui()
        self._refresh_icons()
        self.retranslate_ui()

    def _build_ui(self) -> None:
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Left compact brand rail exclusive to Step 1 (DEC-65).
        self._brand_rail = QFrame(self)
        self._brand_rail.setObjectName("wizardBrandRail")
        self._brand_rail.setFixedWidth(175)
        rail_layout = QVBoxLayout(self._brand_rail)
        rail_layout.setContentsMargins(16, 20, 16, 20)
        rail_layout.setSpacing(8)
        rail_layout.addStretch(1)

        self._lbl_brand_mark = QLabel(self._brand_rail)
        self._lbl_brand_mark.setObjectName("wizardBrandMark")
        self._lbl_brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rail_layout.addWidget(self._lbl_brand_mark)

        self._lbl_brand_name = QLabel(self._brand_rail)
        self._lbl_brand_name.setObjectName("wizardBrandName")
        self._lbl_brand_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rail_layout.addWidget(self._lbl_brand_name)

        self._lbl_brand_subtitle = QLabel(self._brand_rail)
        self._lbl_brand_subtitle.setObjectName("wizardBrandSubtitle")
        self._lbl_brand_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_brand_subtitle.setWordWrap(True)
        rail_layout.addWidget(self._lbl_brand_subtitle)

        rail_layout.addStretch(1)
        root_layout.addWidget(self._brand_rail, 0)

        # Right algorithm selector pane.
        options_host = QWidget(self)
        options_host.setObjectName("wizardAlgorithmOptions")
        layout = QVBoxLayout(options_host)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 16, 16, 16)

        self._engine_group = QButtonGroup(self)
        self._engine_group.setExclusive(True)

        for engine, _desc_key, _icon_name in _ENGINE_SPECS:
            block = QVBoxLayout()
            block.setSpacing(4)

            radio = QRadioButton(ENGINE_DISPLAY_NAMES[engine])
            radio.setObjectName(f"rbEngine_{engine}")
            desc = QLabel()
            desc.setObjectName(f"lblEngineDesc_{engine}")
            desc.setProperty("role", "secondary")
            desc.setWordWrap(True)
            desc.setIndent(28)

            self._engine_group.addButton(radio)
            self._radios[engine] = radio
            self._descs[engine] = desc

            block.addWidget(radio)
            block.addWidget(desc)
            layout.addLayout(block)

        self._radios["CRT"].setChecked(True)
        for engine, radio in self._radios.items():
            radio.toggled.connect(
                lambda checked, eng=engine: self._on_engine_toggled(eng, checked)
            )

        layout.addStretch(1)
        root_layout.addWidget(options_host, 1)

    def _on_engine_toggled(self, engine: str, checked: bool) -> None:
        if checked:
            self.engine_changed.emit(engine)

    def selected_engine(self) -> str:
        """Return the currently selected engine identifier."""
        for engine, radio in self._radios.items():
            if radio.isChecked():
                return engine
        return "CRT"

    def select_engine(self, engine: str) -> None:
        """Programmatically select a growing algorithm."""
        norm = str(engine).strip().upper()
        if norm not in self._radios:
            raise ValueError(f"Unsupported engine: {engine!r}")
        self._radios[norm].setChecked(True)

    def _refresh_icons(self) -> None:
        self._lbl_brand_mark.setPixmap(
            load_brand_pixmap("mark", size=88, theme=self._theme)
        )
        for engine, _desc_key, icon_name in _ENGINE_SPECS:
            self._radios[engine].setIcon(load_icon(icon_name, theme=self._theme))

    def retheme(self, theme: str) -> None:
        """Reload brand mark and algorithm icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update title, subtitle, brand rail copy, and engine descriptions."""
        self.setTitle(tr("wiz2_s1_algo_title"))
        self.setSubTitle(tr("step1_subtitle"))
        self._lbl_brand_name.setText(tr("empty_brand_title"))
        self._lbl_brand_subtitle.setText(tr("brand_subtitle"))
        for engine, desc_key, _icon_name in _ENGINE_SPECS:
            self._descs[engine].setText(tr(desc_key))
