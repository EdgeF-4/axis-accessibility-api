"""Broker producer used by the ingestion HTTP endpoint."""

from __future__ import annotations

from typing import TYPE_CHECKING

from arq import create_pool
from arq.connections import RedisSettings
from redis.exceptions import RedisError

from axis.config import get_settings

if TYPE_CHECKING:
    from uuid import UUID


class QueueUnavailableError(RuntimeError):
    """The broker could not durably accept an ingestion job."""


async def enqueue_ingestion(job_id: UUID) -> None:
    """Enqueue ``job_id`` once using a deterministic broker job id."""
    pool = None
    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await pool.enqueue_job("run_ingestion", str(job_id), _job_id=f"axis-ingest-{job_id}")
    except (OSError, RedisError) as exc:
        raise QueueUnavailableError("ingestion broker unavailable; retry the same key") from exc
    finally:
        if pool is not None:
            await pool.aclose()
