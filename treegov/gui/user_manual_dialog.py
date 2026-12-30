"""Embedded offline bilingual User Manual viewer and portable HTML5 exporter (Layer L2, DEC-87/DEC-88/DEC-89/DEC-90).

Architectural contract:
- Pure presentation layer: zero ``treegov.core``, ``numpy``, ``pandas``, or
  ``scipy`` imports, zero production ``assert``, and zero inline hex colors
  (every CSS color flows strictly from ``PALETTES[theme]`` in
  ``treegov.gui.theme``).
- Pure-Python offline Markdown and zero-JS LaTeX-to-Unicode/HTML renderer
  with zero external dependencies.
- Renders the theme-matched TreeGov brand logo (Light/Dark), theme-aware
  inline TreeGov SVG icons, unified multi-paragraph color-coded callouts,
  single-card Qt code boxes, semantic governance/status badges, and
  viewport-fitted screenshots with zero horizontal scrollbar inside
  ``QTextBrowser``.
- Standalone browser exports embed the brand logo, all screenshots, and all
  inline icons as base64 data URIs with zero ``file:///`` references, zero
  local filesystem paths, zero ``on*=`` event attributes, book-grade
  ``@media print`` pagination, and strictly one tiny local offline
  ``IntersectionObserver`` Scroll-Spy ``<script>`` with zero network calls.
"""

from __future__ import annotations

import base64
import html
import os
import re
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QBrush,
    QCloseEvent,
    QColor,
    QDesktopServices,
    QImage,
    QKeyEvent,
    QResizeEvent,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from treegov.gui import __version__ as _GUI_VERSION
from treegov.gui.help_dialogs import show_info_message
from treegov.gui.i18n import disconnect_language_bus, get_language, language_bus, tr
from treegov.gui.icons import BRAND_DIR, ICONS_DIR, load_brand_icon, load_icon
from treegov.gui.theme import PALETTES, available_themes

__all__ = [
    "MANUAL_RESOURCE_DIR",
    "RenderedManual",
    "TocEntry",
    "UserManualDialog",
    "export_offline_browser_html",
    "render_manual_html",
    "resolve_manual_source",
]

MANUAL_RESOURCE_DIR: Path = Path(__file__).resolve().parent / "resources" / "manual"
_REPO_DOCS_DIR: Path = Path(__file__).resolve().parents[2] / "docs"
_DEFAULT_THEME: str = available_themes()[0]

_TOP_CENTER_BLOCK_RE = re.compile(
    r"^\s*(?:<p\s+align=\"center\">.*?</p>\s*)+",
    re.IGNORECASE | re.DOTALL,
)
_LEADING_H1_RE = re.compile(r"^\s*#\s+(.+?)\s*$", re.MULTILINE)
_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)\s*$")
_HR_RE = re.compile(r"^(?:---+|\*\*\*+|___+)\s*$")
_IMAGE_LINE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")
_UL_RE = re.compile(r"^(\s*)[-*]\s+(.*)$")
_OL_RE = re.compile(r"^(\s*)\d+\.\s+(.*)$")

_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_INLINE_HTML_ICON_RE = re.compile(
    r"<img\b([^>]*?)\bsrc=\"([^\"]*icons/([A-Za-z0-9_-]+)\.svg)\"([^>]*)/?>",
    re.IGNORECASE,
)
_INLINE_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_INLINE_LINK_RE = re.compile(r"\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)\)")
_INLINE_MATH_RE = re.compile(r"(?<!\$)\$(?!\$)([^$\n]+?)(?<!\$)\$(?!\$)")
_BOLD_ITALIC_RE = re.compile(r"\*\*\*(.+?)\*\*\*")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")

_ICON_DATA_URI_CACHE: dict[tuple[str, str, int], str] = {}
_PNG_DIM_CACHE: dict[Path, tuple[int, int]] = {}
_PNG_DATA_URI_CACHE: dict[Path, str] = {}

_LATEX_SYMBOLS: tuple[tuple[str, str], ...] = (
    (r"\qquad", "   "),
    (r"\quad", "  "),
    (r"\varepsilon", "\u03b5"),
    (r"\epsilon", "\u03b5"),
    (r"\alpha", "\u03b1"),
    (r"\beta", "\u03b2"),
    (r"\gamma", "\u03b3"),
    (r"\delta", "\u03b4"),
    (r"\theta", "\u03b8"),
    (r"\lambda", "\u03bb"),
    (r"\sigma", "\u03c3"),
    (r"\mu", "\u03bc"),
    (r"\pi", "\u03c0"),
    (r"\chi", "\u03c7"),
    (r"\Delta", "\u0394"),
    (r"\Sigma", "\u03a3"),
    (r"\Phi", "\u03a6"),
    (r"\Omega", "\u03a9"),
    (r"\sum", "\u2211"),
    (r"\prod", "\u220f"),
    (r"\infty", "\u221e"),
    (r"\approx", "\u2248"),
    (r"\equiv", "\u2261"),
    (r"\cdot", "\u00b7"),
    (r"\times", "\u00d7"),
    (r"\geq", "\u2265"),
    (r"\ge", "\u2265"),
    (r"\leq", "\u2264"),
    (r"\le", "\u2264"),
    (r"\neq", "\u2260"),
    (r"\ne", "\u2260"),
    (r"\pm", "\u00b1"),
    (r"\notin", "\u2209"),
    (r"\in", "\u2208"),
    (r"\cup", "\u222a"),
    (r"\cap", "\u2229"),
    (r"\mapsto", "\u21a6"),
    (r"\rightarrow", "\u2192"),
    (r"\to", "\u2192"),
    (r"\dots", "\u2026"),
    (r"\ldots", "\u2026"),
    (r"\cdots", "\u22ef"),
    (r"\ell", "\u2113"),
    (r"\lvert", "|"),
    (r"\rvert", "|"),
    (r"\mid", "|"),
    (r"\arg\min", "arg min"),
    (r"\arg\max", "arg max"),
    (r"\argmin", "arg min"),
    (r"\argmax", "arg max"),
    (r"\min", "min"),
    (r"\max", "max"),
    (r"\ln", "ln"),
    (r"\log", "log"),
    (r"\exp", "exp"),
)
_LATEX_SYMBOL_MAP: dict[str, str] = dict(_LATEX_SYMBOLS)
_LATEX_CMD_RE = re.compile(
    "|".join(
        re.escape(k) + (r"(?![A-Za-z])" if k[-1].isalpha() else "")
        for k, _ in sorted(_LATEX_SYMBOLS, key=lambda kv: len(kv[0]), reverse=True)
    )
)
_LATEX_LEFT_RIGHT_RE = re.compile(
    r"\\(?:left|right|(?:big|Big|bigg|Bigg)[lr]?)\s*([()\[\]|.]|\\\{|\\\})"
)

_CALLOUT_WARN_PREFIXES: tuple[str, ...] = (
    "warning",
    "caution",
    "important",
    "prudential notice",
    "prudential warning",
    "advertencia",
    "precauci",
    "importante",
    "nota prudencial",
    "aviso prudencial",
    "aviso institucional",
    "institutional mrm",
    "institutional technology",
    "política institucional",
    "politica institucional",
)
_CALLOUT_TIP_PREFIXES: tuple[str, ...] = (
    "tip",
    "best practice",
    "recommendation",
    "consejo",
    "recomendaci",
    "buena pr",
    "buenas pr",
)

_TABLE_STATUS_BADGES: dict[str, str] = {
    "blue": "badge-banking",
    "azul": "badge-banking",
    "green": "badge-ok",
    "verde": "badge-ok",
    "stable": "badge-ok",
    "estable": "badge-ok",
    "ok": "badge-ok",
    "amber": "badge-warn",
    "ámbar": "badge-warn",
    "ambar": "badge-warn",
    "attention": "badge-warn",
    "atención": "badge-warn",
    "atencion": "badge-warn",
    "warning": "badge-warn",
    "advertencia": "badge-warn",
    "red": "badge-crit",
    "rojo": "badge-crit",
    "unstable": "badge-crit",
    "inestable": "badge-crit",
    "critical": "badge-crit",
    "crítica": "badge-crit",
    "critica": "badge-crit",
}


@dataclass(frozen=True, slots=True)
class TocEntry:
    """One navigable Table of Contents heading entry."""

    level: int
    title: str
    anchor_id: str


@dataclass(frozen=True, slots=True)
class RenderedManual:
    """Rendered offline HTML and structured TOC extracted from a manual Markdown file."""

    html: str
    toc: tuple[TocEntry, ...]
    source_path: Path
    language: str
    theme: str


def _normalize_lang(lang: str | None) -> str:
    code = (lang or get_language() or "en").strip().lower()
    return "es" if code.startswith("es") else "en"


def _normalize_theme(theme: str | None) -> str:
    if theme in PALETTES:
        return str(theme)
    return _DEFAULT_THEME


def resolve_manual_source(lang: str = "en") -> Path:
    """Resolve the packaged manual Markdown file for ``lang`` with clean docs fallback."""
    norm = _normalize_lang(lang)
    filename = "user_manual.es.md" if norm == "es" else "user_manual.md"
    packaged = MANUAL_RESOURCE_DIR / filename
    if packaged.is_file():
        return packaged
    fallback = _REPO_DOCS_DIR / filename
    if fallback.is_file():
        return fallback
    raise FileNotFoundError(
        f"User manual source not found for language {norm!r} "
        f"(checked {packaged} and {fallback})"
    )


def _brand_logo_path(theme: str) -> Path:
    """Return the theme-matched official TreeGov brand logo PNG path."""
    name = "treegov_logo_dark.png" if theme == "dark" else "treegov_logo.png"
    path = BRAND_DIR / name
    if path.is_file():
        return path
    return BRAND_DIR / "treegov_logo.png"


def _read_png_dimensions(path: Path) -> tuple[int, int] | None:
    """Read PNG width and height from the 24-byte IHDR header without external deps."""
    cached = _PNG_DIM_CACHE.get(path)
    if cached is not None:
        return cached
    try:
        with path.open("rb") as fh:
            header = fh.read(24)
        if len(header) == 24 and header[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", header[16:24])
            if w > 0 and h > 0:
                _PNG_DIM_CACHE[path] = (w, h)
                return (w, h)
    except OSError:
        return None
    return None


def _encode_png_data_uri(path: Path) -> str:
    """Encode a local PNG file as a portable ``data:image/png;base64,...`` URI."""
    resolved = path.resolve()
    cached = _PNG_DATA_URI_CACHE.get(resolved)
    if cached is not None:
        return cached
    raw = resolved.read_bytes()
    uri = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
    _PNG_DATA_URI_CACHE[resolved] = uri
    return uri


def _render_icon_src(
    icon_stem: str, theme: str, size: int = 16, *, standalone: bool = False
) -> str:
    """Render a theme-aware TreeGov SVG icon as a base64 data URI (or file URI fallback)."""
    cache_key = (icon_stem, theme, size)
    cached = _ICON_DATA_URI_CACHE.get(cache_key)
    if cached is not None:
        return cached

    svg_path = ICONS_DIR / f"{icon_stem}.svg"
    if not svg_path.is_file():
        return "" if standalone else svg_path.as_uri()

    if QApplication.instance() is not None:
        try:
            qicon = load_icon(icon_stem, theme=theme, size=size)
            pix = qicon.pixmap(QSize(size * 2, size * 2))
            if not pix.isNull():
                ba = QByteArray()
                buf = QBuffer(ba)
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                pix.save(buf, "PNG")
                buf.close()
                raw = bytes(ba.data())
                if raw:
                    uri = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
                    _ICON_DATA_URI_CACHE[cache_key] = uri
                    return uri
        except (ValueError, FileNotFoundError, RuntimeError):
            pass

    if standalone:
        raw_svg = svg_path.read_bytes()
        return "data:image/svg+xml;base64," + base64.b64encode(raw_svg).decode("ascii")
    return svg_path.resolve().as_uri()


# =========================================================================
# Zero-JS LaTeX-to-Unicode/HTML converter
# =========================================================================


def _read_braced_group(text: str, start: int) -> tuple[str, int] | None:
    """Read a balanced ``{...}`` group starting at ``start``."""
    n = len(text)
    idx = start
    while idx < n and text[idx].isspace():
        idx += 1
    if idx >= n or text[idx] != "{":
        return None
    depth = 0
    buf: list[str] = []
    pos = idx
    while pos < n:
        ch = text[pos]
        if ch == "\\" and pos + 1 < n:
            if depth >= 1:
                buf.append(text[pos : pos + 2])
            pos += 2
            continue
        if ch == "{":
            if depth >= 1:
                buf.append(ch)
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return "".join(buf), pos + 1
            buf.append(ch)
        else:
            buf.append(ch)
        pos += 1
    return None


def _needs_frac_parens(fragment: str) -> bool:
    plain = _HTML_TAG_RE.sub("", fragment).strip()
    if not plain:
        return False
    if plain.startswith("(") and plain.endswith(")"):
        return False
    return any(ch in plain for ch in (" ", "+", "-", "\u2212", "/"))


def _expand_latex_commands(expr: str) -> str:
    """Recursively expand ``\\frac``, ``\\sqrt``, accents, ``\\text``, sub/superscripts."""
    out: list[str] = []
    i = 0
    n = len(expr)
    while i < n:
        if expr.startswith(r"\frac", i) and (
            i + 5 >= n or not expr[i + 5].isalpha()
        ):
            num_res = _read_braced_group(expr, i + 5)
            if num_res is not None:
                num_raw, after_num = num_res
                den_res = _read_braced_group(expr, after_num)
                if den_res is not None:
                    den_raw, after_den = den_res
                    num_html = _convert_latex_inner(num_raw)
                    den_html = _convert_latex_inner(den_raw)
                    num_fmt = f"({num_html})" if _needs_frac_parens(num_html) else num_html
                    den_fmt = f"({den_html})" if _needs_frac_parens(den_html) else den_html
                    out.append(f"{num_fmt} / {den_fmt}")
                    i = after_den
                    continue

        if expr.startswith(r"\binom", i) and (
            i + 6 >= n or not expr[i + 6].isalpha()
        ):
            top_res = _read_braced_group(expr, i + 6)
            if top_res is not None:
                top_raw, after_top = top_res
                bot_res = _read_braced_group(expr, after_top)
                if bot_res is not None:
                    bot_raw, after_bot = bot_res
                    top_html = _convert_latex_inner(top_raw)
                    bot_html = _convert_latex_inner(bot_raw)
                    out.append(f"C({top_html}, {bot_html})")
                    i = after_bot
                    continue

        if expr.startswith(r"\sqrt", i) and (
            i + 5 >= n or not expr[i + 5].isalpha()
        ):
            grp = _read_braced_group(expr, i + 5)
            if grp is not None:
                inner, after = grp
                rendered = _convert_latex_inner(inner)
                out.append(f"\u221a({rendered})" if _needs_frac_parens(rendered) else f"\u221a{rendered}")
                i = after
                continue

        accent_matched = False
        for cmd, combining in (
            (r"\tilde", "\u0303"),
            (r"\bar", "\u0304"),
            (r"\hat", "\u0302"),
        ):
            clen = len(cmd)
            if expr.startswith(cmd, i) and (
                i + clen >= n or not expr[i + clen].isalpha()
            ):
                grp = _read_braced_group(expr, i + clen)
                if grp is not None:
                    inner, after = grp
                    rendered = _convert_latex_inner(inner)
                    out.append(f"{rendered}{combining}")
                    i = after
                    accent_matched = True
                    break
        if accent_matched:
            continue

        matched_text_cmd = False
        for cmd in (r"\text", r"\mathrm", r"\operatorname", r"\mathbf", r"\mathbb"):
            clen = len(cmd)
            if expr.startswith(cmd, i) and (
                i + clen >= n or not expr[i + clen].isalpha()
            ):
                grp = _read_braced_group(expr, i + clen)
                if grp is not None:
                    inner, after = grp
                    out.append(_convert_latex_inner(inner))
                    i = after
                    matched_text_cmd = True
                    break
        if matched_text_cmd:
            continue

        if expr[i] in ("_", "^") and i + 1 < n:
            op = expr[i]
            if expr[i + 1] == "{":
                grp = _read_braced_group(expr, i + 1)
                if grp is not None:
                    inner, after = grp
                    rendered = _convert_latex_inner(inner)
                    if op == "^" and rendered == "2":
                        out.append("\u00b2")
                    elif op == "^":
                        out.append(f"<sup>{rendered}</sup>")
                    else:
                        out.append(f"<sub>{rendered}</sub>")
                    i = after
                    continue
            else:
                token = expr[i + 1]
                if op == "^" and token == "2":
                    out.append("\u00b2")
                elif op == "^":
                    out.append(f"<sup>{token}</sup>")
                else:
                    out.append(f"<sub>{token}</sub>")
                i += 2
                continue
        out.append(expr[i])
        i += 1
    return "".join(out)


def _convert_latex_inner(raw: str) -> str:
    """Convert an already HTML-escaped LaTeX fragment into Unicode/HTML math."""
    text = _LATEX_LEFT_RIGHT_RE.sub(
        lambda m: "" if m.group(1) == "." else m.group(1).replace(r"\{", "{").replace(r"\}", "}"),
        raw,
    )
    text = text.replace(r"\%", "%").replace(r"\{", "{").replace(r"\}", "}")
    text = _expand_latex_commands(text)
    text = _LATEX_CMD_RE.sub(lambda m: _LATEX_SYMBOL_MAP[m.group(0)], text)
    text = re.sub(r"\\[,;:! ]", " ", text)
    text = text.replace("{", "").replace("}", "")
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _convert_latex_to_html(expr: str) -> str:
    """Convert raw LaTeX math expression into crisp zero-JS Unicode/HTML math."""
    escaped = html.escape(expr.strip(), quote=False)
    return _convert_latex_inner(escaped)


# =========================================================================
# Pure-Python Markdown parser (zero external dependencies, zero JS)
# =========================================================================


def _strip_heading_markdown(raw_title: str) -> str:
    """Produce clean plain text for a TOC item title."""
    text = _INLINE_HTML_ICON_RE.sub("", raw_title)
    text = _HTML_TAG_RE.sub("", text)
    text = re.sub(
        r"\$([^$]+)\$",
        lambda m: _HTML_TAG_RE.sub("", _convert_latex_to_html(m.group(1))),
        text,
    )
    text = text.replace("`", "")
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _resolve_local_asset_path(raw_src: str, base_dir: Path) -> Path | None:
    """Resolve relative manual asset path to an existing local ``Path`` if present."""
    cleaned = raw_src.strip()
    if cleaned.startswith(("file://", "http://", "https://", "data:")):
        return None
    candidate = (base_dir / cleaned).resolve()
    if candidate.is_file():
        return candidate
    for prefix, root in (
        ("../treegov/gui/resources/manual/", MANUAL_RESOURCE_DIR),
        ("../treegov/gui/resources/icons/", ICONS_DIR),
        ("../treegov/gui/resources/brand/", BRAND_DIR),
        ("../icons/", ICONS_DIR),
        ("../brand/", BRAND_DIR),
    ):
        if cleaned.startswith(prefix):
            alt = (root / cleaned[len(prefix) :]).resolve()
            if alt.is_file():
                return alt
    return candidate


def _resolve_local_asset_uri(raw_src: str, base_dir: Path) -> str:
    """Resolve relative manual image path to an absolute ``file:///`` URI."""
    cleaned = raw_src.strip()
    if cleaned.startswith(("file://", "http://", "https://")):
        return cleaned
    resolved = _resolve_local_asset_path(cleaned, base_dir)
    if resolved is not None:
        return resolved.as_uri()
    return (base_dir / cleaned).resolve().as_uri()


def _sanitize_href(raw_href: str) -> str:
    """Reject script/data schemes and percent-encode angle brackets in link hrefs."""
    cleaned = raw_href.strip()
    lower = cleaned.lower()
    if lower.startswith(("javascript:", "vbscript:", "data:")):
        return "#"
    return cleaned.replace("<", "%3C").replace(">", "%3E")


def _style_inline_code(token: str) -> str:
    """Format inline backtick code with semantic pills for governance modes."""
    esc = html.escape(token, quote=False)
    if token == "BANKING":
        return f'<span class="badge-banking">{esc}</span>'
    if token == "RESEARCH":
        return f'<span class="badge-research">{esc}</span>'
    if token in ("UNVALIDATED", "SIN VALIDACIÓN", "SIN VALIDACION"):
        return f'<span class="badge-warn">{esc}</span>'
    return f"<code>{esc}</code>"


def _format_inline(
    text: str,
    base_dir: Path,
    *,
    theme: str,
    standalone: bool = False,
    in_table_cell: bool = False,
) -> str:
    """Format inline Markdown, embedded TreeGov icons, badges, and LaTeX math safely."""
    placeholders: dict[str, str] = {}

    def _stash(fragment: str) -> str:
        key = f"\x00PH{len(placeholders)}\x00"
        placeholders[key] = fragment
        return key

    # 1. Protect inline code spans first so $ and * inside code stay literal.
    def _code_sub(match: re.Match[str]) -> str:
        return _stash(_style_inline_code(match.group(1)))

    working = _INLINE_CODE_RE.sub(_code_sub, text)

    # 2. Inline TreeGov SVG icons (<img class="tg-icon" src="...icons/<stem>.svg" .../>).
    def _html_icon_sub(match: re.Match[str]) -> str:
        stem = match.group(3)
        icon_src = html.escape(
            _render_icon_src(stem, theme, size=16, standalone=standalone), quote=True
        )
        return _stash(
            f'<img class="tg-icon" src="{icon_src}" width="16" height="16" alt=""/>'
        )

    working = _INLINE_HTML_ICON_RE.sub(_html_icon_sub, working)

    # 3. Inline Markdown images.
    def _img_sub(match: re.Match[str]) -> str:
        alt = html.escape(match.group(1), quote=True)
        raw_src = match.group(2).strip()
        icon_m = re.search(r"icons/([A-Za-z0-9_-]+)\.svg$", raw_src, re.IGNORECASE)
        if icon_m is not None:
            icon_src = html.escape(
                _render_icon_src(
                    icon_m.group(1), theme, size=16, standalone=standalone
                ),
                quote=True,
            )
            return _stash(
                f'<img class="tg-icon" src="{icon_src}" width="16" height="16" alt="{alt}"/>'
            )
        resolved = _resolve_local_asset_path(raw_src, base_dir)
        if standalone and resolved is not None and resolved.is_file():
            uri = html.escape(_encode_png_data_uri(resolved), quote=True)
        else:
            uri = html.escape(_resolve_local_asset_uri(raw_src, base_dir), quote=True)
        return _stash(
            f'<img src="{uri}" alt="{alt}" style="max-width: 100%; height: auto;"/>'
        )

    working = _INLINE_IMAGE_RE.sub(_img_sub, working)

    # 4. Inline links.
    _GITHUB_DOCS_BASE = "https://github.com/Marco-Rengel/treegov/blob/main/docs/"
    _REPO_DOC_NAMES = frozenset(
        {
            "methodology.md",
            "api.md",
            "security_audit.md",
            "philosophy.md",
            "philosophy.es.md",
            "design_decisions.md",
        }
    )

    def _link_sub(match: re.Match[str]) -> str:
        label = _format_inline(
            match.group(1), base_dir, theme=theme, standalone=standalone
        )
        raw_href = match.group(2).strip()
        if standalone and raw_href and not raw_href.startswith(("#", "http://", "https://", "mailto:")):
            base_part, sep, anchor = raw_href.partition("#")
            norm_part = base_part.lstrip("./")
            if norm_part.startswith("docs/"):
                norm_part = norm_part[5:]
            if norm_part in _REPO_DOC_NAMES:
                raw_href = f"{_GITHUB_DOCS_BASE}{norm_part}{sep}{anchor}"
        href = html.escape(_sanitize_href(raw_href), quote=True)
        return _stash(f'<a href="{href}">{label}</a>')

    working = _INLINE_LINK_RE.sub(_link_sub, working)

    # 5. Inline LaTeX math spans.
    def _math_sub(match: re.Match[str]) -> str:
        converted = _convert_latex_to_html(match.group(1))
        return _stash(f'<span class="math">{converted}</span>')

    working = _INLINE_MATH_RE.sub(_math_sub, working)

    # 6. Escape remaining plain prose and apply emphasis / table status badges.
    working = html.escape(working, quote=False)
    working = _BOLD_ITALIC_RE.sub(r"<strong><em>\1</em></strong>", working)

    def _bold_sub(match: re.Match[str]) -> str:
        inner = match.group(1)
        if in_table_cell:
            cls = _TABLE_STATUS_BADGES.get(inner.strip().lower())
            if cls is not None:
                return f'<span class="{cls}">{inner}</span>'
        return f"<strong>{inner}</strong>"

    working = _BOLD_RE.sub(_bold_sub, working)
    working = _ITALIC_RE.sub(r"<em>\1</em>", working)

    # 7. Restore protected placeholders in reverse insertion order.
    for key, fragment in reversed(list(placeholders.items())):
        working = working.replace(key, fragment)
    return working


def _split_table_row(line: str) -> list[str]:
    """Split a Markdown pipe-table row respecting inline code spans and escaped pipes."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    buf: list[str] = []
    in_code = False
    i = 0
    n = len(stripped)
    while i < n:
        ch = stripped[i]
        if ch == "\\" and i + 1 < n and stripped[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            buf.append(ch)
        elif ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf.clear()
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _classify_callout(bq_lines: list[str]) -> str:
    """Classify a blockquote as ``warn``, ``tip``, or ``info`` from its leading text."""
    for ln in bq_lines:
        plain = _strip_heading_markdown(ln).strip().lower()
        if not plain:
            continue
        for prefix in _CALLOUT_WARN_PREFIXES:
            if plain.startswith(prefix):
                return "warn"
        for prefix in _CALLOUT_TIP_PREFIXES:
            if plain.startswith(prefix):
                return "tip"
        return "info"
    return "info"


def _render_callout(
    bq_lines: list[str],
    base_dir: Path,
    *,
    theme: str,
    standalone: bool,
    content_width_px: int | None,
    toc: list[TocEntry],
    counters: list[int],
) -> str:
    """Render a unified multi-paragraph callout box (Qt-safe table for in-app, div for browser)."""
    variant = _classify_callout(bq_lines)
    inner_html = _render_blocks(
        bq_lines,
        base_dir,
        theme=theme,
        standalone=standalone,
        content_width_px=content_width_px,
        toc=toc,
        counters=counters,
    )
    if standalone:
        return f'<blockquote class="callout callout-{variant}">{inner_html}</blockquote>'
    # QTextBrowser does not honor border-left/background reliably on <blockquote>;
    # a 2-cell borderless callout table renders a razor-sharp left accent bar + tint.
    return (
        f'<table class="callout callout-{variant}" width="99%" cellspacing="0" cellpadding="0">'
        f'<tr>'
        f'<td class="callout-bar-{variant}" width="4"></td>'
        f'<td class="callout-body-{variant}">{inner_html}</td>'
        f"</tr></table>"
    )


def _render_blocks(
    lines: list[str],
    base_dir: Path,
    *,
    theme: str,
    standalone: bool,
    content_width_px: int | None,
    toc: list[TocEntry],
    counters: list[int],
) -> str:
    """Render Markdown block elements into HTML."""
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block.
        fence_m = _FENCE_RE.match(stripped)
        if fence_m is not None:
            lang_hint = html.escape(fence_m.group(1), quote=True)
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            code_html = html.escape("\n".join(code_lines), quote=False)
            cls_attr = f' class="lang-{lang_hint}"' if lang_hint else ""
            if standalone:
                out.append(f"<pre><code{cls_attr}>{code_html}</code></pre>")
            else:
                out.append(
                    f'<table class="code-box" width="99%" cellspacing="0" cellpadding="0">'
                    f'<tr><td class="code-box-cell"><pre><code{cls_attr}>{code_html}</code></pre></td></tr>'
                    f"</table>"
                )
            continue

        # Display math block ($$...$$).
        if stripped.startswith("$$"):
            if stripped.endswith("$$") and len(stripped) > 4:
                math_raw = stripped[2:-2]
                i += 1
            else:
                math_parts: list[str] = []
                tail = stripped[2:].strip()
                if tail:
                    math_parts.append(tail)
                i += 1
                while i < n:
                    cur = lines[i].strip()
                    if cur.endswith("$$"):
                        head = cur[:-2].strip()
                        if head:
                            math_parts.append(head)
                        i += 1
                        break
                    math_parts.append(cur)
                    i += 1
                math_raw = " ".join(math_parts)
            out.append(f'<div class="math-block">{_convert_latex_to_html(math_raw)}</div>')
            continue

        # Horizontal rule.
        if _HR_RE.match(stripped):
            out.append("<hr/>")
            i += 1
            continue

        # Headings H1..H4.
        head_m = _HEADING_RE.match(stripped)
        if head_m is not None:
            level = len(head_m.group(1))
            raw_title = head_m.group(2)
            if level == 1:
                anchor = "sec-top"
            elif level == 2:
                counters[0] += 1
                counters[1] = 0
                counters[2] = 0
                anchor = f"sec-{counters[0]}"
            elif level == 3:
                counters[1] += 1
                counters[2] = 0
                anchor = f"sec-{counters[0]}-{counters[1]}"
            else:
                counters[2] += 1
                anchor = f"sec-{counters[0]}-{counters[1]}-{counters[2]}"
            plain_title = _strip_heading_markdown(raw_title)
            if level in (2, 3):
                toc.append(TocEntry(level=level, title=plain_title, anchor_id=anchor))
            title_html = _format_inline(
                raw_title, base_dir, theme=theme, standalone=standalone
            )
            if standalone:
                out.append(f'<h{level} id="{anchor}">{title_html}</h{level}>')
            else:
                out.append(
                    f'<h{level} id="{anchor}"><a name="{anchor}"></a>{title_html}</h{level}>'
                )
            i += 1
            continue

        # Standalone figure image line.
        img_m = _IMAGE_LINE_RE.match(stripped)
        if img_m is not None:
            alt_text = img_m.group(1).strip()
            alt_esc = html.escape(alt_text, quote=True)
            raw_src = img_m.group(2).strip()
            resolved_path = _resolve_local_asset_path(raw_src, base_dir)
            caption_html = html.escape(alt_text, quote=False)
            if standalone:
                if resolved_path is not None and resolved_path.is_file():
                    uri_esc = html.escape(_encode_png_data_uri(resolved_path), quote=True)
                else:
                    uri_esc = html.escape(
                        _resolve_local_asset_uri(raw_src, base_dir), quote=True
                    )
                out.append(
                    f'<figure class="manual-figure">'
                    f'<img class="manual-figure-img" src="{uri_esc}" alt="{alt_esc}"/>'
                    f"<figcaption>{caption_html}</figcaption>"
                    f"</figure>"
                )
            else:
                uri_esc = html.escape(
                    _resolve_local_asset_uri(raw_src, base_dir), quote=True
                )
                max_w = max(460, int(content_width_px)) if content_width_px else 760
                dims = _read_png_dimensions(resolved_path) if resolved_path else None
                img_w = min(dims[0], max_w) if dims is not None else max_w
                out.append(
                    f'<div class="manual-figure">'
                    f'<img class="manual-figure-img" src="{uri_esc}" alt="{alt_esc}" '
                    f'width="{img_w}"/>'
                    f'<div class="figcaption">{caption_html}</div>'
                    f"</div>"
                )
            i += 1
            continue

        # Pipe table.
        if "|" in stripped and i + 1 < n and _TABLE_SEP_RE.match(lines[i + 1].strip()):
            headers = _split_table_row(lines[i])
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(_split_table_row(lines[i]))
                i += 1
            th_cells = "".join(
                f"<th>{_format_inline(cell, base_dir, theme=theme, standalone=standalone)}</th>"
                for cell in headers
            )
            body_rows: list[str] = []
            for r_idx, row in enumerate(rows):
                cls = ' class="alt"' if r_idx % 2 == 1 else ""
                td_cells = "".join(
                    f"<td>{_format_inline(cell, base_dir, theme=theme, standalone=standalone, in_table_cell=True)}</td>"
                    for cell in row
                )
                body_rows.append(f"<tr{cls}>{td_cells}</tr>")
            tbl_open = (
                '<table class="data-table">'
                if standalone
                else '<table class="data-table" width="99%">'
            )
            out.append(
                f"{tbl_open}<thead><tr>{th_cells}</tr></thead>"
                f"<tbody>{''.join(body_rows)}</tbody></table>"
            )
            continue

        # Blockquote (unified multi-paragraph + bulleted callout container).
        if stripped.startswith(">"):
            bq_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                raw_bq = lines[i].strip()[1:]
                bq_lines.append(raw_bq[1:] if raw_bq.startswith(" ") else raw_bq)
                i += 1
            out.append(
                _render_callout(
                    bq_lines,
                    base_dir,
                    theme=theme,
                    standalone=standalone,
                    content_width_px=content_width_px,
                    toc=toc,
                    counters=counters,
                )
            )
            continue

        # Ordered / unordered lists (including nested indented items).
        if _UL_RE.match(line) or _OL_RE.match(line):
            list_html, i = _parse_list(
                lines, i, base_dir, theme=theme, standalone=standalone
            )
            out.append(list_html)
            continue

        # Regular paragraph (collect consecutive prose lines).
        para_lines: list[str] = []
        while i < n:
            cur = lines[i]
            cur_s = cur.strip()
            if (
                not cur_s
                or _FENCE_RE.match(cur_s)
                or cur_s.startswith("$$")
                or _HR_RE.match(cur_s)
                or _HEADING_RE.match(cur_s)
                or _IMAGE_LINE_RE.match(cur_s)
                or cur_s.startswith(">")
                or _UL_RE.match(cur)
                or _OL_RE.match(cur)
                or ("|" in cur_s and i + 1 < n and _TABLE_SEP_RE.match(lines[i + 1].strip()))
            ):
                break
            para_lines.append(cur_s)
            i += 1
        out.append(
            f"<p>{_format_inline(' '.join(para_lines), base_dir, theme=theme, standalone=standalone)}</p>"
        )

    return "\n".join(out)


def _match_list_line(line: str) -> tuple[str, int, str] | None:
    ul_m = _UL_RE.match(line)
    if ul_m is not None:
        return "ul", len(ul_m.group(1).expandtabs(4)), ul_m.group(2).strip()
    ol_m = _OL_RE.match(line)
    if ol_m is not None:
        return "ol", len(ol_m.group(1).expandtabs(4)), ol_m.group(2).strip()
    return None


def _parse_list(
    lines: list[str],
    start: int,
    base_dir: Path,
    *,
    theme: str,
    standalone: bool = False,
) -> tuple[str, int]:
    """Parse potentially nested Markdown unordered/ordered lists."""
    n = len(lines)
    stack: list[tuple[str, int]] = []
    out: list[str] = []
    open_li: list[bool] = []
    i = start

    while i < n:
        cur = lines[i]
        if not cur.strip():
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            if j < n and _match_list_line(lines[j]) is not None:
                i = j
                continue
            break

        item = _match_list_line(cur)
        if item is None:
            if open_li and cur.startswith((" ", "\t")):
                out.append(
                    " "
                    + _format_inline(
                        cur.strip(), base_dir, theme=theme, standalone=standalone
                    )
                )
                i += 1
                continue
            break

        tag, indent, content = item
        if not stack:
            stack.append((tag, indent))
            open_li.append(False)
            out.append(f"<{tag}>")
        elif indent > stack[-1][1]:
            stack.append((tag, indent))
            open_li.append(False)
            out.append(f"<{tag}>")
        else:
            while len(stack) > 1 and indent < stack[-1][1]:
                if open_li[-1]:
                    out.append("</li>")
                open_li.pop()
                closed_tag, _ = stack.pop()
                out.append(f"</{closed_tag}>")
            if stack[-1][0] != tag and indent == stack[-1][1]:
                if open_li[-1]:
                    out.append("</li>")
                open_li.pop()
                closed_tag, _ = stack.pop()
                out.append(f"</{closed_tag}>")
                stack.append((tag, indent))
                open_li.append(False)
                out.append(f"<{tag}>")
            elif open_li[-1]:
                out.append("</li>")
                open_li[-1] = False

        out.append(
            f"<li>{_format_inline(content, base_dir, theme=theme, standalone=standalone)}"
        )
        open_li[-1] = True
        i += 1

    while stack:
        if open_li[-1]:
            out.append("</li>")
        open_li.pop()
        closed_tag, _ = stack.pop()
        out.append(f"</{closed_tag}>")

    return "".join(out), i


# =========================================================================
# Brand Hero Banner & Theme-Derived CSS Builders (zero inline hex literals)
# =========================================================================


def _build_brand_hero(lang: str, theme: str, *, standalone: bool) -> str:
    """Build the top TreeGov Light/Dark logo hero banner with title, subtitle, and version badge."""
    logo_path = _brand_logo_path(theme)
    if standalone and logo_path.is_file():
        logo_uri = html.escape(_encode_png_data_uri(logo_path), quote=True)
    else:
        logo_uri = html.escape(logo_path.resolve().as_uri(), quote=True)
    if lang == "es":
        title = "Manual de Usuario de TreeGov"
        subtitle = (
            "Estación de Trabajo de Segmentación de Riesgo · Árboles de Decisión de Caja Blanca "
            "con Gobernanza MRM Nativa"
        )
        badge_text = f"Versión v{_GUI_VERSION} · Edición en Español · Interfaz bilingüe EN/ES"
    else:
        title = "TreeGov User Manual"
        subtitle = (
            "Risk Segmentation Workbench · White-Box Decision Trees "
            "with Native MRM Governance"
        )
        badge_text = f"Version v{_GUI_VERSION} · English Edition · Bilingual EN/ES UI"

    if standalone:
        img_tag = f'<img class="manual-brand-logo" src="{logo_uri}" alt="TreeGov"/>'
        return (
            f'<div class="manual-hero" id="sec-top">'
            f'<div class="hero-logo-wrap">{img_tag}</div>'
            f'<h1 class="hero-title">{html.escape(title, quote=False)}</h1>'
            f'<div class="hero-subtitle">{html.escape(subtitle, quote=False)}</div>'
            f'<div class="hero-badge-wrap">'
            f'<span class="hero-version-badge">{html.escape(badge_text, quote=False)}</span>'
            f"</div>"
            f"</div>\n"
        )

    img_tag = (
        f'<img class="manual-brand-logo" src="{logo_uri}" alt="TreeGov" width="240"/>'
    )
    return (
        f'<table class="manual-hero-table" width="99%" cellspacing="0" cellpadding="0">'
        f'<tr><td class="manual-hero-cell" align="center">'
        f'<a name="sec-top"></a>'
        f'<p class="hero-logo-wrap" align="center">{img_tag}</p>'
        f'<h1 class="hero-title" id="sec-top" align="center">{html.escape(title, quote=False)}</h1>'
        f'<p class="hero-subtitle" align="center">{html.escape(subtitle, quote=False)}</p>'
        f'<p class="hero-badge-wrap" align="center">'
        f'<span class="hero-version-badge">{html.escape(badge_text, quote=False)}</span>'
        f"</p>"
        f"</td></tr></table>\n"
    )


def _build_inapp_css(theme: str) -> str:
    """Build QTextBrowser-compatible CSS strictly from ``PALETTES[theme]``."""
    p = PALETTES[theme]
    return (
        f"body {{ background-color: {p['SURFACE_ELEVATED']}; color: {p['FG']}; "
        f"font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; "
        f"font-size: 10.5pt; line-height: 1.66; margin: 20px 28px; }}\n"
        f"table.manual-hero-table {{ border-collapse: collapse; margin-bottom: 22px; "
        f"border: 1px solid {p['BORDER']}; }}\n"
        f"td.manual-hero-cell {{ background-color: {p['SURFACE']}; "
        f"padding: 20px 24px 16px 24px; border: none; text-align: center; }}\n"
        f".hero-logo-wrap {{ margin-top: 0; margin-bottom: 10px; }}\n"
        f".manual-brand-logo {{ margin: 0 auto; }}\n"
        f"h1.hero-title {{ color: {p['ACCENT']}; font-size: 18.5pt; font-weight: 700; "
        f"margin: 4px 0 6px 0; border: none; padding: 0; }}\n"
        f".hero-subtitle {{ color: {p['FG_SECONDARY']}; font-size: 10pt; "
        f"margin-top: 2px; margin-bottom: 12px; }}\n"
        f".hero-badge-wrap {{ margin-top: 2px; margin-bottom: 2px; }}\n"
        f".hero-version-badge {{ background-color: {p['MODE_BANKING_BG']}; "
        f"color: {p['MODE_BANKING_FG']}; font-size: 9pt; font-weight: 700; "
        f"padding: 3px 10px; }}\n"
        f"h1 {{ color: {p['ACCENT']}; font-size: 17pt; font-weight: 700; "
        f"margin-top: 10px; margin-bottom: 12px; border-bottom: 2px solid {p['BORDER']}; "
        f"padding-bottom: 5px; }}\n"
        f"h2 {{ color: {p['ACCENT']}; font-size: 13.8pt; font-weight: 700; "
        f"margin-top: 30px; margin-bottom: 12px; border-bottom: 1px solid {p['BORDER']}; "
        f"padding-bottom: 5px; }}\n"
        f"h3 {{ color: {p['FG']}; font-size: 11.4pt; font-weight: 700; "
        f"margin-top: 20px; margin-bottom: 8px; }}\n"
        f"h4 {{ color: {p['FG_SECONDARY']}; font-size: 10.4pt; font-weight: 700; "
        f"margin-top: 14px; margin-bottom: 6px; }}\n"
        f"p {{ margin-top: 8px; margin-bottom: 13px; }}\n"
        f"a {{ color: {p['ACCENT']}; text-decoration: none; }}\n"
        f"hr {{ border: none; border-top: 1px solid {p['BORDER']}; margin: 22px 0; }}\n"
        f"table.callout {{ border-collapse: collapse; margin: 16px 0; "
        f"border: 1px solid {p['BORDER']}; }}\n"
        f"td.callout-bar-info {{ background-color: {p['ACCENT']}; padding: 0; border: none; }}\n"
        f"td.callout-body-info {{ background-color: {p['ACCENT_SUBTLE']}; color: {p['FG']}; "
        f"padding: 12px 16px; border: none; }}\n"
        f"td.callout-bar-warn {{ background-color: {p['STATUS_WARN']}; padding: 0; border: none; }}\n"
        f"td.callout-body-warn {{ background-color: {p['STATUS_WARN_BG']}; color: {p['FG']}; "
        f"padding: 12px 16px; border: none; }}\n"
        f"td.callout-bar-tip {{ background-color: {p['STATUS_OK']}; padding: 0; border: none; }}\n"
        f"td.callout-body-tip {{ background-color: {p['STATUS_OK_BG']}; color: {p['FG']}; "
        f"padding: 12px 16px; border: none; }}\n"
        f"code {{ background-color: {p['SURFACE_SUBTLE']}; color: {p['FG']}; "
        f"font-family: 'Consolas', 'Courier New', monospace; font-size: 9.3pt; "
        f"padding: 1px 4px; }}\n"
        f".badge-banking {{ background-color: {p['MODE_BANKING_BG']}; "
        f"color: {p['MODE_BANKING_FG']}; font-family: 'Consolas', 'Courier New', monospace; "
        f"font-size: 9pt; font-weight: 700; padding: 1px 6px; }}\n"
        f".badge-research {{ background-color: {p['MODE_RESEARCH_BG']}; "
        f"color: {p['MODE_RESEARCH_FG']}; font-family: 'Consolas', 'Courier New', monospace; "
        f"font-size: 9pt; font-weight: 700; padding: 1px 6px; }}\n"
        f".badge-ok {{ background-color: {p['STATUS_OK_BG']}; "
        f"color: {p['STATUS_OK']}; font-weight: 700; padding: 1px 6px; }}\n"
        f".badge-warn {{ background-color: {p['STATUS_WARN_BG']}; "
        f"color: {p['STATUS_WARN_FG']}; font-weight: 700; padding: 1px 6px; }}\n"
        f".badge-crit {{ background-color: {p['STATUS_CRIT_BG']}; "
        f"color: {p['STATUS_CRIT']}; font-weight: 700; padding: 1px 6px; }}\n"
        f"table.code-box {{ border-collapse: collapse; margin: 12px 0; "
        f"border: 1px solid {p['BORDER']}; }}\n"
        f"td.code-box-cell {{ background-color: {p['SURFACE']}; "
        f"padding: 10px 14px; border: none; }}\n"
        f"pre {{ background: transparent; border: none; padding: 0; margin: 0; "
        f"font-family: 'Consolas', 'Courier New', monospace; font-size: 9pt; "
        f"white-space: pre-wrap; }}\n"
        f"pre code {{ background-color: transparent; padding: 0; }}\n"
        f"table.data-table {{ border-collapse: collapse; margin: 16px 0; "
        f"font-size: 9.5pt; }}\n"
        f"table.data-table th {{ background-color: {p['SURFACE']}; color: {p['FG']}; "
        f"font-weight: 700; text-align: left; padding: 8px 10px; "
        f"border: 1px solid {p['BORDER']}; }}\n"
        f"table.data-table td {{ padding: 8px 10px; border: 1px solid {p['BORDER']}; "
        f"vertical-align: top; }}\n"
        f"table.data-table tr.alt td {{ background-color: {p['SURFACE_SUBTLE']}; }}\n"
        f"ul, ol {{ margin-top: 6px; margin-bottom: 13px; padding-left: 24px; }}\n"
        f"li {{ margin-bottom: 6px; }}\n"
        f".tg-icon {{ vertical-align: middle; }}\n"
        f".math {{ font-family: 'Cambria Math', 'Segoe UI Symbol', 'DejaVu Serif', Georgia, serif; }}\n"
        f".math-block {{ background-color: {p['SURFACE_SUBTLE']}; "
        f"border: 1px solid {p['BORDER']}; padding: 12px 16px; margin: 16px 0; "
        f"text-align: center; font-size: 11pt; "
        f"font-family: 'Cambria Math', 'Segoe UI Symbol', 'DejaVu Serif', Georgia, serif; }}\n"
        f".manual-figure {{ text-align: center; margin: 18px 0; padding: 12px; "
        f"background-color: {p['SURFACE']}; border: 1px solid {p['BORDER']}; }}\n"
        f".figcaption {{ color: {p['FG_SECONDARY']}; font-size: 9.2pt; "
        f"font-style: italic; margin-top: 8px; }}\n"
    )


def _build_standalone_css(theme: str) -> str:
    """Build standalone browser HTML5 CSS with sidebar TOC and book-grade ``@media print`` rules."""
    p = PALETTES[theme]
    lp = PALETTES["light"]
    return (
        f"* {{ box-sizing: border-box; }}\n"
        f"html {{ scroll-behavior: smooth; }}\n"
        f"body {{ margin: 0; background-color: {p['BG']}; color: {p['FG']}; "
        f"font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif; "
        f"font-size: 15px; line-height: 1.72; }}\n"
        f".manual-shell {{ display: flex; min-height: 100vh; }}\n"
        f".toc-sidebar {{ width: 310px; flex-shrink: 0; position: sticky; top: 0; "
        f"height: 100vh; overflow-y: auto; padding: 24px 16px; "
        f"background-color: {p['SURFACE']}; border-right: 1px solid {p['BORDER']}; }}\n"
        f".toc-title {{ font-size: 12.5px; font-weight: 700; text-transform: uppercase; "
        f"letter-spacing: 0.06em; color: {p['FG_SECONDARY']}; margin: 0 0 14px 6px; }}\n"
        f".toc-list {{ list-style: none; padding: 0; margin: 0; }}\n"
        f".toc-item-h2 {{ margin: 10px 0 2px 0; font-weight: 700; font-size: 13.5px; }}\n"
        f".toc-item-h3 {{ margin: 2px 0 2px 12px; font-size: 12.3px; font-weight: 400; }}\n"
        f".toc-sidebar a {{ color: {p['FG']}; text-decoration: none; display: block; "
        f"padding: 4px 8px; border-radius: 4px; border-left: 3px solid transparent; "
        f"transition: background-color 0.15s ease, color 0.15s ease; }}\n"
        f".toc-item-h3 a {{ color: {p['FG_SECONDARY']}; padding: 3px 8px; }}\n"
        f".toc-sidebar a:hover {{ background-color: {p['SURFACE_HOVER']}; color: {p['ACCENT']}; }}\n"
        f".toc-sidebar a.toc-active {{ background-color: {p['ACCENT_SUBTLE']}; "
        f"color: {p['ACCENT']}; border-left-color: {p['ACCENT']}; font-weight: 600; }}\n"
        f".manual-content {{ flex: 1; max-width: 880px; margin: 0 auto; "
        f"padding: 36px 52px 72px 52px; background-color: {p['SURFACE_ELEVATED']}; }}\n"
        f".manual-hero {{ text-align: center; background-color: {p['SURFACE']}; "
        f"border: 1px solid {p['BORDER']}; border-radius: 8px; padding: 28px 26px 24px 26px; "
        f"margin-bottom: 28px; }}\n"
        f".hero-logo-wrap {{ margin-bottom: 12px; }}\n"
        f".manual-brand-logo {{ max-width: 260px; height: auto; display: inline-block; }}\n"
        f"h1.hero-title {{ color: {p['ACCENT']}; font-size: 28px; margin: 4px 0 6px 0; "
        f"padding: 0; border: none; }}\n"
        f".hero-subtitle {{ color: {p['FG_SECONDARY']}; font-size: 14.5px; margin-bottom: 14px; }}\n"
        f".hero-version-badge {{ display: inline-block; background-color: {p['MODE_BANKING_BG']}; "
        f"color: {p['MODE_BANKING_FG']}; border: 1px solid {p['MODE_BANKING_BORDER']}; "
        f"border-radius: 999px; font-size: 12.5px; font-weight: 600; padding: 4px 14px; }}\n"
        f"h1 {{ color: {p['ACCENT']}; font-size: 26px; margin-top: 0; margin-bottom: 16px; "
        f"padding-bottom: 10px; border-bottom: 2px solid {p['BORDER']}; }}\n"
        f"h2 {{ color: {p['ACCENT']}; font-size: 21px; margin-top: 44px; margin-bottom: 16px; "
        f"padding-bottom: 8px; border-bottom: 1px solid {p['BORDER']}; }}\n"
        f"h3 {{ color: {p['FG']}; font-size: 16.5px; margin-top: 28px; margin-bottom: 10px; }}\n"
        f"h4 {{ color: {p['FG_SECONDARY']}; font-size: 14.5px; margin-top: 20px; margin-bottom: 8px; }}\n"
        f"p {{ margin: 0 0 14px 0; }}\n"
        f"ul, ol {{ margin: 0 0 16px 0; padding-left: 24px; }}\n"
        f"li {{ margin-bottom: 7px; }}\n"
        f"a {{ color: {p['ACCENT']}; text-decoration: none; }}\n"
        f"a:hover {{ text-decoration: underline; }}\n"
        f"hr {{ border: none; border-top: 1px solid {p['BORDER']}; margin: 28px 0; }}\n"
        f"blockquote.callout {{ margin: 20px 0; padding: 16px 20px; "
        f"border-radius: 0 6px 6px 0; border: 1px solid {p['BORDER']}; }}\n"
        f"blockquote.callout p:last-child, blockquote.callout ul:last-child {{ margin-bottom: 0; }}\n"
        f"blockquote.callout-info {{ background-color: {p['ACCENT_SUBTLE']}; "
        f"border-left: 4px solid {p['ACCENT']}; }}\n"
        f"blockquote.callout-warn {{ background-color: {p['STATUS_WARN_BG']}; "
        f"border-left: 4px solid {p['STATUS_WARN']}; }}\n"
        f"blockquote.callout-tip {{ background-color: {p['STATUS_OK_BG']}; "
        f"border-left: 4px solid {p['STATUS_OK']}; }}\n"
        f"code {{ background-color: {p['SURFACE_SUBTLE']}; color: {p['FG']}; "
        f"font-family: 'Consolas', 'SFMono-Regular', Menlo, monospace; font-size: 0.9em; "
        f"padding: 1px 5px; border-radius: 3px; }}\n"
        f".badge-banking {{ display: inline-block; background-color: {p['MODE_BANKING_BG']}; "
        f"color: {p['MODE_BANKING_FG']}; border: 1px solid {p['MODE_BANKING_BORDER']}; "
        f"border-radius: 4px; font-family: 'Consolas', monospace; font-size: 0.85em; "
        f"font-weight: 700; padding: 0 6px; }}\n"
        f".badge-research {{ display: inline-block; background-color: {p['MODE_RESEARCH_BG']}; "
        f"color: {p['MODE_RESEARCH_FG']}; border: 1px solid {p['MODE_RESEARCH_BORDER']}; "
        f"border-radius: 4px; font-family: 'Consolas', monospace; font-size: 0.85em; "
        f"font-weight: 700; padding: 0 6px; }}\n"
        f".badge-ok {{ display: inline-block; background-color: {p['STATUS_OK_BG']}; "
        f"color: {p['STATUS_OK']}; border-radius: 4px; font-weight: 700; padding: 0 6px; }}\n"
        f".badge-warn {{ display: inline-block; background-color: {p['STATUS_WARN_BG']}; "
        f"color: {p['STATUS_WARN_FG']}; border-radius: 4px; font-weight: 700; padding: 0 6px; }}\n"
        f".badge-crit {{ display: inline-block; background-color: {p['STATUS_CRIT_BG']}; "
        f"color: {p['STATUS_CRIT']}; border-radius: 4px; font-weight: 700; padding: 0 6px; }}\n"
        f"pre {{ background-color: {p['SURFACE']}; border: 1px solid {p['BORDER']}; "
        f"border-radius: 6px; padding: 14px 18px; margin: 18px 0; overflow-x: auto; "
        f"font-family: 'Consolas', 'SFMono-Regular', Menlo, monospace; font-size: 13px; "
        f"line-height: 1.55; }}\n"
        f"pre code {{ background-color: transparent; padding: 0; }}\n"
        f"table.data-table {{ border-collapse: collapse; width: 100%; margin: 20px 0; "
        f"font-size: 14px; }}\n"
        f"table.data-table th {{ background-color: {p['SURFACE']}; color: {p['FG']}; "
        f"font-weight: 700; text-align: left; padding: 9px 12px; "
        f"border: 1px solid {p['BORDER']}; }}\n"
        f"table.data-table td {{ padding: 9px 12px; border: 1px solid {p['BORDER']}; "
        f"vertical-align: top; word-wrap: break-word; }}\n"
        f"table.data-table tr.alt td {{ background-color: {p['SURFACE_SUBTLE']}; }}\n"
        f".tg-icon {{ vertical-align: -2px; margin-right: 3px; }}\n"
        f".math {{ font-family: 'Cambria Math', 'STIX Two Math', Georgia, serif; }}\n"
        f".math-block {{ background-color: {p['SURFACE_SUBTLE']}; "
        f"border: 1px solid {p['BORDER']}; border-radius: 6px; padding: 14px 18px; "
        f"margin: 18px 0; text-align: center; font-size: 16px; "
        f"font-family: 'Cambria Math', 'STIX Two Math', Georgia, serif; }}\n"
        f".manual-figure {{ margin: 24px 0; padding: 14px; text-align: center; "
        f"background-color: {p['SURFACE']}; border: 1px solid {p['BORDER']}; border-radius: 6px; }}\n"
        f".manual-figure img {{ max-width: 100%; height: auto; border-radius: 4px; }}\n"
        f".manual-figure figcaption {{ margin-top: 10px; color: {p['FG_SECONDARY']}; "
        f"font-size: 13px; font-style: italic; }}\n"
        f"@media (max-width: 900px) {{\n"
        f"  .manual-shell {{ display: block; }}\n"
        f"  .toc-sidebar {{ position: static; width: 100%; height: auto; "
        f"border-right: none; border-bottom: 1px solid {p['BORDER']}; }}\n"
        f"  .manual-content {{ padding: 24px 20px 48px 20px; }}\n"
        f"}}\n"
        f"@page {{ size: A4; margin: 18mm 16mm 18mm 16mm; }}\n"
        f"@media print {{\n"
        f"  * {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}\n"
        f"  body {{ background-color: {lp['SURFACE_ELEVATED']}; color: {lp['FG']}; "
        f"font-size: 10.5pt; line-height: 1.56; }}\n"
        f"  .toc-sidebar {{ display: none !important; }}\n"
        f"  .manual-shell {{ display: block; }}\n"
        f"  .manual-content {{ max-width: none; padding: 0; margin: 0; "
        f"background-color: {lp['SURFACE_ELEVATED']}; }}\n"
        f"  .manual-hero {{ background-color: {lp['SURFACE']}; border-color: {lp['BORDER']}; "
        f"margin-bottom: 18px; padding: 18px 20px; }}\n"
        f"  h1, h2 {{ color: {lp['ACCENT']}; border-color: {lp['BORDER']}; }}\n"
        f"  h2 {{ break-before: page; page-break-before: always; margin-top: 0; }}\n"
        f"  h2#sec-1 {{ break-before: auto; page-break-before: auto; margin-top: 18px; }}\n"
        f"  h1, h2, h3, h4 {{ break-after: avoid; page-break-after: avoid; }}\n"
        f"  .manual-figure, blockquote.callout, pre, .math-block, tr "
        f"{{ break-inside: avoid; page-break-inside: avoid; }}\n"
        f"  thead {{ display: table-header-group; }}\n"
        f"  .manual-figure img {{ max-height: 185mm; width: auto; max-width: 100%; }}\n"
        f"  table.data-table th {{ background-color: {lp['SURFACE']}; color: {lp['FG']}; border-color: {lp['BORDER']}; }}\n"
        f"  table.data-table td {{ border-color: {lp['BORDER']}; }}\n"
        f"  table.data-table tr.alt td {{ background-color: {lp['SURFACE_SUBTLE']}; }}\n"
        f"  blockquote.callout-info {{ background-color: {lp['ACCENT_SUBTLE']}; border-color: {lp['BORDER']}; border-left-color: {lp['ACCENT']}; }}\n"
        f"  blockquote.callout-warn {{ background-color: {lp['STATUS_WARN_BG']}; border-color: {lp['BORDER']}; border-left-color: {lp['STATUS_WARN']}; }}\n"
        f"  blockquote.callout-tip {{ background-color: {lp['STATUS_OK_BG']}; border-color: {lp['BORDER']}; border-left-color: {lp['STATUS_OK']}; }}\n"
        f"  pre, .manual-figure {{ background-color: {lp['SURFACE']}; border-color: {lp['BORDER']}; }}\n"
        f"  .math-block {{ background-color: {lp['SURFACE_SUBTLE']}; border-color: {lp['BORDER']}; }}\n"
        f"  code {{ background-color: {lp['SURFACE_SUBTLE']}; color: {lp['FG']}; }}\n"
        f"  .manual-figure figcaption {{ color: {lp['FG_SECONDARY']}; }}\n"
        f"}}\n"
    )


def _strip_github_top_chrome(raw_md: str) -> str:
    """Remove top GitHub-only <p align='center'> logo/nav blocks and duplicate H1 title."""
    cleaned = raw_md.replace("\r\n", "\n").lstrip("\n")
    # Strip any leading <p align="center">...</p> blocks (logo + nav links) and leading H1.
    while True:
        prev = cleaned
        cleaned = _TOP_CENTER_BLOCK_RE.sub("", cleaned, count=1).lstrip("\n")
        if cleaned.startswith("# "):
            cleaned = _LEADING_H1_RE.sub("", cleaned, count=1).lstrip("\n")
        if cleaned == prev:
            break
    return cleaned


def render_manual_html(
    lang: str = "en",
    theme: str = "light",
    *,
    standalone: bool = False,
    markdown_text: str | None = None,
    base_dir: Path | None = None,
    content_width_px: int | None = None,
) -> RenderedManual:
    """Compile the bilingual TreeGov User Manual into HTML5 (DEC-90 §50.3: zero scripts in Qt; 1 offline Scroll-Spy script in standalone)."""
    norm_lang = _normalize_lang(lang)
    norm_theme = _normalize_theme(theme)
    source_path = resolve_manual_source(norm_lang)
    raw_md = (
        markdown_text
        if markdown_text is not None
        else source_path.read_text(encoding="utf-8")
    )
    asset_dir = base_dir if base_dir is not None else source_path.parent

    cleaned_md = _strip_github_top_chrome(raw_md)
    hero_html = _build_brand_hero(norm_lang, norm_theme, standalone=standalone)

    toc: list[TocEntry] = []
    counters = [0, 0, 0]
    body_html = _render_blocks(
        cleaned_md.split("\n"),
        asset_dir,
        theme=norm_theme,
        standalone=standalone,
        content_width_px=content_width_px,
        toc=toc,
        counters=counters,
    )

    page_title = (
        "Manual de Usuario de TreeGov" if norm_lang == "es" else "TreeGov User Manual"
    )
    if standalone:
        toc_heading = "Contenido" if norm_lang == "es" else "Contents"
        toc_items = "".join(
            f'<li class="toc-item-h{entry.level}">'
            f'<a href="#{entry.anchor_id}">{html.escape(entry.title, quote=False)}</a></li>'
            for entry in toc
        )
        scroll_spy_js = (
            "<script>\n"
            "(function() {\n"
            "  var headings = Array.prototype.slice.call(document.querySelectorAll('main h2[id], main h3[id]'));\n"
            "  var links = Array.prototype.slice.call(document.querySelectorAll('.toc-sidebar a[href^=\"#\"]'));\n"
            "  if (!headings.length || !links.length) return;\n"
            "  var linkById = {};\n"
            "  links.forEach(function(a) { linkById[a.getAttribute('href').slice(1)] = a; });\n"
            "  var activeId = '';\n"
            "  function setActive(id) {\n"
            "    if (!id || id === activeId) return;\n"
            "    activeId = id;\n"
            "    links.forEach(function(a) { a.classList.remove('toc-active'); });\n"
            "    var el = linkById[id];\n"
            "    if (el) { el.classList.add('toc-active'); el.scrollIntoView({ block: 'nearest' }); }\n"
            "  }\n"
            "  if ('IntersectionObserver' in window) {\n"
            "    var visible = new Set();\n"
            "    var io = new IntersectionObserver(function(entries) {\n"
            "      entries.forEach(function(e) {\n"
            "        if (e.isIntersecting) visible.add(e.target.id); else visible.delete(e.target.id);\n"
            "      });\n"
            "      for (var i = 0; i < headings.length; i++) {\n"
            "        if (visible.has(headings[i].id)) { setActive(headings[i].id); return; }\n"
            "      }\n"
            "    }, { rootMargin: '-8% 0px -72% 0px', threshold: 0 });\n"
            "    headings.forEach(function(h) { io.observe(h); });\n"
            "  }\n"
            "  window.addEventListener('scroll', function() {\n"
            "    var cur = headings[0].id;\n"
            "    for (var i = 0; i < headings.length; i++) {\n"
            "      if (headings[i].getBoundingClientRect().top <= 120) cur = headings[i].id; else break;\n"
            "    }\n"
            "    setActive(cur);\n"
            "  }, { passive: true });\n"
            "  setActive(headings[0].id);\n"
            "})();\n"
            "</script>\n"
        )
        css = _build_standalone_css(norm_theme)
        doc_html = (
            f"<!DOCTYPE html>\n"
            f'<html lang="{norm_lang}">\n'
            f"<head>\n"
            f'<meta charset="utf-8"/>\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"/>\n'
            f"<title>{html.escape(page_title, quote=False)}</title>\n"
            f"<style>\n{css}</style>\n"
            f"</head>\n"
            f"<body>\n"
            f'<div class="manual-shell">\n'
            f'<nav class="toc-sidebar" aria-label="{html.escape(toc_heading, quote=True)}">\n'
            f'<div class="toc-title">{html.escape(toc_heading, quote=False)}</div>\n'
            f'<ul class="toc-list">{toc_items}</ul>\n'
            f"</nav>\n"
            f'<main class="manual-content">\n'
            f"{hero_html}"
            f"{body_html}\n"
            f"</main>\n"
            f"</div>\n"
            f"{scroll_spy_js}"
            f"</body>\n"
            f"</html>\n"
        )
    else:
        css = _build_inapp_css(norm_theme)
        doc_html = (
            f"<!DOCTYPE html>\n"
            f'<html lang="{norm_lang}">\n'
            f"<head>\n"
            f'<meta charset="utf-8"/>\n'
            f"<title>{html.escape(page_title, quote=False)}</title>\n"
            f"<style>\n{css}</style>\n"
            f"</head>\n"
            f"<body>\n"
            f"{hero_html}"
            f"{body_html}\n"
            f"</body>\n"
            f"</html>\n"
        )

    return RenderedManual(
        html=doc_html,
        toc=tuple(toc),
        source_path=source_path,
        language=norm_lang,
        theme=norm_theme,
    )


def export_offline_browser_html(
    lang: str = "en",
    theme: str = "light",
    *,
    output_dir: Path | None = None,
) -> Path:
    """Compile and atomically write the standalone offline HTML5 manual (1 self-contained Scroll-Spy script, zero network calls; DEC-90 §50.3)."""
    norm_lang = _normalize_lang(lang)
    rendered = render_manual_html(lang=norm_lang, theme=theme, standalone=True)
    target_dir = (
        output_dir
        if output_dir is not None
        else Path(tempfile.gettempdir()) / "treegov_manual"
    )
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = target_dir / f"treegov_user_manual_{norm_lang}.html"
    tmp_path = target_dir / f".{out_path.name}.{os.getpid()}.tmp"
    try:
        tmp_path.write_bytes(rendered.html.encode("utf-8"))
        os.replace(tmp_path, out_path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
    return out_path


# =========================================================================
# Interactive Non-Modal Embedded User Manual Dialog
# =========================================================================


class _ManualTextBrowser(QTextBrowser):
    """QTextBrowser that scales wide local manual screenshots cleanly to viewport width."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image_cache: dict[tuple[str, int], QImage] = {}
        self._max_content_width: int = 760

    def set_max_content_width(self, width_px: int) -> None:
        clamped = max(480, int(width_px))
        if clamped != self._max_content_width:
            self._max_content_width = clamped
            self._image_cache.clear()

    def clear_image_cache(self) -> None:
        self._image_cache.clear()

    def loadResource(self, resource_type: int, url: QUrl) -> Any:
        if resource_type == int(QTextDocument.ResourceType.ImageResource) and url.isLocalFile():
            local_path = url.toLocalFile()
            max_w = self._max_content_width
            cache_key = (local_path, max_w)
            cached = self._image_cache.get(cache_key)
            if cached is not None:
                return cached
            img = QImage(local_path)
            if not img.isNull():
                if img.width() > max_w:
                    img = img.scaledToWidth(
                        max_w, Qt.TransformationMode.SmoothTransformation
                    )
                self._image_cache[cache_key] = img
                return img
        return super().loadResource(resource_type, url)


class UserManualDialog(QDialog):
    """Non-modal offline bilingual User Manual viewer with TOC, live search, and browser export."""

    def __init__(
        self,
        *,
        theme: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = _normalize_theme(theme)
        self._bus_connected: bool = False
        self._current_anchor: str = "sec-top"
        self._rendered: RenderedManual | None = None
        self._last_match_count: int = 0
        self._last_content_width_px: int = 760
        self._toc_items_by_anchor: dict[str, QTreeWidgetItem] = {}
        self._anchor_positions: list[tuple[float, str]] = []
        self._syncing_from_toc: bool = False

        self.setObjectName("userManualDialog")
        self.setModal(False)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1180, 780)
        self.setMinimumSize(860, 560)
        self.setWindowIcon(load_brand_icon(theme=self._theme))

        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(75)
        self._resize_timer.timeout.connect(self._on_debounced_resize)

        self._scroll_spy_timer = QTimer(self)
        self._scroll_spy_timer.setSingleShot(True)
        self._scroll_spy_timer.setInterval(60)
        self._scroll_spy_timer.timeout.connect(self._sync_toc_from_scroll)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # Top toolbar strip: search + prev/next + count + Open in Browser.
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(6)

        self._search_edit = QLineEdit(self)
        self._search_edit.setObjectName("manualSearchEdit")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.setMinimumWidth(260)
        self._search_edit.textChanged.connect(self._on_search_text_changed)
        self._search_edit.returnPressed.connect(self.find_next)
        toolbar.addWidget(self._search_edit, 1)

        self._btn_prev = QPushButton(self)
        self._btn_prev.setObjectName("btnManualSearchPrev")
        self._btn_prev.clicked.connect(self.find_previous)
        toolbar.addWidget(self._btn_prev)

        self._btn_next = QPushButton(self)
        self._btn_next.setObjectName("btnManualSearchNext")
        self._btn_next.clicked.connect(self.find_next)
        toolbar.addWidget(self._btn_next)

        self._lbl_match_count = QLabel(self)
        self._lbl_match_count.setObjectName("lblManualSearchCount")
        self._lbl_match_count.setProperty("role", "secondary")
        self._lbl_match_count.setMinimumWidth(110)
        toolbar.addWidget(self._lbl_match_count)

        toolbar.addSpacing(12)

        self._btn_open_browser = QPushButton(self)
        self._btn_open_browser.setObjectName("btnManualOpenBrowser")
        self._btn_open_browser.clicked.connect(self.open_in_browser)
        toolbar.addWidget(self._btn_open_browser)

        root.addLayout(toolbar)

        # Main horizontal splitter: left TOC tree (~310px) + right manual browser.
        self._splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._splitter.setObjectName("manualSplitter")
        self._splitter.splitterMoved.connect(self._schedule_resize_reflow)

        self._toc_tree = QTreeWidget(self._splitter)
        self._toc_tree.setObjectName("manualTocTree")
        self._toc_tree.setColumnCount(1)
        self._toc_tree.setIndentation(14)
        self._toc_tree.setWordWrap(True)
        self._toc_tree.setMinimumWidth(240)
        self._toc_tree.itemClicked.connect(self._on_toc_item_clicked)
        self._splitter.addWidget(self._toc_tree)

        self._browser = _ManualTextBrowser(self._splitter)
        self._browser.setObjectName("manualBrowser")
        self._browser.setReadOnly(True)
        self._browser.setOpenExternalLinks(False)
        self._browser.setOpenLinks(False)
        self._browser.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
        self._browser.anchorClicked.connect(self._on_anchor_clicked)
        vbar = self._browser.verticalScrollBar()
        if vbar is not None:
            vbar.valueChanged.connect(self._on_browser_scrolled)
        self._splitter.addWidget(self._browser)

        self._splitter.setSizes([310, 870])
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        root.addWidget(self._splitter, 1)

        self._apply_toolbar_icons()
        language_bus.language_changed.connect(self._on_language_changed)
        self._bus_connected = True
        self.retranslate_ui()

    # --- Public accessors & actions -----------------------------------------

    @property
    def current_theme(self) -> str:
        return self._theme

    @property
    def rendered_manual(self) -> RenderedManual | None:
        return self._rendered

    @property
    def toc_tree(self) -> QTreeWidget:
        return self._toc_tree

    @property
    def browser(self) -> QTextBrowser:
        return self._browser

    @property
    def last_match_count(self) -> int:
        return self._last_match_count

    def _compute_content_width_px(self) -> int:
        vp_w = self._browser.viewport().width()
        if vp_w < 300:
            vp_w = max(600, self.width() - 340)
        return max(460, vp_w - 84)

    def _apply_toolbar_icons(self) -> None:
        self._btn_prev.setIcon(load_icon("move-one-left", theme=self._theme))
        self._btn_next.setIcon(load_icon("move-one-right", theme=self._theme))
        self._btn_open_browser.setIcon(load_icon("export", theme=self._theme))

    def scroll_to_anchor(self, anchor_id: str) -> None:
        """Scroll the viewer cleanly to ``anchor_id`` and sync TOC highlight."""
        if not anchor_id:
            return
        self._current_anchor = anchor_id
        self._syncing_from_toc = True
        try:
            self._browser.scrollToAnchor(anchor_id)
            self._highlight_toc_anchor(anchor_id, expand_active=True)
        finally:
            QTimer.singleShot(120, self._release_toc_sync_guard)

    def search(self, query: str) -> int:
        """Set search text, highlight the first match, and return total match count."""
        self._search_edit.setText(query)
        return self._last_match_count

    def find_next(self) -> bool:
        """Jump to the next occurrence of the search term, wrapping cleanly."""
        query = self._search_edit.text().strip()
        if not query:
            return False
        if self._browser.find(query):
            return True
        cursor = self._browser.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        self._browser.setTextCursor(cursor)
        return self._browser.find(query)

    def find_previous(self) -> bool:
        """Jump to the previous occurrence of the search term, wrapping cleanly."""
        query = self._search_edit.text().strip()
        if not query:
            return False
        flags = QTextDocument.FindFlag.FindBackward
        if self._browser.find(query, flags):
            return True
        cursor = self._browser.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._browser.setTextCursor(cursor)
        return self._browser.find(query, flags)

    def open_in_browser(self) -> Path | None:
        """Export standalone offline HTML5 manual (DEC-90 §50.3) and open it in the default browser."""
        try:
            out_path = export_offline_browser_html(
                lang=get_language(),
                theme=self._theme,
            )
        except OSError as exc:
            show_info_message(
                self,
                tr("dec87_manual_browser_fallback_title"),
                tr("dec87_manual_browser_fallback_body").format(path=str(exc)),
            )
            return None
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(out_path)))
        if not opened:
            show_info_message(
                self,
                tr("dec87_manual_browser_fallback_title"),
                tr("dec87_manual_browser_fallback_body").format(path=str(out_path)),
            )
        return out_path

    def retheme(self, theme: str) -> None:
        """Regenerate manual CSS, brand logo, and icons from ``PALETTES[theme]``."""
        if theme not in available_themes():
            raise ValueError(
                f"Unknown theme: {theme!r} (available: {available_themes()})"
            )
        self._theme = theme
        self.setWindowIcon(load_brand_icon(theme=theme))
        self._apply_toolbar_icons()
        self._reload_manual(preserve_anchor=True)

    def retranslate_ui(self) -> None:
        """Synchronize captions, TOC, and manual content with the active language."""
        self.setWindowTitle(tr("dec87_manual_title"))
        self._search_edit.setPlaceholderText(tr("dec87_manual_search_placeholder"))
        self._btn_prev.setText(tr("dec87_manual_btn_prev"))
        self._btn_next.setText(tr("dec87_manual_btn_next"))
        self._btn_open_browser.setText(tr("dec87_manual_btn_open_browser"))
        self._toc_tree.setHeaderLabel(tr("dec87_manual_toc_header"))
        self._reload_manual(preserve_anchor=True)
        self._update_match_counter(self._search_edit.text().strip())

    # --- Internal slots & lifecycle -----------------------------------------

    def _reload_manual(
        self,
        *,
        preserve_anchor: bool,
        preserve_scroll_ratio: float | None = None,
    ) -> None:
        target_anchor = self._current_anchor if preserve_anchor else "sec-top"
        content_w = self._compute_content_width_px()
        self._last_content_width_px = content_w
        self._browser.set_max_content_width(content_w)
        self._browser.clear_image_cache()
        rendered = render_manual_html(
            lang=get_language(),
            theme=self._theme,
            standalone=False,
            content_width_px=content_w,
        )
        self._rendered = rendered
        self._anchor_positions.clear()
        self._browser.setHtml(rendered.html)
        self._populate_toc(rendered.toc)
        if preserve_scroll_ratio is not None:
            vbar = self._browser.verticalScrollBar()
            if vbar is not None and vbar.maximum() > 0:
                vbar.setValue(int(round(preserve_scroll_ratio * vbar.maximum())))
        elif target_anchor and target_anchor != "sec-top":
            self._browser.scrollToAnchor(target_anchor)
            self._highlight_toc_anchor(target_anchor, expand_active=True)

    def _schedule_resize_reflow(self, *_args: object) -> None:
        self._resize_timer.start()

    def _on_debounced_resize(self) -> None:
        new_w = self._compute_content_width_px()
        if abs(new_w - self._last_content_width_px) < 12:
            return
        vbar = self._browser.verticalScrollBar()
        ratio: float | None = None
        if vbar is not None and vbar.maximum() > 0:
            ratio = vbar.value() / float(vbar.maximum())
        self._reload_manual(preserve_anchor=False, preserve_scroll_ratio=ratio)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._schedule_resize_reflow()

    def _populate_toc(self, entries: tuple[TocEntry, ...]) -> None:
        self._toc_tree.clear()
        self._toc_items_by_anchor.clear()
        palette = PALETTES[self._theme]
        h2_brush = QBrush(QColor(palette["ACCENT"]))
        h3_brush = QBrush(QColor(palette["FG_SECONDARY"]))
        current_h2: QTreeWidgetItem | None = None
        for entry in entries:
            item = QTreeWidgetItem([entry.title])
            item.setData(0, Qt.ItemDataRole.UserRole, entry.anchor_id)
            item.setToolTip(0, entry.title)
            self._toc_items_by_anchor[entry.anchor_id] = item
            if entry.level == 2 or current_h2 is None:
                font = item.font(0)
                font.setBold(True)
                item.setFont(0, font)
                item.setForeground(0, h2_brush)
                self._toc_tree.addTopLevelItem(item)
                current_h2 = item
            else:
                item.setForeground(0, h3_brush)
                current_h2.addChild(item)
        self._toc_tree.collapseAll()

    def _release_toc_sync_guard(self) -> None:
        self._syncing_from_toc = False

    def _highlight_toc_anchor(
        self, anchor_id: str, *, expand_active: bool = True
    ) -> None:
        item = self._toc_items_by_anchor.get(anchor_id)
        if item is None:
            return
        top_parent = item.parent() if item.parent() is not None else item
        was_blocked = self._toc_tree.blockSignals(True)
        try:
            if expand_active:
                for idx in range(self._toc_tree.topLevelItemCount()):
                    top = self._toc_tree.topLevelItem(idx)
                    if top is not None:
                        top.setExpanded(top is top_parent)
            self._toc_tree.setCurrentItem(item)
            self._toc_tree.scrollToItem(
                item, QAbstractItemView.ScrollHint.EnsureVisible
            )
        finally:
            self._toc_tree.blockSignals(was_blocked)

    def _rebuild_anchor_positions(self) -> None:
        doc = self._browser.document()
        layout = doc.documentLayout()
        positions: list[tuple[float, str]] = []
        seen: set[str] = set()
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid():
                    for name in frag.charFormat().anchorNames():
                        if name in self._toc_items_by_anchor and name not in seen:
                            y_top = layout.blockBoundingRect(block).top()
                            positions.append((float(y_top), name))
                            seen.add(name)
                it += 1
            block = block.next()
        positions.sort(key=lambda pair: pair[0])
        self._anchor_positions = positions

    def _on_browser_scrolled(self, _value: int) -> None:
        if self._syncing_from_toc:
            return
        self._scroll_spy_timer.start()

    def _sync_toc_from_scroll(self) -> None:
        if self._syncing_from_toc or not self._toc_items_by_anchor:
            return
        if not self._anchor_positions:
            self._rebuild_anchor_positions()
        if not self._anchor_positions:
            return
        vbar = self._browser.verticalScrollBar()
        if vbar is None:
            return
        scroll_y = float(vbar.value()) + 28.0
        active_anchor = self._anchor_positions[0][1]
        for y_top, anchor_id in self._anchor_positions:
            if y_top <= scroll_y:
                active_anchor = anchor_id
            else:
                break
        if active_anchor != self._current_anchor:
            self._current_anchor = active_anchor
            self._highlight_toc_anchor(active_anchor, expand_active=True)

    def _on_toc_item_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        anchor = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(anchor, str) and anchor:
            self.scroll_to_anchor(anchor)

    def _on_anchor_clicked(self, url: QUrl) -> None:
        scheme = url.scheme().lower()
        if scheme in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return
        fragment = url.fragment()
        if fragment and (not url.path() or url.path().endswith(".md")):
            self.scroll_to_anchor(fragment)
            return
        rel_name = Path(url.path()).name
        if rel_name.lower().endswith(".md"):
            sibling = _REPO_DOCS_DIR / rel_name
            if sibling.is_file():
                opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(sibling)))
                if not opened:
                    show_info_message(
                        self,
                        tr("dec87_manual_browser_fallback_title"),
                        tr("dec87_manual_browser_fallback_body").format(
                            path=str(sibling)
                        ),
                    )
                return
            show_info_message(
                self,
                tr("dec87_manual_title"),
                tr("dec87_manual_doc_link_notice").format(name=rel_name),
            )

    def _update_match_counter(self, query: str) -> None:
        if not query:
            self._last_match_count = 0
            self._lbl_match_count.setText("")
            self._btn_prev.setEnabled(False)
            self._btn_next.setEnabled(False)
            return
        plain = self._browser.toPlainText().casefold()
        count = plain.count(query.casefold())
        self._last_match_count = count
        self._btn_prev.setEnabled(count > 0)
        self._btn_next.setEnabled(count > 0)
        if count == 0:
            self._lbl_match_count.setText(tr("dec87_manual_matches_none"))
        else:
            self._lbl_match_count.setText(
                tr("dec87_manual_matches_fmt").format(n=count)
            )

    def _on_search_text_changed(self, text: str) -> None:
        query = text.strip()
        self._update_match_counter(query)
        if not query:
            cursor = self._browser.textCursor()
            cursor.clearSelection()
            self._browser.setTextCursor(cursor)
            return
        cursor = self._browser.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        self._browser.setTextCursor(cursor)
        self._browser.find(query)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_F and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self._search_edit.setFocus()
            self._search_edit.selectAll()
            event.accept()
            return
        super().keyPressEvent(event)

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def _detach_bus(self) -> None:
        self._resize_timer.stop()
        self._scroll_spy_timer.stop()
        if self._bus_connected:
            disconnect_language_bus(self._on_language_changed)
            self._bus_connected = False

    def done(self, result: int) -> None:
        self._detach_bus()
        super().done(result)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._detach_bus()
        super().closeEvent(event)
