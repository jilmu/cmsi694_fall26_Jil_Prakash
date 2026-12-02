"""Anthropic Claude client with prompt caching and tool calling loop."""
import json
import logging
from typing import Any, AsyncGenerator, Callable, Optional

import anthropic

from config import settings
from llm.prompts import SYSTEM_PROMPT
from llm.tools import VISA_TOOLS

logger = logging.getLogger(__name__)


class AnthropicClient:
    """Wrapper around the Anthropic SDK with prompt caching and tool calling support."""

    def __init__(self) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.model = settings.anthropic_model
        self.max_tokens = settings.anthropic_max_tokens

    # ------------------------------------------------------------------
    # System prompt with prompt caching
    # ------------------------------------------------------------------

    def _build_system(self) -> list[dict]:
        """Build system prompt with cache_control for cost efficiency."""
        return [
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ]

    # ------------------------------------------------------------------
    # Tool calling loop
    # ------------------------------------------------------------------

    async def chat_with_tools(
        self,
        messages: list[dict],
        tool_executor: Callable[[str, dict], Any],
        extra_system: Optional[str] = None,
    ) -> str:
        """
        Run the full tool calling loop:
        1. Call Claude
        2. If tool_use blocks → execute → send results back
        3. Repeat until no more tool calls
        Returns final text response.
        """
        system = self._build_system()
        if extra_system:
            system.append({"type": "text", "text": extra_system})

        conversation = list(messages)
        max_iterations = 10
        iteration = 0

        while iteration < max_iterations:
            iteration += 1
            response = await self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=conversation,
                tools=VISA_TOOLS,
            )

            logger.debug(
                "Claude response",
                stop_reason=response.stop_reason,
                usage=response.usage.model_dump() if response.usage else None,
            )

            # Collect text and tool_use blocks
            text_parts: list[str] = []
            tool_uses: list[dict] = []

            for block in response.content:
                if block.type == "text":
                    text_parts.append(block.text)
                elif block.type == "tool_use":
                    tool_uses.append(
                        {"id": block.id, "name": block.name, "input": block.input}
                    )

            # If no tool calls, we're done
            if not tool_uses:
                return "\n".join(text_parts)

            # Add assistant message with tool use blocks
            conversation.append({"role": "assistant", "content": response.content})

            # Execute all tool calls
            tool_results = []
            for tool_use in tool_uses:
                try:
                    result = await tool_executor(tool_use["name"], tool_use["input"])
                    result_str = json.dumps(result, default=str)
                except Exception as exc:
                    logger.exception("Tool execution failed: %s", tool_use["name"])
                    result_str = json.dumps({"error": str(exc)})

                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tool_use["id"],
                        "content": result_str,
                    }
                )

            conversation.append({"role": "user", "content": tool_results})

        logger.warning("Max tool call iterations reached")
        return "I encountered an issue processing your request. Please try again."

    # ------------------------------------------------------------------
    # Streaming — runs tool loop non-streamingly, then yields final answer
    # ------------------------------------------------------------------

    async def stream_with_tools(
        self,
        messages: list[dict],
        tool_executor: Callable[[str, dict], Any],
    ) -> AsyncGenerator[str, None]:
        """
        Execute the full tool-calling loop using the non-streaming API
        (reliable across SDK versions), then yield the final answer.
        """
        response = await self.chat_with_tools(
            messages=messages,
            tool_executor=tool_executor,
        )
        yield response

    # ------------------------------------------------------------------
    # Simple completion (no tools, no streaming)
    # ------------------------------------------------------------------

    async def complete(
        self,
        prompt: str,
        system_override: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """Simple one-shot completion without tools."""
        system_text = system_override or SYSTEM_PROMPT
        response = await self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens or self.max_tokens,
            system=system_text,
            messages=[{"role": "user", "content": prompt}],
        )
        texts = [b.text for b in response.content if hasattr(b, "text")]
        return "\n".join(texts)


# Singleton
_client_instance: Optional[AnthropicClient] = None


def get_anthropic_client() -> AnthropicClient:
    global _client_instance
    if _client_instance is None:
        _client_instance = AnthropicClient()
    return _client_instance
