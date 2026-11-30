"""Deep dive: the AI searches the web about one restaurant and writes a short report.

This is our one real "agent" feature: Claude decides by itself what to search for and
how many times (at most AI_DEEP_DIVE_MAX_SEARCHES), reads the results, and then calls
our write_report tool. The page shows each search as it happens.

Trust rules (checked by our code, not left to the AI):
- Every point in the report must cite at least one web page that really came back from
  a search in this deep dive. Points with no such source are dropped.
- Claude gets only our own data about the place (name, address, cuisine, website),
  never Google's.

Reports are saved for AI_DEEP_DIVE_CACHE_DAYS, so opening the same place again is free.
AI_MODE=mock makes a demo report from our own data, without any web search.
"""

import json
import logging
import queue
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
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.ai import (
    DeepDivePoint,
    DeepDiveReport,
    DeepDiveRequest,
    DeepDiveSource,
    DeepDiveStatus,
)
from app.services.ai_client import AiError, research
from app.services.ai_search import event, today_in_new_york
from app.services.errors import InvalidInputError, LimitReachedError, NotFoundError

log = logging.getLogger(__name__)

KIND = "deep_dive"
SECTIONS = ["known_for", "praise", "complaints", "tips", "buzz"]
MAX_POINTS = 4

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
- Each point lists the URLs of the search results that support it. Use only URLs that
  your searches returned. A point without a URL will be removed.
- Up to {max_points} points per section. Leave a section empty if you found nothing.
- Never invent facts. If you found little, say so in the summary.
- match: "high" if the pages are clearly about this location, "medium" if partly
  (for example only about the chain), "low" if you are not sure."""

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
            **{
                section: {
                    "type": "array",
                    "maxItems": MAX_POINTS,
                    "description": description,
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "urls": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["text", "urls"],
                    },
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


# ---------- Limits and saved reports ----------


def status(db: Session, user: User) -> DeepDiveStatus:
    settings = get_settings()
    used = ai_usage_crud.get_count(db, user.id, today_in_new_york().date(), KIND)
    return DeepDiveStatus(
        mode=settings.AI_MODE, used_today=used, daily_limit=settings.AI_DEEP_DIVE_DAILY_LIMIT
    )


def saved_report(db: Session, restaurant_id: str) -> DeepDiveReport | None:
    settings = get_settings()
    row = deep_dive_crud.get(db, restaurant_id)
    if row is None:
        return None
    if row.created_at < datetime.now(UTC) - timedelta(days=settings.AI_DEEP_DIVE_CACHE_DAYS):
        return None
    report = DeepDiveReport.model_validate(row.report)
    report.from_cache = True
    return report


def start(db: Session, user: User, body: DeepDiveRequest) -> DeepDiveReport | None:
    """Check the request. Returns a saved report (free), or counts one use and returns None."""
    settings = get_settings()
    if settings.AI_MODE == "off":
        raise InvalidInputError("AI features are turned off")
    if restaurant_crud.get(db, body.restaurant_id) is None:
        raise NotFoundError("Restaurant not found")
    if not body.refresh:
        report = saved_report(db, body.restaurant_id)
        if report is not None:
            return report
    day = today_in_new_york().date()
    if not ai_usage_crud.try_use(db, user.id, day, settings.AI_DEEP_DIVE_DAILY_LIMIT, KIND):
        raise LimitReachedError(
            f"You used all {settings.AI_DEEP_DIVE_DAILY_LIMIT} deep dives for today. "
            "Saved reports still open for free."
        )
    return None


# ---------- The research stream ----------


def site_of(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host.removeprefix("www.") or url


def dive_stream(user_id: int, restaurant_id: str, saved: DeepDiveReport | None) -> Iterator[str]:
    """Events: stage, search (a query), sources (results found), result (or error)."""
    if saved is not None:
        yield event("result", saved)
        return
    with SessionLocal() as db:
        restaurant = restaurant_crud.get(db, restaurant_id)
        if restaurant is None:
            yield event("error", {"message": "Restaurant not found."})
            return
        try:
            if get_settings().AI_MODE == "live":
                yield from _live(db, user_id, restaurant)
            else:
                yield from _mock(db, restaurant)
        except Exception:
            log.exception("Deep dive failed")
            ai_usage_crud.give_back(db, user_id, today_in_new_york().date(), KIND)
            yield event("error", {"message": "Something went wrong. Please try again."})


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


def _live(db: Session, user_id: int, restaurant: Restaurant) -> Iterator[str]:
    settings = get_settings()
    updates: queue.Queue[tuple[str, Any]] = queue.Queue()
    searches: list[str] = []
    outcome: dict[str, Any] = {}

    def on_search(query: str) -> None:
        searches.append(query)
        updates.put(("search", {"query": query}))

    def on_results(found: list[dict[str, str]]) -> None:
        updates.put(("sources", {"items": [{**f, "site": site_of(f["url"])} for f in found[:6]]}))

    def work() -> None:
        # The research runs in its own thread (with its own session) so we can send
        # progress events while it waits for Claude.
        with SessionLocal() as work_db:
            try:
                outcome["report"], outcome["results"] = research(
                    work_db,
                    system=SYSTEM.format(
                        max_searches=settings.AI_DEEP_DIVE_MAX_SEARCHES, max_points=MAX_POINTS
                    ),
                    prompt=f"Research this restaurant:\n{place_text(restaurant)}",
                    report_tool=REPORT_TOOL,
                    max_searches=settings.AI_DEEP_DIVE_MAX_SEARCHES,
                    on_search=on_search,
                    on_results=on_results,
                )
            except AiError as error:
                outcome["error"] = str(error)
            except Exception as error:  # never leave the page waiting
                log.exception("Deep dive research failed")
                outcome["error"] = str(error)
            finally:
                updates.put(("done", None))

    yield event("stage", {"stage": "searching"})
    threading.Thread(target=work, daemon=True).start()
    while True:
        name, data = updates.get()
        if name == "done":
            break
        yield event(name, data)

    if "error" in outcome:
        log.warning("Deep dive failed: %s", outcome["error"])
        ai_usage_crud.give_back(db, user_id, today_in_new_york().date(), KIND)
        message = "The web research is not available right now. Please try again later."
        if "limit" in outcome["error"]:
            message = "The site's monthly web search budget is used up."
        yield event("error", {"message": message})
        return

    yield event("stage", {"stage": "writing"})
    report = build_report(restaurant, outcome["report"], outcome["results"], searches)
    deep_dive_crud.save(db, restaurant.id, report.model_dump(mode="json"), report.created_at)
    yield event("result", report)


def build_report(
    restaurant: Restaurant,
    raw: dict[str, Any],
    results: list[dict[str, str]],
    searches: list[str],
) -> DeepDiveReport:
    """Keep only points backed by real search results, and number the sources."""
    seen = {}
    for item in results:
        seen.setdefault(item["url"].rstrip("/"), item)
    sources: list[DeepDiveSource] = []
    numbers: dict[str, int] = {}

    def number_for(url: str) -> int | None:
        key = str(url).strip().rstrip("/")
        if key not in seen:
            return None  # not from our searches: do not trust it
        if key not in numbers:
            numbers[key] = len(sources) + 1
            found = seen[key]
            sources.append(
                DeepDiveSource(
                    number=numbers[key],
                    title=str(found["title"])[:160],
                    url=found["url"],
                    site=site_of(found["url"]),
                )
            )
        return numbers[key]

    sections: dict[str, list[DeepDivePoint]] = {}
    for section in SECTIONS:
        points = []
        for item in (raw.get(section) or [])[:MAX_POINTS]:
            if not isinstance(item, dict) or not str(item.get("text") or "").strip():
                continue
            cited = [n for n in (number_for(u) for u in item.get("urls") or []) if n]
            if cited:
                points.append(
                    DeepDivePoint(text=str(item["text"]).strip()[:240], sources=sorted(set(cited)))
                )
        sections[section] = points

    match = raw.get("match") if raw.get("match") in ("high", "medium", "low") else "medium"
    summary = str(raw.get("summary") or "").strip()
    if not any(sections.values()):
        summary = summary or "We could not find much about this place on the web."
    return DeepDiveReport(
        restaurant_id=restaurant.id,
        name=restaurant.name,
        summary=short(summary, 600),
        match=match,
        match_note=short(str(raw.get("match_note") or ""), 300),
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


def _mock(db: Session, restaurant: Restaurant) -> Iterator[str]:
    """A demo report from our own data, with fake progress. No web search, no cost."""
    yield event("stage", {"stage": "searching"})
    street = (restaurant.address or "Brooklyn").split(",")[0]
    queries = [f"{restaurant.name} {street} reviews", f"{restaurant.name} Brooklyn menu"]
    sources: list[DeepDiveSource] = []
    if restaurant.website:
        sources.append(
            DeepDiveSource(
                number=1,
                title=f"{restaurant.name} (official website)",
                url=restaurant.website,
                site=site_of(restaurant.website),
            )
        )
    for query in queries:
        time.sleep(0.5)
        yield event("search", {"query": query})
        time.sleep(0.4)
        yield event(
            "sources", {"items": [s.model_dump(include={"title", "url", "site"}) for s in sources]}
        )
    yield event("stage", {"stage": "writing"})
    reviews = review_crud.list_for_restaurant(db, restaurant.id, limit=3)
    cite = [1] if sources else []
    cuisine = ", ".join(restaurant.categories or []) or "food"
    report = DeepDiveReport(
        restaurant_id=restaurant.id,
        name=restaurant.name,
        summary=(
            f"Demo report (AI_MODE=mock): no web search was made. In live mode the AI "
            f"searches the web for {restaurant.name} and cites every source."
        ),
        known_for=[DeepDivePoint(text=f"Serves {cuisine}.", sources=cite)],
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
        tips=[DeepDivePoint(text="Check the opening hours before you go.", sources=cite)],
        match="medium",
        match_note="Demo data from DineWise only.",
        searches=queries,
        sources=sources,
        created_at=datetime.now(UTC),
        is_mock=True,
    )
    yield event("result", report)
