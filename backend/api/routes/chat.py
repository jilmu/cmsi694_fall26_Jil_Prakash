"""WebSocket chat endpoint + REST chat endpoint."""
import json
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from agents.support.orchestrator import OrchestratorAgent
from database.connection import get_session
from schemas.visa import ChatRequest, ChatResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

class ConnectionManager:
    """Manages active WebSocket connections."""

    def __init__(self) -> None:
        self._active: dict[str, WebSocket] = {}

    async def connect(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._active[session_id] = websocket
        logger.info("WebSocket connected: session=%s", session_id)

    def disconnect(self, session_id: str) -> None:
        self._active.pop(session_id, None)
        logger.info("WebSocket disconnected: session=%s", session_id)

    async def send_text(self, session_id: str, text: str) -> None:
        ws = self._active.get(session_id)
        if ws:
            await ws.send_text(text)

    async def send_json(self, session_id: str, data: dict) -> None:
        ws = self._active.get(session_id)
        if ws:
            await ws.send_json(data)


manager = ConnectionManager()


@router.websocket("/ws/chat/{session_id}")
async def websocket_chat(
    websocket: WebSocket,
    session_id: str,
    session: AsyncSession = Depends(get_session),
) -> None:
    """
    WebSocket chat endpoint.

    Client sends JSON: {"message": "...", "user_id": "...", "user_profile": {...}}
    Server streams tokens back, then sends a final JSON summary.
    """
    await manager.connect(session_id, websocket)

    try:
        while True:
            raw = await websocket.receive_text()

            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                data = {"message": raw}

            user_message = data.get("message", "").strip()
            if not user_message:
                continue

            user_profile = data.get("user_profile")

            # Send typing indicator
            await websocket.send_json({"type": "typing", "status": True})

            orchestrator = OrchestratorAgent(session)
            full_response = ""

            try:
                async for token in orchestrator.stream(
                    user_message=user_message,
                    session_id=session_id,
                    user_profile=user_profile,
                ):
                    await websocket.send_json({"type": "token", "content": token})
                    full_response += token

            except Exception as exc:
                logger.exception("Streaming error: %s", exc)
                error_msg = "I encountered an error. Please try again."
                await websocket.send_json({"type": "error", "message": error_msg})
                full_response = error_msg

            # Send completion signal
            await websocket.send_json({
                "type": "done",
                "session_id": session_id,
                "full_response": full_response,
            })

    except WebSocketDisconnect:
        manager.disconnect(session_id)
    except Exception as exc:
        logger.exception("WebSocket error: %s", exc)
        manager.disconnect(session_id)


# ---------------------------------------------------------------------------
# REST chat endpoint (fallback / testing)
# ---------------------------------------------------------------------------

@router.post("/api/chat", response_model=ChatResponse)
async def chat_rest(
    request: ChatRequest,
    session: AsyncSession = Depends(get_session),
) -> ChatResponse:
    """
    REST-based chat endpoint. Returns full response (no streaming).
    Use WebSocket for production; this is useful for testing / simple clients.
    """
    session_id = request.session_id or str(uuid.uuid4())

    orchestrator = OrchestratorAgent(session)
    result = await orchestrator.process(
        user_message=request.message,
        session_id=session_id,
        user_profile=request.user_profile,
    )

    return ChatResponse(
        session_id=result["session_id"],
        message=result["response"],
        visa_results=result.get("visa_results"),
        sources=result.get("sources"),
        intent=result.get("intent"),
    )


@router.get("/api/chat/history/{session_id}")
async def get_chat_history(session_id: str) -> dict:
    """Get conversation history for a session."""
    from agents.support.memory_agent import MemoryAgent

    memory = MemoryAgent()
    messages = await memory.get_messages(session_id)
    profile = await memory.get_profile(session_id)
    meta = await memory.get_session_meta(session_id)
    await memory.close()

    return {
        "session_id": session_id,
        "messages": messages,
        "profile": profile,
        "meta": meta,
    }


@router.delete("/api/chat/history/{session_id}")
async def clear_chat_history(session_id: str) -> dict:
    """Clear conversation history for a session."""
    from agents.support.memory_agent import MemoryAgent

    memory = MemoryAgent()
    await memory.clear_session(session_id)
    await memory.close()

    return {"success": True, "session_id": session_id}
