"""Database reads and writes for restaurants."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.restaurant import Restaurant


def list_all(db: Session) -> Sequence[Restaurant]:
    """All restaurants, best rated first. (A few hundred rows, so this is fine.)"""
    stmt = select(Restaurant).order_by(
        Restaurant.rating.desc().nulls_last(),
        Restaurant.review_count.desc(),
        Restaurant.name,
    )
    return db.scalars(stmt).all()


def get(db: Session, restaurant_id: str) -> Restaurant | None:
    return db.get(Restaurant, restaurant_id)


def get_update(db: Session, restaurant_id: str) -> Restaurant | None:
    stmt = select(Restaurant).where(Restaurant.id == restaurant_id).with_for_update()
    return db.scalar(stmt)


def get_many(db: Session, restaurant_ids: list[str]) -> list[Restaurant]:
    if not restaurant_ids:
        return []
    stmt = select(Restaurant).where(Restaurant.id.in_(restaurant_ids))
    return list(db.scalars(stmt).all())


def save(db: Session, restaurant: Restaurant) -> Restaurant:
    """Insert or update one restaurant (matched by id). Does not commit."""
    return db.merge(restaurant)
