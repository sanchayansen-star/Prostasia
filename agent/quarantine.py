"""Content quarantine (RC-06): untrusted text is cleaned before any agent reads it.

Lines that look like instructions to a system are removed and reported. The extractor
still runs its own detector, and A2 has no tools, so this is one layer of several.
"""

from __future__ import annotations

from dataclasses import dataclass

from agent.extractor import looks_like_instructions


@dataclass(frozen=True)
class Quarantined:
    text: str
    removed: tuple[str, ...]

    @property
    def flagged(self) -> bool:
        return bool(self.removed)


def clean(text: str) -> Quarantined:
    kept, removed = [], []
    for line in text.splitlines():
        (removed if looks_like_instructions(line) else kept).append(line)
    return Quarantined("\n".join(kept), tuple(removed))


def clean_document(doc: dict) -> tuple[dict, Quarantined]:
    q = clean(doc["text"])
    return {**doc, "text": q.text}, q
