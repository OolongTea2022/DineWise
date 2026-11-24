"""Tests for choosing the right Google place (no internet, no API key needed)."""

from app.services import google_place_ids
from app.services.google_place_ids import best_match, read_api_key

RESTAURANT = {
    "id": "nyc-1",
    "name": "Junior's",
    "address": "386 Flatbush Avenue Extension, Brooklyn, NY 11201",
    "latitude": 40.6901,
    "longitude": -73.9818,
}


def place(place_id: str, name: str, lat: float, lon: float) -> dict:
    return {
        "id": place_id,
        "displayName": {"text": name},
        "location": {"latitude": lat, "longitude": lon},
    }


def test_close_place_with_same_name_is_high():
    match = best_match(RESTAURANT, [place("g1", "Junior's Restaurant", 40.6902, -73.9817)])
    assert match["google_place_id"] == "g1"
    assert match["confidence"] == "high"
    assert "displayName" not in match  # Google's own data is not kept


def test_picks_the_best_of_several():
    places = [
        place("far", "Junior's Restaurant", 40.6930, -73.9818),  # about 320 m away
        place("other", "Shake Shack", 40.6901, -73.9818),
        place("right", "Junior's", 40.6901, -73.9819),
    ]
    assert best_match(RESTAURANT, places)["google_place_id"] == "right"


def test_no_match_when_name_or_place_is_wrong():
    assert best_match(RESTAURANT, [place("g1", "Shake Shack", 40.6901, -73.9818)]) is None
    assert best_match(RESTAURANT, [place("g2", "Junior's", 40.7000, -73.9818)]) is None
    assert best_match(RESTAURANT, []) is None


def test_read_api_key_from_environment(monkeypatch):
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test-key")
    assert read_api_key() == "test-key"


def test_read_api_key_from_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("DB_HOST=localhost\nGOOGLE_PLACES_API_KEY=from-file\n")
    monkeypatch.setattr(google_place_ids, "ENV_FILE", env_file)
    assert read_api_key() == "from-file"
