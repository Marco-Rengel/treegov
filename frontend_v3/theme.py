"""Theme manager for the TreeGov GUI (Colab Light v2 / Colab Dark v2).

Single QSS template (resources/styles.qss) with $TOKENS substituted via
string.Template: '$' never collides with Qt Style Sheet syntax (unlike
str.format's braces, which are QSS rule delimiters).

Fail-fast policy: an unknown theme, a missing token, or an unresolved
residual $TOKEN raises ValueError. A silent visual fallback would defeat
auditability.
"""

from __future__ import annotations

import re
from pathlib import Path
from string import Template

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

_TEMPLATE_PATH = Path(__file__).resolve().parent / "resources" / "styles.qss"
_TOKEN_RE = re.compile(r"\$[A-Z_]+")
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

# Active v2 semantic tokens (35 tokens per docs/8.0.b section 2.1).
SEMANTIC_TOKENS_V2: frozenset[str] = frozenset(
    {
        # Surfaces (5)
        "BG",
        "SURFACE",
        "SURFACE_ELEVATED",
        "SURFACE_SUBTLE",
        "SURFACE_HOVER",
        # Borders (2)
        "BORDER",
        "BORDER_STRONG",
        # Text (3)
        "FG",
        "FG_SECONDARY",
        "DISABLED",
        # Accent and focus (5)
        "ACCENT",
        "ACCENT_HOVER",
        "ACCENT_FG",
        "ACCENT_SUBTLE",
        "FOCUS_RING",
        # MRM status semantics (8)
        "STATUS_OK",
        "STATUS_OK_BG",
        "STATUS_WARN",
        "STATUS_WARN_FG",
        "STATUS_WARN_BG",
        "STATUS_CRIT",
        "STATUS_CRIT_BG",
        "STATUS_UNKNOWN",
        # Tri-state governance: BANKING (3)
        "MODE_BANKING_BG",
        "MODE_BANKING_FG",
        "MODE_BANKING_BORDER",
        # Tri-state governance: RESEARCH (3)
        "MODE_RESEARCH_BG",
        "MODE_RESEARCH_FG",
        "MODE_RESEARCH_BORDER",
        # Tri-state governance: CUSTOM (3)
        "MODE_CUSTOM_BG",
        "MODE_CUSTOM_FG",
        "MODE_CUSTOM_BORDER",
        # Sample read-only lock (3)
        "SAMPLE_LOCK_BG",
        "SAMPLE_LOCK_FG",
        "SAMPLE_LOCK_BORDER",
    }
)

# Deprecated v1 tokens retained temporarily during v1->v2 migration.
DEPRECATED_TOKENS: frozenset[str] = frozenset({"NODE_BG"})

# All 13 v1 tokens are preserved intact alongside the 22 new v2 tokens
# (35 active semantic tokens + 1 deprecated compatibility token NODE_BG).
# Minor WCAG 2.1 AA tone adjustments over docs/8.0.b section 2.1:
#   - light.STATUS_OK_BG: #E6F4EA -> #EAF6ED (STATUS_OK contrast 4.42 -> 4.52:1)
#   - light.STATUS_CRIT_BG: #FCE8E6 -> #FFF7F6 (STATUS_CRIT contrast 4.05 -> 4.52:1)
#   - dark.STATUS_CRIT_BG: #3D1D1D -> #2D1414 (STATUS_CRIT contrast 4.10 -> 4.67:1)
PALETTES: dict[str, dict[str, str]] = {
    "light": {
        # Surfaces
        "BG": "#FFFFFF",
        "SURFACE": "#F8F9FA",
        "SURFACE_ELEVATED": "#FFFFFF",
        "SURFACE_SUBTLE": "#F1F3F4",
        "SURFACE_HOVER": "#EEF2F6",
        # Deprecated v1 compatibility token (canvas nodes use fixed white sheet)
        "NODE_BG": "#FFFFFF",
        # Borders
        "BORDER": "#DADCE0",
        "BORDER_STRONG": "#BDC1C6",
        # Text
        "FG": "#202124",
        "FG_SECONDARY": "#5F6368",
        "DISABLED": "#80868B",
        # Accent and focus
        "ACCENT": "#1A73E8",
        "ACCENT_HOVER": "#1557B0",
        "ACCENT_FG": "#FFFFFF",
        "ACCENT_SUBTLE": "#E8F0FE",
        "FOCUS_RING": "#1A73E8",
        # MRM status semantics
        "STATUS_OK": "#188038",
        "STATUS_OK_BG": "#EAF6ED",
        "STATUS_WARN": "#F29900",
        "STATUS_WARN_FG": "#9A5200",
        "STATUS_WARN_BG": "#FEF7E0",
        "STATUS_CRIT": "#D93025",
        "STATUS_CRIT_BG": "#FFF7F6",
        "STATUS_UNKNOWN": "#5F6368",
        # Tri-state governance: BANKING
        "MODE_BANKING_BG": "#E8F0FE",
        "MODE_BANKING_FG": "#174EA6",
        "MODE_BANKING_BORDER": "#8AB4F8",
        # Tri-state governance: RESEARCH
        "MODE_RESEARCH_BG": "#E4F7FB",
        "MODE_RESEARCH_FG": "#006978",
        "MODE_RESEARCH_BORDER": "#78D9EC",
        # Tri-state governance: CUSTOM (Non-regulatory)
        "MODE_CUSTOM_BG": "#FEF3C7",
        "MODE_CUSTOM_FG": "#92400E",
        "MODE_CUSTOM_BORDER": "#F59E0B",
        # Sample read-only lock (Testing / OOT)
        "SAMPLE_LOCK_BG": "#F3E8FD",
        "SAMPLE_LOCK_FG": "#6A1B9A",
        "SAMPLE_LOCK_BORDER": "#CE93D8",
    },
    "dark": {
        # Surfaces
        "BG": "#1E1E1E",
        "SURFACE": "#252526",
        "SURFACE_ELEVATED": "#2D2D2D",
        "SURFACE_SUBTLE": "#222326",
        "SURFACE_HOVER": "#36383D",
        # Deprecated v1 compatibility token (canvas nodes use fixed white sheet)
        "NODE_BG": "#000000",
        # Borders
        "BORDER": "#3C3C3C",
        "BORDER_STRONG": "#52555A",
        # Text
        "FG": "#E0E0E0",
        "FG_SECONDARY": "#A8ABB2",
        "DISABLED": "#6E6E6E",
        # Accent and focus
        "ACCENT": "#4C9AFF",
        "ACCENT_HOVER": "#6BB0FF",
        "ACCENT_FG": "#1E1E1E",
        "ACCENT_SUBTLE": "#1F334D",
        "FOCUS_RING": "#6BB0FF",
        # MRM status semantics
        "STATUS_OK": "#4CAF50",
        "STATUS_OK_BG": "#1B3320",
        "STATUS_WARN": "#FF9800",
        "STATUS_WARN_FG": "#FFD54F",
        "STATUS_WARN_BG": "#3B2E12",
        "STATUS_CRIT": "#F44336",
        "STATUS_CRIT_BG": "#2D1414",
        "STATUS_UNKNOWN": "#9E9E9E",
        # Tri-state governance: BANKING
        "MODE_BANKING_BG": "#1B314C",
        "MODE_BANKING_FG": "#8AB4F8",
        "MODE_BANKING_BORDER": "#3B6EA5",
        # Tri-state governance: RESEARCH
        "MODE_RESEARCH_BG": "#16333B",
        "MODE_RESEARCH_FG": "#70D6E8",
        "MODE_RESEARCH_BORDER": "#2E6F7E",
        # Tri-state governance: CUSTOM (Non-regulatory)
        "MODE_CUSTOM_BG": "#3D2B0D",
        "MODE_CUSTOM_FG": "#FCD34D",
        "MODE_CUSTOM_BORDER": "#D97706",
        # Sample read-only lock (Testing / OOT)
        "SAMPLE_LOCK_BG": "#2F2040",
        "SAMPLE_LOCK_FG": "#D7AEFB",
        "SAMPLE_LOCK_BORDER": "#7B4B9E",
    },
}

_QSS_CACHE: dict[tuple[str, str, int, int, tuple[tuple[str, str], ...]], str] = {}


def relative_luminance(hex_color: str) -> float:
    """Compute W3C WCAG 2.1 relative luminance for a 6-digit hex color."""
    if not isinstance(hex_color, str) or not _HEX_COLOR_RE.match(hex_color):
        raise ValueError(f"Expected 6-digit #RRGGBB hex color, got: {hex_color!r}")
    raw = hex_color[1:]
    channels = (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
    linear: list[float] = []
    for channel in channels:
        srgb = channel / 255.0
        if srgb <= 0.03928:
            linear.append(srgb / 12.92)
        else:
            linear.append(((srgb + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Compute W3C WCAG 2.1 contrast ratio between foreground and background."""
    l_fg = relative_luminance(fg_hex)
    l_bg = relative_luminance(bg_hex)
    lighter = max(l_fg, l_bg)
    darker = min(l_fg, l_bg)
    return (lighter + 0.05) / (darker + 0.05)


def available_themes() -> tuple[str, ...]:
    """Return the supported theme names."""
    return tuple(PALETTES)


def clear_stylesheet_cache() -> None:
    """Clear the rendered QSS stylesheet cache."""
    _QSS_CACHE.clear()


def render_stylesheet(name: str, *, use_cache: bool = True) -> str:
    """Render the QSS template for palette `name`; fail-fast on mismatch."""
    try:
        palette = PALETTES[name]
    except KeyError:
        raise ValueError(
            f"Unknown theme: {name!r} (available: {available_themes()})"
        ) from None

    stat = _TEMPLATE_PATH.stat()
    cache_key = (
        name,
        str(_TEMPLATE_PATH),
        stat.st_mtime_ns,
        stat.st_size,
        tuple(sorted(palette.items())),
    )
    if use_cache and cache_key in _QSS_CACHE:
        return _QSS_CACHE[cache_key]

    template = Template(_TEMPLATE_PATH.read_text(encoding="utf-8"))
    missing = set(template.get_identifiers()) - palette.keys()
    if missing:
        raise ValueError(f"Palette {name!r} missing tokens: {sorted(missing)}")
    qss = template.substitute(palette)
    residual = _TOKEN_RE.findall(qss)
    if residual:
        raise ValueError(f"Unresolved tokens in stylesheet: {residual}")

    if use_cache:
        _QSS_CACHE[cache_key] = qss
    return qss


def apply_theme(name: str, app: QApplication | None = None) -> None:
    """Apply theme `name` to `app` (or the running QApplication if None)."""
    target = app if app is not None else QApplication.instance()
    if target is None:
        raise RuntimeError("apply_theme requires a QApplication instance")
    target.setStyleSheet(render_stylesheet(name))


# Role mapping for apply_palette: QSS cannot restyle native-rendered chrome
# (wizard title bar, native button frames, disabled text); QPalette covers
# those surfaces. Roles not listed keep Qt defaults.
_PALETTE_ROLES: tuple[tuple[QPalette.ColorRole, str], ...] = (
    (QPalette.ColorRole.Window, "BG"),
    (QPalette.ColorRole.WindowText, "FG"),
    (QPalette.ColorRole.Base, "SURFACE_ELEVATED"),
    (QPalette.ColorRole.AlternateBase, "SURFACE"),
    (QPalette.ColorRole.ToolTipBase, "SURFACE_ELEVATED"),
    (QPalette.ColorRole.ToolTipText, "FG"),
    (QPalette.ColorRole.PlaceholderText, "FG_SECONDARY"),
    (QPalette.ColorRole.Text, "FG"),
    (QPalette.ColorRole.Button, "SURFACE"),
    (QPalette.ColorRole.ButtonText, "FG"),
    (QPalette.ColorRole.Link, "ACCENT"),
    (QPalette.ColorRole.Highlight, "ACCENT"),
    (QPalette.ColorRole.HighlightedText, "ACCENT_FG"),
)

_DISABLED_ROLES: tuple[QPalette.ColorRole, ...] = (
    QPalette.ColorRole.Text,
    QPalette.ColorRole.ButtonText,
    QPalette.ColorRole.WindowText,
)


def apply_palette(name: str, app: QApplication | None = None) -> None:
    """Force the TreeGov QPalette for theme `name` (v1/v2 native chrome sync).

    Without an explicit palette, native-rendered surfaces (QWizard chrome,
    dialogs) inherit the OS light/dark mode instead of the active app theme.
    Same fail-fast policy as apply_theme: unknown theme raises ValueError.
    """
    try:
        palette = PALETTES[name]
    except KeyError:
        raise ValueError(
            f"Unknown theme: {name!r} (available: {available_themes()})"
        ) from None
    target = app if app is not None else QApplication.instance()
    if target is None:
        raise RuntimeError("apply_palette requires a QApplication instance")
    qp = QPalette()
    for role, token in _PALETTE_ROLES:
        qp.setColor(role, QColor(palette[token]))
    disabled = QColor(palette["DISABLED"])
    for role in _DISABLED_ROLES:
        qp.setColor(QPalette.ColorGroup.Disabled, role, disabled)
    target.setPalette(qp)


__all__ = [
    "DEPRECATED_TOKENS",
    "PALETTES",
    "SEMANTIC_TOKENS_V2",
    "apply_palette",
    "apply_theme",
    "available_themes",
    "clear_stylesheet_cache",
    "contrast_ratio",
    "relative_luminance",
    "render_stylesheet",
]
