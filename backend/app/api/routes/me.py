"""The logged-in user's own things: reviews and notifications."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.promotion import NotificationList
from app.schemas.review import ReviewWithRestaurant
from app.services import promotion_service, review_service

router = APIRouter()


@router.get("/reviews", response_model=list[ReviewWithRestaurant])
def my_reviews(db: SessionDep, user: CurrentUser) -> list[ReviewWithRestaurant]:
    return review_service.list_mine(db, user)


@router.get("/notifications", response_model=NotificationList)
def my_notifications(db: SessionDep, user: CurrentUser) -> NotificationList:
    """Events and deals at places you saved or reviewed."""
    return promotion_service.notifications(db, user)


@router.post("/notifications/seen", status_code=status.HTTP_204_NO_CONTENT)
def mark_notifications_seen(db: SessionDep, user: CurrentUser) -> Response:
    promotion_service.mark_seen(db, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
