"""Saved "Ask DineWise" conversations, so a user can come back to them later."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AiConversation(Base):
    __tablename__ = "ai_conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))  # the first question
    turns: Mapped[list] = mapped_column(JSON, default=list)  # list of SavedTurn as JSON
    later: Mapped[list] = mapped_column(JSON, default=list)  # the "Maybe later" list (MapPin)
    origin: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # the start point
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
