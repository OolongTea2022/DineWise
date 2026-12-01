"""AI features. All of them need login."""

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, SessionDep
from app.schemas.ai import (
    AskRequest,
    AskStatus,
    ConversationOut,
    ConversationSummary,
    ConversationUpdate,
    DeepDiveRequest,
    DeepDiveStatus,
    LaterPlace,
    MyDeepDive,
    SavedDeepDive,
)
from app.services import ai_conversations, ai_search, deep_dive

router = APIRouter()

STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


@router.get("/status", response_model=AskStatus)
def ai_status(db: SessionDep, user: CurrentUser) -> AskStatus:
    """Is AI on (live, mock or off), and how many questions the user asked today."""
    return ai_search.status(db, user)


@router.post("/ask")
def ask(body: AskRequest, db: SessionDep, user: CurrentUser) -> StreamingResponse:
    """Ask DineWise in plain words. The answer is a stream of Server-Sent Events:
    stage, filters, candidates, then result (or error). See services/ai_search.py.
    Each answer is saved in a conversation (send conversation_id to continue one)."""
    ai_search.start(db, user, body)
    return StreamingResponse(
        ai_search.ask_stream(user.id, body),
        media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(db: SessionDep, user: CurrentUser) -> list[ConversationSummary]:
    """The user's saved AI search conversations, newest first."""
    return ai_conversations.list_for(db, user)


@router.get("/later", response_model=list[LaterPlace])
def later_places(db: SessionDep, user: CurrentUser) -> list[LaterPlace]:
    """Places on the user's "Maybe later" lists, from all saved AI searches."""
    return ai_conversations.later_for(db, user)


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: int, db: SessionDep, user: CurrentUser) -> ConversationOut:
    return ai_conversations.get(db, user, conversation_id)


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: int, body: ConversationUpdate, db: SessionDep, user: CurrentUser
) -> ConversationOut:
    """Change the "Maybe later" list or the start point of a conversation."""
    return ai_conversations.update(db, user, conversation_id, body)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: int, db: SessionDep, user: CurrentUser) -> Response:
    ai_conversations.delete(db, user, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/deep-dive/status", response_model=DeepDiveStatus)
def deep_dive_status(db: SessionDep, user: CurrentUser) -> DeepDiveStatus:
    """How many deep dives the user started today, and the daily limit."""
    return deep_dive.status(db, user)


@router.get("/deep-dive/saved", response_model=list[SavedDeepDive])
def saved_deep_dives(
    db: SessionDep, user: CurrentUser, ids: str = Query(max_length=2000)
) -> list[SavedDeepDive]:
    """Which of these restaurants (comma-separated ids) already have a report (free to open),
    or have one being made right now."""
    return deep_dive.saved_list(db, ids.split(","))


@router.get("/deep-dives", response_model=list[MyDeepDive])
def my_deep_dives(db: SessionDep, user: CurrentUser) -> list[MyDeepDive]:
    """Deep dive reports you opened, newest first (for the account page)."""
    return deep_dive.my_deep_dives(db, user)


@router.post("/deep-dive")
def start_deep_dive(body: DeepDiveRequest, db: SessionDep, user: CurrentUser) -> StreamingResponse:
    """The AI searches the web about one restaurant. A stream of Server-Sent Events:
    stage, search (each query), sources (pages found), then result (or error).
    A saved report, or a deep dive that is already running, does not count.
    The research keeps going (and is saved) even if the page closes the stream."""
    return StreamingResponse(
        deep_dive.start(db, user, body),
        media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )
