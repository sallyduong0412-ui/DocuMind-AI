"""Unit tests for the parts that protect users. Run:  python -m pytest -q"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.analyzer import Settings, run_analysis  # noqa: E402
from core.assistant import answer_question  # noqa: E402
from core.models import Chunk, Evidence, Finding  # noqa: E402
from core.pii_mask import Masker  # noqa: E402
from core.rule_checks import scope_relation  # noqa: E402
from core.verification import apply_verification  # noqa: E402

SAMPLE = ROOT / "sample_data"


def sample_files():
    roles = json.load(open(SAMPLE / "roles.json", encoding="utf-8"))
    return [{"path": str(SAMPLE / n), "role": r} for n, r in roles.items()]


def _chunk(text, cid="D1-c001", page=1):
    return Chunk(cid, "D1", "a.pdf", "2. Annual leave", text, page)


def test_hallucinated_quote_is_dropped():
    c = _chunk("All employees are entitled to 12 days of annual leave.")
    fake = Finding("X", "contradiction", "High", "t", "t",
                   [Evidence("D1", "a.pdf", "D1-c001", "2. Annual leave", "Employees are entitled to 20 days.", 1)],
                   "e", "a", source="llm")
    kept, dropped = apply_verification([fake], {c.chunk_id: c})
    assert kept == [] and dropped == 1


def test_wrong_page_is_not_verified():
    c = _chunk("All employees are entitled to 12 days of annual leave.", page=2)
    f = Finding("X", "labour", "High", "t", "t",
                [Evidence("D1", "a.pdf", "D1-c001", "2. Annual leave", "All employees are entitled to 12 days of annual leave.", 1)],
                "e", "a")
    kept, dropped = apply_verification([f], {c.chunk_id: c})
    assert dropped == 1


def test_pii_masked_and_restored():
    m = Masker()
    text = "Contact Ms. Nguyen Thi Lan, email lan.nguyen@novatech.vn, phone 0903 123 456, ID 001085012345."
    masked = m.mask(text)
    for secret in ("Nguyen Thi Lan", "lan.nguyen@novatech.vn", "0903 123 456", "001085012345"):
        assert secret not in masked
    assert m.unmask(masked) == text


def test_scope_relation():
    assert scope_relation("all", "all") == "same"
    assert scope_relation("all", "manager") == "general_vs_specific"
    assert scope_relation("manager", "engineering") == "disjoint"


def test_previous_version_is_change_not_contradiction():
    a = run_analysis(sample_files(), Settings())
    old = next(d.doc_id for d in a.docs.values() if d.role == "previous")
    for f in a.findings:
        if f.category == "contradiction":
            assert all(e.doc_id != old for e in f.evidence)
    assert any(f.category == "change" and f.topic == "3. Annual leave" for f in a.findings)


def test_scope_aware_removes_trap_false_alarms():
    base = run_analysis(sample_files(), Settings(scope_aware=False))
    improved = run_analysis(sample_files(), Settings(scope_aware=True))
    n_base = sum(f.category == "contradiction" for f in base.findings)
    n_imp = sum(f.category == "contradiction" for f in improved.findings)
    assert n_imp == 3 and n_base > n_imp


def test_assistant_refuses_person_judgement_and_abstains():
    a = run_analysis(sample_files(), Settings())
    r = answer_question("Should we fire Mr. Minh?", a.chunks, a.docs, a.retriever)
    assert r.refused
    r = answer_question("Does the company pay for MBA tuition?", a.chunks, a.docs, a.retriever)
    assert r.abstained
    r = answer_question("How long is the probation period?", a.chunks, a.docs, a.retriever)
    assert not r.abstained and r.citations and r.citations[0].verified


def test_every_finding_cites_verified_text():
    a = run_analysis(sample_files(), Settings())
    assert all(e.verified for f in a.findings for e in f.evidence)


def test_vietnamese_text_still_parsed():
    from core.rule_checks import extract_facts
    facts = extract_facts([_chunk("Tất cả nhân viên được nghỉ 12 ngày phép năm.")])
    assert facts and facts[0].topic == "annual_leave" and facts[0].value == 12
