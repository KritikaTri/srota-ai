"""Embedding providers.

    hashing  deterministic, dependency-free lexical embedding. Used by tests,
             CI and offline demos. Captures word/bigram overlap, not meaning.
    local    sentence-transformers all-MiniLM-L6-v2 (free, runs on CPU).
    openai   OpenAI embeddings (needs OPENAI_API_KEY).

Select with SROTAAI_EMBEDDINGS or the ``provider`` argument.
"""
from __future__ import annotations

import hashlib
import math
import os
import re

from langchain_core.embeddings import Embeddings

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a an and are as at be been but by for from had has have i if in is it its "
    "me my of on or so that the their then there they this to was were with".split()
)


class HashingEmbeddings(Embeddings):
    """Signed feature-hashing of unigrams and bigrams, L2-normalised.

    Same text always gives the same vector, so indexes are reproducible and
    tests need no network or model download.
    """

    def __init__(self, dim: int = 512):
        self.dim = dim

    def _features(self, text: str) -> list[str]:
        toks = [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]
        return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for feat in self._features(text):
            h = int.from_bytes(hashlib.blake2b(feat.encode(), digest_size=8).digest(), "big")
            vec[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def get_embeddings(provider: str | None = None) -> Embeddings:
    provider = (provider or os.getenv("SROTAAI_EMBEDDINGS") or "local").lower()
    if provider == "hashing":
        return HashingEmbeddings()
    if provider == "local":
        try:
            from langchain_huggingface import HuggingFaceEmbeddings
        except ImportError as exc:  # pragma: no cover - depends on extras
            raise RuntimeError(
                "Local embeddings need `pip install langchain-huggingface "
                "sentence-transformers`, or set SROTAAI_EMBEDDINGS=hashing."
            ) from exc
        return HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            encode_kwargs={"normalize_embeddings": True},
        )
    if provider == "openai":
        try:
            from langchain_openai import OpenAIEmbeddings
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("OpenAI embeddings need `pip install langchain-openai`.") from exc
        return OpenAIEmbeddings(model=os.getenv("SROTAAI_OPENAI_EMBED_MODEL", "text-embedding-3-small"))
    raise ValueError(f"unknown embeddings provider {provider!r} (hashing | local | openai)")
