"""Review data (the API contract)."""

from datetime import datetime

from pydantic import BaseModel, Field


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str = Field(min_length=3, max_length=2000)
    price_per_person: int | None = Field(default=None, ge=1, le=500)  # USD, optional


class ReviewAuthor(BaseModel):
    id: int
    display_name: str


class ReviewOut(BaseModel):
    id: int
    restaurant_id: str
    rating: int
    text: str
    is_demo: bool
    created_at: datetime
    author: ReviewAuthor
    price_per_person: int | None = None  # USD, if the reviewer gave it


class ReviewWithRestaurant(ReviewOut):
    restaurant_name: str
    restaurant_photo: str | None
