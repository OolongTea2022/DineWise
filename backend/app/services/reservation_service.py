"""Table reservation requests.

Users pick a date and time in New York time. We store the time in UTC.
Requests stay in our database; restaurants do not receive them (the page says so).
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.crud import reservation as reservation_crud
from app.crud import restaurant as restaurant_crud
from app.models.reservation import Reservation
from app.models.user import User
from app.schemas.reservation import ReservationCreate, ReservationOut
from app.services.errors import ConflictError, InvalidInputError, NotFoundError
from app.services.restaurant_service import to_dict, to_summary

NEW_YORK = ZoneInfo("America/New_York")
MIN_NOTICE = timedelta(minutes=30)  # book at least 30 minutes ahead
MAX_DAYS_AHEAD = 60
MAX_UPCOMING = 10  # upcoming requests one user can have at the same time


def to_out(reservation: Reservation, now: datetime) -> ReservationOut:
    local = reservation.reserved_at.astimezone(NEW_YORK)
    return ReservationOut(
        id=reservation.id,
        restaurant=to_summary(to_dict(reservation.restaurant)),
        date=local.date(),
        time=local.time().replace(tzinfo=None),
        party_size=reservation.party_size,
        note=reservation.note,
        status=reservation.status,
        is_past=reservation.reserved_at <= now,
        created_at=reservation.created_at,
    )


def create(db: Session, user: User, restaurant_id: str, body: ReservationCreate) -> ReservationOut:
    if restaurant_crud.get(db, restaurant_id) is None:
        raise NotFoundError("Restaurant not found")
    if body.time.minute % 15 != 0 or body.time.second != 0:
        raise InvalidInputError("Please pick a time like 6:00, 6:15, 6:30 or 6:45")

    reserved_at = datetime.combine(body.date, body.time, tzinfo=NEW_YORK).astimezone(UTC)
    now = datetime.now(UTC)
    if reserved_at < now + MIN_NOTICE:
        raise InvalidInputError("Please pick a time at least 30 minutes from now")
    if reserved_at > now + timedelta(days=MAX_DAYS_AHEAD):
        raise InvalidInputError(f"You can book up to {MAX_DAYS_AHEAD} days ahead")
    if reservation_crud.find_active(db, user.id, restaurant_id, reserved_at):
        raise ConflictError("You already asked for a table here at this time")
    if reservation_crud.count_upcoming(db, user.id, now) >= MAX_UPCOMING:
        raise InvalidInputError(f"You can have at most {MAX_UPCOMING} upcoming reservations")

    reservation = Reservation(
        user_id=user.id,
        restaurant_id=restaurant_id,
        reserved_at=reserved_at,
        party_size=body.party_size,
        note=body.note.strip(),
        status="requested",
    )
    return to_out(reservation_crud.add(db, reservation), now)


def list_mine(db: Session, user: User) -> list[ReservationOut]:
    """Upcoming requests first (soonest first), then past and cancelled ones (newest first)."""
    now = datetime.now(UTC)
    rows = reservation_crud.list_for_user(db, user.id)
    upcoming = [r for r in rows if r.status == "requested" and r.reserved_at > now]
    others = [r for r in rows if r not in upcoming]
    upcoming.sort(key=lambda r: r.reserved_at)
    return [to_out(r, now) for r in upcoming + others]


def cancel(db: Session, user: User, reservation_id: int) -> ReservationOut:
    reservation = reservation_crud.get(db, reservation_id)
    # Someone else's reservation looks the same as a missing one.
    if reservation is None or reservation.user_id != user.id:
        raise NotFoundError("Reservation not found")
    now = datetime.now(UTC)
    if reservation.reserved_at <= now:
        raise InvalidInputError("This reservation is already in the past")
    reservation.status = "cancelled"
    db.commit()
    db.refresh(reservation)
    return to_out(reservation, now)
