"""Pure QPainter audit-sheet NodeItem for TreeCanvas (Layer L2, 3.11 §5.1, DEC-18, DEC-46).

Architectural contract (docs/3.11 §5.1, docs/8.0.c §3.1 & §3.4, CB-S3-02, DEC-46):
- Pure Layer L2 QGraphicsItem: zero treegov.core, numpy, pandas, or scipy imports.
- Consumes immutable ``NodeViewDTO`` (Layer L1) only.
- Fixed audit-sheet geometry: ``NODE_W=220``, ``NODE_H=110``, ``HEADER_H=22``,
  ``BAR_H=7``. No inner ``Impurity (I_G)`` footer cell inside the white card
  (impurity is surfaced in ``node_tooltip_text`` and ``PropertiesHudWidget``).
- Documented exception (3.11 Rule 5.1.1): the node body is ALWAYS a white sheet
  (``#FFFFFF``) with fixed dark ink (``#202124``), subtle table header ink
  (``#5F6368``), and inner grid (``#DADCE0``) plus classic class bar colors in
  both Light and Dark themes.
- Tri-state header rendering (CB-S3-02, DEC-62):
  - ``RESEARCH`` mode: uniform neutral ``$MODE_RESEARCH_FG`` across root and
    all descendants (zero credit-risk traffic lights).
  - ``BANKING`` / ``CUSTOM`` modes: root ``Node 0`` uses primary ``$ACCENT``;
    descendant nodes use risk coloring relative to root event rate ``r_0``
    (``r < 0.7 * r_0`` -> ``$STATUS_OK``, ``0.7 * r_0 <= r <= 1.3 * r_0`` ->
    ``$STATUS_WARN``, ``r > 1.3 * r_0`` -> ``$STATUS_CRIT``; ``$STATUS_OK``
    when ``r_0 <= 0``). ``CUSTOM`` leaves retain warning marker ``⚠``.
  - Pruned override nodes display a discrete ``[P]`` marker.
- Exact Total row format: ``Total ({pct:.2f}) {n:,}`` (no extra ``%``).
- Metadata helper ``footer_text()`` returns ``Impurity (I_G): {gini_impurity:.3f}``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsSceneMouseEvent,
    QStyleOptionGraphicsItem,
    QWidget,
)

from treegov.gui.i18n import tr, tr_term
from treegov.gui.theme import PALETTES, available_themes, contrast_ratio
from treegov.gui.view_models import NodeViewDTO

__all__ = [
    "BAR_H",
    "HEADER_H",
    "NODE_DISPLAY_MODES",
    "NODE_H",
    "NODE_W",
    "NodeItem",
    "node_tooltip_text",
]

NODE_W: float = 220.0
NODE_H: float = 110.0
HEADER_H: float = 22.0
BAR_H: float = 7.0
NODE_DISPLAY_MODES: tuple[str, ...] = ("both", "table", "chart")

# Documented fixed audit-sheet colors (docs/3.11 Rule 5.1.1).
_NODE_SHEET_BG: str = "#FFFFFF"
_NODE_SHEET_FG: str = "#202124"
_NODE_SHEET_SUBTLE_FG: str = "#5F6368"
_NODE_SHEET_BORDER: str = "#DADCE0"
_NODE_HEADER_FG: str = "#FFFFFF"
_NODE_HEADER_FG_LIGHT: str = "#FFFFFF"
_NODE_HEADER_FG_DARK: str = "#0F1722"
_CLASS_BAR_COLORS: tuple[str, ...] = ("#D32F2F", "#2E7D32", "#1A73E8", "#F29900")

_DEFAULT_THEME: str = available_themes()[0]


def _normalize_mode(mode: str) -> str:
    norm = str(mode).strip().upper()
    return norm if norm in ("BANKING", "RESEARCH", "CUSTOM") else "BANKING"


_TOOLTIP_LEAF_REASON_I18N: dict[str, str] = {
    "rama_insuficiente": "leaf_reason_rama_insuficiente",
    "profundidad_maxima": "leaf_reason_profundidad_maxima",
    "max_depth": "leaf_reason_profundidad_maxima",
    "nodo_puro": "leaf_reason_nodo_puro",
    "sin_split_significativo": "leaf_reason_sin_split_significativo",
    "sin_predictores": "leaf_reason_sin_predictores",
    "podado": "leaf_reason_podado",
    "min_child_size": "leaf_reason_min_child_size",
    "min_child_weight": "leaf_reason_min_child_weight",
}


def _localized_sample_label(active_sample: str) -> str:
    if active_sample == "Training":
        return tr("menu_view_sample_train")
    if active_sample == "Testing":
        return tr("sample_lock_testing")
    if active_sample == "OOT":
        return tr("sample_lock_oot")
    return str(active_sample)


def node_tooltip_text(
    node: NodeViewDTO,
    governance_mode: str = "BANKING",
    active_sample: str = "Training",
) -> str:
    """Format a localized, tri-state read-only tooltip summary for a NodeViewDTO."""
    mode = _normalize_mode(governance_mode)
    rate_label = tr_term("pd", mode)
    idx = (
        node.target_class_index
        if 0 <= node.target_class_index < len(node.event_rates)
        else 0
    )
    use_sample_stats = (
        active_sample in ("Testing", "OOT") and node.sample_n is not None
    )
    if use_sample_stats:
        total_n = node.sample_n
        if node.sample_pct_pop is not None:
            total_val = f"{total_n:,} ({node.sample_pct_pop:.2f}%)"
        else:
            total_val = f"{total_n:,}"
        if node.sample_event_rate is not None:
            rate_val = f"{node.sample_event_rate * 100.0:.2f}%"
        elif 0 <= idx < len(node.sample_class_rates):
            rate_val = f"{node.sample_class_rates[idx] * 100.0:.2f}%"
        else:
            rate_val = "—"
    else:
        total_val = f"{node.n:,} ({node.pct_total * 100.0:.2f}%)"
        rate = node.event_rates[idx] if node.event_rates else 0.0
        rate_val = f"{rate * 100.0:.2f}%"

    lines = [
        f"{tr('tree_prop_node')} {node.node_id} ({tr('tree_prop_depth')} {node.depth})",
        f"{tr('menu_view_sample')}: {_localized_sample_label(active_sample)}",
        f"{tr('tree_node_total')}: {total_val}",
        f"{rate_label}: {rate_val}",
        f"{tr('node_tip_predicted')}: {node.predicted_class}",
        f"{tr('node_tip_impurity')}: {node.gini_impurity:.3f}",
    ]
    if node.is_leaf:
        if node.leaf_reason:
            reason_key = _TOOLTIP_LEAF_REASON_I18N.get(node.leaf_reason)
            reason_text = (
                tr(reason_key) if reason_key is not None else node.leaf_reason
            )
            lines.append(f"{tr('node_tip_reason')}: {reason_text}")
    else:
        if node.split_feature:
            lines.append(f"{tr('node_tip_split')}: {node.split_feature}")
        if node.split_stat_label:
            lines.append(node.split_stat_label)
    if node.is_pruned_override:
        lines.append(tr("node_tip_pruned_override"))
    return "\n".join(lines)


def _normalize_display_mode(display_mode: str) -> str:
    norm = str(display_mode).strip().lower()
    if norm not in NODE_DISPLAY_MODES:
        raise ValueError(
            f"Unknown node display mode: {display_mode!r} "
            f"(expected one of {NODE_DISPLAY_MODES})"
        )
    return norm


class NodeItem(QGraphicsItem):
    """Fixed-geometry 220x110 QPainter audit-sheet node card (DEC-46, DEC-49)."""

    def __init__(
        self,
        node: NodeViewDTO,
        *,
        governance_mode: str = "BANKING",
        active_sample: str = "Training",
        root_rate: float | None = None,
        palette: Mapping[str, str] | None = None,
        theme: str = _DEFAULT_THEME,
        display_mode: str = "both",
        is_collapsed: bool = False,
        on_toggle_collapse: Callable[[int], None] | None = None,
        parent: QGraphicsItem | None = None,
    ) -> None:
        super().__init__(parent)
        self._node: NodeViewDTO = node
        self._mode: str = _normalize_mode(governance_mode)
        self._active_sample: str = str(active_sample)
        self._root_rate: float | None = (
            None if root_rate is None else float(root_rate)
        )
        self._palette: dict[str, str] = (
            dict(palette) if palette is not None else dict(PALETTES[theme])
        )
        self._display_mode: str = _normalize_display_mode(display_mode)
        self._is_collapsed: bool = bool(is_collapsed)
        self._on_toggle_collapse: Callable[[int], None] | None = on_toggle_collapse
        self._highlighted: bool = False
        self.setZValue(1.0)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setToolTip(node_tooltip_text(node, self._mode, self._active_sample))

    # --- Public inspection helpers -----------------------------------------

    @property
    def node_id(self) -> int:
        return self._node.node_id

    @property
    def node_dto(self) -> NodeViewDTO:
        return self._node

    @property
    def root_rate(self) -> float | None:
        return self._root_rate

    @property
    def display_mode(self) -> str:
        return self._display_mode

    @property
    def is_collapsed(self) -> bool:
        return self._is_collapsed

    @property
    def has_collapse_button(self) -> bool:
        return (not self._node.is_leaf) and bool(self._node.child_ids)

    def collapse_button_rect(self) -> QRectF:
        """Return the 12x12 local hit rect for the [-] / [+] toggle button."""
        return QRectF(NODE_W - 15.0, NODE_H - 15.0, 12.0, 12.0)

    def set_display_mode(self, display_mode: str) -> None:
        """Switch node rendering mode among ('both', 'table', 'chart')."""
        norm = _normalize_display_mode(display_mode)
        if self._display_mode != norm:
            self._display_mode = norm
            self.update()

    def set_collapsed(self, collapsed: bool) -> None:
        """Update visual collapsed marker state and repaint."""
        flag = bool(collapsed)
        if self._is_collapsed != flag:
            self._is_collapsed = flag
            self.update()

    def trigger_toggle_collapse(self) -> bool:
        """Invoke the registered collapse callback if this is an internal node."""
        if not self.has_collapse_button:
            return False
        if self._on_toggle_collapse is not None:
            self._on_toggle_collapse(self._node.node_id)
            return True
        return False

    def set_highlighted(self, selected: bool) -> None:
        """Synchronize visual selection ring with SelectionController."""
        if self._highlighted != selected:
            self._highlighted = selected
            self.update()

    def set_palette(self, palette: Mapping[str, str]) -> None:
        """Update theme palette tokens and repaint."""
        self._palette = dict(palette)
        self.update()

    def header_color_token(self) -> str:
        """Return semantic palette token for the header band (CB-S3-02, DEC-62)."""
        if self._mode == "RESEARCH":
            return "MODE_RESEARCH_FG"
        if self._node.parent_id is None or self._node.depth == 0:
            return "ACCENT"
        idx = (
            self._node.target_class_index
            if 0 <= self._node.target_class_index < len(self._node.event_rates)
            else 0
        )
        rate = float(self._node.event_rates[idx]) if self._node.event_rates else 0.0
        r0 = self._root_rate
        if r0 is not None:
            if r0 <= 0.0:
                return "STATUS_OK"
            if rate < 0.7 * r0:
                return "STATUS_OK"
            if rate <= 1.3 * r0:
                return "STATUS_WARN"
            return "STATUS_CRIT"
        if rate < 0.07:
            return "STATUS_OK"
        if rate <= 0.13:
            return "STATUS_WARN"
        return "STATUS_CRIT"

    def header_fg_color(self) -> str:
        """Select WCAG 2.1 AA (>= 4.5:1) header foreground ink dynamically (DEC-93C, T28-01)."""
        bg_hex = self._palette[self.header_color_token()]
        c_light = contrast_ratio(_NODE_HEADER_FG_LIGHT, bg_hex)
        c_dark = contrast_ratio(_NODE_HEADER_FG_DARK, bg_hex)
        return _NODE_HEADER_FG_LIGHT if c_light >= c_dark else _NODE_HEADER_FG_DARK

    def header_text(self) -> str:
        """Build centered header band caption with tri-state and override markers."""
        base = tr("node_card_title_fmt").format(id=self._node.node_id)
        markers: list[str] = []
        if self._node.is_leaf and self._mode == "CUSTOM":
            markers.append("⚠")
        if self._node.is_pruned_override:
            markers.append("[P]")
        if markers:
            return f"{base} {' '.join(markers)}"
        return base

    def _use_sample_breakdown(self) -> bool:
        """Return True when true per-node Testing/OOT class counts are populated (DEC-79)."""
        return (
            self._active_sample in ("Testing", "OOT")
            and bool(self._node.sample_class_counts)
            and len(self._node.sample_class_counts) == len(self._node.class_labels)
        )

    def _effective_counts_and_rates(self) -> tuple[tuple[int, ...], tuple[float, ...]]:
        """Return per-class counts and rates consistent with the active sample (DEC-79)."""
        if self._use_sample_breakdown():
            rates = (
                self._node.sample_class_rates
                if len(self._node.sample_class_rates) == len(self._node.class_labels)
                else self._node.event_rates
            )
            return self._node.sample_class_counts, rates
        return self._node.n_events, self._node.event_rates

    def _total_row_values(self) -> tuple[float, int]:
        if self._use_sample_breakdown():
            pct_val = (
                self._node.sample_pct_pop
                if self._node.sample_pct_pop is not None
                else self._node.pct_total * 100.0
            )
            n_disp = (
                self._node.sample_n
                if self._node.sample_n is not None
                else sum(self._node.sample_class_counts)
            )
            return pct_val, n_disp
        pct_val = self._node.pct_total * 100.0
        n_disp = (
            self._node.sample_n
            if self._active_sample in ("Testing", "OOT")
            and self._node.sample_n is not None
            else self._node.n
        )
        return pct_val, n_disp

    def _painted_total_row_values(self) -> tuple[float, int]:
        """Return Total row (pct, n) strictly consistent with painted class rows (DEC-79)."""
        if self._use_sample_breakdown():
            return self._total_row_values()
        return self._node.pct_total * 100.0, self._node.n

    def total_row_text(self) -> str:
        """Return exact 3.11 §5.1 Total row text: ``Total ({pct:.2f}) {n:,}``."""
        pct_val, n_disp = self._total_row_values()
        return f"Total ({pct_val:.2f}) {n_disp:,}"

    def footer_text(self) -> str:
        """Return impurity metadata string (surfaced in tooltip and Properties HUD, DEC-46)."""
        return f"Impurity (I_G): {self._node.gini_impurity:.3f}"

    # --- QGraphicsItem contract --------------------------------------------

    def boundingRect(self) -> QRectF:
        return QRectF(0.0, 0.0, NODE_W, NODE_H)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if (
            self.has_collapse_button
            and event.button() == Qt.MouseButton.LeftButton
            and self.collapse_button_rect().contains(event.pos())
        ):
            self.trigger_toggle_collapse()
            event.accept()
            return
        super().mousePressEvent(event)

    def predicted_class_row_index(self) -> int | None:
        """Return the class row index matching predicted_class (fallback: argmax rate)."""
        labels = self._node.class_labels
        if not labels:
            return None
        pred = str(self._node.predicted_class or "")
        if pred:
            for idx, lbl in enumerate(labels):
                if str(lbl) == pred:
                    return idx
        if self._node.event_rates:
            limit = min(len(labels), len(self._node.event_rates))
            if limit > 0:
                return max(range(limit), key=lambda i: self._node.event_rates[i])
        return 0

    def _predicted_row_highlight_color(self) -> QColor:
        """Return palette-derived neutral highlight color for the predicted-class row."""
        col = QColor(PALETTES[_DEFAULT_THEME]["BORDER"])
        col.setAlpha(105)
        return col

    def _has_sample_overlay(self) -> bool:
        return (
            self._active_sample in ("Testing", "OOT")
            and self._node.sample_n is not None
        )

    def _paint_sample_band(
        self,
        painter: QPainter,
        *,
        band_y: float,
        band_h: float,
    ) -> None:
        """Render a clean, non-overlapping Testing/OOT sample strip (DEC-78)."""
        s_rate = (
            f"{self._node.sample_event_rate * 100.0:.1f}%"
            if self._node.sample_event_rate is not None
            else "—"
        )
        band_rect = QRectF(5.0, band_y, NODE_W - 10.0, band_h)
        painter.fillRect(band_rect, QColor(self._palette["SAMPLE_LOCK_BG"]))
        painter.setPen(QPen(QColor(self._palette["SAMPLE_LOCK_BORDER"]), 0.8))
        painter.drawLine(QPointF(5.0, band_y), QPointF(NODE_W - 5.0, band_y))
        sample_font = QFont("Segoe UI")
        sample_font.setPointSizeF(7.5)
        sample_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(sample_font)
        painter.setPen(QColor(self._palette["SAMPLE_LOCK_FG"]))
        sample_tag = (
            tr("sample_lock_testing")
            if self._active_sample == "Testing"
            else (
                tr("sample_lock_oot")
                if self._active_sample == "OOT"
                else self._active_sample
            )
        )
        painter.drawText(
            QRectF(8.0, band_y, NODE_W - 16.0, band_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"[{sample_tag}] n={self._node.sample_n:,} · {s_rate}",
        )

    def _paint_table_section(
        self,
        painter: QPainter,
        *,
        row_h: float,
        sep_bot_y: float,
        grid_pen: QPen,
    ) -> None:
        col_hdr_y = HEADER_H + 1.0
        col_hdr_h = 12.0
        col_hdr_font = QFont("Segoe UI")
        col_hdr_font.setPointSizeF(7.5)
        painter.setFont(col_hdr_font)
        painter.setPen(QColor(_NODE_SHEET_SUBTLE_FG))
        painter.drawText(
            QRectF(7.0, col_hdr_y, 105.0, col_hdr_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            tr("node_card_col_category"),
        )
        painter.drawText(
            QRectF(114.0, col_hdr_y, 48.0, col_hdr_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            "%",
        )
        painter.drawText(
            QRectF(164.0, col_hdr_y, 49.0, col_hdr_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            "n",
        )
        sep_top_y = col_hdr_y + col_hdr_h
        painter.setPen(grid_pen)
        painter.drawLine(QPointF(5.0, sep_top_y), QPointF(NODE_W - 5.0, sep_top_y))

        body_top = sep_top_y + 1.0
        body_font = QFont("Segoe UI", 8)
        painter.setFont(body_font)
        body_fm = QFontMetricsF(body_font)

        pred_idx = self.predicted_class_row_index()
        pred_bg = self._predicted_row_highlight_color()

        n_classes = len(self._node.class_labels)
        max_rows = min(n_classes, 3)
        eff_counts, eff_rates = self._effective_counts_and_rates()
        y = body_top
        for idx in range(max_rows):
            if y + row_h > sep_bot_y:
                break
            if pred_idx is not None and idx == pred_idx:
                painter.fillRect(QRectF(5.0, y, NODE_W - 10.0, row_h), pred_bg)
            swatch_color = QColor(_CLASS_BAR_COLORS[idx % len(_CLASS_BAR_COLORS)])
            painter.fillRect(QRectF(7.0, y + (row_h - 8.0) / 2.0, 8.0, 8.0), swatch_color)

            label = body_fm.elidedText(
                str(self._node.class_labels[idx]),
                Qt.TextElideMode.ElideRight,
                92.0,
            )
            rate = (
                eff_rates[idx] * 100.0
                if idx < len(eff_rates)
                else 0.0
            )
            cnt = eff_counts[idx] if idx < len(eff_counts) else 0
            painter.setPen(QColor(_NODE_SHEET_FG))
            painter.drawText(
                QRectF(19.0, y, 95.0, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                label,
            )
            painter.drawText(
                QRectF(114.0, y, 48.0, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                f"{rate:.1f}%",
            )
            painter.drawText(
                QRectF(164.0, y, 49.0, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                f"{cnt:,}",
            )
            y += row_h

    def _paint_chart_section(
        self,
        painter: QPainter,
        *,
        sep_bot_y: float,
    ) -> None:
        body_top = HEADER_H + 6.0
        avail_h = max(12.0, sep_bot_y - body_top - 2.0)
        n_classes = min(len(self._node.class_labels), 4)
        if n_classes <= 0:
            return
        row_step = min(18.0, avail_h / float(n_classes))
        bar_h = max(6.0, min(10.0, row_step - 5.0))
        bar_x = 7.0
        max_bar_w = 104.0
        lbl_x = bar_x + max_bar_w + 6.0
        lbl_w = NODE_W - lbl_x - 6.0

        body_font = QFont("Segoe UI", 8)
        painter.setFont(body_font)
        body_fm = QFontMetricsF(body_font)

        pred_idx = self.predicted_class_row_index()
        pred_bg = self._predicted_row_highlight_color()
        _eff_counts, eff_rates = self._effective_counts_and_rates()

        for idx in range(n_classes):
            y = body_top + idx * row_step
            if pred_idx is not None and idx == pred_idx:
                painter.fillRect(QRectF(5.0, y, NODE_W - 10.0, row_step), pred_bg)
            rate = (
                max(0.0, min(1.0, float(eff_rates[idx])))
                if idx < len(eff_rates)
                else 0.0
            )
            # Subtle track behind each horizontal class bar.
            bar_y = y + (row_step - bar_h) / 2.0
            painter.fillRect(
                QRectF(bar_x, bar_y, max_bar_w, bar_h),
                QColor(_NODE_SHEET_BORDER),
            )
            seg_w = max_bar_w * rate
            if seg_w > 0.0:
                painter.fillRect(
                    QRectF(bar_x, bar_y, seg_w, bar_h),
                    QColor(_CLASS_BAR_COLORS[idx % len(_CLASS_BAR_COLORS)]),
                )
            pct_str = f"{rate * 100.0:.1f}%"
            raw_lbl = f"{self._node.class_labels[idx]} {pct_str}"
            elided = body_fm.elidedText(raw_lbl, Qt.TextElideMode.ElideRight, lbl_w)
            painter.setPen(QColor(_NODE_SHEET_FG))
            painter.drawText(
                QRectF(lbl_x, y, lbl_w, row_step),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                elided,
            )

    def _paint_total_row(
        self,
        painter: QPainter,
        *,
        total_y: float,
        row_h: float,
        sep_bot_y: float,
        grid_pen: QPen,
        reserve_collapse_corner: bool,
    ) -> None:
        painter.setPen(grid_pen)
        painter.drawLine(QPointF(5.0, sep_bot_y), QPointF(NODE_W - 5.0, sep_bot_y))
        pct_val, n_disp = self._painted_total_row_values()
        bold_font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        painter.setFont(bold_font)
        painter.setPen(QColor(_NODE_SHEET_FG))
        n_right_pad = 18.0 if reserve_collapse_corner else 7.0
        n_col_w = max(32.0, NODE_W - 164.0 - n_right_pad)
        painter.drawText(
            QRectF(7.0, total_y, 105.0, row_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            "Total",
        )
        painter.drawText(
            QRectF(114.0, total_y, 48.0, row_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            f"({pct_val:.2f})",
        )
        painter.drawText(
            QRectF(164.0, total_y, n_col_w, row_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            f"{n_disp:,}",
        )

    def _paint_collapse_button(self, painter: QPainter) -> None:
        if not self.has_collapse_button:
            return
        btn = self.collapse_button_rect()
        bg_tok = "ACCENT_SUBTLE" if self._is_collapsed else "SURFACE"
        border_tok = "ACCENT" if self._is_collapsed else "BORDER_STRONG"
        fg_tok = "ACCENT" if self._is_collapsed else "FG"
        painter.setBrush(QBrush(QColor(self._palette[bg_tok])))
        painter.setPen(QPen(QColor(self._palette[border_tok]), 1.0))
        painter.drawRect(btn)

        cx = btn.center().x()
        cy = btn.center().y()
        painter.setPen(QPen(QColor(self._palette[fg_tok]), 1.4))
        painter.drawLine(QPointF(cx - 3.0, cy), QPointF(cx + 3.0, cy))
        if self._is_collapsed:
            painter.drawLine(QPointF(cx, cy - 3.0), QPointF(cx, cy + 3.0))

    def paint(
        self,
        painter: QPainter,
        _option: QStyleOptionGraphicsItem,
        _widget: QWidget | None = None,
    ) -> None:
        painter.save()
        rect = self.boundingRect()

        # 1. Fixed white audit sheet body (3.11 Rule 5.1.1).
        painter.fillRect(rect, QColor(_NODE_SHEET_BG))

        # 2. Header band (22 px), centered caption.
        header_rect = QRectF(0.0, 0.0, NODE_W, HEADER_H)
        hdr_color = QColor(self._palette[self.header_color_token()])
        painter.fillRect(header_rect, hdr_color)
        hdr_font = QFont("Segoe UI", 9, QFont.Weight.Bold)
        painter.setFont(hdr_font)
        painter.setPen(QColor(self.header_fg_color()))
        hdr_fm = QFontMetricsF(hdr_font)
        elided_hdr = hdr_fm.elidedText(
            self.header_text(), Qt.TextElideMode.ElideRight, NODE_W - 12.0
        )
        painter.drawText(
            QRectF(6.0, 0.0, NODE_W - 12.0, HEADER_H),
            Qt.AlignmentFlag.AlignCenter,
            elided_hdr,
        )

        # 3-5. Mode-specific body + optional Testing/OOT band + Total row + stacked bar.
        grid_pen = QPen(QColor(_NODE_SHEET_BORDER), 1.0)
        has_sample = self._has_sample_overlay()
        sample_band_h = 13.0 if has_sample else 0.0
        if self._display_mode == "table":
            row_h = 13.5 if has_sample else 15.0
            total_y = NODE_H - 15.0 - 4.0
            sep_bot_y = total_y - 1.0
            body_bot_y = sep_bot_y - sample_band_h
            self._paint_table_section(
                painter, row_h=row_h, sep_bot_y=body_bot_y, grid_pen=grid_pen
            )
            if has_sample:
                self._paint_sample_band(painter, band_y=body_bot_y, band_h=sample_band_h)
            self._paint_total_row(
                painter,
                total_y=total_y,
                row_h=15.0,
                sep_bot_y=sep_bot_y,
                grid_pen=grid_pen,
                reserve_collapse_corner=self.has_collapse_button,
            )
        elif self._display_mode == "chart":
            row_h = 13.0
            total_y = NODE_H - row_h - 4.0
            sep_bot_y = total_y - 1.0
            body_bot_y = sep_bot_y - sample_band_h
            self._paint_chart_section(painter, sep_bot_y=body_bot_y)
            if has_sample:
                self._paint_sample_band(painter, band_y=body_bot_y, band_h=sample_band_h)
            self._paint_total_row(
                painter,
                total_y=total_y,
                row_h=row_h,
                sep_bot_y=sep_bot_y,
                grid_pen=grid_pen,
                reserve_collapse_corner=self.has_collapse_button,
            )
        else:
            row_h = 11.5 if has_sample else 13.0
            bar_top = NODE_H - BAR_H - 5.0
            total_y = bar_top - 13.0 - 2.0
            sep_bot_y = total_y - 1.0
            body_bot_y = sep_bot_y - sample_band_h
            self._paint_table_section(
                painter, row_h=row_h, sep_bot_y=body_bot_y, grid_pen=grid_pen
            )
            if has_sample:
                self._paint_sample_band(painter, band_y=body_bot_y, band_h=sample_band_h)
            self._paint_total_row(
                painter,
                total_y=total_y,
                row_h=13.0,
                sep_bot_y=sep_bot_y,
                grid_pen=grid_pen,
                reserve_collapse_corner=False,
            )
            # Stacked bar (7 px, omitted if n == 0; reserves 18 px on the right for [-]/[+] button).
            eff_counts, _eff_rates = self._effective_counts_and_rates()
            total_events = sum(eff_counts)
            if total_events > 0:
                bar_x = 7.0
                collapse_reserve = 18.0 if self.has_collapse_button else 0.0
                bar_w = max(20.0, NODE_W - 2.0 * bar_x - collapse_reserve)
                cur_x = bar_x
                for idx, cnt in enumerate(eff_counts):
                    if cnt <= 0:
                        continue
                    seg_w = bar_w * (cnt / total_events)
                    painter.fillRect(
                        QRectF(cur_x, bar_top, seg_w, BAR_H),
                        QColor(_CLASS_BAR_COLORS[idx % len(_CLASS_BAR_COLORS)]),
                    )
                    cur_x += seg_w

        # 6. Collapse/expand square button [-] / [+] on internal nodes.
        self._paint_collapse_button(painter)

        # 7. Outer border painted strictly inside boundingRect (3 px ACCENT if selected).
        is_sel = self._highlighted or self.isSelected()
        pen_w = 3.0 if is_sel else 1.0
        border_col = QColor(
            self._palette["ACCENT"] if is_sel else self._palette["BORDER"]
        )
        inset = pen_w / 2.0
        painter.setPen(QPen(border_col, pen_w))
        painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        painter.drawRect(QRectF(inset, inset, NODE_W - pen_w, NODE_H - pen_w))
        painter.restore()
