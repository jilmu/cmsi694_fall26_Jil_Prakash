"""Conversational assistant endpoints (Sprint 4, sessions and tracing added in Sprint 5)."""
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from agents.assistant import get_session_history, handle_message
from agents.embeddings import Embedder, get_embedder
from agents.llm import LLM, LLMError, get_llm
from agents.pipeline import Deps
from agents.vector_store import PgVectorStore, VectorStore
from config import settings
from database.connection import get_session
from database.models import TraceEvent
from agents.tracing import Tracer
from schemas.assistant import (
    AssistantReply,
    AssistantRequest,
    AssistantState,
    FeedbackOut,
    FeedbackRequest,
    ReplyKind,
    SessionOut,
)

router = APIRouter(prefix="/api/assistant", tags=["assistant"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin"])
logger = logging.getLogger(__name__)


# Dependencies are functions so tests can override them with fakes.
def llm_dep() -> LLM:
    return get_llm()  # raises LLMNotConfigured without an API key; handled below


def embedder_dep() -> Embedder:
    return get_embedder()


def store_dep(session: AsyncSession = Depends(get_session)) -> VectorStore:
    return PgVectorStore(session)


@router.post("/message", response_model=AssistantReply)
async def message(
    payload: AssistantRequest,
    session: AsyncSession = Depends(get_session),
    embedder: Embedder = Depends(embedder_dep),
    store: VectorStore = Depends(store_dep),
) -> AssistantReply:
    """Run one message through the agent pipeline. Omit session_id to start a conversation."""
    try:
        llm = llm_dep()
    except LLMError as exc:
        # No API key / misconfigured: never a 500, always a way forward.
        logger.warning("assistant unavailable: %s", exc)
        return AssistantReply(
            kind=ReplyKind.use_form,
            reply=f"{exc.user_message} You can use the step-by-step form instead.",
            session_id=payload.session_id,
            state=AssistantState(),
        )
    deps = Deps(llm=llm, embedder=embedder, store=store, session=session)
    return await handle_message(payload.message, payload.session_id, deps)


@router.get("/sessions/{session_id}", response_model=SessionOut)
async def session_history(session_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> SessionOut:
    """A conversation's messages and state, so the chat survives a page reload."""
    found = await get_session_history(session, session_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return found


@router.post("/feedback", response_model=FeedbackOut)
async def feedback(payload: FeedbackRequest, session: AsyncSession = Depends(get_session)) -> FeedbackOut:
    """Record whether a reply helped. Stored as a trace event on that request (stage "feedback"),
    so GET /api/admin/traces?status=not_helpful lists the answers people flagged."""
    known = (await session.execute(
        select(TraceEvent.id).where(TraceEvent.session_id == payload.session_id,
                                    TraceEvent.request_id == payload.request_id).limit(1)
    )).first()
    if known is None:
        raise HTTPException(status_code=404, detail="Reply not found")
    tracer = Tracer(session_id=payload.session_id, request_id=payload.request_id)
    # Comments are free text: keep them scrubbed of emails and phone numbers, like other traces.
    tracer.record("feedback", "helpful" if payload.helpful else "not_helpful", comment=tracer.scrub(payload.comment))
    tracer.events[0].seq = 1000  # after the request's own stages
    session.add(tracer.events[0])
    await session.flush()
    return FeedbackOut()


def require_admin(x_admin_token: Optional[str] = Header(default=None)) -> None:
    if not settings.admin_token:
        raise HTTPException(status_code=404, detail="Not found")  # endpoint disabled
    if x_admin_token != settings.admin_token:
        raise HTTPException(status_code=401, detail="Admin token required")


@admin_router.get("/traces", dependencies=[Depends(require_admin)])
async def traces(
    session_id: Optional[uuid.UUID] = None,
    request_id: Optional[uuid.UUID] = None,
    status: Optional[str] = Query(default=None, description="e.g. verify_failed, error, fallback"),
    limit: int = Query(default=200, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    """Trace events, newest first. Filter by session, request or status (verify_failed finds bad answers)."""
    query = select(TraceEvent).order_by(TraceEvent.created_at.desc(), TraceEvent.seq.desc()).limit(limit)
    if session_id:
        query = query.where(TraceEvent.session_id == session_id)
    if request_id:
        query = query.where(TraceEvent.request_id == request_id)
    if status:
        query = query.where(TraceEvent.status == status)
    rows = (await session.execute(query)).scalars().all()
    return [r.model_dump(mode="json") for r in rows]
