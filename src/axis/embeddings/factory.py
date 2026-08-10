"""Shared runtime embedder resolution."""

from __future__ import annotations

import functools
from typing import TYPE_CHECKING

from axis.embeddings.feature_hash import FeatureHashEmbedder

if TYPE_CHECKING:
    from axis.embeddings.provider import EmbeddingProvider


@functools.lru_cache(maxsize=1)
def get_default_embedder() -> EmbeddingProvider:
    """Return the dependency-free embedder used by ingestion and search."""
    return FeatureHashEmbedder()


def reset_default_embedder() -> None:
    """Clear the cached embedder for tests."""
    get_default_embedder.cache_clear()
