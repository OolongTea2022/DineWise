# DineWise backend

FastAPI + SQLAlchemy 2.0 (sync) + Alembic + PostgreSQL. Python 3.11 or newer.

## First-time setup

Run everything inside the `backend/` folder.

**1. Create a virtual environment and install packages**

```bash
python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# Mac / Linux:           source .venv/bin/activate
pip install -r requirements-dev.txt
```

**2. Create your `.env`**

```bash
# Windows:     copy .env.example .env
# Mac/Linux:   cp .env.example .env
```

The defaults work with the local Docker database. Never commit `.env`.

**3. Start a database** (pick one)

- *Local Docker (recommended):* install Docker Desktop, then run `docker compose up -d`.
  This also creates an empty `dinewise_test` database for tests.
- *Remote Postgres (for example Neon):* put the remote `DB_HOST`, `DB_PORT`, `DB_USER`,
  `DB_PASSWORD`, `DB_NAME` in `.env` and set `DB_SSLMODE=require`.
  Use your **own** dev database, not the shared production one.

**4. Create / update the tables**

```bash
alembic upgrade head
```

**5. Load the restaurants and demo data**

```bash
python -m app.scripts.seed
```

This loads 523 real restaurants from `data/restaurants_seed.json` (NYC Open Data), makes
demo users and sample reviews, calculates the star ratings, and adds sample events and deals.
It is safe to run again. The demo login is **demo@dinewise.app / dinewise123**.

Sample events and deals use dates around the day you run the seed, so they run out after a
few weeks. When none is left, running the seed again makes a new set. Run
`python -m app.scripts.seed --reset` to remake sample reviews and events/deals right now.

To show a notification live (for a demo): log in on the website, save a restaurant, then run
`python -m app.scripts.add_promotion <restaurant_id> "Half-price noodles"`. The restaurant
id is the last part of its page address, like `nyc-50073316`.

To download fresh data from NYC Open Data (needs internet):
`python -m app.services.nyc_open_data`, then run the seed again.

To refresh opening hours, websites and features from OpenStreetMap (needs internet):
`python -m app.services.osm_data`, then run the seed again. It prints how many places matched.

**6. Run the API**

```bash
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs. `GET /api/health` should show `"database": "ok"`.

## API overview

All routes start with `/api`. Try them at http://localhost:8000/docs.

| Method and path | What it does | Login? |
|---|---|---|
| `GET /restaurants` | Search: `q`, `cuisine`, `min_rating`, `max_price` (1-4), `sort_by` (default, rating, distance, price_asc, price_desc), `lat`/`lon`, `limit`/`offset` | no |
| `GET /restaurants/categories` | Cuisines and how many places have each | no |
| `GET /restaurants/nearby` | Store locator: `lat`, `lon`, `radius_km` (closest first) | no |
| `GET /restaurants/compare` | Compare `left` and `right` restaurant ids | no |
| `GET /restaurants/{id}` | Details (`is_saved` is true if you saved it) | optional |
| `GET /restaurants/{id}/reviews` | Reviews for one place | no |
| `POST /restaurants/{id}/reviews` | Write or update your review `{rating, text, price_per_person}` (price is optional, USD 1-500) | yes |
| `GET /reviews/highlights`, `GET /reviews/recent` | Reviews for the home page and review page | no |
| `POST /auth/register`, `POST /auth/login` | Get a token | no |
| `GET /auth/me` | Who is logged in | yes |
| `DELETE /restaurants/{id}/reviews` | Delete your own review of this place | yes |
| `GET /restaurants/{id}/promotions` | Events and deals that are on now or start within 30 days | no |
| `POST /restaurants/{id}/reservations` | Ask for a table `{date, time, party_size, note}` (New York time; at least 30 minutes and at most 60 days ahead) | yes |
| `GET /me/collection`, `PUT/DELETE /me/collection/{id}` | Saved places (wishlist) | yes |
| `GET /me/reviews` | Your reviews | yes |
| `GET /me/reservations`, `POST /me/reservations/{id}/cancel` | Your reservation requests | yes |
| `GET /me/notifications`, `POST /me/notifications/seen` | Events and deals at places you saved or reviewed (`unread` = new since you last looked) | yes |
| `GET /restaurants/{id}/google` | Live Google rating, reviews, hours and photos (or a saved copy, see `GOOGLE_CACHE_ENABLED`) | no |
| `GET /google/usage` | Google calls used this month, our limits, and cache info | no |
| `GET /google/photos/{name}` | A Google photo saved by the cache | no |
| `GET /ai/status` | AI mode and how many AI questions you asked today | yes |
| `POST /ai/ask` | Ask DineWise: `{message, history, filters, edited_filters, previous_ids, later_ids, lat, lon, origin_label, conversation_id}`. The answer is a stream of Server-Sent Events: `stage`, `filters`, `candidates`, `result` (or `error`). Each answer is saved in a conversation | yes |
| `GET /ai/conversations`, `GET/PATCH/DELETE /ai/conversations/{id}` | Your saved AI searches; PATCH changes the "Maybe later" list or the start point | yes |
| `GET /ai/deep-dive/status` | Deep dives you started today, and the daily limit | yes |
| `GET /ai/deep-dive/saved?ids=a,b` | Which of these places already have a report (free to open) or one being made now | yes |
| `GET /ai/deep-dives` | My deep dives: reports you opened, newest first | yes |
| `POST /ai/deep-dive` | `{restaurant_id, refresh}`: the AI searches the web about one place. Stream of `stage`, `search`, `sources`, then `result` (or `error`). Saved reports come back at once and are free | yes |
| `GET /geo/search?q=` | Up to 5 places in New York City for an address (OpenStreetMap Nominatim), for the walking start point | yes |

"Login" means the header `Authorization: Bearer <token>`. In `/docs`, press **Authorize**
and paste the token from `/auth/login`.

The search, nearby and compare routes use our tested functions in `app/services/search.py`,
`location.py` and `comparison.py`. `app/services/restaurant_service.py` loads rows from the
database and passes them to those functions.

## Daily commands

| What | Command |
|---|---|
| Run the API | `uvicorn app.main:app --reload` |
| Run tests | `pytest` |
| Format and lint | `ruff format .` then `ruff check . --fix` |
| Update tables after `git pull` | `alembic upgrade head` |
| Reset the local database | `docker compose down -v`, then `docker compose up -d`, then `alembic upgrade head` |

## Changing the database (migrations)

Tables are defined in `app/models/`. The real database structure is changed only by
Alembic migrations in `alembic/versions/`. This is how everyone's database stays the same.

1. `git pull` and run `alembic upgrade head` first.
2. Add or change a model in `app/models/`, and import it in `app/models/__init__.py`.
3. `alembic revision --autogenerate -m "add users table"`
4. **Read the new file in `alembic/versions/`.** Autogenerate can miss things
   (for example a renamed column looks like "drop + add", which loses data).
5. `alembic upgrade head` and run `pytest`.
6. Put the model change and the migration in the **same** pull request.

Rules:

- Tell the group before you change tables. Two migrations made at the same time cause
  "multiple heads". If that happens, the person who merges second deletes their
  migration, pulls `master`, and generates it again.
- Never edit a migration that is already merged into `master`.
- Only migrations from `master` are applied to the shared / production database.

## Project structure

```
app/
  main.py          App setup: CORS and routers
  api/
    deps.py        Shared dependencies (DB session)
    router.py      Collects all route modules
    routes/        One file per area: health, auth, restaurants, reviews, collection
  core/
    config.py      Settings from .env (the DB URL is built from the DB_* parts)
  db/
    base.py        SQLAlchemy Base and naming rules
    session.py     Engine and session
  models/          Database tables
  schemas/         API request/response models (the frontend contract)
  crud/            Database reads/writes only
  services/        Business logic (+ nyc_open_data.py: loads the real data)
  scripts/seed.py  Fills the database with restaurants and demo data
data/              restaurants_seed.json (saved NYC Open Data snapshot)
                   osm_enrichment.json (hours, websites, features from OpenStreetMap)
                   google_place_ids.json (Google Place IDs; other Google data is only kept by the optional cache)
alembic/           Migrations
docker/            Postgres init script (creates the test database)
tests/             pytest tests (use the *_test database)
```

A request flows like this: `route -> service -> crud -> database`.
See `../AGENTS.md` for the full rules.
