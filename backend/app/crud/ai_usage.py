"""Database reads and writes for the per-user daily AI counter."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.ai_usage import AiUserUsage


def try_use(db: Session, user_id: int, day: date, limit: int) -> bool:
    """Add 1 to the user's count for this day, only if it is below the limit (one SQL statement)."""
    if limit <= 0:
        return False
    statement = (
        insert(AiUserUsage)
        .values(user_id=user_id, day=day, count=1)
        .on_conflict_do_update(
            index_elements=["user_id", "day"],
            set_={"count": AiUserUsage.count + 1},
            where=AiUserUsage.count < limit,
        )
        .returning(AiUserUsage.count)
    )
    new_count = db.execute(statement).scalar_one_or_none()
    db.commit()
    return new_count is not None


def get_count(db: Session, user_id: int, day: date) -> int:
    stmt = select(AiUserUsage.count).where(AiUserUsage.user_id == user_id, AiUserUsage.day == day)
    return db.scalar(stmt) or 0
