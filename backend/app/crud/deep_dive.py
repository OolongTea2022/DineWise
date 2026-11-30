"""Database reads and writes for saved deep dive reports."""

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.ai_deep_dive import AiDeepDive


def get(db: Session, restaurant_id: str) -> AiDeepDive | None:
    return db.get(AiDeepDive, restaurant_id)


def save(db: Session, restaurant_id: str, report: dict[str, Any], created_at: datetime) -> None:
    row = db.get(AiDeepDive, restaurant_id)
    if row is None:
        db.add(AiDeepDive(restaurant_id=restaurant_id, report=report, created_at=created_at))
    else:
        row.report = report
        row.created_at = created_at
    db.commit()
