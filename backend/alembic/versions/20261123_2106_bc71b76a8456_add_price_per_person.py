"""add price per person

Revision ID: bc71b76a8456
Revises: 6306357bb267
Create Date: 2026-11-23 21:06:15

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "bc71b76a8456"
down_revision: str | None = "6306357bb267"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # What a reviewer paid per person (USD, optional).
    op.add_column("reviews", sa.Column("price_per_person", sa.SmallInteger(), nullable=True))
    # Autogenerate does not see check constraints, so this one is written by hand.
    op.create_check_constraint(
        op.f("ck_reviews_price_per_person_range"),
        "reviews",
        "price_per_person >= 1 AND price_per_person <= 500",
    )
    # Median of those prices for each restaurant, and how many reviews gave one.
    op.add_column("restaurants", sa.Column("price_per_person", sa.Integer(), nullable=True))
    op.add_column(
        "restaurants",
        sa.Column("price_report_count", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("restaurants", "price_report_count")
    op.drop_column("restaurants", "price_per_person")
    op.drop_constraint(op.f("ck_reviews_price_per_person_range"), "reviews", type_="check")
    op.drop_column("reviews", "price_per_person")
