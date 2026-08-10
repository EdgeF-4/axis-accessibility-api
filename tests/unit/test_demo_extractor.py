"""Bounded local extraction behavior."""

from __future__ import annotations

import pytest

from axis.db.models.enums import ValueType
from axis.extraction.demo import DemoExtractor
from axis.extraction.provider import TaxonomyAttributeSpec, TaxonomySnapshot


def _taxonomy(*keys: str) -> TaxonomySnapshot:
    return TaxonomySnapshot(
        version="test",
        attributes=tuple(
            TaxonomyAttributeSpec(
                key=key,
                value_type=ValueType.BOOL,
                label=key,
                unit=None,
                category_key="test",
            )
            for key in keys
        ),
    )


@pytest.mark.asyncio
async def test_demo_extracts_only_allowed_affirmative_phrases() -> None:
    result = await DemoExtractor().extract(
        text="Step-free entrance, a roll-in shower, and braille signage.",
        taxonomy=_taxonomy("step_free_entrance", "roll_in_shower"),
    )
    assert [candidate.attribute_key for candidate in result.candidates] == [
        "step_free_entrance",
        "roll_in_shower",
    ]
    assert all(candidate.value is True for candidate in result.candidates)
    assert result.model_name == "demo-rules-v1"


@pytest.mark.asyncio
async def test_demo_does_not_convert_negated_phrase_to_positive_fact() -> None:
    result = await DemoExtractor().extract(
        text="There is no step-free entrance.",
        taxonomy=_taxonomy("step_free_entrance"),
    )
    assert result.candidates == []


@pytest.mark.asyncio
async def test_demo_recognises_negation_after_phrase() -> None:
    result = await DemoExtractor().extract(
        text="The shower seat is not available.",
        taxonomy=_taxonomy("shower_seat"),
    )
    assert result.candidates == []


@pytest.mark.asyncio
async def test_demo_does_not_carry_negation_across_sentence_boundary() -> None:
    result = await DemoExtractor().extract(
        text="No stairs are mentioned. A step-free entrance is available.",
        taxonomy=_taxonomy("step_free_entrance"),
    )
    assert [candidate.attribute_key for candidate in result.candidates] == ["step_free_entrance"]
