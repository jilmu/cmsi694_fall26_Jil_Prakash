"""Story 1: the LLM wrapper reads its key from config and turns every failure into LLMError."""
import asyncio
import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from agents import llm as llm_module
from agents.llm import AnthropicLLM, LLMError, LLMNotConfigured

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def response(status: int) -> httpx2.Response:
    return httpx2.Response(status, request=REQUEST)


def message(text: str = '{"status": "ok"}', stop_reason: str = "end_turn"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason=stop_reason,
        model="claude-opus-5-5",
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
    )


def client_returning(result, calls=None) -> AnthropicLLM:
    llm = AnthropicLLM(api_key="test-key")

    async def create(**kwargs):
        if calls is not None:
            calls.append(kwargs)
        if isinstance(result, Exception):
            raise result
        return result

    llm._client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    return llm


def run(coro):
    return asyncio.run(coro)


SCHEMA = {"type": "object", "properties": {"status": {"type": "string"}}, "required": ["status"], "additionalProperties": False}


def test_api_key_comes_from_settings(monkeypatch):
    monkeypatch.setattr(llm_module.settings, "anthropic_api_key", "from-env")
    assert AnthropicLLM()._client.api_key == "from-env"


def test_missing_api_key_raises_not_configured(monkeypatch):
    monkeypatch.setattr(llm_module.settings, "anthropic_api_key", "")
    with pytest.raises(LLMNotConfigured) as exc:
        AnthropicLLM()
    assert "form" in exc.value.user_message


def test_no_api_key_in_source_code():
    from pathlib import Path

    backend = Path(__file__).resolve().parent.parent
    offenders = [
        str(p.relative_to(backend)) for p in backend.rglob("*.py")
        if ".venv" not in p.parts and "sk-ant-" in p.read_text(encoding="utf-8", errors="ignore")
        and p.name != "test_llm_client.py"
    ]
    assert offenders == []


def test_timeout_and_retries_are_configured():
    llm = AnthropicLLM(api_key="k", timeout=12.0, max_retries=1)
    assert llm._client.timeout == 12.0 and llm._client.max_retries == 1


def test_round_trip_returns_parsed_json_and_sends_schema():
    calls = []
    out = run(client_returning(message(), calls).json(system="s", user="u", schema=SCHEMA))
    assert out == {"status": "ok"}
    sent = calls[0]
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}
    assert sent["messages"] == [{"role": "user", "content": "u"}]
    assert sent["fallbacks"] == "default"


def test_text_round_trip():
    assert run(client_returning(message("hello")).text(system="s", user="u")) == "hello"


@pytest.mark.parametrize(
    "error,expected",
    [
        (anthropic.APITimeoutError(request=REQUEST), "took too long"),
        (anthropic.APIConnectionError(request=REQUEST), "unavailable"),
        (anthropic.RateLimitError("slow down", response=response(429), body=None), "busy"),
        (anthropic.AuthenticationError("bad key", response=response(401), body=None), "configured"),
        (anthropic.InternalServerError("boom", response=response(500), body=None), "unavailable"),
    ],
    ids=["timeout", "network", "rate-limit", "bad-key", "server-error"],
)
def test_failed_calls_raise_llm_error_not_crash(error, expected):
    with pytest.raises(LLMError) as exc:
        run(client_returning(error).json(system="s", user="u", schema=SCHEMA))
    assert expected in exc.value.user_message


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_unusable_stop_reasons_raise(stop_reason):
    with pytest.raises(LLMError):
        run(client_returning(message(stop_reason=stop_reason)).json(system="s", user="u", schema=SCHEMA))


@pytest.mark.parametrize("text", ["not json", "[1, 2]", ""])
def test_malformed_json_raises(text):
    with pytest.raises(LLMError):
        run(client_returning(message(text)).json(system="s", user="u", schema=SCHEMA))


def test_empty_text_reply_raises():
    with pytest.raises(LLMError):
        run(client_returning(message("  ")).text(system="s", user="u"))


def test_ping_script_reports_failure_without_crashing(monkeypatch, capsys):
    from scripts import llm_ping

    monkeypatch.setattr(llm_module.settings, "anthropic_api_key", "")
    assert run(llm_ping.ping()) == 1
    assert "FAIL" in capsys.readouterr().out


def test_ping_script_success(monkeypatch, capsys):
    from scripts import llm_ping

    monkeypatch.setattr(llm_ping, "AnthropicLLM", lambda: client_returning(message(json.dumps({"status": "ok"}))))
    assert run(llm_ping.ping()) == 0
    assert "OK" in capsys.readouterr().out
