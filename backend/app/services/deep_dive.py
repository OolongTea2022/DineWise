"""Deep dive: the AI searches the web about one restaurant and writes a short report.

This is our one real "agent" feature: Claude decides by itself what to search for and
how many times (at most AI_DEEP_DIVE_MAX_SEARCHES), reads the results, and then calls
our write_report tool. The page shows each search as it happens.

Trust rules (checked by our code, not left to the AI):
- Every point and every "At a glance" label must cite at least one web page that really
  came back from a search in this deep dive. Anything without such a source is dropped.
- Claude gets only our own data about the place (name, address, cuisine, website),
  never Google's.

The research runs as a background job: if the user closes the panel, it still finishes
and is saved, and opening the panel again shows the progress or the saved report.
Saved reports are free to open. After AI_DEEP_DIVE_CACHE_DAYS they are marked "may be
out of date" (the user can search again). AI_MODE=mock makes a demo report from our own
data, without any web search.
"""

import json
import logging
import re
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.crud import ai_usage as ai_usage_crud
from app.crud import deep_dive as deep_dive_crud
from app.crud import restaurant as restaurant_crud
from app.crud import review as review_crud
from app.db.session import SessionLocal
from app.models.ai_deep_dive import AiDeepDive
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.ai import (
    DeepDivePoint,
    DeepDiveReport,
    DeepDiveRequest,
    DeepDiveSource,
    DeepDiveStatus,
    DeepDiveTag,
    DeepDiveTone,
    MyDeepDive,
    SavedDeepDive,
)
from app.services.ai_client import AiError, research
from app.services.ai_search import cached_photo, event, today_in_new_york
from app.services.errors import InvalidInputError, LimitReachedError, NotFoundError

log = logging.getLogger(__name__)

KIND = "deep_dive"
SECTIONS = ["known_for", "praise", "complaints", "tips", "buzz"]
MAX_POINTS = 4
MY_DEEP_DIVES = 50
BEST_FOR = [
    "Quick lunch",
    "Cheap eats",
    "Late night",
    "Groups",
    "Date night",
    "Takeout",
    "Studying",
    "Families",
    "Brunch",
    "Drinks",
]
TONES = ["very_positive", "mostly_positive", "mixed", "mostly_negative"]

SYSTEM = """You research one restaurant on the web for a student near NYU Tandon who is
deciding where to eat. Use the web_search tool, then call write_report.
How to search:
- Search for this exact place: the name together with the street or "Downtown Brooklyn".
- Good sources: Reddit, Yelp, Instagram or TikTok posts, food blogs, Eater, The Infatuation,
  Time Out, local news, and the restaurant's own website or menu.
- Use {max_searches} searches or fewer. Stop when you have enough.
- Watch out for chains and other places with the same name. Use only pages about this
  location, or pages about the whole chain (then say so in match_note).
How to write (English only, plain words):
- Each point is one short sentence (at most 25 words), in your own words.
  Do not copy text; quote at most a few words.
- In every point, mark the 1 or 2 most important words with double stars, like
  "The **honey garlic shrimp** is the dish people order most." Mark dish names, prices,
  times and problems. Never mark whole sentences.
- Each point and each label lists the URLs of the search results that support it. Use only
  URLs that your searches returned. Anything without a URL will be removed.
- Up to {max_points} points per section. Leave a section empty if you found nothing.
- "At a glance" fields are for people who will not read the rest: must_try (dish names),
  best_for (only from the list), red_flags (real problems: closed, moved, cash only, long
  waits, rude staff, hygiene), tone, and web_price (dollar prices you actually saw, like
  "Bowls $15-19"; leave it out if you saw no dollar amounts). Leave them empty if the pages
  do not say.
- Never invent facts. If you found little, say so in the summary.
- match: "high" if the pages are clearly about this location, "medium" if partly
  (for example only about the chain), "low" if you are not sure."""


def _cited(properties: dict[str, Any]) -> dict[str, Any]:
    """An object with some fields plus a list of source URLs."""
    return {
        "type": "object",
        "properties": {**properties, "urls": {"type": "array", "items": {"type": "string"}}},
        "required": [*properties, "urls"],
    }


REPORT_TOOL = {
    "name": "write_report",
    "description": "Give the finished research report about the restaurant.",
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": "Two or three sentences: what the web says about this place.",
            },
            "match": {"type": "string", "enum": ["high", "medium", "low"]},
            "match_note": {
                "type": "string",
                "description": "One short sentence, only if match is not high.",
            },
            "must_try": {
                "type": "array",
                "maxItems": 4,
                "description": "Dishes people recommend most. Name only, at most 5 words.",
                "items": _cited({"name": {"type": "string"}}),
            },
            "best_for": {
                "type": "array",
                "maxItems": 4,
                "items": _cited({"tag": {"type": "string", "enum": BEST_FOR}}),
            },
            "red_flags": {
                "type": "array",
                "maxItems": 3,
                "description": "Real problems, at most 5 words each, like 'May have moved'.",
                "items": _cited({"label": {"type": "string"}}),
            },
            "tone": {
                **_cited(
                    {
                        "level": {"type": "string", "enum": TONES},
                        "why": {"type": "string", "description": "One short sentence."},
                    }
                ),
                "description": "How positive the pages are overall.",
            },
            "web_price": {
                **_cited({"text": {"type": "string"}}),
                "description": (
                    "At most 8 words with dollar amounts, like 'Bowls $15-19'. Omit if none."
                ),
            },
            **{
                section: {
                    "type": "array",
                    "maxItems": MAX_POINTS,
                    "description": description,
                    "items": _cited({"text": {"type": "string"}}),
                }
                for section, description in [
                    ("known_for", "Dishes or things people mention most."),
                    ("praise", "What people like."),
                    ("complaints", "What people do not like."),
                    ("tips", "Practical tips: waits, booking, best time to go, prices."),
                    ("buzz", "Social media posts, press, or best-of lists that mention it."),
                ]
            },
        },
        "required": ["summary", "match", *SECTIONS],
    },
}


# ---------- Background jobs ----------


class Job:
    """One running deep dive. Many page streams can read its events (also late ones)."""

    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        self.events: list[str] = []
        self.done = False
        self.cond = threading.Condition()

    def add(self, name: str, data: Any) -> None:
        with self.cond:
            self.events.append(event(name, data))
            self.cond.notify_all()

    def finish(self) -> None:
        with self.cond:
            self.done = True
            self.cond.notify_all()

    def read(self) -> Iterator[str]:
        index = 0
        while True:
            with self.cond:
                if index >= len(self.events) and not self.done:
                    self.cond.wait(timeout=15)
                new = self.events[index:]
                index += len(new)
                finished = self.done and index >= len(self.events)
            if not new and not finished:
                yield ": still working\n\n"  # an SSE comment keeps the connection open
            yield from new
            if finished:
                return


_jobs: dict[str, Job] = {}
_jobs_lock = threading.Lock()


def running(restaurant_id: str) -> bool:
    with _jobs_lock:
        return restaurant_id in _jobs


# ---------- Limits, saved reports, and the list of my deep dives ----------


def status(db: Session, user: User) -> DeepDiveStatus:
    settings = get_settings()
    used = ai_usage_crud.get_count(db, user.id, today_in_new_york().date(), KIND)
    return DeepDiveStatus(
        mode=settings.AI_MODE, used_today=used, daily_limit=settings.AI_DEEP_DIVE_DAILY_LIMIT
    )


def _usable(row: AiDeepDive | None) -> AiDeepDive | None:
    """Demo reports (made in mock mode) are not shown once real AI is on."""
    if row is None:
        return None
    if row.report.get("is_mock") and get_settings().AI_MODE == "live":
        return None
    return row


def _is_stale(created_at: datetime) -> bool:
    days = get_settings().AI_DEEP_DIVE_CACHE_DAYS
    return created_at < datetime.now(UTC) - timedelta(days=days)


def photo_for(db: Session, restaurant: Restaurant) -> str | None:
    return cached_photo(db, restaurant) or (restaurant.photos[0] if restaurant.photos else None)


def saved_report(db: Session, restaurant: Restaurant) -> DeepDiveReport | None:
    row = _usable(deep_dive_crud.get(db, restaurant.id))
    if row is None:
        return None
    report = DeepDiveReport.model_validate(row.report)
    report.from_cache = True
    report.stale = _is_stale(row.created_at)
    report.photo_url = photo_for(db, restaurant)
    return report


def saved_list(db: Session, restaurant_ids: list[str]) -> list[SavedDeepDive]:
    """Which of these places already have a report (or one being made right now)."""
    ids = list(dict.fromkeys(i for i in restaurant_ids if i))[:50]
    result = {
        row.restaurant_id: SavedDeepDive(
            restaurant_id=row.restaurant_id,
            created_at=row.created_at,
            stale=_is_stale(row.created_at),
        )
        for row in deep_dive_crud.get_many(db, ids)
        if _usable(row)
    }
    for restaurant_id in ids:
        if running(restaurant_id):
            result.setdefault(restaurant_id, SavedDeepDive(restaurant_id=restaurant_id))
            result[restaurant_id].running = True
    return [result[i] for i in ids if i in result]


def my_deep_dives(db: Session, user: User) -> list[MyDeepDive]:
    result = []
    for view in deep_dive_crud.views_for_user(db, user.id, MY_DEEP_DIVES):
        row = _usable(deep_dive_crud.get(db, view.restaurant_id))
        restaurant = restaurant_crud.get(db, view.restaurant_id)
        if row is None or restaurant is None:
            continue  # still running, failed, or a demo report while AI is live
        report = DeepDiveReport.model_validate(row.report)
        result.append(
            MyDeepDive(
                restaurant_id=restaurant.id,
                name=restaurant.name,
                categories=restaurant.categories or [],
                photo_url=photo_for(db, restaurant),
                created_at=row.created_at,
                viewed_at=view.viewed_at,
                stale=_is_stale(row.created_at),
                is_mock=report.is_mock,
                summary=report.summary.replace("**", ""),
                must_try=[t.label for t in report.must_try],
                red_flags=[t.label for t in report.red_flags],
                tone=report.tone.level if report.tone else None,
            )
        )
    return result


def start(db: Session, user: User, body: DeepDiveRequest) -> Iterator[str]:
    """Check the request (errors are raised here, before the stream starts).

    Returns the stream: a saved report (free), the progress of a deep dive that is
    already running (free), or a new deep dive (counts one use).
    """
    settings = get_settings()
    if settings.AI_MODE == "off":
        raise InvalidInputError("AI features are turned off")
    restaurant = restaurant_crud.get(db, body.restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurant not found")
    deep_dive_crud.mark_viewed(db, user.id, restaurant.id, datetime.now(UTC))

    with _jobs_lock:
        job = _jobs.get(restaurant.id)
    if job is not None:
        return job.read()
    if not body.refresh:
        report = saved_report(db, restaurant)
        if report is not None:
            return iter([event("result", report)])

    day = today_in_new_york().date()
    if not ai_usage_crud.try_use(db, user.id, day, settings.AI_DEEP_DIVE_DAILY_LIMIT, KIND):
        raise LimitReachedError(
            f"You used all {settings.AI_DEEP_DIVE_DAILY_LIMIT} deep dives for today. "
            "Saved reports still open for free."
        )
    with _jobs_lock:
        job = _jobs.get(restaurant.id)
        if job is None:  # nobody started the same place a moment ago
            job = Job(user.id)
            _jobs[restaurant.id] = job
            threading.Thread(target=_run, args=(job, restaurant.id), daemon=True).start()
        else:
            ai_usage_crud.give_back(db, user.id, day, KIND)
    return job.read()


# ---------- The research itself (runs in a background thread) ----------


def _run(job: Job, restaurant_id: str) -> None:
    with SessionLocal() as db:
        try:
            restaurant = restaurant_crud.get(db, restaurant_id)
            if restaurant is None:
                raise AiError("restaurant not found")
            job.add("stage", {"stage": "searching"})
            if get_settings().AI_MODE == "live":
                report = _live(db, job, restaurant)
            else:
                report = _mock(db, job, restaurant)
            deep_dive_crud.save(
                db, restaurant.id, report.model_dump(mode="json"), report.created_at
            )
            report.photo_url = photo_for(db, restaurant)
            job.add("result", report)
        except Exception as error:
            if not isinstance(error, AiError):
                log.exception("Deep dive failed")
            else:
                log.warning("Deep dive failed: %s", error)
            ai_usage_crud.give_back(db, job.user_id, today_in_new_york().date(), KIND)
            message = "The web research is not available right now. Please try again later."
            if "limit" in str(error):
                message = "The site's monthly web search budget is used up."
            job.add("error", {"message": message})
        finally:
            with _jobs_lock:
                _jobs.pop(restaurant_id, None)
            job.finish()


def site_of(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host.removeprefix("www.") or url


SITE_KINDS = {
    "reddit": ["reddit.com"],
    "yelp": ["yelp.com"],
    "social": ["instagram.com", "tiktok.com", "facebook.com", "x.com", "twitter.com"],
    "maps": ["google.com", "maps.apple.com", "tripadvisor.com", "foursquare.com"],
    "delivery": ["doordash.com", "ubereats.com", "grubhub.com", "seamless.com", "postmates.com"],
}


def site_kind(site: str, official: str | None) -> str:
    """Group a site for the "Where this comes from" bar."""
    if official and site == official:
        return "official"
    for kind, hosts in SITE_KINDS.items():
        if any(site == h or site.endswith("." + h) for h in hosts):
            return kind
    return "web"


def place_text(restaurant: Restaurant) -> str:
    facts = {
        "name": restaurant.name,
        "address": restaurant.address,
        "cuisine": restaurant.categories or [],
        "phone": restaurant.phone,
        "website": restaurant.website,
        "area": "Downtown Brooklyn, New York (near NYU Tandon)",
    }
    return json.dumps({k: v for k, v in facts.items() if v}, ensure_ascii=False)


def _live(db: Session, job: Job, restaurant: Restaurant) -> DeepDiveReport:
    settings = get_settings()
    searches: list[str] = []

    def on_search(query: str) -> None:
        searches.append(query)
        job.add("search", {"query": query})

    def on_results(found: list[dict[str, str]]) -> None:
        job.add("sources", {"items": [{**f, "site": site_of(f["url"])} for f in found[:6]]})

    raw, results = research(
        db,
        system=SYSTEM.format(
            max_searches=settings.AI_DEEP_DIVE_MAX_SEARCHES, max_points=MAX_POINTS
        ),
        prompt=f"Research this restaurant:\n{place_text(restaurant)}",
        report_tool=REPORT_TOOL,
        max_searches=settings.AI_DEEP_DIVE_MAX_SEARCHES,
        on_search=on_search,
        on_results=on_results,
    )
    job.add("stage", {"stage": "writing"})
    return build_report(restaurant, raw, results, searches)


def clean_marks(text: str) -> str:
    """Keep at most 3 short **marked** parts; drop marks that are broken or too long."""
    parts = text.split("**")
    if len(parts) % 2 == 0:  # an odd number of ** : not safe to show
        return text.replace("**", "")
    out = []
    marks = 0
    for index, part in enumerate(parts):
        if index % 2 == 1 and part.strip() and len(part) <= 40 and marks < 3:
            out.append(f"**{part.strip()}**")
            marks += 1
        else:
            out.append(part)
    return "".join(out)


def build_report(
    restaurant: Restaurant,
    raw: dict[str, Any],
    results: list[dict[str, str]],
    searches: list[str],
) -> DeepDiveReport:
    """Keep only things backed by real search results, and number the sources."""
    seen = {}
    for item in results:
        seen.setdefault(item["url"].rstrip("/"), item)
    official = site_of(restaurant.website) if restaurant.website else None
    sources: list[DeepDiveSource] = []
    numbers: dict[str, int] = {}

    def number_for(url: Any) -> int | None:
        key = str(url).strip().rstrip("/")
        if key not in seen:
            return None  # not from our searches: do not trust it
        if key not in numbers:
            numbers[key] = len(sources) + 1
            found = seen[key]
            site = site_of(found["url"])
            sources.append(
                DeepDiveSource(
                    number=numbers[key],
                    title=str(found["title"])[:160],
                    url=found["url"],
                    site=site,
                    kind=site_kind(site, official),
                )
            )
        return numbers[key]

    def cite(item: Any) -> list[int]:
        if not isinstance(item, dict):
            return []
        urls = item.get("urls") or []
        return sorted({n for n in (number_for(u) for u in urls) if n})

    sections: dict[str, list[DeepDivePoint]] = {}
    for section in SECTIONS:
        points = []
        for item in (raw.get(section) or [])[:MAX_POINTS]:
            text = str(item.get("text") or "").strip() if isinstance(item, dict) else ""
            cited = cite(item)
            if text and cited:
                points.append(DeepDivePoint(text=clean_marks(short(text, 260)), sources=cited))
        sections[section] = points

    def tags(name: str, field: str, limit: int, allowed: list[str] | None = None):
        out = []
        for item in (raw.get(name) or [])[:limit]:
            label = str(item.get(field) or "").strip() if isinstance(item, dict) else ""
            label = short(label.replace("**", ""), 40)
            cited = cite(item)
            if label and cited and (allowed is None or label in allowed):
                if label not in [t.label for t in out]:
                    out.append(DeepDiveTag(label=label, sources=cited))
        return out

    tone = None
    raw_tone = raw.get("tone")
    if isinstance(raw_tone, dict) and raw_tone.get("level") in TONES and cite(raw_tone):
        tone = DeepDiveTone(
            level=raw_tone["level"],
            why=short(str(raw_tone.get("why") or "").replace("**", ""), 200),
            sources=cite(raw_tone),
        )
    web_price = None
    raw_price = raw.get("web_price")
    price_text = str(raw_price.get("text") or "") if isinstance(raw_price, dict) else ""
    if re.search(r"\$\s?\d", price_text) and cite(raw_price):  # real amounts only
        web_price = DeepDivePoint(
            text=short(str(raw_price["text"]).replace("**", ""), 80), sources=cite(raw_price)
        )

    match = raw.get("match") if raw.get("match") in ("high", "medium", "low") else "medium"
    summary = clean_marks(short(str(raw.get("summary") or ""), 600))
    if not any(sections.values()):
        summary = summary or "We could not find much about this place on the web."
    return DeepDiveReport(
        restaurant_id=restaurant.id,
        name=restaurant.name,
        summary=summary,
        match=match,
        match_note=short(str(raw.get("match_note") or "").replace("**", ""), 300),
        must_try=tags("must_try", "name", 4),
        best_for=tags("best_for", "tag", 4, BEST_FOR),
        red_flags=tags("red_flags", "label", 3),
        tone=tone,
        web_price=web_price,
        searches=[s for s in searches if s][:10],
        sources=sources,
        created_at=datetime.now(UTC),
        **sections,
    )


def short(text: str, limit: int) -> str:
    """Cut long text at the end of a sentence (or a word), never in the middle of a word."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = cut.rfind(". ")
    if end > limit // 2:
        return cut[: end + 1]
    return cut[: cut.rfind(" ")].rstrip(",;:") + "..."


def _mock(db: Session, job: Job, restaurant: Restaurant) -> DeepDiveReport:
    """A demo report from our own data, with fake progress. No web search, no cost."""
    street = (restaurant.address or "Brooklyn").split(",")[0]
    queries = [f"{restaurant.name} {street} reviews", f"{restaurant.name} Brooklyn menu"]
    sources: list[DeepDiveSource] = []
    if restaurant.website:
        site = site_of(restaurant.website)
        sources.append(
            DeepDiveSource(
                number=1,
                title=f"{restaurant.name} (official website)",
                url=restaurant.website,
                site=site,
                kind="official",
            )
        )
    for query in queries:
        time.sleep(0.5)
        job.add("search", {"query": query})
        time.sleep(0.4)
        job.add(
            "sources", {"items": [s.model_dump(include={"title", "url", "site"}) for s in sources]}
        )
    job.add("stage", {"stage": "writing"})
    reviews = review_crud.list_for_restaurant(db, restaurant.id, limit=3)
    cite = [1] if sources else []
    cuisine = ", ".join(restaurant.categories or []) or "food"
    return DeepDiveReport(
        restaurant_id=restaurant.id,
        name=restaurant.name,
        summary=(
            f"**Demo report** (AI_MODE=mock): no web search was made. In live mode the AI "
            f"searches the web for {restaurant.name} and cites every source."
        ),
        known_for=[DeepDivePoint(text=f"Serves **{cuisine}**.", sources=cite)],
        praise=[
            DeepDivePoint(text=f'A DineWise user wrote: "{r.text[:90]}"', sources=cite)
            for r in reviews
            if r.rating >= 4
        ][:2],
        complaints=[
            DeepDivePoint(text=f'A DineWise user wrote: "{r.text[:90]}"', sources=cite)
            for r in reviews
            if r.rating <= 3
        ][:2],
        tips=[DeepDivePoint(text="Check the **opening hours** before you go.", sources=cite)],
        must_try=[DeepDiveTag(label=f"{cuisine.split(',')[0]} (demo)", sources=cite)],
        best_for=[DeepDiveTag(label="Quick lunch", sources=cite)],
        red_flags=[DeepDiveTag(label="Demo data only", sources=cite)],
        tone=DeepDiveTone(level="mixed", why="Demo report: no web pages were read.", sources=cite),
        match="medium",
        match_note="Demo data from DineWise only.",
        searches=queries,
        sources=sources,
        created_at=datetime.now(UTC),
        is_mock=True,
    )
