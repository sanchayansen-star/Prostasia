"""Cross-encoder reranking for manual retrieval.

Choose with PROSTASIA_RERANKER:
  none   (default) keep the fused BM25 + vector order.
  local  a cross-encoder run on the CPU through fastembed (ONNX). Default
         Xenova/ms-marco-MiniLM-L-12-v2; set PROSTASIA_RERANK_MODEL to change it.
         Install with `uv sync --extra embeddings`.

Why rerank: a bi-encoder embeds the query and each passage separately, so it can only compare two
points in space. A cross-encoder reads the query and the passage together and scores how well one
answers the other. It is too slow to run over a whole corpus, so it reorders a short candidate pool
from the hybrid retriever. Its scores also separate relevant from irrelevant far better than cosine
similarity, which is what makes "nothing relevant: abstain" workable.
"""

from __future__ import annotations

import os
from typing import Protocol


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: list[str]) -> list[float]: ...


class LocalReranker:
    def __init__(self, model: str | None = None) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder  # optional extra

        self.model_name = model or os.getenv("PROSTASIA_RERANK_MODEL", "Xenova/ms-marco-MiniLM-L-12-v2")
        self._m = TextCrossEncoder(self.model_name)
        self.name = f"local:{self.model_name}"

    def score(self, query: str, texts: list[str]) -> list[float]:
        return [float(s) for s in self._m.rerank(query, texts)]


_CACHE: dict[str, Reranker | None] = {}


def get(kind: str | None = None) -> Reranker | None:
    kind = kind or os.getenv("PROSTASIA_RERANKER", "none")
    if kind not in _CACHE:
        match kind:
            case "none":
                _CACHE[kind] = None
            case "local":
                _CACHE[kind] = LocalReranker()
            case _:
                raise ValueError(f"unknown PROSTASIA_RERANKER={kind!r}: use none or local")
    return _CACHE[kind]
