"""Restaurant data sent to the frontend (the API contract)."""

from datetime import date

from pydantic import BaseModel


class RestaurantSummary(BaseModel):
    """Short info for cards and lists."""

    id: str
    name: str
    categories: list[str]
    price: str | None  # "$" to "$$$$"
    price_level: int | None  # 1 to 4
    rating: float | None  # average stars, 1 to 5
    review_count: int
    address: str | None
    latitude: float
    longitude: float
    photo: str | None  # first photo URL
    health_grade: str | None  # NYC health grade: A, B or C
    distance_km: float | None = None  # only when the request has a location
    # Median price per person (USD) from reviews. None = "price" is only a guess from the cuisine.
    price_per_person: int | None = None
    price_report_count: int = 0  # how many reviews gave a price


class RestaurantDetail(RestaurantSummary):
    """Everything for the restaurant page."""

    phone: str | None
    zipcode: str | None
    photos: list[str]
    cuisine_raw: str | None
    inspection_date: date | None
    source: str
    map_url: str
    is_saved: bool = False  # True if the logged-in user saved it
    # From OpenStreetMap. Missing for places OSM does not have.
    opening_hours: str | None = None  # OSM format, like "Mo-Fr 11:00-22:00; Sa 12:00-23:00"
    website: str | None = None
    features: list[str] = []  # like "vegetarian", "outdoor_seating", "wifi"


class RestaurantSearchResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[RestaurantSummary]


class CategoryCount(BaseModel):
    name: str
    count: int


class Location(BaseModel):
    latitude: float
    longitude: float


class CompareRestaurant(BaseModel):
    id: str
    name: str
    rating: float | None
    price: str | None
    price_level: int | None
    review_count: int | None
    distance_m: float | None
    missing_fields: list[str]


class CompareMetric(BaseModel):
    left: float | None
    right: float | None
    unit: str
    direction: str  # "higher" or "lower" is better
    status: str  # "different", "equal" or "unavailable"
    preferred_id: str | None
    difference: float | None
    missing_ids: list[str]


class CompareResponse(BaseModel):
    restaurants: list[CompareRestaurant]
    metrics: dict[str, CompareMetric]
    distance_basis: str
    origin: Location | None
    # Extra for the page: photos, address, ...
    details: list[RestaurantSummary]
    # The restaurant that wins more metrics (None if it is a tie)
    overall_preferred_id: str | None
    wins: dict[str, int]
