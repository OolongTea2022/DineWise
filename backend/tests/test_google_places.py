"""Tests for live Google details. Google is never really called: we replace the HTTP call."""

from datetime import timedelta

import pytest
from sqlalchemy import delete

from app.core.config import get_settings
from app.crud import api_usage as api_usage_crud
from app.db.session import SessionLocal
from app.models.api_usage import ApiUsage
from app.models.google_cache import GoogleCache
from app.models.restaurant import Restaurant
from app.services import google_cache, google_places

GOOGLE_ANSWER = {
    "rating": 4.6,
    "userRatingCount": 1234,
    "priceLevel": "PRICE_LEVEL_MODERATE",
    "regularOpeningHours": {"weekdayDescriptions": ["Monday: 9:00 AM – 5:00 PM"]},
    "websiteUri": "https://example.com",
    "googleMapsUri": "https://maps.google.com/?cid=1",
    "reviews": [
        {
            "rating": 5,
            "text": {"text": "Very good"},
            "relativePublishTimeDescription": "a week ago",
            "googleMapsUri": "https://maps.google.com/review/1",
            "authorAttribution": {
                "displayName": "Ana",
                "uri": "https://maps.google.com/ana",
                "photoUri": "https://example.com/ana.png",
            },
        }
    ],
    "photos": [
        {
            "name": "places/g-test/photos/p1",
            "authorAttributions": [{"displayName": "Bo", "uri": "https://maps.google.com/bo"}],
        }
    ],
}


@pytest.fixture
def places(tables):
    with SessionLocal() as db:
        db.execute(delete(ApiUsage))
        db.execute(delete(GoogleCache))
        for restaurant_id, place_id in [("t-google", "g-test"), ("t-no-google", None)]:
            db.merge(
                Restaurant(
                    id=restaurant_id,
                    name="Test Place",
                    categories=["Cafe"],
                    latitude=40.6942,
                    longitude=-73.9866,
                    photos=[],
                    source="test",
                    google_place_id=place_id,
                )
            )
        db.commit()
    yield


@pytest.fixture
def mode(monkeypatch):
    """Call mode("live", ...) to change the Google settings for one test."""

    def set_mode(
        value: str, details_limit: int = 600, photos_limit: int = 600, cache: bool = False
    ) -> None:
        monkeypatch.setenv("GOOGLE_PLACES_MODE", value)
        monkeypatch.setenv("GOOGLE_CACHE_ENABLED", "true" if cache else "false")
        monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test-key")
        monkeypatch.setenv("GOOGLE_DETAILS_MONTHLY_LIMIT", str(details_limit))
        monkeypatch.setenv("GOOGLE_PHOTOS_MONTHLY_LIMIT", str(photos_limit))
        get_settings.cache_clear()

    yield set_mode
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.fixture
def fake_google(monkeypatch):
    """Replace the real HTTP call. Records every URL that would have been called."""
    calls = []

    def fake_get(url, api_key, field_mask=None):
        calls.append(url)
        if "/media" in url:
            return {"photoUri": "https://images.example.com/p1.jpg"}
        return GOOGLE_ANSWER

    monkeypatch.setattr(google_places, "http_get_json", fake_get)
    return calls


def usage(kind: str) -> int:
    with SessionLocal() as db:
        return api_usage_crud.get_count(db, kind, google_places.current_month())


def test_live_details(client, places, mode, fake_google):
    mode("live")
    data = client.get("/api/restaurants/t-google/google").json()

    assert data["status"] == "ok"
    assert data["is_mock"] is False
    assert data["rating"] == 4.6
    assert data["rating_count"] == 1234
    assert data["price"] == "$$"
    assert data["hours"] == ["Monday: 9:00 AM – 5:00 PM"]
    assert data["reviews"][0]["author"]["name"] == "Ana"
    assert data["reviews"][0]["maps_url"] == "https://maps.google.com/review/1"
    assert data["photo"]["url"] == "https://images.example.com/p1.jpg"
    assert data["photo"]["authors"][0]["name"] == "Bo"
    # One details call and one photo call, and both are counted.
    assert len(fake_google) == 2
    assert usage("place_details") == 1
    assert usage("place_photo") == 1


def test_limit_stops_calls(client, places, mode, fake_google):
    mode("live", details_limit=1)
    assert client.get("/api/restaurants/t-google/google").json()["status"] == "ok"
    assert client.get("/api/restaurants/t-google/google").json()["status"] == "limit"
    assert len(fake_google) == 2  # the second page view made no calls
    assert usage("place_details") == 1


def test_photo_limit_still_shows_details(client, places, mode, fake_google):
    mode("live", photos_limit=0)
    data = client.get("/api/restaurants/t-google/google").json()
    assert data["status"] == "ok"
    assert data["photo"] is None
    assert len(fake_google) == 1


def test_google_error(client, places, mode, monkeypatch):
    mode("live")

    def broken(url, api_key, field_mask=None):
        raise google_places.GoogleError("timeout")

    monkeypatch.setattr(google_places, "http_get_json", broken)
    assert client.get("/api/restaurants/t-google/google").json()["status"] == "error"


def test_mock_mode_makes_no_calls(client, places, mode, fake_google):
    mode("mock")
    data = client.get("/api/restaurants/t-google/google").json()
    assert data["status"] == "ok"
    assert data["is_mock"] is True
    assert fake_google == []
    assert usage("place_details") == 0


def test_off_and_no_match(client, places, mode, fake_google):
    mode("live")
    assert client.get("/api/restaurants/t-no-google/google").json()["status"] == "no_match"
    mode("off")
    assert client.get("/api/restaurants/t-google/google").json()["status"] == "off"
    assert fake_google == []


def test_unknown_restaurant(client, places):
    assert client.get("/api/restaurants/does-not-exist/google").status_code == 404


def test_try_use_counts_up_to_the_limit(tables):
    with SessionLocal() as db:
        db.execute(delete(ApiUsage))
        db.commit()
        results = [api_usage_crud.try_use(db, "x", "2026-01", limit=2) for _ in range(3)]
        assert results == [True, True, False]
        assert api_usage_crud.get_count(db, "x", "2026-01") == 2
        assert api_usage_crud.try_use(db, "x", "2026-02", limit=2) is True  # new month


MANY_PHOTOS = {
    **GOOGLE_ANSWER,
    "photos": [
        {
            "name": f"places/g-test/photos/p{i}",
            "googleMapsUri": f"https://maps.google.com/photo/{i}",
            "authorAttributions": [{"displayName": f"Author {i}"}],
        }
        for i in range(5)
    ],
}


@pytest.fixture
def fake_google_many(monkeypatch):
    calls = []

    def fake_get(url, api_key, field_mask=None):
        calls.append(url)
        if "/media" in url:
            return {"photoUri": f"https://images.example.com/{len(calls)}.jpg"}
        return MANY_PHOTOS

    monkeypatch.setattr(google_places, "http_get_json", fake_get)
    return calls


def test_up_to_three_photos(client, places, mode, fake_google_many):
    mode("live")
    data = client.get("/api/restaurants/t-google/google").json()
    assert len(data["photos"]) == 3  # 5 photos exist, we only show 3
    assert data["photos"][0]["maps_url"] == "https://maps.google.com/photo/0"
    assert data["photos"][2]["authors"][0]["name"] == "Author 2"
    assert data["photo"] == data["photos"][0]
    assert len(fake_google_many) == 4  # 1 details + 3 photos
    assert usage("place_photo") == 3


def test_photo_limit_stops_in_the_middle(client, places, mode, fake_google_many):
    mode("live", photos_limit=2)
    data = client.get("/api/restaurants/t-google/google").json()
    assert len(data["photos"]) == 2
    assert usage("place_photo") == 2


def test_usage_report(client, places, mode, fake_google_many):
    mode("live")
    client.get("/api/restaurants/t-google/google")
    data = client.get("/api/google/usage").json()
    assert data["mode"] == "live"
    assert data["month"] == google_places.current_month()
    assert data["place_details"] == {"used": 1, "limit": 600, "google_free": 1000}
    assert data["place_photo"]["used"] == 3
    assert data["resets_at"] > data["month"]
    assert data["cache_enabled"] is False


# ---------- Cache (GOOGLE_CACHE_ENABLED=true) ----------


@pytest.fixture
def cache_on(mode, monkeypatch, tmp_path):
    """Live mode with the cache on. Photos go to a temporary folder; no real downloads."""
    monkeypatch.setenv("GOOGLE_CACHE_DIR", str(tmp_path))
    mode("live", cache=True)
    monkeypatch.setattr(google_cache, "download_image", lambda url: (b"fake-image", "jpg"))
    return tmp_path


def test_cache_saves_and_reuses(client, places, cache_on, fake_google_many):
    first = client.get("/api/restaurants/t-google/google").json()
    assert len(fake_google_many) == 4  # 1 details + 3 photos
    assert first["cached_at"] is None
    assert first["photos"][0]["url"].startswith("/api/google/photos/")
    assert first["photos"][0]["authors"][0]["name"] == "Author 0"  # credits are kept

    second = client.get("/api/restaurants/t-google/google").json()
    assert len(fake_google_many) == 4  # no new calls
    assert second["cached_at"] is not None
    assert second["rating"] == first["rating"]
    assert second["photos"] == first["photos"]
    assert usage("place_details") == 1

    photo = client.get(second["photos"][0]["url"])
    assert photo.status_code == 200
    assert photo.content == b"fake-image"

    usage_data = client.get("/api/google/usage").json()
    assert usage_data["cache_enabled"] is True
    assert usage_data["cache_hours"] == 24
    assert usage_data["cached_places"] == 1


def test_old_cache_asks_google_again(client, places, cache_on, fake_google_many):
    client.get("/api/restaurants/t-google/google")
    with SessionLocal() as db:
        row = db.get(GoogleCache, "g-test")
        row.fetched_at = row.fetched_at - timedelta(hours=25)
        db.commit()
    client.get("/api/restaurants/t-google/google")
    assert len(fake_google_many) == 8


def test_missing_photo_file_asks_google_again(client, places, cache_on, fake_google_many):
    client.get("/api/restaurants/t-google/google")
    for file in cache_on.iterdir():
        file.unlink()
    client.get("/api/restaurants/t-google/google")
    assert len(fake_google_many) == 8


def test_cache_off_saves_nothing(client, places, mode, fake_google_many):
    mode("live", cache=False)
    client.get("/api/restaurants/t-google/google")
    client.get("/api/restaurants/t-google/google")
    assert len(fake_google_many) == 8
    with SessionLocal() as db:
        assert db.get(GoogleCache, "g-test") is None


def test_errors_are_not_cached(client, places, cache_on, monkeypatch):
    def broken(url, api_key, field_mask=None):
        raise google_places.GoogleError("timeout")

    monkeypatch.setattr(google_places, "http_get_json", broken)
    assert client.get("/api/restaurants/t-google/google").json()["status"] == "error"
    with SessionLocal() as db:
        assert db.get(GoogleCache, "g-test") is None


def test_clear_cache(client, places, cache_on, fake_google_many):
    client.get("/api/restaurants/t-google/google")
    with SessionLocal() as db:
        assert google_cache.clear(db) == 1
    assert not cache_on.exists()
    client.get("/api/restaurants/t-google/google")
    assert len(fake_google_many) == 8


@pytest.mark.parametrize("name", ["..%2F.env", "abc.jpg", "0123456789abcdef_0.exe"])
def test_photo_names_are_checked(client, cache_on, name):
    assert client.get(f"/api/google/photos/{name}").status_code == 404
