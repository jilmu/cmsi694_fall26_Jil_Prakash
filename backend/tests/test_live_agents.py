"""Live checks against the real model. They cost a few cents, so they only run on request:

    RUN_LIVE_LLM=1 python -m pytest tests/test_live_agents.py -v

Needs ANTHROPIC_API_KEY and fastembed.
"""
import asyncio
import os

import pytest

from agents.composition import compose
from agents.interpretation import interpret
from agents.retrieval import retrieve
from tests.fakes import memory_store
from tests.test_interpretation import WORDINGS

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE_LLM") != "1", reason="set RUN_LIVE_LLM=1 to call the real model")


@pytest.fixture(scope="module")
def llm():
    from agents.llm import AnthropicLLM

    return AnthropicLLM()


@pytest.fixture(scope="module")
def rag():
    from agents.embeddings import FastEmbedEmbedder

    embedder = FastEmbedEmbedder()
    return embedder, memory_store(embedder)


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("text,expected", WORDINGS, ids=[f"wording-{i}" for i in range(1, 9)])
def test_real_model_parses_differently_worded_inputs(llm, text, expected):
    out = run(interpret(llm, text)).profile_updates()
    got = {k: v.value if hasattr(v, "value") else v for k, v in out.items() if k in expected}
    assert got == expected, f"{text!r} -> {out}"


def test_real_model_leaves_unstated_fields_null(llm):
    out = run(interpret(llm, "I want to work in the US.")).profile_updates()
    assert out == {"intent": out["intent"]} and out["intent"].value == "work"


@pytest.mark.parametrize(
    "visa,question",
    [
        ("H-1B", "How long can I stay in the US on an H-1B?"),
        ("F-1", "How much is the SEVIS fee and when do I pay it?"),
        ("H-1B", "Does my employer have to file the petition or can I apply myself?"),
    ],
)
def test_real_answers_are_grounded_and_cited(llm, rag, visa, question):
    embedder, store = rag
    retrieval = run(retrieve(question, visa, embedder=embedder, store=store))
    out = run(compose(llm, retrieval))
    assert out.found and not out.fallback and out.answer
    retrieved = {c.title for c in retrieval.chunks}
    assert out.citations and {c.title for c in out.citations} <= retrieved


def test_real_model_admits_when_sources_dont_cover_it(llm, rag):
    embedder, store = rag
    retrieval = run(retrieve("How many days does premium processing take for an H-1B petition?", "H-1B", embedder=embedder, store=store))
    out = run(compose(llm, retrieval))
    assert not out.found or "not" in out.answer.lower()


# --- Sprint 5 -----------------------------------------------------------------------

from agents.verification import verify  # noqa: E402
from tests.test_verification import FAITHFUL, STAY, WRONG  # noqa: E402


def test_real_verifier_passes_a_faithful_answer(llm):
    assert run(verify(llm, FAITHFUL, STAY)).passed


@pytest.mark.parametrize("name,answer,chunks,claims,numbers", WRONG, ids=[w[0] for w in WRONG])
def test_real_verifier_flags_deliberately_wrong_answers(llm, name, answer, chunks, claims, numbers):
    result = run(verify(llm, answer, chunks))
    assert not result.passed, f"{name}: verifier passed a wrong answer"
    assert any(u.check == "claims" for u in result.unsupported), f"{name}: only the numbers check caught it"


FOLLOW_UPS = [
    # (first question, follow-up, words the resolved question must contain, visa it must be about)
    ("How much is the SEVIS fee for an F-1 student?", "when do I pay it?", ["sevis"], "F-1"),
    ("What documents do I need for my F-1 visa interview?", "what about the photo?", ["photo"], "F-1"),
    ("How long can I stay in the US on an H-1B?", "can it be extended?", ["extend"], "H-1B"),
]


@pytest.mark.parametrize("first,follow_up,words,visa", FOLLOW_UPS, ids=["sevis-it", "photo", "extend"])
def test_real_follow_ups_resolve_through_the_pipeline(rag, first, follow_up, words, visa):
    from agents.pipeline import Deps, run_pipeline
    from agents.tracing import Tracer
    from schemas.assistant import AssistantState
    import uuid

    embedder, store = rag
    deps = Deps(llm=__import__("agents.llm", fromlist=["AnthropicLLM"]).AnthropicLLM(), embedder=embedder, store=store, session=None)
    tracer = Tracer(session_id=uuid.uuid4())
    first_out = run(run_pipeline(first, AssistantState(), [], deps, tracer))
    history = [("user", first), ("assistant", "\n\n".join(first_out["turn"].parts))]
    out = run(run_pipeline(follow_up, first_out["convo"], history, deps, tracer))
    question = out["question"].lower()
    assert all(w in question for w in words), f"follow-up resolved to {out['question']!r}"
    assert out["target_visa"] == visa
    assert out["turn"].kind.value in {"answer", "not_found", "unverified"}


def test_real_unresolvable_follow_up_asks_for_clarification(llm):
    out = run(interpret(llm, "what about that one?", history=[]))
    assert out.needs_clarification and not out.question
