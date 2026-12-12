"""Session layer around the LangGraph pipeline (Sprint 5, story 4).

Each conversation is an assistant_sessions row holding its own profile and state, with
its messages in assistant_messages. For every user message we load the session and its
recent history, run the pipeline (agents/pipeline.py), store both turns, and write the
trace. Sessions are independent: one session's profile never leaks into another's.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from agents.pipeline import Deps, run_pipeline
from agents.tracing import Tracer
from database.models import AssistantMessage, AssistantSession
from schemas.assistant import AssistantReply, AssistantState, HistoryMessage, SessionOut

logger = logging.getLogger(__name__)

HISTORY_MESSAGES = 6  # earlier messages given to the interpretation agent


async def _load_session(db: AsyncSession, session_id: Optional[uuid.UUID]) -> AssistantSession:
    if session_id is not None:
        found = (await db.execute(select(AssistantSession).where(AssistantSession.id == session_id))).scalar_one_or_none()
        if found is not None:
            return found
    # Unknown or missing ID: start a new conversation rather than fail.
    created = AssistantSession(id=uuid.uuid4(), state=AssistantState().model_dump(mode="json"))
    db.add(created)
    await db.flush()
    return created


async def _messages(db: AsyncSession, session_id: uuid.UUID, limit: Optional[int] = None) -> list[AssistantMessage]:
    query = select(AssistantMessage).where(AssistantMessage.session_id == session_id).order_by(AssistantMessage.created_at.desc(), AssistantMessage.role)
    if limit:
        query = query.limit(limit)
    rows = (await db.execute(query)).scalars().all()
    return list(reversed(rows))


async def handle_message(message: str, session_id: Optional[uuid.UUID], deps: Deps) -> AssistantReply:
    db = deps.session
    session = await _load_session(db, session_id)
    convo = AssistantState.model_validate(session.state)
    history = [(m.role, m.content) for m in await _messages(db, session.id, HISTORY_MESSAGES)]
    tracer = Tracer(session_id=session.id)

    result = await run_pipeline(message, convo, history, deps, tracer)
    turn, convo = result["turn"], result.get("convo", convo)

    reply = AssistantReply(
        kind=turn.kind,
        reply="\n\n".join(turn.parts),
        citations=turn.citations,
        match=turn.match,
        asked=turn.asked,
        guardrail=turn.guardrail,
        verification=turn.verification,
        suggestions=turn.suggestions,
        session_id=session.id,
        request_id=tracer.request_id,
        state=convo,
    )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(AssistantMessage(session_id=session.id, role="user", content=message, created_at=now))
    db.add(AssistantMessage(
        session_id=session.id, role="assistant", content=reply.reply,
        meta=reply.model_dump(mode="json", exclude={"state"}), created_at=now.replace(microsecond=min(now.microsecond + 1, 999999)),
    ))
    session.state = convo.model_dump(mode="json")
    session.updated_at = now
    db.add(session)
    await db.flush()
    await tracer.flush(db)
    return reply


async def get_session_history(db: AsyncSession, session_id: uuid.UUID) -> Optional[SessionOut]:
    session = (await db.execute(select(AssistantSession).where(AssistantSession.id == session_id))).scalar_one_or_none()
    if session is None:
        return None
    state = AssistantState.model_validate(session.state)
    messages = []
    for m in await _messages(db, session_id):
        reply = AssistantReply.model_validate({**m.meta, "state": state}) if m.role == "assistant" and m.meta else None
        messages.append(HistoryMessage(role=m.role, content=m.content, reply=reply))
    return SessionOut(session_id=session_id, state=state, messages=messages)
