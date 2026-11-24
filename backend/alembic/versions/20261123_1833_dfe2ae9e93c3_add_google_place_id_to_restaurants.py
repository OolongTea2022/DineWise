"""add google place id to restaurants

Revision ID: dfe2ae9e93c3
Revises: 53c627c6c02d
Create Date: 2026-11-23 18:33:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "dfe2ae9e93c3"
down_revision: str | None = "53c627c6c02d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Google's terms let us store Place IDs; other Google data is fetched live.
    # Text, because Google says Place IDs have no fixed maximum length.
    op.add_column("restaurants", sa.Column("google_place_id", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("restaurants", "google_place_id")
