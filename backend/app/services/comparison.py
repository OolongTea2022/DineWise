from collections.abc import Mapping
from math import asin, cos, isfinite, radians, sin, sqrt
from typing import Any


def _number(value: Any, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if isfinite(number) and low <= number <= high else None


def _coordinates(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, Mapping):
        return None
    lat = _number(value.get("latitude"), -90, 90)
    lon = _number(value.get("longitude"), -180, 180)
    return None if lat is None or lon is None else (lat, lon)


def _distance(origin: tuple[float, float], target: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*origin, *target))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 6371000 * 2 * asin(sqrt(min(1.0, max(0.0, a))))


def _normalize(data: Mapping[str, Any], origin: tuple[float, float] | None) -> dict[str, Any]:
    business_id = data.get("id")
    if not isinstance(business_id, str) or not business_id.strip():
        raise ValueError("Each restaurant requires a non-empty Yelp business ID")
    raw_price = data.get("price")
    price = None
    if isinstance(raw_price, str) and raw_price in ("$", "$$", "$$$", "$$$$"):
        price = raw_price
    count = data.get("review_count")
    count = count if type(count) is int and count >= 0 else None
    target = _coordinates(data.get("coordinates"))
    name = data.get("name")
    values = {
        "id": business_id.strip(),
        "name": name.strip() if isinstance(name, str) and name.strip() else business_id.strip(),
        "rating": _number(data.get("rating"), 0, 5),
        "price": price,
        "price_level": len(price) if price is not None else None,
        "review_count": count,
        "distance_m": (
            _distance(origin, target) if origin is not None and target is not None else None
        ),
    }
    values["missing_fields"] = [
        key for key in ("rating", "price_level", "review_count", "distance_m")
        if values[key] is None
    ]
    return values


def compare_restaurants(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    *,
    user_location: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(left, Mapping) or not isinstance(right, Mapping):
        raise ValueError("Two restaurant mappings are required")
    origin = _coordinates(user_location)
    if user_location is not None and origin is None:
        raise ValueError("user_location requires valid latitude and longitude")
    first, second = _normalize(left, origin), _normalize(right, origin)
    if first["id"] == second["id"]:
        raise ValueError("Select two different restaurants")
    metrics = {}
    rules = (
        ("rating", "higher", "stars"),
        ("price_level", "lower", "level"),
        ("review_count", "higher", "reviews"),
        ("distance_m", "lower", "meters"),
    )
    for field, direction, unit in rules:
        a, b = first[field], second[field]
        missing = [item["id"] for item in (first, second) if item[field] is None]
        status, preferred_id, difference = "unavailable", None, None
        if not missing:
            difference = a - b
            status = "equal" if a == b else "different"
            if status == "different":
                prefer_left = a > b if direction == "higher" else a < b
                preferred_id = first["id"] if prefer_left else second["id"]
        metrics[field] = {
            "left": a, "right": b, "unit": unit,
            "direction": direction, "status": status,
            "preferred_id": preferred_id, "difference": difference,
            "missing_ids": missing,
        }
    return {
        "restaurants": [first, second],
        "metrics": metrics,
        "distance_basis": "straight_line" if origin is not None else "unavailable",
        "origin": None if origin is None else {"latitude": origin[0], "longitude": origin[1]},
    }
