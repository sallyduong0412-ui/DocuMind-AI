"""Step 6 – evidence verification (the anti-hallucination layer).

For every quote a finding shows, code checks:
  1. the chunk exists and belongs to the cited document;
  2. the quote appears verbatim (after normalisation) in that chunk;
     if not, the closest sentence with >= 90% similarity replaces it;
  3. the page on the evidence equals the chunk's page;
  4. for LLM findings, the two quotes differ (a contradiction needs two sides).
A finding that fails is never shown as a conclusion: its confidence is cut and
it is demoted to "needs_review", or dropped when nothing can be verified.
"""
from __future__ import annotations

import difflib

from .models import Chunk, Finding
from .text_utils import norm_for_match, sentences

FUZZY_MIN = 0.90


def verify_evidence(finding: Finding, chunks_by_id: dict[str, Chunk]) -> None:
    for e in finding.evidence:
        c = chunks_by_id.get(e.chunk_id)
        if c is None or c.doc_id != e.doc_id:
            e.verified, e.verify_note = False, "Source chunk not found"
            continue
        if e.page != c.page:
            e.verified, e.verify_note = False, f"Wrong page (cited {e.page}, actual {c.page})"
            continue
        q, body = norm_for_match(e.quote), norm_for_match(c.text)
        if q and q in body:
            e.verified, e.verify_note = True, "Exact match"
            continue
        best, score = "", 0.0
        for s in sentences(c.text):
            r = difflib.SequenceMatcher(None, q, norm_for_match(s)).ratio()
            if r > score:
                best, score = s, r
        if score >= FUZZY_MIN:
            e.quote, e.verified, e.verify_note = best, True, f"Near match ({score:.0%}), replaced with the original sentence"
        else:
            e.verified, e.verify_note = False, f"Quote not found in the original text (closest {score:.0%})"


def apply_verification(findings: list[Finding], chunks_by_id: dict[str, Chunk]) -> tuple[list[Finding], int]:
    """Returns (kept findings, number dropped)."""
    kept, dropped = [], 0
    for f in findings:
        verify_evidence(f, chunks_by_id)
        if f.source == "llm" and len(f.evidence) == 2 and norm_for_match(f.evidence[0].quote) == norm_for_match(f.evidence[1].quote):
            f.evidence[1].verified, f.evidence[1].verify_note = False, "Both quotes are identical"
        ok = [e.verified for e in f.evidence]
        if ok and not any(ok):
            dropped += 1
            continue
        if ok and not all(ok):
            f.confidence = round(f.confidence * 0.4, 2)
            if f.category == "contradiction":
                f.category = "needs_review"
            f.explanation += " (One quote could not be verified; a person must check it.)"
        kept.append(f)
    return kept, dropped
