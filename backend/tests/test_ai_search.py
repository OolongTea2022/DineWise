"""Tests for "Ask DineWise". Claude is never really called: we replace call_tool."""

import json

import pytest
from sqlalchemy import delete

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.ai_usage import AiUserUsage
from app.models.api_usage import ApiUsage
from app.models.restaurant import Restaurant
from app.services import ai_search
from app.services.ai_client import AiError
from tests.test_api_restaurants import register

URL = "/api/ai/ask"
PLACES = [
    # id, name, cuisine, price, rating, lat, lon, features
    ("t-ai-thai", "Test Thai Garden", "Thai", "$", 4.6, 40.6945, -73.9870, ["vegetarian"]),
    ("t-ai-thai2", "Test Thai Corner", "Thai", "$$", 4.1, 40.6950, -73.9860, []),
    ("t-ai-thai3", "Test Thai Far", "Thai", "$$", 4.8, 40.7200, -73.9500, []),
    ("t-ai-pizza", "Test Pizza Spot", "Pizza", "$", 4.0, 40.6940, -73.9868, ["takeout"]),
]


@pytest.fixture
def places(tables):
    with SessionLocal() as db:
        db.execute(delete(AiUserUsage))
        db.execute(delete(ApiUsage))
        db.execute(delete(Restaurant).where(Restaurant.source == "test-ai"))
        for rid, name, cuisine, price, rating, lat, lon, features in PLACES:
            db.add(
                Restaurant(
                    id=rid,
                    name=name,
                    categories=[cuisine],
                    price=price,
                    rating=rating,
                    review_count=3,
                    latitude=lat,
                    longitude=lon,
                    photos=[],
                    features=features,
                    source="test-ai",
                )
            )
        db.commit()
    yield
    # Remove them again, so other tests' search results stay the same.
    with SessionLocal() as db:
        db.execute(delete(Restaurant).where(Restaurant.source == "test-ai"))
        db.commit()


@pytest.fixture
def ai_mode(monkeypatch):
    def set_mode(value: str, daily_limit: int = 30) -> None:
        monkeypatch.setenv("AI_MODE", value)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
        monkeypatch.setenv("AI_USER_DAILY_LIMIT", str(daily_limit))
        get_settings.cache_clear()

    yield set_mode
    monkeypatch.undo()
    get_settings.cache_clear()


def events(response) -> dict:
    """Turn the event stream into {event name: data} (the last one wins)."""
    assert response.status_code == 200, response.text
    out = {}
    for block in response.text.strip().split("\n\n"):
        name_line, data_line = block.split("\n")
        out[name_line.removeprefix("event: ")] = json.loads(data_line.removeprefix("data: "))
    return out


def ids(result: dict) -> list[str]:
    return [p["restaurant"]["id"] for p in result["picks"]]


def test_needs_login(client, places, ai_mode):
    ai_mode("mock")
    assert client.post(URL, json={"message": "thai"}).status_code == 401
    assert client.get("/api/ai/status").status_code == 401


def test_mock_mode_uses_word_rules(client, places, ai_mode):
    ai_mode("mock")
    data = events(
        client.post(URL, json={"message": "cheap thai near me"}, headers=register(client))
    )
    filters = data["filters"]["filters"]
    assert filters["cuisines"] == ["Thai"]
    assert filters["max_price"] == 2
    assert filters["max_walk_minutes"] == 10
    assert {c["label"] for c in data["filters"]["chips"]} >= {"Thai", "$$ or less (up to $30)"}
    result = data["result"]
    assert result["is_mock"] is True
    assert ids(result)[:2] == ["t-ai-thai", "t-ai-thai2"]  # the far one is out of reach
    assert "t-ai-thai3" not in ids(result)
    assert result["picks"][0]["is_top"] is True
    assert result["picks"][0]["walk_minutes"] >= 1


def test_live_mode_uses_claude_and_checks_its_answer(client, places, ai_mode, monkeypatch):
    ai_mode("live")
    calls = []

    def fake_call(db, *, system, messages, tool, max_tokens=1000):
        calls.append(tool["name"])
        if tool["name"] == "set_search":
            assert "Thai" in tool["input_schema"]["properties"]["cuisines"]["items"]["enum"]
            return {
                "cuisines": ["Thai", "Not A Cuisine"],
                "features": ["vegetarian"],
                "open_now": False,
                "max_walk_minutes": 15,
                "understood": "Thai food with vegetarian options nearby.",
                "language": "en",
                "later_add": ["t-ai-pizza", "made-up-id"],
            }
        return {
            "intro": "Two good Thai places are close by.",
            "picks": [
                {"id": "made-up-id", "reason": "Invented place"},
                {"id": "t-ai-thai", "reason": "Vegetarian options, 1 min walk."},
                {"id": "t-ai-thai", "reason": "Picked twice"},
                {"id": "t-ai-thai2", "reason": "Also close.", "quote_review_id": 999999},
            ],
            "tip": "Go early.",
        }

    monkeypatch.setattr(ai_search, "call_tool", fake_call)
    body = {"message": "thai with veggie options", "previous_ids": ["t-ai-pizza"]}
    data = events(client.post(URL, json=body, headers=register(client)))
    assert calls == ["set_search", "present_picks"]
    assert data["filters"]["filters"]["cuisines"] == ["Thai"]  # unknown cuisine removed
    result = data["result"]
    assert ids(result) == ["t-ai-thai", "t-ai-thai2"]  # no invented or repeated places
    assert result["picks"][1]["quote"] is None  # quote ids must be real reviews of that place
    assert result["is_mock"] is False and result["fallback"] is False
    assert [p["id"] for p in result["later"]] == ["t-ai-pizza"]
    assert [p["id"] for p in result["dropped"]] == ["t-ai-pizza"]
    assert result["tip"] == "Go early."


def test_falls_back_when_claude_fails(client, places, ai_mode, monkeypatch):
    ai_mode("live")

    def broken(db, **kwargs):
        raise AiError("timeout")

    monkeypatch.setattr(ai_search, "call_tool", broken)
    data = events(client.post(URL, json={"message": "pizza"}, headers=register(client)))
    assert data["result"]["fallback"] is True
    assert ids(data["result"]) == ["t-ai-pizza"]


def test_edited_chips_skip_the_understand_step(client, places, ai_mode, monkeypatch):
    ai_mode("mock")
    body = {"message": "", "edited_filters": {"cuisines": ["Pizza"], "features": ["takeout"]}}
    data = events(client.post(URL, json=body, headers=register(client)))
    assert ids(data["result"]) == ["t-ai-pizza"]


def test_daily_limit(client, places, ai_mode):
    ai_mode("mock", daily_limit=2)
    headers = register(client)
    for _ in range(2):
        assert client.post(URL, json={"message": "thai"}, headers=headers).status_code == 200
    blocked = client.post(URL, json={"message": "thai"}, headers=headers)
    assert blocked.status_code == 429
    status = client.get("/api/ai/status", headers=headers).json()
    assert status == {"mode": "mock", "used_today": 2, "daily_limit": 2}


def test_empty_message_and_off_mode(client, places, ai_mode):
    ai_mode("mock")
    headers = register(client)
    assert client.post(URL, json={"message": "  "}, headers=headers).status_code == 400
    ai_mode("off")
    assert client.post(URL, json={"message": "thai"}, headers=headers).status_code == 400


def test_relaxes_limits_and_says_so(client, places, ai_mode):
    ai_mode("mock")
    data = events(client.post(URL, json={"message": "thai 2 min"}, headers=register(client)))
    assert data["result"]["notice"].startswith("Only a few places matched")
