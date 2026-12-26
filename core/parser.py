"""Step 1 – read PDF / DOCX and keep page + section metadata from the start.

PDF: pdfplumber (MIT). DOCX: python-docx (MIT).
Scanned PDFs (no text layer) are refused with a warning: the MVP has no OCR.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from docx import Document as DocxDocument

from .models import Document
from .text_utils import clean, family_key, guess_version

HEADING_RE = re.compile(
    r"^((section|mục|điều|chương|phần|article|part)\s+\d+[\w.]*|\d+[.)]\s+\S|\d+\.\d+(\.\d+)*[.)]?\s+\S)",
    re.IGNORECASE,
)
MIN_CHARS_PER_PAGE = 20  # below this a page is treated as scanned / empty


@dataclass
class Block:
    """One heading or paragraph with its position in the source file."""
    text: str
    page: int | None
    index: int
    is_heading: bool


def sha256_of(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 16), b""):
            h.update(part)
    return h.hexdigest()


def looks_like_heading(line: str, bold: bool = False) -> bool:
    line = line.strip()
    if not line or len(line) > 90 or line.endswith((".", ",", ";")):
        return False
    return bool(HEADING_RE.match(line)) or (bold and len(line) < 70)


def parse_pdf(path: str) -> tuple[list[Block], int, list[str]]:
    blocks: list[Block] = []
    warnings: list[str] = []
    idx = 0
    with pdfplumber.open(path) as pdf:
        n_pages = len(pdf.pages)
        for pno, page in enumerate(pdf.pages, start=1):
            lines = page.extract_text_lines(return_chars=True)
            if sum(len(ln["text"].strip()) for ln in lines) < MIN_CHARS_PER_PAGE:
                warnings.append(f"Page {pno} has almost no text (maybe a scan) and was skipped.")
                continue
            para: list[str] = []
            for ln in lines:
                line = clean(ln["text"])
                if not line:
                    continue
                chars = ln.get("chars") or []
                bold = bool(chars) and sum("bold" in (c.get("fontname") or "").lower() for c in chars) > 0.6 * len(chars)
                if looks_like_heading(line, bold):
                    if para:
                        blocks.append(Block(" ".join(para), pno, idx, False)); idx += 1; para = []
                    blocks.append(Block(line, pno, idx, True)); idx += 1
                else:
                    para.append(line)
                    if line.endswith((".", ":", ";")):
                        blocks.append(Block(" ".join(para), pno, idx, False)); idx += 1; para = []
            if para:
                blocks.append(Block(" ".join(para), pno, idx, False)); idx += 1
    return blocks, n_pages, warnings


def parse_docx(path: str) -> tuple[list[Block], int, list[str]]:
    d = DocxDocument(path)
    blocks: list[Block] = []
    for idx, p in enumerate(d.paragraphs):
        text = clean(p.text)
        if not text:
            continue
        style = (p.style.name or "").lower() if p.style is not None else ""
        bold = bool(p.runs) and all(r.bold for r in p.runs if r.text.strip())
        heading = style.startswith("heading") or style == "title" or looks_like_heading(text, bold)
        blocks.append(Block(text, None, idx, heading))
    # tables: each row becomes one paragraph so numbers in tables are not lost
    base = len(d.paragraphs)
    for t_i, table in enumerate(d.tables):
        for r_i, row in enumerate(table.rows):
            cells = [clean(c.text) for c in row.cells if clean(c.text)]
            if cells:
                blocks.append(Block(" | ".join(cells), None, base + t_i * 1000 + r_i, False))
    return blocks, 0, []


def load_document(path: str, doc_id: str, role: str = "current", name: str | None = None) -> tuple[Document, list[Block]]:
    p = Path(path)
    name = name or p.name
    kind = p.suffix.lower().lstrip(".")
    if kind == "pdf":
        blocks, n_pages, warnings = parse_pdf(str(p))
    elif kind == "docx":
        blocks, n_pages, warnings = parse_docx(str(p))
    else:
        raise ValueError(f"Format {kind} is not supported (PDF and DOCX only).")
    if not blocks:
        warnings.append("No text could be extracted. This may be a scan; the MVP has no OCR yet.")
    doc = Document(
        doc_id=doc_id,
        name=name,
        path=str(p),
        kind=kind,
        role=role,
        version=guess_version(name),
        family=family_key(name),
        sha256=sha256_of(p),
        n_pages=n_pages,
        warnings=warnings,
    )
    return doc, blocks
