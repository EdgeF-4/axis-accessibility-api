"""Scope ingestion idempotency keys to a venue.

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-10
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from alembic import op

if TYPE_CHECKING:
    from collections.abc import Sequence

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_ingestion_jobs_idempotency_key",
        "ingestion_jobs",
        type_="unique",
    )
    op.create_index(
        "uq_ingestion_jobs_venue_id_idempotency_key",
        "ingestion_jobs",
        ["venue_id", "idempotency_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_ingestion_jobs_venue_id_idempotency_key",
        table_name="ingestion_jobs",
    )
    # The older schema cannot represent one key on multiple venues. Preserve
    # each first occurrence and deterministically re-key only later duplicates.
    op.execute(
        """
        WITH ranked AS (
            SELECT
                id,
                ROW_NUMBER() OVER (
                    PARTITION BY idempotency_key
                    ORDER BY created_at, id
                ) AS duplicate_position
            FROM ingestion_jobs
        )
        UPDATE ingestion_jobs AS job
        SET idempotency_key = CHR(31) || 'rollback:' || job.id::text
        FROM ranked
        WHERE job.id = ranked.id
          AND ranked.duplicate_position > 1
        """
    )
    op.create_unique_constraint(
        "uq_ingestion_jobs_idempotency_key",
        "ingestion_jobs",
        ["idempotency_key"],
    )
