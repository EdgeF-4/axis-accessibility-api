"""Provider-neutral embedding contracts and deterministic implementations."""

from __future__ import annotations

from axis.embeddings.fake import FakeEmbedder
from axis.embeddings.provider import EMBEDDING_DIM, EmbeddingProvider

__all__ = ["EMBEDDING_DIM", "EmbeddingProvider", "FakeEmbedder"]
