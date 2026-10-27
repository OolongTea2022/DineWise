"""Database reads and writes for saved restaurants."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.restaurant import Restaurant
from app.models.wishlist import WishlistItem


def get(db: Session, user_id: int, restaurant_id: str) -> WishlistItem | None:
    return db.get(WishlistItem, (user_id, restaurant_id))


def list_for_user(db: Session, user_id: int) -> Sequence[tuple[WishlistItem, Restaurant]]:
    stmt = (
        select(WishlistItem, Restaurant)
        .join(Restaurant, Restaurant.id == WishlistItem.restaurant_id)
        .where(WishlistItem.user_id == user_id)
        .order_by(WishlistItem.created_at.desc())
    )
    return db.execute(stmt).tuples().all()


def add(db: Session, user_id: int, restaurant_id: str) -> WishlistItem:
    item = WishlistItem(user_id=user_id, restaurant_id=restaurant_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def remove(db: Session, item: WishlistItem) -> None:
    db.delete(item)
    db.commit()
