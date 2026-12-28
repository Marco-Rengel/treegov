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

import treegov.gui.theme as theme_mod  # noqa: E402
from treegov.gui.icons import (  # noqa: E402
    ALL_ICON_NAMES,
    BRAND_DIR,
    ICONS_DIR,
    clear_icon_cache,
    icon_cache_size,
    load_brand_icon,
    load_brand_pixmap,
    load_icon,
)
from treegov.gui.theme import (  # noqa: E402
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
_STYLES_QSS = _REPO_ROOT / "treegov" / "gui" / "resources" / "styles.qss"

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


def test_dec65_brand_icon_and_pixmap_light_dark():
    """DEC-65: load_brand_icon and load_brand_pixmap render cleanly in Light & Dark."""
    _get_app()
    assert (BRAND_DIR / "treegov_mark.svg").is_file()
    assert (BRAND_DIR / "treegov_logo.png").is_file()

    for theme in ("light", "dark"):
        icon = load_brand_icon(theme=theme)
        assert not icon.isNull(), f"Null brand icon for {theme}"
        assert not icon.pixmap(QSize(32, 32)).isNull()

        mark = load_brand_pixmap("mark", size=64, theme=theme)
        assert not mark.isNull(), f"Null brand mark pixmap for {theme}"
        assert mark.deviceIndependentSize().width() == pytest.approx(64.0)
        assert mark.deviceIndependentSize().height() == pytest.approx(64.0)

        logo = load_brand_pixmap("logo", size=360, theme=theme)
        assert not logo.isNull(), f"Null brand logo pixmap for {theme}"
        assert logo.deviceIndependentSize().width() == pytest.approx(360.0)
        assert logo.deviceIndependentSize().height() > 100.0

    # Light and Dark marks must produce distinct pixel colors.
    img_light = load_brand_pixmap("mark", size=32, theme="light", dpr=1.0).toImage()
    img_dark = load_brand_pixmap("mark", size=32, theme="dark", dpr=1.0).toImage()
    assert any(
        img_light.pixelColor(x, y) != img_dark.pixelColor(x, y)
        for x in range(img_light.width())
        for y in range(img_light.height())
    )

    with pytest.raises(ValueError, match="Unknown brand asset kind"):
        load_brand_pixmap("invalid", size=32, theme="light")
    with pytest.raises(ValueError, match="Unknown theme"):
        load_brand_icon(theme="nonexistent")
    with pytest.raises(ValueError, match="positive integer"):
        load_brand_pixmap("mark", size=0, theme="light")


def test_dec65_shell_univariate_empty_state_and_about_branding(tmp_path: Path):
    """DEC-65: WorkbenchShell, UnivariateDialog, emptyStateMark, and About dialog."""
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QLabel, QStackedWidget

    from treegov.gui import __version__
    from treegov.gui._shell_wiring import AboutTreeGovDialog
    from treegov.gui.session_coordinator import SessionCoordinator
    from treegov.gui.univariate_dialog import UnivariateDialog
    from treegov.gui.workbench_shell import WorkbenchShell

    _get_app()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    shell = WorkbenchShell(SessionCoordinator(), settings=settings, theme="light")
    try:
        assert not shell.windowIcon().isNull()

        # Empty-state cards host #emptyStateMark above TreeGov and update on retheme.
        for idx in range(5):
            stack = shell.workspace.analysis_subtabs.widget(idx)
            assert isinstance(stack, QStackedWidget)
            mark_lbl = stack.widget(0).findChild(QLabel, "emptyStateMark")
            assert mark_lbl is not None
            assert mark_lbl.pixmap() is not None and not mark_lbl.pixmap().isNull()

        shell.retheme("dark")
        assert not shell.windowIcon().isNull()

        # UnivariateDialog has non-null brand windowIcon across light/dark.
        uni = UnivariateDialog(theme="light", parent=shell)
        try:
            assert not uni.windowIcon().isNull()
            uni.set_theme("dark")
            assert not uni.windowIcon().isNull()
        finally:
            uni.close()
            uni.deleteLater()

        # AboutTreeGovDialog shows logo, version, Apache 2.0, and MRM references.
        about = AboutTreeGovDialog(theme="dark", parent=shell)
        try:
            assert not about.windowIcon().isNull()
            logo_lbl = about.findChild(QLabel, "aboutLogoLabel")
            assert logo_lbl is not None and not logo_lbl.pixmap().isNull()
            all_text = " ".join(
                lbl.text() for lbl in about.findChildren(QLabel) if lbl.text()
            )
            assert __version__ in all_text
            assert "Apache 2.0" in all_text
            for ref in ("SR 11-7", "BCBS CRE 32.4", "EBA/GL/2017/16", "IFRS 9"):
                assert ref in all_text
        finally:
            about.close()
            about.deleteLater()
    finally:
        shell.close()
        shell.deleteLater()



def test_dec81_circular_radio_borderless_table_spinbox_and_toolbar_spacer_qss():
    """DEC-81 Pass 1: Circular radio dot SVG, borderless table spinbox, toolbar spacer,
    slim South tab border, and localized QMessageBox button QSS rules.
    """
    _get_app()
    dot_path = BRAND_DIR / "radio_dot_white.svg"
    assert dot_path.is_file(), "radio_dot_white.svg must live in resources/brand/"
    raw_dot = dot_path.read_bytes()
    assert not raw_dot.startswith(b"\xef\xbb\xbf") and b"\r\n" not in raw_dot
    assert "<circle" in raw_dot.decode("utf-8")

    for theme in ("light", "dark"):
        qss = render_stylesheet(theme, use_cache=False)
        assert "radio_dot_white.svg" in qss
        assert "check_white.svg" in qss
        assert "QRadioButton::indicator" in qss
        assert "border-radius: 7px;" in qss
        assert "QTableWidget QDoubleSpinBox" in qss
        assert "border: 1px solid transparent;" in qss
        assert "QWidget#toolbarSpacer" in qss
        assert "QGraphicsView#treeCanvas" in qss
        assert "QTabWidget#analysisSubTabs QTabBar::tab:selected" in qss
        assert "QMessageBox QPushButton" in qss
