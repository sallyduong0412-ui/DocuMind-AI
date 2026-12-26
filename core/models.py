"""Data structures shared by every module.

Everything the pipeline produces is a plain dataclass, so a finding can be
traced back to the exact chunk, page and sentence it came from.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional

# Role of a document in an analysis. The role decides what counts as a
# "change" (previous -> current) and what counts as a "contradiction"
# (two documents that are both in force).
ROLES = {
    "current": "Current",
    "previous": "Previous version",
    "draft": "Draft",
    "reference": "Reference",
}
ACTIVE_ROLES = {"current", "reference"}

CATEGORIES = {
    "change": "Version changes",
    "contradiction": "Contradictions",
    "needs_review": "Scope differences",
    "missing": "Missing information",
    "labour": "Labour Code checks",
    "ambiguous": "Vague wording",
}

REVIEW_STATES = ["Pending", "Confirmed", "False positive"]
PENDING = REVIEW_STATES[0]


@dataclass
class Document:
    doc_id: str
    name: str
    path: str
    kind: str  # "pdf" | "docx"
    role: str = "current"
    version: str = ""
    family: str = ""  # documents in the same family are versions of each other
    sha256: str = ""
    n_pages: int = 0
    warnings: list[str] = field(default_factory=list)


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    doc_name: str
    section: str
    text: str
    page: Optional[int] = None  # 1-based page for PDF, None for DOCX
    para_start: int = 0  # first paragraph index (DOCX) or line index (PDF)


@dataclass
class Evidence:
    doc_id: str
    doc_name: str
    chunk_id: str
    section: str
    quote: str
    page: Optional[int] = None
    verified: bool = False
    verify_note: str = ""

    def location(self) -> str:
        page = f"Page {self.page}" if self.page else "DOCX"
        return f"{page} · {self.section}"


@dataclass
class Finding:
    finding_id: str
    category: str
    severity: str  # High | Medium | Low
    title: str
    topic: str
    evidence: list[Evidence]
    explanation: str
    action: str
    confidence: float = 1.0
    source: str = "rule"  # rule | llm
    status: str = "Pending"
    extra: dict = field(default_factory=dict)

    @property
    def verified(self) -> bool:
        return all(e.verified for e in self.evidence) if self.evidence else True

    def to_row(self) -> dict:
        row = {
            "id": self.finding_id,
            "category": CATEGORIES.get(self.category, self.category),
            "severity": self.severity,
            "topic": self.topic,
            "title": self.title,
            "explanation": self.explanation,
            "suggested_action": self.action,
            "confidence": round(self.confidence, 2),
            "source": self.source,
            "verified": "Yes" if self.verified else "No",
            "review_status": self.status,
        }
        for i, e in enumerate(self.evidence[:2], start=1):
            row[f"document_{i}"] = e.doc_name
            row[f"location_{i}"] = e.location()
            row[f"quote_{i}"] = e.quote
        return row

    def to_dict(self) -> dict:
        return asdict(self)
