"""Vector indexes over the versioned manual.

InMemoryIndex   exact cosine search in process. Passage vectors are cached on disk under
                .prostasia/embeddings/, keyed by embedder name and corpus fingerprint, so a real model
                embeds the manual once per manual version, not once per run.
DocumentDBIndex Amazon DocumentDB 5.0+ vector search (HNSW). Selected with PROSTASIA_VECTOR_INDEX=documentdb
                when PROSTASIA_STORE=documentdb.

Design notes that matter in production:
  - Point-in-time filtering. DocumentDB vector indexes cannot be partial or compound, so the
    "in force on date X" filter runs after the nearest-neighbour step ($match after $search).
    A post-filter can starve results, so the query over-fetches (k x OVERFETCH) and trims.
    The in-memory index filters first, then ranks: same answer, cheaper at this corpus size.
  - One embedding space per index. Documents carry the embedder name; a query from a different
    model is refused instead of returning nonsense nearest neighbours.
  - With no index, DocumentDB does an exact search; HNSW trades some recall for speed, tuned by
    m / efConstruction at build time and efSearch at query time.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from agent import manual
from agent.embeddings import Embedder

CACHE_DIR = Path(os.getenv("PROSTASIA_EMBED_CACHE", ".prostasia/embeddings"))
OVERFETCH = 4


def _text(p: manual.Passage) -> str:
    return f"{p.section} {p.title}. {p.text}"


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


class InMemoryIndex:
    def __init__(self, embedder: Embedder, passages: tuple[manual.Passage, ...] | None = None,
                 cache: bool = True) -> None:
        self.embedder = embedder
        self.passages = passages or manual.corpus()
        self.vectors = self._load_or_embed(cache)

    def _load_or_embed(self, cache: bool) -> dict[str, list[float]]:
        safe = self.embedder.name.replace("/", "_").replace(":", "_")
        path = CACHE_DIR / f"{safe}-{manual.fingerprint(self.passages)}.json"
        if cache and path.exists():
            data = json.loads(path.read_text())
            if data.get("embedder") == self.embedder.name:
                return data["vectors"]
        vecs = self.embedder.embed_passages([_text(p) for p in self.passages])
        out = {p.key: v for p, v in zip(self.passages, vecs, strict=True)}
        if cache and not self.embedder.name.startswith("hashed"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"embedder": self.embedder.name, "vectors": out}))
        return out

    def search(self, query_vec: list[float], candidates: tuple[manual.Passage, ...]) -> list[tuple[float, str]]:
        """Cosine similarity of the query to each candidate (vectors are unit length), best first."""
        return sorted(((_dot(query_vec, self.vectors[p.key]), p.key) for p in candidates), reverse=True)


class DocumentDBIndex:
    """Manual passages in a DocumentDB collection with an HNSW vector index."""

    COLLECTION = "manual_passages"

    def __init__(self, embedder: Embedder, db, m: int = 16, ef_construction: int = 64, ef_search: int = 40):
        self.embedder, self.db, self.ef_search = embedder, db, ef_search
        self.m, self.ef_construction = m, ef_construction

    def build(self, passages: tuple[manual.Passage, ...] | None = None) -> int:
        passages = passages or manual.corpus()
        vecs = self.embedder.embed_passages([_text(p) for p in passages])
        coll = self.db[self.COLLECTION]
        for p, v in zip(passages, vecs, strict=True):
            coll.replace_one({"_id": p.key}, {
                "_id": p.key, "section": p.section, "version": p.version, "title": p.title,
                "effective_from": p.effective_from, "effective_to": p.effective_to,
                "sha256": p.sha256, "embedder": self.embedder.name, "embedding": v}, upsert=True)
        self.db.command({"createIndexes": self.COLLECTION, "indexes": [{
            "key": {"embedding": "vector"}, "name": "manual_hnsw",
            "vectorOptions": {"type": "hnsw", "dimensions": self.embedder.dim, "similarity": "cosine",
                              "m": self.m, "efConstruction": self.ef_construction}}]})
        return len(passages)

    def pipeline(self, query_vec: list[float], k: int, on: str) -> list[dict]:
        return [
            {"$search": {"vectorSearch": {"vector": query_vec, "path": "embedding", "similarity": "cosine",
                                          "k": k * OVERFETCH, "efSearch": max(self.ef_search, k * OVERFETCH)}}},
            {"$match": {"embedder": self.embedder.name, "effective_from": {"$lte": on},
                        "effective_to": {"$gte": on}}},
            {"$limit": k},
            {"$project": {"_id": 1, "embedding": 1}},
        ]

    def search(self, query_vec: list[float], k: int, on: str) -> list[tuple[float, str]]:
        """(cosine, key) best first. Cosine is recomputed from the stored vectors so abstention
        thresholds mean the same as with the in-memory index (vectors are unit length)."""
        docs = self.db[self.COLLECTION].aggregate(self.pipeline(query_vec, k, on))
        return sorted(((_dot(query_vec, d["embedding"]), d["_id"]) for d in docs), reverse=True)
