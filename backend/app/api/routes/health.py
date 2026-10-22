from fastapi import APIRouter

from app.api.deps import SessionDep
from app.core.config import get_settings
from app.schemas.health import HealthResponse
from app.services import health_service

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(db: SessionDep) -> HealthResponse:
    """Check that the API is up and can reach the database."""
    return HealthResponse(
        status="ok",
        env=get_settings().APP_ENV,
        database=health_service.check_database(db),
    )
