"""Lightweight deterministic text embedder and cosine similarity helpers."""

import hashlib
import re

import numpy as np

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "many",
        "me",
        "my",
        "of",
        "on",
        "or",
        "please",
        "tell",
        "the",
        "this",
        "to",
        "what",
        "when",
        "where",
        "which",
        "who",
        "with",
        "you",
        "your",
    }
)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two dense float vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom <= 1e-12:
        return 0.0
    return float(np.clip(np.dot(va, vb) / denom, -1.0, 1.0))


class DeterministicEmbedder:
    """Zero-dependency deterministic dense embedder using word + char-trigram hashing.

    Gives reproducible vectors across platforms (Windows/Linux CI) with zero model
    downloads while preserving strong similarity for lexical and morphological paraphrases.
    """

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        """Embed text into an L2-normalized dense vector of size ``self.dim``."""
        vec = np.zeros(self.dim, dtype=np.float32)
        words = [w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS]
        if not words:
            words = _WORD_RE.findall(text.lower())
        if not words:
            return vec.tolist()

        for word in words:
            self._add_feature(vec, f"w:{word}", weight=2.0)
            padded = f"^{word}$"
            if len(padded) >= 3:
                for i in range(len(padded) - 2):
                    self._add_feature(vec, f"c:{padded[i : i + 3]}", weight=0.7)

        for i in range(len(words) - 1):
            self._add_feature(vec, f"b:{words[i]}_{words[i + 1]}", weight=1.2)

        norm = float(np.linalg.norm(vec))
        if norm > 1e-12:
            vec /= norm
        return vec.tolist()

    def _add_feature(self, vec: np.ndarray, feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % self.dim
        sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
        vec[idx] += sign * weight
