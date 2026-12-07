"""Gains charts (Phase 3.12.g / Ola 3N / Ola 3O): native QPainter executive views.

Three compact QGraphicsView widgets render cumulative gains, response rate,
and cumulative lift directly from the gains DTO using native ``QPainter``
drawing (zero third-party plotting dependencies, zero inline hex colors):
- X axis: cumulative population ``n_cum / n_total`` (0%..100%).
- Cumulative Y: ``n_bad_cum / n_bad_total`` formatted as percentage.
- Response Y: ``bad_rate`` with proportional auto-scaling and percentage ticks.
- Lift Y: ``lift_cum`` formatted as multiplier (``1.0x``).
- Synchronized interactivity (Ola 3O): continuous X-proximity detection inside
  the plot area draws a vertical dotted crosshair and circular halo synchronized
  across all 3 charts on hover, with click-to-pin selection.

All colors derive strictly from the active ``QPalette`` (with derived alpha
channels for the soft 4x4 grid, area fill, crosshair, halo, and reference
overlays) and all labels come from ``frontend_v3.i18n``, ensuring seamless
light/dark retheming and EN/ES localization. Benefit and ROI remain explicitly
out of scope.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolTip,
    QWidget,
)

from frontend_v3.i18n import tr

__all__ = ["GainsCharts"]

_KINDS: tuple[str, ...] = ("cumulative", "response", "lift")
_GRID_FRACTIONS: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0)
_GRID_ALPHA: int = 55
_AREA_ALPHA: int = 28
_REF_LINE_ALPHA: int = 175
_REF_LABEL_ALPHA: int = 195
_CROSSHAIR_ALPHA: int = 180
_HALO_FILL_ALPHA: int = 60
_HALO_RADIUS_PX: float = 8.0
_ACTIVE_DOT_RADIUS_PX: float = 4.5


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


def _row_label(row: dict[str, object], idx: int) -> str:
    """Resolve a human-readable node or bucket label for hover tooltips."""
    for key in ("label", "node_id", "node", "segment", "bucket", "leaf", "id"):
        raw = row.get(key)
        if raw is not None and str(raw).strip():
            return str(raw).strip()
    return f"#{idx + 1}"


class _GainsChartView(QGraphicsView):
    """QGraphicsView drawing one executive MRM gains curve via native QPainter."""

    pointHovered = Signal(int)
    pointClicked = Signal(int)

    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind: str = kind
        self._points: list[tuple[float, float]] = []
        self._point_meta: list[dict[str, object]] = []
        self._reference: float = 1.0
        self._active_index: int = -1
        self._last_hover_index: int = -1
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setInteractive(False)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(190)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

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
    ) -> None:
        """Set curve coordinates, reference value, and optional point labels."""
        self._points = list(points)
        self._reference = float(reference)
        self._active_index = -1
        self._last_hover_index = -1
        resolved_labels = (
            list(labels)
            if labels is not None and len(labels) == len(self._points)
            else [f"#{idx + 1}" for idx in range(len(self._points))]
        )
        self._point_meta = [
            {
                "node_label": resolved_labels[idx],
                "x_pct": float(x),
                "y_val": float(y),
            }
            for idx, (x, y) in enumerate(self._points)
        ]
        self.viewport().update()

    def _compute_y_max(self) -> float:
        """Compute upper Y-axis bound tailored to the active chart kind."""
        values = [point[1] for point in self._points]
        if self._kind != "cumulative":
            values.append(self._reference)
        else:
            values.append(1.0)
        if self._kind == "response":
            return min(1.05, max(0.05, max(values, default=0.10)) * 1.15)
        return max(1.0, max(values, default=1.0)) * 1.05

    def _format_y_tick(self, value: float, y_max: float) -> str:
        """Format a Y-axis tick label as percentage or lift multiplier."""
        if self._kind in ("cumulative", "response"):
            if y_max < 0.25:
                return f"{value * 100.0:.1f}%"
            return f"{value * 100.0:.0f}%"
        return f"{value:.1f}x"

    def _format_tooltip_value(self, value: float) -> str:
        """Format a point metric value cleanly for interactive hover tooltips."""
        if self._kind in ("cumulative", "response"):
            return f"{value * 100.0:.2f}%"
        return f"{value:.2f}x"

    def _plot_bounds(self) -> tuple[float, float, float, float, float, float]:
        """Return (width, height, left, right, top, bottom) in viewport coordinates."""
        width = float(self.viewport().width())
        height = float(self.viewport().height())
        left = 50.0
        right = max(left + 1.0, width - 14.0)
        top = 30.0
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
        best_dx = float("inf")
        for idx, (pt, _meta) in enumerate(entries):
            dx = abs(pos.x() - pt.x())
            if dx < best_dx:
                best_dx = dx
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

    def _paint(self, painter: QPainter) -> None:
        palette = self.palette()
        text_color = palette.color(QPalette.ColorRole.WindowText)
        axis_color = palette.color(QPalette.ColorRole.Mid)
        curve_color = palette.color(QPalette.ColorRole.Highlight)
        base_color = palette.color(QPalette.ColorRole.Base)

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

        # Soft 4x4 dotted grid lines derived from palette axis_color.
        grid_color = QColor(axis_color)
        grid_color.setAlpha(_GRID_ALPHA)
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

        # Reference baseline: diagonal for cumulative gains, global event rate
        # for response rate, and 1.0x baseline for cumulative lift.
        ref_pen_color = QColor(axis_color)
        ref_pen_color.setAlpha(_REF_LINE_ALPHA)
        painter.setPen(QPen(ref_pen_color, 1.0, Qt.PenStyle.DashLine))

        small_font = QFont(self.font())
        small_font.setPointSizeF(max(7.5, self.font().pointSizeF() - 1.0))
        ref_label_color = QColor(text_color)
        ref_label_color.setAlpha(_REF_LABEL_ALPHA)

        if self._kind == "cumulative":
            p0 = map_point(0.0, 0.0)
            p1 = map_point(1.0, 1.0)
            painter.drawLine(p0, p1)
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
        else:
            ref_val = self._reference if self._kind == "response" else 1.0
            r0 = map_point(0.0, ref_val)
            r1 = map_point(1.0, ref_val)
            painter.drawLine(r0, r1)
            if self._kind == "response":
                pct_str = f"{self._reference * 100.0:.1f}%"
                ref_text = tr("gains_chart_ref_mean_fmt").format(pct=pct_str)
            else:
                ref_text = tr("gains_chart_ref_base")
            label_y = r1.y() - 16.0 if (r1.y() - 16.0) >= top else r1.y() + 2.0
            painter.setFont(small_font)
            painter.setPen(ref_label_color)
            painter.drawText(
                QRectF(left + 4.0, label_y, right - left - 8.0, 15.0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                ref_text,
            )

        # Curve points, subtle area fill under the curve, stroke, and markers.
        points = list(self._points)
        if self._kind == "cumulative":
            points.insert(0, (0.0, 0.0))
        mapped = [map_point(x, y) for x, y in points]
        if len(mapped) >= 2:
            area_points = [
                QPointF(mapped[0].x(), bottom),
                *mapped,
                QPointF(mapped[-1].x(), bottom),
            ]
            area_color = QColor(curve_color)
            area_color.setAlpha(_AREA_ALPHA)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(area_color)
            painter.drawPolygon(QPolygonF(area_points))

        polygon = QPolygonF(mapped)
        painter.setPen(QPen(curve_color, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(polygon)

        painter.setPen(QPen(base_color, 1.0))
        painter.setBrush(curve_color)
        for pt in mapped:
            painter.drawEllipse(pt, 3.0, 3.0)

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

        # Formatted Y-axis ticks (5 divisions: 0%, 25%, 50%, 75%, 100% of y_max).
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

        # Formatted X-axis ticks (0%, 25%, 50%, 75%, 100%) and axis title.
        for frac in _GRID_FRACTIONS:
            center = map_point(frac, 0.0).x()
            label = f"{int(round(frac * 100.0))}%"
            painter.drawText(
                QRectF(center - 20.0, bottom + 3.0, 40.0, 14.0),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.drawText(
            QRectF(left, height - 16.0, right - left, 14.0),
            Qt.AlignmentFlag.AlignCenter,
            tr("gains_chart_axis_percentile"),
        )


class GainsCharts(QWidget):
    """Horizontal row of cumulative, response-rate, and lift curves from the gains DTO."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._series: dict[str, list[tuple[float, float]]] = {
            kind: [] for kind in _KINDS
        }
        self._references: dict[str, float] = {
            "cumulative": 1.0,
            "response": 0.0,
            "lift": 1.0,
        }
        self._active_index: int = -1
        self._pinned_index: int = -1
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._empty_label = QLabel(self)
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._empty_label, 1)
        self._charts: dict[str, _GainsChartView] = {}
        for kind in _KINDS:
            chart = _GainsChartView(kind, self)
            chart.setObjectName(f"gainsChart_{kind}")
            chart.pointHovered.connect(self._on_chart_hovered)
            chart.pointClicked.connect(self._on_chart_clicked)
            self._charts[kind] = chart
            layout.addWidget(chart, 1)
        self.retranslate_ui()
        self.set_data(None)

    def active_index(self) -> int:
        """Return the synchronized highlighted point index (-1 if none)."""
        return self._active_index

    def pinned_index(self) -> int:
        """Return the click-pinned point index (-1 if unpinned)."""
        return self._pinned_index

    def set_active_index(self, idx: int) -> None:
        """Synchronize the highlighted crosshair/halo index across all 3 charts."""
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

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        if event.button() == Qt.MouseButton.LeftButton and self._pinned_index >= 0:
            self._pinned_index = -1
            self.set_active_index(-1)
        super().mousePressEvent(event)

    def set_data(self, gains_dto: dict | None) -> None:
        """Extract the three curve series from the DTO; hide charts when empty."""
        rows = gains_dto.get("rows") if isinstance(gains_dto, dict) else None
        if not isinstance(rows, (list, tuple)) or not rows:
            self._set_empty()
            return
        n_total = _finite(gains_dto.get("n_total"))
        n_bad_total = _finite(gains_dto.get("n_bad"))
        # Without events there is no gains curve: prevent division by zero and
        # display the same empty state as an unavailable table.
        if n_bad_total is None or n_bad_total <= 0.0:
            self._set_empty()
            return
        global_rate = _finite(gains_dto.get("bad_rate_global")) or 0.0
        series: dict[str, list[tuple[float, float]]] = {
            kind: [] for kind in _KINDS
        }
        labels: dict[str, list[str]] = {kind: [] for kind in _KINDS}
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            x = _finite(row.get("pop_cum_pct"))
            if x is None:
                x = _ratio(row.get("n_cum"), n_total)
            if x is None:
                continue
            lbl = _row_label(row, idx)
            cumulative = _finite(row.get("bad_cum_pct"))
            if cumulative is None:
                cumulative = _ratio(row.get("n_bad_cum"), n_bad_total)
            response = _finite(row.get("bad_rate"))
            lift = _finite(row.get("lift_cum"))
            if cumulative is not None:
                series["cumulative"].append((x, cumulative))
                labels["cumulative"].append(lbl)
            if response is not None:
                series["response"].append((x, response))
                labels["response"].append(lbl)
            if lift is not None:
                series["lift"].append((x, lift))
                labels["lift"].append(lbl)
        if not any(series.values()):
            self._set_empty()
            return

        self._series = series
        self._references = {
            "cumulative": 1.0,
            "response": global_rate,
            "lift": 1.0,
        }
        self._active_index = -1
        self._pinned_index = -1
        self._empty_label.setVisible(False)
        for kind, chart in self._charts.items():
            chart.set_points(series[kind], self._references[kind], labels=labels[kind])
            chart.setVisible(bool(series[kind]))

    def retranslate_ui(self) -> None:
        self._empty_label.setText(tr("gains_chart_empty"))
        for chart in self._charts.values():
            chart.viewport().update()

    def _set_empty(self) -> None:
        self._series = {kind: [] for kind in _KINDS}
        self._active_index = -1
        self._pinned_index = -1
        self._empty_label.setText(tr("gains_chart_empty"))
        self._empty_label.setVisible(True)
        for chart in self._charts.values():
            chart.set_points([], self._references[chart._kind], labels=[])
            chart.setVisible(False)
