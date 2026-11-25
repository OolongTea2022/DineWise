"""Live Google data for the restaurant page (GET /api/restaurants/{id}/google).

Google's terms do not let us store this data, so it is fetched each time and never
saved. The frontend must show "Google Maps", each review's author, and the photo's
author next to this data.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

# ok:       data is here
# off:      Google data is turned off (GOOGLE_PLACES_MODE=off)
# no_match: we do not know this restaurant's Google Place ID
# limit:    our monthly call limit is used up (so we never pay)
# error:    Google could not be reached or returned an error
GoogleStatus = Literal["ok", "off", "no_match", "limit", "error"]


class GoogleAuthor(BaseModel):
    name: str
    url: str | None = None  # the author's Google Maps profile
    photo_url: str | None = None  # the author's small avatar


class GoogleReview(BaseModel):
    author: GoogleAuthor
    rating: int | None = None
    text: str = ""
    time: str | None = None  # like "2 months ago"
    maps_url: str | None = None  # this review on Google Maps


class GooglePhoto(BaseModel):
    url: str  # a short-lived image link from Google
    authors: list[GoogleAuthor] = []
    maps_url: str | None = None  # this photo on Google Maps


class GoogleDetails(BaseModel):
    status: GoogleStatus
    is_mock: bool = False  # True for fake data in mock mode
    rating: float | None = None
    rating_count: int | None = None
    price: str | None = None  # "$" to "$$$$"
    hours: list[str] = []  # like ["Monday: 11:00 AM – 10:00 PM", ...]
    website: str | None = None
    maps_url: str | None = None  # this place on Google Maps
    reviews: list[GoogleReview] = []
    photo: GooglePhoto | None = None  # the first of `photos` (kept for older code)
    photos: list[GooglePhoto] = []  # up to GOOGLE_PHOTOS_PER_VIEW real photos
    cached_at: datetime | None = None  # set when this is a saved copy (GOOGLE_CACHE_ENABLED)


class UsageCount(BaseModel):
    used: int
    limit: int  # our own limit; we stop calling Google here
    google_free: int  # Google's free calls per month for this kind


class GoogleUsage(BaseModel):
    """How many Google calls we made this month. Only "live" mode makes calls."""

    mode: str
    month: str  # like "2026-11" (Pacific time)
    resets_at: datetime  # start of next month
    place_details: UsageCount
    place_photo: UsageCount
    cache_enabled: bool  # GOOGLE_CACHE_ENABLED
    cache_hours: int
    cached_places: int  # restaurants with a saved copy that is still fresh
