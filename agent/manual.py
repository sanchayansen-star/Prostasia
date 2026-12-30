"""The servicing manual as a versioned corpus: every text of every section, with the dates it was in force.

Retrieval filters this corpus to the texts in force on a date before ranking anything, so an answer
about a February case uses the February manual. Each text has a SHA-256 fingerprint; the evidence
packet records the fingerprints the model saw, and a replay checks they still match the archive.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1] / "context"
MANUAL = ROOT / "bank_procedures.md"
HISTORY = ROOT / "manual_history.yaml"
FOREVER = "9999-12-31"


@dataclass(frozen=True)
class Passage:
    """One text of one manual section, as it stood between two dates (inclusive)."""

    section: str
    title: str
    text: str
    version: str
    effective_from: str
    effective_to: str = FOREVER

    @property
    def sha256(self) -> str:
        return hashlib.sha256(f"{self.section}\n{self.title}\n{self.text}".encode()).hexdigest()

    @property
    def key(self) -> str:
        return f"{self.section}@{self.version}"

    def in_force(self, on: str) -> bool:
        return self.effective_from <= on <= self.effective_to


def _current_sections() -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    current: list[str] = []
    head = None
    for line in MANUAL.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^### (BP-[\d.]+) (.+)$", line)
        if m:
            if head:
                out.append((head[0], head[1], " ".join(current).strip()))
            head, current = (m.group(1), m.group(2)), []
        elif head and not line.startswith("## "):
            current.append(line)
    if head:
        out.append((head[0], head[1], " ".join(current).strip()))
    return out


@lru_cache(maxsize=1)
def history() -> dict:
    return yaml.safe_load(HISTORY.read_text(encoding="utf-8"))


def versions() -> list[dict]:
    return sorted(history()["versions"], key=lambda v: v["effective_from"])


def current_version() -> str:
    return versions()[-1]["version"]


def version_on(on: str) -> str | None:
    """The manual version in force on a date (ISO yyyy-mm-dd), or None before the first edition."""
    live = [v for v in versions() if v["effective_from"] <= on]
    return live[-1]["version"] if live else None


def _day_after(iso: str) -> str:
    return (date.fromisoformat(iso) + timedelta(days=1)).isoformat()


@lru_cache(maxsize=1)
def corpus() -> tuple[Passage, ...]:
    """Every text of every section, current and superseded."""
    h = history()
    first = versions()[0]["effective_from"]
    old = [Passage(s["section"], s["title"], " ".join(s["text"].split()), s["version"],
                   s["effective_from"], s["effective_to"]) for s in h.get("superseded", [])]
    introduced = {i["section"]: i for i in h.get("introduced", [])}
    out = list(old)
    for section, title, text in _current_sections():
        earlier = [p for p in old if p.section == section]
        if earlier:
            start = _day_after(max(p.effective_to for p in earlier))
        elif section in introduced:
            start = introduced[section]["effective_from"]
        else:
            start = first
        out.append(Passage(section, title, text, version_on(start) or versions()[0]["version"], start))
    return tuple(sorted(out, key=lambda p: (p.section, p.effective_from)))


def in_force(on: str | None = None) -> tuple[Passage, ...]:
    """The texts in force on a date; today if no date is given."""
    on = on or date.today().isoformat()
    return tuple(p for p in corpus() if p.in_force(on))


def text_of(key: str) -> Passage | None:
    """Look up one archived text by `section@version`."""
    return next((p for p in corpus() if p.key == key), None)


def fingerprint(passages: tuple[Passage, ...] | list[Passage]) -> str:
    """A short fingerprint of a set of texts, used to key embedding caches and vector indexes."""
    h = hashlib.sha256("".join(sorted(p.sha256 for p in passages)).encode()).hexdigest()
    return h[:16]
