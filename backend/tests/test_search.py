from app.services.search import search_restaurants
import pytest

def test_search_by_name():
    restaurants = [
        {"name": "Joe's Pizza"},
        {"name": "Sushi House"},
        {"name": "Pizza Corner"},
    ]

    result = search_restaurants(
        restaurants,
        query="PIZZA"
    )

    assert len(result) == 2
    assert result[0]["name"] == "Joe's Pizza"
    assert result[1]["name"] == "Pizza Corner"

def test_min_rating():
    restaurants = [
        {"name": "A", "rating": 4.8},
        {"name": "B", "rating": 4.2},
        {"name": "C", "rating": None},
    ]

    result = search_restaurants(
        restaurants,
        min_rating=4.5
    )

    assert len(result) == 1
    assert result[0]["name"] == "A"

def test_max_price():
    restaurants = [
        {"name": "Cheap Pizza", "price_level": 1},
        {"name": "Regular Pizza", "price_level": 2},
        {"name": "Fancy Pizza", "price_level": 4},
        {"name": "Unknown Pizza", "price_level": None},
    ]

    result = search_restaurants(
        restaurants,
        max_price=2
    )

    assert [r["name"] for r in result] == [
        "Cheap Pizza",
        "Regular Pizza",
    ]

def test_sort_by_rating_with_missing_value():
    restaurants = [
        {"name": "A", "rating": 4.5},
        {"name": "B", "rating": None},
        {"name": "C", "rating": 4.8},
    ]

    result = search_restaurants(
        restaurants,
        sort_by="rating"
    )

    assert [r["name"] for r in result] == [
        "C", "A", "B"
    ]

def test_sort_by_distance():
    restaurants = [
        {"name": "A", "distance_km": 2.5},
        {"name": "B", "distance_km": None},
        {"name": "C", "distance_km": 0.8},
        {"name": "D", "distance_km": 1.2},
    ]

    result = search_restaurants(
        restaurants,
        sort_by="distance"
    )

    assert [r["name"] for r in result] == [
        "C", "D", "A", "B"
    ]

def test_sort_price():
    restaurants = [
        {"name": "A", "price_level": 3},
        {"name": "B", "price_level": None},
        {"name": "C", "price_level": 1},
        {"name": "D", "price_level": 2},
    ]

    ascending = search_restaurants(
        restaurants, sort_by="price_asc"
    )
    descending = search_restaurants(
        restaurants, sort_by="price_desc"
    )

    assert [r["name"] for r in ascending] == [
        "C", "D", "A", "B"
    ]
    assert [r["name"] for r in descending] == [
        "A", "D", "C", "B"
    ]

def test_invalid_sort_option():
    restaurants = [
        {"name": "Pizza Hut", "rating": 4.5}
    ]

    with pytest.raises(ValueError):
        search_restaurants(
            restaurants,
            sort_by="ratings"
        )

def test_combined_filters():
    restaurants = [
        {"name": "Joe's Pizza", "rating": 4.5, "price_level": 2},
        {"name": "Sushi House", "rating": 4.8, "price_level": 3},
        {"name": "Pizza Corner", "rating": 4.0, "price_level": 1},
    ]

    result = search_restaurants(
        restaurants,
        query="pizza",
        min_rating=4.2,
        max_price=2,
    )

    assert len(result) == 1
    assert result[0]["name"] == "Joe's Pizza"

def test_filter_by_cuisine():
    restaurants = [
        {"name": "A", "categories": ["Pizza", "Italian"]},
        {"name": "B", "categories": ["Japanese", "Sushi"]},
        {"name": "C", "categories": ["Italian"]},
    ]

    result = search_restaurants(
        restaurants,
        cuisine="ITALIAN",
    )

    assert [r["name"] for r in result] == ["A", "C"]

def test_default_preserves_order():
    restaurants = [
        {"name": "A", "rating": 4.0},
        {"name": "B", "rating": 4.9},
        {"name": "C", "rating": 4.5},
    ]

    result = search_restaurants(restaurants)

    assert [r["name"] for r in result] == ["A", "B", "C"]

    search_restaurants(restaurants, sort_by="rating")

    assert [r["name"] for r in restaurants] == [
        "A", "B", "C"
    ]