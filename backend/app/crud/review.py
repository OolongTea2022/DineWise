"""Database reads and writes for reviews."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.restaurant import Restaurant
from app.models.review import Review


def list_for_restaurant(db: Session, restaurant_id: str, limit: int = 50) -> Sequence[Review]:
    stmt = (
        select(Review)
        .where(Review.restaurant_id == restaurant_id)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(limit)
    )
    return db.scalars(stmt).unique().all()


def get_by_user_and_restaurant(db: Session, user_id: int, restaurant_id: str) -> Review | None:
    stmt = select(Review).where(Review.user_id == user_id, Review.restaurant_id == restaurant_id)
    return db.scalars(stmt).unique().first()


def reported_prices(db: Session, restaurant_id: str) -> list[int]:
    """Every "price per person" that reviews of this restaurant gave."""
    stmt = select(Review.price_per_person).where(
        Review.restaurant_id == restaurant_id, Review.price_per_person.is_not(None)
    )
    return list(db.scalars(stmt).all())


def list_recent(
    db: Session,
    *,
    limit: int,
    min_rating: int = 1,
    max_text_length: int | None = None,
) -> Sequence[tuple[Review, Restaurant]]:
    stmt = (
        select(Review, Restaurant)
        .join(Restaurant, Restaurant.id == Review.restaurant_id)
        .where(Review.rating >= min_rating)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(limit)
    )
    if max_text_length is not None:
        stmt = stmt.where(func.length(Review.text) <= max_text_length)
    return db.execute(stmt).unique().tuples().all()


def rating_stats(db: Session, restaurant_id: str) -> tuple[float | None, int]:
    """(average stars, number of reviews) for one restaurant."""
    stmt = select(func.avg(Review.rating), func.count(Review.id)).where(
        Review.restaurant_id == restaurant_id
    )
    average, count = db.execute(stmt).one()
    return (float(average) if average is not None else None), int(count)


def list_for_user(db: Session, user_id: int) -> Sequence[tuple[Review, Restaurant]]:
    """All reviews by one user, newest first, with their restaurant."""
    stmt = (
        select(Review, Restaurant)
        .join(Restaurant, Restaurant.id == Review.restaurant_id)
        .where(Review.user_id == user_id)
        .order_by(Review.created_at.desc(), Review.id.desc())
    )
    return db.execute(stmt).unique().tuples().all()
