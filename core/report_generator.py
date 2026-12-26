"""Export: CSV issue list and PDF review report (ReportLab, BSD).

The PDF carries the AI label (L2) and the "not legal advice" line (L4), and
names the reviewer. export_blockers() lists High issues not yet reviewed:
the UI refuses to export while that list is not empty (risk improvement 2).
"""
from __future__ import annotations

import io
import time
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from .models import CATEGORIES, PENDING, ROLES

ASSETS = Path(__file__).resolve().parent.parent / "assets"
AI_LABEL = "AI-generated content; a person must review it."
DISCLAIMER = "This report supports review and is not legal advice."

_fonts_ready = False


def _fonts():
    global _fonts_ready
    if not _fonts_ready:
        pdfmetrics.registerFont(TTFont("DejaVu", str(ASSETS / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(ASSETS / "DejaVuSans-Bold.ttf")))
        _fonts_ready = True


def export_blockers(analysis) -> list[str]:
    return [f.finding_id for f in analysis.findings if f.severity == "High" and f.status == PENDING]


def findings_csv(analysis) -> bytes:
    df = pd.DataFrame([f.to_row() for f in analysis.findings])
    return df.to_csv(index=False).encode("utf-8-sig")  # BOM so Excel opens UTF-8 correctly


def findings_pdf(analysis, reviewer: str) -> bytes:
    _fonts()
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["Normal"], fontName="DejaVu", fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
    h1 = ParagraphStyle("h1", parent=body, fontName="DejaVu-Bold", fontSize=16, leading=20, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=body, fontName="DejaVu-Bold", fontSize=12, leading=16, spaceBefore=10, spaceAfter=4)
    h3 = ParagraphStyle("h3", parent=body, fontName="DejaVu-Bold", fontSize=10, leading=13, spaceBefore=6)

    def P(t, st=body):
        return Paragraph(escape(str(t)).replace("\n", "<br/>"), st)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="DocuMind AI – Review report")
    s = [P("DocuMind AI – Policy review report", h1),
         P(f"Run ID: {analysis.run_id} · Exported: {time.strftime('%d %b %Y %H:%M')} · Reviewer: {reviewer}", small),
         P(f"{AI_LABEL} {DISCLAIMER}", small), Spacer(1, 6)]

    counts = analysis.counts()
    s.append(P("1. Summary", h2))
    s.append(P(f"Analysed {len(analysis.docs)} documents and {len(analysis.chunks)} chunks. "
               f"Found {len(analysis.findings)} issues; {analysis.dropped_unverified} AI results were dropped because "
               "their quotes could not be verified."))
    rows = [[P("Category"), P("Count")]] + [[P(CATEGORIES[k]), P(counts.get(k, 0))] for k in CATEGORIES]
    t = Table(rows, colWidths=[110 * mm, 30 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F7"))]))
    s += [t]

    s.append(P("2. Documents analysed", h2))
    rows = [[P("Document"), P("Role"), P("Pages"), P("SHA-256 (first 8)")]]
    for d in analysis.docs.values():
        rows.append([P(d.name), P(ROLES.get(d.role, d.role)), P(d.n_pages or "DOCX"), P(d.sha256[:8])])
    t = Table(rows, colWidths=[70 * mm, 35 * mm, 20 * mm, 40 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2F7"))]))
    s.append(t)

    s.append(P("3. Issues and evidence", h2))
    for cat in ("contradiction", "labour", "needs_review", "missing", "change", "ambiguous"):
        label = CATEGORIES[cat]
        items = [f for f in analysis.findings if f.category == cat]
        if not items:
            continue
        s.append(P(f"{label} ({len(items)})", h3))
        for f in items:
            s.append(P(f"{f.finding_id} · {f.severity} · {f.title} · Status: {f.status}", body))
            for e in f.evidence:
                mark = "verified" if e.verified else "NOT verified"
                s.append(P(f"   \"{e.quote}\" — {e.doc_name}, {e.location()} ({mark})", small))
            s.append(P(f"   Why: {f.explanation}", small))
            s.append(P(f"   Action: {f.action}", small))
            s.append(Spacer(1, 3))

    s.append(P("4. Next steps", h2))
    pending = [f for f in analysis.findings if f.status == PENDING]
    s.append(P(f"{len(pending)} issues are still pending. Start with High-severity items and contradictions."))
    doc.build(s)
    return buf.getvalue()
