"""add google cache

Revision ID: 31a935930141
Revises: 8548b5a462ab
Create Date: 2026-11-25 05:04:41

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "31a935930141"
down_revision: str | None = "8548b5a462ab"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Saved Google answers (only used when GOOGLE_CACHE_ENABLED=true).
    op.create_table(
        "google_cache",
        sa.Column("place_id", sa.Text(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("place_id", name=op.f("pk_google_cache")),
    )


def downgrade() -> None:
    op.drop_table("google_cache")
