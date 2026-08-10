"""Small deterministic lexical vectors for the free local workflow.

This is feature hashing, not a semantic language model. Texts that share
tokens and adjacent token pairs have similar vectors. The implementation has
no model download, service call, or runtime dependency.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

from axis.embeddings.provider import EMBEDDING_DIM

_TOKEN = re.compile(r"[a-z0-9]+")


def _features(text: str) -> list[str]:
    tokens = _TOKEN.findall(text.casefold())
    if not tokens:
        return ["<empty>"]
    return [*tokens, *(f"{left}:{right}" for left, right in pairwise(tokens))]


def _vector_for(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_DIM
    for feature, count in Counter(_features(text)).items():
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest, "big") % EMBEDDING_DIM
        sign = 1.0 if digest[0] & 1 else -1.0
        vector[bucket] += sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


@dataclass(slots=True)
class FeatureHashEmbedder:
    """Return normalized lexical feature vectors."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [_vector_for(text) for text in texts]
