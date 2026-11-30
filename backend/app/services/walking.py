"""Real walking routes on streets, from the free OSRM foot router (OpenStreetMap data).

- From NYU Tandon (the usual start point) we use routes saved in data/walk_routes.json,
  so the demo works even without internet. Make or refresh that file with:

      python -m app.services.walking

  (one route request per restaurant, about one per second, no API key needed).
- From any other start point we ask the router live, only for the few places the AI
  picked. If the router does not answer in time, we use an estimate from the straight
  line distance (and say so on the page).

The router: https://routing.openstreetmap.de (run by FOSSGIS, free, fair use only).
"""

import json
import logging
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from app.services.location import calculate_distance
from app.services.nyc_open_data import SEED_FILE

log = logging.getLogger(__name__)

TANDON = (40.6942, -73.9866)
ROUTES_FILE = SEED_FILE.parent / "walk_routes.json"
ROUTER = "https://routing.openstreetmap.de/routed-foot/route/v1/driving"
USER_AGENT = "DineWise class project (NYU Tandon)"
TIMEOUT_SECONDS = 4
METERS_PER_MINUTE = 80
DETOUR = 1.25  # streets are about 25% longer than a straight line
SAME_PLACE_METERS = 80  # closer than this to Tandon counts as "from Tandon"
LIVE_CACHE_SIZE = 500


@dataclass
class Route:
    minutes: int
    meters: int
    path: list[list[float]] | None  # [[lat, lon], ...] along the streets, None for estimates
    exact: bool  # False = estimated from the straight line


def decode_polyline(text: str, precision: int = 5) -> list[list[float]]:
    """Google's "encoded polyline" format, which OSRM also uses."""
    points: list[list[float]] = []
    index = lat = lon = 0
    factor = 10**precision
    while index < len(text):
        for axis in (0, 1):
            shift = result = 0
            while True:
                byte = ord(text[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis == 0:
                lat += delta
            else:
                lon += delta
        points.append([lat / factor, lon / factor])
    return points


def estimate(origin: tuple[float, float], lat: float, lon: float) -> Route:
    meters = calculate_distance(origin[0], origin[1], lat, lon) * 1000 * DETOUR
    return Route(
        minutes=max(1, round(meters / METERS_PER_MINUTE)),
        meters=round(meters),
        path=None,
        exact=False,
    )


def is_tandon(origin: tuple[float, float]) -> bool:
    return calculate_distance(origin[0], origin[1], *TANDON) * 1000 < SAME_PLACE_METERS


@lru_cache
def saved_routes() -> dict[str, dict[str, Any]]:
    """{restaurant id: {"m": meters, "s": seconds, "p": encoded path}} from Tandon."""
    if not ROUTES_FILE.exists():
        return {}
    return json.loads(ROUTES_FILE.read_text(encoding="utf-8")).get("routes", {})


def _from_saved(item: dict[str, Any], with_path: bool) -> Route:
    return Route(
        minutes=max(1, round(item["s"] / 60)),
        meters=round(item["m"]),
        path=decode_polyline(item["p"]) if with_path else None,
        exact=True,
    )


def ask_router(origin: tuple[float, float], lat: float, lon: float) -> dict[str, Any] | None:
    """One route from the router: {"m", "s", "p"}, or None if it fails."""
    url = (
        f"{ROUTER}/{origin[1]:.6f},{origin[0]:.6f};{lon:.6f},{lat:.6f}"
        "?overview=full&geometries=polyline"
    )
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            data = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
        log.warning("Walking route failed: %s", error)
        return None
    if data.get("code") != "Ok" or not data.get("routes"):
        return None
    route = data["routes"][0]
    return {"m": route["distance"], "s": route["duration"], "p": route["geometry"]}


_live_cache: dict[tuple[float, float, str], dict[str, Any]] = {}


def _live(origin: tuple[float, float], restaurant_id: str, lat: float, lon: float):
    key = (round(origin[0], 4), round(origin[1], 4), restaurant_id)
    if key in _live_cache:
        return _live_cache[key]
    item = ask_router(origin, lat, lon)
    if item is not None:
        if len(_live_cache) >= LIVE_CACHE_SIZE:
            _live_cache.pop(next(iter(_live_cache)))
        _live_cache[key] = item
    return item


def quick_minutes(origin: tuple[float, float], restaurant_id: str, lat: float, lon: float) -> Route:
    """Walking time without the path, for ranking all places. Never calls the router."""
    if is_tandon(origin):
        item = saved_routes().get(restaurant_id)
        if item:
            return _from_saved(item, with_path=False)
    return estimate(origin, lat, lon)


def routes(origin: tuple[float, float], places: list[tuple[str, float, float]]) -> dict[str, Route]:
    """Full routes (with the path on the map) for a few places: [(id, lat, lon), ...]."""
    result: dict[str, Route] = {}
    missing: list[tuple[str, float, float]] = []
    for place_id, lat, lon in places:
        item = saved_routes().get(place_id) if is_tandon(origin) else None
        if item:
            result[place_id] = _from_saved(item, with_path=True)
        else:
            missing.append((place_id, lat, lon))
    if missing:
        with ThreadPoolExecutor(max_workers=min(5, len(missing))) as pool:
            answers = list(pool.map(lambda p: _live(origin, *p), missing))
        for (place_id, lat, lon), item in zip(missing, answers, strict=True):
            if item:
                result[place_id] = _from_saved(item, with_path=True)
            else:
                result[place_id] = estimate(origin, lat, lon)
    return result


def build() -> None:
    """Save a route from Tandon to every restaurant in the seed file."""
    restaurants = json.loads(SEED_FILE.read_text(encoding="utf-8"))["restaurants"]
    old = saved_routes()
    saved: dict[str, dict[str, Any]] = {}
    for number, restaurant in enumerate(restaurants, start=1):
        place_id = restaurant["id"]
        if place_id in old:
            saved[place_id] = old[place_id]
            continue
        item = ask_router(TANDON, restaurant["latitude"], restaurant["longitude"])
        if item:
            saved[place_id] = {"m": round(item["m"]), "s": round(item["s"]), "p": item["p"]}
        print(f"{number}/{len(restaurants)} {restaurant['name']}: {'ok' if item else 'failed'}")
        time.sleep(1)  # fair use: about one request per second
    ROUTES_FILE.write_text(
        json.dumps(
            {
                "source": "OSRM foot routing, routing.openstreetmap.de (OpenStreetMap data)",
                "from": {"latitude": TANDON[0], "longitude": TANDON[1], "name": "NYU Tandon"},
                "routes": saved,
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(f"Saved {len(saved)} routes to {ROUTES_FILE}")


if __name__ == "__main__":
    build()
