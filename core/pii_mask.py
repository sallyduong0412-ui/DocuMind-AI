"""Mask personal data before any text leaves the laptop (NFR2, Luật BVDLCN 91/2025).

Masks: e-mail, Vietnamese phone numbers, 9/12-digit ID numbers (CMND/CCCD),
and person names that follow a title (Ông, Bà, Anh, Chị, Mr., Ms. ...) or a
"Họ tên:" / "Full name:" label. The mapping stays in memory so quotes returned
by the LLM can be restored and verified against the original text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

UPPER = "A-ZÀÁẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬĐÈÉẺẼẸÊẾỀỂỄỆÌÍỈĨỊÒÓỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÙÚỦŨỤƯỨỪỬỮỰỲÝỶỸỴ"
LOWER = "a-zàáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ"
NAME = rf"[{UPPER}][{LOWER}]+(?: [{UPPER}][{LOWER}]+){{1,3}}"
TITLES = r"Ông|ông|Bà|bà|Anh|anh|Chị|chị|Mr\.|Ms\.|Mrs\.|Dr\.|Họ tên:|Họ và tên:|Full name:"

# (kind, pattern, group holding the personal value)
PATTERNS: list[tuple[str, re.Pattern, int]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), 0),
    ("PHONE", re.compile(r"(?<!\d)(?:\+84|0)(?:[\s.-]?\d){9}(?!\d)"), 0),
    ("ID", re.compile(r"(?<!\d)(?:\d{12}|\d{9})(?!\d)"), 0),
    ("NAME", re.compile(rf"\b(?:{TITLES})\s+({NAME})"), 1),
]


@dataclass
class Masker:
    """Keeps one consistent placeholder per distinct value for a whole run."""
    mapping: dict[str, str] = field(default_factory=dict)  # placeholder -> original
    reverse: dict[str, str] = field(default_factory=dict)  # original -> placeholder
    counts: dict[str, int] = field(default_factory=dict)

    def _placeholder(self, kind: str, value: str) -> str:
        if value in self.reverse:
            return self.reverse[value]
        self.counts[kind] = self.counts.get(kind, 0) + 1
        ph = f"[{kind}_{self.counts[kind]}]"
        self.mapping[ph] = value
        self.reverse[value] = ph
        return ph

    def mask(self, text: str) -> str:
        out = text
        for kind, pat, grp in PATTERNS:
            def repl(m, kind=kind, grp=grp):
                if grp == 0:
                    return self._placeholder(kind, m.group(0))
                whole, value = m.group(0), m.group(grp)
                return whole[: m.start(grp) - m.start(0)] + self._placeholder(kind, value)
            out = pat.sub(repl, out)
        return out

    def unmask(self, text: str) -> str:
        out = text
        for ph, value in self.mapping.items():
            out = out.replace(ph, value)
        return out


def find_pii(text: str) -> list[tuple[str, str]]:
    """Return (kind, value) for every PII match: used by the T3 test."""
    found = []
    for kind, pat, grp in PATTERNS:
        found += [(kind, m.group(grp)) for m in pat.finditer(text)]
    return found
