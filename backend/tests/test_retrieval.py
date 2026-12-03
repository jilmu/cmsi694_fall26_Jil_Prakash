"""Story 5: retrieval returns relevant cited chunks, or nothing below the threshold.

Uses the real embedding model on the real dataset (same cosine math as pgvector).
Skipped if fastembed isn't installed.
"""
import asyncio

import pytest

from agents.retrieval import retrieve
from config import settings
from tests.fakes import memory_store
from tests.retrieval_questions import IN_SCOPE, OUT_OF_SCOPE

pytest.importorskip("fastembed")


@pytest.fixture(scope="module")
def setup():
    from agents.embeddings import FastEmbedEmbedder

    embedder = FastEmbedEmbedder()
    return embedder, memory_store(embedder)


def ask(setup, question, visa):
    embedder, store = setup
    return asyncio.run(retrieve(question, visa, embedder=embedder, store=store))


def test_question_sets_are_big_enough():
    assert len(IN_SCOPE) >= 10 and len(OUT_OF_SCOPE) >= 5


@pytest.mark.parametrize("visa,question,expected", IN_SCOPE, ids=[q[:40] for _, q, _ in IN_SCOPE])
def test_in_scope_questions_retrieve_a_relevant_chunk(setup, visa, question, expected):
    r = ask(setup, question, visa)
    assert r.found
    slugs = {c.slug for c in r.chunks}
    assert slugs & expected, f"got {slugs}"
    assert len(r.chunks) <= settings.retrieval_top_k
    for c in r.chunks:
        assert c.visa_type == visa
        assert c.source_url.startswith("https://") and c.verified_date
        assert c.score >= settings.retrieval_min_score


@pytest.mark.parametrize("visa,question", OUT_OF_SCOPE, ids=[q[:40] for _, q in OUT_OF_SCOPE])
def test_out_of_scope_questions_return_not_found(setup, visa, question):
    r = ask(setup, question, visa)
    assert not r.found and r.chunks == []
    assert r.best_score < settings.retrieval_min_score


def test_results_are_sorted_and_scoped_to_the_visa(setup):
    r = ask(setup, "What documents do I need?", "H-1B")
    scores = [c.score for c in r.chunks]
    assert scores == sorted(scores, reverse=True)
    assert {c.visa_type for c in r.chunks} == {"H-1B"}
