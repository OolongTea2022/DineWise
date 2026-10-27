from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.schemas.review import ReviewWithRestaurant
from app.services import review_service

router = APIRouter()


@router.get("/highlights", response_model=list[ReviewWithRestaurant])
def review_highlights(
    db: SessionDep, limit: Annotated[int, Query(ge=1, le=20)] = 6
) -> list[ReviewWithRestaurant]:
    """Short 5-star reviews for the home page."""
    return review_service.highlights(db, limit=limit)


@router.get("/recent", response_model=list[ReviewWithRestaurant])
def recent_reviews(
    db: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 30
) -> list[ReviewWithRestaurant]:
    """The newest reviews from everyone."""
    return review_service.recent(db, limit=limit)
