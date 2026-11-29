"""FastAPI app entry point. Run with:  uvicorn app.main:app --reload"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import get_settings
from app.services.errors import (
    AuthError,
    ConflictError,
    InvalidInputError,
    LimitReachedError,
    NotFoundError,
)

settings = get_settings()

app = FastAPI(title=settings.APP_NAME, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Turn service errors into HTTP answers: {"detail": "message"}
ERROR_STATUS = {
    NotFoundError: 404,
    ConflictError: 409,
    InvalidInputError: 400,
    AuthError: 401,
    LimitReachedError: 429,
}


def _error_handler(status_code: int):
    def handler(request: Request, exc: Exception) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
        return JSONResponse({"detail": str(exc)}, status_code=status_code, headers=headers)

    return handler


for error_class, status_code in ERROR_STATUS.items():
    app.add_exception_handler(error_class, _error_handler(status_code))

app.include_router(api_router, prefix=settings.API_PREFIX)
