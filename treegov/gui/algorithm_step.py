"""Step 1 of 5 in ModelWizard: Growing Algorithm master-detail catalog (Layer L2).

Architectural contract (docs/8.0.c section 4, DEC-43, DEC-80, DEC-81):
- Pure Layer L2 QWizardPage: zero treegov.core, numpy, pandas, or scipy imports.
- Two-column Master-Detail catalog driven by ``EngineDescriptorDTO``:
  a categorized engine tree (left) and a live technical specification card
  (right). Engines are grouped by statistical family, so the catalog scales
  cleanly as the ``EngineRegistry`` exposes additional families.
- MRM discipline (DEC-80): starts with NO selected engine when opened for a new
  tree (``isComplete() -> False`` until explicitly chosen); pre-selects cleanly
  when an explicit ``initial_engine`` is passed. Family headers never select.
- Uses themed SVG icons via ``load_icon(..., theme=self._theme)`` with zero
  inline hex colors.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QWizardPage,
)

from treegov.gui.advanced_options_dialog import ENGINE_DISPLAY_NAMES
from treegov.gui.i18n import tr
from treegov.gui.icons import load_brand_pixmap, load_icon
from treegov.gui.theme import available_themes
from treegov.gui.view_models import EngineDescriptorDTO

__all__ = ["AlgorithmStep"]

_DEFAULT_THEME: str = available_themes()[0]
_ROW_HEIGHT: int = 30
_ROLE_ENGINE: int = int(Qt.ItemDataRole.UserRole) + 1

_FALLBACK_DESCRIPTORS: tuple[EngineDescriptorDTO, ...] = (
    EngineDescriptorDTO(
        engine_id="CHAID",
        display_name="CHAID",
        family="chi_square",
        supports_costs=True,
        supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
        icon_name="engine-chaid",
        citations=("Kass (1980)",),
    ),
    EngineDescriptorDTO(
        engine_id="CHAID_EXHAUSTIVE",
        display_name="Exhaustive CHAID",
        family="chi_square",
        supports_costs=True,
        supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
        icon_name="engine-chaid-exhaustive",
        citations=("Biggs, de Ville & Suen (1991)",),
    ),
    EngineDescriptorDTO(
        engine_id="CRT",
        display_name="C&RT",
        family="impurity",
        supports_pruning=True,
        supports_surrogates=True,
        supports_costs=True,
        supports_priors=True,
        supported_target_types=("BINARY", "CATEGORICAL", "CONTINUOUS"),
        icon_name="engine-crt",
        citations=("Breiman et al. (1984)",),
    ),
    EngineDescriptorDTO(
        engine_id="QUEST",
        display_name="QUEST",
        family="unbiased_statistical",
        supports_pruning=True,
        supports_costs=True,
        supports_priors=True,
        supported_target_types=("BINARY", "CATEGORICAL"),
        icon_name="engine-quest",
        citations=("Loh & Shih (1997)",),
    ),
)

# Statistical-family -> catalog group. Unknown families fall into "specialized".
_GROUP_BY_FAMILY: dict[str, str] = {
    "chi_square": "classical",
    "impurity": "classical",
    "unbiased_statistical": "classical",
}
_GROUP_LABEL_KEYS: dict[str, str] = {
    "classical": "dec81_algo_family_classical",
    "specialized": "dec81_algo_family_specialized",
}
_GROUP_ORDER: tuple[str, ...] = ("classical", "specialized")
_MULTIWAY_FAMILIES: frozenset[str] = frozenset({"chi_square"})
_BINARY_FAMILIES: frozenset[str] = frozenset({"impurity", "unbiased_statistical"})
_TARGET_LABEL_KEYS: dict[str, str] = {
    "BINARY": "dec81_algo_tgt_binary",
    "CATEGORICAL": "dec81_algo_tgt_categorical",
    "CONTINUOUS": "dec81_algo_tgt_continuous",
}


def _tr_or(key: str, default: str) -> str:
    try:
        return tr(key)
    except KeyError:
        return default


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _group_of(desc: EngineDescriptorDTO) -> str:
    return _GROUP_BY_FAMILY.get(desc.family, "specialized")


def _display_name(desc: EngineDescriptorDTO) -> str:
    return ENGINE_DISPLAY_NAMES.get(desc.engine_id, desc.display_name or desc.engine_id)


class AlgorithmStep(QWizardPage):
    """Step 1 of 5: categorized engine catalog + live technical specification."""

    engine_changed = Signal(str)

    def __init__(
        self,
        *,
        initial_engine: str | None = None,
        engine_descriptors: (
            Mapping[str, EngineDescriptorDTO] | Sequence[EngineDescriptorDTO] | None
        ) = None,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._descriptors: dict[str, EngineDescriptorDTO] = {}
        self._items: dict[str, QTreeWidgetItem] = {}
        self._group_items: dict[str, QTreeWidgetItem] = {}
        self._engine: str = ""
        self._syncing: bool = False

        self._build_ui()
        self._apply_descriptors(engine_descriptors)
        if initial_engine is not None and str(initial_engine).strip():
            self.select_engine(str(initial_engine))
        self._refresh_icons()
        self.retranslate_ui()

    # --- UI construction ---------------------------------------------------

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

        host = QWidget(self)
        host.setObjectName("wizardAlgorithmOptions")
        host_layout = QVBoxLayout(host)
        host_layout.setSpacing(10)
        host_layout.setContentsMargins(20, 14, 20, 14)

        self._lbl_section_header = QLabel(host)
        self._lbl_section_header.setObjectName("lblAlgorithmHeader")
        self._lbl_section_header.setProperty("dialogHeader", True)
        host_layout.addWidget(self._lbl_section_header)

        columns = QHBoxLayout()
        columns.setSpacing(14)

        # Master: categorized engine list (~42%).
        self._tree = QTreeWidget(host)
        self._tree.setObjectName("algorithmCatalogTree")
        self._tree.setHeaderHidden(True)
        self._tree.setIndentation(16)
        self._tree.setRootIsDecorated(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setIconSize(QSize(20, 20))
        self._tree.setExpandsOnDoubleClick(False)
        self._tree.setAnimated(False)
        self._tree.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._tree.setFrameShape(QFrame.Shape.NoFrame)
        self._tree.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self._tree.itemClicked.connect(self._on_item_clicked)
        self._tree.itemSelectionChanged.connect(self._on_selection_changed)
        columns.addWidget(self._tree, 42)

        # Detail: live technical specification card (~58%).
        self._detail_card = QFrame(host)
        self._detail_card.setObjectName("algorithmDetailCard")
        card_layout = QVBoxLayout(self._detail_card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(0)
        self._detail_stack = QStackedWidget(self._detail_card)
        self._detail_stack.setObjectName("algorithmDetailStack")
        card_layout.addWidget(self._detail_stack)

        self._lbl_empty = QLabel(self._detail_stack)
        self._lbl_empty.setObjectName("algorithmEmptyPrompt")
        self._lbl_empty.setProperty("role", "secondary")
        self._lbl_empty.setWordWrap(True)
        self._lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._detail_stack.addWidget(self._lbl_empty)

        self._detail_stack.addWidget(self._build_spec_page())
        columns.addWidget(self._detail_card, 58)

        host_layout.addLayout(columns, 1)
        root_layout.addWidget(host, 1)

    def _build_spec_page(self) -> QWidget:
        page = QWidget(self._detail_stack)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        self._lbl_detail_icon = QLabel(page)
        self._lbl_detail_icon.setObjectName("algoDetailIcon")
        self._lbl_detail_icon.setFixedSize(32, 32)
        head.addWidget(self._lbl_detail_icon)
        self._lbl_detail_name = QLabel(page)
        self._lbl_detail_name.setObjectName("algoDetailName")
        head.addWidget(self._lbl_detail_name)
        self._lbl_detail_badge = QLabel(page)
        self._lbl_detail_badge.setObjectName("algoFamilyBadge")
        head.addWidget(self._lbl_detail_badge)
        head.addStretch(1)
        lay.addLayout(head)

        self._lbl_detail_desc = QLabel(page)
        self._lbl_detail_desc.setObjectName("algoDetailDescription")
        self._lbl_detail_desc.setWordWrap(True)
        self._lbl_detail_desc.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        lay.addWidget(self._lbl_detail_desc)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        self._meta_keys: dict[str, QLabel] = {}
        self._meta_vals: dict[str, QLabel] = {}
        for row, field in enumerate(("citation", "arity", "targets", "caps")):
            key_lbl = QLabel(page)
            key_lbl.setProperty("role", "secondary")
            val_lbl = QLabel(page)
            val_lbl.setObjectName(f"algoMeta_{field}")
            val_lbl.setWordWrap(True)
            val_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(key_lbl, row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(val_lbl, row, 1, Qt.AlignmentFlag.AlignTop)
            self._meta_keys[field] = key_lbl
            self._meta_vals[field] = val_lbl
        lay.addLayout(grid)

        self._gov_frame = QFrame(page)
        self._gov_frame.setObjectName("algoGovernanceNote")
        gov_lay = QVBoxLayout(self._gov_frame)
        gov_lay.setContentsMargins(12, 8, 12, 8)
        gov_lay.setSpacing(2)
        self._lbl_gov_title = QLabel(self._gov_frame)
        self._lbl_gov_title.setObjectName("algoGovernanceTitle")
        self._lbl_gov_text = QLabel(self._gov_frame)
        self._lbl_gov_text.setObjectName("algoGovernanceText")
        self._lbl_gov_text.setWordWrap(True)
        gov_lay.addWidget(self._lbl_gov_title)
        gov_lay.addWidget(self._lbl_gov_text)
        lay.addWidget(self._gov_frame)
        lay.addStretch(1)
        return page

    # --- Catalog population ------------------------------------------------

    def set_engine_descriptors(
        self,
        engine_descriptors: (
            Mapping[str, EngineDescriptorDTO] | Sequence[EngineDescriptorDTO] | None
        ),
    ) -> None:
        """Rebuild the catalog from registry descriptors, keeping a valid selection."""
        self._apply_descriptors(engine_descriptors)
        self._refresh_icons()
        self.retranslate_ui()

    def _apply_descriptors(
        self,
        engine_descriptors: (
            Mapping[str, EngineDescriptorDTO] | Sequence[EngineDescriptorDTO] | None
        ),
    ) -> None:
        collected: dict[str, EngineDescriptorDTO] = {}
        raw: Sequence[object]
        if isinstance(engine_descriptors, Mapping):
            raw = tuple(engine_descriptors.values())
        elif engine_descriptors is not None:
            raw = tuple(engine_descriptors)
        else:
            raw = ()
        for item in raw:
            if isinstance(item, EngineDescriptorDTO) and item.engine_id:
                collected[item.engine_id.strip().upper()] = item
        if not collected:
            collected = {d.engine_id: d for d in _FALLBACK_DESCRIPTORS}
        self._descriptors = collected

        previous = self._engine
        self._syncing = True
        try:
            self._tree.clear()
            self._items.clear()
            self._group_items.clear()
            for group in _GROUP_ORDER:
                members = [d for d in collected.values() if _group_of(d) == group]
                if not members:
                    continue
                header = QTreeWidgetItem(self._tree)
                header.setFlags(Qt.ItemFlag.ItemIsEnabled)
                header.setSizeHint(0, QSize(0, _ROW_HEIGHT))
                header.setData(0, _ROLE_ENGINE, "")
                font = header.font(0)
                font.setBold(True)
                header.setFont(0, font)
                self._group_items[group] = header
                for desc in members:
                    child = QTreeWidgetItem(header)
                    child.setFlags(
                        Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                    )
                    child.setSizeHint(0, QSize(0, _ROW_HEIGHT))
                    child.setData(0, _ROLE_ENGINE, desc.engine_id)
                    self._items[desc.engine_id] = child
                header.setExpanded(True)
            self._engine = previous if previous in self._items else ""
            self._sync_tree_selection()
        finally:
            self._syncing = False
        self._refresh_detail()

    # --- Selection ----------------------------------------------------------

    def _sync_tree_selection(self) -> None:
        self._tree.clearSelection()
        item = self._items.get(self._engine)
        if item is not None:
            item.setSelected(True)
            self._tree.setCurrentItem(item)
        else:
            self._tree.setCurrentItem(None)

    def _commit_engine(self, engine: str) -> None:
        changed = engine != self._engine
        self._engine = engine
        self._refresh_detail()
        self.completeChanged.emit()
        if changed and engine:
            self.engine_changed.emit(engine)

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        engine = str(item.data(0, _ROLE_ENGINE) or "")
        if not engine:  # family header: toggle only, never select an engine.
            item.setExpanded(not item.isExpanded())
            self._syncing = True
            try:
                self._sync_tree_selection()
            finally:
                self._syncing = False
            return
        self._commit_engine(engine)

    def _on_selection_changed(self) -> None:
        if self._syncing:
            return
        selected = self._tree.selectedItems()
        if not selected:
            return
        engine = str(selected[0].data(0, _ROLE_ENGINE) or "")
        if engine:
            self._commit_engine(engine)

    def selected_engine(self) -> str:
        """Return the currently selected engine identifier, or '' if none chosen."""
        return self._engine

    def select_engine(self, engine: str) -> None:
        """Programmatically select a growing algorithm."""
        norm = str(engine).strip().upper()
        if norm not in self._items:
            raise ValueError(f"Unsupported engine: {engine!r}")
        changed = norm != self._engine
        self._syncing = True
        try:
            self._engine = norm
            self._sync_tree_selection()
        finally:
            self._syncing = False
        self._refresh_detail()
        self.completeChanged.emit()
        if changed:
            self.engine_changed.emit(norm)

    def isComplete(self) -> bool:
        """Require explicit MRM algorithm choice before enabling Next (DEC-80)."""
        return bool(self._engine)

    # --- Detail card --------------------------------------------------------

    def _icon_for(self, desc: EngineDescriptorDTO) -> QIcon:
        return load_icon(desc.icon_name or "engine-crt", theme=self._theme)

    def _refresh_detail(self) -> None:
        desc = self._descriptors.get(self._engine)
        if desc is None:
            self._detail_stack.setCurrentIndex(0)
            return
        eid = desc.engine_id
        self._lbl_detail_icon.setPixmap(self._icon_for(desc).pixmap(QSize(28, 28)))
        self._lbl_detail_name.setText(_display_name(desc))
        group = _group_of(desc)
        self._lbl_detail_badge.setText(tr(_GROUP_LABEL_KEYS[group]))
        self._lbl_detail_desc.setText(
            _tr_or(f"dec81_algo_desc_{eid.lower()}", desc.display_name)
        )
        cite = "; ".join(desc.citations) if desc.citations else "—"
        self._meta_vals["citation"].setText(cite)
        if desc.family in _MULTIWAY_FAMILIES:
            arity = tr("dec81_algo_arity_multi")
        elif desc.family in _BINARY_FAMILIES:
            arity = tr("dec81_algo_arity_binary")
        else:
            arity = "—"
        self._meta_vals["arity"].setText(arity)
        targets = [
            _tr_or(_TARGET_LABEL_KEYS.get(t, ""), t.title())
            for t in desc.supported_target_types
        ]
        self._meta_vals["targets"].setText(", ".join(targets) if targets else "—")
        caps: list[str] = []
        if desc.supports_pruning:
            caps.append(tr("dec81_algo_cap_pruning"))
        if desc.supports_surrogates:
            caps.append(tr("dec81_algo_cap_surrogates"))
        if desc.supports_costs or desc.supports_priors:
            caps.append(tr("dec81_algo_cap_costs"))
        if desc.family in _MULTIWAY_FAMILIES:
            caps.append(tr("dec81_algo_cap_merging"))
        self._meta_vals["caps"].setText(" · ".join(caps) if caps else "—")
        self._lbl_gov_text.setText(_tr_or(f"dec81_algo_gov_{eid.lower()}", "—"))
        self._detail_stack.setCurrentIndex(1)

    # --- Theme & i18n -------------------------------------------------------

    def _refresh_icons(self) -> None:
        self._lbl_brand_mark.setPixmap(
            load_brand_pixmap("mark", size=88, theme=self._theme)
        )
        for engine, item in self._items.items():
            item.setIcon(0, self._icon_for(self._descriptors[engine]))
        desc = self._descriptors.get(self._engine)
        if desc is not None:
            self._lbl_detail_icon.setPixmap(self._icon_for(desc).pixmap(QSize(28, 28)))

    def retheme(self, theme: str) -> None:
        """Reload brand mark and algorithm icons for the active theme."""
        self._theme = theme
        self._refresh_icons()

    def retranslate_ui(self) -> None:
        """Update title, brand rail copy, catalog labels and the detail card."""
        self.setTitle(tr("wiz2_s1_algo_title"))
        self.setSubTitle(tr("step1_subtitle"))
        self._lbl_section_header.setText(tr("wiz2_s1_algo_title"))
        self._lbl_brand_name.setText(tr("empty_brand_title"))
        self._lbl_brand_subtitle.setText(tr("brand_subtitle"))
        self._tree.setAccessibleName(tr("dec81_algo_catalog_label"))
        self._lbl_empty.setText(tr("dec81_algo_empty_prompt"))
        for group, header in self._group_items.items():
            header.setText(0, tr(_GROUP_LABEL_KEYS[group]))
        for engine, item in self._items.items():
            item.setText(0, _display_name(self._descriptors[engine]))
        self._meta_keys["citation"].setText(tr("dec81_algo_lbl_citation"))
        self._meta_keys["arity"].setText(tr("dec81_algo_lbl_arity"))
        self._meta_keys["targets"].setText(tr("dec81_algo_lbl_targets"))
        self._meta_keys["caps"].setText(tr("dec81_algo_lbl_caps"))
        self._lbl_gov_title.setText(tr("dec81_algo_lbl_governance"))
        self._refresh_detail()

    def retranslate(self) -> None:
        """Alias for ``retranslate_ui()`` (catalog API symmetry)."""
        self.retranslate_ui()
