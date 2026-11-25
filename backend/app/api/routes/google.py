"""Google Places usage, so we can see how many free calls are left this month."""

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.schemas.google import GoogleUsage
from app.services import google_places

router = APIRouter()


@router.get("/usage", response_model=GoogleUsage)
def google_usage(db: SessionDep) -> GoogleUsage:
    """Calls counted by us this month, our limits, and when the count starts again."""
    return google_places.usage_report(db)
