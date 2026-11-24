"""add api usage counter

Revision ID: 6306357bb267
Revises: dfe2ae9e93c3
Create Date: 2026-11-23 20:27:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6306357bb267"
down_revision: str | None = "dfe2ae9e93c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # One row per month and API kind, so we can stop before Google's free limit.
    op.create_table(
        "api_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("month", sa.String(length=7), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_api_usage")),
        sa.UniqueConstraint("month", "kind", name=op.f("uq_api_usage_month_kind")),
    )


def downgrade() -> None:
    op.drop_table("api_usage")
