"""Saved restaurants (the API contract)."""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.restaurant import RestaurantSummary


class CollectionItem(BaseModel):
    saved_at: datetime
    restaurant: RestaurantSummary
