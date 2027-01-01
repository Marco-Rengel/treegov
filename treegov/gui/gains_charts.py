"""Gains, KS, and ROC diagnostic charts (Phase 3.12.g / Ola 3N / Ola 3O / DEC-81).

Five compact QGraphicsView widgets render cumulative gains, Kolmogorov-Smirnov
(KS), ROC (AUC & Gini), response rate, and cumulative lift directly from the
gains DTO using native ``QPainter`` drawing (zero third-party plotting
dependencies, zero numpy, zero inline hex colors), topped by a compact
executive KPI summary strip (Gini, KS with % pop at max KS, AUC, Max Lift):
- X axis: cumulative population ``n_cum / n_total`` (0%..100%), or FPR for ROC.
- Cumulative Y: ``n_bad_cum / n_bad_total`` formatted as percentage (0%..100%).
- KS Y: Events % (TPR) vs. Non-Events % (FPR) with max-KS separation segment.
- ROC: TPR vs. FPR anchored at (0, 0) and (1, 1) with shaded area & AUC/Gini.
- Response Y: ``bad_rate`` with proportional auto-scaling and percentage ticks.
- Lift Y: ``lift_cum`` formatted as multiplier (``1.0x``).
- Synchronized interactivity: continuous X-proximity detection inside the plot
  area draws a vertical dotted crosshair and circular halo synchronized across
  all 5 charts on hover, with click-to-pin selection emitting ``point_selected``.

All colors derive strictly from the active ``QPalette`` (with derived alpha
channels for the soft 5x5 grid, area fill, crosshair, halo, secondary curve,
and reference overlays) and all labels come from ``treegov.gui.i18n``.
"""

from __future__ import annotations

import math
import re

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QMouseEvent,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from treegov.gui.i18n import tr

__all__ = ["GainsCharts", "parse_leaf_node_id"]

_KINDS: tuple[str, ...] = ("cumulative", "ks", "roc", "response", "lift")
_GRID_FRACTIONS: tuple[float, ...] = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
_GRID_ALPHA: int = 55
_GRID_ALPHA_DARK: int = 46
_AREA_ALPHA: int = 28
_SECONDARY_ALPHA: int = 185
_SECONDARY_ALPHA_DARK: int = 225
_REF_LINE_ALPHA: int = 175
_REF_LABEL_ALPHA: int = 195
_REF_LABEL_ALPHA_DARK: int = 220
_AREA_ALPHA_DARK: int = 42
_CROSSHAIR_ALPHA: int = 180
_HALO_FILL_ALPHA: int = 60
_HALO_RADIUS_PX: float = 8.0
_ACTIVE_DOT_RADIUS_PX: float = 4.5

_LEAF_ID_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^[ln](\d+)$", re.IGNORECASE),
    re.compile(r"^(?:node|nodo)\s*#?\s*(\d+)$", re.IGNORECASE),
    re.compile(r"^(\d+)$"),
)


def _finite(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _ratio(numerator: object, denominator: float | None) -> float | None:
    value = _finite(numerator)
    if value is None or denominator is None or denominator <= 0.0:
        return None
    return value / denominator


def parse_leaf_node_id(raw: object) -> int | None:
    """Resolve an integer leaf ``node_id`` from labels such as ``L5`` or ``Node 5``."""
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw if raw >= 0 else None
    text = str(raw).strip()
    if not text:
        return None
    for pat in _LEAF_ID_PATTERNS:
        match = pat.match(text)
        if match is not None:
            return int(match.group(1))
    return None


def _row_label(row: dict[str, object], idx: int) -> str:
    """Resolve a human-readable node or bucket label for hover tooltips."""
    for key in ("label", "node_id", "node", "segment", "bucket", "leaf", "id"):
        raw = row.get(key)
        if raw is not None and str(raw).strip():
            return str(raw).strip()
    return f"#{idx + 1}"


def _row_node_id(row: dict[str, object], label: str) -> int | None:
    """Extract an optional integer leaf node_id from row metadata or label."""
    for key in ("node_id", "label", "node", "leaf", "id"):
        nid = parse_leaf_node_id(row.get(key))
        if nid is not None:
            return nid
    return parse_leaf_node_id(label)


def _compute_trapezoidal_auc(roc_points: list[tuple[float, float]]) -> float:
    """Compute exact piecewise trapezoidal ROC AUC over (fpr, tpr) points in [0, 1]."""
    pts: list[tuple[float, float]] = [(0.0, 0.0)]
    for fpr, tpr in roc_points:
        pts.append((max(0.0, min(1.0, fpr)), max(0.0, min(1.0, tpr))))
    if pts[-1][0] < 1.0 - 1e-12 or pts[-1][1] < 1.0 - 1e-12:
        pts.append((1.0, 1.0))
    auc = 0.0
    for idx in range(1, len(pts)):
        x0, y0 = pts[idx - 1]
        x1, y1 = pts[idx]
        auc += (x1 - x0) * 0.5 * (y0 + y1)
    return max(0.0, min(1.0, auc))


class _GainsChartView(QGraphicsView):
    """QGraphicsView drawing one executive MRM diagnostic curve via native QPainter."""

    pointHovered = Signal(int)
    pointClicked = Signal(int)
    chartContextMenuRequested = Signal(str, object)

    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind: str = kind
        self._points: list[tuple[float, float]] = []
        self._secondary_points: list[tuple[float, float]] = []
        self._point_meta: list[dict[str, object]] = []
        self._reference: float = 1.0
        self._ks_highlight: tuple[float, float, float, float] | None = None
        self._roc_stats: tuple[float, float] | None = None
        self._active_index: int = -1
        self._last_hover_index: int = -1
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setInteractive(False)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(220)
        self.setMinimumWidth(220)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

    def _on_context_menu(self, pos: QPoint) -> None:
        if self._points:
            self.chartContextMenuRequested.emit(self._kind, self.mapToGlobal(pos))

    def active_index(self) -> int:
        """Return the currently highlighted point index (-1 if none)."""
        return self._active_index

    def set_active_index(self, idx: int) -> None:
        """Highlight the given point index with crosshair and halo (-1 clears)."""
        norm = int(idx)
        target = norm if 0 <= norm < len(self._points) else -1
        if target != self._active_index:
            self._active_index = target
            self.viewport().update()

    def set_points(
        self,
        points: list[tuple[float, float]],
        reference: float,
        labels: list[str] | None = None,
        *,
        secondary_points: list[tuple[float, float]] | None = None,
        ks_highlight: tuple[float, float, float, float] | None = None,
        roc_stats: tuple[float, float] | None = None,
        node_ids: list[int | None] | None = None,
    ) -> None:
        """Set curve coordinates, overlays, reference value, and point metadata."""
        self._points = list(points)
        self._secondary_points = (
            list(secondary_points) if secondary_points is not None else []
        )
        self._reference = float(reference)
        self._ks_highlight = ks_highlight
        self._roc_stats = roc_stats
        self._active_index = -1
        self._last_hover_index = -1
        resolved_labels = (
            list(labels)
            if labels is not None and len(labels) == len(self._points)
            else [f"#{idx + 1}" for idx in range(len(self._points))]
        )
        resolved_nids = (
            list(node_ids)
            if node_ids is not None and len(node_ids) == len(self._points)
            else [parse_leaf_node_id(lbl) for lbl in resolved_labels]
        )
        self._point_meta = []
        for idx, (x, y) in enumerate(self._points):
            meta: dict[str, object] = {
                "node_label": resolved_labels[idx],
                "node_id": resolved_nids[idx],
                "x_pct": float(x),
                "y_val": float(y),
            }
            if idx < len(self._secondary_points):
                meta["y_secondary"] = float(self._secondary_points[idx][1])
            self._point_meta.append(meta)
        self.viewport().update()

    def _compute_y_max(self) -> float:
        """Compute upper Y-axis bound tailored to the active chart kind."""
        if self._kind in ("cumulative", "ks", "roc"):
            return 1.0
        values = [point[1] for point in self._points]
        values.append(self._reference)
        if self._kind == "response":
            return min(1.0, max(0.05, max(values, default=0.10)) * 1.15)
        return max(1.0, max(values, default=1.0)) * 1.05

    def _format_y_tick(self, value: float, y_max: float) -> str:
        """Format a Y-axis tick label as percentage or lift multiplier."""
        if self._kind in ("cumulative", "response", "ks", "roc"):
            if y_max < 0.25:
                return f"{value * 100.0:.1f}%"
            return f"{value * 100.0:.0f}%"
        return f"{value:.1f}x"

    def _format_tooltip_value(self, value: float) -> str:
        """Format a point metric value cleanly for interactive hover tooltips."""
        if self._kind in ("cumulative", "response", "ks", "roc"):
            return f"{value * 100.0:.2f}%"
        return f"{value:.2f}x"

    def _plot_bounds(self) -> tuple[float, float, float, float, float, float]:
        """Return (width, height, left, right, top, bottom) in viewport coordinates."""
        width = float(self.viewport().width())
        height = float(self.viewport().height())
        left = 50.0
        right = max(left + 1.0, width - 16.0)
        top = 32.0
        bottom = max(top + 1.0, height - 38.0)
        return width, height, left, right, top, bottom

    @staticmethod
    def _map_xy(
        x: float,
        y: float,
        *,
        left: float,
        right: float,
        top: float,
        bottom: float,
        y_max: float,
    ) -> QPointF:
        px = left + max(0.0, min(1.0, x)) * (right - left)
        py = bottom - max(0.0, min(y_max, y)) / y_max * (bottom - top)
        return QPointF(px, py)

    def _mapped_point_entries(self) -> list[tuple[QPointF, dict[str, object]]]:
        """Map data points to viewport coordinates alongside their tooltip metadata."""
        if not self._points:
            return []
        _w, _h, left, right, top, bottom = self._plot_bounds()
        if right <= left or bottom <= top:
            return []
        y_max = self._compute_y_max()
        entries: list[tuple[QPointF, dict[str, object]]] = []
        for idx, (x, y) in enumerate(self._points):
            pt = self._map_xy(
                x, y, left=left, right=right, top=top, bottom=bottom, y_max=y_max
            )
            meta = (
                self._point_meta[idx]
                if idx < len(self._point_meta)
                else {"node_label": f"#{idx + 1}", "x_pct": x, "y_val": y}
            )
            entries.append((pt, meta))
        return entries

    def _tooltip_for_meta(self, meta: dict[str, object]) -> str:
        """Build localized hover tooltip text for a curve point."""
        node = str(meta.get("node_label", ""))
        x_pct = float(meta.get("x_pct", 0.0))  # type: ignore[arg-type]
        y_val = float(meta.get("y_val", 0.0))  # type: ignore[arg-type]
        if self._kind == "ks":
            y_sec = float(meta.get("y_secondary", 0.0))  # type: ignore[arg-type]
            ks_gap = abs(y_val - y_sec)
            return tr("gains_chart_tooltip_ks_fmt").format(
                node=node,
                pop=f"{x_pct * 100.0:.1f}%",
                tpr=f"{y_val * 100.0:.2f}%",
                fpr=f"{y_sec * 100.0:.2f}%",
                ks=f"{ks_gap * 100.0:.2f}%",
            )
        if self._kind == "roc":
            return tr("gains_chart_tooltip_roc_fmt").format(
                node=node,
                fpr=f"{x_pct * 100.0:.2f}%",
                tpr=f"{y_val * 100.0:.2f}%",
            )
        return tr("gains_chart_tooltip_fmt").format(
            node=node,
            pop=f"{x_pct * 100.0:.1f}%",
            metric=tr(f"gains_chart_title_{self._kind}"),
            val=self._format_tooltip_value(y_val),
        )

    def _find_nearest_x_index(self, pos: QPointF) -> int:
        """Return index of the nearest point in X when pos is inside plot bounds."""
        if not self._points:
            return -1
        _w, _h, left, right, top, bottom = self._plot_bounds()
        if right <= left or bottom <= top:
            return -1
        if not (left <= pos.x() <= right and top <= pos.y() <= bottom):
            return -1
        entries = self._mapped_point_entries()
        if not entries:
            return -1
        best_idx = -1
        best_key: tuple[float, float] = (float("inf"), float("inf"))
        for idx, (pt, _meta) in enumerate(entries):
            dx = abs(pos.x() - pt.x())
            dy = abs(pos.y() - pt.y())
            cand = (dx, dy)
            if cand < best_key:
                best_key = cand
                best_idx = idx
        return best_idx

    def _find_hover_meta(self, pos: QPointF) -> dict[str, object] | None:
        """Return metadata for the closest curve point in X inside plot bounds."""
        idx = self._find_nearest_x_index(pos)
        if idx < 0 or idx >= len(self._point_meta):
            return None
        return self._point_meta[idx]

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        if self._points:
            idx = self._find_nearest_x_index(event.position())
            if idx >= 0 and idx < len(self._point_meta):
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    self._tooltip_for_meta(self._point_meta[idx]),
                    self.viewport(),
                )
            else:
                QToolTip.hideText()
            if idx != self._last_hover_index:
                self._last_hover_index = idx
                self.pointHovered.emit(idx)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        if event.button() == Qt.MouseButton.LeftButton and self._points:
            idx = self._find_nearest_x_index(event.position())
            if idx >= 0 and idx < len(self._point_meta):
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    self._tooltip_for_meta(self._point_meta[idx]),
                    self.viewport(),
                )
            else:
                QToolTip.hideText()
            self._last_hover_index = idx
            self.pointClicked.emit(idx)
        super().mousePressEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt override)
        QToolTip.hideText()
        if self._last_hover_index != -1:
            self._last_hover_index = -1
            self.pointHovered.emit(-1)
        super().leaveEvent(event)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt override)
        if event.type() in (
            QEvent.Type.PaletteChange,
            QEvent.Type.StyleChange,
        ):
            self.viewport().update()
        super().changeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().paintEvent(event)
        if not self._points:
            return
        painter = QPainter(self.viewport())
        try:
            self._paint(painter)
        finally:
            painter.end()

    def _resolve_theme_colors(
        self,
    ) -> tuple[QColor, QColor, QColor, QColor, QColor, int, int, int]:
        """Resolve palette-derived chart colors with high dark-mode contrast."""
        palette = self.palette()
        text_color = palette.color(QPalette.ColorRole.WindowText)
        axis_color = palette.color(QPalette.ColorRole.Mid)
        base_color = palette.color(QPalette.ColorRole.Base)
        is_dark = base_color.lightness() < 128

        if is_dark:
            grid_color = QColor(text_color)
            grid_color.setAlpha(_GRID_ALPHA_DARK)
            accent = palette.color(QPalette.ColorRole.Link)
            if not accent.isValid():
                accent = palette.color(QPalette.ColorRole.Highlight)
            h, s, l, _a = accent.getHslF()
            if h < 0.0:
                hl = palette.color(QPalette.ColorRole.Highlight)
                h, s, l, _a = hl.getHslF()
            if h < 0.0:
                curve_color = QColor.fromHslF(0.0, 0.0, max(l, 0.72), 1.0)
            else:
                curve_color = QColor.fromHslF(h, max(s, 0.72), max(l, 0.66), 1.0)
            return (
                text_color,
                axis_color,
                grid_color,
                curve_color,
                base_color,
                _SECONDARY_ALPHA_DARK,
                _REF_LABEL_ALPHA_DARK,
                _AREA_ALPHA_DARK,
            )

        grid_color = QColor(axis_color)
        grid_color.setAlpha(_GRID_ALPHA)
        curve_color = palette.color(QPalette.ColorRole.Highlight)
        return (
            text_color,
            axis_color,
            grid_color,
            curve_color,
            base_color,
            _SECONDARY_ALPHA,
            _REF_LABEL_ALPHA,
            _AREA_ALPHA,
        )

    def _curve_points_for_paint(self) -> list[tuple[float, float]]:
        """Return anchored curve coordinates used for stroke and area shading."""
        points = list(self._points)
        if self._kind in ("cumulative", "ks", "roc"):
            points.insert(0, (0.0, 0.0))
        if self._kind == "roc" and points:
            last_x, last_y = points[-1]
            if last_x < 1.0 - 1e-12 or last_y < 1.0 - 1e-12:
                points.append((1.0, 1.0))
        return points

    def _build_area_polygon(
        self,
        points: list[tuple[float, float]],
        mapped: list[QPointF],
        *,
        left: float,
        right: float,
        top: float,
        bottom: float,
        y_max: float,
    ) -> QPolygonF | None:
        """Build statistically accurate area-fill polygon per chart kind (DEC-81 Pass 5).

        - ``cumulative``: wedge strictly between the model curve and the random
          diagonal ``(0, 0) -> (1, 1)`` (net gain over random selection).
        - ``roc``: full area under the curve down to ``y = 0`` (literal AUC).
        - ``ks``, ``response``, ``lift``: ``None`` (no area fill).
        """
        if len(mapped) < 2 or self._kind not in ("cumulative", "roc"):
            return None
        if self._kind == "cumulative":
            wedge = list(mapped)
            last_x, last_y = points[-1]
            if abs(last_y - last_x) > 1e-12:
                wedge.append(
                    self._map_xy(
                        last_x,
                        last_x,
                        left=left,
                        right=right,
                        top=top,
                        bottom=bottom,
                        y_max=y_max,
                    )
                )
            return QPolygonF(wedge)
        return QPolygonF(
            [
                QPointF(mapped[0].x(), bottom),
                *mapped,
                QPointF(mapped[-1].x(), bottom),
            ]
        )

    def _paint(self, painter: QPainter) -> None:
        (
            text_color,
            axis_color,
            grid_color,
            curve_color,
            base_color,
            sec_alpha,
            ref_label_alpha,
            area_alpha,
        ) = self._resolve_theme_colors()

        width, height, left, right, top, bottom = self._plot_bounds()
        if right <= left or bottom <= top:
            return

        y_max = self._compute_y_max()

        def map_point(x: float, y: float) -> QPointF:
            return self._map_xy(
                x, y, left=left, right=right, top=top, bottom=bottom, y_max=y_max
            )

        # Chart title.
        title_font = QFont(self.font())
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(text_color)
        painter.drawText(
            QRectF(6.0, 3.0, width - 12.0, 22.0),
            Qt.AlignmentFlag.AlignCenter,
            tr(f"gains_chart_title_{self._kind}"),
        )

        # Soft 5x5 dotted grid lines at 20% intervals derived from palette.
        painter.setPen(QPen(grid_color, 1.0, Qt.PenStyle.DotLine))
        for frac in _GRID_FRACTIONS[1:]:
            gx = map_point(frac, 0.0).x()
            painter.drawLine(QPointF(gx, top), QPointF(gx, bottom))
            gy = map_point(0.0, y_max * frac).y()
            painter.drawLine(QPointF(left, gy), QPointF(right, gy))

        # Primary X and Y axis spines.
        painter.setPen(QPen(axis_color, 1.0))
        painter.drawLine(map_point(0.0, 0.0), map_point(1.0, 0.0))
        painter.drawLine(map_point(0.0, 0.0), map_point(0.0, y_max))

        # Reference baselines & curve drawing by kind.
        ref_pen_color = QColor(axis_color)
        ref_pen_color.setAlpha(_REF_LINE_ALPHA)
        small_font = QFont(self.font())
        small_font.setPointSizeF(max(7.5, self.font().pointSizeF() - 1.0))
        ref_label_color = QColor(text_color)
        ref_label_color.setAlpha(ref_label_alpha)

        if self._kind in ("cumulative", "roc"):
            painter.setPen(QPen(ref_pen_color, 1.0, Qt.PenStyle.DashLine))
            painter.drawLine(map_point(0.0, 0.0), map_point(1.0, 1.0))
            if self._kind == "cumulative":
                mid = map_point(0.56, 0.50)
                painter.setFont(small_font)
                painter.setPen(ref_label_color)
                painter.drawText(
                    QRectF(
                        min(right - 68.0, mid.x() + 4.0),
                        min(bottom - 16.0, mid.y() + 2.0),
                        66.0,
                        15.0,
                    ),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    tr("gains_chart_ref_random"),
                )
        elif self._kind in ("response", "lift"):
            painter.setPen(QPen(ref_pen_color, 1.0, Qt.PenStyle.DashLine))
            ref_val = self._reference if self._kind == "response" else 1.0
            r0 = map_point(0.0, ref_val)
            r1 = map_point(1.0, ref_val)
            painter.drawLine(r0, r1)
            if self._kind == "response":
                pct_str = f"{self._reference * 100.0:.1f}%"
                ref_text = tr("gains_chart_ref_mean_fmt").format(pct=pct_str)
                label_y = r1.y() - 16.0 if (r1.y() - 16.0) >= top else r1.y() + 2.0
            else:
                ref_text = tr("gains_chart_ref_base")
                label_y = min(bottom - 16.0, r1.y() + 2.0)
            painter.setFont(small_font)
            painter.setPen(ref_label_color)
            painter.drawText(
                QRectF(left + 4.0, label_y, right - left - 8.0, 15.0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                ref_text,
            )

        # Curve points, statistically rigorous area fill, stroke, and markers.
        points = self._curve_points_for_paint()
        mapped = [map_point(x, y) for x, y in points]
        area_polygon = self._build_area_polygon(
            points,
            mapped,
            left=left,
            right=right,
            top=top,
            bottom=bottom,
            y_max=y_max,
        )
        if area_polygon is not None:
            area_color = QColor(curve_color)
            area_color.setAlpha(area_alpha)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(area_color)
            painter.drawPolygon(area_polygon)

        # Secondary Non-Events (FPR) curve + max-KS separation overlay for KS chart.
        if self._kind == "ks" and self._secondary_points:
            sec_points = [(0.0, 0.0), *self._secondary_points]
            sec_mapped = [map_point(x, y) for x, y in sec_points]
            sec_color = QColor(text_color)
            sec_color.setAlpha(sec_alpha)
            painter.setPen(QPen(sec_color, 1.8, Qt.PenStyle.SolidLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolyline(QPolygonF(sec_mapped))
            painter.setPen(QPen(base_color, 1.0))
            painter.setBrush(sec_color)
            for pt in sec_mapped:
                painter.drawEllipse(pt, 2.5, 2.5)

            # Vertical dashed separation line at the exact max-KS point.
            if self._ks_highlight is not None:
                ks_x, ks_fpr, ks_tpr, ks_val = self._ks_highlight
                p_top = map_point(ks_x, max(ks_tpr, ks_fpr))
                p_bot = map_point(ks_x, min(ks_tpr, ks_fpr))
                painter.setPen(QPen(curve_color, 1.8, Qt.PenStyle.DashLine))
                painter.drawLine(p_bot, p_top)
                painter.setPen(QPen(base_color, 1.0))
                painter.setBrush(curve_color)
                painter.drawEllipse(p_top, 3.5, 3.5)
                painter.drawEllipse(p_bot, 3.5, 3.5)

                ks_text = tr("gains_chart_ks_annot_fmt").format(ks=ks_val * 100.0)
                mid_y = 0.5 * (p_top.y() + p_bot.y())
                annot_font = QFont(small_font)
                annot_font.setBold(True)
                fm_annot = QFontMetricsF(annot_font)
                pill_w = max(72.0, fm_annot.horizontalAdvance(ks_text) + 12.0)
                pill_h = 18.0
                place_right = (ks_x <= 0.72) and ((right - p_top.x()) >= (pill_w + 10.0))
                annot_x = (
                    p_top.x() + 8.0
                    if place_right
                    else max(left + 4.0, p_top.x() - pill_w - 8.0)
                )
                annot_y = max(top + 2.0, min(bottom - pill_h - 2.0, mid_y - pill_h / 2.0))
                pill_rect = QRectF(annot_x, annot_y, pill_w, pill_h)
                pill_bg = QColor(base_color)
                pill_bg.setAlpha(220)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pill_bg)
                painter.drawRoundedRect(pill_rect, 3.0, 3.0)
                painter.setFont(annot_font)
                painter.setPen(curve_color)
                painter.drawText(
                    pill_rect,
                    Qt.AlignmentFlag.AlignCenter,
                    ks_text,
                )

            # Compact bottom-right legend for KS chart.
            painter.setFont(small_font)
            leg_y1 = bottom - 30.0
            leg_y2 = bottom - 15.0
            leg_x = right - 108.0
            if leg_x > left + 6.0:
                painter.setPen(QPen(curve_color, 2.0))
                painter.drawLine(QPointF(leg_x, leg_y1 + 6.0), QPointF(leg_x + 12.0, leg_y1 + 6.0))
                painter.setPen(text_color)
                painter.drawText(
                    QRectF(leg_x + 16.0, leg_y1, 90.0, 14.0),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    tr("gains_chart_legend_events"),
                )
                painter.setPen(QPen(sec_color, 1.8))
                painter.drawLine(QPointF(leg_x, leg_y2 + 6.0), QPointF(leg_x + 12.0, leg_y2 + 6.0))
                painter.setPen(text_color)
                painter.drawText(
                    QRectF(leg_x + 16.0, leg_y2, 90.0, 14.0),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    tr("gains_chart_legend_non_events"),
                )

        # Primary curve polyline and markers.
        polygon = QPolygonF(mapped)
        painter.setPen(QPen(curve_color, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(polygon)

        painter.setPen(QPen(base_color, 1.0))
        painter.setBrush(curve_color)
        for pt in mapped:
            painter.drawEllipse(pt, 3.0, 3.0)

        # In-chart AUC & Gini badge for ROC curve (bottom-right open quadrant).
        if self._kind == "roc" and self._roc_stats is not None:
            auc_val, gini_val = self._roc_stats
            annot = tr("gains_chart_roc_annot_fmt").format(
                auc=auc_val, gini=gini_val
            )
            badge_font = QFont(small_font)
            badge_font.setBold(True)
            painter.setFont(badge_font)
            painter.setPen(text_color)
            painter.drawText(
                QRectF(left + 6.0, bottom - 20.0, right - left - 12.0, 16.0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                annot,
            )

        # Synchronized vertical dotted crosshair and circular halo on active point.
        if 0 <= self._active_index < len(self._points):
            ax, ay = self._points[self._active_index]
            active_pt = map_point(ax, ay)

            crosshair_color = QColor(curve_color)
            crosshair_color.setAlpha(_CROSSHAIR_ALPHA)
            painter.setPen(QPen(crosshair_color, 1.5, Qt.PenStyle.DotLine))
            painter.drawLine(
                QPointF(active_pt.x(), top),
                QPointF(active_pt.x(), bottom),
            )

            halo_fill = QColor(curve_color)
            halo_fill.setAlpha(_HALO_FILL_ALPHA)
            painter.setPen(QPen(curve_color, 1.5))
            painter.setBrush(halo_fill)
            painter.drawEllipse(active_pt, _HALO_RADIUS_PX, _HALO_RADIUS_PX)

            painter.setPen(QPen(base_color, 1.5))
            painter.setBrush(curve_color)
            painter.drawEllipse(
                active_pt, _ACTIVE_DOT_RADIUS_PX, _ACTIVE_DOT_RADIUS_PX
            )

        # Formatted Y-axis ticks (6 clean divisions: 0%, 20%, 40%, 60%, 80%, 100%).
        painter.setFont(small_font)
        painter.setPen(text_color)
        for frac in _GRID_FRACTIONS:
            y_val = y_max * frac
            py = map_point(0.0, y_val).y()
            painter.drawText(
                QRectF(2.0, py - 8.0, left - 6.0, 16.0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self._format_y_tick(y_val, y_max),
            )

        # Formatted X-axis ticks (0%, 20%, 40%, 60%, 80%, 100%) and axis title.
        for frac in _GRID_FRACTIONS:
            center = map_point(frac, 0.0).x()
            label = f"{int(round(frac * 100.0))}%"
            painter.drawText(
                QRectF(center - 20.0, bottom + 3.0, 40.0, 14.0),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        x_axis_key = (
            "gains_chart_axis_fpr"
            if self._kind == "roc"
            else "gains_chart_axis_percentile"
        )
        painter.drawText(
            QRectF(left, height - 16.0, right - left, 14.0),
            Qt.AlignmentFlag.AlignCenter,
            tr(x_axis_key),
        )


class GainsCharts(QWidget):
    """Executive KPI strip + 5 synchronized MRM curves (Gains, KS, ROC, Response, Lift)."""

    point_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._series: dict[str, list[tuple[float, float]]] = {
            kind: [] for kind in _KINDS
        }
        self._references: dict[str, float] = {
            "cumulative": 1.0,
            "ks": 1.0,
            "roc": 1.0,
            "response": 0.0,
            "lift": 1.0,
        }
        self._row_labels: list[str] = []
        self._row_node_ids: list[int | None] = []
        self._kpi_values: dict[str, float | None] = {
            "gini": None,
            "ks": None,
            "ks_pop_pct": None,
            "auc": None,
            "max_lift": None,
        }
        self._active_index: int = -1
        self._pinned_index: int = -1

        grid = QGridLayout(self)
        grid.setContentsMargins(4, 4, 4, 4)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        for col in range(6):
            grid.setColumnStretch(col, 1)
        grid.setRowStretch(0, 0)
        grid.setRowStretch(1, 1)
        grid.setRowStretch(2, 1)

        # Row 0: Executive KPI Summary Strip (Gini, KS, AUC, Max Lift).
        self._kpi_strip = QFrame(self)
        self._kpi_strip.setObjectName("gainsChartsKpiStrip")
        kpi_lay = QHBoxLayout(self._kpi_strip)
        kpi_lay.setContentsMargins(8, 6, 8, 6)
        kpi_lay.setSpacing(8)
        self._kpi_caps: dict[str, QLabel] = {}
        self._kpi_vals: dict[str, QLabel] = {}
        for key in ("gini", "ks", "auc", "max_lift"):
            chip = QFrame(self._kpi_strip)
            chip.setObjectName(f"gainsKpiChip_{key}")
            chip.setProperty("kpiChip", True)
            c_lay = QVBoxLayout(chip)
            c_lay.setContentsMargins(10, 4, 10, 4)
            c_lay.setSpacing(1)
            cap = QLabel(chip)
            cap.setObjectName(f"lblGainsKpiCap_{key}")
            cap.setProperty("role", "secondary")
            val = QLabel("—", chip)
            val.setObjectName(f"lblGainsKpiVal_{key}")
            val.setProperty("numeric", True)
            c_lay.addWidget(cap)
            c_lay.addWidget(val)
            self._kpi_caps[key] = cap
            self._kpi_vals[key] = val
            kpi_lay.addWidget(chip, 1)
        self._kpi_strip.setVisible(False)
        grid.addWidget(self._kpi_strip, 0, 0, 1, 6)

        # Empty-state label spanning the chart rows.
        self._empty_label = QLabel(self)
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(self._empty_label, 1, 0, 2, 6)

        # 5 native QPainter diagnostic charts:
        # Row 1: Cumulative Gains (0..1) | KS Curve (2..3) | ROC Curve (4..5)
        # Row 2: Response Rate (0..2)    | Cumulative Lift (3..5)
        placements: dict[str, tuple[int, int, int, int]] = {
            "cumulative": (1, 0, 1, 2),
            "ks": (1, 2, 1, 2),
            "roc": (1, 4, 1, 2),
            "response": (2, 0, 1, 3),
            "lift": (2, 3, 1, 3),
        }
        self._charts: dict[str, _GainsChartView] = {}
        for kind in _KINDS:
            chart = _GainsChartView(kind, self)
            chart.setObjectName(f"gainsChart_{kind}")
            chart.pointHovered.connect(self._on_chart_hovered)
            chart.pointClicked.connect(self._on_chart_clicked)
            chart.chartContextMenuRequested.connect(self._on_chart_context_menu)
            self._charts[kind] = chart
            r, c, rs, cs = placements[kind]
            grid.addWidget(chart, r, c, rs, cs)

        self.retranslate_ui()
        self.set_data(None)

    def _on_context_menu(self, pos: QPoint) -> None:
        if self._points:
            self.chartContextMenuRequested.emit(self._kind, self.mapToGlobal(pos))

    def active_index(self) -> int:
        """Return the synchronized highlighted point index (-1 if none)."""
        return self._active_index

    def pinned_index(self) -> int:
        """Return the click-pinned point index (-1 if unpinned)."""
        return self._pinned_index

    def kpi_metrics(self) -> dict[str, float | None]:
        """Return a copy of the computed executive KPI metrics (Gini, KS, AUC, Max Lift)."""
        return dict(self._kpi_values)

    def label_at(self, idx: int) -> str | None:
        """Return the row label corresponding to point index ``idx``."""
        if 0 <= idx < len(self._row_labels):
            return self._row_labels[idx]
        return None

    def node_id_at(self, idx: int) -> int | None:
        """Return the resolved leaf ``node_id`` for point index ``idx``, if any."""
        if 0 <= idx < len(self._row_node_ids):
            return self._row_node_ids[idx]
        return None

    def grab_chart_pixmap(self, kind: str) -> QPixmap:
        """Capture a single diagnostic chart as a crisp QPixmap (DEC-81 Pass 3)."""
        chart = self._charts.get(str(kind))
        if chart is None:
            return QPixmap()
        return chart.grab()

    def copy_chart_image(self, kind: str) -> bool:
        """Copy an individual diagnostic chart PNG to the system clipboard."""
        pixmap = self.grab_chart_pixmap(kind)
        if pixmap.isNull():
            return False
        clip = QApplication.clipboard()
        if clip is None:
            return False
        clip.setPixmap(pixmap)
        return True

    def copy_full_panel_image(self) -> bool:
        """Copy the composite KPI strip + 5 diagnostic charts PNG to the clipboard."""
        pixmap = self.grab()
        if pixmap.isNull():
            return False
        clip = QApplication.clipboard()
        if clip is None:
            return False
        clip.setPixmap(pixmap)
        return True

    def build_chart_context_menu(self, kind: str) -> QMenu:
        """Build localized right-click context menu for an individual chart."""
        menu = QMenu(self)
        menu.setObjectName(f"gainsChartContextMenu_{kind}")
        act_single = menu.addAction(tr("gains_copy_this_chart"))
        act_single.triggered.connect(lambda _c=False, k=kind: self.copy_chart_image(k))
        act_full = menu.addAction(tr("gains_copy_full_panel_ctx"))
        act_full.triggered.connect(lambda _c=False: self.copy_full_panel_image())
        return menu

    def _on_chart_context_menu(self, kind: str, global_pos: object) -> None:
        if isinstance(global_pos, QPoint):
            self.build_chart_context_menu(kind).exec(global_pos)

    def set_active_index(self, idx: int) -> None:
        """Synchronize the highlighted crosshair/halo index across all 5 charts."""
        norm = int(idx)
        max_len = max((len(pts) for pts in self._series.values()), default=0)
        if norm < 0 or norm >= max_len:
            norm = -1
        self._active_index = norm
        for chart in self._charts.values():
            chart.set_active_index(norm)

    def _on_chart_hovered(self, idx: int) -> None:
        if self._pinned_index >= 0:
            return
        self.set_active_index(idx)

    def _on_chart_clicked(self, idx: int) -> None:
        if idx < 0:
            self._pinned_index = -1
            self.set_active_index(-1)
        else:
            self._pinned_index = idx
            self.set_active_index(idx)
            self.point_selected.emit(idx)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        if event.button() == Qt.MouseButton.LeftButton and self._pinned_index >= 0:
            self._pinned_index = -1
            self.set_active_index(-1)
        super().mousePressEvent(event)

    def _refresh_kpi_labels(self) -> None:
        gini = self._kpi_values["gini"]
        ks = self._kpi_values["ks"]
        ks_pop = self._kpi_values["ks_pop_pct"]
        auc = self._kpi_values["auc"]
        max_lift = self._kpi_values["max_lift"]

        self._kpi_vals["gini"].setText("—" if gini is None else f"{gini:.3f}")
        if ks is not None and ks_pop is not None:
            self._kpi_vals["ks"].setText(
                tr("gains_chart_kpi_ks_val_fmt").format(
                    ks=ks * 100.0, pop=ks_pop * 100.0
                )
            )
        elif ks is not None:
            self._kpi_vals["ks"].setText(f"{ks * 100.0:.1f}%")
        else:
            self._kpi_vals["ks"].setText("—")
        self._kpi_vals["auc"].setText("—" if auc is None else f"{auc:.3f}")
        self._kpi_vals["max_lift"].setText(
            "—" if max_lift is None else f"{max_lift:.2f}x"
        )

    def set_data(self, gains_dto: dict | None) -> None:
        """Extract all 5 diagnostic curve series and KPIs from the DTO."""
        rows = gains_dto.get("rows") if isinstance(gains_dto, dict) else None
        if not isinstance(rows, (list, tuple)) or not rows:
            self._set_empty()
            return
        n_total = _finite(gains_dto.get("n_total"))
        n_bad_total = _finite(gains_dto.get("n_bad"))
        if n_bad_total is None or n_bad_total <= 0.0:
            self._set_empty()
            return
        n_good_total = (
            (n_total - n_bad_total)
            if (n_total is not None and n_total > n_bad_total)
            else 0.0
        )
        global_rate = _finite(gains_dto.get("bad_rate_global")) or 0.0

        series: dict[str, list[tuple[float, float]]] = {
            kind: [] for kind in _KINDS
        }
        ks_fpr_series: list[tuple[float, float]] = []
        labels: dict[str, list[str]] = {kind: [] for kind in _KINDS}
        node_ids: dict[str, list[int | None]] = {kind: [] for kind in _KINDS}
        row_labels: list[str] = []
        row_nids: list[int | None] = []

        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            x = _finite(row.get("pop_cum_pct"))
            if x is None:
                x = _ratio(row.get("n_cum"), n_total)
            if x is None:
                continue
            lbl = _row_label(row, idx)
            nid = _row_node_id(row, lbl)
            row_labels.append(lbl)
            row_nids.append(nid)

            cumulative = _finite(row.get("bad_cum_pct"))
            if cumulative is None:
                cumulative = _ratio(row.get("n_bad_cum"), n_bad_total)
            response = _finite(row.get("bad_rate"))
            lift = _finite(row.get("lift_cum"))

            if cumulative is not None:
                tpr = max(0.0, min(1.0, cumulative))
                series["cumulative"].append((x, tpr))
                labels["cumulative"].append(lbl)
                node_ids["cumulative"].append(nid)

                if n_good_total > 0.0:
                    n_cum = _finite(row.get("n_cum"))
                    n_bad_cum = _finite(row.get("n_bad_cum"))
                    if n_cum is None and n_total is not None:
                        n_cum = x * n_total
                    if n_bad_cum is None:
                        n_bad_cum = tpr * n_bad_total
                    if n_cum is not None and n_bad_cum is not None:
                        fpr = max(
                            0.0,
                            min(1.0, (n_cum - n_bad_cum) / n_good_total),
                        )
                        series["ks"].append((x, tpr))
                        ks_fpr_series.append((x, fpr))
                        labels["ks"].append(lbl)
                        node_ids["ks"].append(nid)

                        series["roc"].append((fpr, tpr))
                        labels["roc"].append(lbl)
                        node_ids["roc"].append(nid)

            if response is not None:
                series["response"].append((x, response))
                labels["response"].append(lbl)
                node_ids["response"].append(nid)
            if lift is not None:
                series["lift"].append((x, lift))
                labels["lift"].append(lbl)
                node_ids["lift"].append(nid)

        if not any(series.values()):
            self._set_empty()
            return

        # Compute exact max-KS highlight, ROC AUC, Gini, and Max Lift.
        ks_highlight: tuple[float, float, float, float] | None = None
        ks_max: float | None = None
        ks_pop: float | None = None
        if series["ks"] and len(series["ks"]) == len(ks_fpr_series):
            best_gap = -1.0
            for (kx, ktpr), (_fx, kfpr) in zip(
                series["ks"], ks_fpr_series, strict=True
            ):
                gap = abs(ktpr - kfpr)
                if gap > best_gap:
                    best_gap = gap
                    ks_max = gap
                    ks_pop = kx
                    ks_highlight = (kx, kfpr, ktpr, gap)

        roc_stats: tuple[float, float] | None = None
        auc_val: float | None = None
        gini_val: float | None = None
        if series["roc"]:
            auc_val = _compute_trapezoidal_auc(series["roc"])
            gini_val = 2.0 * auc_val - 1.0
            roc_stats = (auc_val, gini_val)

        # DEC-93C (T16-03): prefer authoritative backend metrics (incl. weighted
        # binary and multiclass Hand & Till K >= 3) when supplied on the DTO.
        auth_auc = _finite(gains_dto.get("auc"))
        auth_gini = _finite(gains_dto.get("gini"))
        auth_ks = _finite(gains_dto.get("ks"))
        if auth_auc is not None:
            auc_val = auth_auc
        if auth_gini is not None:
            gini_val = auth_gini
        if auth_ks is not None:
            ks_max = auth_ks
        if auc_val is not None and gini_val is not None:
            roc_stats = (auc_val, gini_val)

        max_lift: float | None = (
            max((pt[1] for pt in series["lift"]), default=None)
            if series["lift"]
            else None
        )

        self._series = series
        self._row_labels = row_labels
        self._row_node_ids = row_nids
        self._kpi_values = {
            "gini": gini_val,
            "ks": ks_max,
            "ks_pop_pct": ks_pop,
            "auc": auc_val,
            "max_lift": max_lift,
        }
        self._references = {
            "cumulative": 1.0,
            "ks": 1.0,
            "roc": 1.0,
            "response": global_rate,
            "lift": 1.0,
        }
        self._active_index = -1
        self._pinned_index = -1
        self._empty_label.setVisible(False)
        self._refresh_kpi_labels()
        self._kpi_strip.setVisible(True)

        for kind, chart in self._charts.items():
            chart.set_points(
                series[kind],
                self._references[kind],
                labels=labels[kind],
                secondary_points=ks_fpr_series if kind == "ks" else None,
                ks_highlight=ks_highlight if kind == "ks" else None,
                roc_stats=roc_stats if kind == "roc" else None,
                node_ids=node_ids[kind],
            )
            chart.setVisible(bool(series[kind]))

    def retranslate_ui(self) -> None:
        self._empty_label.setText(tr("gains_chart_empty"))
        self._kpi_caps["gini"].setText(tr("gains_chart_kpi_gini"))
        self._kpi_caps["ks"].setText(tr("gains_chart_kpi_ks"))
        self._kpi_caps["auc"].setText(tr("gains_chart_kpi_auc"))
        self._kpi_caps["max_lift"].setText(tr("gains_chart_kpi_max_lift"))
        self._refresh_kpi_labels()
        for chart in self._charts.values():
            chart.viewport().update()

    def _set_empty(self) -> None:
        self._series = {kind: [] for kind in _KINDS}
        self._row_labels = []
        self._row_node_ids = []
        self._kpi_values = {
            "gini": None,
            "ks": None,
            "ks_pop_pct": None,
            "auc": None,
            "max_lift": None,
        }
        self._active_index = -1
        self._pinned_index = -1
        self._kpi_strip.setVisible(False)
        self._empty_label.setText(tr("gains_chart_empty"))
        self._empty_label.setVisible(True)
        for chart in self._charts.values():
            chart.set_points([], self._references[chart._kind], labels=[])
            chart.setVisible(False)
