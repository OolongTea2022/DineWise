from fastapi import APIRouter, status

from app.api.deps import CurrentUser, SessionDep
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services import auth_service

router = APIRouter()


def _token_response(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=auth_service.create_token(user),
        user=UserOut(id=user.id, email=user.email, display_name=user.display_name),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: SessionDep) -> TokenResponse:
    """Create an account and log in right away."""
    user = auth_service.register(
        db, email=body.email, password=body.password, display_name=body.display_name
    )
    return _token_response(user)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: SessionDep) -> TokenResponse:
    """Log in with email and password. Send the token as "Authorization: Bearer <token>"."""
    user = auth_service.login(db, email=body.email, password=body.password)
    return _token_response(user)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    """Who is logged in."""
    return UserOut(id=user.id, email=user.email, display_name=user.display_name)
