"""Shared FastAPI dependencies. Use the Annotated types (like SessionDep) in routes."""

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.user import User
from app.services import auth_service
from app.services.errors import AuthError


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as db:
        yield db


SessionDep = Annotated[Session, Depends(get_db)]

# Reads the "Authorization: Bearer <token>" header. auto_error=False: no header is OK here.
bearer_scheme = HTTPBearer(auto_error=False)
BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_optional_user(db: SessionDep, credentials: BearerDep) -> User | None:
    """The logged-in user, or None for guests (an old or broken token also counts as guest)."""
    if credentials is None:
        return None
    try:
        return auth_service.user_from_token(db, credentials.credentials)
    except AuthError:
        return None


def get_current_user(db: SessionDep, credentials: BearerDep) -> User:
    """The logged-in user. Answers 401 if there is no valid token."""
    if credentials is None:
        raise AuthError("Please log in first")
    return auth_service.user_from_token(db, credentials.credentials)


OptionalUser = Annotated[User | None, Depends(get_optional_user)]
CurrentUser = Annotated[User, Depends(get_current_user)]
