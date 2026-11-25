"""Saved Google answers, so opening the same restaurant again makes no new calls.

Only used when GOOGLE_CACHE_ENABLED=true. Photos are saved as files in
GOOGLE_CACHE_DIR; `data` points to them.
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GoogleCache(Base):
    __tablename__ = "google_cache"

    place_id: Mapped[str] = mapped_column(Text, primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)  # a GoogleDetails as JSON
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
