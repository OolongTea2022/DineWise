"""Saved web research reports for one restaurant ("Deep dive"), and who opened them."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AiDeepDive(Base):
    __tablename__ = "ai_deep_dives"

    restaurant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True
    )
    report: Mapped[dict] = mapped_column(JSON)  # a DeepDiveReport as JSON
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AiDeepDiveView(Base):
    """A user opened (or started) the deep dive of a restaurant. Used for "My deep dives"."""

    __tablename__ = "ai_deep_dive_views"
    __table_args__ = (UniqueConstraint("user_id", "restaurant_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    restaurant_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("restaurants.id", ondelete="CASCADE")
    )
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
