"""Sign up, log in and login tokens.

Passwords are hashed with PBKDF2-SHA256 (from Python's standard library) and a
random salt. Login tokens are JWTs signed with JWT_SECRET from .env.
"""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.crud import user as user_crud
from app.models.user import User
from app.services.errors import AuthError, ConflictError, InvalidInputError

HASH_NAME = "sha256"
ITERATIONS = 200_000
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(HASH_NAME, password.encode(), salt.encode(), ITERATIONS)
    return f"pbkdf2_{HASH_NAME}${ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac(
        algorithm.removeprefix("pbkdf2_"), password.encode(), salt.encode(), int(iterations)
    )
    return hmac.compare_digest(digest.hex(), expected)


def create_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user.id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def user_from_token(db: Session, token: str) -> User:
    try:
        payload = jwt.decode(token, get_settings().JWT_SECRET, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as error:
        raise AuthError("Your login has expired. Please log in again.") from error
    user = user_crud.get(db, user_id)
    if user is None:
        raise AuthError("This account no longer exists")
    return user


def register(db: Session, *, email: str, password: str, display_name: str) -> User:
    email = email.strip().lower()
    display_name = display_name.strip()
    if not EMAIL_PATTERN.match(email):
        raise InvalidInputError("Please enter a valid email address")
    if not display_name:
        raise InvalidInputError("Please enter a name")
    if len(password) < 6:
        raise InvalidInputError("The password needs at least 6 characters")
    if user_crud.get_by_email(db, email) is not None:
        raise ConflictError("This email is already registered")
    return user_crud.create(
        db, email=email, display_name=display_name, password_hash=hash_password(password)
    )


def login(db: Session, *, email: str, password: str) -> User:
    user = user_crud.get_by_email(db, email.strip())
    if user is None or not verify_password(password, user.password_hash):
        raise AuthError("Wrong email or password")
    return user
