"""Theme-aware SVG icon loader with HiDPI multi-resolution caching (L0).

All icons live directly under frontend_v3/resources/icons/ (flat packaging,
DEC-43) and use ``currentColor`` so they recolor dynamically against
``PALETTES[theme]`` with zero hardcoded colors.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from frontend_v3.theme import PALETTES, available_themes

ICONS_DIR: Path = Path(__file__).resolve().parent / "resources" / "icons"

ICON_NAMES_V1: tuple[str, ...] = (
    "open-dataset",
    "new-model",
    "train",
    "evaluate-oos",
    "load-oot",
    "prune",
    "zoom-in",
    "zoom-out",
    "zoom-fit",
    "type-nominal",
    "type-ordinal",
    "type-continuous",
    "engine-crt",
    "engine-chaid",
    "engine-chaid-exhaustive",
    "engine-quest",
    "gov-banking",
    "gov-research",
    "move-one-right",
    "move-one-left",
    "move-all-right",
    "move-all-left",
)

ICON_NAMES_V2_NEW: tuple[str, ...] = (
    "gov-custom",
    "audit-shield",
    "warning-amber",
    "new-project",
    "open-project",
    "save-project",
    "export",
    "undo",
    "redo",
    "copy-tsv",
    "find-node",
    "sample-train",
    "sample-lock",
    "dock-left",
    "dock-right",
    "split-view",
    "define-variable",
    "define-split",
)

ALL_ICON_NAMES: tuple[str, ...] = ICON_NAMES_V1 + ICON_NAMES_V2_NEW

_HIDPI_SCALES: tuple[float, ...] = (1.0, 2.0)
_ICON_CACHE: dict[tuple[str, str, str, int], QIcon] = {}


def _resolve_color(
    theme: str,
    color_token: str,
    color_override: str | None,
) -> str:
    """Resolve the active stroke/fill color for an icon request."""
    if theme not in PALETTES:
        raise ValueError(
            f"Unknown theme: {theme!r} (available: {available_themes()})"
        )
    if color_override is not None:
        if not isinstance(color_override, str) or not color_override.strip():
            raise ValueError(
                f"color_override must be a non-empty string, got: {color_override!r}"
            )
        return color_override.strip()
    palette = PALETTES[theme]
    if color_token not in palette:
        raise ValueError(
            f"Unknown color token {color_token!r} for theme {theme!r}"
        )
    return palette[color_token]


def _render_hidpi_icon(svg_bytes: bytes, size: int) -> QIcon:
    """Render an SVG payload into a multi-resolution HiDPI QIcon (1x and 2x)."""
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    if not renderer.isValid():
        raise ValueError("Invalid SVG payload; QSvgRenderer failed to parse data")
    icon = QIcon()
    for dpr in _HIDPI_SCALES:
        pixel_dim = max(1, int(round(size * dpr)))
        pixmap = QPixmap(pixel_dim, pixel_dim)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            renderer.render(painter, QRectF(0.0, 0.0, float(pixel_dim), float(pixel_dim)))
        finally:
            painter.end()
        pixmap.setDevicePixelRatio(dpr)
        icon.addPixmap(pixmap)
    return icon


def clear_icon_cache() -> None:
    """Clear the process-wide HiDPI icon cache."""
    _ICON_CACHE.clear()


def icon_cache_size() -> int:
    """Return the number of cached (name, theme, color, size) icon entries."""
    return len(_ICON_CACHE)


def load_icon(
    name: str,
    theme: str = "light",
    color_token: str = "FG",
    *,
    color_override: str | None = None,
    size: int = 16,
) -> QIcon:
    """Load and cache a theme-aware HiDPI SVG icon; fail-fast if missing.

    Parameters
    ----------
    name:
        Icon stem (without ``.svg``) located in ``ICONS_DIR``.
    theme:
        Palette theme name (``"light"`` or ``"dark"``).
    color_token:
        Semantic token name in ``PALETTES[theme]`` used to replace
        ``currentColor`` when ``color_override`` is not supplied.
    color_override:
        Optional explicit color string overriding ``color_token``.
    size:
        Logical square icon size in pixels (rendered at 1x and 2x DPR).
    """
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or ".." in name:
        raise ValueError(f"Invalid icon name: {name!r}")
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ValueError(f"Icon size must be a positive integer, got: {size!r}")

    color = _resolve_color(theme, color_token, color_override)
    cache_key = (name, theme, color, size)
    cached = _ICON_CACHE.get(cache_key)
    if cached is not None:
        return cached

    svg_path = ICONS_DIR / f"{name}.svg"
    if not svg_path.is_file():
        raise FileNotFoundError(
            f"Unknown icon {name!r}: expected SVG file at {svg_path}"
        )

    svg_text = svg_path.read_text(encoding="utf-8")
    colored_svg = svg_text.replace("currentColor", color)
    icon = _render_hidpi_icon(colored_svg.encode("utf-8"), size)
    _ICON_CACHE[cache_key] = icon
    return icon


__all__ = [
    "ALL_ICON_NAMES",
    "ICONS_DIR",
    "ICON_NAMES_V1",
    "ICON_NAMES_V2_NEW",
    "clear_icon_cache",
    "icon_cache_size",
    "load_icon",
]
