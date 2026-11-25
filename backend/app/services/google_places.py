"""Live Google details for the restaurant page: rating, price, hours, reviews and a photo.

Rules we follow (Google's terms + our own budget):
- We only store the Google Place ID. Everything else is fetched live and never saved.
- Before each call we add 1 to a monthly counter (crud/api_usage.py). If the counter
  is at our limit, we do not call Google. Our limits (600 details, 900 photos) are below
  Google's free 1,000 per month, so we never pay. Months follow Pacific time: a new
  month starts there later than in UTC, so our count never starts again before Google's.
- If Google fails or the limit is reached, the page still works: it just shows our own
  data without the Google part.
- GOOGLE_PLACES_MODE=mock (the default) returns fake data and makes no calls at all.

One page view costs at most 1 "place details" call + GOOGLE_PHOTOS_PER_VIEW (3) photo calls.
If the photo limit is used up, the page shows our example photos instead.
With GOOGLE_CACHE_ENABLED=true the answer is saved for GOOGLE_CACHE_HOURS (see
google_cache.py), so the same restaurant costs nothing again during that time.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.crud import api_usage as api_usage_crud
from app.crud import restaurant as restaurant_crud
from app.schemas.google import (
    GoogleAuthor,
    GoogleDetails,
    GooglePhoto,
    GoogleReview,
    GoogleUsage,
    UsageCount,
)
from app.services import google_cache
from app.services.errors import NotFoundError

BASE_URL = "https://places.googleapis.com/v1"
# Only the fields the page shows. "reviews" makes it one "Enterprise + Atmosphere" call.
DETAILS_FIELDS = ",".join(
    [
        "rating",
        "userRatingCount",
        "priceLevel",
        "regularOpeningHours.weekdayDescriptions",
        "websiteUri",
        "googleMapsUri",
        "reviews",
        "photos",
    ]
)
PHOTO_WIDTH_PX = 800
TIMEOUT_SECONDS = 8
DETAILS_KIND = "place_details"
PHOTO_KIND = "place_photo"
GOOGLE_FREE_PER_MONTH = 1000  # for both kinds we use
PACIFIC = ZoneInfo("America/Los_Angeles")

PRICE_LEVELS = {
    "PRICE_LEVEL_INEXPENSIVE": "$",
    "PRICE_LEVEL_MODERATE": "$$",
    "PRICE_LEVEL_EXPENSIVE": "$$$",
    "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$",
}


class GoogleError(Exception):
    """Google could not be reached or returned an error."""


def current_month() -> str:
    return datetime.now(PACIFIC).strftime("%Y-%m")


def next_month_start() -> datetime:
    now = datetime.now(PACIFIC)
    if now.month == 12:
        return datetime(now.year + 1, 1, 1, tzinfo=PACIFIC)
    return datetime(now.year, now.month + 1, 1, tzinfo=PACIFIC)


def usage_report(db: Session) -> GoogleUsage:
    settings = get_settings()
    month = current_month()

    def count(kind: str, limit: int) -> UsageCount:
        used = api_usage_crud.get_count(db, kind, month)
        return UsageCount(used=used, limit=limit, google_free=GOOGLE_FREE_PER_MONTH)

    return GoogleUsage(
        mode=settings.GOOGLE_PLACES_MODE,
        month=month,
        resets_at=next_month_start(),
        place_details=count(DETAILS_KIND, settings.GOOGLE_DETAILS_MONTHLY_LIMIT),
        place_photo=count(PHOTO_KIND, settings.GOOGLE_PHOTOS_MONTHLY_LIMIT),
        cache_enabled=settings.GOOGLE_CACHE_ENABLED,
        cache_hours=settings.GOOGLE_CACHE_HOURS,
        cached_places=google_cache.count_fresh(db),
    )


def http_get_json(url: str, api_key: str, field_mask: str | None = None) -> dict[str, Any]:
    """GET a Google URL. The key goes in a header, so it never shows up in URLs or logs."""
    headers = {"X-Goog-Api-Key": api_key}
    if field_mask:
        headers["X-Goog-FieldMask"] = field_mask
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise GoogleError(str(error)) from error


def get_google_details(db: Session, restaurant_id: str) -> GoogleDetails:
    restaurant = restaurant_crud.get(db, restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurant not found")

    settings = get_settings()
    if settings.GOOGLE_PLACES_MODE == "off":
        return GoogleDetails(status="off")
    if not restaurant.google_place_id:
        return GoogleDetails(status="no_match")
    if settings.GOOGLE_PLACES_MODE == "mock":
        return mock_details(restaurant.google_place_id)
    if not settings.GOOGLE_PLACES_API_KEY:
        return GoogleDetails(status="error")

    place_id = restaurant.google_place_id
    if google_cache.is_on():
        cached = google_cache.read(db, place_id)
        if cached is not None:
            return cached  # no Google calls at all

    key = settings.GOOGLE_PLACES_API_KEY
    month = current_month()
    if not api_usage_crud.try_use(db, DETAILS_KIND, month, settings.GOOGLE_DETAILS_MONTHLY_LIMIT):
        return GoogleDetails(status="limit")

    place_url = f"{BASE_URL}/places/{urllib.parse.quote(place_id)}"
    try:
        data = http_get_json(place_url, key, DETAILS_FIELDS)
    except GoogleError:
        return GoogleDetails(status="error")
    details = parse_details(data)

    # Photos are extra: if one fails or the limit is used up, we still show the rest.
    for photo in (data.get("photos") or [])[: settings.GOOGLE_PHOTOS_PER_VIEW]:
        if not api_usage_crud.try_use(db, PHOTO_KIND, month, settings.GOOGLE_PHOTOS_MONTHLY_LIMIT):
            break
        fetched = fetch_photo(photo, key)
        if fetched:
            details.photos.append(fetched)
    details.photo = details.photos[0] if details.photos else None
    if google_cache.is_on():
        # Only good answers are saved. Errors and "limit" are tried again next time.
        return google_cache.save(db, place_id, details)
    return details


def parse_details(data: dict[str, Any]) -> GoogleDetails:
    """Turn Google's answer into our GoogleDetails (without the photo)."""
    reviews = []
    for review in data.get("reviews") or []:
        author = review.get("authorAttribution") or {}
        reviews.append(
            GoogleReview(
                author=to_author(author),
                rating=review.get("rating"),
                text=(review.get("text") or {}).get("text", ""),
                time=review.get("relativePublishTimeDescription"),
                maps_url=review.get("googleMapsUri"),
            )
        )
    return GoogleDetails(
        status="ok",
        rating=data.get("rating"),
        rating_count=data.get("userRatingCount"),
        price=PRICE_LEVELS.get(data.get("priceLevel", "")),
        hours=(data.get("regularOpeningHours") or {}).get("weekdayDescriptions", []),
        website=data.get("websiteUri"),
        maps_url=data.get("googleMapsUri"),
        reviews=reviews,
    )


def fetch_photo(photo: dict[str, Any], api_key: str) -> GooglePhoto | None:
    """Ask Google for a short-lived link to the photo image."""
    name = photo.get("name")
    if not name:
        return None
    query = urllib.parse.urlencode({"maxWidthPx": PHOTO_WIDTH_PX, "skipHttpRedirect": "true"})
    try:
        data = http_get_json(f"{BASE_URL}/{name}/media?{query}", api_key)
    except GoogleError:
        return None
    if not data.get("photoUri"):
        return None
    authors = [to_author(a) for a in photo.get("authorAttributions") or []]
    return GooglePhoto(url=data["photoUri"], authors=authors, maps_url=photo.get("googleMapsUri"))


def to_author(author: dict[str, Any]) -> GoogleAuthor:
    return GoogleAuthor(
        name=author.get("displayName") or "Google user",
        url=author.get("uri"),
        photo_url=author.get("photoUri"),
    )


def mock_details(place_id: str) -> GoogleDetails:
    """Fake data for development: no calls, no cost. The page labels it as mock."""
    maps_url = f"https://www.google.com/maps/place/?q=place_id:{place_id}"
    return GoogleDetails(
        status="ok",
        is_mock=True,
        rating=4.4,
        rating_count=321,
        price="$$",
        hours=[
            "Monday: 11:00 AM – 10:00 PM",
            "Tuesday: 11:00 AM – 10:00 PM",
            "Wednesday: 11:00 AM – 10:00 PM",
            "Thursday: 11:00 AM – 10:00 PM",
            "Friday: 11:00 AM – 11:00 PM",
            "Saturday: 10:00 AM – 11:00 PM",
            "Sunday: 10:00 AM – 9:00 PM",
        ],
        maps_url=maps_url,
        reviews=[
            GoogleReview(
                author=GoogleAuthor(name="Mock reviewer A"),
                rating=5,
                text="(Mock review) Great food and friendly staff.",
                time="a week ago",
                maps_url=maps_url,
            ),
            GoogleReview(
                author=GoogleAuthor(name="Mock reviewer B"),
                rating=4,
                text="(Mock review) Good value. It gets busy at lunch.",
                time="a month ago",
                maps_url=maps_url,
            ),
        ],
    )
