"""Dependency-free lexical vector behavior."""

from __future__ import annotations

import math

import pytest

from axis.embeddings.feature_hash import FeatureHashEmbedder


def _dot(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


@pytest.mark.asyncio
async def test_feature_vectors_are_normalized_and_deterministic() -> None:
    vectors = await FeatureHashEmbedder().embed(["roll-in shower", "roll-in shower"])
    assert vectors[0] == vectors[1]
    assert len(vectors[0]) == 384
    assert math.isclose(_dot(vectors[0], vectors[0]), 1.0, rel_tol=1e-9)


@pytest.mark.asyncio
async def test_shared_accessibility_words_rank_above_unrelated_words() -> None:
    query, related, unrelated = await FeatureHashEmbedder().embed(
        ["roll in shower", "Roll-in shower available", "braille room numbers"]
    )
    assert _dot(query, related) > _dot(query, unrelated)
