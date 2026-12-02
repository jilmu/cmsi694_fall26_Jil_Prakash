"""OrchestratorAgent: LangGraph stateful graph for multi-agent conversation flow."""
import logging
import uuid
from typing import Any, AsyncGenerator, Literal, Optional, TypedDict

from sqlalchemy.ext.asyncio import AsyncSession

from agents.intelligence.intent_classifier import IntentClassifierAgent
from agents.intelligence.visa_counselor import VisaCounselorAgent
from agents.support.memory_agent import MemoryAgent

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# State definition
# ---------------------------------------------------------------------------

class ConversationState(TypedDict):
    messages: list[dict[str, Any]]
    user_profile: dict[str, Any]
    intent: Optional[str]
    visa_results: list[dict[str, Any]]
    session_id: str
    response: str
    sources: list[str]


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class OrchestratorAgent:
    """
    Stateful conversation orchestrator using LangGraph-style node graph.

    Graph nodes:
    1. classify_intent — classify the user's message
    2. search_visas — optional pre-search based on intent
    3. score_eligibility — optional scoring if profile is available
    4. synthesize_response — call VisaCounselorAgent with full context
    5. save_memory — persist messages and profile updates to Redis
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._intent_classifier = IntentClassifierAgent()
        self._memory = MemoryAgent()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def process(
        self,
        user_message: str,
        session_id: Optional[str] = None,
        user_profile: Optional[dict] = None,
    ) -> dict[str, Any]:
        """
        Process a user message through the full agent pipeline.
        Returns the final response dict.
        """
        session_id = await self._memory.get_or_create_session(session_id)

        # Load conversation history from Redis
        history = await self._memory.get_messages(session_id)

        # Load session profile (merge with provided profile)
        session_profile = await self._memory.get_profile(session_id) or {}
        if user_profile:
            session_profile.update(user_profile)

        # Build initial state
        state: ConversationState = {
            "messages": history,
            "user_profile": session_profile,
            "intent": None,
            "visa_results": [],
            "session_id": session_id,
            "response": "",
            "sources": [],
        }

        # Run through the graph nodes
        state = await self._node_classify_intent(state, user_message)
        state = await self._node_synthesize_response(state, user_message)
        state = await self._node_save_memory(state, user_message)

        return {
            "session_id": session_id,
            "response": state["response"],
            "intent": state["intent"],
            "visa_results": state["visa_results"],
            "sources": state["sources"],
        }

    async def stream(
        self,
        user_message: str,
        session_id: Optional[str] = None,
        user_profile: Optional[dict] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Stream a response token by token.
        Saves messages to memory after streaming completes.
        """
        session_id = await self._memory.get_or_create_session(session_id)
        history = await self._memory.get_messages(session_id)
        session_profile = await self._memory.get_profile(session_id) or {}
        if user_profile:
            session_profile.update(user_profile)

        # Classify intent (quick, synchronous)
        classified = self._intent_classifier.classify(user_message)

        # Build messages for Claude
        messages = list(history) + [{"role": "user", "content": user_message}]

        # Stream from counselor
        counselor = VisaCounselorAgent(self._session)
        full_response = ""

        try:
            async for token in counselor.stream(messages=messages, user_profile=session_profile):
                full_response += token
                yield token
        except Exception as exc:
            error_msg = f"I encountered an error processing your request: {str(exc)}"
            yield error_msg
            full_response = error_msg

        # Save to memory after streaming
        await self._memory.save_message(session_id, "user", user_message)
        await self._memory.save_message(
            session_id, "assistant", full_response,
            metadata={"intent": classified.intent}
        )

        # Update profile from extracted entities
        profile_updates = {}
        if classified.nationality:
            profile_updates["nationality"] = classified.nationality
        if classified.destination:
            profile_updates.setdefault("destination_countries", [])
            if classified.destination not in (session_profile.get("destination_countries") or []):
                profile_updates["destination_countries"] = list(
                    set([*(session_profile.get("destination_countries") or []), classified.destination])
                )
        if classified.age:
            profile_updates["age"] = classified.age
        if profile_updates:
            await self._memory.update_profile(session_id, profile_updates)

    # ------------------------------------------------------------------
    # Graph nodes
    # ------------------------------------------------------------------

    async def _node_classify_intent(
        self,
        state: ConversationState,
        user_message: str,
    ) -> ConversationState:
        """Node: classify the user's intent."""
        classified = self._intent_classifier.classify(user_message)
        state["intent"] = classified.intent

        # Auto-update profile from extracted entities
        profile = state["user_profile"]
        if classified.nationality and not profile.get("nationality"):
            profile["nationality"] = classified.nationality
        if classified.age and not profile.get("age"):
            profile["age"] = classified.age
        if classified.destination:
            destinations = profile.get("destination_countries") or []
            if classified.destination not in destinations:
                destinations.append(classified.destination)
            profile["destination_countries"] = destinations

        state["user_profile"] = profile
        logger.debug("Intent classified: %s (confidence: %.2f)", classified.intent, classified.confidence)
        return state

    async def _node_synthesize_response(
        self,
        state: ConversationState,
        user_message: str,
    ) -> ConversationState:
        """Node: call VisaCounselorAgent to generate the response."""
        messages = state["messages"] + [{"role": "user", "content": user_message}]

        counselor = VisaCounselorAgent(self._session)
        try:
            response = await counselor.chat(
                messages=messages,
                user_profile=state["user_profile"] or None,
            )
            state["response"] = response
        except Exception as exc:
            logger.exception("VisaCounselorAgent failed: %s", exc)
            state["response"] = (
                "I'm sorry, I encountered an error processing your request. "
                "Please try again or visit the official immigration website for your destination country."
            )

        return state

    async def _node_save_memory(
        self,
        state: ConversationState,
        user_message: str,
    ) -> ConversationState:
        """Node: persist conversation to Redis."""
        session_id = state["session_id"]

        await self._memory.save_message(session_id, "user", user_message)
        await self._memory.save_message(
            session_id,
            "assistant",
            state["response"],
            metadata={"intent": state["intent"]},
        )

        if state["user_profile"]:
            await self._memory.save_profile(session_id, state["user_profile"])

        return state
