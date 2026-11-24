"""Database reads and writes for the monthly API call counter."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.api_usage import ApiUsage


def try_use(db: Session, kind: str, month: str, limit: int) -> bool:
    """Add 1 to this month's counter, but only if it is still below the limit.

    Returns True if the call is allowed. It is one SQL statement, so two requests
    at the same time cannot both slip past the limit.
    """
    if limit <= 0:
        return False
    statement = (
        insert(ApiUsage)
        .values(month=month, kind=kind, count=1)
        .on_conflict_do_update(
            index_elements=["month", "kind"],
            set_={"count": ApiUsage.count + 1},
            where=ApiUsage.count < limit,
        )
        .returning(ApiUsage.count)
    )
    new_count = db.execute(statement).scalar_one_or_none()
    db.commit()
    return new_count is not None


def get_count(db: Session, kind: str, month: str) -> int:
    count = db.scalar(select(ApiUsage.count).where(ApiUsage.month == month, ApiUsage.kind == kind))
    return count or 0
