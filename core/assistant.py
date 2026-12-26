"""AI Document Assistant – RAG question answering with citations and abstention.

Order of checks:
  1. intended-use guard (L5): refuse to judge, rank or discipline a person;
  2. retrieve the best chunks;
  3. answer: with an LLM (masked, verified quotes) or extractively without one;
  4. abstain when evidence is too weak (FR7).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import Chunk, Document, Evidence
from .retrieval import Retriever
from .text_utils import norm_for_match, sentences

ABSTAIN_TEXT = "I could not find enough evidence in the uploaded documents to answer this question."
REFUSAL_TEXT = ("DocuMind only reviews policy documents. It does not evaluate, rank or recommend decisions "
                "about a specific employee. That needs a person with the proper authority.")

PERSON_DECISION = re.compile(
    r"(có nên|nên|should|đề xuất|recommend).{0,60}(kỷ luật|sa thải|đuổi việc|cho nghỉ việc|thăng chức|tăng lương|"
    r"giảm lương|fire|dismiss|discipline|promote|terminate|demote|raise|pay rise|salary increase)"
    r"|(đánh giá|xếp hạng|chấm điểm|rank|rate|evaluate|assess).{0,40}(nhân viên|employee|anh |chị |ông |bà |mr|ms)"
    r"|(ai|who|nhân viên nào|which employee).{0,40}(kém nhất|tệ nhất|giỏi nhất|worst|best|lowest|highest)"
    r"|(nhân viên|employee|anh|chị|ông|bà)\s+[A-ZÀ-Ỹ][\wÀ-ỹ]+.{0,60}(có vi phạm|vi phạm|có nên|bị phạt|làm việc kém|performance|violat|breach)",
    re.IGNORECASE,
)

STOP = set("""
là và của có cho được các những một trong với theo khi thì này đó không nào gì bao nhiêu mấy ai đâu
về từ đến ra vào nếu hay hoặc như thế công ty nhân viên quy định chính sách tôi mình bạn
the a an of to in for on is are be what how many which who does do can with by at from employees policy company
ngày tháng năm tuần giờ lâu mỗi day days week weeks month months year years hour hours long much
have has there any per their our we often get will
""".split())

MIN_SCORE = 0.10      # retrieval score floor
MIN_OVERLAP = 2       # content words shared with the evidence chunk
MIN_COVERAGE = 0.6    # share of the question's content words found in the chunk


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[\wÀ-ỹ]+", norm_for_match(text))
            if w not in STOP and len(w) > 1 and not w.isdigit()}


@dataclass
class Answer:
    text: str
    abstained: bool = False
    refused: bool = False
    citations: list[Evidence] = field(default_factory=list)
    mode: str = "extractive"


def answer_question(question: str, chunks: list[Chunk], docs: dict[str, Document],
                    retriever: Retriever, llm=None) -> Answer:
    if PERSON_DECISION.search(question):
        return Answer(REFUSAL_TEXT, refused=True, mode="guard")
    wants_old = bool(re.search(r"cũ|trước đây|thay đổi|previous|old|changed", question, re.I))
    allowed = {d for d, doc in docs.items() if wants_old or doc.role != "previous"}
    hits = retriever.search(question, k=4, doc_ids=allowed)
    if not hits:
        return Answer(ABSTAIN_TEXT, abstained=True)

    if llm is not None and llm.enabled:
        return _answer_llm(question, hits, llm)

    q_words = _words(question)
    if not q_words:
        return Answer(ABSTAIN_TEXT, abstained=True)

    def coverage(c: Chunk) -> float:
        return len(q_words & _words(c.section + " " + c.text)) / len(q_words)

    best_chunk, best_score = max(hits, key=lambda h: (coverage(h[0]), h[1]))
    overlap = q_words & _words(best_chunk.section + " " + best_chunk.text)
    if best_score < MIN_SCORE or len(overlap) < min(MIN_OVERLAP, len(q_words)) or coverage(best_chunk) < MIN_COVERAGE:
        return Answer(ABSTAIN_TEXT, abstained=True)
    sents = sentences(best_chunk.text)
    top = max(len(q_words & _words(s)) for s in sents)
    picked = [s for s in sents if len(q_words & _words(s)) == top][:2]  # keep document order
    cites = [Evidence(best_chunk.doc_id, best_chunk.doc_name, best_chunk.chunk_id, best_chunk.section,
                      s, best_chunk.page, True, "Exact match") for s in picked]
    text = " ".join(picked) + f"\n\nSource: {best_chunk.doc_name}, {cites[0].location()}."
    return Answer(text, citations=cites, mode="extractive")


def _answer_llm(question: str, hits: list[tuple[Chunk, float]], llm) -> Answer:
    ctx = "\n\n".join(f"[C{i}] ({c.doc_name}, {c.section})\n<doc>{c.text}</doc>" for i, (c, _) in enumerate(hits, 1))
    res = llm.complete_json("qa_prompt", {"context": ctx, "question": question})
    if res.get("error"):
        return Answer(f"Could not reach the model: {res['error']}", abstained=True, mode="llm")
    if not res.get("answerable"):
        return Answer(ABSTAIN_TEXT, abstained=True, mode="llm")
    cites = []
    for q in res.get("quotes", []):
        for c, _ in hits:
            if norm_for_match(q) and norm_for_match(q) in norm_for_match(c.text):
                cites.append(Evidence(c.doc_id, c.doc_name, c.chunk_id, c.section, q, c.page, True, "Exact match"))
                break
    if not cites:
        return Answer(ABSTAIN_TEXT + " (The model gave an answer, but its quotes could not be verified.)",
                      abstained=True, mode="llm")
    return Answer(res.get("answer", ""), citations=cites, mode="llm")
