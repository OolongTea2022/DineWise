"""Write and read reviews. Saving a review also updates the restaurant's rating."""

from sqlalchemy.orm import Session

from app.crud import restaurant as restaurant_crud
from app.crud import review as review_crud
from app.models.restaurant import Restaurant
from app.models.review import Review
from app.models.user import User
from app.schemas.review import ReviewAuthor, ReviewOut, ReviewWithRestaurant
from app.services.errors import InvalidInputError, NotFoundError


def to_out(review: Review) -> ReviewOut:
    return ReviewOut(
        id=review.id,
        restaurant_id=review.restaurant_id,
        rating=review.rating,
        text=review.text,
        is_demo=review.is_demo,
        created_at=review.created_at,
        author=ReviewAuthor(id=review.user.id, display_name=review.user.display_name),
    )


def to_out_with_restaurant(review: Review, restaurant: Restaurant) -> ReviewWithRestaurant:
    photos = restaurant.photos or []
    return ReviewWithRestaurant(
        **to_out(review).model_dump(),
        restaurant_name=restaurant.name,
        restaurant_photo=photos[0] if photos else None,
    )


def refresh_rating(db: Session, restaurant: Restaurant) -> None:
    """Recalculate the average stars and review count. Does not commit."""
    average, count = review_crud.rating_stats(db, restaurant.id)
    restaurant.rating = round(average, 2) if average is not None else None
    restaurant.review_count = count


def list_for_restaurant(db: Session, restaurant_id: str) -> list[ReviewOut]:
    if restaurant_crud.get(db, restaurant_id) is None:
        raise NotFoundError("Restaurant not found")
    return [to_out(r) for r in review_crud.list_for_restaurant(db, restaurant_id)]


def save_review(
    db: Session, user: User, restaurant_id: str, *, rating: int, text: str
) -> ReviewOut:
    """Create the user's review, or update it if they already wrote one."""
    restaurant = restaurant_crud.get(db, restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurant not found")
    text = text.strip()
    if not 1 <= rating <= 5:
        raise InvalidInputError("Rating must be 1 to 5 stars")
    if len(text) < 3:
        raise InvalidInputError("Please write a few words")

    review = review_crud.get_by_user_and_restaurant(db, user.id, restaurant_id)
    if review is None:
        review = Review(user_id=user.id, restaurant_id=restaurant_id, rating=rating, text=text)
        db.add(review)
    else:
        review.rating = rating
        review.text = text
    db.flush()
    refresh_rating(db, restaurant)
    db.commit()
    db.refresh(review)
    return to_out(review)


def highlights(db: Session, limit: int = 6) -> list[ReviewWithRestaurant]:
    """Short 5-star reviews for the home page."""
    rows = review_crud.list_recent(db, limit=limit, min_rating=5, max_text_length=110)
    return [to_out_with_restaurant(review, restaurant) for review, restaurant in rows]


def recent(db: Session, limit: int = 30) -> list[ReviewWithRestaurant]:
    rows = review_crud.list_recent(db, limit=limit)
    return [to_out_with_restaurant(review, restaurant) for review, restaurant in rows]
