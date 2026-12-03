"""LLM integration for the Sprint 4 assistant (story 1).

One small wrapper around the Anthropic SDK that every agent goes through:
- the API key and model come from settings (environment / .env), never from code;
- every call has a timeout and a bounded number of retries;
- every failure (timeout, network, rate limit, bad key, refusal, truncated or
  invalid JSON) becomes an LLMError, so callers can fall back instead of crashing.

Agents depend on the `LLM` protocol, so tests can swap in a scripted fake.
"""
import json
import logging
from dataclasses import dataclass
from typing import Any, Optional, Protocol

import anthropic

from config import settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """The model call failed or returned something unusable. Safe to show `user_message`."""

    def __init__(self, message: str, user_message: str = "The assistant is unavailable right now.") -> None:
        super().__init__(message)
        self.user_message = user_message


class LLMNotConfigured(LLMError):
    pass


class LLM(Protocol):
    async def json(self, *, system: str, user: str, schema: dict, effort: str = "low") -> dict:
        """Return a JSON object that satisfies `schema`."""
        ...

    async def text(self, *, system: str, user: str, effort: str = "low") -> str:
        ...


@dataclass
class AnthropicLLM:
    """Claude via the official SDK, with structured outputs and server-side refusal fallbacks."""

    model: str = settings.anthropic_model
    timeout: float = settings.llm_timeout_seconds
    max_retries: int = settings.llm_max_retries
    max_tokens: int = settings.anthropic_max_tokens
    api_key: Optional[str] = None

    def __post_init__(self) -> None:
        key = self.api_key if self.api_key is not None else settings.anthropic_api_key
        if not key:
            raise LLMNotConfigured(
                "ANTHROPIC_API_KEY is not set",
                "The AI assistant isn't configured on this server. Please use the form instead.",
            )
        self._client = anthropic.AsyncAnthropic(
            api_key=key, timeout=self.timeout, max_retries=self.max_retries
        )

    async def _create(self, *, system: str, user: str, effort: str, output_format: Optional[dict]):
        output_config: dict[str, Any] = {"effort": effort}
        if output_format:
            output_config["format"] = output_format
        try:
            response = await self._client.beta.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config=output_config,
                # If a safety classifier declines, retry on a fallback model in the same call.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APITimeoutError as exc:
            raise LLMError(f"timeout after {self.timeout}s", "The assistant took too long to answer. Please try again.") from exc
        except anthropic.AuthenticationError as exc:
            raise LLMError("invalid API key", "The AI assistant isn't configured correctly. Please use the form instead.") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("rate limited", "The assistant is busy right now. Please try again in a minute.") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("could not reach the model provider") from exc

        if response.stop_reason == "refusal":
            raise LLMError("model refused", "I can't help with that request.")
        if response.stop_reason == "max_tokens":
            raise LLMError("response truncated at max_tokens")
        logger.info(
            "llm call model=%s stop=%s in=%s out=%s request_id=%s",
            response.model, response.stop_reason, response.usage.input_tokens,
            response.usage.output_tokens, getattr(response, "_request_id", None),
        )
        return response

    async def text(self, *, system: str, user: str, effort: str = "low") -> str:
        response = await self._create(system=system, user=user, effort=effort, output_format=None)
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            raise LLMError("empty response")
        return text

    async def json(self, *, system: str, user: str, schema: dict, effort: str = "low") -> dict:
        response = await self._create(
            system=system, user=user, effort=effort,
            output_format={"type": "json_schema", "schema": schema},
        )
        raw = next((b.text for b in response.content if b.type == "text"), "")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LLMError(f"invalid JSON from model: {raw[:200]!r}") from exc
        if not isinstance(data, dict):
            raise LLMError("model JSON was not an object")
        return data


_default: Optional[LLM] = None


def get_llm() -> LLM:
    """FastAPI dependency. Raises LLMNotConfigured when no API key is set."""
    global _default
    if _default is None:
        _default = AnthropicLLM()
    return _default
