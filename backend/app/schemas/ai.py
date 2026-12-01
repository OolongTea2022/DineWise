"""AI search ("Ask DineWise"). The answer is sent as a stream of events (see ai_search.py)."""

from datetime import datetime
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


class Origin(BaseModel):
    """Where the user starts walking from (NYU Tandon unless they choose another place)."""

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    label: str = Field(default="NYU Tandon", max_length=80)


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
    origin_label: str = Field(default="", max_length=80)  # like "My location"
    conversation_id: int | None = None  # add this turn to a saved conversation
    label: str = Field(default="", max_length=120)  # shown instead of an empty message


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
    walk_meters: int | None = None
    route: list[list[float]] | None = None  # [[lat, lon], ...] on streets; None = estimate
    route_exact: bool = False  # False = walking time estimated from the straight line
    arrive_at: str | None = None  # like "7:42 PM" if the user leaves now
    hours_note: str | None = None  # like "Open until 10:00 PM" or "Opens at 5:00 PM"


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
    origin: Origin | None = None  # the start point used for walking times
    conversation_id: int | None = None  # the saved conversation this turn belongs to


# ---------- Saved conversations ----------


class SavedTurn(BaseModel):
    """One question and its answer, as saved in a conversation."""

    message: str
    understood: str = ""
    filters: AskFilters = AskFilters()
    chips: list[Chip] = []
    result: AskResult
    asked_at: datetime


class ConversationSummary(BaseModel):
    id: int
    title: str
    turn_count: int
    updated_at: datetime
    places: list[str] = []  # names of the last turn's picks, for the history list


class LaterPlace(BaseModel):
    """One place on a "Maybe later" list, for the account page."""

    restaurant: RestaurantSummary
    photo_url: str | None = None  # a Google photo our cache already has
    conversation_id: int  # the AI search where it was saved
    conversation_title: str
    updated_at: datetime  # when that search was last used


class ConversationOut(BaseModel):
    id: int
    title: str
    turns: list[SavedTurn]
    later: list[MapPin]
    origin: Origin | None = None
    updated_at: datetime


class ConversationUpdate(BaseModel):
    """Change the "Maybe later" list or the start point. Fields left out stay the same."""

    later_ids: list[str] | None = Field(default=None, max_length=20)
    origin: Origin | None = None


# ---------- Deep dive (web research on one restaurant) ----------


class DeepDiveRequest(BaseModel):
    restaurant_id: str = Field(max_length=64)
    refresh: bool = False  # ignore a saved report and search again


class DeepDiveSource(BaseModel):
    number: int  # shown as [1], [2], ...
    title: str
    url: str
    site: str  # like "reddit.com"
    kind: str = "web"  # reddit, yelp, social, maps, delivery, official, web (for the chart)


class DeepDivePoint(BaseModel):
    text: str  # key words are marked like **this** (the page highlights them)
    sources: list[int] = []  # numbers of DeepDiveSource


class DeepDiveTag(BaseModel):
    """A short label for the "At a glance" part, like "Honey garlic shrimp"."""

    label: str
    sources: list[int] = []


class DeepDiveTone(BaseModel):
    """How positive the pages were overall."""

    level: Literal["very_positive", "mostly_positive", "mixed", "mostly_negative"]
    why: str
    sources: list[int] = []


class DeepDiveReport(BaseModel):
    restaurant_id: str
    name: str
    summary: str
    known_for: list[DeepDivePoint] = []  # dishes or things people mention most
    praise: list[DeepDivePoint] = []
    complaints: list[DeepDivePoint] = []
    tips: list[DeepDivePoint] = []  # waits, booking, best time, prices
    buzz: list[DeepDivePoint] = []  # social media, press, lists
    must_try: list[DeepDiveTag] = []  # "At a glance": dishes to order
    best_for: list[DeepDiveTag] = []  # like "Quick lunch", "Groups"
    red_flags: list[DeepDiveTag] = []  # like "May have moved", "Cash only"
    tone: DeepDiveTone | None = None
    web_price: DeepDivePoint | None = None  # real prices seen on the web, like "Bowls $15-19"
    match: Literal["high", "medium", "low"] = "medium"  # how sure we are it is the same place
    match_note: str = ""
    searches: list[str] = []  # what the AI searched for
    sources: list[DeepDiveSource] = []
    created_at: datetime
    from_cache: bool = False
    stale: bool = False  # older than AI_DEEP_DIVE_CACHE_DAYS: may be out of date
    is_mock: bool = False
    photo_url: str | None = None  # for the top of the report (not saved with it)


class SavedDeepDive(BaseModel):
    """A report we already have (opening it is free), or one that is being made now."""

    restaurant_id: str
    created_at: datetime | None = None
    stale: bool = False
    running: bool = False


class MyDeepDive(BaseModel):
    """One line in "My deep dives" on the account page."""

    restaurant_id: str
    name: str
    categories: list[str] = []
    photo_url: str | None = None
    created_at: datetime  # when the report was made
    viewed_at: datetime  # when this user last opened it
    stale: bool = False
    is_mock: bool = False
    summary: str = ""
    must_try: list[str] = []
    red_flags: list[str] = []
    tone: str | None = None


class DeepDiveStatus(BaseModel):
    mode: Literal["off", "mock", "live"]
    used_today: int
    daily_limit: int
