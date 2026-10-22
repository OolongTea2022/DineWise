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

from app.main import app  # noqa: E402


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
