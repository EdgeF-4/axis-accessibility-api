"""Deterministic extraction for the local product walkthrough.

The demo backend intentionally recognizes a small, documented set of
affirmative accessibility phrases. It makes the cold-start workflow useful
without a paid service or network call. It is not a general language model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from axis.extraction.schemas import CandidateDatapoint, ExtractionResult

if TYPE_CHECKING:
    from axis.extraction.provider import TaxonomySnapshot


_RULES: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("step_free_entrance", re.compile(r"\bstep[- ]free entrance\b", re.IGNORECASE)),
    ("roll_in_shower", re.compile(r"\broll[- ]in shower\b", re.IGNORECASE)),
    ("shower_seat", re.compile(r"\b(?:fold[- ]down|shower) seat\b", re.IGNORECASE)),
    ("accessible_parking", re.compile(r"\baccessible parking\b", re.IGNORECASE)),
    ("hearing_loop", re.compile(r"\bhearing loop\b", re.IGNORECASE)),
    ("braille_signage", re.compile(r"\bbraille signage\b", re.IGNORECASE)),
    ("visual_fire_alarm", re.compile(r"\bvisual fire alarm\b", re.IGNORECASE)),
    ("guide_dog_welcome", re.compile(r"\b(?:guide|service) dogs? welcome\b", re.IGNORECASE)),
)

DEMO_ATTRIBUTE_KEYS: Final[tuple[str, ...]] = tuple(key for key, _ in _RULES)

_PRE_NEGATION = re.compile(
    r"\b(?:no|not|without|lacks?|missing)\b(?:\W+\w+){0,4}\W*$",
    re.IGNORECASE,
)
_POST_NEGATION = re.compile(
    r"^\W*(?:(?:is|are|was|were|has been|have been)\W+)?"
    r"(?:not\W+(?:available|provided|present)|unavailable|absent|missing)\b",
    re.IGNORECASE,
)
_CLAUSE_BOUNDARY = re.compile(r"[.!?;\n]")


def _is_negated(text: str, match: re.Match[str]) -> bool:
    before = text[: match.start()]
    after = text[match.end() :]
    previous_boundaries = list(_CLAUSE_BOUNDARY.finditer(before))
    clause_start = previous_boundaries[-1].end() if previous_boundaries else 0
    next_boundary = _CLAUSE_BOUNDARY.search(after)
    clause_end = next_boundary.start() if next_boundary else len(after)
    return bool(
        _PRE_NEGATION.search(before[clause_start:]) or _POST_NEGATION.search(after[:clause_end])
    )


@dataclass(slots=True)
class DemoExtractor:
    """Extract a bounded set of affirmative facts with no external call."""

    confidence: float = 0.95

    async def extract(self, *, text: str, taxonomy: TaxonomySnapshot) -> ExtractionResult:
        allowed = taxonomy.attribute_keys()
        candidates: list[CandidateDatapoint] = []
        for attribute_key, pattern in _RULES:
            if attribute_key not in allowed:
                continue
            match = pattern.search(text)
            if match is None:
                continue
            if _is_negated(text, match):
                continue
            candidates.append(
                CandidateDatapoint(
                    attribute_key=attribute_key,
                    value=True,
                    confidence=self.confidence,
                    evidence_text=match.group(0),
                    evidence_span=(match.start(), match.end()),
                )
            )
        return ExtractionResult(candidates=candidates, model_name="demo-rules-v1")
