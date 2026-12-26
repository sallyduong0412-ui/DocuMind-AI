"""Change detection between a previous and a current version (deterministic).

Sections are aligned by heading similarity, then by content. Each aligned
pair is Unchanged / Modified; leftovers are Added / Removed. This is a change
report, not a contradiction report: 12 -> 15 days between versions is an
intended change.
"""
from __future__ import annotations

import difflib
import re

from .models import Chunk, Document, Evidence, Finding
from .text_utils import norm_for_match, sentences


def _section_text(chunks: list[Chunk]) -> dict[str, list[Chunk]]:
    out: dict[str, list[Chunk]] = {}
    for c in chunks:
        out.setdefault(c.section, []).append(c)
    return out


def _strip_number(heading: str) -> str:
    h = re.sub(r"^((section|mục|điều|chương|phần|article|part)\s+)?\d+(\.\d+)*[.):]?\s*", "", heading, flags=re.I)
    return norm_for_match(h)


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, norm_for_match(a), norm_for_match(b)).ratio()


def pair_versions(docs: dict[str, Document]) -> list[tuple[Document, Document]]:
    """Pair each previous version with the current/draft document of the same family."""
    pairs = []
    for old in docs.values():
        if old.role != "previous":
            continue
        cands = [d for d in docs.values() if d.role in ("current", "draft") and d.family == old.family]
        if not cands:
            cands = sorted(
                (d for d in docs.values() if d.role in ("current", "draft")),
                key=lambda d: -_ratio(d.family, old.family),
            )[:1]
            cands = [d for d in cands if _ratio(d.family, old.family) > 0.6]
        for new in cands:
            pairs.append((old, new))
    return pairs


def _first_diff(old_text: str, new_text: str) -> tuple[str, str]:
    """Return the first differing sentence on each side (for citation)."""
    so, sn = sentences(old_text), sentences(new_text)
    sm = difflib.SequenceMatcher(None, [norm_for_match(s) for s in so], [norm_for_match(s) for s in sn])
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            o = so[i1] if i1 < len(so) and i2 > i1 else ""
            n = sn[j1] if j1 < len(sn) and j2 > j1 else ""
            return o, n
    return (so[0] if so else ""), (sn[0] if sn else "")


def detect_changes(old: Document, new: Document, chunks: list[Chunk], next_id) -> list[Finding]:
    old_secs = _section_text([c for c in chunks if c.doc_id == old.doc_id])
    new_secs = _section_text([c for c in chunks if c.doc_id == new.doc_id])
    used_new: set[str] = set()
    findings: list[Finding] = []

    def ev(c: Chunk, quote: str) -> Evidence:
        return Evidence(c.doc_id, c.doc_name, c.chunk_id, c.section, quote, c.page)

    for o_sec, o_chunks in old_secs.items():
        o_text = " ".join(c.text for c in o_chunks)
        best, best_score = None, 0.0
        for n_sec, n_chunks in new_secs.items():
            if n_sec in used_new:
                continue
            score = _ratio(_strip_number(o_sec), _strip_number(n_sec))
            if score < 0.75:  # headings differ: fall back to content similarity
                score = 0.8 * _ratio(o_text[:600], " ".join(c.text for c in n_chunks)[:600])
            if score > best_score:
                best, best_score = n_sec, score
        if best is None or best_score < 0.55:
            findings.append(Finding(
                finding_id=next_id(), category="change", severity="Medium",
                title=f"Removed section \"{o_sec}\"", topic=o_sec,
                evidence=[ev(o_chunks[0], sentences(o_text)[0] if sentences(o_text) else o_text[:200])],
                explanation=f"This section is in \"{old.name}\" but was not found in \"{new.name}\".",
                action="Confirm that removing this section was intended.",
                extra={"change": "Removed", "old_doc": old.name, "new_doc": new.name},
            ))
            continue
        used_new.add(best)
        n_chunks = new_secs[best]
        n_text = " ".join(c.text for c in n_chunks)
        if norm_for_match(o_text) == norm_for_match(n_text):
            continue  # unchanged (any edit, even one digit in a date, counts as a change)
        q_old, q_new = _first_diff(o_text, n_text)
        o_chunk = next((c for c in o_chunks if norm_for_match(q_old) in norm_for_match(c.text)), o_chunks[0])
        n_chunk = next((c for c in n_chunks if norm_for_match(q_new) in norm_for_match(c.text)), n_chunks[0])
        evid = [e for e in (ev(o_chunk, q_old) if q_old else None, ev(n_chunk, q_new) if q_new else None) if e]
        findings.append(Finding(
            finding_id=next_id(), category="change", severity="Low",
            title=f"Modified section \"{best}\"", topic=best, evidence=evid,
            explanation=f"The section changed between \"{old.name}\" (previous) and \"{new.name}\" (current). "
                        "This is a change between versions, not a contradiction.",
            action="Check the change was intended and has been communicated to employees.",
            extra={"change": "Modified", "old_doc": old.name, "new_doc": new.name,
                   "similarity": round(_ratio(o_text, n_text), 2)},
        ))
    for n_sec, n_chunks in new_secs.items():
        if n_sec in used_new:
            continue
        n_text = " ".join(c.text for c in n_chunks)
        findings.append(Finding(
            finding_id=next_id(), category="change", severity="Low",
            title=f"New section \"{n_sec}\"", topic=n_sec,
            evidence=[ev(n_chunks[0], sentences(n_text)[0] if sentences(n_text) else n_text[:200])],
            explanation=f"This section is new in \"{new.name}\".",
            action="Check the new section does not conflict with other documents in force.",
            extra={"change": "Added", "old_doc": old.name, "new_doc": new.name},
        ))
    return findings
