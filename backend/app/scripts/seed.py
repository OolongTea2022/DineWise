"""Fill the database with restaurants and demo data.

Run inside backend/ (after `alembic upgrade head`):

    python -m app.scripts.seed            # safe to run many times
    python -m app.scripts.seed --reset    # delete demo reviews and promotions, make new ones

What it does:
1. Loads the real restaurants from data/restaurants_seed.json (NYC Open Data),
   plus opening hours, websites and features from data/osm_enrichment.json
   (OpenStreetMap, made by `python -m app.services.osm_data`), and Google Place IDs
   from data/google_place_ids.json (made by `python -m app.services.google_place_ids`).
2. Creates demo users, including the account for presentations:
       email: demo@dinewise.app   password: dinewise123
3. Gives every restaurant a few demo reviews, so search by rating and compare
   have something to show. Demo reviews are marked is_demo=True and are only
   3 to 5 stars, because they are made up and are about real places.
4. Adds demo events and deals (promotions) to about 1 in 4 restaurants. Their dates
   are based on today, so they run out after a few weeks. When no demo promotion is
   left, running the seed again makes a new set (run it again before a demo).
"""

import json
import random
import sys
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select

from app.crud import restaurant as restaurant_crud
from app.crud import user as user_crud
from app.db.session import SessionLocal
from app.models.promotion import Promotion
from app.models.restaurant import Restaurant
from app.models.review import Review
from app.services.auth_service import hash_password
from app.services.google_place_ids import load_place_ids
from app.services.nyc_open_data import SEED_FILE, photo_urls
from app.services.osm_data import load_osm_file
from app.services.review_service import refresh_rating

DEMO_ACCOUNT = ("demo@dinewise.app", "dinewise123", "Demo Student")
DEMO_REVIEWERS = [
    "Alex L.", "Maya C.", "Jordan P.", "Priya S.", "Diego R.", "Hana K.",
    "Sam W.", "Leo Z.", "Chloe M.", "Omar F.", "Grace H.", "Ben T.",
]  # fmt: skip

REVIEW_TEXT = {
    5: [
        "Every detail felt considered. Come for the food, stay for the warm service.",
        "My new favorite spot near campus. Everything we ordered was great.",
        "Fresh, fast and friendly. I keep coming back.",
        "Worth the walk from MetroTech. Big portions and great flavor.",
        "Perfect place for a study break. Cozy and the staff are so nice.",
        "Took my friends here after midterms and everyone loved it.",
        "Simple menu, done really well. Highly recommend.",
        "Great value for students. I'll be back next week.",
    ],
    4: [
        "Solid choice. Tasty food, a little busy at lunch time.",
        "Good portions and fair prices. Service was quick.",
        "Really liked it. The space is small, so go early.",
        "Nice spot for a quick bite between classes.",
        "Friendly staff and good food. Would come again.",
        "Pretty good overall. A few dishes stood out.",
    ],
    3: [
        "Okay for a quick meal. Nothing special, but fine.",
        "Decent food. It was crowded when I went, so the wait was long.",
        "Good location. I want to try more of the menu next time.",
    ],
}


def load_restaurants(db) -> int:
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    photo_ids = data.get("photo_ids", {})
    osm_matches = load_osm_file()
    google_ids = load_place_ids()
    for item in data["restaurants"]:
        osm = osm_matches.get(item["id"], {})
        existing = restaurant_crud.get(db, item["id"])
        inspection = item.get("inspection_date")
        values = {
            "name": item["name"],
            "categories": item["categories"],
            "cuisine_raw": item.get("cuisine_raw"),
            "price": item.get("price"),
            "address": item.get("address"),
            "zipcode": item.get("zipcode"),
            "phone": item.get("phone"),
            "latitude": item["latitude"],
            "longitude": item["longitude"],
            "photos": photo_urls(item.get("photo_group", "restaurant"), photo_ids, item["id"]),
            "health_grade": item.get("health_grade"),
            "inspection_date": date.fromisoformat(inspection) if inspection else None,
            "opening_hours": osm.get("opening_hours"),
            "website": osm.get("website"),
            "features": osm.get("features", []),
            "osm_id": osm.get("osm_id"),
            "google_place_id": google_ids.get(item["id"]),
            "source": item.get("source", "nyc_open_data"),
            "source_id": item.get("source_id"),
        }
        if existing is None:
            db.add(Restaurant(id=item["id"], review_count=0, **values))
        else:
            for key, value in values.items():
                setattr(existing, key, value)
    db.commit()
    return len(data["restaurants"])


def make_users(db) -> list:
    users = []
    email, password, name = DEMO_ACCOUNT
    accounts = [(email, password, name)] + [
        (f"reviewer{i + 1}@dinewise.app", f"demo-reviewer-{i + 1}", reviewer)
        for i, reviewer in enumerate(DEMO_REVIEWERS)
    ]
    for email, password, name in accounts:
        user = user_crud.get_by_email(db, email)
        if user is None:
            user = user_crud.create(
                db, email=email, display_name=name, password_hash=hash_password(password)
            )
        users.append(user)
    return users


NEW_YORK = ZoneInfo("America/New_York")

# Typical price per person (USD) for each guessed price level, used by demo reviews.
DEMO_PRICE_CENTER = {1: 12, 2: 22, 3: 42, 4: 75}


def demo_price(rng: random.Random, price_level: int) -> int | None:
    """About 6 in 10 demo reviews say what they paid, near the guessed price level."""
    if rng.random() > 0.6:
        return None
    center = DEMO_PRICE_CENTER.get(price_level, 22)
    return max(1, round(center * rng.uniform(0.75, 1.3)))


def make_demo_reviews(db, reviewers: list) -> int:
    """Give each restaurant without reviews 2-8 demo reviews."""
    reviewed = set(db.scalars(select(Review.restaurant_id).distinct()).all())
    now = datetime.now(UTC)
    created = 0
    for restaurant in db.scalars(select(Restaurant)).all():
        if restaurant.id in reviewed:
            continue
        rng = random.Random("reviews-" + restaurant.id)
        target = rng.uniform(3.4, 4.9)  # this place's "true" quality
        count = rng.randint(2, 8)
        # Separate random numbers for prices, so stars and texts stay the same as before.
        price_rng = random.Random("prices-" + restaurant.id)
        price_level = len(restaurant.price or "$$")
        for reviewer in rng.sample(reviewers, k=count):
            stars = max(3, min(5, round(rng.gauss(target, 0.55))))
            db.add(
                Review(
                    restaurant_id=restaurant.id,
                    user_id=reviewer.id,
                    rating=stars,
                    text=rng.choice(REVIEW_TEXT[stars]),
                    price_per_person=demo_price(price_rng, price_level),
                    is_demo=True,
                    created_at=now - timedelta(days=rng.uniform(1, 300)),
                )
            )
            created += 1
        db.flush()
        refresh_rating(db, restaurant)
    db.commit()
    return created


DEMO_DEALS = [
    ("Student deal: 10% off", "Show your student ID to get 10% off your order."),
    ("Lunch special", "A main dish and a drink for one set price, weekdays 11 AM to 3 PM."),
    ("Happy hour", "Lower prices on drinks and small plates from 4 PM to 6 PM."),
    ("Free dessert", "Get a free dessert with any order over $30."),
    ("Weekday combo", "Two mains for a lower price, Monday to Thursday."),
]
DEMO_EVENTS = [
    ("Trivia night", "Bring your friends and test what you know. Free to join."),
    ("Live music night", "A local band plays while you eat."),
    ("Tasting night", "Try small plates of new dishes from the kitchen."),
    ("Game night", "Board games on every table. Come with friends or make new ones."),
]


def make_demo_promotions(db, reset: bool) -> int:
    """Demo events and deals. Makes a new set when none of the old ones is still running."""
    now = datetime.now(UTC)
    running = db.scalar(
        select(Promotion.id).where(Promotion.is_demo.is_(True), Promotion.ends_at > now).limit(1)
    )
    if running is not None and not reset:
        return 0
    db.execute(delete(Promotion).where(Promotion.is_demo.is_(True)))

    today = now.astimezone(NEW_YORK).date()
    created = 0
    for restaurant in db.scalars(select(Restaurant)).all():
        rng = random.Random("promotions-" + restaurant.id)
        if rng.random() > 0.25:
            continue
        if rng.random() < 0.6:
            title, text = rng.choice(DEMO_DEALS)
            kind = "deal"
            # Most deals are on now; some start in a few days.
            start_day = today + timedelta(days=rng.choice([-7, -3, -1, 0, 3, 6]))
            starts_at = datetime.combine(start_day, time(0, 0), tzinfo=NEW_YORK)
            ends_at = starts_at + timedelta(days=rng.randint(14, 35))
        else:
            title, text = rng.choice(DEMO_EVENTS)
            kind = "event"
            event_day = today + timedelta(days=rng.randint(1, 20))
            start_hour = rng.choice([18, 19, 20])
            starts_at = datetime.combine(event_day, time(start_hour, 0), tzinfo=NEW_YORK)
            ends_at = starts_at + timedelta(hours=rng.choice([2, 3]))
        db.add(
            Promotion(
                restaurant_id=restaurant.id,
                kind=kind,
                title=title,
                description=text,
                starts_at=starts_at.astimezone(UTC),
                ends_at=ends_at.astimezone(UTC),
                is_demo=True,
            )
        )
        created += 1
    db.commit()
    return created


def main() -> None:
    reset = "--reset" in sys.argv
    with SessionLocal() as db:
        if reset:
            db.execute(delete(Review).where(Review.is_demo.is_(True)))
            db.commit()
            print("Deleted old demo reviews")
        total = load_restaurants(db)
        print(f"Restaurants: {total} loaded from {SEED_FILE.name}")
        users = make_users(db)
        print(f"Users: {len(users)} ready (demo login: {DEMO_ACCOUNT[0]} / {DEMO_ACCOUNT[1]})")
        reviews = make_demo_reviews(db, users[1:])
        print(f"Demo reviews: {reviews} added")
        promotions = make_demo_promotions(db, reset)
        print(f"Demo events and deals: {promotions} added")
        if reset:
            for restaurant in db.scalars(select(Restaurant)).all():
                refresh_rating(db, restaurant)
            db.commit()
    print("Done.")


if __name__ == "__main__":
    main()
