from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.collection import CollectionItem
from app.services import collection_service

router = APIRouter()


@router.get("", response_model=list[CollectionItem])
def my_collection(db: SessionDep, user: CurrentUser) -> list[CollectionItem]:
    """Restaurants the logged-in user saved."""
    return collection_service.list_items(db, user)


@router.put("/{restaurant_id}", status_code=status.HTTP_204_NO_CONTENT)
def save_restaurant(restaurant_id: str, db: SessionDep, user: CurrentUser) -> Response:
    collection_service.add(db, user, restaurant_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{restaurant_id}", status_code=status.HTTP_204_NO_CONTENT)
def unsave_restaurant(restaurant_id: str, db: SessionDep, user: CurrentUser) -> Response:
    collection_service.remove(db, user, restaurant_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
