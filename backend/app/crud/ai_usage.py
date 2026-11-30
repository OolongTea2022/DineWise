"""Database reads and writes for the per-user daily AI counters."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.ai_usage import AiUserUsage


def try_use(db: Session, user_id: int, day: date, limit: int, kind: str = "ask") -> bool:
    """Add 1 to the user's count for this day, only if it is below the limit (one SQL statement)."""
    if limit <= 0:
        return False
    statement = (
        insert(AiUserUsage)
        .values(user_id=user_id, kind=kind, day=day, count=1)
        .on_conflict_do_update(
            index_elements=["user_id", "kind", "day"],
            set_={"count": AiUserUsage.count + 1},
            where=AiUserUsage.count < limit,
        )
        .returning(AiUserUsage.count)
    )
    new_count = db.execute(statement).scalar_one_or_none()
    db.commit()
    return new_count is not None


def give_back(db: Session, user_id: int, day: date, kind: str) -> None:
    """Undo one use (when the work failed before it cost anything)."""
    row = db.scalar(
        select(AiUserUsage).where(
            AiUserUsage.user_id == user_id, AiUserUsage.kind == kind, AiUserUsage.day == day
        )
    )
    if row is not None and row.count > 0:
        row.count -= 1
        db.commit()


def get_count(db: Session, user_id: int, day: date, kind: str = "ask") -> int:
    stmt = select(AiUserUsage.count).where(
        AiUserUsage.user_id == user_id, AiUserUsage.kind == kind, AiUserUsage.day == day
    )
    return db.scalar(stmt) or 0
