"""Extra restaurant details from OpenStreetMap: opening hours, website and features.

NYC Open Data gives us names, addresses and health grades, but no opening hours or
websites. OpenStreetMap (OSM) is a free map made by volunteers, and many places near
NYU Tandon have hours, a website and tags like "vegetarian" or "outdoor seating".

This script downloads OSM places near the center point, finds which OSM place is the
same restaurant as each NYC restaurant, and saves the result to
data/osm_enrichment.json. The seed script then loads it into the database.

OSM data is under the ODbL license: we must show "© OpenStreetMap contributors".

Like nyc_open_data.py, this file only uses the Python standard library:

    python -m app.services.osm_data                 # download from OSM, then match
    python -m app.services.osm_data saved_osm.json  # match a saved OSM download
"""

import json
import math
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from app.services.nyc_open_data import CENTER_LAT, CENTER_LON, RADIUS_M, SEED_FILE

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OSM_FILE = SEED_FILE.parent / "osm_enrichment.json"
# A bit wider than the NYC circle, so places at the edge can still match.
SEARCH_RADIUS_M = RADIUS_M + 150
USER_AGENT = "DineWise/0.1 (NYU Tandon LeetCode Bootcamp student project)"

# Our feature name -> (OSM tag, values that mean "yes")
FEATURES: dict[str, tuple[str, set[str]]] = {
    "vegetarian": ("diet:vegetarian", {"yes", "only"}),
    "vegan": ("diet:vegan", {"yes", "only"}),
    "outdoor_seating": ("outdoor_seating", {"yes"}),
    "takeout": ("takeaway", {"yes", "only"}),
    "delivery": ("delivery", {"yes"}),
    "wheelchair": ("wheelchair", {"yes"}),
    "wifi": ("internet_access", {"yes", "wlan", "wifi"}),
}

# Words that do not help to tell two names apart
NAME_STOP_WORDS = {"the", "restaurant", "inc", "llc", "corp", "co", "nyc", "ny", "bk", "brooklyn"}


def overpass_query() -> str:
    around = f"around:{SEARCH_RADIUS_M},{CENTER_LAT},{CENTER_LON}"
    return f"""[out:json][timeout:90];
(
  nwr({around})["name"]["amenity"~"^(restaurant|cafe|fast_food|bar|pub|ice_cream|food_court)$"];
  nwr({around})["name"]["shop"~"^(bakery|deli|pastry|coffee|tea|confectionery)$"];
);
out center tags;"""


def fetch_osm(tries: int = 5) -> dict[str, Any]:
    """Download OSM places. The public server is often busy, so we wait and try again."""
    body = urllib.parse.urlencode({"data": overpass_query()}).encode("utf-8")
    wait = 10
    for attempt in range(1, tries + 1):
        request = urllib.request.Request(
            OVERPASS_URL, data=body, headers={"User-Agent": USER_AGENT}
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code not in (429, 502, 503, 504) or attempt == tries:
                raise
            print(f"OSM server is busy (HTTP {error.code}), waiting {wait}s ...")
        time.sleep(wait)
        wait *= 2
    raise RuntimeError("Could not download OSM data")


def osm_places(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn the raw OSM answer into a simple list of places."""
    places = []
    for element in data.get("elements", []):
        tags = element.get("tags") or {}
        if "lat" in element:
            lat, lon = element["lat"], element["lon"]
        elif "center" in element:  # ways and relations have a center point
            lat, lon = element["center"]["lat"], element["center"]["lon"]
        else:
            continue
        places.append(
            {
                "osm_id": f"{element['type']}/{element['id']}",
                "name": tags.get("name", ""),
                "latitude": lat,
                "longitude": lon,
                "tags": tags,
            }
        )
    return places


# ---------- matching helpers ----------


def normalize_name(name: str) -> str:
    """Make a name simple: "Joe's Pizza & Pasta, Inc." -> "joes pizza and pasta"."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    text = text.lower().replace("&", " and ").replace("'", "").replace("’", "")
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    words = [word for word in text.split() if word not in NAME_STOP_WORDS]
    return " ".join(words)


def name_score(a: str, b: str) -> float:
    """How alike two names are, from 0 (different) to 1 (same)."""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    score = SequenceMatcher(None, na, nb).ratio()
    # "Shake Shack" vs "Shake Shack Downtown Brooklyn": all words of the short name
    # are in the long name, so they are very likely the same place.
    small, big = sorted([set(na.split()), set(nb.split())], key=len)
    if small <= big and any(len(word) >= 3 for word in small):
        score = max(score, 0.9)
    return score


def phone_digits(phone: str | None) -> str | None:
    """Last 10 digits, so "+1-718-797-2851" and "(718) 797-2851" are equal."""
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else None


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in meters (Haversine formula)."""
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 6371000 * 2 * math.asin(math.sqrt(a))


def same_address(restaurant: dict[str, Any], tags: dict[str, str]) -> bool:
    """True if the house number and the first word of the street are the same."""
    number = (tags.get("addr:housenumber") or "").strip().lower()
    street = (tags.get("addr:street") or "").strip().lower()
    address = (restaurant.get("address") or "").lower()
    if not number or not street:
        return False
    parts = address.split(",")[0].split()
    if len(parts) < 2:
        return False
    return parts[0] == number and parts[1] == street.split()[0]


def judge(restaurant: dict[str, Any], place: dict[str, Any]) -> dict[str, Any] | None:
    """Decide if an OSM place is this restaurant. Returns the match, or None."""
    tags = place["tags"]
    meters = distance_m(
        restaurant["latitude"], restaurant["longitude"], place["latitude"], place["longitude"]
    )
    if meters > 250:
        return None
    similar = name_score(restaurant["name"], place["name"])
    restaurant_phone = phone_digits(restaurant.get("phone"))
    place_phone = phone_digits(tags.get("phone") or tags.get("contact:phone"))
    phone_same = restaurant_phone is not None and restaurant_phone == place_phone
    address_same = same_address(restaurant, tags)

    reasons = [f"name {similar:.2f}", f"{meters:.0f} m"]
    if phone_same:
        reasons.append("same phone")
    if address_same:
        reasons.append("same address")

    # Rules from strongest to weakest. The name must always be at least a bit alike,
    # because chains can share one phone number.
    if phone_same and similar >= 0.5:
        confidence = "high"
    elif similar >= 0.85 and meters <= 150:
        confidence = "high" if meters <= 60 or address_same else "medium"
    elif similar >= 0.6 and address_same and meters <= 100:
        confidence = "medium"
    else:
        return None

    score = similar + (0.5 if phone_same else 0) + (0.3 if address_same else 0) - meters / 1000
    return {"score": score, "confidence": confidence, "reasons": reasons, "distance_m": meters}


def details_from_tags(tags: dict[str, str]) -> dict[str, Any]:
    """Pick the fields DineWise uses from the OSM tags."""
    hours = (tags.get("opening_hours") or "").strip() or None
    website = (tags.get("website") or tags.get("contact:website") or "").strip() or None
    if website and not website.startswith(("http://", "https://")):
        website = "https://" + website if "." in website else None
    features = [
        feature
        for feature, (tag, yes_values) in FEATURES.items()
        if (tags.get(tag) or "").strip().lower() in yes_values
    ]
    return {
        "opening_hours": hours[:255] if hours else None,
        "website": website if website and len(website) <= 300 else None,
        "features": features,
    }


def match_all(
    restaurants: list[dict[str, Any]], places: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Find the best OSM place for each restaurant. One OSM place can match only once."""
    candidates = []
    for restaurant in restaurants:
        for place in places:
            result = judge(restaurant, place)
            if result is not None:
                candidates.append((result["score"], restaurant, place, result))

    # Best pairs first (greedy). Each restaurant and each OSM place is used once.
    candidates.sort(key=lambda item: item[0], reverse=True)
    used_restaurants: set[str] = set()
    used_places: set[str] = set()
    matches: dict[str, dict[str, Any]] = {}
    for _score, restaurant, place, result in candidates:
        if restaurant["id"] in used_restaurants or place["osm_id"] in used_places:
            continue
        used_restaurants.add(restaurant["id"])
        used_places.add(place["osm_id"])
        matches[restaurant["id"]] = {
            "osm_id": place["osm_id"],
            "osm_name": place["name"],
            "confidence": result["confidence"],
            "reasons": result["reasons"],
            **details_from_tags(place["tags"]),
        }
    return matches


def write_osm_file(matches: dict[str, dict[str, Any]], osm_timestamp: str | None) -> None:
    """Save with one restaurant per line, so git diffs stay small."""
    head = {
        "source": "OpenStreetMap via Overpass API",
        "license": "ODbL - © OpenStreetMap contributors",
        "osm_timestamp": osm_timestamp,
        # timezone.utc (not datetime.UTC) so this script also runs on Python 3.10
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),  # noqa: UP017
    }
    lines = ",\n".join(
        f"  {json.dumps(key)}: " + json.dumps(value, ensure_ascii=False)
        for key, value in sorted(matches.items())
    )
    text = json.dumps(head, indent=1, ensure_ascii=False)[:-2]
    text += ',\n "matches": {\n' + lines + "\n }\n}\n"
    OSM_FILE.write_text(text, encoding="utf-8")


def load_osm_file(path: Path = OSM_FILE) -> dict[str, dict[str, Any]]:
    """Matches by restaurant id. Empty if the file does not exist yet."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("matches", {})


def main() -> None:
    restaurants = json.loads(SEED_FILE.read_text(encoding="utf-8"))["restaurants"]
    if len(sys.argv) > 1:
        print(f"Reading saved OSM data from {sys.argv[1]} ...")
        data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    else:
        print("Downloading from OpenStreetMap ...")
        data = fetch_osm()
    places = osm_places(data)
    matches = match_all(restaurants, places)
    write_osm_file(matches, (data.get("osm3s") or {}).get("timestamp_osm_base"))

    def count(key: str) -> int:
        return sum(1 for m in matches.values() if m[key])

    high = sum(1 for m in matches.values() if m["confidence"] == "high")
    print(f"OSM places: {len(places)}")
    print(f"Matched: {len(matches)} of {len(restaurants)} restaurants ({high} high confidence)")
    print(f"  with opening hours: {count('opening_hours')}")
    print(f"  with website: {count('website')}")
    print(f"  with features: {count('features')}")
    print(f"Saved to {OSM_FILE}")


if __name__ == "__main__":
    main()
