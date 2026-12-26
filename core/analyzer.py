"""Orchestrates the whole pipeline. The UI and the evaluation script both call
run_analysis(), so what is tested is exactly what the demo runs."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .chunking import chunk_document
from .comparison import detect_changes, pair_versions
from .contradiction import llm_contradictions, rule_contradictions
from .llm_client import LLMClient
from .models import Chunk, Document, Finding
from .parser import load_document
from .pii_mask import Masker
from .retrieval import Retriever
from .rule_checks import ambiguity_checks, extract_facts, labour_checks, missing_checks
from .run_logger import RunLogger
from .verification import apply_verification

SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}
CATEGORY_ORDER = {"contradiction": 0, "labour": 1, "needs_review": 2, "missing": 3, "change": 4, "ambiguous": 5}


@dataclass
class Settings:
    scope_aware: bool = True          # the T2 improvement; False = baseline
    llm_provider: str = "none"        # none | anthropic | openai | ollama | mock
    llm_model: str = ""
    embeddings: str = "tfidf"         # tfidf | e5
    checks: tuple = ("change", "contradiction", "missing", "labour", "ambiguous")

    def as_dict(self) -> dict:
        return {"scope_aware": self.scope_aware, "llm_provider": self.llm_provider,
                "llm_model": self.llm_model, "embeddings": self.embeddings, "checks": list(self.checks)}


@dataclass
class Analysis:
    run_id: str
    settings: Settings
    docs: dict[str, Document]
    chunks: list[Chunk]
    findings: list[Finding]
    retriever: Retriever
    llm: LLMClient
    dropped_unverified: int = 0
    duration_s: float = 0.0
    timings: dict = field(default_factory=dict)

    @property
    def chunks_by_id(self) -> dict[str, Chunk]:
        return {c.chunk_id: c for c in self.chunks}

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.category] = out.get(f.category, 0) + 1
        return out


def run_analysis(files: list[dict], settings: Settings | None = None,
                 logger: RunLogger | None = None, mock=None) -> Analysis:
    """files: [{"path":..., "role":..., "name": optional, "family": optional}]"""
    settings = settings or Settings()
    logger = logger or RunLogger()
    run_id = logger.new_run_id()
    t0 = time.time()
    timings = {}

    docs: dict[str, Document] = {}
    chunks: list[Chunk] = []
    for i, f in enumerate(files, start=1):
        doc, blocks = load_document(f["path"], f"D{i}", f.get("role", "current"), f.get("name"))
        if f.get("family"):
            doc.family = f["family"]
        docs[doc.doc_id] = doc
        chunks += chunk_document(doc, blocks)
    timings["parse"] = round(time.time() - t0, 2)

    counter = {"n": 0}

    def next_id() -> str:
        counter["n"] += 1
        return f"ISS-{counter['n']:03d}"

    t1 = time.time()
    retriever = Retriever(chunks, settings.embeddings)
    masker = Masker()
    llm = LLMClient(settings.llm_provider, settings.llm_model or None, masker, logger, run_id, mock=mock)
    facts = extract_facts(chunks)
    timings["index"] = round(time.time() - t1, 2)

    t2 = time.time()
    findings: list[Finding] = []
    if "change" in settings.checks:
        for old, new in pair_versions(docs):
            findings += detect_changes(old, new, chunks, next_id)
    if "contradiction" in settings.checks:
        rule_found = rule_contradictions(facts, docs, next_id, settings.scope_aware)
        findings += rule_found
        if llm.enabled:
            covered = {frozenset(e.chunk_id for e in f.evidence) for f in rule_found}
            findings += llm_contradictions(chunks, docs, retriever, llm, covered, next_id)
    if "labour" in settings.checks:
        findings += labour_checks(facts, docs, next_id)
    if "missing" in settings.checks:
        findings += missing_checks(chunks, docs, next_id)
    if "ambiguous" in settings.checks:
        findings += ambiguity_checks(chunks, docs, next_id)
    timings["detect"] = round(time.time() - t2, 2)

    findings, dropped = apply_verification(findings, {c.chunk_id: c for c in chunks})
    findings.sort(key=lambda f: (CATEGORY_ORDER.get(f.category, 9), SEVERITY_ORDER.get(f.severity, 9), f.finding_id))
    for i, f in enumerate(findings, start=1):  # stable, readable ids in display order
        f.finding_id = f"ISS-{i:03d}"
    duration = round(time.time() - t0, 2)
    logger.log_run(run_id, settings.as_dict(),
                   [{"name": d.name, "role": d.role, "sha256": d.sha256} for d in docs.values()],
                   len(findings), duration)
    return Analysis(run_id, settings, docs, chunks, findings, retriever, llm, dropped, duration, timings)
