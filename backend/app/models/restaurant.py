"""Restaurants. Today the data comes from NYC Open Data; later it can come from Yelp."""

from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Restaurant(Base):
    __tablename__ = "restaurants"

    # Our own id, like "nyc-40364581". A Yelp place would be "yelp-<yelp id>".
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    categories: Mapped[list[str]] = mapped_column(JSON, default=list)
    cuisine_raw: Mapped[str | None] = mapped_column(String(100))
    # Guessed from the cuisine (NYC data has no prices). Used until reviews report prices.
    price: Mapped[str | None] = mapped_column(String(4))  # "$" to "$$$$"
    address: Mapped[str | None] = mapped_column(String(300))
    zipcode: Mapped[str | None] = mapped_column(String(10))
    phone: Mapped[str | None] = mapped_column(String(30))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    photos: Mapped[list[str]] = mapped_column(JSON, default=list)
    health_grade: Mapped[str | None] = mapped_column(String(2))
    # From OpenStreetMap (see services/osm_data.py). Empty if OSM has no match.
    opening_hours: Mapped[str | None] = mapped_column(String(255))  # OSM format
    website: Mapped[str | None] = mapped_column(String(300))
    features: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    osm_id: Mapped[str | None] = mapped_column(String(32))  # like "node/123"
    # Google Place ID (see services/google_place_ids.py). Used to ask Google for live details.
    # Text, not String(n): Google says Place IDs have no fixed maximum length.
    google_place_id: Mapped[str | None] = mapped_column(Text)
    inspection_date: Mapped[date | None] = mapped_column(Date)
    # Average of the reviews table. Updated every time a review is saved.
    rating: Mapped[float | None] = mapped_column(Float)
    review_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Median "price per person" (USD) from reviews, and how many reviews gave one.
    # Updated every time a review is saved. When set, it replaces the guessed price.
    price_per_person: Mapped[int | None] = mapped_column(Integer)
    price_report_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    source: Mapped[str] = mapped_column(String(32), default="nyc_open_data")
    source_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
