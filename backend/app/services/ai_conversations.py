"""Saved "Ask DineWise" conversations: each question and answer is kept, so the user can
leave the page and come back, or open an older conversation from the history list.

We keep the newest KEEP_CONVERSATIONS per user and the newest MAX_TURNS per conversation.
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.crud import ai_conversation as conversation_crud
from app.crud import restaurant as restaurant_crud
from app.models.ai_conversation import AiConversation
from app.models.user import User
from app.schemas.ai import (
    ConversationOut,
    ConversationSummary,
    ConversationUpdate,
    LaterPlace,
    MapPin,
    SavedTurn,
)
from app.services.errors import NotFoundError
from app.services.restaurant_service import to_dict, to_summary

KEEP_CONVERSATIONS = 30
MAX_TURNS = 40


def _title(turn: SavedTurn) -> str:
    text = turn.message or turn.understood or "New search"
    return text if len(text) <= 120 else text[:117] + "..."


def save_turn(db: Session, user_id: int, conversation_id: int | None, turn: SavedTurn) -> int:
    """Add a turn to the conversation (or start a new one). Returns the conversation id."""
    now = datetime.now(UTC)
    row = None
    if conversation_id is not None:
        row = conversation_crud.get_for_user(db, user_id, conversation_id)
    if row is None:
        row = conversation_crud.create(db, user_id, _title(turn), now)
        conversation_crud.keep_newest(db, user_id, KEEP_CONVERSATIONS)
    turn.result.conversation_id = row.id
    fields = {
        "turns": [*row.turns, turn.model_dump(mode="json")][-MAX_TURNS:],
        "later": [p.model_dump() for p in turn.result.later],
        "updated_at": now,
    }
    if turn.result.origin is not None:
        fields["origin"] = turn.result.origin.model_dump()
    conversation_crud.update(db, row, **fields)
    return row.id


def _get(db: Session, user: User, conversation_id: int) -> AiConversation:
    row = conversation_crud.get_for_user(db, user.id, conversation_id)
    if row is None:
        raise NotFoundError("Conversation not found")
    return row


def list_for(db: Session, user: User) -> list[ConversationSummary]:
    result = []
    for row in conversation_crud.list_for_user(db, user.id, KEEP_CONVERSATIONS):
        last = row.turns[-1] if row.turns else {}
        picks = (last.get("result") or {}).get("picks") or []
        result.append(
            ConversationSummary(
                id=row.id,
                title=row.title,
                turn_count=len(row.turns),
                updated_at=row.updated_at,
                places=[p["restaurant"]["name"] for p in picks[:3]],
            )
        )
    return result


def to_out(row: AiConversation) -> ConversationOut:
    return ConversationOut(
        id=row.id,
        title=row.title,
        turns=[SavedTurn.model_validate(t) for t in row.turns],
        later=[MapPin.model_validate(p) for p in row.later],
        origin=row.origin,
        updated_at=row.updated_at,
    )


def get(db: Session, user: User, conversation_id: int) -> ConversationOut:
    return to_out(_get(db, user, conversation_id))


def update(
    db: Session, user: User, conversation_id: int, body: ConversationUpdate
) -> ConversationOut:
    row = _get(db, user, conversation_id)
    fields: dict = {}
    if body.later_ids is not None:
        by_id = {r.id: r for r in restaurant_crud.get_many(db, body.later_ids)}
        fields["later"] = [
            MapPin(id=r.id, name=r.name, latitude=r.latitude, longitude=r.longitude).model_dump()
            for i in dict.fromkeys(body.later_ids)
            if (r := by_id.get(i)) is not None
        ]
    if body.origin is not None:
        fields["origin"] = body.origin.model_dump()
    if fields:
        conversation_crud.update(db, row, **fields)
    return to_out(row)


def delete(db: Session, user: User, conversation_id: int) -> None:
    conversation_crud.remove(db, _get(db, user, conversation_id))


def later_for(db: Session, user: User) -> list[LaterPlace]:
    """Every place on the user's "Maybe later" lists, newest search first, each place once."""
    # Imported here, not at the top: ai_search imports this module.
    from app.services.ai_search import cached_photo

    saved_in: dict[str, AiConversation] = {}
    for row in conversation_crud.list_for_user(db, user.id, KEEP_CONVERSATIONS):
        for pin in row.later or []:
            saved_in.setdefault(pin["id"], row)
    by_id = {r.id: r for r in restaurant_crud.get_many(db, list(saved_in))}
    result = []
    for restaurant_id, row in saved_in.items():
        restaurant = by_id.get(restaurant_id)
        if restaurant is None:
            continue
        result.append(
            LaterPlace(
                restaurant=to_summary(to_dict(restaurant)),
                photo_url=cached_photo(db, restaurant),
                conversation_id=row.id,
                conversation_title=row.title,
                updated_at=row.updated_at,
            )
        )
    return result
