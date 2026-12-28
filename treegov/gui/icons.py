"""Theme-aware duotone SVG icon loader with HiDPI multi-resolution caching (L0).

All icons live directly under treegov/gui/resources/icons/ (flat packaging,
DEC-43, DEC-48) and use ``currentColor`` plus ``$TOKEN`` semantic placeholders
so they recolor dynamically against ``PALETTES[theme]`` with zero hardcoded hex
colors.
"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from treegov.gui.theme import PALETTES, available_themes

ICONS_DIR: Path = Path(__file__).resolve().parent / "resources" / "icons"
BRAND_DIR: Path = Path(__file__).resolve().parent / "resources" / "brand"
_DEFAULT_THEME: str = available_themes()[0]
_BRAND_ICON_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128)
_TOKEN_RE = re.compile(r"\$([A-Z_]+)")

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
    "node-table",
    "node-chart",
    "node-both",
    "orient-td",
    "orient-lr",
    "orient-rl",
    "select-terminals",
)

ALL_ICON_NAMES: tuple[str, ...] = ICON_NAMES_V1 + ICON_NAMES_V2_NEW

# Default semantic palette token used for ``currentColor`` when the caller leaves
# ``color_token="FG"`` and ``color_override=None`` (DEC-48).
ICON_SEMANTIC_ACCENT: dict[str, str] = {
    "train": "STATUS_OK",
    "evaluate-oos": "STATUS_OK",
    "audit-shield": "STATUS_OK",
    "engine-chaid": "STATUS_OK",
    "prune": "STATUS_CRIT",
    "warning-amber": "STATUS_WARN",
    "type-ordinal": "STATUS_WARN",
    "open-dataset": "ACCENT",
    "new-model": "ACCENT",
    "define-variable": "ACCENT",
    "define-split": "ACCENT",
    "dock-left": "ACCENT",
    "dock-right": "ACCENT",
    "split-view": "ACCENT",
    "type-continuous": "ACCENT",
    "engine-crt": "ACCENT",
    "node-table": "FG",
    "node-chart": "FG",
    "node-both": "FG",
    "orient-td": "FG",
    "orient-lr": "FG",
    "orient-rl": "FG",
    "select-terminals": "FG",
    "gov-banking": "MODE_BANKING_FG",
    "engine-quest": "MODE_BANKING_FG",
    "gov-research": "MODE_RESEARCH_FG",
    "type-nominal": "MODE_RESEARCH_FG",
    "engine-chaid-exhaustive": "MODE_RESEARCH_FG",
    "gov-custom": "MODE_CUSTOM_BORDER",
    "sample-lock": "SAMPLE_LOCK_FG",
    "load-oot": "SAMPLE_LOCK_FG",
}

_HIDPI_SCALES: tuple[float, ...] = (1.0, 2.0)
_ICON_CACHE: dict[tuple[str, str, str, str, int], QIcon] = {}
_BRAND_ICON_CACHE: dict[str, QIcon] = {}
_BRAND_IMAGE_CACHE: dict[tuple[str, str, int, float], QImage] = {}


def _resolve_color(
    name: str,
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
    effective_token = (
        ICON_SEMANTIC_ACCENT.get(name, color_token)
        if color_token == "FG"
        else color_token
    )
    if effective_token not in palette:
        raise ValueError(
            f"Unknown color token {effective_token!r} for theme {theme!r}"
        )
    return palette[effective_token]


def _substitute_svg_tokens(
    svg_text: str,
    theme: str,
    resolved_current_color: str,
    color_override: str | None,
) -> str:
    """Replace ``$TOKEN`` placeholders and ``currentColor`` in an SVG payload."""
    palette = PALETTES[theme]

    def _replace_token(match: re.Match[str]) -> str:
        token = match.group(1)
        if color_override is not None:
            return resolved_current_color
        if token not in palette:
            raise ValueError(
                f"Unknown SVG palette token ${token} for theme {theme!r}"
            )
        return palette[token]

    substituted = _TOKEN_RE.sub(_replace_token, svg_text)
    residual = _TOKEN_RE.findall(substituted)
    if residual:
        raise ValueError(f"Unresolved SVG tokens: {residual}")
    return substituted.replace("currentColor", resolved_current_color)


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
    """Clear the process-wide HiDPI icon and brand asset caches."""
    _ICON_CACHE.clear()
    _BRAND_ICON_CACHE.clear()
    _BRAND_IMAGE_CACHE.clear()


def icon_cache_size() -> int:
    """Return the number of cached (name, theme, color, override, size) icon entries."""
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
        ``currentColor`` when ``color_override`` is not supplied. When left at
        the default ``"FG"``, ``ICON_SEMANTIC_ACCENT`` supplies the semantic
        default token for the icon if registered.
    color_override:
        Optional explicit color string overriding ``color_token`` and ``$TOKEN``
        duotone fills.
    size:
        Logical square icon size in pixels (rendered at 1x and 2x DPR).
    """
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or ".." in name:
        raise ValueError(f"Invalid icon name: {name!r}")
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ValueError(f"Icon size must be a positive integer, got: {size!r}")

    color = _resolve_color(name, theme, color_token, color_override)
    override_key = color if color_override is not None else ""
    cache_key = (name, theme, color, override_key, size)
    cached = _ICON_CACHE.get(cache_key)
    if cached is not None:
        return cached

    svg_path = ICONS_DIR / f"{name}.svg"
    if not svg_path.is_file():
        raise FileNotFoundError(
            f"Unknown icon {name!r}: expected SVG file at {svg_path}"
        )

    svg_text = svg_path.read_text(encoding="utf-8")
    colored_svg = _substitute_svg_tokens(svg_text, theme, color, color_override)
    icon = _render_hidpi_icon(colored_svg.encode("utf-8"), size)
    _ICON_CACHE[cache_key] = icon
    return icon


def _render_brand_mark_svg(theme: str) -> bytes:
    """Load and colorize ``treegov_mark.svg`` against ``PALETTES[theme]``."""
    if theme not in PALETTES:
        raise ValueError(
            f"Unknown theme: {theme!r} (available: {available_themes()})"
        )
    svg_path = BRAND_DIR / "treegov_mark.svg"
    if not svg_path.is_file():
        raise FileNotFoundError(
            f"Missing brand mark SVG: expected file at {svg_path}"
        )
    svg_text = svg_path.read_text(encoding="utf-8")
    trunk_color = PALETTES[theme]["MODE_BANKING_FG"]
    colored_svg = _substitute_svg_tokens(svg_text, theme, trunk_color, None)
    return colored_svg.encode("utf-8")


def load_brand_icon(theme: str = _DEFAULT_THEME) -> QIcon:
    """Load and cache the multi-resolution HiDPI TreeGov window/taskbar icon (DEC-65)."""
    if theme not in PALETTES:
        raise ValueError(
            f"Unknown theme: {theme!r} (available: {available_themes()})"
        )
    cached = _BRAND_ICON_CACHE.get(theme)
    if cached is not None:
        return cached

    svg_bytes = _render_brand_mark_svg(theme)
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    if not renderer.isValid():
        raise ValueError("Invalid brand SVG payload; QSvgRenderer failed to parse data")
    icon = QIcon()
    for logical_size in _BRAND_ICON_SIZES:
        for dpr in _HIDPI_SCALES:
            pixel_dim = max(1, int(round(logical_size * dpr)))
            pixmap = QPixmap(pixel_dim, pixel_dim)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            try:
                renderer.render(
                    painter, QRectF(0.0, 0.0, float(pixel_dim), float(pixel_dim))
                )
            finally:
                painter.end()
            pixmap.setDevicePixelRatio(dpr)
            icon.addPixmap(pixmap)
    _BRAND_ICON_CACHE[theme] = icon
    return icon


def load_brand_pixmap(
    kind: str = "mark",
    size: int = 64,
    theme: str = _DEFAULT_THEME,
    *,
    dpr: float = 2.0,
) -> QPixmap:
    """Load and cache a crisp HiDPI TreeGov brand pixmap (``"mark"``, ``"logo"``, or ``"lockup"``).

    Parameters
    ----------
    kind:
        ``"mark"`` renders the theme-aware geometric vector mark
        (``treegov_mark.svg``) as a ``size x size`` logical square.
        ``"logo"`` / ``"lockup"`` scales the theme-matched transparent official
        lockup PNG (``treegov_logo.png`` for light, ``treegov_logo_dark.png``
        for dark) smoothly to logical width ``size`` preserving aspect ratio.
    size:
        Positive logical pixel size (square dimension for ``"mark"``, target
        width for ``"logo"`` / ``"lockup"``).
    theme:
        Palette theme name (``"light"`` or ``"dark"``).
    dpr:
        Device pixel ratio used for HiDPI backing resolution (default ``2.0``).
    """
    if kind not in ("mark", "logo", "lockup"):
        raise ValueError(
            f"Unknown brand asset kind: {kind!r} (expected 'mark', 'logo', or 'lockup')"
        )
    if theme not in PALETTES:
        raise ValueError(
            f"Unknown theme: {theme!r} (available: {available_themes()})"
        )
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ValueError(f"Brand pixmap size must be a positive integer, got: {size!r}")
    if isinstance(dpr, bool) or not isinstance(dpr, (int, float)) or dpr <= 0:
        raise ValueError(f"Brand pixmap dpr must be positive, got: {dpr!r}")

    scale = float(dpr)
    norm_kind = "lockup" if kind in ("logo", "lockup") else "mark"
    cache_key = (norm_kind, theme, size, scale)
    cached_img = _BRAND_IMAGE_CACHE.get(cache_key)
    if cached_img is None:
        if norm_kind == "mark":
            svg_bytes = _render_brand_mark_svg(theme)
            renderer = QSvgRenderer(QByteArray(svg_bytes))
            if not renderer.isValid():
                raise ValueError(
                    "Invalid brand SVG payload; QSvgRenderer failed to parse data"
                )
            pixel_dim = max(1, int(round(size * scale)))
            image = QImage(
                pixel_dim, pixel_dim, QImage.Format.Format_ARGB32_Premultiplied
            )
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            try:
                renderer.render(
                    painter, QRectF(0.0, 0.0, float(pixel_dim), float(pixel_dim))
                )
            finally:
                painter.end()
        else:
            logo_name = (
                "treegov_logo_dark.png" if theme == "dark" else "treegov_logo.png"
            )
            logo_path = BRAND_DIR / logo_name
            if not logo_path.is_file():
                raise FileNotFoundError(
                    f"Missing brand logo PNG: expected file at {logo_path}"
                )
            raw = QImage(str(logo_path))
            if raw.isNull():
                raise ValueError(f"Failed to load brand logo PNG from {logo_path}")
            pre = raw.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            target_w = max(1, int(round(size * scale)))
            image = pre.scaledToWidth(
                target_w, Qt.TransformationMode.SmoothTransformation
            )
        image.setDevicePixelRatio(scale)
        _BRAND_IMAGE_CACHE[cache_key] = image
        cached_img = image

    pixmap = QPixmap.fromImage(cached_img)
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def load_brand_lockup_pixmap(
    theme: str = "light",
    width: int = 320,
    dpr: float = 2.0,
) -> QPixmap:
    """Load the theme-aware transparent official TreeGov lockup PNG crisply (DEC-81 Pass 3)."""
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError(f"Brand lockup width must be a positive integer, got: {width!r}")
    return load_brand_pixmap("lockup", size=width, theme=theme, dpr=dpr)


__all__ = [
    "ALL_ICON_NAMES",
    "BRAND_DIR",
    "ICONS_DIR",
    "ICON_NAMES_V1",
    "ICON_NAMES_V2_NEW",
    "ICON_SEMANTIC_ACCENT",
    "clear_icon_cache",
    "icon_cache_size",
    "load_brand_icon",
    "load_brand_lockup_pixmap",
    "load_brand_pixmap",
    "load_icon",
]
