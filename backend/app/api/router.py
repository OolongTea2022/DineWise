"""Collects every route module into one router. Add new modules here."""

from fastapi import APIRouter

from app.api.routes import (
    ai,
    auth,
    collection,
    geo,
    google,
    health,
    me,
    restaurants,
    reviews,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(restaurants.router, prefix="/restaurants", tags=["restaurants"])
api_router.include_router(reviews.router, prefix="/reviews", tags=["reviews"])
api_router.include_router(collection.router, prefix="/me/collection", tags=["collection"])
api_router.include_router(me.router, prefix="/me", tags=["me"])
api_router.include_router(google.router, prefix="/google", tags=["google"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
api_router.include_router(geo.router, prefix="/geo", tags=["geo"])
