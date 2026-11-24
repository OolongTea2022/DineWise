"""Find the Google Place ID of each restaurant (a one-time data script).

Later, the restaurant page asks Google for live details (rating, photos, reviews)
by Place ID. Google's terms let us keep Place IDs forever, but NOT Google's other
data, so this script saves only the ID and how sure we are about the match.

How it works: for each restaurant we run one Google "Text Search" with its name
and address, close to its map location. Google returns up to 3 places with their
name and location. We keep the one whose name and location best fit ours.

Cost: "Text Search Pro" (we need name + location to check the match) has 5,000 free
calls per month. 523 restaurants = 523 calls, once. The script stops at MAX_CALLS
and skips restaurants it already searched, so running it again costs (almost) nothing.

Like the other data scripts, it only uses the Python standard library:

    python -m app.services.google_place_ids

It reads GOOGLE_PLACES_API_KEY from the environment or from backend/.env.
"""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from app.services.nyc_open_data import SEED_FILE
from app.services.osm_data import distance_m, name_score

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
# These fields make it a "Text Search Pro" call (5,000 free calls per month).
FIELD_MASK = "places.id,places.displayName,places.location"
IDS_FILE = SEED_FILE.parent / "google_place_ids.json"
ENV_FILE = SEED_FILE.parents[1] / ".env"
MAX_CALLS = 600  # hard stop for one run, far below the free 5,000
BIAS_RADIUS_M = 200.0


def read_api_key() -> str:
    """The key from the environment, or else from backend/.env."""
    key = os.environ.get("GOOGLE_PLACES_API_KEY", "").strip()
    if not key and ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith("GOOGLE_PLACES_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"')
    if not key:
        raise SystemExit("GOOGLE_PLACES_API_KEY is not set (in the environment or backend/.env).")
    return key


def search(api_key: str, restaurant: dict[str, Any]) -> list[dict[str, Any]]:
    """One Text Search call. Returns Google's places (id, displayName, location)."""
    body = {
        "textQuery": f"{restaurant['name']}, {restaurant.get('address') or ''}",
        "pageSize": 3,
        "locationBias": {
            "circle": {
                "center": {
                    "latitude": restaurant["latitude"],
                    "longitude": restaurant["longitude"],
                },
                "radius": BIAS_RADIUS_M,
            }
        },
    }
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": FIELD_MASK,
    }
    for attempt in range(3):
        request = urllib.request.Request(
            SEARCH_URL, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8")).get("places", [])
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 503) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            detail = error.read().decode("utf-8", "ignore")[:300]
            raise SystemExit(f"Google returned HTTP {error.code}: {detail}") from error
    return []


def best_match(restaurant: dict[str, Any], places: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the Google place that is our restaurant, or None if no place fits well."""
    best = None
    for place in places:
        name = (place.get("displayName") or {}).get("text", "")
        location = place.get("location") or {}
        if not name or "latitude" not in location:
            continue
        meters = distance_m(
            restaurant["latitude"],
            restaurant["longitude"],
            location["latitude"],
            location["longitude"],
        )
        similar = name_score(restaurant["name"], name)
        if similar >= 0.85 and meters <= 100:
            confidence = "high"
        elif (similar >= 0.85 and meters <= 250) or (similar >= 0.6 and meters <= 60):
            confidence = "medium"
        else:
            continue
        score = similar - meters / 1000
        if best is None or score > best["score"]:
            best = {
                "score": score,
                "google_place_id": place["id"],
                "confidence": confidence,
                # Only our own numbers: Google's name and address are not stored.
                "reasons": [f"name {similar:.2f}", f"{meters:.0f} m"],
            }
    if best is None:
        return None
    best.pop("score")
    return best


def load_ids_file() -> dict[str, Any]:
    if not IDS_FILE.exists():
        return {"matches": {}, "not_found": []}
    return json.loads(IDS_FILE.read_text(encoding="utf-8"))


def load_place_ids() -> dict[str, str]:
    """Restaurant id -> Google Place ID. Empty if the file does not exist yet."""
    return {key: value["google_place_id"] for key, value in load_ids_file()["matches"].items()}


def write_ids_file(matches: dict[str, Any], not_found: list[str], calls: int) -> None:
    """Save with one restaurant per line, so git diffs stay small."""
    head = {
        "source": "Google Places API (New), Text Search",
        "note": "Only Place IDs are stored, as Google's terms allow.",
        # timezone.utc (not datetime.UTC) so this script also runs on Python 3.10
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),  # noqa: UP017
        "calls_last_run": calls,
    }
    lines = ",\n".join(
        f"  {json.dumps(key)}: {json.dumps(value)}" for key, value in sorted(matches.items())
    )
    text = json.dumps(head, indent=1)[:-2]
    text += ',\n "matches": {\n' + lines + "\n },\n"
    text += ' "not_found": ' + json.dumps(sorted(not_found)) + "\n}\n"
    IDS_FILE.write_text(text, encoding="utf-8")


def main() -> None:
    api_key = read_api_key()
    restaurants = json.loads(SEED_FILE.read_text(encoding="utf-8"))["restaurants"]
    saved = load_ids_file()
    matches: dict[str, Any] = saved["matches"]
    not_found: list[str] = list(saved["not_found"])
    done = set(matches) | set(not_found)
    todo = [r for r in restaurants if r["id"] not in done]
    print(f"{len(done)} already searched, {len(todo)} to search (limit {MAX_CALLS} calls).")

    calls = 0
    for restaurant in todo:
        if calls >= MAX_CALLS:
            print(f"Stopped at the limit of {MAX_CALLS} calls. Run again to continue.")
            break
        places = search(api_key, restaurant)
        calls += 1
        match = best_match(restaurant, places)
        if match:
            matches[restaurant["id"]] = match
        else:
            not_found.append(restaurant["id"])
        if calls % 50 == 0:
            write_ids_file(matches, not_found, calls)  # save progress
            print(f"  {calls} calls, {len(matches)} matched so far")
        time.sleep(0.1)  # be gentle with the API

    write_ids_file(matches, not_found, calls)
    high = sum(1 for m in matches.values() if m["confidence"] == "high")
    print(f"Calls this run: {calls}")
    print(f"Matched: {len(matches)} of {len(restaurants)} ({high} high confidence)")
    print(f"Saved to {IDS_FILE}")


if __name__ == "__main__":
    main()
