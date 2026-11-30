"""Database reads and writes for saved deep dive reports and who opened them."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.ai_deep_dive import AiDeepDive, AiDeepDiveView


def get(db: Session, restaurant_id: str) -> AiDeepDive | None:
    return db.get(AiDeepDive, restaurant_id)


def get_many(db: Session, restaurant_ids: list[str]) -> Sequence[AiDeepDive]:
    if not restaurant_ids:
        return []
    return db.scalars(select(AiDeepDive).where(AiDeepDive.restaurant_id.in_(restaurant_ids))).all()


def save(db: Session, restaurant_id: str, report: dict[str, Any], created_at: datetime) -> None:
    row = db.get(AiDeepDive, restaurant_id)
    if row is None:
        db.add(AiDeepDive(restaurant_id=restaurant_id, report=report, created_at=created_at))
    else:
        row.report = report
        row.created_at = created_at
    db.commit()


def mark_viewed(db: Session, user_id: int, restaurant_id: str, when: datetime) -> None:
    statement = (
        insert(AiDeepDiveView)
        .values(user_id=user_id, restaurant_id=restaurant_id, viewed_at=when)
        .on_conflict_do_update(
            index_elements=["user_id", "restaurant_id"], set_={"viewed_at": when}
        )
    )
    db.execute(statement)
    db.commit()


def views_for_user(db: Session, user_id: int, limit: int) -> Sequence[AiDeepDiveView]:
    stmt = (
        select(AiDeepDiveView)
        .where(AiDeepDiveView.user_id == user_id)
        .order_by(AiDeepDiveView.viewed_at.desc())
        .limit(limit)
    )
    return db.scalars(stmt).all()
