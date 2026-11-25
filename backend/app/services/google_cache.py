"""Save Google answers and photos for GOOGLE_CACHE_HOURS (default 24), so opening the
same restaurant again makes no new Google calls.

Turn it on or off with GOOGLE_CACHE_ENABLED in backend/.env.
Note: Google's terms only allow saving Place IDs. This cache is for our class project.

Photos are downloaded once and saved as files in GOOGLE_CACHE_DIR. Our backend serves
them at /api/google/photos/<file name>, so the cached links never expire.
Downloading the image file is not a billed call (only the "photo" call before it is).
"""

import hashlib
import re
import shutil
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.crud import google_cache as cache_crud
from app.schemas.google import GoogleDetails
from app.services.errors import NotFoundError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
TIMEOUT_SECONDS = 8
IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
# Our own file names only, like "3f2a9c0d1e2b4a5c_0.jpg". Blocks names like "../.env".
FILE_NAME = re.compile(r"^[0-9a-f]{16}_\d\.(jpg|png|webp)$")


def is_on() -> bool:
    return get_settings().GOOGLE_CACHE_ENABLED


def max_age() -> timedelta:
    return timedelta(hours=get_settings().GOOGLE_CACHE_HOURS)


def read(db: Session, place_id: str) -> GoogleDetails | None:
    """The saved answer, if it is newer than GOOGLE_CACHE_HOURS and its photos still exist."""
    row = cache_crud.get(db, place_id)
    if row is None or row.fetched_at < datetime.now(UTC) - max_age():
        return None
    details = GoogleDetails.model_validate(row.data)
    folder = get_settings().google_cache_dir
    for photo in details.photos:
        if not (folder / photo.url.rsplit("/", 1)[-1]).exists():
            return None  # someone deleted the photo files: ask Google again
    details.cached_at = row.fetched_at
    return details


def save(db: Session, place_id: str, details: GoogleDetails) -> GoogleDetails:
    """Download the photos, save everything, and return the saved copy."""
    settings = get_settings()
    folder = settings.google_cache_dir
    folder.mkdir(parents=True, exist_ok=True)
    prefix = hashlib.sha1(place_id.encode("utf-8")).hexdigest()[:16]
    for old in folder.glob(f"{prefix}_*"):
        old.unlink()

    saved = details.model_copy(deep=True)
    saved.photos = []
    for i, photo in enumerate(details.photos):
        image = download_image(photo.url)
        if image is None:
            continue  # this photo is just left out of the saved copy
        content, extension = image
        name = f"{prefix}_{i}.{extension}"
        (folder / name).write_bytes(content)
        saved.photos.append(
            photo.model_copy(update={"url": f"{settings.API_PREFIX}/google/photos/{name}"})
        )
    saved.photo = saved.photos[0] if saved.photos else None

    fetched_at = datetime.now(UTC)
    cache_crud.save(db, place_id, saved.model_dump(mode="json", exclude={"cached_at"}), fetched_at)
    return saved


def download_image(url: str) -> tuple[bytes, str] | None:
    """Download one photo. Returns (bytes, file extension), or None if it fails."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
            extension = IMAGE_TYPES.get(response.headers.get_content_type())
            content = response.read(MAX_IMAGE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    if extension is None or len(content) > MAX_IMAGE_BYTES:
        return None
    return content, extension


def photo_path(name: str) -> Path:
    """The file for /api/google/photos/<name>."""
    path = get_settings().google_cache_dir / name
    if not FILE_NAME.match(name) or not path.is_file():
        raise NotFoundError("Photo not found")
    return path


def count_fresh(db: Session) -> int:
    return cache_crud.count_fresh(db, datetime.now(UTC) - max_age())


def clear(db: Session) -> int:
    """Delete all saved answers and photo files. Returns how many places were removed."""
    removed = cache_crud.delete_all(db)
    shutil.rmtree(get_settings().google_cache_dir, ignore_errors=True)
    return removed
