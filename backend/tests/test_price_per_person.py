"""Tests for "price per person" in reviews and the price it gives the restaurant."""

from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest
from sqlalchemy import delete, text

from app.db.session import SessionLocal
from app.models.restaurant import Restaurant
from app.models.review import Review
from app.services.restaurant_service import price_from_amount
from app.services.review_service import refresh_rating
from tests.test_api_restaurants import register

URL = "/api/restaurants/t-price/reviews"


@pytest.fixture
def place(tables):
    """One restaurant whose guessed price is "$$$$" and that has no reviews yet."""
    with SessionLocal() as db:
        db.execute(delete(Review).where(Review.restaurant_id == "t-price"))
        db.merge(
            Restaurant(
                id="t-price",
                name="Test Price Place",
                categories=["Italian"],
                price="$$$$",
                latitude=40.6942,
                longitude=-73.9866,
                photos=[],
                source="test",
                rating=None,
                review_count=0,
                price_per_person=None,
                price_report_count=0,
            )
        )
        db.commit()
    yield


def review(client, price: int | None, rating: int = 4) -> dict:
    body = {"rating": rating, "text": "Tasty food", "price_per_person": price}
    response = client.post(URL, json=body, headers=register(client))
    assert response.status_code == 201, response.text
    return response.json()


def detail(client) -> dict:
    return client.get("/api/restaurants/t-price").json()


@pytest.mark.parametrize(
    ("dollars", "price"),
    [(1, "$"), (15, "$"), (16, "$$"), (30, "$$"), (31, "$$$"), (60, "$$$"), (61, "$$$$")],
)
def test_price_from_amount(dollars, price):
    assert price_from_amount(dollars) == price


def test_without_reports_the_guess_is_used(client, place):
    review(client, None)
    data = detail(client)
    assert data["price"] == "$$$$"
    assert data["price_per_person"] is None
    assert data["price_report_count"] == 0


def test_reports_replace_the_guess_with_the_median(client, place):
    first = review(client, 12)
    assert first["price_per_person"] == 12
    review(client, 14)
    review(client, 200)  # one very high number does not move the median much
    review(client, None)  # reviews without a price are not counted

    data = detail(client)
    assert data["price_per_person"] == 14
    assert data["price_report_count"] == 3
    assert data["price"] == "$"
    assert data["price_level"] == 1
    assert data["review_count"] == 4

    # The new price is also used by search filters and cards.
    found = client.get("/api/restaurants", params={"q": "Test Price Place", "max_price": 1})
    assert [r["id"] for r in found.json()["items"]] == ["t-price"]
    assert found.json()["items"][0]["price_per_person"] == 14


def test_update_can_remove_the_price(client, place):
    headers = register(client)
    client.post(URL, json={"rating": 5, "text": "Good", "price_per_person": 25}, headers=headers)
    assert detail(client)["price"] == "$$"
    client.post(URL, json={"rating": 5, "text": "Good"}, headers=headers)
    data = detail(client)
    assert data["price_per_person"] is None
    assert data["price"] == "$$$$"


def test_concurrent_reviews_keep_both_in_restaurant_stats(client, place):
    first_user = client.get("/api/auth/me", headers=register(client)).json()
    second_headers = register(client)

    with ThreadPoolExecutor(max_workers=1) as pool, SessionLocal() as db:
        # Save the first review and its stats without committing yet.
        db.add(
            Review(
                restaurant_id="t-price",
                user_id=first_user["id"],
                rating=1,
                text="First review",
                price_per_person=10,
            )
        )
        db.flush()
        restaurant = db.get(Restaurant, "t-price")
        assert restaurant is not None
        refresh_rating(db, restaurant)
        db.flush()

        # Start the second request while the first transaction is still open.
        holder = db.scalar(text("SELECT pg_backend_pid()"))
        second = pool.submit(
            client.post,
            URL,
            json={"rating": 5, "text": "Second review", "price_per_person": 30},
            headers=second_headers,
        )

        # Wait until PostgreSQL confirms that a request is blocked by the first.
        waiting = text(
            "SELECT EXISTS (SELECT 1 FROM pg_locks "
            "WHERE NOT granted AND :holder = ANY(pg_blocking_pids(pid)))"
        )
        deadline = monotonic() + 5
        while not db.scalar(waiting, {"holder": holder}):
            assert monotonic() < deadline, "The second review did not wait for the first"
            sleep(0.01)

        db.commit()
        response = second.result(timeout=5)
        assert response.status_code == 201, response.text

    assert len(client.get(URL).json()) == 2
    data = detail(client)
    assert data["rating"] == 3.0
    assert data["review_count"] == 2
    assert data["price_per_person"] == 20
    assert data["price_report_count"] == 2


@pytest.mark.parametrize("bad", [0, -5, 501, "a lot"])
def test_bad_price_is_rejected(client, place, bad):
    body = {"rating": 4, "text": "Tasty food", "price_per_person": bad}
    assert client.post(URL, json=body, headers=register(client)).status_code == 422
