"""Tests for events, deals and the notifications about them."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.models.promotion import Promotion
from app.models.restaurant import Restaurant
from tests.test_api_restaurants import register

NOW = datetime.now(UTC)


def add_promotion(restaurant_id: str, title: str, start_days: float, end_days: float) -> None:
    with SessionLocal() as db:
        db.add(
            Promotion(
                restaurant_id=restaurant_id,
                kind="deal",
                title=title,
                description="Test",
                starts_at=NOW + timedelta(days=start_days),
                ends_at=NOW + timedelta(days=end_days),
                is_demo=True,
            )
        )
        db.commit()


@pytest.fixture
def places(tables):
    with SessionLocal() as db:
        db.execute(delete(Promotion))
        for restaurant_id in ["t-promo-a", "t-promo-b"]:
            db.merge(
                Restaurant(
                    id=restaurant_id,
                    name=f"Promo Place {restaurant_id[-1].upper()}",
                    categories=["Cafe"],
                    latitude=40.6942,
                    longitude=-73.9866,
                    photos=[],
                    source="test",
                )
            )
        db.commit()
    add_promotion("t-promo-a", "On now", -1, 5)
    add_promotion("t-promo-a", "Next week", 7, 9)
    add_promotion("t-promo-a", "Too far away", 40, 45)  # not shown yet
    add_promotion("t-promo-a", "Already over", -5, -1)  # never shown
    add_promotion("t-promo-b", "Deal at B", -1, 5)
    yield


def test_restaurant_page_promotions(client, places):
    data = client.get("/api/restaurants/t-promo-a/promotions").json()
    assert [p["title"] for p in data] == ["On now", "Next week"]
    assert data[0]["kind"] == "deal"
    assert data[0]["is_demo"] is True
    assert client.get("/api/restaurants/nope/promotions").status_code == 404


def test_notifications_for_saved_places(client, places):
    headers = register(client)
    assert client.get("/api/me/notifications", headers=headers).json() == {
        "unread": 0,
        "items": [],
    }

    client.put("/api/me/collection/t-promo-a", headers=headers)
    data = client.get("/api/me/notifications", headers=headers).json()
    assert data["unread"] == 2
    assert {n["promotion"]["title"] for n in data["items"]} == {"On now", "Next week"}
    assert data["items"][0]["restaurant_name"] == "Promo Place A"
    assert data["items"][0]["reason"] == "saved"

    # After opening the bell, nothing is new.
    assert client.post("/api/me/notifications/seen", headers=headers).status_code == 204
    data = client.get("/api/me/notifications", headers=headers).json()
    assert data["unread"] == 0
    assert len(data["items"]) == 2
    assert all(n["is_new"] is False for n in data["items"])

    # A new promotion at a saved place is new again.
    add_promotion("t-promo-a", "Brand new", 0, 3)
    data = client.get("/api/me/notifications", headers=headers).json()
    assert data["unread"] == 1
    assert data["items"][0]["promotion"]["title"] == "Brand new"


def test_notifications_for_reviewed_places(client, places):
    headers = register(client)
    client.post(
        "/api/restaurants/t-promo-b/reviews",
        json={"rating": 5, "text": "Great place"},
        headers=headers,
    )
    data = client.get("/api/me/notifications", headers=headers).json()
    assert [n["promotion"]["title"] for n in data["items"]] == ["Deal at B"]
    assert data["items"][0]["reason"] == "reviewed"


def test_notifications_need_login(client, places):
    assert client.get("/api/me/notifications").status_code == 401
    assert client.post("/api/me/notifications/seen").status_code == 401
