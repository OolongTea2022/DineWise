"""Turn an address or place name into a map point, with OpenStreetMap's Nominatim.

Free and without a key, but its rules ask for at most 1 request per second, a real
User-Agent, and no search-as-you-type. So the page only searches when the user
presses Enter, we wait between requests, and we keep answers in memory.
Results are limited to New York City.
https://operations.osmfoundation.org/policies/nominatim/
"""

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from app.schemas.geo import PlaceMatch
from app.services.errors import InvalidInputError

log = logging.getLogger(__name__)

SEARCH_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "DineWise class project (NYU Tandon)"
# A box around New York City: west, north, east, south.
NYC_BOX = "-74.26,40.92,-73.70,40.49"
TIMEOUT_SECONDS = 5
CACHE_SIZE = 300

_cache: dict[str, list[PlaceMatch]] = {}
_lock = threading.Lock()
_last_call = 0.0


class GeocodingError(Exception):
    pass


def _short_label(item: dict) -> str:
    address = item.get("address") or {}
    name = item.get("name") or ""
    road = address.get("road")
    street = " ".join(p for p in [address.get("house_number"), road] if p) if road else ""
    area = address.get("suburb") or address.get("neighbourhood") or address.get("city_district")
    parts = [p for p in [name, street, area] if p]
    unique = list(dict.fromkeys(parts))
    return ", ".join(unique[:3]) or item.get("display_name", "")[:80]


def search(query: str) -> list[PlaceMatch]:
    global _last_call
    text = " ".join(query.split())
    if len(text) < 3:
        raise InvalidInputError("Type at least 3 letters")
    key = text.casefold()
    if key in _cache:
        return _cache[key]
    params = urllib.parse.urlencode(
        {
            "q": text,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": 5,
            "viewbox": NYC_BOX,
            "bounded": 1,
            "countrycodes": "us",
        }
    )
    request = urllib.request.Request(f"{SEARCH_URL}?{params}", headers={"User-Agent": USER_AGENT})
    with _lock:  # one request at a time, at least 1 second apart
        wait = 1.0 - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                items = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
            log.warning("Address search failed: %s", error)
            raise GeocodingError("Address search is not available right now") from error
        finally:
            _last_call = time.monotonic()
    matches = [
        PlaceMatch(label=_short_label(i), latitude=float(i["lat"]), longitude=float(i["lon"]))
        for i in items
    ]
    if len(_cache) >= CACHE_SIZE:
        _cache.pop(next(iter(_cache)))
    _cache[key] = matches
    return matches
