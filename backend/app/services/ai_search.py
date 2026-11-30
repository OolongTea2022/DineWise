"""AI search ("Ask DineWise"): the user writes what they want, we answer with real places.

How one question works (the page shows each step as it happens):
1. Understand: Claude turns the message into filters (cuisine, price, walking time, ...).
   It starts from the last turn's filters, so "cheaper" or "open now" changes them.
2. Search: our own code finds matching restaurants in the database and ranks them.
   If there are too few, it relaxes some limits and says so.
3. Pick: Claude chooses the best 3-5 of those real places and writes one reason for each.
   Review quotes are copied from our database by id; Claude never writes them.

Claude only ever sees our own data (never Google's) and can only pick ids we gave it.
AI_MODE=mock uses simple word rules and fixed sentences instead of Claude (no cost).
If Claude fails or a limit is reached, we fall back to the same rules.
"""

import json
import logging
import re
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.crud import ai_usage as ai_usage_crud
from app.crud import promotion as promotion_crud
from app.crud import restaurant as restaurant_crud
from app.crud import review as review_crud
from app.db.session import SessionLocal
from app.models.restaurant import Restaurant
from app.models.user import User
from app.schemas.ai import (
    AskFilters,
    AskPick,
    AskQuote,
    AskRequest,
    AskResult,
    AskStatus,
    Chip,
    MapPin,
    Origin,
    SavedTurn,
)
from app.services import ai_conversations, google_cache, walking
from app.services.ai_client import AiError, call_tool
from app.services.errors import InvalidInputError, LimitReachedError
from app.services.location import calculate_distance
from app.services.opening_hours import is_open, next_change
from app.services.restaurant_service import to_dict, to_summary

log = logging.getLogger(__name__)

NEW_YORK = ZoneInfo("America/New_York")
MAX_CANDIDATES = 12
MAX_PICKS = 5
FEATURES = ["vegetarian", "vegan", "outdoor_seating", "takeout", "delivery", "wheelchair", "wifi"]
FEATURE_LABELS = {
    "vegetarian": "Vegetarian",
    "vegan": "Vegan",
    "outdoor_seating": "Outdoor seating",
    "takeout": "Takeout",
    "delivery": "Delivery",
    "wheelchair": "Wheelchair access",
    "wifi": "Wi-Fi",
}
PRICE_SIGNS = {1: "$", 2: "$$", 3: "$$$", 4: "$$$$"}
# The same scale as restaurant_service.price_from_amount() (price per person).
PRICE_LIMITS = {1: "up to $15", 2: "up to $30", 3: "up to $60", 4: "any price"}


# ---------- Limits ----------


def today_in_new_york() -> datetime:
    return datetime.now(NEW_YORK)


def status(db: Session, user: User) -> AskStatus:
    settings = get_settings()
    used = ai_usage_crud.get_count(db, user.id, today_in_new_york().date())
    return AskStatus(
        mode=settings.AI_MODE, used_today=used, daily_limit=settings.AI_USER_DAILY_LIMIT
    )


def start(db: Session, user: User, body: AskRequest) -> None:
    """Check the request and count it. Raises before the answer starts streaming."""
    settings = get_settings()
    if settings.AI_MODE == "off":
        raise InvalidInputError("AI search is turned off")
    if not body.message.strip() and body.edited_filters is None:
        raise InvalidInputError("Please write what you are looking for")
    day = today_in_new_york().date()
    if not ai_usage_crud.try_use(db, user.id, day, settings.AI_USER_DAILY_LIMIT):
        raise LimitReachedError(
            f"You used all {settings.AI_USER_DAILY_LIMIT} AI questions for today. "
            "Try again tomorrow, or use the normal search."
        )


# ---------- The answer stream ----------


def event(name: str, data: Any) -> str:
    """One Server-Sent Event."""
    if hasattr(data, "model_dump"):
        data = data.model_dump(mode="json")
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def ask_stream(user_id: int, body: AskRequest) -> Iterator[str]:
    """The whole answer as events: stage, filters, candidates, result (or error).

    It opens its own database session, because the answer is sent after the
    request's normal session is closed.
    """
    with SessionLocal() as db:
        try:
            yield from _answer(db, user_id, body)
        except Exception:
            log.exception("AI search failed")
            yield event("error", {"message": "Something went wrong. Please try again."})


def _answer(db: Session, user_id: int, body: AskRequest) -> Iterator[str]:
    settings = get_settings()
    live = settings.AI_MODE == "live"
    restaurants = list(restaurant_crud.list_all(db))
    by_id = {r.id: r for r in restaurants}
    cuisines = sorted({c for r in restaurants for c in (r.categories or [])})
    fallback = False

    # 1. Understand
    yield event("stage", {"stage": "understanding"})
    base = body.filters or AskFilters()
    later_add: list[str] = []
    later_remove: list[str] = []
    exclude: list[str] = []
    if body.edited_filters is not None:
        filters = body.edited_filters
        understood = "Updated your filters."
    elif live:
        try:
            parsed = understand(db, body, base, cuisines, by_id, taste(db, user_id))
            filters = parsed["filters"]
            understood = parsed["understood"]
            later_add, later_remove = parsed["later_add"], parsed["later_remove"]
            exclude = parsed["exclude"]
        except AiError as error:
            log.warning("AI understand step failed: %s", error)
            fallback = True
            filters = rule_filters(body.message, base, cuisines)
            understood = "Showing simple results (the AI is not available right now)."
    else:
        filters = rule_filters(body.message, base, cuisines)
        understood = "Mock mode: simple word rules, no AI call."
    yield event(
        "filters",
        {
            "filters": filters.model_dump(mode="json"),
            "chips": [c.model_dump() for c in chips(filters)],
            "understood": understood,
        },
    )

    # 2. Search
    yield event("stage", {"stage": "searching"})
    origin = walking.TANDON
    if body.lat is not None and body.lon is not None:
        origin = (body.lat, body.lon)
    origin_label = body.origin_label.strip() or (
        "NYU Tandon" if walking.is_tandon(origin) else "Your start point"
    )
    now = today_in_new_york()
    found, notice = find_candidates(restaurants, filters, origin, now, set(exclude))
    add_routes(found, origin)
    yield event(
        "candidates",
        {"count": len(found), "places": [pin(c["restaurant"]).model_dump() for c in found]},
    )

    # 3. Pick and explain
    yield event("stage", {"stage": "picking"})
    deals = current_deals(db, [c["restaurant"].id for c in found])
    snippets = {c["restaurant"].id: review_snippets(db, c["restaurant"].id) for c in found}
    request_text = body.message.strip() or understood
    picked: dict[str, Any] | None = None
    if live and not fallback and found:
        try:
            picked = pick(db, request_text, filters, found, deals, snippets, origin_label)
        except AiError as error:
            log.warning("AI pick step failed: %s", error)
            fallback = True
    if picked is None:
        picked = rule_picks(found, deals)

    later_ids = [i for i in dict.fromkeys(body.later_ids + later_add) if i not in later_remove]
    result = build_result(
        db,
        picked=picked,
        found=found,
        deals=deals,
        snippets=snippets,
        previous_ids=body.previous_ids,
        later_ids=later_ids,
        later_add=later_add,
        later_remove=later_remove,
        by_id=by_id,
        notice=notice,
        is_mock=not live,
        fallback=fallback,
        user_id=user_id,
        now=now,
    )
    result.origin = Origin(latitude=origin[0], longitude=origin[1], label=origin_label)
    result.conversation_id = ai_conversations.save_turn(
        db,
        user_id,
        body.conversation_id,
        SavedTurn(
            message=body.message.strip() or body.label.strip(),
            understood=understood,
            filters=filters,
            chips=chips(filters),
            result=result,
            asked_at=datetime.now(UTC),
        ),
    )
    yield event("result", result)


# ---------- Step 1: understand ----------


def taste(db: Session, user_id: int) -> list[str]:
    """The user's favorite cuisines, from places they saved or reviewed."""
    ids = list(promotion_crud.saved_times(db, user_id)) + list(
        promotion_crud.reviewed_times(db, user_id)
    )
    counts = Counter(c for r in restaurant_crud.get_many(db, ids) for c in (r.categories or []))
    return [name for name, _ in counts.most_common(3)]


UNDERSTAND_SYSTEM = """You help students near NYU Tandon (Downtown Brooklyn) find restaurants.
Turn the user's latest message into search filters by calling set_search.
Rules:
- Start from the current filters and change only what the message asks to change
  ("cheaper", "closer", "open now", "no, Thai instead"). If the message is a new, unrelated
  request, start fresh.
- Use only cuisine names from the given list. Pick all that fit ("noodles" -> Ramen, Chinese, ...).
  Leave cuisines empty if the user did not ask for a kind of food.
- Diet needs ("one of us is vegetarian", "vegan options") go in features, not in cuisines.
  Use the Vegetarian or Vegan cuisine only if they ask for a vegetarian or vegan restaurant.
- Price levels: 1 = $ (up to $15 per person), 2 = $$ (up to $30), 3 = $$$ (up to $60), 4 = $$$$.
  "cheap" usually means 2 or less.
- Walking time: "near" or "close" = about 10 minutes, "very close" = 5.
- Set name only if the user names a specific restaurant.
- later_add: ids from the lists below that the user wants to keep for later.
  later_remove: ids they want off the "maybe later" list. exclude_ids: places they reject.
- If they say "like what I usually like", use their taste.
- understood: one short sentence in English saying what you will look for.
- Always write in English, even if the user writes in another language."""


def understand_tool(cuisines: list[str]) -> dict[str, Any]:
    return {
        "name": "set_search",
        "description": "Set the restaurant search filters for the user's request.",
        "input_schema": {
            "type": "object",
            "properties": {
                "cuisines": {"type": "array", "items": {"type": "string", "enum": cuisines}},
                "max_price": {"type": ["integer", "null"], "minimum": 1, "maximum": 4},
                "min_rating": {"type": ["number", "null"], "minimum": 0, "maximum": 5},
                "max_walk_minutes": {"type": ["integer", "null"], "minimum": 1, "maximum": 120},
                "features": {"type": "array", "items": {"type": "string", "enum": FEATURES}},
                "open_now": {"type": "boolean"},
                "name": {"type": "string"},
                "party_size": {"type": ["integer", "null"], "minimum": 1, "maximum": 50},
                "later_add": {"type": "array", "items": {"type": "string"}},
                "later_remove": {"type": "array", "items": {"type": "string"}},
                "exclude_ids": {"type": "array", "items": {"type": "string"}},
                "understood": {"type": "string"},
            },
            "required": ["cuisines", "features", "open_now", "understood"],
        },
    }


def understand(
    db: Session,
    body: AskRequest,
    base: AskFilters,
    cuisines: list[str],
    by_id: dict[str, Restaurant],
    user_taste: list[str],
) -> dict[str, Any]:
    def named(ids: list[str]) -> list[dict[str, str]]:
        return [{"id": i, "name": by_id[i].name} for i in ids if i in by_id]

    history = "\n".join(f"{t.role.title()}: {t.text}" for t in body.history[-6:]) or "(none)"
    context = {
        "cuisines": cuisines,
        "current_filters": base.model_dump(mode="json"),
        "last_results": named(body.previous_ids),
        "maybe_later": named(body.later_ids),
        "taste": user_taste,
    }
    content = (
        f"Context:\n{json.dumps(context, ensure_ascii=False)}\n\n"
        f"Conversation so far:\n{history}\n\nLatest message: {body.message}"
    )
    data = call_tool(
        db,
        system=UNDERSTAND_SYSTEM,
        messages=[{"role": "user", "content": content}],
        tool=understand_tool(cuisines),
        max_tokens=600,
    )
    known = set(by_id)
    filters = AskFilters(
        cuisines=[c for c in data.get("cuisines") or [] if c in cuisines],
        max_price=data.get("max_price"),
        min_rating=data.get("min_rating"),
        max_walk_minutes=data.get("max_walk_minutes"),
        features=[f for f in data.get("features") or [] if f in FEATURES],
        open_now=bool(data.get("open_now")),
        name=(data.get("name") or "").strip()[:60],
        party_size=data.get("party_size"),
    )
    return {
        "filters": filters,
        "understood": (data.get("understood") or "").strip()[:200] or "Here is what I found.",
        "later_add": [i for i in data.get("later_add") or [] if i in known],
        "later_remove": [i for i in data.get("later_remove") or [] if i in known],
        "exclude": [i for i in data.get("exclude_ids") or [] if i in known],
    }


# Words for mock mode and for the fallback when Claude is not available.
CUISINE_WORDS = {
    "Chinese": ["chinese", "dumpling"],
    "Japanese": ["japanese"],
    "Sushi": ["sushi"],
    "Ramen": ["ramen", "noodle"],
    "Pizza": ["pizza"],
    "Burgers": ["burger"],
    "Coffee & Tea": ["coffee", "cafe", "café", "tea"],
    "Thai": ["thai"],
    "Korean": ["korean"],
    "Mexican": ["mexican"],
    "Tacos": ["taco"],
    "Italian": ["italian", "pasta"],
    "Indian": ["indian", "curry"],
    "Desserts": ["dessert", "sweet"],
    "Bakery": ["bakery", "bread"],
    "Sandwiches": ["sandwich"],
    "Salads": ["salad"],
    "Middle Eastern": ["middle eastern", "falafel", "halal"],
    "Mediterranean": ["mediterranean"],
    "Seafood": ["seafood"],
    "American": ["american"],
    "Bagels": ["bagel"],
}
FEATURE_WORDS = {
    "vegetarian": ["vegetarian", "veggie"],
    "vegan": ["vegan"],
    "outdoor_seating": ["outdoor", "outside"],
    "takeout": ["takeout", "take out", "to go"],
    "delivery": ["delivery", "deliver"],
    "wheelchair": ["wheelchair", "accessible"],
    "wifi": ["wifi", "wi-fi", "study", "laptop"],
}


def rule_filters(message: str, base: AskFilters, cuisines: list[str]) -> AskFilters:
    """Simple word rules. Used in mock mode and when Claude is not available."""
    text = message.casefold()
    filters = base.model_copy(deep=True)

    found = [
        c for c, words in CUISINE_WORDS.items() if c in cuisines and any(w in text for w in words)
    ]
    found += [c for c in cuisines if c.casefold() in text and c not in found]
    if found:
        filters.cuisines = found
    for feature, words in FEATURE_WORDS.items():
        if any(w in text for w in words) and feature not in filters.features:
            filters.features.append(feature)

    if any(w in text for w in ["cheaper", "less expensive"]):
        filters.max_price = max(1, (filters.max_price or 3) - 1)
    elif any(w in text for w in ["cheap", "budget", "affordable"]):
        filters.max_price = 2

    minutes = re.search(r"(\d+)\s*(?:min|minute)", text)
    if minutes:
        filters.max_walk_minutes = max(1, min(120, int(minutes.group(1))))
    elif any(w in text for w in ["closer"]):
        filters.max_walk_minutes = max(3, (filters.max_walk_minutes or 12) - 5)
    elif any(w in text for w in ["near", "close", "nearby"]):
        filters.max_walk_minutes = filters.max_walk_minutes or 10

    if any(w in text for w in ["open now", "right now"]):
        filters.open_now = True
    if any(w in text for w in ["good", "best", "top", "highly rated"]):
        filters.min_rating = filters.min_rating or 4.0
    party = re.search(r"(\d+)\s*(?:people|persons|ppl)", text)
    if party:
        filters.party_size = int(party.group(1))
    return filters


def chips(filters: AskFilters) -> list[Chip]:
    """Short labels for the filters. The key tells the page which filter to remove."""
    result = [Chip(key=f"cuisine:{c}", label=c) for c in filters.cuisines]
    if filters.max_price:
        signs, limit = PRICE_SIGNS[filters.max_price], PRICE_LIMITS[filters.max_price]
        result.append(Chip(key="price", label=f"{signs} or less ({limit})"))
    if filters.min_rating:
        result.append(Chip(key="rating", label=f"{filters.min_rating:g}★ and up"))
    if filters.max_walk_minutes:
        result.append(Chip(key="walk", label=f"≤ {filters.max_walk_minutes} min walk"))
    result += [Chip(key=f"feature:{f}", label=FEATURE_LABELS[f]) for f in filters.features]
    if filters.open_now:
        result.append(Chip(key="open", label="Open now"))
    if filters.name:
        result.append(Chip(key="name", label=f'"{filters.name}"'))
    if filters.party_size:
        result.append(Chip(key="party", label=f"{filters.party_size} people"))
    return result


# ---------- Step 2: search our database ----------


def walk_minutes(restaurant: Restaurant, origin: tuple[float, float]) -> tuple[float, int]:
    """Straight-line km, and walking minutes (real from Tandon, estimated from elsewhere)."""
    km = calculate_distance(origin[0], origin[1], restaurant.latitude, restaurant.longitude)
    route = walking.quick_minutes(origin, restaurant.id, restaurant.latitude, restaurant.longitude)
    return km, route.minutes


def add_routes(found: list[dict[str, Any]], origin: tuple[float, float]) -> None:
    """Real street routes for the candidates, so the AI and the cards use the same minutes."""
    routes = walking.routes(
        origin,
        [(r["restaurant"].id, r["restaurant"].latitude, r["restaurant"].longitude) for r in found],
    )
    for row in found:
        route = routes[row["restaurant"].id]
        row["route"] = route
        row["walk"] = route.minutes


def clock(when: datetime) -> str:
    """7:05 PM"""
    return when.strftime("%I:%M %p").lstrip("0")


def hours_note(spec: str | None, arrive: datetime) -> str | None:
    """What the hours mean for someone who arrives at `arrive`."""
    change = next_change(spec, arrive)
    if change is None:
        return None
    is_open_then, at = change
    if is_open_then:
        left = int((at - arrive).total_seconds() // 60)
        if left >= 24 * 60:
            return "Open 24 hours"
        if left < 45:
            return f"Closes at {clock(at)}, {left} min after you arrive"
        return f"Open until {clock(at)}"
    day = (
        ""
        if at.date() == arrive.date()
        else ("tomorrow " if (at.date() - arrive.date()).days == 1 else at.strftime("%a "))
    )
    return f"Closed when you arrive · opens {day}{clock(at)}"


def has_features(restaurant: Restaurant, features: list[str]) -> bool:
    have = set(restaurant.features or [])
    categories = {c.casefold() for c in restaurant.categories or []}
    if "vegan" in have or "vegan" in categories:
        have.update({"vegan", "vegetarian"})
    if "vegetarian" in categories:
        have.add("vegetarian")
    return all(f in have for f in features)


def find_candidates(
    restaurants: list[Restaurant],
    filters: AskFilters,
    origin: tuple[float, float],
    now: datetime,
    exclude: set[str],
) -> tuple[list[dict[str, Any]], str | None]:
    """Matching places, best first, plus a note if we had to relax some limits."""
    wanted = {c.casefold() for c in filters.cuisines}
    rows = []
    for restaurant in restaurants:
        if restaurant.id in exclude:
            continue
        km, minutes = walk_minutes(restaurant, origin)
        data = to_dict(restaurant)
        rows.append(
            {
                "restaurant": restaurant,
                "data": data,
                "km": km,
                "walk": minutes,
                "open": is_open(restaurant.opening_hours, now),
            }
        )

    def matches(
        row: dict[str, Any],
        *,
        rating: bool,
        walk_factor: float,
        unknown_hours: bool,
        features: bool,
    ) -> bool:
        data, restaurant = row["data"], row["restaurant"]
        if wanted and not wanted & {c.casefold() for c in data["categories"]}:
            return False
        if filters.name and filters.name.casefold() not in data["name"].casefold():
            return False
        if filters.max_price and (data["price_level"] or 9) > filters.max_price:
            return False
        if rating and filters.min_rating and (data["rating"] or 0) < filters.min_rating:
            return False
        if filters.max_walk_minutes and row["walk"] > filters.max_walk_minutes * walk_factor:
            return False
        if features and filters.features and not has_features(restaurant, filters.features):
            return False
        if filters.open_now and row["open"] is not True:
            if not (unknown_hours and row["open"] is None):
                return False
        return True

    # Try the exact request first, then relax step by step if we find fewer than 3.
    # Our feature data (from OpenStreetMap) is thin, so features are the last thing we relax.
    steps = [
        (True, 1.0, False, True, None),
        (False, 1.0, False, True, "rating"),
        (False, 1.5, False, True, "walk"),
        (False, 1.5, True, True, "hours"),
        (False, 1.5, True, False, "features"),
    ]
    notes: list[str] = []
    matched: list[dict[str, Any]] = []
    for rating, walk_factor, unknown_hours, features, note in steps:
        # Only note the limits the user really set.
        if note == "rating" and filters.min_rating:
            notes.append(note)
        if note == "walk" and filters.max_walk_minutes:
            notes.append(note)
        if note == "hours" and filters.open_now:
            notes.append(note)
        if note == "features" and filters.features:
            notes.append(note)
        matched = [
            r
            for r in rows
            if matches(
                r,
                rating=rating,
                walk_factor=walk_factor,
                unknown_hours=unknown_hours,
                features=features,
            )
        ]
        if len(matched) >= 3:
            break

    def score(row: dict[str, Any]) -> float:
        data = row["data"]
        value = (data["rating"] or 3.5) + min(data["review_count"] or 0, 8) * 0.03
        value -= row["walk"] * 0.02
        if row["open"] is True:
            value += 0.1
        if filters.features and has_features(row["restaurant"], filters.features):
            value += 0.5  # places that surely meet the diet or feature need come first
        return value

    matched.sort(key=score, reverse=True)
    for row in matched:
        row["data"]["distance_km"] = row["km"]
    return matched[:MAX_CANDIDATES], relax_notice(notes, bool(matched))


RELAX_TEXT = {
    "rating": "lowered the rating limit",
    "walk": "allowed a longer walk",
    "hours": "included places whose hours we do not know",
    "features": "included places that may not list your diet or feature needs",
}


def relax_notice(notes: list[str], found_any: bool) -> str | None:
    if not found_any:
        return "No place matched all of that. Try removing a filter."
    if not notes:
        return None
    return "Only a few places matched, so we " + ", ".join(RELAX_TEXT[n] for n in notes) + "."


def pin(restaurant: Restaurant) -> MapPin:
    return MapPin(
        id=restaurant.id,
        name=restaurant.name,
        latitude=restaurant.latitude,
        longitude=restaurant.longitude,
    )


def current_deals(db: Session, ids: list[str]) -> dict[str, str]:
    now = datetime.now(UTC)
    deals: dict[str, str] = {}
    for promotion in promotion_crud.list_current(db, ids, now, now + timedelta(days=14)):
        deals.setdefault(promotion.restaurant_id, promotion.title)
    return deals


def review_snippets(db: Session, restaurant_id: str) -> list[dict[str, Any]]:
    return [
        {
            "review_id": r.id,
            "rating": r.rating,
            "text": r.text[:220],
            "author": r.user.display_name,
        }
        for r in review_crud.list_for_restaurant(db, restaurant_id, limit=4)
    ]


# ---------- Step 3: pick and explain ----------


PICK_SYSTEM = """You write the answer for DineWise's AI search.
You get the user's request and up to 12 real restaurants from our database. Call present_picks.
Rules:
- Choose the best 3 to 5 places for the request, best first. Use only the ids given.
- Use only the facts given. Never invent dishes, prices, hours, or what reviews say.
- open_now is missing when we do not know the hours. Then do not mention hours,
  opening times or "unknown" at all.
- reason: one short sentence (at most 25 words) in English that links the facts
  to the request, like walking time, price, rating, open now, a deal, or what a review says.
- quote_review_id: the id of one listed review of that place that supports the pick, or null.
- intro: one or two friendly sentences in English: how many good places you found
  and the main thing they have in common. Do not list the places.
- tip: one short practical tip from the facts (like a current deal), or an empty string.
- Write intro, reasons and tip in English only, even if the request is in another language."""

PICK_TOOL = {
    "name": "present_picks",
    "description": "Show the chosen restaurants to the user.",
    "input_schema": {
        "type": "object",
        "properties": {
            "intro": {"type": "string"},
            "picks": {
                "type": "array",
                "maxItems": MAX_PICKS,
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "reason": {"type": "string"},
                        "quote_review_id": {"type": ["integer", "null"]},
                    },
                    "required": ["id", "reason"],
                },
            },
            "tip": {"type": "string"},
        },
        "required": ["intro", "picks"],
    },
}


def pick(
    db: Session,
    request_text: str,
    filters: AskFilters,
    found: list[dict[str, Any]],
    deals: dict[str, str],
    snippets: dict[str, list[dict[str, Any]]],
    start: str = "NYU Tandon",
) -> dict[str, Any]:
    places = []
    for row in found:
        data, restaurant = row["data"], row["restaurant"]
        places.append(
            {
                "id": restaurant.id,
                "name": data["name"],
                "cuisine": data["categories"],
                "price": data["price"],
                "price_per_person_usd": data["price_per_person"],
                "rating": data["rating"],
                "review_count": data["review_count"],
                "walk_minutes": row["walk"],
                **({"open_now": row["open"]} if row["open"] is not None else {}),
                "features": restaurant.features or [],
                "deal": deals.get(restaurant.id),
                "health_grade": data["health_grade"],
                "reviews": [
                    {"review_id": s["review_id"], "rating": s["rating"], "text": s["text"]}
                    for s in snippets.get(restaurant.id, [])
                ],
            }
        )
    content = (
        f"Request (answer in English): {request_text}\n"
        f"Filters used: {json.dumps(filters.model_dump(mode='json'), ensure_ascii=False)}\n"
        f"Walking times are from: {start}\n"
        f"Places:\n{json.dumps(places, ensure_ascii=False)}"
    )
    return call_tool(
        db,
        system=PICK_SYSTEM,
        messages=[{"role": "user", "content": content}],
        tool=PICK_TOOL,
        max_tokens=900,
    )


def rule_picks(found: list[dict[str, Any]], deals: dict[str, str]) -> dict[str, Any]:
    """Fixed sentences from the facts. Used in mock mode and when Claude is not available."""
    picks = []
    for row in found[:4]:
        data = row["data"]
        parts = [", ".join(data["categories"][:2]) or "Restaurant"]
        if data["rating"]:
            parts.append(f"{data['rating']}★")
        parts.append(f"{row['walk']} min walk")
        if row["open"] is True:
            parts.append("open now")
        if row["restaurant"].id in deals:
            parts.append(f"deal: {deals[row['restaurant'].id]}")
        picks.append(
            {"id": row["restaurant"].id, "reason": " · ".join(parts), "quote_review_id": None}
        )
    if found:
        intro = f"I found {len(found)} places that match. Here are the best ones."
    else:
        intro = "I could not find a match."
    return {"intro": intro, "picks": picks, "tip": ""}


def cached_photo(db: Session, restaurant: Restaurant) -> str | None:
    """A Google photo the cache already has. Never makes a Google call."""
    if not google_cache.is_on() or not restaurant.google_place_id:
        return None
    details = google_cache.read(db, restaurant.google_place_id)
    if details is None or not details.photos:
        return None
    return details.photos[0].url


def build_result(
    db: Session,
    *,
    picked: dict[str, Any],
    found: list[dict[str, Any]],
    deals: dict[str, str],
    snippets: dict[str, list[dict[str, Any]]],
    previous_ids: list[str],
    later_ids: list[str],
    later_add: list[str],
    later_remove: list[str],
    by_id: dict[str, Restaurant],
    notice: str | None,
    is_mock: bool,
    fallback: bool,
    user_id: int,
    now: datetime | None = None,
) -> AskResult:
    now = now or today_in_new_york()
    rows = {row["restaurant"].id: row for row in found}
    picks: list[AskPick] = []
    for item in picked.get("picks") or []:
        row = rows.get(item.get("id"))
        if row is None or any(p.restaurant.id == row["restaurant"].id for p in picks):
            continue  # Claude can only pick places we gave it, each once
        restaurant = row["restaurant"]
        route = row.get("route")
        arrive = now + timedelta(minutes=row["walk"])
        quote = None
        for snippet in snippets.get(restaurant.id, []):
            if snippet["review_id"] == item.get("quote_review_id"):
                quote = AskQuote(
                    review_id=snippet["review_id"],
                    text=snippet["text"],
                    author=snippet["author"],
                    rating=snippet["rating"],
                )
        picks.append(
            AskPick(
                restaurant=to_summary(row["data"]),
                reason=str(item.get("reason") or "")[:300],
                is_top=not picks,
                is_new=restaurant.id not in previous_ids,
                walk_minutes=row["walk"],
                open_now=row["open"],
                deal=deals.get(restaurant.id),
                photo_url=cached_photo(db, restaurant),
                quote=quote,
                walk_meters=route.meters if route else None,
                route=[[round(a, 5), round(b, 5)] for a, b in route.path]
                if route and route.path
                else None,
                route_exact=bool(route and route.exact),
                arrive_at=clock(arrive),
                hours_note=hours_note(restaurant.opening_hours, arrive),
            )
        )
        if len(picks) == MAX_PICKS:
            break

    picked_ids = {p.restaurant.id for p in picks}
    settings = get_settings()
    return AskResult(
        intro=str(picked.get("intro") or "")[:400],
        picks=picks,
        dropped=[pin(by_id[i]) for i in previous_ids if i in by_id and i not in picked_ids],
        later_add=later_add,
        later_remove=later_remove,
        later=[pin(by_id[i]) for i in later_ids if i in by_id],
        tip=(str(picked.get("tip") or "").strip()[:200] or None),
        notice=notice,
        is_mock=is_mock,
        fallback=fallback,
        used_today=ai_usage_crud.get_count(db, user_id, today_in_new_york().date()),
        daily_limit=settings.AI_USER_DAILY_LIMIT,
    )
