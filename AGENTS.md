# Rules for AI coding tools (and humans)

This file tells AI tools (Claude, Copilot, Cursor, Codex, ...) how to work in this repo.
Every team member's AI tool should follow it. Keep it short and up to date.

## Project

DineWise is a web app to search, compare, and review restaurants.
It is a group project for the NYU Tandon LeetCode Bootcamp (Fall 2026).
Restaurant data comes from NYC Open Data (see `backend/app/services/nyc_open_data.py`), plus
opening hours, websites and features from OpenStreetMap (`backend/app/services/osm_data.py`).
Both are saved as files in `backend/data/` and loaded by the seed script. Walking routes from
NYU Tandon (`backend/data/walk_routes.json`, made by `services/walking.py`) are read at runtime.
Live Google data (rating, reviews, photos) comes from `backend/app/services/google_places.py`.
Google's terms: store only Place IDs, never Google's names, reviews or photos. The one
exception is the optional cache (`GOOGLE_CACHE_ENABLED`, `services/google_cache.py`), which
the team chose to keep for this class project; it can be turned off. Keep
`GOOGLE_PLACES_MODE=mock` for daily work so we do not use the free monthly calls.

- `backend/`: FastAPI + SQLAlchemy 2.0 (sync) + Alembic + PostgreSQL. Python 3.11+.
  Login is our own (users table + JWT), not Firebase.
- `frontend/`: React 18 + Vite, plain CSS (`src/styles/global.css`), React Router, Leaflet.
  All backend calls go through `src/api.js`. Must work on desktop and phone widths.

## The most important rules

1. **Only change files in the module you were asked to work on.** Do not "clean up" or
   reformat other people's files.
2. **Make small changes.** Do not rewrite a whole file when a small edit is enough.
3. **`backend/app/schemas/` is the API contract between frontend and backend.**
   Do not change existing fields without the team agreeing first.
4. **If you change a model in `backend/app/models/`, create an Alembic migration in the same
   change** (`alembic revision --autogenerate -m "..."`), and read the generated file.
   Never edit a migration that is already merged into `master`.
5. **Never commit secrets.** API keys and passwords go in `backend/.env` (ignored by git).
   Add new settings to `backend/.env.example` with a fake value.
6. **Calls to outside APIs (like Yelp) live in `backend/app/services/`**, never in routes.
   Claude API calls go only through `services/ai_client.py`. Keep `AI_MODE=mock` for daily work.

## Backend layers (where code goes)

```
api/routes/   HTTP only: read the request, call a service, return a schema. No business logic.
api/deps.py   Shared dependencies (DB session, later: current user, API clients).
services/     Business logic. Calls crud/ and outside APIs.
crud/         Database reads and writes only. No HTTP, no business rules.
models/       SQLAlchemy tables.
schemas/      Pydantic request/response models (the API contract).
core/         Settings and other app-wide code.
db/           Engine, session, and the declarative Base.
```

A request flows like this: `route -> service -> crud -> database`.

## Code style

- Write code, comments, and docs in English. Use simple words.
- Use type hints everywhere.
- Format and lint with ruff: `ruff format .` and `ruff check . --fix` (run inside `backend/`).
- Every new endpoint needs at least one test in `backend/tests/`.
- Store time values in the database as timezone-aware UTC.

## Useful commands (run inside `backend/`)

```
docker compose up -d            # start local Postgres
alembic upgrade head            # create / update tables
uvicorn app.main:app --reload   # run the API at http://localhost:8000/docs
pytest                          # run tests (uses the *_test database)
python -m app.scripts.seed      # load restaurants + demo users/reviews
```

Frontend (run inside `frontend/`): `npm install`, then `npm run dev` (http://localhost:5173).
