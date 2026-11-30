"""Database reads and writes for saved AI search conversations."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.ai_conversation import AiConversation


def list_for_user(db: Session, user_id: int, limit: int) -> Sequence[AiConversation]:
    stmt = (
        select(AiConversation)
        .where(AiConversation.user_id == user_id)
        .order_by(AiConversation.updated_at.desc(), AiConversation.id.desc())
        .limit(limit)
    )
    return db.scalars(stmt).all()


def get_for_user(db: Session, user_id: int, conversation_id: int) -> AiConversation | None:
    row = db.get(AiConversation, conversation_id)
    return row if row is not None and row.user_id == user_id else None


def create(db: Session, user_id: int, title: str, now: datetime) -> AiConversation:
    row = AiConversation(
        user_id=user_id, title=title, turns=[], later=[], created_at=now, updated_at=now
    )
    db.add(row)
    db.commit()
    return row


def update(db: Session, row: AiConversation, **fields: Any) -> None:
    """Set fields. JSON columns must get new lists, so SQLAlchemy sees the change."""
    for name, value in fields.items():
        setattr(row, name, value)
    db.commit()


def remove(db: Session, row: AiConversation) -> None:
    db.delete(row)
    db.commit()


def keep_newest(db: Session, user_id: int, keep: int) -> None:
    """Delete the user's oldest conversations beyond `keep`."""
    newest = [c.id for c in list_for_user(db, user_id, keep)]
    if newest:
        db.execute(
            delete(AiConversation).where(
                AiConversation.user_id == user_id, AiConversation.id.not_in(newest)
            )
        )
        db.commit()
