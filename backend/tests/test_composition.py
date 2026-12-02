"""Story 6: answers come only from retrieved chunks and always carry citations."""
import asyncio
from datetime import date

import pytest

from agents.composition import compose
from agents.llm import LLMError
from agents.retrieval import Retrieval
from agents.vector_store import Chunk
from tests.fakes import ScriptedLLM


def chunk(slug: str, title: str, text: str) -> Chunk:
    return Chunk(
        visa_type="H-1B", slug=slug, category="eligibility", title=title, text=text, purpose=None,
        source_url=f"https://www.uscis.gov/{slug}", source_title="USCIS", verified_date=date(2026, 10, 27), score=0.7,
    )


CHUNKS = [
    chunk("period-of-stay", "Up to 6 years in total", "Admitted for up to 3 years, extendable to 6."),
    chunk("annual-cap", "Annual cap", "65,000 per year plus 20,000 for U.S. master's degrees."),
]
FOUND = Retrieval(question="How long can I stay?", visa_type="H-1B", chunks=CHUNKS, best_score=0.7)
EMPTY = Retrieval(question="What's the weather?", visa_type="H-1B", chunks=[], best_score=0.1)


def run(coro):
    return asyncio.run(coro)


def answer(text="You can stay up to 6 years.", ids=(1,), answerable=True):
    return {"answerable": answerable, "answer": text, "source_ids": list(ids)}


def test_answer_carries_citations_for_the_sources_used():
    out = run(compose(ScriptedLLM(answer(ids=[1])), FOUND))
    assert out.found and out.answer == "You can stay up to 6 years."
    assert [c.title for c in out.citations] == ["Up to 6 years in total"]
    c = out.citations[0]
    assert c.source_url == "https://www.uscis.gov/period-of-stay" and c.verified_date == "2026-10-27"


def test_model_sees_only_the_retrieved_text():
    llm = ScriptedLLM(answer())
    run(compose(llm, FOUND))
    prompt = llm.calls[0]["user"]
    for c in CHUNKS:
        assert c.text in prompt
    assert prompt.count("<source id=") == len(CHUNKS)
    assert "Use only facts stated in the sources" in llm.calls[0]["system"]


def test_empty_retrieval_says_cant_find_without_calling_the_model():
    llm = ScriptedLLM()
    out = run(compose(llm, EMPTY))
    assert not out.found and out.citations == []
    assert out.answer.startswith("I can't find that")
    assert llm.calls == []


def test_model_saying_not_answerable_gives_cant_find():
    out = run(compose(ScriptedLLM(answer(text="", ids=[], answerable=False)), FOUND))
    assert not out.found and "can't find" in out.answer


@pytest.mark.parametrize(
    "bad",
    [answer(ids=[7]), answer(ids=[]), answer(text=""), answer(ids=[0])],
    ids=["unknown-source", "no-citations", "empty-answer", "zero-id"],
)
def test_invalid_answer_is_retried(bad):
    llm = ScriptedLLM(bad, answer(ids=[2]))
    out = run(compose(llm, FOUND))
    assert out.found and [c.title for c in out.citations] == ["Annual cap"]
    assert "rejected" in llm.calls[1]["user"]


def test_two_failures_fall_back_to_cited_source_text():
    out = run(compose(ScriptedLLM(answer(ids=[9]), LLMError("timeout")), FOUND))
    assert out.found and out.fallback
    assert CHUNKS[0].text in out.answer
    assert out.citations and all(c.source_url.startswith("https://") for c in out.citations)


def test_duplicate_source_ids_are_cited_once():
    out = run(compose(ScriptedLLM(answer(ids=[1, 1, 2])), FOUND))
    assert len(out.citations) == 2
