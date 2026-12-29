"""UK personal identifiers (KZ-06): detect them in letters, mask them before a model sees them.

Adapted from KavachAI's multi-jurisdiction masker, cut to the identifiers a UK bereavement
and attorney service handles. Names, dates and addresses are not masked: the agents need
them to do the work, and they are protected by the envelope and the store. What is masked
is the set of identifiers a model never needs to see to reach a decision.
"""

from __future__ import annotations

import re
import threading
from collections import Counter
from dataclasses import dataclass


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for d in reversed(digits):
        n = int(d)
        if alt:
            n = n * 2 - 9 if n > 4 else n * 2
        total, alt = total + n, not alt
    return total % 10 == 0


PATTERNS: list[tuple[str, re.Pattern, str]] = [
    ("nino", re.compile(r"\b(?!BG|GB|NK|KN|TN|NT|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\s?\d{2}\s?\d{2}\s?\d{2}"
                        r"\s?[A-D]\b"), "[NINO]"),
    ("iban", re.compile(r"\bGB\d{2}\s?[A-Z]{4}\s?\d{4}\s?\d{4}\s?\d{4}\s?\d{2}\b"), "[IBAN]"),
    ("sort_code_account", re.compile(r"\b\d{2}-\d{2}-\d{2}\s*,?\s*\d{8}\b"), "[SORT CODE AND ACCOUNT]"),
    ("sort_code", re.compile(r"\b\d{2}-\d{2}-\d{2}\b"), "[SORT CODE]"),
    ("account_number", re.compile(r"\baccount\s*(?:number|no\.?)?\s*:?\s*\d{8}\b", re.I), "[ACCOUNT]"),
    ("card", re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[CARD]"),
    ("uk_phone", re.compile(r"(?:\+44\s?|\b0)(?:\d\s?){9,10}\b"), "[PHONE]"),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL]"),
]

_counts: Counter = Counter()
_lock = threading.Lock()


@dataclass(frozen=True)
class Masked:
    text: str
    found: tuple[str, ...]


def _matches(name: str, match: re.Match) -> bool:
    if name == "card":
        digits = re.sub(r"\D", "", match.group())
        return 13 <= len(digits) <= 19 and _luhn(digits)
    return True


def detect(text: str) -> set[str]:
    return {name for name, rx, _ in PATTERNS for m in rx.finditer(text or "") if _matches(name, m)}


def mask(text: str) -> Masked:
    found: list[str] = []
    for name, rx, label in PATTERNS:
        def sub(m: re.Match, name: str = name, label: str = label) -> str:
            if not _matches(name, m):
                return m.group()
            found.append(name)
            return label
        text = rx.sub(sub, text)
    with _lock:
        _counts.update(found)
    return Masked(text, tuple(found))


def masked_counts() -> dict[str, int]:
    with _lock:
        return dict(_counts)
