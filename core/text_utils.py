"""Small text helpers used by several modules (Vietnamese-safe)."""
from __future__ import annotations

import re
import unicodedata

_SPACES = re.compile(r"\s+")
_SENT_SPLIT = re.compile(r"(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bMrs\.)(?<=[.!?;:])\s+(?=[A-ZÀ-Ỹ0-9\"“(])|\n+")


def nfc(text: str) -> str:
    """Normalise Vietnamese text to NFC so the same letter is always one code point."""
    return unicodedata.normalize("NFC", text or "")


def clean(text: str) -> str:
    """NFC + collapse whitespace. Used before storing or comparing text."""
    return _SPACES.sub(" ", nfc(text)).strip()


def norm_for_match(text: str) -> str:
    """Lower-case, NFC, unify quotes/dashes, collapse spaces: used to verify quotes."""
    t = clean(text).lower()
    t = t.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    t = t.replace("–", "-").replace("—", "-")
    return t


def sentences(text: str) -> list[str]:
    parts = [clean(p) for p in _SENT_SPLIT.split(nfc(text))]
    return [p for p in parts if len(p) > 2]


def family_key(name: str) -> str:
    """'So tay nhan vien 2025.docx' and '... 2026.pdf' -> same family key."""
    base = re.sub(r"\.(pdf|docx)$", "", name, flags=re.I)
    base = re.sub(r"[_\-]+", " ", base)
    base = re.sub(r"\b(19|20)\d{2}\b", " ", base)
    base = re.sub(r"\b(v|ver|version|phiên bản|ban)\s*\d+(\.\d+)*\b", " ", base, flags=re.I)
    return clean(base).lower()


def guess_version(name: str) -> str:
    m = re.search(r"(?<!\d)((19|20)\d{2})(?!\d)", name)
    return m.group(1) if m else ""
