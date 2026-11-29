"""The only place that calls the Claude API. Calls outside APIs live in services/ (AGENTS.md).

Every call is counted in the monthly api_usage counter ("ai_call"). When the counter
reaches AI_MONTHLY_LIMIT we stop calling, and the AI search falls back to simple rules.
"""

from typing import Any

import anthropic
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.crud import api_usage as api_usage_crud
from app.services.google_places import current_month

AI_CALL_KIND = "ai_call"


class AiError(Exception):
    """Claude could not be reached, returned an error, or the monthly limit is used up."""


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
    if not settings.ANTHROPIC_API_KEY:
        raise AiError("ANTHROPIC_API_KEY is not set")
    if not api_usage_crud.try_use(db, AI_CALL_KIND, current_month(), settings.AI_MONTHLY_LIMIT):
        raise AiError("monthly AI limit reached")

    client = anthropic.Anthropic(
        api_key=settings.ANTHROPIC_API_KEY, timeout=settings.AI_TIMEOUT_SECONDS, max_retries=1
    )
    try:
        response = client.messages.create(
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
