"""Hybrid, point-in-time retrieval over the bank's servicing manual.

1. Filter: keep only the section texts in force on the decision date (agent/manual.py). This runs
   before ranking, so a superseded text can never be retrieved for a date it was not in force.
2. Rank twice: BM25 over words (exact terms such as "LPA", "grant", section numbers) and cosine
   similarity over embeddings (paraphrases). The embedder is pluggable (agent/embeddings.py).
3. Fuse with Reciprocal Rank Fusion, which needs ranks only, not comparable scores.
4. Rerank (optional, agent/rerank.py): a cross-encoder rescores a short candidate pool.
5. Abstain when nothing is relevant, so the model explains from the rules engine's own citations
   instead of from the nearest irrelevant text: the best score on one signal (BM25, cosine or rerank,
   chosen per embedder on the dev split) is below its calibrated threshold (context/retrieval.yaml).
   Similarity scores are not calibrated probabilities, so abstention is measured, not assumed.

Settings live in context/retrieval.yaml; `uv run -m cli retrieval` measures quality and
`uv run -m cli retrieval --calibrate` suggests abstention thresholds from the dev split.
"""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from agent import embeddings, manual, rerank
from agent.manual import Passage

CONFIG = Path(__file__).resolve().parents[1] / "context" / "retrieval.yaml"
WORD = re.compile(r"[a-z0-9]+")
STOP = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "has",
    "have", "how", "i", "if", "in", "is", "it", "its", "me", "my", "of", "on", "or", "our",
    "should", "so", "that", "the", "their", "them", "they", "this", "to", "us", "was", "we",
    "what", "when", "where", "which", "who", "why", "will", "with", "you", "your",
})


@dataclass(frozen=True)
class Hit:
    passage: Passage
    rrf: float
    bm25: float
    cosine: float
    rerank: float | None = None

    # The fields callers used before retrieval was versioned.
    @property
    def section(self) -> str:
        return self.passage.section

    @property
    def title(self) -> str:
        return self.passage.title

    @property
    def text(self) -> str:
        return self.passage.text


@lru_cache(maxsize=1)
def config() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def thresholds(embedder_name: str) -> dict:
    family = embedder_name.split(":")[0].split("-")[0]  # hashed | local | bedrock
    return config()["abstain"].get(family, {"signal": "bm25", "min": 0.0})


def tokens(text: str) -> list[str]:
    return [t for t in WORD.findall(text.lower()) if t not in STOP]


def _bm25(query: str, docs: tuple[Passage, ...], k1: float, b: float) -> list[float]:
    corpus = [tokens(f"{p.section} {p.title} {p.text}") for p in docs]
    avg = sum(len(d) for d in corpus) / len(corpus)
    df = Counter(t for d in corpus for t in set(d))
    n = len(corpus)
    q = tokens(query)
    scores = []
    for d in corpus:
        tf = Counter(d)
        s = 0.0
        for t in q:
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / avg))
        scores.append(s)
    return scores


@lru_cache(maxsize=4)
def _index(embedder_name: str):
    from agent.vector_index import InMemoryIndex

    return InMemoryIndex(embeddings.get(_kind(embedder_name)))


def _kind(embedder_name: str) -> str:
    return embedder_name.split(":")[0].split("-")[0]


def embedder_name() -> str:
    return embeddings.get().name


def search(query: str, k: int | None = None, as_of: str | None = None,
           abstain: bool = True) -> list[Hit]:
    """The k best section texts in force on `as_of` (ISO date; today if omitted)."""
    cfg = config()
    k = k or cfg["k"]
    on = as_of or date.today().isoformat()
    docs = manual.in_force(on)
    if not docs:
        return []
    emb = embeddings.get()
    bm = _bm25(query, docs, cfg["bm25"]["k1"], cfg["bm25"]["b"])
    cos_ranked = _vector_ranking(emb, query, docs, k, on)
    cos = {key: s for s, key in cos_ranked}
    bm_ranked = sorted(range(len(docs)), key=lambda i: bm[i], reverse=True)
    key_to_i = {p.key: i for i, p in enumerate(docs)}
    fused: dict[int, float] = {}
    for rank, i in enumerate(bm_ranked):
        fused[i] = fused.get(i, 0.0) + 1.0 / (cfg["rrf_k"] + rank + 1)
    for rank, (_, key) in enumerate(cos_ranked):
        i = key_to_i[key]
        fused[i] = fused.get(i, 0.0) + 1.0 / (cfg["rrf_k"] + rank + 1)
    order = sorted(fused, key=fused.get, reverse=True)
    rr = rerank.get()
    scores: dict[int, float] = {}
    if rr is not None:
        pool = order[: cfg["rerank_pool"]]
        for i, sc in zip(pool, rr.score(query, [_passage_text(docs[i]) for i in pool]), strict=True):
            scores[i] = sc
        order = sorted(pool, key=scores.get, reverse=True)
    if abstain and _nothing_relevant(emb.name, rr, bm, cos, scores):
        return []
    return [Hit(docs[i], round(fused[i], 6), round(bm[i], 4), round(cos.get(docs[i].key, 0.0), 4),
                round(scores[i], 4) if i in scores else None) for i in order[:k]]


def _passage_text(p: Passage) -> str:
    return f"{p.title}. {p.text}"


def _nothing_relevant(emb_name: str, rr, bm: list[float], cos: dict[str, float], scores: dict[int, float]) -> bool:
    t = thresholds(emb_name)
    best = {"bm25": max(bm), "cosine": max(cos.values()) if cos else 0.0,
            "rerank": max(scores.values()) if scores else None}[t["signal"]]
    return best is not None and best < t["min"]


def _vector_ranking(emb, query: str, docs: tuple[Passage, ...], k: int, on: str) -> list[tuple[float, str]]:
    qv = emb.embed_query(query)
    if os.getenv("PROSTASIA_VECTOR_INDEX") == "documentdb":
        from agent.vector_index import DocumentDBIndex
        from backend.store import get_store

        return DocumentDBIndex(emb, get_store().db).search(qv, k * 4, on)
    return _index(emb.name).search(qv, docs)


def signals(query: str, as_of: str | None = None) -> dict:
    """Best BM25, best cosine and (with a reranker) best rerank score, used to calibrate abstention."""
    hits = search(query, k=1, as_of=as_of, abstain=False)
    cfg = config()
    on = as_of or date.today().isoformat()
    docs = manual.in_force(on)
    emb = embeddings.get()
    bm = _bm25(query, docs, cfg["bm25"]["k1"], cfg["bm25"]["b"])
    cos = _index(emb.name).search(emb.embed_query(query), docs)
    return {"bm25": max(bm), "cosine": cos[0][0], "rerank": hits[0].rerank if hits else None}


def describe() -> str:
    """The retrieval configuration in one line, recorded in evidence packets and reports."""
    rr = rerank.get()
    return f"{config()['version']}; embedder {embedder_name()}; reranker {rr.name if rr else 'none'}"


def section(section_id: str, as_of: str | None = None) -> Passage | None:
    on = as_of or date.today().isoformat()
    return next((p for p in manual.in_force(on) if p.section == section_id), None)


def passages(as_of: str | None = None) -> tuple[Passage, ...]:
    return manual.in_force(as_of)
