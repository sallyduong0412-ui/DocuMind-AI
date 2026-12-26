"""Contradiction detection between documents that are in force at the same time.

Two layers:
  1. rule layer (always on): facts with numbers on the same topic but different
     values. With scope_aware=True (the improvement tested in T2) a pair is a
     contradiction only if both rules apply to the same group of employees;
     "all staff vs managers" becomes "needs_review", disjoint groups are skipped.
  2. LLM layer (optional): semantic conflicts without numbers, e.g. "personal
     devices allowed" vs "company laptops only". Only for clause pairs that the
     retriever matched, and every answer goes through verification.py.
"""
from __future__ import annotations

from itertools import combinations

from .models import ACTIVE_ROLES, Chunk, Document, Evidence, Finding
from .retrieval import Retriever
from .rule_checks import SCOPE_LABEL, TOPICS, Fact, evidence_from_fact, fmt_value, scope_relation

LLM_MAX_PAIRS = 20  # English boilerplate sections (Scope, Contact) look alike, so 12 cut real pairs
LLM_MIN_SIMILARITY = 0.30


def rule_contradictions(facts: list[Fact], docs: dict[str, Document], next_id,
                        scope_aware: bool = True) -> list[Finding]:
    active = [f for f in facts if docs[f.chunk.doc_id].role in ACTIVE_ROLES]
    out: list[Finding] = []
    seen: set[tuple] = set()
    for fa, fb in combinations(active, 2):
        if fa.topic != fb.topic or fa.unit != fb.unit or fa.value == fb.value:
            continue
        same_doc = fa.chunk.doc_id == fb.chunk.doc_id
        rel = scope_relation(fa.scope, fb.scope)
        if same_doc and rel != "same":
            continue  # one document giving a different rule to a different group is normal
        if scope_aware:
            if rel == "disjoint":
                continue
            category = "contradiction" if rel == "same" else "needs_review"
        else:
            category = "contradiction"
        key = (fa.topic, frozenset([(fa.chunk.doc_id, fa.value, fa.scope), (fb.chunk.doc_id, fb.value, fb.scope)]))
        if key in seen:
            continue
        seen.add(key)
        label = TOPICS[fa.topic]["label"]
        if category == "contradiction":
            sev = TOPICS[fa.topic]["severity"]
            expl = (f"\"{fa.chunk.doc_name}\" says {fmt_value(fa)} while \"{fb.chunk.doc_name}\" says {fmt_value(fb)} "
                    f"for the same group ({SCOPE_LABEL[fa.scope]}). If both are in force, employees get conflicting rules.")
            action = "Decide which document takes precedence and update the other one."
            conf = 0.9
        else:
            sev = "Medium"
            expl = (f"\"{fa.chunk.doc_name}\" says {fmt_value(fa)} for {SCOPE_LABEL[fa.scope]}, "
                    f"\"{fb.chunk.doc_name}\" says {fmt_value(fb)} for {SCOPE_LABEL[fb.scope]}. "
                    "This may be an intended exception for one group, but the documents should state which rule wins.")
            action = "Check whether this is an intended exception; if so, say so in the general document."
            conf = 0.6
        out.append(Finding(
            finding_id=next_id(), category=category, severity=sev,
            title=f"{label}: {fmt_value(fa)} vs {fmt_value(fb)}", topic=label,
            evidence=[evidence_from_fact(fa), evidence_from_fact(fb)],
            explanation=expl, action=action, confidence=conf,
            extra={"topic_key": fa.topic, "scopes": [fa.scope, fb.scope], "values": [fa.value, fb.value]},
        ))
    return out


def candidate_pairs(chunks: list[Chunk], docs: dict[str, Document], retriever: Retriever,
                    covered: set[frozenset]) -> list[tuple[Chunk, Chunk, float]]:
    active = [c for c in chunks if docs[c.doc_id].role in ACTIVE_ROLES]
    pairs: dict[frozenset, tuple[Chunk, Chunk, float]] = {}
    for c in active:
        others = {d for d in docs if d != c.doc_id and docs[d].role in ACTIVE_ROLES}
        for other, score in retriever.search(f"{c.section}. {c.text}", k=2, doc_ids=others):
            key = frozenset([c.chunk_id, other.chunk_id])
            if score >= LLM_MIN_SIMILARITY and key not in covered and key not in pairs:
                pairs[key] = (c, other, score)
    return sorted(pairs.values(), key=lambda p: -p[2])[:LLM_MAX_PAIRS]


def llm_contradictions(chunks, docs, retriever, llm, covered: set[frozenset], next_id) -> list[Finding]:
    out = []
    for a, b, score in candidate_pairs(chunks, docs, retriever, covered):
        res = llm.complete_json("contradiction_prompt", {
            "doc_a": a.doc_name, "text_a": f"{a.section}\n{a.text}",
            "doc_b": b.doc_name, "text_b": f"{b.section}\n{b.text}",
        })
        if res.get("error") or not res.get("contradiction"):
            continue
        conf = float(res.get("confidence", 0.5) or 0.5)
        same_scope = bool(res.get("same_scope", True))
        category = "contradiction" if same_scope and conf >= 0.6 else "needs_review"
        out.append(Finding(
            finding_id=next_id(), category=category,
            severity="High" if category == "contradiction" and conf >= 0.8 else "Medium",
            title=f"{res.get('topic') or a.section} (found by AI)", topic=res.get("topic") or a.section,
            evidence=[
                Evidence(a.doc_id, a.doc_name, a.chunk_id, a.section, res.get("quote_a", ""), a.page),
                Evidence(b.doc_id, b.doc_name, b.chunk_id, b.section, res.get("quote_b", ""), b.page),
            ],
            explanation=res.get("explanation", ""),
            action="Check which document is valid and align the wording.",
            confidence=conf, source="llm", extra={"retrieval_score": round(score, 2)},
        ))
    return out
