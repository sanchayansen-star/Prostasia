"""Hybrid retrieval over the bank's procedures manual.

Each `###` section of context/bank_procedures.md is a passage with an id such as BP-2.3.
Two retrievers rank the passages and Reciprocal Rank Fusion combines them:
  - BM25 over words
  - cosine similarity over hashed bag-of-bigram vectors (a stand-in for embeddings that
    needs no model; Week 2 swaps in real embeddings and DocumentDB vector search)
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

MANUAL = Path(__file__).resolve().parents[1] / "context" / "bank_procedures.md"
WORD = re.compile(r"[a-z0-9]+")
DIM = 512


@dataclass(frozen=True)
class Passage:
    section: str
    title: str
    text: str


def tokens(text: str) -> list[str]:
    return WORD.findall(text.lower())


@lru_cache(maxsize=1)
def passages() -> tuple[Passage, ...]:
    out: list[Passage] = []
    current: list[str] = []
    head = None
    for line in MANUAL.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^### (BP-[\d.]+) (.+)$", line)
        if m:
            if head:
                out.append(Passage(head[0], head[1], " ".join(current).strip()))
            head, current = (m.group(1), m.group(2)), []
        elif head and not line.startswith("## "):
            current.append(line)
    if head:
        out.append(Passage(head[0], head[1], " ".join(current).strip()))
    return tuple(out)


def _vector(text: str) -> list[float]:
    toks = tokens(text)
    grams = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:], strict=False)]
    vec = [0.0] * DIM
    for g in grams:
        h = int(hashlib.md5(g.encode(), usedforsecurity=False).hexdigest(), 16)
        vec[h % DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _bm25_rank(query: str, docs: tuple[Passage, ...], k1: float = 1.5, b: float = 0.75) -> list[int]:
    corpus = [tokens(p.title + " " + p.text) for p in docs]
    avg = sum(len(d) for d in corpus) / len(corpus)
    df = Counter(t for d in corpus for t in set(d))
    n = len(corpus)
    scores = []
    q = tokens(query)
    for i, d in enumerate(corpus):
        tf = Counter(d)
        s = 0.0
        for t in q:
            if t not in tf:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / avg))
        scores.append((s, i))
    return [i for _, i in sorted(scores, reverse=True)]


def _vector_rank(query: str, docs: tuple[Passage, ...]) -> list[int]:
    qv = _vector(query)
    scores = [(sum(a * b for a, b in zip(qv, _vector(p.title + " " + p.text), strict=True)), i)
              for i, p in enumerate(docs)]
    return [i for _, i in sorted(scores, reverse=True)]


def search(query: str, k: int = 3, rrf_k: int = 60) -> list[Passage]:
    """Return the k best passages for a query, fusing BM25 and vector rankings."""
    docs = passages()
    fused: dict[int, float] = {}
    for ranking in (_bm25_rank(query, docs), _vector_rank(query, docs)):
        for rank, idx in enumerate(ranking):
            fused[idx] = fused.get(idx, 0.0) + 1.0 / (rrf_k + rank + 1)
    best = sorted(fused, key=fused.get, reverse=True)[:k]
    return [docs[i] for i in best]


def section(section_id: str) -> Passage | None:
    return next((p for p in passages() if p.section == section_id), None)
