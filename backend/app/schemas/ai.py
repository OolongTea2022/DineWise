"""AI search ("Ask DineWise"). The answer is sent as a stream of events (see ai_search.py)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.restaurant import RestaurantSummary

Feature = Literal[
    "vegetarian", "vegan", "outdoor_seating", "takeout", "delivery", "wheelchair", "wifi"
]


class AskFilters(BaseModel):
    """What the user wants, in a form our search understands. Shown as chips on the page."""

    cuisines: list[str] = []  # any of these (names from our cuisine list)
    max_price: int | None = Field(default=None, ge=1, le=4)  # 1 = "$" ... 4 = "$$$$"
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_walk_minutes: int | None = Field(default=None, ge=1, le=120)
    features: list[Feature] = []  # all of these
    open_now: bool = False
    name: str = ""  # part of a restaurant name, only if the user named a place
    party_size: int | None = Field(default=None, ge=1, le=50)  # shown, not used to filter


class AskTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=2000)


class AskRequest(BaseModel):
    message: str = Field(default="", max_length=500)
    history: list[AskTurn] = Field(default=[], max_length=12)  # earlier turns, oldest first
    filters: AskFilters | None = None  # the last turn's filters (the AI changes them)
    edited_filters: AskFilters | None = None  # the user edited the chips: use these, skip the AI
    previous_ids: list[str] = Field(default=[], max_length=10)  # the last turn's picks
    later_ids: list[str] = Field(default=[], max_length=20)  # the "Maybe later" list
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)


class Chip(BaseModel):
    key: str  # which filter, so the page can remove it
    label: str


class AskQuote(BaseModel):
    review_id: int
    text: str  # the review's own words, never changed by the AI
    author: str
    rating: int


class AskPick(BaseModel):
    restaurant: RestaurantSummary
    reason: str
    is_top: bool = False
    is_new: bool = True  # not in the last turn's picks
    walk_minutes: int
    open_now: bool | None = None  # None = we do not know the hours
    deal: str | None = None  # title of a current event or deal
    photo_url: str | None = None  # a saved Google photo, if the cache has one
    quote: AskQuote | None = None


class MapPin(BaseModel):
    id: str
    name: str
    latitude: float
    longitude: float


class AskStatus(BaseModel):
    mode: Literal["off", "mock", "live"]
    used_today: int
    daily_limit: int


class AskResult(BaseModel):
    intro: str
    picks: list[AskPick]
    dropped: list[MapPin] = []  # last turn's picks that are not picked any more
    later_add: list[str] = []  # ids the AI put on the "Maybe later" list
    later_remove: list[str] = []
    later: list[MapPin] = []  # the whole "Maybe later" list after this turn
    tip: str | None = None
    notice: str | None = None  # like "We relaxed the walking time to find more places"
    is_mock: bool = False
    fallback: bool = False  # True when the AI failed and simple rules were used
    used_today: int = 0
    daily_limit: int = 0
