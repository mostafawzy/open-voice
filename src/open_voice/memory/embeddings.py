"""Dense embedding providers for episodic memory hybrid retrieval."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0600-\u06FF]+")


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class EmbeddingProvider(Protocol):
    dim: int

    def embed(self, text: str) -> list[float]:
        """Return a normalized dense embedding vector for text."""
        ...


class LocalHashedEmbedder:
    """Deterministic feature-hashed word + char 3-gram embedder (zero external downloads)."""

    def __init__(self, dim: int = 128) -> None:
        self.dim = dim

    def _accumulate(self, vec: list[float], feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % self.dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = TOKEN_RE.findall(text.lower())
        for tok in tokens:
            self._accumulate(vec, f"w:{tok}", 2.0)
            padded = f"<{tok}>"
            for i in range(max(0, len(padded) - 2)):
                self._accumulate(vec, f"c:{padded[i:i+3]}", 0.5)
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0.0:
            vec = [round(x / norm, 6) for x in vec]
        return vec
