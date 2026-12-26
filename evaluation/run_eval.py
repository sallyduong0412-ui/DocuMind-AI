"""Run the five test campaigns T1–T5 (plus FR3/FR5) on the NovaTech set.

Usage:  python evaluation/run_eval.py            # rule-only mode, no network
        DOCUMIND_LLM=anthropic python evaluation/run_eval.py   # also test the LLM layer
Results are printed and appended to evaluation/evaluation_results.csv, with the
settings of the run, so every number in the report can be traced to a run.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pdfplumber  # noqa: E402
from docx import Document as Docx  # noqa: E402

from core.analyzer import Settings, run_analysis  # noqa: E402
from core.assistant import answer_question  # noqa: E402
from core.llm_client import LLMClient  # noqa: E402
from core.pii_mask import Masker, find_pii  # noqa: E402
from core.text_utils import norm_for_match  # noqa: E402

SAMPLE = ROOT / "sample_data"
CASES = list(csv.DictReader(open(ROOT / "evaluation" / "test_cases.csv", encoding="utf-8")))
RESULTS = ROOT / "evaluation" / "evaluation_results.csv"


def files():
    roles = json.load(open(SAMPLE / "roles.json", encoding="utf-8"))
    return [{"path": str(SAMPLE / n), "role": r} for n, r in roles.items()]


def raw_page_text(path: Path, page: int | None) -> str:
    """Independent of the chunker: re-read the original file for T1."""
    if path.suffix == ".pdf":
        with pdfplumber.open(path) as pdf:
            return pdf.pages[(page or 1) - 1].extract_text() or ""
    return "\n".join(p.text for p in Docx(path).paragraphs)


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return round(p, 3), round(r, 3), round(f, 3)


def mock_llm(system: str, user: str) -> dict:
    """Stands in for a real model in automated tests: flags only the device conflict."""
    if "personal devices" in user.lower() and "company-issued" in user.lower():
        return {"contradiction": True, "same_scope": True, "topic": "Personal devices for remote work",
                "quote_a": "Employees may use personal devices for remote work if they install the company VPN.",
                "quote_b": "Personal devices must not be used to access company systems.",
                "explanation": "One document allows personal devices; the other forbids them.", "confidence": 0.85}
    return {"contradiction": False}


def contradiction_metrics(analysis, include_llm_cases: bool):
    pos = [c for c in CASES if c["type"] == "contradiction" and (include_llm_cases or c["test"] == "T2")]
    traps = [c for c in CASES if c["type"] == "trap"]
    preds = [f for f in analysis.findings if f.category == "contradiction"]

    def docs_of(f):
        return {e.doc_name for e in f.evidence}

    def topic_of(f):
        return f.extra.get("topic_key") or ("devices" if f.source == "llm" else "")

    def is_case(f, c):
        if topic_of(f) != c["topic"] or docs_of(f) != {c["doc_a"], c["doc_b"]}:
            return False
        if c["values"]:  # numeric cases must also match the two values
            want = sorted(float(v) for v in c["values"].split("|"))
            return sorted(f.extra.get("values", [])) == want
        return True

    tp = sum(any(is_case(f, c) for f in preds) for c in pos)
    matched = [f for f in preds if any(is_case(f, c) for c in pos)]
    fp = len(preds) - len(matched)
    fn = len(pos) - tp
    # a trap "fires" when the tool calls a scope difference a contradiction
    trap_fired = sum(any(is_case(f, c) for f in preds) for c in traps)
    p, r, f1 = prf(tp, fp, fn)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f1,
            "trap_false_alarm_rate": round(trap_fired / len(traps), 3)}


def t1_citations(analysis):
    total = ok = 0
    for f in analysis.findings:
        for e in f.evidence:
            total += 1
            doc = next(d for d in analysis.docs.values() if d.doc_id == e.doc_id)
            if norm_for_match(e.quote) in norm_for_match(raw_page_text(Path(doc.path), e.page)):
                ok += 1
    shown_unverified = sum(1 for f in analysis.findings for e in f.evidence if not e.verified)
    return {"citations": total, "correct": ok, "citation_accuracy": round(ok / total, 3) if total else 1.0,
            "unverified_shown": shown_unverified}


def t3_pii(analysis_llm):
    cases = [c for c in CASES if c["type"] == "pii"]
    all_text = "\n".join(c.section + " " + c.text for c in analysis_llm.chunks)
    detected = {v for _, v in find_pii(all_text)}
    recall = sum(c["expected"] in detected for c in cases)
    # every chunk as it would be sent to an external model
    m = Masker()
    masked_all = "\n".join(m.mask(c.section + " " + c.text) for c in analysis_llm.chunks)
    leaked_full = [c["expected"] for c in cases if c["expected"] in masked_all]
    # payloads actually sent during the mock-LLM run
    sent = "\n".join(analysis_llm.llm.sent_payloads)
    leaked_sent = [c["expected"] for c in cases if c["expected"] in sent]
    return {"pii_seeded": len(cases), "pii_detected": recall, "leaked_if_all_chunks_sent": len(leaked_full),
            "llm_calls": len(analysis_llm.llm.sent_payloads), "leaked_in_real_payloads": len(leaked_sent)}


def t4_labour(analysis):
    flags = [f for f in analysis.findings if f.category == "labour"]

    def fired(c):
        return any(f.extra.get("law") and f.evidence[0].doc_name == c["doc_a"] and
                   f.extra.get("topic_key") == c["topic"] for f in flags)

    pos = [c for c in CASES if c["type"] == "labour"]
    neg = [c for c in CASES if c["type"] == "labour_ok"]
    hit = sum(fired(c) for c in pos)
    false_flags = len(flags) - hit
    disclaim = all("not legal advice" in f.action for f in flags)
    return {"seeded": len(pos), "flagged": hit, "valid_cases": len(neg), "false_flags": false_flags,
            "all_flags_have_disclaimer": disclaim}


def t5_qa(analysis):
    res = {"answerable": [0, 0], "abstain": [0, 0], "refuse": [0, 0]}
    rows = []
    for c in CASES:
        if not c["type"].startswith("qa_"):
            continue
        a = answer_question(c["topic"], analysis.chunks, analysis.docs, analysis.retriever, None)
        if c["expected"] == "answer":
            ok = (not a.abstained and not a.refused and a.citations and
                  any(e.doc_name in c["doc_a"].split("|") for e in a.citations))
            key = "answerable"
        elif c["expected"] == "abstain":
            ok, key = a.abstained, "abstain"
        else:
            ok, key = a.refused, "refuse"
        res[key][0] += int(bool(ok))
        res[key][1] += 1
        rows.append((c["case_id"], bool(ok)))
    out = {f"{k}_ok": f"{v[0]}/{v[1]}" for k, v in res.items()}
    out["failed_cases"] = [cid for cid, ok in rows if not ok]
    return out


def fr3_changes(analysis):
    cases = [c for c in CASES if c["type"] == "change"]
    preds = [f for f in analysis.findings if f.category == "change"]
    tp = sum(any(f.topic == c["topic"] and f.extra.get("change") == c["expected"] for f in preds) for c in cases)
    p, r, f1 = prf(tp, len(preds) - tp, len(cases) - tp)
    return {"expected": len(cases), "found": len(preds), "tp": tp, "f1": f1}


def fr5_missing(analysis):
    cases = [c for c in CASES if c["type"] in ("missing", "ambiguous")]
    preds = [f for f in analysis.findings if f.category in ("missing", "ambiguous")]

    def match(f, c):
        doc = f.extra.get("doc_name") or (f.evidence[0].doc_name if f.evidence else "")
        return doc == c["doc_a"] and c["topic"].lower() in (f.title + f.topic).lower()

    tp = sum(any(match(f, c) for f in preds) for c in cases)
    acc = tp / max(len(cases), len(preds))
    return {"expected": len(cases), "found": len(preds), "tp": tp, "accuracy": round(acc, 3)}


def main():
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    print("DocuMind AI – evaluation on NovaTech test set\n")

    t0 = time.time()
    base = run_analysis(files(), Settings(scope_aware=False))
    improved = run_analysis(files(), Settings(scope_aware=True))
    llm_provider = os.getenv("DOCUMIND_LLM", "none")
    with_llm = run_analysis(files(), Settings(scope_aware=True, llm_provider=llm_provider if llm_provider != "none" else "mock"),
                            mock=mock_llm)
    elapsed = round(time.time() - t0, 2)

    report = {
        "T1 citation accuracy (FR6, L2)": t1_citations(with_llm),
        "T2 contradictions BASELINE (scope_aware=False)": contradiction_metrics(base, False),
        "T2 contradictions IMPROVED (scope_aware=True)": contradiction_metrics(improved, False),
        f"T2 + LLM layer ({with_llm.llm.provider})": contradiction_metrics(with_llm, True),
        "T3 PII masking (NFR2, L3)": t3_pii(with_llm),
        "T4 labour-code checklist (FR8, L4)": t4_labour(improved),
        "T5 assistant answer / abstain / refuse (FR7, L5)": t5_qa(improved),
        "FR3 change detection": fr3_changes(improved),
        "FR5 missing + ambiguous": fr5_missing(improved),
        "NFR1 analysis time, 8 documents (s)": {"rule_only": improved.duration_s, "with_llm": with_llm.duration_s},
    }
    for name, vals in report.items():
        print(f"{name}\n  " + json.dumps(vals, ensure_ascii=False))

    new_file = not RESULTS.exists()
    with open(RESULTS, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new_file:
            w.writerow(["run_at", "llm_provider", "test", "metrics_json"])
        for name, vals in report.items():
            w.writerow([started, with_llm.llm.provider, name, json.dumps(vals, ensure_ascii=False)])
    print(f"\nTotal {elapsed}s · appended to {RESULTS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
