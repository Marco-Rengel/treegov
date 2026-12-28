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
_BRAND_DIR = Path(__file__).resolve().parent / "resources" / "brand"
_CHECK_ICON_PATH = _BRAND_DIR / "check_white.svg"
_RADIO_DOT_ICON_PATH = _BRAND_DIR / "radio_dot_white.svg"
_SPIN_UP_ICON_PATHS: dict[str, Path] = {
    "light": _BRAND_DIR / "spin_up_light.svg",
    "dark": _BRAND_DIR / "spin_up_dark.svg",
}
_SPIN_DOWN_ICON_PATHS: dict[str, Path] = {
    "light": _BRAND_DIR / "spin_down_light.svg",
    "dark": _BRAND_DIR / "spin_down_dark.svg",
}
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

# Institutional Visual System v2.1 (DEC-78):
# Restrained Forest Emerald / Institutional Navy / Scientific Teal / Warm Amber
# color harmony across Light and Dark cool-slate surfaces.
# Preserves all 35 active semantic tokens + 1 deprecated compatibility token (NODE_BG)
# with every foreground/background pair verified >= 4.5:1 WCAG 2.1 AA.
PALETTES: dict[str, dict[str, str]] = {
    "light": {
        # Surfaces (refined cool-slate tonal hierarchy)
        "BG": "#F7F9FC",
        "SURFACE": "#EFF3F8",
        "SURFACE_ELEVATED": "#FFFFFF",
        "SURFACE_SUBTLE": "#E9EFF6",
        "SURFACE_HOVER": "#E1E9F2",
        # Deprecated v1 compatibility token (canvas nodes use fixed white sheet)
        "NODE_BG": "#FFFFFF",
        # Borders
        "BORDER": "#D0D9E3",
        "BORDER_STRONG": "#B4C1D0",
        # Text
        "FG": "#182230",
        "FG_SECONDARY": "#4B5A6B",
        "DISABLED": "#7B8794",
        # Accent and focus (Institutional Navy primary CTA)
        "ACCENT": "#1D4E89",
        "ACCENT_HOVER": "#163C6B",
        "ACCENT_FG": "#FFFFFF",
        "ACCENT_SUBTLE": "#E6EFFA",
        "FOCUS_RING": "#1D4E89",
        # MRM status semantics (Forest Emerald ok / Warm Amber warn / Crisp Crimson crit)
        "STATUS_OK": "#1B6B4A",
        "STATUS_OK_BG": "#E7F5EE",
        "STATUS_WARN": "#D97706",
        "STATUS_WARN_FG": "#8A4500",
        "STATUS_WARN_BG": "#FEF4E0",
        "STATUS_CRIT": "#C62828",
        "STATUS_CRIT_BG": "#FFF5F5",
        "STATUS_UNKNOWN": "#52606D",
        # Tri-state governance: BANKING (Institutional Navy authority)
        "MODE_BANKING_BG": "#E6EFFA",
        "MODE_BANKING_FG": "#153E75",
        "MODE_BANKING_BORDER": "#7DA6D9",
        # Tri-state governance: RESEARCH (Scientific Teal)
        "MODE_RESEARCH_BG": "#E4F5F7",
        "MODE_RESEARCH_FG": "#0D636F",
        "MODE_RESEARCH_BORDER": "#6BC2CE",
        # Tri-state governance: CUSTOM (Warm Amber non-regulatory)
        "MODE_CUSTOM_BG": "#FEF3C7",
        "MODE_CUSTOM_FG": "#8A4500",
        "MODE_CUSTOM_BORDER": "#D97706",
        # Sample read-only lock (Testing / OOT)
        "SAMPLE_LOCK_BG": "#F2E9FB",
        "SAMPLE_LOCK_FG": "#5E239D",
        "SAMPLE_LOCK_BORDER": "#C49BE8",
    },
    "dark": {
        # Surfaces (deep executive slate)
        "BG": "#161B22",
        "SURFACE": "#1D232C",
        "SURFACE_ELEVATED": "#252C37",
        "SURFACE_SUBTLE": "#1A2029",
        "SURFACE_HOVER": "#2F3846",
        # Deprecated v1 compatibility token (canvas nodes use fixed white sheet)
        "NODE_BG": "#000000",
        # Borders
        "BORDER": "#333D4B",
        "BORDER_STRONG": "#495566",
        # Text
        "FG": "#E4EAF1",
        "FG_SECONDARY": "#9AA6B5",
        "DISABLED": "#667282",
        # Accent and focus (luminous Institutional Navy-Blue CTA)
        "ACCENT": "#5B9BF0",
        "ACCENT_HOVER": "#7CB2F5",
        "ACCENT_FG": "#0F1722",
        "ACCENT_SUBTLE": "#1D314A",
        "FOCUS_RING": "#7CB2F5",
        # MRM status semantics (Forest Emerald / Warm Amber / Crimson)
        "STATUS_OK": "#45C486",
        "STATUS_OK_BG": "#163024",
        "STATUS_WARN": "#F59E0B",
        "STATUS_WARN_FG": "#FCD34D",
        "STATUS_WARN_BG": "#3B290F",
        "STATUS_CRIT": "#F87171",
        "STATUS_CRIT_BG": "#33181A",
        "STATUS_UNKNOWN": "#9AA6B5",
        # Tri-state governance: BANKING (Institutional Navy)
        "MODE_BANKING_BG": "#192F4D",
        "MODE_BANKING_FG": "#8BBBF8",
        "MODE_BANKING_BORDER": "#3B6FA8",
        # Tri-state governance: RESEARCH (Scientific Teal)
        "MODE_RESEARCH_BG": "#133138",
        "MODE_RESEARCH_FG": "#6AD4E0",
        "MODE_RESEARCH_BORDER": "#2A6B78",
        # Tri-state governance: CUSTOM (Warm Amber non-regulatory)
        "MODE_CUSTOM_BG": "#3B290F",
        "MODE_CUSTOM_FG": "#FCD34D",
        "MODE_CUSTOM_BORDER": "#D97706",
        # Sample read-only lock (Testing / OOT)
        "SAMPLE_LOCK_BG": "#2D1E40",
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
    subst = {
        **palette,
        "CHECK_ICON": _CHECK_ICON_PATH.as_posix(),
        "RADIO_DOT_ICON": _RADIO_DOT_ICON_PATH.as_posix(),
        "SPIN_UP_ICON": _SPIN_UP_ICON_PATHS.get(
            name, _SPIN_UP_ICON_PATHS["light"]
        ).as_posix(),
        "SPIN_DOWN_ICON": _SPIN_DOWN_ICON_PATHS.get(
            name, _SPIN_DOWN_ICON_PATHS["light"]
        ).as_posix(),
    }
    cache_key = (
        name,
        str(_TEMPLATE_PATH),
        stat.st_mtime_ns,
        stat.st_size,
        tuple(sorted(subst.items())),
    )
    if use_cache and cache_key in _QSS_CACHE:
        return _QSS_CACHE[cache_key]

    template = Template(_TEMPLATE_PATH.read_text(encoding="utf-8"))
    missing = set(template.get_identifiers()) - subst.keys()
    if missing:
        raise ValueError(f"Palette {name!r} missing tokens: {sorted(missing)}")
    qss = template.substitute(subst)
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
