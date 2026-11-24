"""Database reads and writes for events and deals."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.promotion import Promotion
from app.models.review import Review
from app.models.wishlist import WishlistItem


def list_current(
    db: Session, restaurant_ids: list[str], now: datetime, starts_before: datetime
) -> Sequence[Promotion]:
    """Promotions that are not over yet and start before `starts_before`."""
    if not restaurant_ids:
        return []
    stmt = (
        select(Promotion)
        .where(
            Promotion.restaurant_id.in_(restaurant_ids),
            Promotion.ends_at > now,
            Promotion.starts_at < starts_before,
        )
        .order_by(Promotion.starts_at, Promotion.id)
    )
    return db.scalars(stmt).all()


def saved_times(db: Session, user_id: int) -> dict[str, datetime]:
    """{restaurant_id: when the user saved it}."""
    stmt = select(WishlistItem.restaurant_id, WishlistItem.created_at).where(
        WishlistItem.user_id == user_id
    )
    return dict(db.execute(stmt).tuples().all())


def reviewed_times(db: Session, user_id: int) -> dict[str, datetime]:
    """{restaurant_id: when the user reviewed it}."""
    stmt = select(Review.restaurant_id, Review.created_at).where(Review.user_id == user_id)
    return dict(db.execute(stmt).tuples().all())


def add(db: Session, promotion: Promotion) -> Promotion:
    db.add(promotion)
    db.commit()
    db.refresh(promotion)
    return promotion
