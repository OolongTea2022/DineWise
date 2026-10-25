import pytest

from app.services.location import calculate_distance, find_nearby

def test_same_location():
    distance = calculate_distance(
        40.69, -73.99,
        40.69, -73.99
    )

    assert distance == pytest.approx(0.0)

def test_known_distance():
    distance = calculate_distance(
        0, 0,
        1, 0
    )

    assert distance == pytest.approx(111.195, abs=0.01)

def test_distance_symmetry():
    distance_ab = calculate_distance(
        40.69, -73.99,
        40.70, -74.00
    )

    distance_ba = calculate_distance(
        40.70, -74.00,
        40.69, -73.99
    )

    assert distance_ab == pytest.approx(distance_ba)

def test_new_york_to_london():
    distance = calculate_distance(
        40.7206, -74.0048,
        51.5216, -0.1534
    )

    assert abs(distance - 5567.4297) < 0.1

def test_negative_radius():
    with pytest.raises(ValueError):
        find_nearby([], 0, 0, radius_km=-5)

def test_find_nearby():
    restaurants = [
        {"id": 1, "latitude": 0, "longitude": 0},
        {"id": 2, "latitude": 0.01, "longitude": 0},
        {"id": 3, "latitude": 1, "longitude": 0},
    ]

    results = find_nearby(
        restaurants,
        user_lat=0,
        user_lon=0,
        radius_km=5
    )

    assert len(results) == 2
    assert [r["id"] for r in results] == [1, 2]

    assert results[0]["distance_km"] == pytest.approx(0)
    assert results[1]["distance_km"] == pytest.approx(1.112, abs=0.01)

def test_empty_restaurants():
    results = find_nearby([], 0, 0, radius_km=5)

    assert results == []

def test_missing_coordinates():
    restaurants = [
        {'id': 1, 'latitude': None, 'longitude': 0},
        {'id': 2, 'latitude': 0, 'longitude': None},
        {'id': 3, 'latitude': -0.01, 'longitude': 0.01}
    ]

    results = find_nearby(restaurants, 0, 0, radius_km=5)

    assert [r['id'] for r in results] == [3]