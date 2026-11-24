"""Tests for "my reviews" and deleting your own review."""

import pytest

from app.db.session import SessionLocal
from app.models.restaurant import Restaurant
from tests.test_api_restaurants import register

URL = "/api/restaurants/t-mine/reviews"


@pytest.fixture
def place(tables):
    with SessionLocal() as db:
        db.merge(
            Restaurant(
                id="t-mine",
                name="Mine Place",
                categories=["Cafe"],
                latitude=40.6942,
                longitude=-73.9866,
                photos=[],
                source="test",
            )
        )
        db.commit()
    yield


def test_my_reviews_and_delete(client, place):
    me = register(client)
    other = register(client)
    client.post(URL, json={"rating": 5, "text": "Loved it", "price_per_person": 20}, headers=me)
    client.post(URL, json={"rating": 3, "text": "It was fine"}, headers=other)
    assert client.get("/api/restaurants/t-mine").json()["review_count"] == 2

    mine = client.get("/api/me/reviews", headers=me).json()
    assert len(mine) == 1
    assert mine[0]["restaurant_name"] == "Mine Place"
    assert mine[0]["text"] == "Loved it"

    assert client.delete(URL, headers=me).status_code == 204
    assert client.get("/api/me/reviews", headers=me).json() == []
    detail = client.get("/api/restaurants/t-mine").json()
    assert detail["review_count"] == 1
    assert detail["rating"] == 3
    assert detail["price_per_person"] is None

    # Nothing left to delete; the other user's review is not touched.
    assert client.delete(URL, headers=me).status_code == 404
    assert len(client.get(URL).json()) == 1


def test_delete_needs_login(client, place):
    assert client.delete(URL).status_code == 401
