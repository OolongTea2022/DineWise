"""App settings, read from environment variables and backend/.env.

Real environment variables win over values in the .env file.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# backend/.env, no matter which folder you start the app from
BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # "KEY=" in .env means "use the default"
        extra="ignore",
    )

    # --- App ---
    APP_ENV: Literal["local", "dev", "test", "prod"] = "local"
    APP_NAME: str = "DineWise API"
    API_PREFIX: str = "/api"
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    # --- Database parts (joined into one URL by `database_url`) ---
    DB_DRIVER: str = "postgresql+psycopg"
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "dinewise"
    DB_PASSWORD: str = "dinewise"
    DB_NAME: str = "dinewise"
    DB_SSLMODE: str | None = None
    DB_ECHO: bool = False
    TEST_DB_NAME: str = "dinewise_test"

    # --- Login tokens (JWT) ---
    # Change JWT_SECRET in .env. Anyone who knows it can make valid tokens.
    JWT_SECRET: str = "dev-only-secret-change-me-in-env-file"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # one week

    # --- Google Places API (New) ---
    # "mock" (default): fake data, no calls, no cost. Use it for daily work.
    # "live": real calls with GOOGLE_PLACES_API_KEY. "off": hide Google data.
    GOOGLE_PLACES_MODE: Literal["off", "mock", "live"] = "mock"
    GOOGLE_PLACES_API_KEY: str | None = None
    # Our own hard limits per calendar month (Pacific time, the latest US month start,
    # so we never start counting a new month before Google does).
    # Google's free use is 1,000 per month for each, so we stop before that and never pay.
    GOOGLE_DETAILS_MONTHLY_LIMIT: int = 600
    GOOGLE_PHOTOS_MONTHLY_LIMIT: int = 900
    # Photos shown at the top of a restaurant page. Each photo is one call.
    GOOGLE_PHOTOS_PER_VIEW: int = 3
    # Keep Google's answer (and its photos) for a while, so opening the same restaurant
    # again makes no new calls. Note: Google's terms only allow saving Place IDs, so this
    # is for our class project only. Set GOOGLE_CACHE_ENABLED=false to turn it off.
    GOOGLE_CACHE_ENABLED: bool = True
    GOOGLE_CACHE_HOURS: int = 24
    # Folder for cached photos (relative paths start in backend/)
    GOOGLE_CACHE_DIR: Path = Path("cache/google_photos")

    # --- AI features (Claude API) ---
    # "mock" (default): simple rules and fake text, no calls, no cost. Use it for daily work.
    # "live": real calls with ANTHROPIC_API_KEY. "off": hide AI features.
    AI_MODE: Literal["off", "mock", "live"] = "mock"
    ANTHROPIC_API_KEY: str | None = None
    AI_MODEL: str = "claude-haiku-5-5"
    AI_TIMEOUT_SECONDS: float = 20
    # Each logged-in user can ask this many times per day (New York time).
    AI_USER_DAILY_LIMIT: int = 30
    # Calls to Claude per calendar month for the whole site (one question = about 2 calls).
    AI_MONTHLY_LIMIT: int = 3000
    # "Deep dive": the AI searches the web about one restaurant (costs more than a question).
    AI_DEEP_DIVE_DAILY_LIMIT: int = 10  # per user per day
    AI_DEEP_DIVE_MAX_SEARCHES: int = 5  # web searches per deep dive
    AI_DEEP_DIVE_CACHE_DAYS: int = 7  # reuse a report for this long
    AI_WEB_SEARCH_MONTHLY_LIMIT: int = 500  # web searches per month for the whole site ($5)

    @property
    def google_cache_dir(self) -> Path:
        if self.GOOGLE_CACHE_DIR.is_absolute():
            return self.GOOGLE_CACHE_DIR
        return BACKEND_DIR / self.GOOGLE_CACHE_DIR

    @property
    def database_url(self) -> URL:
        """Build the SQLAlchemy URL from the DB_* parts.

        URL.create() escapes special characters in the password for us,
        so passwords with "@" or "/" still work.
        """
        query = {"sslmode": self.DB_SSLMODE} if self.DB_SSLMODE else {}
        return URL.create(
            drivername=self.DB_DRIVER,
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
            query=query,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
