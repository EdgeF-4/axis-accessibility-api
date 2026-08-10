"""Migration round-trip — upgrade → downgrade → upgrade against a live Postgres.

A migration that cannot reverse and re-apply cleanly is a latent rollback
bug. This test catches it before we ship a v1.
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.conftest import ALEMBIC_INI


@pytest.mark.integration
@pytest.mark.asyncio
async def test_upgrade_then_downgrade_then_upgrade(postgres_url: str) -> None:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", postgres_url)

    # alembic env.py drives the migrations through its own asyncio.run(...) loop;
    # call it from a worker thread so it does not collide with pytest-asyncio's.
    await asyncio.to_thread(command.upgrade, cfg, "head")

    # Exercise the supported per-venue key reuse before proving downgrade.
    first_venue = uuid4()
    second_venue = uuid4()
    first_duplicate_id, second_duplicate_id = sorted((uuid4(), uuid4()))
    printable_collision_key = f"rollback:{second_duplicate_id}"
    engine = create_async_engine(postgres_url, future=True)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO venues "
                    "(id, name, venue_type, country_code, source_metadata) "
                    "VALUES (:id, :name, 'hotel', 'DE', '{}'::jsonb)"
                ),
                [
                    {"id": first_venue, "name": "Migration venue one"},
                    {"id": second_venue, "name": "Migration venue two"},
                ],
            )
            await conn.execute(
                text(
                    "INSERT INTO ingestion_jobs "
                    "(id, venue_id, idempotency_key, status, input) "
                    "VALUES (:id, :venue_id, 'shared-key', 'queued', '{}'::jsonb)"
                ),
                [
                    {"id": first_duplicate_id, "venue_id": first_venue},
                    {"id": second_duplicate_id, "venue_id": second_venue},
                ],
            )
            await conn.execute(
                text(
                    "INSERT INTO ingestion_jobs "
                    "(id, venue_id, idempotency_key, status, input) "
                    "VALUES (:id, :venue_id, 'unique-key', 'queued', '{}'::jsonb)"
                ),
                {"id": uuid4(), "venue_id": first_venue},
            )
            await conn.execute(
                text(
                    "INSERT INTO ingestion_jobs "
                    "(id, venue_id, idempotency_key, status, input) "
                    "VALUES (:id, :venue_id, :key, 'queued', '{}'::jsonb)"
                ),
                {
                    "id": uuid4(),
                    "venue_id": first_venue,
                    "key": printable_collision_key,
                },
            )
    finally:
        await engine.dispose()

    await asyncio.to_thread(command.downgrade, cfg, "0003")
    engine = create_async_engine(postgres_url, future=True)
    try:
        async with engine.connect() as conn:
            total, distinct_keys, preserved_unique, preserved_collision = (
                await conn.execute(
                    text(
                        "SELECT COUNT(*), COUNT(DISTINCT idempotency_key), "
                        "COUNT(*) FILTER (WHERE idempotency_key = 'unique-key'), "
                        "COUNT(*) FILTER (WHERE idempotency_key = :collision_key) "
                        "FROM ingestion_jobs"
                    ),
                    {"collision_key": printable_collision_key},
                )
            ).one()
            assert total == 4
            assert distinct_keys == 4
            assert preserved_unique == 1
            assert preserved_collision == 1
    finally:
        await engine.dispose()

    await asyncio.to_thread(command.upgrade, cfg, "head")
    await asyncio.to_thread(command.downgrade, cfg, "base")
    await asyncio.to_thread(command.upgrade, cfg, "head")

    engine = create_async_engine(postgres_url, future=True)
    try:
        async with engine.connect() as conn:
            tables = (
                (
                    await conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = 'public' ORDER BY table_name"
                        )
                    )
                )
                .scalars()
                .all()
            )
    finally:
        await engine.dispose()

    expected = {
        "alembic_version",
        "api_keys",
        "attribute_enum_values",
        "datapoints",
        "dlq_entries",
        "ingestion_jobs",
        "refresh_tokens",
        "review_items",
        "role_assignments",
        "role_scopes",
        "roles",
        "scopes",
        "taxonomy_attributes",
        "taxonomy_categories",
        "taxonomy_versions",
        "users",
        "venues",
    }
    assert expected.issubset(set(tables)), f"missing tables: {expected - set(tables)}"
