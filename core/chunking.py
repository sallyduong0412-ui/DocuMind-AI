"""Step 2 – section-based chunking.

A chunk never crosses a heading or a page, so every chunk has exactly one
section name and one page number to cite. Long sections are split at
paragraph boundaries (about 1,200 characters, roughly 300 tokens).
"""
from __future__ import annotations

from .models import Chunk, Document
from .parser import Block

MAX_CHARS = 1200


def chunk_document(doc: Document, blocks: list[Block]) -> list[Chunk]:
    chunks: list[Chunk] = []
    section = "Preamble"
    buf: list[str] = []
    buf_page = None
    buf_start = 0

    def flush():
        nonlocal buf
        if buf:
            n = len(chunks) + 1
            chunks.append(Chunk(
                chunk_id=f"{doc.doc_id}-c{n:03d}",
                doc_id=doc.doc_id,
                doc_name=doc.name,
                section=section,
                text=" ".join(buf),
                page=buf_page,
                para_start=buf_start,
            ))
        buf = []

    for b in blocks:
        if b.is_heading:
            flush()
            section = b.text
            buf_page, buf_start = b.page, b.index
            continue
        if buf and (b.page != buf_page or sum(len(x) for x in buf) + len(b.text) > MAX_CHARS):
            flush()
        if not buf:
            buf_page, buf_start = b.page, b.index
        buf.append(b.text)
    flush()
    return chunks
