"""Safe atomic export utilities for the 7 File > Export destinations (Layer L2).

Architectural contract (docs/8.0.d §6, DEC-28, REM-04, REM-05, REM-10, MAY-01):
- Pure Layer L2 module: zero treegov.core, numpy, pandas, or scipy imports.
- Atomic write via temporary file + ``os.replace`` in UTF-8 without BOM (LF).
- Locale-independent dot decimals (``REM-05``) and ISO-8601 UTC timestamps.
- Spreadsheet formula injection protection via ``sanitize_spreadsheet_cell``.
- HTML5 exports enforce ``<!DOCTYPE html>``, ``<meta charset="utf-8">``,
  ``html.escape(..., quote=True)`` on all dynamic fields, ``id="node-{id}"``,
  and zero ``<script>`` tags (REM-10).
- Self-contained CSS inside exported HTML5 templates follows 3.11 §2.1.1(d).
"""

from __future__ import annotations

import csv
import html
import io
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import QWidget

from treegov.gui.clipboard_utils import (
    _escape_tsv_delimiters,
    sanitize_spreadsheet_cell,
)
from treegov.gui.i18n import tr, tr_term
from treegov.gui.rules_panel import RulesExportPackager
from treegov.gui.summary_panel import format_summary_markdown
from treegov.gui.view_models import (
    GainsRisksSnapshotDTO,
    GovernanceStamp,
    RulesViewDTO,
    SummaryDTO,
    TreeViewSnapshot,
)

__all__ = [
    "export_gains_chart",
    "export_gains_table",
    "export_model_artifact",
    "export_risk_table",
    "export_rules_file",
    "export_summary_file",
    "export_tree_html5",
]

_HTML_CSS = (
    "body{font-family:Segoe UI,Inter,Arial,sans-serif;margin:24px;color:#202124;background:#ffffff;}"
    "h1{color:#1A73E8;font-size:20px;margin-bottom:6px;}"
    ".meta{font-size:12px;color:#5F6368;margin-bottom:16px;padding:8px 12px;border:1px solid #DADCE0;border-radius:4px;}"
    ".custom-warn{background:#FEF3C7;color:#92400E;border:1px solid #F59E0B;padding:8px 12px;border-radius:4px;margin-bottom:12px;font-weight:600;}"
    "table{border-collapse:collapse;width:100%;font-size:13px;margin-bottom:16px;}"
    "th,td{border:1px solid #DADCE0;padding:6px 8px;text-align:left;}"
    "th{background:#F8F9FA;font-weight:600;}"
)


def _atomic_write_text(path: str | Path, content: str) -> Path:
    """Write UTF-8 text (no BOM, LF) atomically via temp file + os.replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(normalized)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return target


def _atomic_write_bytes(path: str | Path, payload: bytes) -> Path:
    """Write binary payload atomically via temp file + os.replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return target


def _esc(val: object) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _fmt_cell(val: object) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, float):
        return str(val)
    return sanitize_spreadsheet_cell(str(val))


def _stamp_html_block(stamp: GovernanceStamp) -> str:
    parts = [
        f"<div class='meta'><b>Governance:</b> {_esc(stamp.canonical_label)} · "
        f"<b>Fingerprint:</b> <code>{_esc(stamp.params_fingerprint)}</code> · "
        f"<b>UTC:</b> <code>{_esc(stamp.utc_timestamp)}</code></div>"
    ]
    if stamp.governance_mode == "CUSTOM":
        inv = ", ".join(stamp.relaxed_invariants) or "custom_parameters"
        parts.append(
            f"<div class='custom-warn'>WARNING: CUSTOM — Non-regulatory "
            f"(relaxed invariants: {_esc(inv)})</div>"
        )
    return "\n".join(parts)


def _sanitize_header_comment(text: str) -> str:
    """Keep # Governance comment strictly on one physical line (T9-02)."""
    return text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def _render_delimited(
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    stamp: GovernanceStamp,
    *,
    delimiter: str,
) -> str:
    buf = io.StringIO()
    gov_line = _sanitize_header_comment(
        f"# Governance: {stamp.canonical_label} | "
        f"Fingerprint: {stamp.params_fingerprint} | UTC: {stamp.utc_timestamp}"
    )
    buf.write(gov_line + "\n")
    is_tsv = delimiter == "\t"
    writer = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    if is_tsv:
        writer.writerow(
            [_escape_tsv_delimiters(sanitize_spreadsheet_cell(str(h))) for h in headers]
        )
        for row in rows:
            writer.writerow([_escape_tsv_delimiters(_fmt_cell(v)) for v in row])
    else:
        writer.writerow([sanitize_spreadsheet_cell(str(h)) for h in headers])
        for row in rows:
            writer.writerow([_fmt_cell(v) for v in row])
    return buf.getvalue()


def _render_html_table_doc(
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    stamp: GovernanceStamp,
) -> str:
    head_cells = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    body_rows = []
    for row in rows:
        cells = "".join(f"<td>{_esc(v)}</td>" for v in row)
        body_rows.append(f"<tr>{cells}</tr>")
    return (
        "<!DOCTYPE html>\n"
        "<html lang='en'>\n<head>\n<meta charset='utf-8'>\n"
        f"<title>{_esc(title)}</title>\n"
        f"<style>{_HTML_CSS}</style>\n</head>\n<body>\n"
        f"<h1>{_esc(title)}</h1>\n"
        f"{_stamp_html_block(stamp)}\n"
        f"<table><thead><tr>{head_cells}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody></table>\n"
        "</body>\n</html>\n"
    )


# ---------------------------------------------------------------------------
# 1. Model (XML/JSON)
# ---------------------------------------------------------------------------


def export_model_artifact(raw_payload: str, path: str | Path) -> Path:
    """Export serialized JSON/XML model payload atomically (UTF-8, no BOM)."""
    if not isinstance(raw_payload, str) or not raw_payload.strip():
        raise ValueError("raw_payload must be a non-empty JSON or XML string")
    return _atomic_write_text(path, raw_payload)


# ---------------------------------------------------------------------------
# 2. Tree (HTML5) — REM-10
# ---------------------------------------------------------------------------


def export_tree_html5(snapshot: TreeViewSnapshot, path: str | Path) -> Path:
    """Export TreeViewSnapshot as safe self-contained HTML5 (0 <script>)."""
    rows_html: list[str] = []
    for nd in snapshot.nodes:
        idx = (
            nd.target_class_index
            if 0 <= nd.target_class_index < len(nd.event_rates)
            else 0
        )
        rate = nd.event_rates[idx] if nd.event_rates else 0.0
        kind = "Leaf" if nd.is_leaf else f"Split: {nd.split_feature or ''}"
        rows_html.append(
            f"<tr id=\"node-{int(nd.node_id)}\">"
            f"<td>{_esc(nd.node_id)}</td>"
            f"<td>{_esc(nd.depth)}</td>"
            f"<td>{_esc(kind)}</td>"
            f"<td>{_esc(nd.edge_label_from_parent or 'Root')}</td>"
            f"<td>{_esc(nd.n)}</td>"
            f"<td>{nd.pct_total * 100.0:.2f}%</td>"
            f"<td>{rate * 100.0:.2f}%</td>"
            f"<td>{nd.gini_impurity:.4f}</td>"
            f"</tr>"
        )

    title = f"TreeGov Tree — {snapshot.tree_name} ({snapshot.method})"
    doc = (
        "<!DOCTYPE html>\n"
        "<html lang='en'>\n<head>\n<meta charset='utf-8'>\n"
        f"<title>{_esc(title)}</title>\n"
        f"<style>{_HTML_CSS}</style>\n</head>\n<body>\n"
        f"<h1>{_esc(title)}</h1>\n"
        f"{_stamp_html_block(snapshot.stamp)}\n"
        f"<p>Sample: <b>{_esc(snapshot.active_sample)}</b> · "
        f"Target: <b>{_esc(snapshot.target_name)}</b> · "
        f"Nodes: <b>{len(snapshot.nodes)}</b></p>\n"
        "<table><thead><tr>"
        "<th>Node</th><th>Depth</th><th>Type / Split</th><th>Incoming Rule</th>"
        "<th>N</th><th>Pct Total</th><th>Event Rate</th><th>Impurity (I_G)</th>"
        "</tr></thead><tbody>"
        f"{''.join(rows_html)}"
        "</tbody></table>\n</body>\n</html>\n"
    )
    return _atomic_write_text(path, doc)


# ---------------------------------------------------------------------------
# 3. Gains Table (CSV / TSV / HTML)
# ---------------------------------------------------------------------------


def export_gains_table(dto: GainsRisksSnapshotDTO, path: str | Path) -> Path:
    """Export Gains table to .csv, .tsv, or .html with GovernanceStamp."""
    suffix = Path(path).suffix.lower()
    if suffix == ".html":
        return _atomic_write_text(
            path,
            _render_html_table_doc(
                f"Gains Table ({dto.active_sample})",
                dto.gains_columns,
                dto.gains_rows,
                dto.stamp,
            ),
        )
    delim = "\t" if suffix == ".tsv" else ","
    return _atomic_write_text(
        path,
        _render_delimited(
            dto.gains_columns, dto.gains_rows, dto.stamp, delimiter=delim
        ),
    )


# ---------------------------------------------------------------------------
# 4. Gains Chart (PNG / SVG)
# ---------------------------------------------------------------------------


def export_gains_chart(
    image_or_widget: QImage | QWidget,
    stamp: GovernanceStamp,
    path: str | Path,
) -> Path:
    """Export GainsCharts widget or QImage to PNG or SVG with stamp footer."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    footer = f"{stamp.canonical_label} | FP={stamp.params_fingerprint} | {stamp.utc_timestamp}"

    if isinstance(image_or_widget, QImage):
        src_img = image_or_widget
    else:
        w = max(320, image_or_widget.width())
        h = max(200, image_or_widget.height())
        src_img = QImage(w, h, QImage.Format.Format_ARGB32)
        src_img.fill(Qt.GlobalColor.white)
        image_or_widget.render(src_img)

    out_w = max(320, src_img.width())
    out_h = max(200, src_img.height()) + 28

    if target.suffix.lower() == ".svg":
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        gen = QSvgGenerator()
        gen.setOutputDevice(buf)
        gen.setSize(QSize(out_w, out_h))
        gen.setViewBox(QRect(0, 0, out_w, out_h))
        gen.setTitle(f"TreeGov Gains Chart — {stamp.governance_mode}")
        painter = QPainter(gen)
        painter.fillRect(0, 0, out_w, out_h, QColor(255, 255, 255))
        painter.drawImage(0, 0, src_img)
        painter.setPen(QColor(32, 33, 36))
        painter.drawText(
            QRectF(8.0, float(out_h - 24), float(out_w - 16), 20.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            footer,
        )
        painter.end()
        buf.close()
        return _atomic_write_bytes(target, bytes(buf.data()))

    out_img = QImage(out_w, out_h, QImage.Format.Format_ARGB32)
    out_img.fill(Qt.GlobalColor.white)
    painter = QPainter(out_img)
    painter.drawImage(0, 0, src_img)
    painter.setPen(QColor(32, 33, 36))
    painter.drawText(
        QRectF(8.0, float(out_h - 24), float(out_w - 16), 20.0),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        footer,
    )
    painter.end()

    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".png.tmp")
    os.close(fd)
    try:
        if not out_img.save(tmp_name, "PNG"):
            raise OSError(f"Failed to save PNG chart to {target}")
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return target


# ---------------------------------------------------------------------------
# 5. Risk Table (CSV / TSV / HTML)
# ---------------------------------------------------------------------------


def export_risk_table(dto: GainsRisksSnapshotDTO, path: str | Path) -> Path:
    """Export Risk/Confusion/OOS/OOT metrics to .csv, .tsv, or .html."""
    headers = ("Section", "Metric", "Value")
    rows: list[tuple[object, object, object]] = []
    if dto.risk_estimate is not None:
        rows.append(("Risk", "risk_estimate", dto.risk_estimate))
    if dto.risk_se is not None:
        rows.append(("Risk", "risk_se", dto.risk_se))
    mode = dto.stamp.governance_mode
    cm_labels = (
        dto.confusion_labels
        if dto.confusion_labels
        else (
            (tr_term("no_event", mode), tr_term("event", mode))
            if len(dto.confusion_matrix) == 2
            else ()
        )
    )
    for r_idx, row in enumerate(dto.confusion_matrix):
        r_lbl = cm_labels[r_idx] if r_idx < len(cm_labels) else str(r_idx)
        for c_idx, val in enumerate(row):
            c_lbl = cm_labels[c_idx] if c_idx < len(cm_labels) else str(c_idx)
            rows.append(("Confusion", f"{r_lbl}->{c_lbl}", val))
    for k, v in dto.oos_metrics:
        rows.append((tr("v2p_stab_scope_oos"), k, v))
    for k, v in dto.cv_folds_summary:
        rows.append((tr("v2p_stab_scope_cv"), k, v))
    for k, v in dto.oot_stability:
        rows.append((tr("v2p_stab_scope_oot"), k, v))

    suffix = Path(path).suffix.lower()
    if suffix == ".html":
        return _atomic_write_text(
            path,
            _render_html_table_doc(
                f"Risk & Stability Table ({dto.active_sample})",
                headers,
                rows,
                dto.stamp,
            ),
        )
    delim = "\t" if suffix == ".tsv" else ","
    return _atomic_write_text(
        path, _render_delimited(headers, rows, dto.stamp, delimiter=delim)
    )


# ---------------------------------------------------------------------------
# 6. Rules (SQL / Python / Markdown via RulesExportPackager)
# ---------------------------------------------------------------------------


def export_rules_file(
    dto: RulesViewDTO,
    path: str | Path,
    *,
    include_audit_block: bool | None = None,
) -> Path:
    """Export packaged SQL/Python/Markdown rules via RulesExportPackager."""
    packaged = RulesExportPackager.package(dto, include_audit_block=include_audit_block)
    return _atomic_write_text(path, packaged)


# ---------------------------------------------------------------------------
# 7. Summary (Markdown / HTML / TXT)
# ---------------------------------------------------------------------------


def export_summary_file(dto: SummaryDTO, path: str | Path) -> Path:
    """Export SummaryDTO to .md, .html, or .txt with GovernanceStamp."""
    suffix = Path(path).suffix.lower()
    if suffix == ".html":
        rows: list[tuple[str, str, str]] = []
        for sec, items in (
            ("Dataset", dto.dataset_info),
            ("Model", dto.model_params),
            ("Validation", dto.validation_info),
            ("Governance", dto.governance_audit),
        ):
            for k, v in items:
                rows.append((sec, k, v))
        return _atomic_write_text(
            path,
            _render_html_table_doc(
                f"TreeGov Summary — {dto.tree_name}",
                ("Section", "Field", "Value"),
                rows,
                dto.stamp,
            ),
        )
    return _atomic_write_text(path, format_summary_markdown(dto))
