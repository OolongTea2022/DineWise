"""Address search, used to pick a start point for walking routes."""

from pydantic import BaseModel


class PlaceMatch(BaseModel):
    label: str  # short name, like "Barclays Center, Atlantic Avenue"
    latitude: float
    longitude: float
