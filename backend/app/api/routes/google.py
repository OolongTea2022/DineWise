"""Google Places usage (how many free calls are left) and cached Google photos."""

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.api.deps import SessionDep
from app.schemas.google import GoogleUsage
from app.services import google_cache, google_places

router = APIRouter()


@router.get("/usage", response_model=GoogleUsage)
def google_usage(db: SessionDep) -> GoogleUsage:
    """Calls counted by us this month, our limits, and when the count starts again."""
    return google_places.usage_report(db)


@router.get("/photos/{name}", response_class=FileResponse)
def cached_photo(name: str) -> FileResponse:
    """A Google photo saved by the cache (only when GOOGLE_CACHE_ENABLED=true)."""
    return FileResponse(google_cache.photo_path(name), headers={"Cache-Control": "max-age=3600"})
