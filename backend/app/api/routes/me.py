"""The logged-in user's own things: reviews, reservations and notifications."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.promotion import NotificationList
from app.schemas.reservation import ReservationOut
from app.schemas.review import ReviewWithRestaurant
from app.services import promotion_service, reservation_service, review_service

router = APIRouter()


@router.get("/reviews", response_model=list[ReviewWithRestaurant])
def my_reviews(db: SessionDep, user: CurrentUser) -> list[ReviewWithRestaurant]:
    return review_service.list_mine(db, user)


@router.get("/reservations", response_model=list[ReservationOut])
def my_reservations(db: SessionDep, user: CurrentUser) -> list[ReservationOut]:
    """Upcoming ones first, then past and cancelled ones."""
    return reservation_service.list_mine(db, user)


@router.post("/reservations/{reservation_id}/cancel", response_model=ReservationOut)
def cancel_reservation(reservation_id: int, db: SessionDep, user: CurrentUser) -> ReservationOut:
    return reservation_service.cancel(db, user, reservation_id)


@router.get("/notifications", response_model=NotificationList)
def my_notifications(db: SessionDep, user: CurrentUser) -> NotificationList:
    """Events and deals at places you saved or reviewed."""
    return promotion_service.notifications(db, user)


@router.post("/notifications/seen", status_code=status.HTTP_204_NO_CONTENT)
def mark_notifications_seen(db: SessionDep, user: CurrentUser) -> Response:
    promotion_service.mark_seen(db, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
