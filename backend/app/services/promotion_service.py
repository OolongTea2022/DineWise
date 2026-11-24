"""Events and deals at restaurants, and the notifications users get about them.

A user gets a notification for a promotion when they saved or reviewed that
restaurant, the promotion is not over, and it starts within the next 14 days.
It counts as "new" if it showed up after the user last opened their notifications.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.crud import promotion as promotion_crud
from app.crud import restaurant as restaurant_crud
from app.models.promotion import Promotion
from app.models.user import User
from app.schemas.promotion import (
    NotificationList,
    NotificationOut,
    PromotionCreate,
    PromotionOut,
)
from app.services.errors import InvalidInputError, NotFoundError

SHOW_DAYS_AHEAD = 30  # the restaurant page shows promotions starting within 30 days
NOTIFY_DAYS_AHEAD = 14  # notifications only for promotions starting within 14 days
MAX_NOTIFICATIONS = 30


def to_out(promotion: Promotion) -> PromotionOut:
    return PromotionOut.model_validate(promotion, from_attributes=True)


def for_restaurant(db: Session, restaurant_id: str) -> list[PromotionOut]:
    """Current and upcoming promotions for the restaurant page."""
    if restaurant_crud.get(db, restaurant_id) is None:
        raise NotFoundError("Restaurant not found")
    now = datetime.now(UTC)
    rows = promotion_crud.list_current(
        db, [restaurant_id], now, now + timedelta(days=SHOW_DAYS_AHEAD)
    )
    return [to_out(p) for p in rows]


def notifications(db: Session, user: User) -> NotificationList:
    saved = promotion_crud.saved_times(db, user.id)
    reviewed = promotion_crud.reviewed_times(db, user.id)
    # Why the user follows each place, and since when. "Saved" wins if both.
    follows = {rid: ("reviewed", at) for rid, at in reviewed.items()}
    follows.update({rid: ("saved", at) for rid, at in saved.items()})

    now = datetime.now(UTC)
    rows = promotion_crud.list_current(
        db, list(follows), now, now + timedelta(days=NOTIFY_DAYS_AHEAD)
    )
    names = {
        r.id: r.name for r in restaurant_crud.get_many(db, list({p.restaurant_id for p in rows}))
    }

    items = []
    for promotion in rows:
        reason, followed_at = follows[promotion.restaurant_id]
        # It shows up when the promotion is added, or when the user starts following
        # the place, whichever is later.
        notified_at = max(promotion.created_at, followed_at)
        is_new = user.notifications_seen_at is None or notified_at > user.notifications_seen_at
        items.append(
            NotificationOut(
                promotion=to_out(promotion),
                restaurant_name=names.get(promotion.restaurant_id, ""),
                reason=reason,
                notified_at=notified_at,
                is_new=is_new,
            )
        )
    items.sort(key=lambda n: n.notified_at, reverse=True)
    items = items[:MAX_NOTIFICATIONS]
    return NotificationList(unread=sum(n.is_new for n in items), items=items)


def mark_seen(db: Session, user: User) -> None:
    """The user opened their notifications: everything up to now is not new anymore."""
    user.notifications_seen_at = datetime.now(UTC)
    db.commit()


def create(
    db: Session, restaurant_id: str, body: PromotionCreate, *, is_demo: bool = False
) -> PromotionOut:
    if restaurant_crud.get(db, restaurant_id) is None:
        raise NotFoundError("Restaurant not found")
    if body.starts_at.tzinfo is None or body.ends_at.tzinfo is None:
        raise InvalidInputError("Start and end times need a time zone")
    if body.ends_at <= body.starts_at:
        raise InvalidInputError("The end must be after the start")
    promotion = Promotion(
        restaurant_id=restaurant_id,
        kind=body.kind,
        title=body.title.strip(),
        description=body.description.strip(),
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        is_demo=is_demo,
    )
    return to_out(promotion_crud.add(db, promotion))
