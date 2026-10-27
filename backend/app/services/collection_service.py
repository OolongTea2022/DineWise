"""The user's saved restaurants ("Collection", the wishlist feature)."""

from sqlalchemy.orm import Session

from app.crud import restaurant as restaurant_crud
from app.crud import wishlist as wishlist_crud
from app.models.user import User
from app.schemas.collection import CollectionItem
from app.services.errors import NotFoundError
from app.services.restaurant_service import to_dict, to_summary


def list_items(db: Session, user: User) -> list[CollectionItem]:
    return [
        CollectionItem(saved_at=item.created_at, restaurant=to_summary(to_dict(restaurant)))
        for item, restaurant in wishlist_crud.list_for_user(db, user.id)
    ]


def add(db: Session, user: User, restaurant_id: str) -> None:
    """Save a restaurant. Saving it twice is fine (nothing changes)."""
    if restaurant_crud.get(db, restaurant_id) is None:
        raise NotFoundError("Restaurant not found")
    if wishlist_crud.get(db, user.id, restaurant_id) is None:
        wishlist_crud.add(db, user.id, restaurant_id)


def remove(db: Session, user: User, restaurant_id: str) -> None:
    item = wishlist_crud.get(db, user.id, restaurant_id)
    if item is not None:
        wishlist_crud.remove(db, item)
