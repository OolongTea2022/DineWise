"""Add one event or deal to a restaurant, starting now. Handy in a live demo:
save the restaurant on the website first, run this, and the bell shows a new notification.

Run inside backend/:

    python -m app.scripts.add_promotion <restaurant_id> "Half-price noodles" --kind deal --days 7

The restaurant id is the last part of its page address, like nyc-50073316.
"""

import argparse
from datetime import UTC, datetime, timedelta

from app.db.session import SessionLocal
from app.schemas.promotion import PromotionCreate
from app.services import promotion_service


def main() -> None:
    parser = argparse.ArgumentParser(description="Add an event or deal to a restaurant.")
    parser.add_argument("restaurant_id")
    parser.add_argument("title")
    parser.add_argument("--kind", choices=["deal", "event"], default="deal")
    parser.add_argument("--text", default="", help="a longer description")
    parser.add_argument("--days", type=int, default=7, help="how many days it runs")
    args = parser.parse_args()

    now = datetime.now(UTC)
    body = PromotionCreate(
        kind=args.kind,
        title=args.title,
        description=args.text,
        starts_at=now,
        ends_at=now + timedelta(days=args.days),
    )
    with SessionLocal() as db:
        promotion = promotion_service.create(db, args.restaurant_id, body, is_demo=True)
    print(f"Added {promotion.kind} #{promotion.id}: {promotion.title}")


if __name__ == "__main__":
    main()
