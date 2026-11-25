"""Delete all saved Google answers and photos. The next page views ask Google again.

Run inside backend/:

    python -m app.scripts.clear_google_cache
"""

from app.db.session import SessionLocal
from app.services import google_cache


def main() -> None:
    with SessionLocal() as db:
        removed = google_cache.clear(db)
    print(f"Removed saved Google data for {removed} places")


if __name__ == "__main__":
    main()
