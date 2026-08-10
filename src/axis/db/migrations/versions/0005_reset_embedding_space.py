"""Invalidate vectors created in the earlier embedding space.

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-10
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from alembic import op

if TYPE_CHECKING:
    from collections.abc import Sequence

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Both implementations use 384 dimensions but occupy incompatible vector
    # spaces. NULL prevents corrupt rankings; normal re-ingestion rebuilds
    # vectors with the verified lexical implementation.
    op.execute("UPDATE datapoints SET embedding = NULL WHERE embedding IS NOT NULL")


def downgrade() -> None:
    # Derived vectors cannot be reconstructed without the previous provider.
    pass
