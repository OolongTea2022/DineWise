"""Saved web research reports for one restaurant ("Deep dive"), kept for a few days."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AiDeepDive(Base):
    __tablename__ = "ai_deep_dives"

    restaurant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True
    )
    report: Mapped[dict] = mapped_column(JSON)  # a DeepDiveReport as JSON
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
