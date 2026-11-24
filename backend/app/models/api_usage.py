"""How many times we called a paid outside API in each month.

We check this BEFORE every Google call, so we never go over our own limit
(and never pay). See services/google_places.py.
"""

from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ApiUsage(Base):
    __tablename__ = "api_usage"
    __table_args__ = (UniqueConstraint("month", "kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    month: Mapped[str] = mapped_column(String(7))  # like "2026-11" (UTC)
    kind: Mapped[str] = mapped_column(String(32))  # like "place_details" or "place_photo"
    count: Mapped[int] = mapped_column(Integer, default=0)
