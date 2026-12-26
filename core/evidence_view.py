"""Evidence viewer: open the cited page and highlight the quoted sentence."""
from __future__ import annotations

import re

import pdfplumber

from .models import Chunk, Document, Evidence
from .text_utils import clean


def _search_rects(page, quote: str):
    q = clean(quote)
    tries = [q[:80], q[:45], " ".join(q.split()[:6])]
    for t in tries:
        if len(t) < 8:
            continue
        try:
            hits = page.search(re.escape(t), regex=True, case=False)
        except Exception:
            hits = []
        if hits:
            # extend the highlight over the following lines of a multi-line sentence
            first = hits[0]
            rects = [first]
            words_left = max(len(q) - len(t), 0)
            if words_left:
                lines = [ln for ln in page.extract_text_lines() if ln["top"] > first["top"] + 1]
                for ln in lines[:4]:
                    if words_left <= 0:
                        break
                    rects.append(ln)
                    words_left -= len(ln["text"])
            return rects
    return []


def render_pdf_evidence(doc: Document, ev: Evidence, resolution: int = 150, context_pt: int = 60):
    """Returns (PIL image cropped around the quote, found: bool, full-page PIL image)."""
    with pdfplumber.open(doc.path) as pdf:
        page = pdf.pages[(ev.page or 1) - 1]
        rects = _search_rects(page, ev.quote)
        boxes = [(r["x0"] - 2, r["top"] - 2, r["x1"] + 2, r["bottom"] + 2) for r in rects]

        def draw(img):
            if boxes:
                img.draw_rects(boxes, fill=(255, 214, 0, 90), stroke=(230, 140, 0), stroke_width=2)
            return img.annotated

        full = draw(page.to_image(resolution=90))
        if not boxes:
            return full, False, full
        top = max(0, min(b[1] for b in boxes) - context_pt)
        bottom = min(page.height, max(b[3] for b in boxes) + context_pt)
        margin = min(48, page.width * 0.08)  # trim side margins so the text is shown larger
        crop = page.crop((margin, top, page.width - margin, bottom))
        img = crop.to_image(resolution=resolution)
        return draw(img), True, full


def docx_section_markdown(chunks: list[Chunk], ev: Evidence) -> str:
    """Section text with the quoted sentence highlighted (DOCX has no pages)."""
    section_chunks = [c for c in chunks if c.doc_id == ev.doc_id and c.section == ev.section]
    text = " ".join(c.text for c in section_chunks)
    quote = clean(ev.quote)
    if quote and quote in text:
        text = text.replace(quote, f":orange-background[**{quote}**]")
    return f"**{ev.section}**\n\n{text}"


def docx_section_html(chunks: list[Chunk], ev: Evidence) -> str:
    """Same as above, as an HTML 'paper sheet' with an animated highlighter on the quote."""
    from html import escape
    section_chunks = [c for c in chunks if c.doc_id == ev.doc_id and c.section == ev.section]
    text = escape(" ".join(c.text for c in section_chunks))
    quote = escape(clean(ev.quote))
    if quote and quote in text:
        text = text.replace(quote, f"<mark>{quote}</mark>", 1)
    return f"<div class='dm-docsheet'><h5>{escape(ev.section)}</h5>{text}</div>"
