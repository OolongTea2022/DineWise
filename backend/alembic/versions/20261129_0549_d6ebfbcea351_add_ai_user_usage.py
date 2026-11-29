"""add ai user usage

Revision ID: d6ebfbcea351
Revises: 280926a6671c
Create Date: 2026-11-29 05:49:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d6ebfbcea351"
down_revision: str | None = "280926a6671c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # How many AI questions each user asked per day (for the daily limit).
    op.create_table(
        "ai_user_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ai_user_usage_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_user_usage")),
        sa.UniqueConstraint("user_id", "day", name=op.f("uq_ai_user_usage_user_id_day")),
    )


def downgrade() -> None:
    op.drop_table("ai_user_usage")
