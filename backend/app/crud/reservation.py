"""Database reads and writes for reservation requests."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.reservation import Reservation


def get(db: Session, reservation_id: int) -> Reservation | None:
    return db.get(Reservation, reservation_id)


def list_for_user(db: Session, user_id: int) -> Sequence[Reservation]:
    stmt = (
        select(Reservation)
        .where(Reservation.user_id == user_id)
        .order_by(Reservation.reserved_at.desc(), Reservation.id.desc())
    )
    return db.scalars(stmt).all()


def find_active(
    db: Session, user_id: int, restaurant_id: str, reserved_at: datetime
) -> Reservation | None:
    """The same request again (same user, place and time) that is not cancelled."""
    stmt = select(Reservation).where(
        Reservation.user_id == user_id,
        Reservation.restaurant_id == restaurant_id,
        Reservation.reserved_at == reserved_at,
        Reservation.status == "requested",
    )
    return db.scalars(stmt).first()


def count_upcoming(db: Session, user_id: int, now: datetime) -> int:
    stmt = select(func.count(Reservation.id)).where(
        Reservation.user_id == user_id,
        Reservation.status == "requested",
        Reservation.reserved_at > now,
    )
    return db.scalar(stmt) or 0


def add(db: Session, reservation: Reservation) -> Reservation:
    db.add(reservation)
    db.commit()
    db.refresh(reservation)
    return reservation
