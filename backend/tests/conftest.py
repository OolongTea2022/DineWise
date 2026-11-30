"""Test setup.

Tests use a separate database (TEST_DB_NAME, default "dinewise_test") on the same
Postgres server as your .env, so they never touch your normal data.
"""

import os

# Must be set BEFORE the app is imported, because settings are read at import time.
os.environ["APP_ENV"] = "test"

from app.core.config import get_settings  # noqa: E402

os.environ["DB_NAME"] = get_settings().TEST_DB_NAME
get_settings.cache_clear()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: E402, F401  (so Base knows every table)
from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def tables():
    """Make fresh tables in the test database once per test run."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client(tables):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def no_walking_router(monkeypatch):
    """Tests never call the real walking router (they get the straight-line estimate)."""
    monkeypatch.setattr("app.services.walking.ask_router", lambda *args: None)
