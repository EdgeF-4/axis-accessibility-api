"""Lexical vector search endpoint."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from axis.api.v1.deps import DBSession, require_scope
from axis.db.queries.search import semantic_search_venues
from axis.embeddings.factory import get_default_embedder

router = APIRouter(prefix="/venues/search", tags=["venues"])


# --- Schemas -----------------------------------------------------------------


class SemanticHitOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    venue_id: UUID
    name: str
    venue_type: str
    country_code: str
    distance: float = Field(description="Cosine distance — lower is more similar")


class SemanticSearchOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    query: str
    items: list[SemanticHitOut]


# --- Endpoint ----------------------------------------------------------------


@router.get(
    "/semantic",
    response_model=SemanticSearchOut,
    dependencies=[Depends(require_scope("venue:read"))],
)
async def semantic_search(
    session: DBSession,
    q: Annotated[str, Query(min_length=1, max_length=2_000)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SemanticSearchOut:
    """Return venues ranked by shared lexical accessibility features."""
    embedder = get_default_embedder()
    vectors = await embedder.embed([q])
    hits = await semantic_search_venues(
        session, query_vector=vectors[0] if vectors else [], limit=limit
    )
    return SemanticSearchOut(
        query=q,
        items=[
            SemanticHitOut(
                venue_id=h.venue_id,
                name=h.name,
                venue_type=h.venue_type,
                country_code=h.country_code,
                distance=h.distance,
            )
            for h in hits
        ],
    )
