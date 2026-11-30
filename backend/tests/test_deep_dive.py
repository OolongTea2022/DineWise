"""Deep dive (AI web research). The web search agent is never really called."""

import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select, update

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.ai_deep_dive import AiDeepDive
from app.models.user import User
from app.schemas.ai import DeepDiveRequest
from app.services import deep_dive
from app.services.ai_client import AiError
from tests.test_ai_search import events, places  # noqa: F401
from tests.test_api_restaurants import register

URL = "/api/ai/deep-dive"


@pytest.fixture
def mode(monkeypatch, places):  # noqa: F811
    with SessionLocal() as db:
        db.execute(delete(AiDeepDive))
        db.commit()

    def set_mode(value: str, daily_limit: int = 10) -> None:
        monkeypatch.setenv("AI_MODE", value)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
        monkeypatch.setenv("AI_DEEP_DIVE_DAILY_LIMIT", str(daily_limit))
        get_settings.cache_clear()

    yield set_mode
    monkeypatch.undo()
    get_settings.cache_clear()


def all_events(response) -> list[tuple[str, dict]]:
    import json

    assert response.status_code == 200, response.text
    out = []
    for block in response.text.strip().split("\n\n"):
        name_line, data_line = block.split("\n")
        out.append((name_line.removeprefix("event: "), json.loads(data_line[6:])))
    return out


def test_needs_login_and_a_real_place(client, mode):
    mode("mock")
    assert client.post(URL, json={"restaurant_id": "t-ai-thai"}).status_code == 401
    headers = register(client)
    assert client.post(URL, json={"restaurant_id": "nope"}, headers=headers).status_code == 404


def test_mock_report(client, mode, monkeypatch):
    mode("mock")
    monkeypatch.setattr(deep_dive.time, "sleep", lambda s: None)
    data = events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=register(client)))
    report = data["result"]
    assert report["is_mock"] is True
    assert report["name"] == "Test Thai Garden"
    assert data["search"]["query"]


def test_live_report_keeps_only_real_sources(client, mode, monkeypatch):
    mode("live")
    calls = []

    def fake_research(db, *, system, prompt, report_tool, max_searches, on_search, on_results):
        calls.append(prompt)
        assert "Test Thai Garden" in prompt
        on_search("Test Thai Garden Brooklyn reviews")
        found = [
            {"url": "https://www.reddit.com/r/nyc/thai", "title": "Best Thai near Tandon"},
            {"url": "https://example.com/blog/", "title": "A food blog"},
        ]
        on_results(found)
        report = {
            "summary": "People like the curry.",
            "match": "high",
            "known_for": [{"text": "Green curry.", "urls": ["https://www.reddit.com/r/nyc/thai"]}],
            "praise": [
                {"text": "Fast and cheap.", "urls": ["https://example.com/blog"]},
                {"text": "Made up praise.", "urls": ["https://not-searched.com/x"]},
                {"text": "No source at all.", "urls": []},
            ],
            "complaints": [],
            "tips": [],
            "buzz": [],
        }
        return report, found

    monkeypatch.setattr(deep_dive, "research", fake_research)
    headers = register(client)
    stream = all_events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=headers))
    names = [name for name, _ in stream]
    assert names[:3] == ["stage", "search", "sources"] and names[-1] == "result"
    report = stream[-1][1]
    assert [p["text"] for p in report["praise"]] == ["Fast and cheap."]  # unbacked ones dropped
    assert report["known_for"][0]["sources"] == [1]
    assert [s["site"] for s in report["sources"]] == ["reddit.com", "example.com"]
    assert report["searches"] == ["Test Thai Garden Brooklyn reviews"]

    # The second time the saved report comes back at once, and is not counted.
    again = events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=headers))
    assert again["result"]["from_cache"] is True
    assert len(calls) == 1
    status = client.get(f"{URL}/status", headers=headers).json()
    assert status["used_today"] == 1


def test_daily_limit_and_failure_gives_the_use_back(client, mode, monkeypatch):
    mode("live", daily_limit=1)

    def broken(db, **kwargs):
        raise AiError("timeout")

    monkeypatch.setattr(deep_dive, "research", broken)
    headers = register(client)
    data = events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=headers))
    assert "error" in data
    assert client.get(f"{URL}/status", headers=headers).json()["used_today"] == 0
    monkeypatch.setattr(deep_dive, "research", lambda db, **k: ({"summary": "x"}, []))
    events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=headers))
    blocked = client.post(URL, json={"restaurant_id": "t-ai-thai2"}, headers=headers)
    assert blocked.status_code == 429


def test_glance_fields_and_highlights_need_real_sources(client, mode, monkeypatch):
    mode("live")
    good = "https://www.reddit.com/r/nyc/thai"

    def fake_research(db, **kwargs):
        report = {
            "summary": "People love the **green curry**.",
            "match": "high",
            "must_try": [{"name": "Green curry", "urls": [good]}, {"name": "Fake", "urls": []}],
            "best_for": [
                {"tag": "Quick lunch", "urls": [good]},
                {"tag": "Not in the list", "urls": [good]},
            ],
            "red_flags": [{"label": "Cash only", "urls": [good]}],
            "tone": {"level": "mostly_positive", "why": "Most posts like it.", "urls": [good]},
            "web_price": {"text": "Curries $14-17", "urls": ["https://made-up.com"]},
            "known_for": [
                {"text": "The **pad see ew** is a favorite.", "urls": [good]},
                {"text": "Broken **mark here.", "urls": [good]},
            ],
            "praise": [],
            "complaints": [],
            "tips": [],
            "buzz": [],
        }
        return report, [{"url": good, "title": "Thai near Tandon"}]

    monkeypatch.setattr(deep_dive, "research", fake_research)
    data = events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=register(client)))
    report = data["result"]
    assert [t["label"] for t in report["must_try"]] == ["Green curry"]
    assert [t["label"] for t in report["best_for"]] == ["Quick lunch"]
    assert report["red_flags"][0]["label"] == "Cash only"
    assert report["tone"]["level"] == "mostly_positive"
    assert report["web_price"] is None  # its source was not from the searches
    assert [p["text"] for p in report["known_for"]] == [
        "The **pad see ew** is a favorite.",
        "Broken mark here.",
    ]
    assert report["sources"][0]["kind"] == "reddit"


def test_clean_marks():
    assert deep_dive.clean_marks("a **b** c **d** e **f** g **h**") == "a **b** c **d** e **f** g h"
    assert deep_dive.clean_marks("odd ** marks") == "odd  marks"


def test_keeps_going_when_the_page_closes(client, mode, monkeypatch):
    """The report is saved even if nobody reads the stream, and a second request
    for the same place joins the running job without counting again."""
    mode("live")
    release = threading.Event()

    def slow_research(db, *, on_search, **kwargs):
        on_search("first search")
        release.wait(5)
        return {"summary": "Done.", "match": "high"}, []

    monkeypatch.setattr(deep_dive, "research", slow_research)
    headers = register(client)
    with SessionLocal() as db:
        user = db.scalar(select(User).order_by(User.id.desc()))
        deep_dive.start(db, user, DeepDiveRequest(restaurant_id="t-ai-thai"))  # never read
        assert deep_dive.running("t-ai-thai")
        saved = client.get(f"{URL}/saved", params={"ids": "t-ai-thai,t-ai-pizza"}, headers=headers)
        assert saved.json() == [
            {"restaurant_id": "t-ai-thai", "created_at": None, "stale": False, "running": True}
        ]
        threading.Timer(0.3, release.set).start()  # finish while the second page waits
        joined = all_events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=headers))
    assert ("search", {"query": "first search"}) in joined  # it got the earlier events too
    assert joined[-1][0] == "result"
    assert client.get(f"{URL}/status", headers=headers).json()["used_today"] == 1
    assert not deep_dive.running("t-ai-thai")
    saved = client.get(f"{URL}/saved", params={"ids": "t-ai-thai"}, headers=headers).json()
    assert saved[0]["created_at"] and saved[0]["running"] is False


def test_old_reports_and_my_deep_dives(client, mode, monkeypatch):
    mode("mock")
    monkeypatch.setattr(deep_dive.time, "sleep", lambda s: None)
    headers = register(client)
    assert client.get("/api/ai/deep-dives", headers=headers).json() == []
    events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=headers))
    mine = client.get("/api/ai/deep-dives", headers=headers).json()
    assert [m["name"] for m in mine] == ["Test Thai Garden"]
    assert mine[0]["is_mock"] is True and "**" not in mine[0]["summary"]

    with SessionLocal() as db:
        db.execute(update(AiDeepDive).values(created_at=datetime.now(UTC) - timedelta(days=30)))
        db.commit()
    again = events(client.post(URL, json={"restaurant_id": "t-ai-thai"}, headers=headers))
    assert again["result"]["from_cache"] is True and again["result"]["stale"] is True

    # Demo reports are hidden once real AI is on.
    mode("live")
    assert client.get("/api/ai/deep-dives", headers=headers).json() == []
    assert client.get(f"{URL}/saved", params={"ids": "t-ai-thai"}, headers=headers).json() == []


def test_web_price_needs_dollar_amounts(monkeypatch):
    good = "https://example.com/menu"
    restaurant = type("R", (), {"id": "x", "name": "X", "website": None})()
    results = [{"url": good, "title": "Menu"}]
    base = {"summary": "s", "match": "high"}
    no_amount = {**base, "web_price": {"text": "Price level $$ on listings", "urls": [good]}}
    amount = {**base, "web_price": {"text": "Bowls $15-19", "urls": [good]}}
    assert deep_dive.build_report(restaurant, no_amount, results, []).web_price is None
    assert deep_dive.build_report(restaurant, amount, results, []).web_price.text == "Bowls $15-19"
