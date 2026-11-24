"""Reservation requests. Date and time are New York local time."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.restaurant import RestaurantSummary


class ReservationCreate(BaseModel):
    date: dt.date
    time: dt.time
    party_size: int = Field(ge=1, le=20)
    note: str = Field(default="", max_length=300)


class ReservationOut(BaseModel):
    id: int
    restaurant: RestaurantSummary
    date: dt.date  # New York local date
    time: dt.time  # New York local time
    party_size: int
    note: str
    status: Literal["requested", "cancelled"]
    is_past: bool
    created_at: dt.datetime
