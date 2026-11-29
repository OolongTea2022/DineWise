"""AI features. All of them need login."""

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, SessionDep
from app.schemas.ai import AskRequest, AskStatus
from app.services import ai_search

router = APIRouter()


@router.get("/status", response_model=AskStatus)
def ai_status(db: SessionDep, user: CurrentUser) -> AskStatus:
    """Is AI on (live, mock or off), and how many questions the user asked today."""
    return ai_search.status(db, user)


@router.post("/ask")
def ask(body: AskRequest, db: SessionDep, user: CurrentUser) -> StreamingResponse:
    """Ask DineWise in plain words. The answer is a stream of Server-Sent Events:
    stage, filters, candidates, then result (or error). See services/ai_search.py."""
    ai_search.start(db, user, body)
    return StreamingResponse(
        ai_search.ask_stream(user.id, body),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
