"""Address search for choosing a walking start point. Needs login (a shared free service)."""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser
from app.schemas.geo import PlaceMatch
from app.services import geocoding

router = APIRouter()


@router.get("/search", response_model=list[PlaceMatch])
def search_address(q: str, user: CurrentUser) -> list[PlaceMatch]:
    """Up to 5 places in New York City that match an address or place name."""
    try:
        return geocoding.search(q)
    except geocoding.GeocodingError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
