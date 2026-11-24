"""Database reads and writes for users."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


def get(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def get_by_email(db: Session, email: str) -> User | None:
    stmt = select(User).where(func.lower(User.email) == email.lower())
    return db.scalars(stmt).first()


def create(db: Session, *, email: str, display_name: str, password_hash: str) -> User:
    user = User(email=email, display_name=display_name, password_hash=password_hash)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
