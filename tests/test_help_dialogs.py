"""Regression tests for DEC-87/DEC-88/DEC-89/DEC-90 embedded offline User Manual viewer and portable HTML5 export."""

from __future__ import annotations

import ast
import os
import re
import sys
from pathlib import Path
from unittest import mock
from urllib.parse import unquote, urlparse

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMenu, QPushButton

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from treegov.gui._shell_mrm_wiring import close_all_auxiliary_windows
from treegov.gui._shell_wiring import open_user_manual_dialog
from treegov.gui.i18n import get_language, language_bus, set_language
from treegov.gui.session_coordinator import SessionCoordinator
from treegov.gui.theme import PALETTES
from treegov.gui.user_manual_dialog import (
    UserManualDialog,
    export_offline_browser_html,
    render_manual_html,
)
from treegov.gui.workbench_shell import WorkbenchShell

_HEX_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
_EVENT_ATTR_RE = re.compile(r"\bon[a-z]+\s*=", re.IGNORECASE)
_FIGURE_IMG_SRC_RE = re.compile(
    r'<img\s+[^>]*class="manual-figure-img"[^>]*src="([^"]+)"', re.IGNORECASE
)
_BRAND_LOGO_SRC_RE = re.compile(
    r'<img\s+[^>]*class="manual-brand-logo"[^>]*src="([^"]+)"', re.IGNORECASE
)
_INLINE_ICON_SRC_RE = re.compile(
    r'<img\s+[^>]*class="tg-icon"[^>]*src="([^"]+)"', re.IGNORECASE
)
_RAW_LATEX_RE = re.compile(
    r"\\(?:text|mathrm|operatorname|binom|frac|sqrt|tilde|bar|hat|cdot|times|chi|"
    r"alpha|beta|gamma|lambda|Delta|Phi|pi|varepsilon|ge|le|neq|pm|in|ln|log|"
    r"left|right|bigl|bigr|qquad|quad)\b"
)
_BLOCKED_ROOTS = {
    "numpy",
    "pandas",
    "scipy",
    "sklearn",
    "statsmodels",
    "xgboost",
    "lightgbm",
}
_GERMAN_CSV = (
    _REPO_ROOT / "tests" / "fixtures" / "uci" / "german_credit" / "german_credit.csv"
)


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def _make_settings(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "manual_test.ini"), QSettings.Format.IniFormat)


def _uri_to_path(uri: str) -> Path:
    parsed = urlparse(uri)
    raw_path = unquote(parsed.path)
    if sys.platform == "win32" and raw_path.startswith("/") and len(raw_path) > 2 and raw_path[2] == ":":
        raw_path = raw_path[1:]
    return Path(raw_path)


def _strip_code_and_style(html_doc: str) -> str:
    cleaned = re.sub(r"<style[^>]*>.*?</style>", "", html_doc, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<script[^>]*>.*?</script>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<pre[^>]*>.*?</pre>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<code[^>]*>.*?</code>", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    return cleaned


def _extract_scripts(html_doc: str) -> list[str]:
    return re.findall(r"<script[^>]*>(.*?)</script>", html_doc, flags=re.IGNORECASE | re.DOTALL)


def test_help_menu_user_manual_action_empty_and_trained(tmp_path: Path) -> None:
    """Help > User Manual is enabled in EMPTY and TRAINED states and opens cleanly in EN & ES."""
    app = _get_app()
    prev_lang = get_language()
    try:
        for lang in ("en", "es"):
            set_language(lang)
            coord = SessionCoordinator()
            shell = WorkbenchShell(coord, settings=_make_settings(tmp_path), theme="light")
            try:
                help_menu = shell.findChild(QMenu, "menu_help")
                assert help_menu is not None
                non_sep = [a.objectName() for a in help_menu.actions() if not a.isSeparator()]
                assert non_sep[0] == "act_user_manual"

                act = shell.action_registry["act_user_manual"]
                assert act.isEnabled() is True
                assert act.shortcut().toString() == "Shift+F1"

                # Open in EMPTY state.
                dlg = open_user_manual_dialog(shell)
                assert isinstance(dlg, UserManualDialog)
                assert dlg.isModal() is False
                assert dlg.isVisible() is True
                assert dlg.toc_tree.topLevelItemCount() == 15
                # Window has native system menu, minimize, maximize, and close buttons enabled.
                flags = dlg.windowFlags()
                assert bool(flags & Qt.WindowType.WindowSystemMenuHint)
                assert bool(flags & Qt.WindowType.WindowMinimizeButtonHint)
                assert bool(flags & Qt.WindowType.WindowMaximizeButtonHint)
                assert bool(flags & Qt.WindowType.WindowCloseButtonHint)
                # Redundant toolbar Close button was removed in DEC-90.
                assert dlg.findChild(QPushButton, "btnManualClose") is None
                # All 15 H2 chapters start collapsed so the TOC stays airy.
                for idx in range(dlg.toc_tree.topLevelItemCount()):
                    top = dlg.toc_tree.topLevelItem(idx)
                    assert top is not None and not top.isExpanded()
                # Re-invoking reuses the active singleton dialog.
                assert open_user_manual_dialog(shell) is dlg

                # Train a small tree and confirm action remains enabled in TRAINED state.
                tid = coord.open_dataset(str(_GERMAN_CSV), tree_name="Manual Test Tree")
                shell.run_wizard_spec(
                    tid,
                    {
                        "engine": "CRT",
                        "target": "target",
                        "target_class": 1,
                        "predictors": ["checking_status", "duration_months"],
                        "scheme": "holdout",
                        "train_frac": 0.70,
                        "seed": 42,
                        "max_depth": 2,
                        "min_parent_size": 50,
                        "min_child_size": 20,
                        "governance_mode": "BANKING",
                        "apply_jeffreys": True,
                        "pd_floor": 0.0005,
                    },
                )
                assert shell.action_registry["act_user_manual"].isEnabled() is True
                assert close_all_auxiliary_windows(shell) >= 1
                assert getattr(shell, "_open_user_manual_dialog", None) is None
                app.processEvents()
            finally:
                shell.close()
                shell.deleteLater()
                app.processEvents()
    finally:
        set_language(prev_lang)


@pytest.mark.parametrize("lang", ["en", "es"])
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("standalone", [False, True])
def test_render_manual_html_sections_images_brand_icons_math_zero_js(
    lang: str, theme: str, standalone: bool
) -> None:
    """Rendered manual HTML has 15 sections, 29 PNGs, Light/Dark logo, theme icons, zero JS, crisp math."""
    _get_app()
    rendered = render_manual_html(lang=lang, theme=theme, standalone=standalone)
    h2_entries = [e for e in rendered.toc if e.level == 2]
    assert len(h2_entries) == 15
    for idx, entry in enumerate(h2_entries, start=1):
        assert entry.anchor_id == f"sec-{idx}"
        assert f'id="sec-{idx}"' in rendered.html
        assert "<img" not in entry.title

    # Zero inline event attributes; in-app HTML is strictly zero-JS while standalone
    # browser HTML embeds strictly ONE local offline Scroll-Spy <script> with zero network calls.
    assert not _EVENT_ATTR_RE.search(rendered.html)
    scripts = _extract_scripts(rendered.html)
    if standalone:
        assert len(scripts) == 1
        assert rendered.html.lower().count("<script") == 1
        script_body = scripts[0]
        assert "IntersectionObserver" in script_body
        assert "toc-active" in script_body
        for forbidden_net in ("http://", "https://", "fetch", "XMLHttpRequest"):
            assert forbidden_net not in script_body
        assert ".toc-active" in rendered.html
        assert '<table class="code-box"' not in rendered.html
    else:
        assert len(scripts) == 0
        assert "<script" not in rendered.html.lower()
        assert '<table class="code-box"' in rendered.html

    # .manual-brand-logo explicitly styled in CSS and accurate edition badge present.
    assert ".manual-brand-logo" in rendered.html
    if lang == "es":
        assert "Edición en Español · Interfaz bilingüe EN/ES" in rendered.html
    else:
        assert "English Edition · Bilingual EN/ES UI" in rendered.html

    # Valid percent-encoded Brier (1950) DOI href and escaped readable display text.
    assert "10.1175/1520-0493(1950)078%3C0001:VOFEIT%3E2.0.CO;2" in rendered.html
    assert "doi:10.1175/1520-0493(1950)078&lt;0001:VOFEIT&gt;2.0.CO;2" in rendered.html

    # Inline theme-aware TreeGov SVG icons rendered as crisp PNG data URIs.
    icon_srcs = _INLINE_ICON_SRC_RE.findall(rendered.html)
    assert len(icon_srcs) >= 80
    assert all(src.startswith("data:image/png;base64,") for src in icon_srcs)

    # Theme-matched TreeGov brand logo and all 29 figure PNGs.
    logo_uris = _BRAND_LOGO_SRC_RE.findall(rendered.html)
    assert len(logo_uris) == 1
    fig_uris = _FIGURE_IMG_SRC_RE.findall(rendered.html)
    assert len(fig_uris) == 29

    if standalone:
        # 100% portable standalone HTML5: base64 PNG data URIs, ZERO file:/// or local paths.
        assert logo_uris[0].startswith("data:image/png;base64,")
        assert all(uri.startswith("data:image/png;base64,") for uri in fig_uris)
        assert "file:///" not in rendered.html
        non_code_html = _strip_code_and_style(rendered.html)
        assert "C:/" not in non_code_html
        assert "C:\\" not in non_code_html
        assert "/Users/" not in non_code_html
        assert '<a name="' not in rendered.html
        assert 'width="99%"' not in rendered.html
        # Book-grade @media print pagination rules present.
        assert "@page" in rendered.html
        assert "@media print" in rendered.html
        assert "break-inside: avoid" in rendered.html
        assert "break-after: avoid" in rendered.html
        assert "table-header-group" in rendered.html
        assert "toc-sidebar" in rendered.html
    else:
        expected_logo = "treegov_logo_dark.png" if theme == "dark" else "treegov_logo.png"
        assert expected_logo in logo_uris[0]
        assert _uri_to_path(logo_uris[0]).is_file()
        for uri in fig_uris:
            assert uri.startswith("file:///")
            path = _uri_to_path(uri)
            assert path.is_file(), f"Referenced manual image missing on disk: {path}"
            assert path.parent.name == lang

    # Zero raw $ math delimiters or LaTeX commands outside code spans.
    prose_only = _strip_code_and_style(rendered.html)
    assert "$" not in prose_only
    assert not _RAW_LATEX_RE.search(prose_only), (
        f"Raw LaTeX leaked: {_RAW_LATEX_RE.findall(prose_only)[:5]}"
    )

    # Crisp Unicode math rendered cleanly.
    assert "\u03c7\u00b2" in prose_only  # χ²
    assert "\u2265 0.05%" in prose_only  # ≥ 0.05%
    assert "\u0394" in prose_only  # Δ

    # Semantic badges present.
    assert 'class="badge-banking"' in rendered.html
    assert 'class="badge-research"' in rendered.html


def test_render_manual_html_unified_multiparagraph_callouts() -> None:
    """Consecutive > lines with empty > separator and bullets stay in ONE unified callout box."""
    _get_app()
    sample_md = (
        "# Sample\n\n"
        "> **Warning — Unified Prudential Notice.**\n"
        ">\n"
        "> - First bullet item in the same callout.\n"
        "> - Second bullet item in the same callout.\n"
        ">\n"
        "> Closing paragraph inside the exact same box.\n"
    )
    for standalone in (False, True):
        rendered = render_manual_html(
            lang="en", theme="light", standalone=standalone, markdown_text=sample_md
        )
        assert rendered.html.count("callout-warn") >= 1
        if standalone:
            assert rendered.html.count("<blockquote") == 1
        else:
            assert rendered.html.count('<table class="callout callout-warn"') == 1
        assert "First bullet item" in rendered.html
        assert "Closing paragraph inside the exact same box." in rendered.html


def test_user_manual_dialog_no_horizontal_scrollbar_and_live_sync() -> None:
    """Dialog has zero horizontal scrollbar at 1180x780, toolbar icons, and live EN/ES + theme sync."""
    app = _get_app()
    prev_lang = get_language()
    try:
        set_language("en")
        dlg = UserManualDialog(theme="light")
        try:
            dlg.resize(1180, 780)
            dlg.show()
            for _ in range(8):
                app.processEvents()

            # Zero horizontal scrollbar at standard 1180x780 dimensions.
            hbar = dlg.browser.horizontalScrollBar()
            assert hbar is not None
            assert hbar.maximum() == 0, f"Unexpected horizontal scrollbar: max={hbar.maximum()}"

            # Toolbar buttons have real theme-aware icons.
            for obj_name in ("btnManualSearchPrev", "btnManualSearchNext", "btnManualOpenBrowser"):
                btn = dlg.findChild(QPushButton, obj_name)
                assert btn is not None
                assert not btn.icon().isNull(), f"Missing toolbar icon on {obj_name}"

            btn_browser = dlg.findChild(QPushButton, "btnManualOpenBrowser")
            assert btn_browser is not None
            assert btn_browser.text() == "Open in Browser"
            assert dlg.rendered_manual is not None
            assert dlg.rendered_manual.language == "en"
            assert "/en/01_workbench_light_banking.png" in dlg.rendered_manual.html
            assert "/en/27_multiclass_research_tree.png" in dlg.rendered_manual.html
            assert "treegov_logo.png" in dlg.rendered_manual.html
            assert PALETTES["light"]["ACCENT"] in dlg.rendered_manual.html

            # Navigate to section 4: TOC expands chapter 4 and selects it, then switch language live.
            dlg.scroll_to_anchor("sec-4")
            sec4_item = dlg.toc_tree.topLevelItem(3)
            assert sec4_item is not None and sec4_item.isExpanded()
            assert dlg.toc_tree.currentItem() is sec4_item
            set_language("es")
            language_bus.language_changed.emit("es")
            for _ in range(8):
                app.processEvents()

            assert btn_browser.text() == "Abrir en navegador"
            assert dlg.rendered_manual is not None
            assert dlg.rendered_manual.language == "es"
            assert "/es/01_workbench_light_banking.png" in dlg.rendered_manual.html
            assert "/es/27_multiclass_research_tree.png" in dlg.rendered_manual.html
            assert dlg.toc_tree.topLevelItemCount() == 15
            assert "Instalaci" in dlg.toc_tree.topLevelItem(0).text(0)
            assert dlg.browser.horizontalScrollBar().maximum() == 0

            # Live Dark/Light theme synchronization switches logo and palette tokens.
            dlg.retheme("dark")
            for _ in range(6):
                app.processEvents()
            assert dlg.current_theme == "dark"
            assert "treegov_logo_dark.png" in dlg.rendered_manual.html
            assert PALETTES["dark"]["ACCENT"] in dlg.rendered_manual.html
            assert PALETTES["dark"]["SURFACE_ELEVATED"] in dlg.rendered_manual.html
            assert dlg.browser.horizontalScrollBar().maximum() == 0

            dlg.retheme("light")
            assert dlg.current_theme == "light"
            assert "treegov_logo.png" in dlg.rendered_manual.html
            assert PALETTES["light"]["ACCENT"] in dlg.rendered_manual.html
        finally:
            dlg.close()
            dlg.deleteLater()
            app.processEvents()
    finally:
        set_language(prev_lang)


def test_user_manual_dialog_search_and_offline_browser_export(tmp_path: Path) -> None:
    """Live search finds key terms and offline browser export produces script-free print-ready HTML5."""
    app = _get_app()
    prev_lang = get_language()
    try:
        set_language("en")
        dlg = UserManualDialog(theme="dark")
        try:
            dlg.show()
            app.processEvents()

            for term in ("Gini", "PSI", "TREEGOV_MCP_ROOT", "claude_desktop_config.json", "Citardauq"):
                count = dlg.search(term)
                assert count >= 1, f"Expected >= 1 matches for {term!r}"
                assert dlg.find_next() is True
                assert dlg.find_previous() is True

            assert dlg.search("ZZZ_NONEXISTENT_TOKEN_99999") == 0

            # Standalone export writes portable HTML5 with base64 PNGs, print CSS, and 1 local Scroll-Spy script.
            out_path = export_offline_browser_html(
                lang="en", theme="dark", output_dir=tmp_path
            )
            assert out_path.is_file()
            raw_bytes = out_path.read_bytes()
            assert not raw_bytes.startswith(b"\xef\xbb\xbf")
            assert b"\r\n" not in raw_bytes
            html_out = raw_bytes.decode("utf-8")
            assert html_out.startswith("<!DOCTYPE html>")
            assert html_out.lower().count("<script") == 1
            scripts_out = _extract_scripts(html_out)
            assert len(scripts_out) == 1
            assert "IntersectionObserver" in scripts_out[0]
            for forbidden_net in ("http://", "https://", "fetch", "XMLHttpRequest"):
                assert forbidden_net not in scripts_out[0]
            assert ".toc-active" in html_out
            assert not _EVENT_ATTR_RE.search(html_out)
            assert "file:///" not in html_out
            non_code_out = _strip_code_and_style(html_out)
            assert "C:/" not in non_code_out
            assert "C:\\" not in non_code_out
            assert "/Users/" not in non_code_out
            assert ".manual-brand-logo" in html_out
            assert "@page" in html_out
            assert "@media print" in html_out
            assert "break-inside: avoid" in html_out
            assert "break-after: avoid" in html_out
            assert "table-header-group" in html_out
            assert "%3C0001:VOFEIT%3E" in html_out
            logo_srcs = _BRAND_LOGO_SRC_RE.findall(html_out)
            assert len(logo_srcs) == 1
            assert logo_srcs[0].startswith("data:image/png;base64,")
            uris = _FIGURE_IMG_SRC_RE.findall(html_out)
            assert len(uris) == 29
            assert all(u.startswith("data:image/png;base64,") for u in uris)

            # Dialog open_in_browser calls QDesktopServices.openUrl with local file URL.
            opened_urls: list[QUrl] = []

            def _fake_open_ok(url: QUrl) -> bool:
                opened_urls.append(url)
                return True

            with mock.patch.object(QDesktopServices, "openUrl", side_effect=_fake_open_ok):
                exported = dlg.open_in_browser()
            assert exported is not None and exported.is_file()
            assert len(opened_urls) == 1
            assert opened_urls[0].isLocalFile()
            assert Path(opened_urls[0].toLocalFile()).resolve() == exported.resolve()

            # Graceful fallback when OS/policy blocks browser launch (openUrl -> False).
            notices: list[tuple[str, str]] = []
            with mock.patch.object(QDesktopServices, "openUrl", return_value=False), \
                 mock.patch(
                     "treegov.gui.user_manual_dialog.show_info_message",
                     side_effect=lambda _p, title, body: notices.append((title, body)) or 0,
                 ):
                fallback_path = dlg.open_in_browser()
            assert fallback_path is not None and fallback_path.is_file()
            assert len(notices) == 1
            assert str(fallback_path) in notices[0][1]
        finally:
            dlg.close()
            dlg.deleteLater()
            app.processEvents()
    finally:
        set_language(prev_lang)


def test_user_manual_dialog_clean_room_ast_and_zero_hex() -> None:
    """user_manual_dialog.py is UTF-8 LF, zero inline hex, zero asserts, strict Layer L2."""
    mod_path = _REPO_ROOT / "treegov" / "gui" / "user_manual_dialog.py"
    raw = mod_path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw
    src = raw.decode("utf-8")
    assert not _HEX_COLOR_RE.findall(src), f"Inline hex found: {_HEX_COLOR_RE.findall(src)}"

    tree = ast.parse(src, filename=str(mod_path))
    for node in ast.walk(tree):
        assert not isinstance(node, ast.Assert), f"Production assert at line {node.lineno}"
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in _BLOCKED_ROOTS
                assert not alias.name.startswith("treegov.core")
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in _BLOCKED_ROOTS
            assert not node.module.startswith("treegov.core")


def test_dec90_non_modal_dialogs_have_active_close_x_and_zero_angle_placeholders() -> None:
    """DEC-90: non-modal dialogs include WindowSystemMenuHint|WindowCloseButtonHint and zero <var>/<base_fp> placeholders."""
    from treegov.gui.champion_challenger_dialog import ChampionChallengerDialog
    from treegov.gui.manual_override_dialog import ManualOverrideDialog

    app = _get_app()
    for dlg in (
        ChampionChallengerDialog(coordinator=None, theme="light"),
        ManualOverrideDialog(coordinator=None, theme="light"),
    ):
        try:
            flags = dlg.windowFlags()
            assert bool(flags & Qt.WindowType.WindowSystemMenuHint)
            assert bool(flags & Qt.WindowType.WindowCloseButtonHint)
        finally:
            dlg.close()
            dlg.deleteLater()
            app.processEvents()

    checked_paths = (
        _REPO_ROOT / "treegov" / "gui" / "i18n.py",
        _REPO_ROOT / "docs" / "user_manual.md",
        _REPO_ROOT / "docs" / "user_manual.es.md",
        _REPO_ROOT / "treegov" / "gui" / "resources" / "manual" / "user_manual.md",
        _REPO_ROOT / "treegov" / "gui" / "resources" / "manual" / "user_manual.es.md",
        _REPO_ROOT / "README.md",
        _REPO_ROOT / "README.es.md",
        _REPO_ROOT / "docs" / "philosophy.md",
        _REPO_ROOT / "docs" / "philosophy.es.md",
    )
    for path in checked_paths:
        text = path.read_text(encoding="utf-8")
        for token in ("<var>", "<base_fp>", "<predictor>"):
            assert token not in text, f"Forbidden placeholder {token!r} found in {path}"
