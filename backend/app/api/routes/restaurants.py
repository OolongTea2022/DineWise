from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, OptionalUser, SessionDep
from app.schemas.google import GoogleDetails
from app.schemas.promotion import PromotionOut
from app.schemas.reservation import ReservationCreate, ReservationOut
from app.schemas.restaurant import (
    CategoryCount,
    CompareResponse,
    RestaurantDetail,
    RestaurantSearchResponse,
    RestaurantSummary,
)
from app.schemas.review import ReviewCreate, ReviewOut
from app.services import (
    google_places,
    promotion_service,
    reservation_service,
    restaurant_service,
    review_service,
)

router = APIRouter()


@router.get("", response_model=RestaurantSearchResponse)
def search_restaurants(
    db: SessionDep,
    q: str = "",
    cuisine: str | None = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    max_price: Annotated[int | None, Query(ge=1, le=4)] = None,
    sort_by: str = "default",
    lat: float | None = None,
    lon: float | None = None,
    radius_km: Annotated[float | None, Query(gt=0, le=50)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RestaurantSearchResponse:
    """Search by name or cuisine, filter, and sort.

    sort_by: default, rating, distance, price_asc, price_desc.
    Send lat/lon to get distance_km on each result (otherwise NYU Tandon is used
    for distance sorting).
    """
    return restaurant_service.search(
        db,
        query=q,
        cuisine=cuisine,
        min_rating=min_rating,
        max_price=max_price,
        sort_by=sort_by,
        lat=lat,
        lon=lon,
        radius_km=radius_km,
        limit=limit,
        offset=offset,
    )


@router.get("/categories", response_model=list[CategoryCount])
def list_categories(db: SessionDep) -> list[CategoryCount]:
    """All cuisines with how many restaurants have them (for the filter menu)."""
    return restaurant_service.categories(db)


@router.get("/nearby", response_model=list[RestaurantSummary])
def nearby_restaurants(
    db: SessionDep,
    lat: float,
    lon: float,
    radius_km: Annotated[float, Query(gt=0, le=50)] = 1.0,
    limit: Annotated[int, Query(ge=1, le=1000)] = 50,
) -> list[RestaurantSummary]:
    """Store locator: restaurants within radius_km, closest first."""
    return restaurant_service.nearby(db, lat=lat, lon=lon, radius_km=radius_km, limit=limit)


@router.get("/compare", response_model=CompareResponse)
def compare_two(
    db: SessionDep,
    left: str,
    right: str,
    lat: float | None = None,
    lon: float | None = None,
) -> CompareResponse:
    """Compare two restaurants: rating, price, number of reviews and distance."""
    return restaurant_service.compare(db, left, right, lat=lat, lon=lon)


@router.get("/{restaurant_id}", response_model=RestaurantDetail)
def restaurant_detail(
    restaurant_id: str, db: SessionDep, user: OptionalUser
) -> RestaurantDetail:
    return restaurant_service.get_detail(db, restaurant_id, user)


@router.get("/{restaurant_id}/google", response_model=GoogleDetails)
def restaurant_google(restaurant_id: str, db: SessionDep) -> GoogleDetails:
    """Live Google rating, price, hours, reviews and photo (never stored).

    Always answers 200. Check `status`: ok, off, no_match, limit or error.
    """
    return google_places.get_google_details(db, restaurant_id)


@router.get("/{restaurant_id}/reviews", response_model=list[ReviewOut])
def restaurant_reviews(restaurant_id: str, db: SessionDep) -> list[ReviewOut]:
    return review_service.list_for_restaurant(db, restaurant_id)


@router.post(
    "/{restaurant_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED
)
def write_review(
    restaurant_id: str, body: ReviewCreate, db: SessionDep, user: CurrentUser
) -> ReviewOut:
    """Write a review (or update your old one). Needs login."""
    return review_service.save_review(
        db,
        user,
        restaurant_id,
        rating=body.rating,
        text=body.text,
        price_per_person=body.price_per_person,
    )


@router.delete("/{restaurant_id}/reviews", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_review(restaurant_id: str, db: SessionDep, user: CurrentUser) -> Response:
    """Delete your own review of this restaurant. Needs login."""
    review_service.delete_review(db, user, restaurant_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{restaurant_id}/promotions", response_model=list[PromotionOut])
def restaurant_promotions(restaurant_id: str, db: SessionDep) -> list[PromotionOut]:
    """Events and deals that are on now or start within 30 days."""
    return promotion_service.for_restaurant(db, restaurant_id)


@router.post(
    "/{restaurant_id}/reservations",
    response_model=ReservationOut,
    status_code=status.HTTP_201_CREATED,
)
def request_reservation(
    restaurant_id: str, body: ReservationCreate, db: SessionDep, user: CurrentUser
) -> ReservationOut:
    """Ask for a table (date and time in New York time). Needs login."""
    return reservation_service.create(db, user, restaurant_id, body)
