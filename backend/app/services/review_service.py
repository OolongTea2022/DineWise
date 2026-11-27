"""Write and read reviews. Saving a review also updates the restaurant's rating and price."""

from statistics import median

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
        price_per_person=review.price_per_person,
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
    refresh_price(db, restaurant)


def refresh_price(db: Session, restaurant: Restaurant) -> None:
    """Recalculate the median "price per person" from reviews. Does not commit.

    We use the median, not the average, so one very high or low number does not move it much.
    """
    prices = review_crud.reported_prices(db, restaurant.id)
    restaurant.price_per_person = round(median(prices)) if prices else None
    restaurant.price_report_count = len(prices)


def list_for_restaurant(db: Session, restaurant_id: str) -> list[ReviewOut]:
    if restaurant_crud.get(db, restaurant_id) is None:
        raise NotFoundError("Restaurant not found")
    return [to_out(r) for r in review_crud.list_for_restaurant(db, restaurant_id)]


def save_review(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    rating: int,
    text: str,
    price_per_person: int | None = None,
) -> ReviewOut:
    """Create the user's review, or update it if they already wrote one."""
    restaurant = restaurant_crud.get_update(db, restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurant not found")
    text = text.strip()
    if not 1 <= rating <= 5:
        raise InvalidInputError("Rating must be 1 to 5 stars")
    if len(text) < 3:
        raise InvalidInputError("Please write a few words")
    if price_per_person is not None and not 1 <= price_per_person <= 500:
        raise InvalidInputError("Price per person must be 1 to 500 dollars")

    review = review_crud.get_by_user_and_restaurant(db, user.id, restaurant_id)
    if review is None:
        review = Review(user_id=user.id, restaurant_id=restaurant_id, rating=rating, text=text)
        db.add(review)
    else:
        review.rating = rating
        review.text = text
    review.price_per_person = price_per_person
    db.flush()
    refresh_rating(db, restaurant)
    db.commit()
    db.refresh(review)
    return to_out(review)


def delete_review(db: Session, user: User, restaurant_id: str) -> None:
    """Delete the user's own review of this restaurant and update its rating and price."""
    restaurant = restaurant_crud.get_update(db, restaurant_id)
    review = review_crud.get_by_user_and_restaurant(db, user.id, restaurant_id)
    if restaurant is None or review is None:
        raise NotFoundError("Review not found")
    db.delete(review)
    db.flush()
    refresh_rating(db, restaurant)
    db.commit()


def list_mine(db: Session, user: User) -> list[ReviewWithRestaurant]:
    rows = review_crud.list_for_user(db, user.id)
    return [to_out_with_restaurant(review, restaurant) for review, restaurant in rows]


def highlights(db: Session, limit: int = 6) -> list[ReviewWithRestaurant]:
    """Short 5-star reviews for the home page."""
    rows = review_crud.list_recent(db, limit=limit, min_rating=5, max_text_length=110)
    return [to_out_with_restaurant(review, restaurant) for review, restaurant in rows]


def recent(db: Session, limit: int = 30) -> list[ReviewWithRestaurant]:
    rows = review_crud.list_recent(db, limit=limit)
    return [to_out_with_restaurant(review, restaurant) for review, restaurant in rows]
