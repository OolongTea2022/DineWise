"""Real restaurant data from NYC Open Data.

The Yelp API key is not ready yet, so DineWise uses the free
"DOHMH New York City Restaurant Inspection Results" dataset:
https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j

It has real names, addresses, phone numbers, cuisines, map coordinates and health
grades. It does NOT have prices, star ratings, reviews or photos, so:

- price is a demo value guessed from the cuisine,
- ratings come from the reviews table (seeded with demo reviews),
- photos are free stock photos from Unsplash that match the cuisine
  (they are examples, not photos of the real place).

This file only uses the Python standard library, so you can run it without the app:

    python -m app.services.nyc_open_data      # refresh data/restaurants_seed.json
"""

import json
import random
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DATASET_URL = "https://data.cityofnewyork.us/resource/43nn-pn8j.json"

# NYU Tandon, 6 MetroTech Center, Brooklyn
CENTER_LAT = 40.6942
CENTER_LON = -73.9866
RADIUS_M = 1300

SEED_FILE = Path(__file__).resolve().parents[2] / "data" / "restaurants_seed.json"

PHOTO_BASE = "https://images.unsplash.com/"
PHOTO_PARAMS = "?auto=format&fit=crop&w=900&q=70"

# NYC cuisine name -> (DineWise category, photo group, base price level 1-4)
CUISINES: dict[str, tuple[str, str, int]] = {
    "American": ("American", "american", 2),
    "Coffee/Tea": ("Coffee & Tea", "coffee", 1),
    "Pizza": ("Pizza", "pizza", 1),
    "Japanese": ("Japanese", "sushi", 3),
    "Chinese": ("Chinese", "chinese", 2),
    "Juice, Smoothies, Fruit Salads": ("Juice & Smoothies", "juice", 1),
    "Bakery Products/Desserts": ("Bakery", "bakery", 1),
    "Thai": ("Thai", "thai", 2),
    "Mexican": ("Mexican", "mexican", 2),
    "Italian": ("Italian", "italian", 3),
    "Hamburgers": ("Burgers", "burger", 2),
    "Asian/Asian Fusion": ("Asian Fusion", "ramen", 2),
    "Middle Eastern": ("Middle Eastern", "middle_eastern", 2),
    "Chicken": ("Chicken", "chicken", 1),
    "Frozen Desserts": ("Desserts", "dessert", 1),
    "New American": ("New American", "american", 3),
    "Korean": ("Korean", "korean", 2),
    "Salads": ("Salads", "salad", 2),
    "Bagels/Pretzels": ("Bagels", "bagel", 1),
    "Spanish": ("Spanish", "spanish", 3),
    "Tex-Mex": ("Tex-Mex", "mexican", 1),
    "Mediterranean": ("Mediterranean", "mediterranean", 2),
    "Indian": ("Indian", "indian", 2),
    "Sandwiches": ("Sandwiches", "sandwich", 1),
    "Latin American": ("Latin American", "latin", 2),
    "Southeast Asian": ("Southeast Asian", "thai", 2),
    "Seafood": ("Seafood", "seafood", 3),
    "Caribbean": ("Caribbean", "caribbean", 2),
    "French": ("French", "french", 3),
    "German": ("German", "bbq", 2),
    "Hawaiian": ("Hawaiian", "poke", 2),
    "Soul Food": ("Soul Food", "chicken", 2),
    "Donuts": ("Donuts", "donut", 1),
    "Sandwiches/Salads/Mixed Buffet": ("Sandwiches", "sandwich", 1),
    "Vegetarian": ("Vegetarian", "vegan", 2),
    "Eastern European": ("Eastern European", "restaurant", 2),
    "Barbecue": ("BBQ", "bbq", 2),
    "Lebanese": ("Middle Eastern", "middle_eastern", 2),
    "Californian": ("Californian", "salad", 2),
    "Pancakes/Waffles": ("Breakfast", "pancake", 2),
    "Soups/Salads/Sandwiches": ("Sandwiches", "sandwich", 1),
    "Tapas": ("Spanish", "spanish", 3),
    "New French": ("French", "french", 3),
    "Hotdogs/Pretzels": ("Hot Dogs", "sandwich", 1),
    "Hotdogs": ("Hot Dogs", "sandwich", 1),
    "Vegan": ("Vegan", "vegan", 2),
    "Jewish/Kosher": ("Kosher", "bagel", 2),
    "Chinese/Japanese": ("Japanese", "sushi", 2),
    "Ethiopian": ("Ethiopian", "restaurant", 2),
    "Steakhouse": ("Steakhouse", "steak", 4),
    "Soups": ("Soups", "ramen", 1),
    "Russian": ("Eastern European", "restaurant", 2),
    "Australian": ("Australian", "american", 2),
    "Pakistani": ("Indian", "indian", 1),
    "Egyptian": ("Middle Eastern", "middle_eastern", 1),
    "Brazilian": ("Latin American", "latin", 2),
    "Fusion": ("Asian Fusion", "restaurant", 3),
    "Turkish": ("Mediterranean", "mediterranean", 2),
    "Polish": ("Eastern European", "restaurant", 1),
    "Scandinavian": ("Scandinavian", "restaurant", 3),
}
DEFAULT_CUISINE = ("Restaurant", "restaurant", 2)

# Words in the name that tell us more than the NYC cuisine field.
# word in name -> (extra category, photo group)
NAME_HINTS: list[tuple[str, str, str]] = [
    ("SUSHI", "Sushi", "sushi"),
    ("RAMEN", "Ramen", "ramen"),
    ("BAGEL", "Bagels", "bagel"),
    ("TACO", "Tacos", "mexican"),
    ("BURRITO", "Tacos", "mexican"),
    ("BURGER", "Burgers", "burger"),
    ("BOBA", "Bubble Tea", "bubble_tea"),
    ("BUBBLE TEA", "Bubble Tea", "bubble_tea"),
    ("DONUT", "Donuts", "donut"),
    ("DOUGHNUT", "Donuts", "donut"),
    ("POKE", "Poke", "poke"),
    ("STEAK", "Steakhouse", "steak"),
    ("PANCAKE", "Breakfast", "pancake"),
    ("SALAD", "Salads", "salad"),
    ("PIZZ", "Pizza", "pizza"),
    ("CHICKEN", "Chicken", "chicken"),
    ("COFFEE", "Coffee & Tea", "coffee"),
    ("ESPRESSO", "Coffee & Tea", "coffee"),
    ("BAKERY", "Bakery", "bakery"),
    ("GELATO", "Desserts", "dessert"),
    ("ICE CREAM", "Desserts", "dessert"),
    ("JUICE", "Juice & Smoothies", "juice"),
    ("BBQ", "BBQ", "bbq"),
    ("OYSTER", "Seafood", "seafood"),
    ("FISH", "Seafood", "seafood"),
]

KEEP_UPPER = {"NYC", "BBQ", "USA", "II", "III", "NY", "BK", "LLC", "DTB", "UK", "TJ", "KFC"}


def nice_case(text: str) -> str:
    """'JOE'S PIZZA-HOUSE' -> "Joe's Pizza-House"."""

    def fix_part(part: str) -> str:
        lower = part.lower()
        if lower.startswith("mc") and len(lower) > 3:  # McDonald's
            return "Mc" + fix_part(lower[2:])
        for i, ch in enumerate(lower):
            if ch.isalpha():  # skip a leading quote like 'baskin
                return lower[:i] + ch.upper() + lower[i + 1 :]
        return lower

    def fix_word(word: str) -> str:
        if word.upper() in KEEP_UPPER:
            return word.upper()
        return "-".join(fix_part(part) for part in word.split("-"))

    return " ".join(fix_word(w) for w in text.strip().split())


def nice_phone(phone: str) -> str | None:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) != 10:
        return None
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"


def fetch_rows(limit: int = 50000) -> list[dict[str, Any]]:
    """Download inspection rows near the center point. Needs internet."""
    params = {
        "$select": "camis,dba,building,street,zipcode,phone,cuisine_description,"
        "grade,inspection_date,latitude,longitude",
        "$where": f"within_circle(location,{CENTER_LAT},{CENTER_LON},{RADIUS_M}) "
        "AND grade IN ('A','B','C')",
        "$order": "inspection_date DESC",
        "$limit": str(limit),
    }
    url = DATASET_URL + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def latest_per_restaurant(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The dataset has one row per inspection. Keep the newest row per restaurant."""
    newest: dict[str, dict[str, Any]] = {}
    for row in rows:
        camis = row.get("camis")
        if not camis:
            continue
        old = newest.get(camis)
        if old is None or row.get("inspection_date", "") > old.get("inspection_date", ""):
            newest[camis] = row
    return list(newest.values())


def to_restaurant(row: dict[str, Any]) -> dict[str, Any] | None:
    """Turn one NYC row into the DineWise restaurant shape. None means 'skip it'."""
    try:
        lat = float(row["latitude"])
        lon = float(row["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    if lat == 0 or lon == 0:
        return None
    cuisine = row.get("cuisine_description") or ""
    if cuisine in ("Other", "Bottled Beverages", "Not Listed/Not Applicable", ""):
        return None
    if (row.get("inspection_date") or "") < "2023":
        return None  # probably closed

    camis = str(row["camis"])
    rng = random.Random(camis)  # same restaurant -> same demo values every time
    category, photo_group, base_price = CUISINES.get(cuisine, DEFAULT_CUISINE)
    categories = [category]
    upper_name = (row.get("dba") or "").upper()
    for word, extra_category, group in NAME_HINTS:
        if word in upper_name:
            photo_group = group
            if extra_category not in categories:
                categories.append(extra_category)
            break

    price_level = min(4, max(1, base_price + rng.choice([-1, 0, 0, 0, 1])))
    street = nice_case(f"{row.get('building', '')} {row.get('street', '')}")
    zipcode = row.get("zipcode") or ""
    name = nice_case(row.get("dba") or "Unknown")

    return {
        "id": f"nyc-{camis}",
        "name": name,
        "categories": categories,
        "cuisine_raw": cuisine,
        "price": "$" * price_level,
        "address": f"{street}, Brooklyn, NY {zipcode}".strip(),
        "zipcode": zipcode,
        "phone": nice_phone(row.get("phone") or ""),
        "latitude": round(lat, 6),
        "longitude": round(lon, 6),
        "health_grade": row.get("grade"),
        "inspection_date": (row.get("inspection_date") or "")[:10] or None,
        "photo_group": photo_group,
        "source": "nyc_open_data",
        "source_id": camis,
    }


def build_restaurants(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    restaurants = []
    for row in latest_per_restaurant(rows):
        restaurant = to_restaurant(row)
        if restaurant is not None:
            restaurants.append(restaurant)
    restaurants.sort(key=lambda r: r["id"])
    return restaurants


def photo_urls(photo_group: str, photo_ids: dict[str, list[str]], seed: str) -> list[str]:
    """Pick 3 stock photos for this cuisine. Same restaurant -> same photos."""
    choices = photo_ids.get(photo_group) or photo_ids.get("restaurant") or []
    rng = random.Random(seed)
    picked = rng.sample(choices, k=min(3, len(choices)))
    return [PHOTO_BASE + photo_id + PHOTO_PARAMS for photo_id in picked]


def write_seed_file(restaurants: list[dict[str, Any]], photo_ids: dict[str, list[str]]) -> None:
    """Save the seed file with one restaurant per line, so git diffs stay small."""
    head = {
        "source": DATASET_URL,
        "center": {"latitude": CENTER_LAT, "longitude": CENTER_LON, "radius_m": RADIUS_M},
        "photo_ids": photo_ids,
    }
    lines = ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in restaurants)
    text = json.dumps(head, indent=1, ensure_ascii=False)[:-2]
    text += ',\n "restaurants": [\n' + lines + "\n ]\n}\n"
    SEED_FILE.parent.mkdir(parents=True, exist_ok=True)
    SEED_FILE.write_text(text, encoding="utf-8")


def main() -> None:
    print("Downloading from NYC Open Data ...")
    restaurants = build_restaurants(fetch_rows())
    old = json.loads(SEED_FILE.read_text(encoding="utf-8")) if SEED_FILE.exists() else {}
    write_seed_file(restaurants, old.get("photo_ids", {}))
    print(f"Saved {len(restaurants)} restaurants to {SEED_FILE}")


if __name__ == "__main__":
    main()
