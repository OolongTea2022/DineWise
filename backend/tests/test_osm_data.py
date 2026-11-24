"""Tests for matching NYC restaurants to OpenStreetMap places (no internet needed)."""

from app.services.osm_data import (
    details_from_tags,
    match_all,
    name_score,
    normalize_name,
    osm_places,
    phone_digits,
)

RESTAURANTS = [
    {
        "id": "nyc-1",
        "name": "Pedro's",
        "address": "73 Jay Street, Brooklyn, NY 11201",
        "phone": "(718) 797-2851",
        "latitude": 40.7023,
        "longitude": -73.9866,
    },
    {
        "id": "nyc-2",
        "name": "Shake Shack",
        "address": "409 Fulton Street, Brooklyn, NY 11201",
        "phone": None,
        "latitude": 40.6925,
        "longitude": -73.9873,
    },
    {
        "id": "nyc-3",
        "name": "Golden Dragon",
        "address": "1 Smith Street, Brooklyn, NY 11201",
        "phone": None,
        "latitude": 40.6890,
        "longitude": -73.9900,
    },
]

OSM_RAW = {
    "elements": [
        {
            # Same phone, about 30 m away
            "type": "node",
            "id": 1,
            "lat": 40.70255,
            "lon": -73.98655,
            "tags": {
                "name": "Pedro's",
                "phone": "+1-718-797-2851",
                "opening_hours": "Mo-Su 12:00-22:00",
                "website": "pedrosbrooklyn.com",
                "diet:vegetarian": "yes",
                "outdoor_seating": "no",
            },
        },
        {
            # Longer name, same place, close by
            "type": "way",
            "id": 2,
            "center": {"lat": 40.6926, "lon": -73.9872},
            "tags": {"name": "Shake Shack Downtown Brooklyn", "takeaway": "yes"},
        },
        {
            # Different name next to nyc-3: must NOT match
            "type": "node",
            "id": 3,
            "lat": 40.6890,
            "lon": -73.9900,
            "tags": {"name": "Sunny Bagels", "opening_hours": "Mo-Fr 07:00-15:00"},
        },
    ]
}


def test_normalize_name():
    assert normalize_name("Joe's Pizza & Pasta, Inc.") == "joes pizza and pasta"
    assert normalize_name("The Café") == "cafe"


def test_name_score():
    assert name_score("Pedro's", "PEDRO'S") == 1.0
    assert name_score("Shake Shack", "Shake Shack Downtown Brooklyn") >= 0.9
    assert name_score("Golden Dragon", "Sunny Bagels") < 0.5


def test_phone_digits():
    assert phone_digits("+1-718-797-2851") == "7187972851"
    assert phone_digits("(718) 797-2851") == "7187972851"
    assert phone_digits("123") is None
    assert phone_digits(None) is None


def test_details_from_tags():
    details = details_from_tags(
        {"website": "example.com", "diet:vegan": "only", "internet_access": "wlan"}
    )
    assert details["website"] == "https://example.com"
    assert details["features"] == ["vegan", "wifi"]
    assert details["opening_hours"] is None


def test_match_all():
    places = osm_places(OSM_RAW)
    assert places[1]["latitude"] == 40.6926  # ways use their center point

    matches = match_all(RESTAURANTS, places)

    assert set(matches) == {"nyc-1", "nyc-2"}  # nyc-3 has no real match
    pedro = matches["nyc-1"]
    assert pedro["osm_id"] == "node/1"
    assert pedro["confidence"] == "high"
    assert "same phone" in pedro["reasons"]
    assert pedro["opening_hours"] == "Mo-Su 12:00-22:00"
    assert pedro["website"] == "https://pedrosbrooklyn.com"
    assert pedro["features"] == ["vegetarian"]  # outdoor_seating=no is not a feature
    assert matches["nyc-2"]["features"] == ["takeout"]


def test_one_osm_place_matches_only_once():
    twin = dict(RESTAURANTS[0], id="nyc-9")
    matches = match_all([RESTAURANTS[0], twin], osm_places(OSM_RAW))
    assert sum(1 for m in matches.values() if m["osm_id"] == "node/1") == 1
