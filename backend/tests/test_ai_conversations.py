"""Saved AI conversations, start points and walking info on the cards."""

from datetime import datetime

from sqlalchemy import update

from app.db.session import SessionLocal
from app.models.restaurant import Restaurant
from app.services import ai_conversations, ai_search
from tests.test_ai_search import URL, ai_mode, events, places  # noqa: F401
from tests.test_api_restaurants import register


def test_answers_are_saved_and_continued(client, places, ai_mode):  # noqa: F811
    ai_mode("mock")
    headers = register(client)
    first = events(client.post(URL, json={"message": "cheap thai"}, headers=headers))["result"]
    conversation_id = first["conversation_id"]
    assert conversation_id
    body = {"message": "pizza", "conversation_id": conversation_id, "later_ids": ["t-ai-thai"]}
    second = events(client.post(URL, json=body, headers=headers))["result"]
    assert second["conversation_id"] == conversation_id

    listed = client.get("/api/ai/conversations", headers=headers).json()
    assert [c["id"] for c in listed] == [conversation_id]
    assert listed[0]["title"] == "cheap thai"
    assert listed[0]["turn_count"] == 2
    assert listed[0]["places"] == ["Test Pizza Spot"]

    saved = client.get(f"/api/ai/conversations/{conversation_id}", headers=headers).json()
    assert [t["message"] for t in saved["turns"]] == ["cheap thai", "pizza"]
    assert saved["turns"][0]["chips"]
    assert [p["id"] for p in saved["later"]] == ["t-ai-thai"]
    assert saved["origin"]["label"] == "NYU Tandon"


def test_update_and_delete(client, places, ai_mode):  # noqa: F811
    ai_mode("mock")
    headers = register(client)
    result = events(client.post(URL, json={"message": "thai"}, headers=headers))["result"]
    path = f"/api/ai/conversations/{result['conversation_id']}"
    body = {
        "later_ids": ["t-ai-pizza", "not-a-place", "t-ai-pizza"],
        "origin": {"latitude": 40.69, "longitude": -73.98, "label": "Home"},
    }
    changed = client.patch(path, json=body, headers=headers).json()
    assert [p["id"] for p in changed["later"]] == ["t-ai-pizza"]
    assert changed["origin"]["label"] == "Home"

    other = register(client)
    assert client.get(path, headers=other).status_code == 404  # not yours
    assert client.delete(path, headers=other).status_code == 404
    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404
    assert client.get("/api/ai/conversations").status_code == 401


def test_keeps_only_the_newest(client, places, ai_mode, monkeypatch):  # noqa: F811
    ai_mode("mock")
    monkeypatch.setattr(ai_conversations, "KEEP_CONVERSATIONS", 2)
    headers = register(client)
    for word in ["thai", "pizza", "cheap thai"]:
        events(client.post(URL, json={"message": word}, headers=headers))
    titles = [c["title"] for c in client.get("/api/ai/conversations", headers=headers).json()]
    assert titles == ["cheap thai", "pizza"]


def test_custom_start_point_and_time_plan(client, places, ai_mode, monkeypatch):  # noqa: F811
    ai_mode("mock")
    with SessionLocal() as db:
        db.execute(
            update(Restaurant)
            .where(Restaurant.id == "t-ai-pizza")
            .values(opening_hours="Mo-Su 11:00-22:00")
        )
        db.commit()
    monday_8pm = datetime(2026, 11, 30, 20, 0, tzinfo=ai_search.NEW_YORK)
    monkeypatch.setattr(ai_search, "today_in_new_york", lambda: monday_8pm)
    body = {"message": "pizza", "lat": 40.6990, "lon": -73.9866, "origin_label": "My location"}
    result = events(client.post(URL, json=body, headers=register(client)))["result"]
    assert result["origin"] == {"latitude": 40.699, "longitude": -73.9866, "label": "My location"}
    pick = result["picks"][0]
    assert pick["route_exact"] is False and pick["route"] is None  # router is off in tests
    assert pick["walk_minutes"] >= 6  # about 530 m away, plus the detour factor
    assert pick["arrive_at"].endswith("PM")
    assert pick["hours_note"] == "Open until 10:00 PM"


def test_hours_note():
    monday_9_30pm = datetime(2026, 11, 30, 21, 30)
    assert ai_search.hours_note("Mo-Su 11:00-22:00", monday_9_30pm) == (
        "Closes at 10:00 PM, 30 min after you arrive"
    )
    assert ai_search.hours_note("Mo-Su 11:00-22:00", datetime(2026, 11, 30, 23, 0)) == (
        "Closed when you arrive · opens tomorrow 11:00 AM"
    )
    assert ai_search.hours_note("24/7", monday_9_30pm) == "Open 24 hours"
    assert ai_search.hours_note(None, monday_9_30pm) is None


def test_later_list_from_all_searches(client, places, ai_mode):  # noqa: F811
    ai_mode("mock")
    headers = register(client)
    assert client.get("/api/ai/later", headers=headers).json() == []
    first = events(client.post(URL, json={"message": "thai"}, headers=headers))["result"]
    client.patch(
        f"/api/ai/conversations/{first['conversation_id']}",
        json={"later_ids": ["t-ai-thai", "t-ai-pizza"]},
        headers=headers,
    )
    second = events(client.post(URL, json={"message": "pizza"}, headers=headers))["result"]
    client.patch(
        f"/api/ai/conversations/{second['conversation_id']}",
        json={"later_ids": ["t-ai-pizza"]},
        headers=headers,
    )

    later = client.get("/api/ai/later", headers=headers).json()
    # Each place once, from the newest search that has it.
    assert [p["restaurant"]["id"] for p in later] == ["t-ai-pizza", "t-ai-thai"]
    assert later[0]["conversation_id"] == second["conversation_id"]
    assert later[1]["conversation_id"] == first["conversation_id"]
    assert later[1]["conversation_title"] == "thai"
    assert client.get("/api/ai/later").status_code == 401
