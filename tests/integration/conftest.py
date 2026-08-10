"""Integration-scope fixtures.

Integration tests share one Postgres container per session (via the
session-scoped fixtures in ``tests/conftest.py``). Because each test
commits its setup data, rows would otherwise accumulate across tests and
trigger spurious unique-constraint failures (duplicate emails,
idempotency keys, role names, taxonomy versions).

This module's autouse fixture truncates every data table **after** each
integration test, so each test sees a freshly-migrated empty schema.
The migration itself is applied once per session by ``applied_db_url``
in the root conftest.
"""

from __future__ import annotations

import os
import time
from collections.abc import (
    AsyncIterator,  # noqa: TC003 -- pytest_asyncio needs runtime visibility on fixture return types
    Iterator,  # noqa: TC003 -- pytest runtime requirement
)

import pytest
import pytest_asyncio
import redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

_TABLES_TO_TRUNCATE = (
    # Order matters only if we did not use CASCADE; we do, so a single TRUNCATE
    # over the full set is sufficient. Listed alphabetically for readability.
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
)


@pytest.fixture(scope="session", autouse=True)
def _redis_broker() -> Iterator[None]:
    """Provide the broker required by the real HTTP enqueue path."""
    if os.environ.get("AXIS_REDIS_URL"):
        yield
        return
    if os.environ.get("AXIS_TEST_DISABLE_DOCKER") == "1":
        pytest.fail("integration tests need AXIS_REDIS_URL when container startup is disabled")

    from testcontainers.core.container import DockerContainer

    image = "redis:7-alpine@sha256:6ab0b6e7381779332f97b8ca76193e45b0756f38d4c0dcda72dbb3c32061ab99"
    container = DockerContainer(image).with_exposed_ports(6379)
    container.start()
    url = f"redis://127.0.0.1:{container.get_exposed_port(6379)}/0"
    client = redis.Redis.from_url(url, socket_connect_timeout=0.5)
    try:
        for _ in range(50):
            try:
                if client.ping():
                    break
            except redis.RedisError:
                time.sleep(0.1)
        else:
            pytest.fail("broker container did not become ready")
        os.environ["AXIS_REDIS_URL"] = url
        from axis.config import reset_settings_cache

        reset_settings_cache()
        yield
    finally:
        client.close()
        os.environ.pop("AXIS_REDIS_URL", None)
        container.stop()


@pytest_asyncio.fixture(autouse=True)
async def _truncate_data_tables(applied_db_url: str) -> AsyncIterator[None]:
    """Wipe data + process-local breaker state after each integration test.

    Two kinds of cross-test pollution we kill here:
    * Rows that committed during the test (idempotency keys, emails, etc.)
    * The process-local circuit breaker from ``axis.ingestion.pipeline``,
      which would otherwise carry an OPEN state from a retry-exhaustion
      test into the next test's call path.
    """
    yield
    # 1. Reset the lazy module-level circuit breaker.
    import axis.ingestion.pipeline as _pipeline

    _pipeline._DEFAULT_BREAKER = None

    # 2. Truncate.
    engine = create_async_engine(applied_db_url, future=True)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "TRUNCATE TABLE " + ", ".join(_TABLES_TO_TRUNCATE) + " RESTART IDENTITY CASCADE"
                )
            )
    finally:
        await engine.dispose()
