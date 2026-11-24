"""add osm details to restaurants

Revision ID: 53c627c6c02d
Revises: 7c3e1a2b9d40
Create Date: 2026-11-23 00:35:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "53c627c6c02d"
down_revision: str | None = "7c3e1a2b9d40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Opening hours, website and features come from OpenStreetMap.
    op.add_column("restaurants", sa.Column("opening_hours", sa.String(length=255), nullable=True))
    op.add_column("restaurants", sa.Column("website", sa.String(length=300), nullable=True))
    # server_default fills "[]" for restaurants that already exist.
    op.add_column(
        "restaurants", sa.Column("features", sa.JSON(), server_default="[]", nullable=False)
    )
    op.add_column("restaurants", sa.Column("osm_id", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("restaurants", "osm_id")
    op.drop_column("restaurants", "features")
    op.drop_column("restaurants", "website")
    op.drop_column("restaurants", "opening_hours")
