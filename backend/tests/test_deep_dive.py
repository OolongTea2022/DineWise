"""Deep dive (AI web research). The web search agent is never really called."""

import pytest
from sqlalchemy import delete

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.ai_deep_dive import AiDeepDive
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
