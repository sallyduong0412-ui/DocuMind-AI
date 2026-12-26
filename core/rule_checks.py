"""Deterministic checks written in code: they cannot hallucinate.

* extract_facts: pulls (topic, value, unit, scope) from each sentence
  (Vietnamese and English), e.g. "15 ngày phép năm" -> annual_leave = 15 day.
* labour_checks: compares facts with minimums of Bộ luật Lao động 2019
  (Điều 113: >= 12 ngày phép năm; Điều 105: <= 48 giờ/tuần).
  These are flags for HR to check, never legal advice.
* ambiguity_checks / missing_checks: phrase lists and checklists.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Chunk, Document, Evidence, Finding
from .text_utils import sentences

# ---------------------------------------------------------------- topics ----
# Every regex in "all" must match the sentence for the topic to apply.
TOPICS: dict[str, dict] = {
    "annual_leave": {
        "label": "Annual leave",
        "all": [r"nghỉ phép năm|phép năm|nghỉ hằng năm|ngày phép|annual leave|vacation days?|paid leave"],
        "units": {"day"},
        "severity": "High",
    },
    "sick_leave": {
        "label": "Paid sick leave",
        "all": [r"nghỉ ốm|sick leave"],
        "units": {"day"},
        "severity": "Medium",
    },
    "leave_notice": {
        "label": "Leave request notice",
        "all": [r"xin nghỉ|đơn nghỉ|đăng ký nghỉ|yêu cầu nghỉ|leave requests?", r"trước|in advance|prior"],
        "units": {"day", "hour"},
        "severity": "High",
    },
    "remote_days": {
        "label": "Remote days per week",
        "all": [r"từ xa|remote(ly)?|work from home|wfh", r"tuần|week"],
        "units": {"day"},
        "severity": "High",
    },
    "working_hours": {
        "label": "Weekly working hours",
        "all": [r"làm việc|working|work", r"tuần|week"],
        "units": {"hour"},
        "severity": "High",
    },
    "probation": {
        "label": "Probation period",
        "all": [r"thử việc|probation"],
        "units": {"day", "month"},
        "severity": "Medium",
    },
    "lunch_allowance": {
        "label": "Lunch allowance",
        "all": [r"ăn trưa|lunch|meal allowance"],
        "units": {"vnd"},
        "severity": "Medium",
    },
}

NUM = r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"
UNIT_ALIASES = [
    ("day", r"ngày làm việc|working days?|business days?|ngày|days?"),
    ("hour", r"giờ|tiếng|hours?"),
    ("month", r"tháng|months?"),
    ("week", r"tuần|weeks?"),
    ("vnd", r"vnđ|vnd|đồng"),
]
QUANTITY_RE = re.compile(
    NUM + r"\s*(" + "|".join(a for _, a in UNIT_ALIASES) + r")(?![a-zà-ỹ])",
    re.IGNORECASE,
)

# ---------------------------------------------------------------- scopes ----
SCOPES = {
    "part_time": r"bán thời gian|part-time|part time",
    "full_time": r"toàn thời gian|full-time|full time",
    "manager": r"cấp quản lý|vị trí quản lý|trưởng phòng|\bmanagers\b|management staff",
    "engineering": r"khối kỹ thuật|kỹ sư|engineering|engineers?",
    "seasonal": r"thời vụ|seasonal|cộng tác viên|contractors?",
    "warehouse": r"bộ phận kho|nhân viên kho|warehouse",
    "sales": r"kinh doanh|sales",
    "probation_staff": r"đang thử việc|nhân viên thử việc|probationary",
}


@dataclass
class Fact:
    topic: str
    value: float
    unit: str
    scope: str  # "all" or a tag from SCOPES
    sentence: str
    chunk: Chunk


def _unit_of(raw: str) -> str:
    raw = raw.lower()
    for unit, alias in UNIT_ALIASES:
        if re.fullmatch(alias, raw, flags=re.IGNORECASE):
            return unit
    return raw


def _value_of(raw: str, unit: str) -> float:
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
        return float(re.sub(r"[.,]", "", raw))
    return float(raw.replace(",", "."))


def detect_scope(sentence: str, topic: str) -> str:
    s = sentence.lower()
    for tag, pat in SCOPES.items():
        if tag == "probation_staff" and topic == "probation":
            continue
        if re.search(pat, s):
            return tag
    return "all"


def scope_relation(a: str, b: str) -> str:
    if a == b:
        return "same"
    if "all" in (a, b):
        return "general_vs_specific"
    return "disjoint"


def extract_facts(chunks: list[Chunk]) -> list[Fact]:
    facts: list[Fact] = []
    for c in chunks:
        for sent in sentences(c.text):
            low = sent.lower()
            for topic, spec in TOPICS.items():
                kw_hits = [re.search(p, low) for p in spec["all"]]
                if not all(kw_hits):
                    continue
                kw_pos = kw_hits[0].start()
                cands = []
                for m in QUANTITY_RE.finditer(sent):
                    unit = _unit_of(m.group(2))
                    if unit in spec["units"]:
                        cands.append((m.start(), _value_of(m.group(1), unit), unit))
                if not cands:
                    continue
                after = [c_ for c_ in cands if c_[0] >= kw_pos]
                _, value, unit = (after or cands)[0] if after else cands[-1]
                facts.append(Fact(topic, value, unit, detect_scope(sent, topic), sent, c))
    return facts


def fmt_value(f: Fact) -> str:
    v = int(f.value) if float(f.value).is_integer() else f.value
    unit = {"day": "days", "hour": "hours", "month": "months", "week": "weeks", "vnd": "VND"}[f.unit]
    if f.unit == "vnd":
        return f"{int(f.value):,} VND"
    return f"{v} {unit}"


SCOPE_LABEL = {
    "all": "all employees", "part_time": "part-time staff",
    "full_time": "full-time staff", "manager": "managers",
    "engineering": "engineering staff", "seasonal": "seasonal staff",
    "warehouse": "warehouse staff", "sales": "sales staff",
    "probation_staff": "staff on probation",
}


def evidence_from_fact(f: Fact) -> Evidence:
    return Evidence(
        doc_id=f.chunk.doc_id, doc_name=f.chunk.doc_name, chunk_id=f.chunk.chunk_id,
        section=f.chunk.section, quote=f.sentence, page=f.chunk.page,
    )


# ------------------------------------------------------------ labour law ----
LABOUR_RULES = [
    # (topic, unit, test, legal text)
    ("annual_leave", "day", lambda v: v < 12,
     "Vietnam Labour Code 2019, Article 113(1): an employee with 12 full months of service under normal "
     "conditions is entitled to at least 12 working days of annual leave."),
    ("working_hours", "hour", lambda v: v > 48,
     "Vietnam Labour Code 2019, Article 105: normal working hours must not exceed 48 hours per week."),
]
DISCLAIMER = "This is a flag for HR to check, not legal advice."


def labour_checks(facts: list[Fact], docs: dict[str, Document], next_id) -> list[Finding]:
    out = []
    for f in facts:
        if docs[f.chunk.doc_id].role == "previous":
            continue
        for topic, unit, bad, law in LABOUR_RULES:
            if f.topic == topic and f.unit == unit and bad(f.value):
                out.append(Finding(
                    finding_id=next_id(), category="labour", severity="High",
                    title=f"{TOPICS[topic]['label']}: {fmt_value(f)} for {SCOPE_LABEL[f.scope]}",
                    topic=TOPICS[topic]["label"],
                    evidence=[evidence_from_fact(f)],
                    explanation=f"The policy states {fmt_value(f)}, which may not meet the legal standard. {law}",
                    action=f"Check against the law and with your legal team. {DISCLAIMER}",
                    confidence=0.9,
                    extra={"law": law, "value": f.value, "topic_key": topic},
                ))
    return out


# ------------------------------------------------------------- ambiguity ----
AMBIGUOUS = [
    (r"sớm nhất có thể|as soon as possible|asap", "No concrete deadline.",
     "State a number of days, e.g. \"at least 3 working days before the leave starts, except in emergencies\"."),
    (r"khi cần thiết|when necessary|if needed", "Does not say who decides what is necessary.",
     "State the exact conditions and who decides."),
    (r"\bhợp lý\b|reasonable", "\"Reasonable\" can be read in many ways.",
     "Replace it with a measurable criterion (days, amount, percentage)."),
    (r"kịp thời|in a timely manner|promptly", "No concrete deadline.",
     "State a deadline (e.g. within 2 working days)."),
    (r"tùy trường hợp|case by case|tùy từng trường hợp", "No criteria for applying it.",
     "List the cases and how each one is handled."),
]


def ambiguity_checks(chunks: list[Chunk], docs: dict[str, Document], next_id) -> list[Finding]:
    out = []
    for c in chunks:
        if docs[c.doc_id].role == "previous":
            continue
        for sent in sentences(c.text):
            for pat, why, fix in AMBIGUOUS:
                m = re.search(pat, sent, flags=re.IGNORECASE)
                if m:
                    out.append(Finding(
                        finding_id=next_id(), category="ambiguous", severity="Low",
                        title=f"Vague wording \"{m.group(0)}\"", topic=c.section,
                        evidence=[Evidence(c.doc_id, c.doc_name, c.chunk_id, c.section, sent, c.page)],
                        explanation=why, action=f"Suggested rewrite: {fix} DocuMind never edits the original document.",
                        confidence=0.7,
                    ))
                    break
    return out


# --------------------------------------------------------------- missing ----
GENERAL_CHECKLIST = [
    ("Effective date", r"hiệu lực|effective (date|from|on)|takes effect|áp dụng từ ngày|appl(y|ies) from"),
    ("Approver or responsible owner", r"phê duyệt|approv|chịu trách nhiệm|responsible|ban hành"),
]
TYPE_CHECKLISTS = {
    "leave": (r"nghỉ phép|nghi phep|leave", [
        ("Leave request deadline", r"báo trước|in advance|trước ít nhất|prior notice"),
        ("Emergency leave procedure", r"khẩn cấp|đột xuất|emergenc|urgent"),
    ]),
    "remote": (r"từ xa|tu xa|remote", [
        ("Security rules for remote work", r"bảo mật|vpn|security"),
        ("Allowed devices", r"thiết bị|laptop|device"),
    ]),
}


def missing_checks(chunks: list[Chunk], docs: dict[str, Document], next_id) -> list[Finding]:
    out = []
    by_doc: dict[str, list[Chunk]] = {}
    for c in chunks:
        by_doc.setdefault(c.doc_id, []).append(c)
    for doc_id, cs in by_doc.items():
        doc = docs[doc_id]
        if doc.role == "previous":
            continue
        full = " ".join(f"{c.section} {c.text}" for c in cs).lower()
        checklist = list(GENERAL_CHECKLIST)
        for _, (detect, items) in TYPE_CHECKLISTS.items():
            if re.search(detect, doc.family) or re.search(detect, cs[0].section.lower()):
                checklist += items
        for label, pat in checklist:
            if not re.search(pat, full):
                out.append(Finding(
                    finding_id=next_id(), category="missing", severity="Medium",
                    title=f"Missing: {label}", topic=label, evidence=[],
                    explanation=f"Checked {len(cs)} chunks of \"{doc.name}\" and found nothing about {label.lower()}.",
                    action="Add this item, or state which other document covers it.",
                    confidence=0.8, extra={"doc_name": doc.name, "doc_id": doc_id},
                ))
    return out
