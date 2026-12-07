"""Tests for the TreeGov v2 visual system (35 WCAG AA tokens, QSS, 40 SVGs)."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import frontend_v3.theme as theme_mod  # noqa: E402
from frontend_v3.icons import (  # noqa: E402
    ALL_ICON_NAMES,
    ICONS_DIR,
    clear_icon_cache,
    icon_cache_size,
    load_icon,
)
from frontend_v3.theme import (  # noqa: E402
    DEPRECATED_TOKENS,
    PALETTES,
    SEMANTIC_TOKENS_V2,
    apply_palette,
    available_themes,
    clear_stylesheet_cache,
    contrast_ratio,
    render_stylesheet,
)

_TOKEN_RE = re.compile(r"\$[A-Z_]+")
_REPO_ROOT = Path(__file__).resolve().parents[1]
_STYLES_QSS = _REPO_ROOT / "frontend_v3" / "resources" / "styles.qss"

_V1_TOKENS = frozenset(
    {
        "BG",
        "SURFACE",
        "SURFACE_ELEVATED",
        "NODE_BG",
        "FG",
        "BORDER",
        "ACCENT",
        "ACCENT_FG",
        "DISABLED",
        "STATUS_OK",
        "STATUS_WARN",
        "STATUS_CRIT",
        "STATUS_UNKNOWN",
    }
)

_AA_CONTRAST_PAIRS: tuple[tuple[str, str], ...] = (
    ("FG", "BG"),
    ("FG", "SURFACE"),
    ("FG", "SURFACE_ELEVATED"),
    ("FG", "SURFACE_SUBTLE"),
    ("FG", "SURFACE_HOVER"),
    ("FG_SECONDARY", "BG"),
    ("FG_SECONDARY", "SURFACE"),
    ("FG_SECONDARY", "SURFACE_ELEVATED"),
    ("ACCENT", "BG"),
    ("ACCENT_FG", "ACCENT"),
    ("ACCENT_FG", "ACCENT_HOVER"),
    ("FG", "ACCENT_SUBTLE"),
    ("STATUS_OK", "BG"),
    ("STATUS_OK", "STATUS_OK_BG"),
    ("STATUS_WARN_FG", "BG"),
    ("STATUS_WARN_FG", "STATUS_WARN_BG"),
    ("STATUS_CRIT", "BG"),
    ("STATUS_CRIT", "STATUS_CRIT_BG"),
    ("STATUS_UNKNOWN", "BG"),
    ("MODE_BANKING_FG", "MODE_BANKING_BG"),
    ("MODE_RESEARCH_FG", "MODE_RESEARCH_BG"),
    ("MODE_CUSTOM_FG", "MODE_CUSTOM_BG"),
    ("SAMPLE_LOCK_FG", "SAMPLE_LOCK_BG"),
)


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_palettes_have_35_semantic_tokens_and_preserve_v1():
    """Both light and dark palettes define all 35 v2 semantic tokens + v1."""
    assert len(SEMANTIC_TOKENS_V2) == 35
    for theme in ("light", "dark"):
        keys = set(PALETTES[theme].keys())
        assert SEMANTIC_TOKENS_V2 <= keys
        assert _V1_TOKENS <= keys
        assert keys == (SEMANTIC_TOKENS_V2 | DEPRECATED_TOKENS)


@pytest.mark.parametrize("theme", ("light", "dark"))
def test_wcag_aa_contrast_all_semantic_pairs(theme: str):
    """Every semantic foreground/background pair meets W3C WCAG 2.1 AA >= 4.5:1."""
    palette = PALETTES[theme]
    failures: list[str] = []
    for fg_token, bg_token in _AA_CONTRAST_PAIRS:
        ratio = contrast_ratio(palette[fg_token], palette[bg_token])
        if ratio < 4.5:
            failures.append(
                f"{theme}:{fg_token}({palette[fg_token]}) on "
                f"{bg_token}({palette[bg_token]}) = {ratio:.2f}:1"
            )
    assert not failures, f"WCAG 2.1 AA contrast failures: {failures}"


def test_styles_qss_lf_only_no_bom_and_no_residual_tokens():
    """styles.qss is UTF-8 without BOM, LF-only, and resolves cleanly."""
    raw = _STYLES_QSS.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "styles.qss must not have UTF-8 BOM"
    assert b"\r\n" not in raw, "styles.qss must use LF line endings (MEN-02)"
    assert b"\r" not in raw, "styles.qss must not contain bare CR bytes"

    clear_stylesheet_cache()
    for theme in available_themes():
        qss_first = render_stylesheet(theme)
        qss_cached = render_stylesheet(theme)
        assert qss_first == qss_cached
        assert qss_first.strip()
        assert not _TOKEN_RE.findall(qss_first), f"Residual tokens in {theme}"
        for expected_selector in (
            "#customGovernanceBanner",
            "#sampleLockBanner",
            'QLabel[governanceMode="BANKING"]',
            'QLabel[governanceMode="RESEARCH"]',
            'QLabel[governanceMode="CUSTOM"]',
            "QDockWidget",
            "QToolBar#mainToolbar",
            "QFrame#summaryCard",
            '[severity="ok"]',
            '[severity="warn"]',
            '[severity="crit"]',
        ):
            assert expected_selector in qss_first


def test_render_stylesheet_fail_fast(tmp_path: Path, monkeypatch):
    """render_stylesheet raises ValueError on unknown theme or unresolved token."""
    with pytest.raises(ValueError, match="Unknown theme"):
        render_stylesheet("nonexistent_theme")

    bad_template = tmp_path / "bad.qss"
    bad_template.write_text("QWidget { color: $MISSING_TOKEN; }\n", encoding="utf-8")
    monkeypatch.setattr(theme_mod, "_TEMPLATE_PATH", bad_template)
    clear_stylesheet_cache()
    with pytest.raises(ValueError, match="missing tokens"):
        render_stylesheet("light")


def test_apply_palette_syncs_extended_roles():
    """apply_palette populates native chrome palette roles in both themes."""
    from PySide6.QtGui import QColor, QPalette

    app = _get_app()
    for theme in ("light", "dark"):
        apply_palette(theme, app)
        pal = app.palette()
        assert pal.color(QPalette.ColorRole.Window) == QColor(PALETTES[theme]["BG"])
        assert pal.color(QPalette.ColorRole.Link) == QColor(PALETTES[theme]["ACCENT"])
        assert pal.color(QPalette.ColorRole.PlaceholderText) == QColor(
            PALETTES[theme]["FG_SECONDARY"]
        )
    apply_palette("light", app)


def test_all_47_svg_icons_load_hidpi_and_cache():
    """All 47 duotone SVGs load in light and dark themes with HiDPI caching."""
    _get_app()
    clear_icon_cache()

    svg_files = sorted(ICONS_DIR.glob("*.svg"))
    assert len(svg_files) == 47
    assert len(ALL_ICON_NAMES) == 47
    assert {p.stem for p in svg_files} == set(ALL_ICON_NAMES)

    hex_re = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
    for svg_path in svg_files:
        text = svg_path.read_text(encoding="utf-8")
        assert not hex_re.search(text), f"Hardcoded hex in {svg_path.name}"
        for tok in _TOKEN_RE.findall(text):
            assert tok[1:] in PALETTES["light"], f"Unknown token {tok} in {svg_path.name}"

    for theme in ("light", "dark"):
        for name in ALL_ICON_NAMES:
            icon = load_icon(name, theme=theme)
            assert not icon.isNull(), f"Null icon for {name} ({theme})"
            sizes = icon.availableSizes()
            assert QSize(16, 16) in sizes or len(sizes) >= 1
            pixmap_2x = icon.pixmap(QSize(16, 16), 2.0)
            assert not pixmap_2x.isNull()
            assert pixmap_2x.devicePixelRatio() == 2.0

    # 47 icons * 2 themes = 94 cached entries
    assert icon_cache_size() == 94

    # Cache hit returns identical QIcon instance
    first = load_icon("gov-custom", theme="light")
    second = load_icon("gov-custom", theme="light")
    assert first is second

    # Custom color_override and size create separate cache entries
    amber = load_icon(
        "gov-custom",
        theme="light",
        color_override=PALETTES["light"]["MODE_CUSTOM_FG"],
        size=24,
    )
    assert not amber.isNull()
    assert amber is not first
    assert icon_cache_size() == 95


def test_load_icon_fail_fast_errors():
    """load_icon fails fast on missing icon, bad theme, bad token, or bad size."""
    _get_app()
    with pytest.raises(FileNotFoundError):
        load_icon("does-not-exist", theme="light")
    with pytest.raises(ValueError, match="Unknown theme"):
        load_icon("gov-custom", theme="invalid_theme")
    with pytest.raises(ValueError, match="Unknown color token"):
        load_icon("gov-custom", theme="light", color_token="NO_SUCH_TOKEN")
    with pytest.raises(ValueError, match="Invalid icon name"):
        load_icon("../escape", theme="light")
    with pytest.raises(ValueError, match="positive integer"):
        load_icon("gov-custom", theme="light", size=0)
