"""Database reads and writes for saved Google answers."""

from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.google_cache import GoogleCache


def get(db: Session, place_id: str) -> GoogleCache | None:
    return db.get(GoogleCache, place_id)


def save(db: Session, place_id: str, data: dict[str, Any], fetched_at: datetime) -> None:
    row = db.get(GoogleCache, place_id)
    if row is None:
        db.add(GoogleCache(place_id=place_id, data=data, fetched_at=fetched_at))
    else:
        row.data = data
        row.fetched_at = fetched_at
    db.commit()


def count_fresh(db: Session, since: datetime) -> int:
    return db.scalar(select(func.count()).where(GoogleCache.fetched_at > since)) or 0


def delete_all(db: Session) -> int:
    result = db.execute(delete(GoogleCache))
    db.commit()
    return result.rowcount or 0
