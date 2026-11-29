"""Tests for reservation requests. Times in requests are New York local time."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.db.session import SessionLocal
from app.models.restaurant import Restaurant
from tests.test_api_restaurants import register

NEW_YORK = ZoneInfo("America/New_York")
URL = "/api/restaurants/t-table/reservations"


@pytest.fixture
def place(tables):
    with SessionLocal() as db:
        db.merge(
            Restaurant(
                id="t-table",
                name="Table Place",
                categories=["Italian"],
                latitude=40.6942,
                longitude=-73.9866,
                photos=[],
                source="test",
            )
        )
        db.commit()
    yield


def slot(days: int, hour: int = 19, minute: int = 0) -> dict:
    day = (datetime.now(NEW_YORK) + timedelta(days=days)).date()
    return {"date": day.isoformat(), "time": f"{hour:02d}:{minute:02d}", "party_size": 2}


def test_request_list_and_cancel(client, place):
    headers = register(client)
    body = {**slot(3), "party_size": 4, "note": "Window seat please"}
    response = client.post(URL, json=body, headers=headers)
    assert response.status_code == 201, response.text
    made = response.json()
    assert made["status"] == "requested"
    assert made["date"] == body["date"]
    assert made["time"] == "19:00:00"
    assert made["party_size"] == 4
    assert made["note"] == "Window seat please"
    assert made["restaurant"]["name"] == "Table Place"
    assert made["is_past"] is False

    client.post(URL, json=slot(1), headers=headers)
    mine = client.get("/api/me/reservations", headers=headers).json()
    assert [r["date"] for r in mine] == [slot(1)["date"], slot(3)["date"]]  # soonest first

    cancel = client.post(f"/api/me/reservations/{made['id']}/cancel", headers=headers)
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"
    mine = client.get("/api/me/reservations", headers=headers).json()
    assert [r["status"] for r in mine] == ["requested", "cancelled"]


def test_same_request_twice_is_a_conflict(client, place):
    headers = register(client)
    assert client.post(URL, json=slot(2), headers=headers).status_code == 201
    assert client.post(URL, json=slot(2), headers=headers).status_code == 409


@pytest.mark.parametrize(
    ("body", "status"),
    [
        (slot(-1), 400),  # in the past
        (slot(90), 400),  # too far ahead
        (slot(2, minute=10), 400),  # not a 15-minute step
        ({**slot(2), "party_size": 0}, 422),
        ({**slot(2), "party_size": 21}, 422),
        ({**slot(2), "note": "x" * 301}, 422),
    ],
)
def test_bad_requests(client, place, body, status):
    assert client.post(URL, json=body, headers=register(client)).status_code == status


def test_others_cannot_cancel(client, place):
    made = client.post(URL, json=slot(2), headers=register(client)).json()
    other = register(client)
    assert (
        client.post(f"/api/me/reservations/{made['id']}/cancel", headers=other).status_code == 404
    )


def test_needs_login(client, place):
    assert client.post(URL, json=slot(2)).status_code == 401
    assert client.get("/api/me/reservations").status_code == 401
    assert (
        client.post(
            "/api/restaurants/nope/reservations", json=slot(2), headers=register(client)
        ).status_code
        == 404
    )
