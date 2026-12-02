"""Check the LLM integration end to end with one tiny prompt.

Usage (from backend/):  python -m scripts.llm_ping
Exits 0 and prints the reply on success; exits 1 with the reason on failure.
"""
import asyncio
import sys

from agents.llm import AnthropicLLM, LLMError


async def ping() -> int:
    try:
        llm = AnthropicLLM()
        reply = await llm.json(
            system="You are a health check. Reply only with the requested JSON.",
            user='Return {"status": "ok"}.',
            schema={
                "type": "object",
                "properties": {"status": {"type": "string"}},
                "required": ["status"],
                "additionalProperties": False,
            },
        )
    except LLMError as exc:
        print(f"FAIL: {exc} ({exc.user_message})")
        return 1
    print(f"OK: {llm.model} replied {reply}")
    return 0 if reply.get("status") == "ok" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(ping()))
