"""Embedding providers for manual retrieval.

Choose with PROSTASIA_EMBEDDINGS:
  hashed   (default) hashed bag-of-bigram vectors. No model, free, offline, deterministic: used by
           tests, CI and the labs. A stand-in, not a semantic model.
  local    a real sentence-embedding model run on the CPU through fastembed (ONNX).
           Default BAAI/bge-small-en-v1.5 (384 dimensions); set PROSTASIA_EMBED_MODEL to change it.
           Install with `uv sync --extra embeddings`. Downloads the model once.
  bedrock  Amazon Titan Text Embeddings V2 on Bedrock (amazon.titan-embed-text-v2:0), 512
           dimensions, normalised. Needs AWS credentials; costs money per token.

Queries and passages are embedded by separate methods because asymmetric models (BGE, E5) expect a
query prefix that passages must not have; mixing the two silently costs recall.
Every embedder has a `name` that includes the model and dimension: indexes and caches are keyed by
it, so changing the model forces a re-index instead of comparing vectors from different spaces.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from typing import Protocol

WORD = re.compile(r"[a-z0-9]+")


def _normalise(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class Embedder(Protocol):
    name: str
    dim: int

    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class HashedEmbedder:
    """Hashed unigrams and bigrams into a fixed-size vector: lexical overlap, not meaning."""

    def __init__(self, dim: int = 512) -> None:
        self.dim, self.name = dim, f"hashed-bigram-{dim}"

    def _one(self, text: str) -> list[float]:
        toks = WORD.findall(text.lower())
        grams = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:], strict=False)]
        vec = [0.0] * self.dim
        for g in grams:
            vec[int(hashlib.md5(g.encode(), usedforsecurity=False).hexdigest(), 16) % self.dim] += 1.0
        return _normalise(vec)

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._one(text)


class LocalEmbedder:
    """A real embedding model on the CPU (fastembed / ONNX Runtime)."""

    def __init__(self, model: str | None = None) -> None:
        from fastembed import TextEmbedding  # optional extra: uv sync --extra embeddings

        self.model_name = model or os.getenv("PROSTASIA_EMBED_MODEL", "BAAI/bge-small-en-v1.5")
        self._m = TextEmbedding(self.model_name)
        self.dim = len(next(iter(self._m.embed(["dimension probe"]))))
        self.name = f"local:{self.model_name}:{self.dim}"

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [_normalise([float(x) for x in v]) for v in self._m.passage_embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return _normalise([float(x) for x in next(iter(self._m.query_embed(text)))])


class BedrockEmbedder:
    """Amazon Titan Text Embeddings V2. One call per text (the model takes a single input)."""

    MODEL = "amazon.titan-embed-text-v2:0"

    def __init__(self, dim: int = 512, client=None) -> None:
        if client is None:
            import boto3

            client = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "eu-west-2"))
        self._c, self.dim = client, dim
        self.name = f"bedrock:{self.MODEL}:{dim}"

    def _one(self, text: str) -> list[float]:
        body = json.dumps({"inputText": text, "dimensions": self.dim, "normalize": True})
        out = self._c.invoke_model(modelId=self.MODEL, body=body, contentType="application/json",
                                   accept="application/json")
        return [float(x) for x in json.loads(out["body"].read())["embedding"]]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._one(text)


_CACHE: dict[str, Embedder] = {}


def get(kind: str | None = None) -> Embedder:
    kind = kind or os.getenv("PROSTASIA_EMBEDDINGS", "hashed")
    if kind not in _CACHE:
        match kind:
            case "hashed":
                _CACHE[kind] = HashedEmbedder()
            case "local":
                _CACHE[kind] = LocalEmbedder()
            case "bedrock":
                _CACHE[kind] = BedrockEmbedder()
            case _:
                raise ValueError(f"unknown PROSTASIA_EMBEDDINGS={kind!r}: use hashed, local or bedrock")
    return _CACHE[kind]
