"""The only place that calls the Claude API. Calls outside APIs live in services/ (AGENTS.md).

Every call is counted in the monthly api_usage counter ("ai_call"). When the counter
reaches AI_MONTHLY_LIMIT we stop calling, and the AI search falls back to simple rules.
"""

import logging
from collections.abc import Callable
from typing import Any

import anthropic
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.crud import api_usage as api_usage_crud
from app.services.google_places import current_month

log = logging.getLogger(__name__)

AI_CALL_KIND = "ai_call"
WEB_SEARCH_KIND = "web_search"


class AiError(Exception):
    """Claude could not be reached, returned an error, or the monthly limit is used up."""


def _client() -> anthropic.Anthropic:
    settings = get_settings()
    return anthropic.Anthropic(
        api_key=settings.ANTHROPIC_API_KEY, timeout=settings.AI_TIMEOUT_SECONDS, max_retries=1
    )


def _count_call(db: Session) -> None:
    settings = get_settings()
    if not settings.ANTHROPIC_API_KEY:
        raise AiError("ANTHROPIC_API_KEY is not set")
    if not api_usage_crud.try_use(db, AI_CALL_KIND, current_month(), settings.AI_MONTHLY_LIMIT):
        raise AiError("monthly AI limit reached")


def call_tool(
    db: Session,
    *,
    system: str,
    messages: list[dict[str, Any]],
    tool: dict[str, Any],
    max_tokens: int = 1000,
) -> dict[str, Any]:
    """Ask Claude to answer by "calling" one tool, and return the tool's input (a dict).

    Forcing a tool means the answer always has the JSON shape we described.
    """
    settings = get_settings()
    _count_call(db)
    try:
        response = _client().messages.create(
            model=settings.AI_MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            tools=[tool],
            tool_choice={"type": "tool", "name": tool["name"]},
        )
    except anthropic.APIError as error:
        raise AiError(str(error)) from error
    for block in response.content:
        if block.type == "tool_use":
            return dict(block.input)
    raise AiError("Claude did not use the tool")


def research(
    db: Session,
    *,
    system: str,
    prompt: str,
    report_tool: dict[str, Any],
    max_searches: int,
    on_search: Callable[[str], None],
    on_results: Callable[[list[dict[str, str]]], None],
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Let Claude search the web by itself, then answer by calling `report_tool`.

    This is a small agent: Claude decides what to search and how many times
    (at most `max_searches`). Anthropic runs the searches for us ("server tool").
    While it works we call on_search(query) and on_results([{url, title}]) so the
    page can show progress. Returns (the report tool's input, every result we saw).
    Searches cost extra ($10 per 1,000), so they have their own monthly limit.
    """
    settings = get_settings()
    month = current_month()
    used = api_usage_crud.get_count(db, WEB_SEARCH_KIND, month)
    if used + max_searches > settings.AI_WEB_SEARCH_MONTHLY_LIMIT:
        raise AiError("monthly web search limit reached")
    web_search = {
        "type": "web_search_20250305",
        "name": "web_search",
        "max_uses": max_searches,
        "user_location": {
            "type": "approximate",
            "city": "New York",
            "region": "New York",
            "country": "US",
            "timezone": "America/New_York",
        },
    }
    messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
    results: list[dict[str, str]] = []
    # Usually one round is enough. A long search can pause ("pause_turn"): we continue it.
    # If Claude ends without the report, the last round forces the report tool.
    for round_number in range(3):
        _count_call(db)
        force = round_number == 2
        try:
            with _client().messages.stream(
                model=settings.AI_MODEL,
                # The model may think before it writes, and the report is long, so give it room.
                # (With 3000 the report was sometimes cut off in the middle.)
                max_tokens=8000,
                system=system,
                messages=messages,
                tools=[web_search, report_tool],
                tool_choice=(
                    {"type": "tool", "name": report_tool["name"]} if force else {"type": "auto"}
                ),
            ) as stream:
                for event in stream:
                    if event.type != "content_block_stop":
                        continue
                    block = event.content_block
                    if block.type == "server_tool_use" and block.name == "web_search":
                        on_search(str((block.input or {}).get("query", "")))
                    elif block.type == "web_search_tool_result" and isinstance(block.content, list):
                        found = [
                            {"url": item.url, "title": item.title or item.url}
                            for item in block.content
                            if getattr(item, "url", None)
                        ]
                        results += found
                        on_results(found)
                message = stream.get_final_message()
        except anthropic.APIError as error:
            raise AiError(str(error)) from error
        server_use = getattr(message.usage, "server_tool_use", None)
        searches = getattr(server_use, "web_search_requests", 0) or 0
        for _ in range(searches):
            api_usage_crud.try_use(db, WEB_SEARCH_KIND, month, settings.AI_WEB_SEARCH_MONTHLY_LIMIT)
        if message.stop_reason == "max_tokens":
            log.warning("The deep dive report was cut off (max_tokens)")
        for block in message.content:
            if block.type == "tool_use" and block.name == report_tool["name"]:
                return dict(block.input), results
        messages.append({"role": "assistant", "content": message.content})
        if message.stop_reason != "pause_turn":
            messages.append(
                {"role": "user", "content": "Now call the report tool with what you found."}
            )
    raise AiError("Claude did not write the report")
