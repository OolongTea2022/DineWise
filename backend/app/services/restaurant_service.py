"""Restaurant features: search, nearby (store locator), details and compare.

The team's pure functions do the real work:
  search.search_restaurants   - filter and sort
  location.find_nearby        - distance with the Haversine formula
  comparison.compare_restaurants - side by side compare
This file loads restaurants from the database, turns them into the dict shape
those functions expect, and turns the results into API schemas.
"""

from typing import Any
from urllib.parse import quote_plus

from sqlalchemy.orm import Session

from app.crud import restaurant as restaurant_crud
from app.crud import wishlist as wishlist_crud
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.restaurant import (
    CategoryCount,
    CompareResponse,
    RestaurantDetail,
    RestaurantSearchResponse,
    RestaurantSummary,
)
from app.services.comparison import compare_restaurants
from app.services.errors import InvalidInputError, NotFoundError
from app.services.location import find_nearby
from app.services.search import VALID_SORT_OPTIONS, search_restaurants

# NYU Tandon (MetroTech). Used for "distance" sorting when the user gives no location.
DEFAULT_LOCATION = (40.6942, -73.9866)
# "No radius" when we only want distances, not a filter
EVERYWHERE_KM = 20_000.0


def price_from_amount(dollars: int) -> str:
    """Turn a price per person (USD) into "$" to "$$$$"."""
    if dollars <= 15:
        return "$"
    if dollars <= 30:
        return "$$"
    if dollars <= 60:
        return "$$$"
    return "$$$$"


def to_dict(restaurant: Restaurant) -> dict[str, Any]:
    """One dict that works with search.py, location.py and comparison.py."""
    # Prices from reviews win. Without them we use the price guessed from the cuisine.
    if restaurant.price_per_person is not None:
        price = price_from_amount(restaurant.price_per_person)
    else:
        price = restaurant.price
    # Round once here, so every page (cards, details, compare) shows the same number.
    rating = round(restaurant.rating, 1) if restaurant.rating is not None else None
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "categories": list(restaurant.categories or []),
        "rating": rating,
        "price": price,
        "price_level": len(price) if price else None,
        "review_count": restaurant.review_count,
        "latitude": restaurant.latitude,
        "longitude": restaurant.longitude,
        "coordinates": {"latitude": restaurant.latitude, "longitude": restaurant.longitude},
        "address": restaurant.address,
        "photos": list(restaurant.photos or []),
        "health_grade": restaurant.health_grade,
        "price_per_person": restaurant.price_per_person,
        "price_report_count": restaurant.price_report_count or 0,
    }


def to_summary(data: dict[str, Any]) -> RestaurantSummary:
    photos = data.get("photos") or []
    distance = data.get("distance_km")
    return RestaurantSummary(
        id=data["id"],
        name=data["name"],
        categories=data["categories"],
        price=data["price"],
        price_level=data["price_level"],
        rating=round(data["rating"], 1) if data["rating"] is not None else None,
        review_count=data["review_count"] or 0,
        address=data["address"],
        latitude=data["latitude"],
        longitude=data["longitude"],
        photo=photos[0] if photos else None,
        health_grade=data["health_grade"],
        distance_km=round(distance, 3) if distance is not None else None,
        price_per_person=data.get("price_per_person"),
        price_report_count=data.get("price_report_count") or 0,
    )


def _check_location(lat: float | None, lon: float | None) -> tuple[float, float] | None:
    if lat is None and lon is None:
        return None
    if lat is None or lon is None:
        raise InvalidInputError("Send both lat and lon, or neither")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise InvalidInputError("lat/lon is out of range")
    return lat, lon


def search(
    db: Session,
    *,
    query: str = "",
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
    sort_by: str = "default",
    lat: float | None = None,
    lon: float | None = None,
    radius_km: float | None = None,
    limit: int = 24,
    offset: int = 0,
) -> RestaurantSearchResponse:
    if sort_by not in VALID_SORT_OPTIONS:
        raise InvalidInputError(f"sort_by must be one of: {', '.join(sorted(VALID_SORT_OPTIONS))}")
    location = _check_location(lat, lon)
    if location is None and (sort_by == "distance" or radius_km is not None):
        location = DEFAULT_LOCATION

    restaurants = [to_dict(r) for r in restaurant_crud.list_all(db)]
    if location is not None:
        radius = radius_km if radius_km is not None else EVERYWHERE_KM
        nearby = find_nearby(restaurants, location[0], location[1], radius)
        order = {r["id"]: i for i, r in enumerate(restaurants)}
        # find_nearby sorts by distance; keep the "best rated first" order for default sort
        restaurants = sorted(nearby, key=lambda r: order[r["id"]])

    query = query.strip()
    filters = {
        "cuisine": cuisine.strip() if cuisine and cuisine.strip() else None,
        "min_rating": min_rating,
        "max_price": max_price,
    }
    results = search_restaurants(restaurants, query=query, sort_by=sort_by, **filters)
    if query:
        # The search box says "restaurants or cuisines", so also match categories.
        found = {r["id"] for r in results}
        lowered = query.casefold()
        by_category = [
            r
            for r in restaurants
            if r["id"] not in found and any(lowered in c.casefold() for c in r["categories"])
        ]
        extra = search_restaurants(by_category, query="", **filters)
        if extra:
            # Keep the original order, then sort everything again.
            wanted = found | {r["id"] for r in extra}
            merged = [r for r in restaurants if r["id"] in wanted]
            results = search_restaurants(merged, query="", sort_by=sort_by)

    page = results[offset : offset + limit]
    return RestaurantSearchResponse(
        total=len(results), limit=limit, offset=offset, items=[to_summary(r) for r in page]
    )


def nearby(
    db: Session, *, lat: float, lon: float, radius_km: float = 1.0, limit: int = 50
) -> list[RestaurantSummary]:
    """Store locator: places inside the radius, closest first."""
    location = _check_location(lat, lon)
    assert location is not None
    if radius_km <= 0 or radius_km > 50:
        raise InvalidInputError("radius_km must be between 0 and 50")
    restaurants = [to_dict(r) for r in restaurant_crud.list_all(db)]
    found = find_nearby(restaurants, location[0], location[1], radius_km)
    return [to_summary(r) for r in found[:limit]]


def categories(db: Session) -> list[CategoryCount]:
    counts: dict[str, int] = {}
    for restaurant in restaurant_crud.list_all(db):
        for category in restaurant.categories or []:
            counts[category] = counts.get(category, 0) + 1
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [CategoryCount(name=name, count=count) for name, count in ordered]


def get_detail(db: Session, restaurant_id: str, user: User | None) -> RestaurantDetail:
    restaurant = restaurant_crud.get(db, restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurant not found")
    summary = to_summary(to_dict(restaurant))
    map_query = quote_plus(f"{restaurant.name} {restaurant.address or ''}")
    is_saved = user is not None and wishlist_crud.get(db, user.id, restaurant.id) is not None
    return RestaurantDetail(
        **summary.model_dump(),
        phone=restaurant.phone,
        zipcode=restaurant.zipcode,
        photos=list(restaurant.photos or []),
        cuisine_raw=restaurant.cuisine_raw,
        inspection_date=restaurant.inspection_date,
        source=restaurant.source,
        map_url=f"https://www.google.com/maps/search/?api=1&query={map_query}",
        is_saved=is_saved,
        opening_hours=restaurant.opening_hours,
        website=restaurant.website,
        features=list(restaurant.features or []),
    )


def compare(
    db: Session,
    left_id: str,
    right_id: str,
    lat: float | None = None,
    lon: float | None = None,
) -> CompareResponse:
    if left_id == right_id:
        raise InvalidInputError("Pick two different restaurants")
    location = _check_location(lat, lon) or DEFAULT_LOCATION
    found = {r.id: r for r in restaurant_crud.get_many(db, [left_id, right_id])}
    missing = [rid for rid in (left_id, right_id) if rid not in found]
    if missing:
        raise NotFoundError(f"Restaurant not found: {', '.join(missing)}")
    left, right = to_dict(found[left_id]), to_dict(found[right_id])
    try:
        result = compare_restaurants(
            left, right, user_location={"latitude": location[0], "longitude": location[1]}
        )
    except ValueError as error:
        raise InvalidInputError(str(error)) from error

    wins = {left_id: 0, right_id: 0}
    for metric in result["metrics"].values():
        if metric["preferred_id"] in wins:
            wins[metric["preferred_id"]] += 1
    overall = None
    if wins[left_id] != wins[right_id]:
        overall = left_id if wins[left_id] > wins[right_id] else right_id

    details = []
    for data in (left, right):
        with_distance = find_nearby([data], location[0], location[1], EVERYWHERE_KM)
        details.append(to_summary(with_distance[0] if with_distance else data))

    return CompareResponse(
        **result, details=details, overall_preferred_id=overall, wins=wins
    )
