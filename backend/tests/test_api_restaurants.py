"""API tests for search, nearby, compare, details, reviews, login and collection."""

import uuid

import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.models.restaurant import Restaurant
from app.models.review import Review
from app.models.wishlist import WishlistItem

# Around NYU Tandon. Distances from MetroTech are about 0.2 km, 0.6 km and 1.6 km.
SAMPLE = [
    Restaurant(
        id="t-pizza",
        name="Test Pizza House",
        categories=["Pizza"],
        price="$",
        latitude=40.6950,
        longitude=-73.9845,
        address="1 Test St",
        photos=["https://example.com/pizza.jpg"],
        rating=4.5,
        review_count=10,
        source="test",
        opening_hours="Mo-Su 11:00-22:00",
        website="https://example.com",
        features=["vegetarian", "takeout"],
        osm_id="node/1",
    ),
    Restaurant(
        id="t-sushi",
        name="Test Sushi Bar",
        categories=["Japanese", "Sushi"],
        price="$$$",
        latitude=40.6990,
        longitude=-73.9880,
        address="2 Test St",
        photos=[],
        rating=4.0,
        review_count=50,
        source="test",
    ),
    Restaurant(
        id="t-cafe",
        name="Test Corner",
        categories=["Coffee & Tea"],
        price="$",
        latitude=40.6800,
        longitude=-73.9800,
        address="3 Test St",
        photos=[],
        rating=None,
        review_count=0,
        source="test",
    ),
]
IDS = [r.id for r in SAMPLE]


@pytest.fixture
def restaurants(tables):
    with SessionLocal() as db:
        db.execute(delete(Review).where(Review.restaurant_id.in_(IDS)))
        db.execute(delete(WishlistItem).where(WishlistItem.restaurant_id.in_(IDS)))
        for restaurant in SAMPLE:
            db.merge(restaurant)
        db.commit()
    yield


def names(response) -> list[str]:
    return [item["name"] for item in response.json()["items"]]


def register(client) -> dict:
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "secret123", "display_name": "Tester"},
    )
    assert response.status_code == 201
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_search_by_name(client, restaurants):
    response = client.get("/api/restaurants", params={"q": "pizza"})
    assert response.status_code == 200
    assert names(response) == ["Test Pizza House"]


def test_search_matches_cuisine_too(client, restaurants):
    response = client.get("/api/restaurants", params={"q": "coffee"})
    assert "Test Corner" in names(response)


def test_search_filters_and_sort(client, restaurants):
    response = client.get(
        "/api/restaurants", params={"q": "test", "max_price": 2, "sort_by": "rating"}
    )
    assert names(response) == ["Test Pizza House", "Test Corner"]

    response = client.get("/api/restaurants", params={"q": "test", "min_rating": 4.2})
    assert names(response) == ["Test Pizza House"]


def test_search_distance_sort(client, restaurants):
    response = client.get(
        "/api/restaurants",
        params={"q": "test", "sort_by": "distance", "lat": 40.6942, "lon": -73.9866},
    )
    assert names(response) == ["Test Pizza House", "Test Sushi Bar", "Test Corner"]
    assert response.json()["items"][0]["distance_km"] < 0.3


def test_search_bad_sort(client, restaurants):
    response = client.get("/api/restaurants", params={"sort_by": "nope"})
    assert response.status_code == 400


def test_nearby(client, restaurants):
    response = client.get(
        "/api/restaurants/nearby", params={"lat": 40.6942, "lon": -73.9866, "radius_km": 1}
    )
    assert response.status_code == 200
    ids = [r["id"] for r in response.json()]
    assert ids[:2] == ["t-pizza", "t-sushi"]
    assert "t-cafe" not in ids


def test_categories(client, restaurants):
    response = client.get("/api/restaurants/categories")
    assert response.status_code == 200
    assert "Sushi" in {c["name"] for c in response.json()}


def test_detail_and_404(client, restaurants):
    response = client.get("/api/restaurants/t-pizza")
    assert response.status_code == 200
    body = response.json()
    assert body["photo"] == "https://example.com/pizza.jpg"
    assert body["is_saved"] is False
    assert client.get("/api/restaurants/nope").status_code == 404


def test_detail_has_osm_fields(client, restaurants):
    pizza = client.get("/api/restaurants/t-pizza").json()
    assert pizza["opening_hours"] == "Mo-Su 11:00-22:00"
    assert pizza["website"] == "https://example.com"
    assert pizza["features"] == ["vegetarian", "takeout"]

    # A place with no OSM match still works, with empty values.
    sushi = client.get("/api/restaurants/t-sushi").json()
    assert sushi["opening_hours"] is None
    assert sushi["website"] is None
    assert sushi["features"] == []


def test_compare(client, restaurants):
    params = {"left": "t-pizza", "right": "t-sushi"}
    response = client.get("/api/restaurants/compare", params=params)
    assert response.status_code == 200
    body = response.json()
    assert body["metrics"]["rating"]["preferred_id"] == "t-pizza"
    assert body["metrics"]["price_level"]["preferred_id"] == "t-pizza"
    assert body["metrics"]["review_count"]["preferred_id"] == "t-sushi"
    assert body["overall_preferred_id"] == "t-pizza"
    assert len(body["details"]) == 2


def test_compare_same_place(client, restaurants):
    params = {"left": "t-pizza", "right": "t-pizza"}
    response = client.get("/api/restaurants/compare", params=params)
    assert response.status_code == 400


def test_register_login_me(client, restaurants):
    headers = register(client)
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    email = me.json()["email"]

    wrong = client.post("/api/auth/login", json={"email": email, "password": "wrong"})
    assert wrong.status_code == 401
    login = client.post("/api/auth/login", json={"email": email, "password": "secret123"})
    assert login.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_register_same_email_twice(client, restaurants):
    body = {"email": "twice@example.com", "password": "secret123", "display_name": "A"}
    client.post("/api/auth/register", json=body)
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_review_updates_rating(client, restaurants):
    headers = register(client)
    url = "/api/restaurants/t-cafe/reviews"
    assert client.post(url, json={"rating": 4, "text": "Nice!"}).status_code == 401

    response = client.post(url, json={"rating": 4, "text": "Nice coffee"}, headers=headers)
    assert response.status_code == 201
    assert response.json()["author"]["display_name"] == "Tester"

    # Writing again updates the same review
    client.post(url, json={"rating": 2, "text": "Changed my mind"}, headers=headers)
    detail = client.get("/api/restaurants/t-cafe").json()
    assert detail["rating"] == 2.0
    assert detail["review_count"] == 1
    reviews = client.get("/api/restaurants/t-cafe/reviews").json()
    assert [r["text"] for r in reviews] == ["Changed my mind"]
    assert client.get("/api/reviews/recent").status_code == 200


def test_collection(client, restaurants):
    headers = register(client)
    assert client.get("/api/me/collection").status_code == 401
    assert client.put("/api/me/collection/t-sushi", headers=headers).status_code == 204
    assert client.put("/api/me/collection/t-sushi", headers=headers).status_code == 204
    items = client.get("/api/me/collection", headers=headers).json()
    assert [i["restaurant"]["id"] for i in items] == ["t-sushi"]
    assert client.get("/api/restaurants/t-sushi", headers=headers).json()["is_saved"] is True

    assert client.delete("/api/me/collection/t-sushi", headers=headers).status_code == 204
    assert client.get("/api/me/collection", headers=headers).json() == []
    assert client.put("/api/me/collection/nope", headers=headers).status_code == 404
