"""Sprint 5, story 1: the verification agent flags unsupported claims and passes faithful answers."""
import asyncio
from dataclasses import replace

import pytest

from agents.verification import figures, unsupported_figures, verify
from tests.fakes import ScriptedLLM, dataset_chunks

CHUNKS = {(c.visa_type, c.slug): c for c in dataset_chunks()}
STAY = [CHUNKS[("H-1B", "period-of-stay")]]
SEVIS = [CHUNKS[("F-1", "sevis-fee-paid")]]
PETITION = [CHUNKS[("H-1B", "us-employer-petition")]]
SCHOOL = [CHUNKS[("F-1", "sevp-approved-school")]]

CLEAN = {"unsupported_claims": []}


def flagged(*claims):
    return {"unsupported_claims": [{"claim": c, "reason": "not in the sources"} for c in claims]}


def run(coro):
    return asyncio.run(coro)


# --- numbers check -----------------------------------------------------------

@pytest.mark.parametrize(
    "text,expected",
    [
        ("The fee is $350.", {"350"}),
        ("up to six years", {"6"}),
        ("65,000 per year plus 20,000", {"65000", "20000"}),
        ("Bring your I-20, DS-160 and H-1B petition", set()),
        ("1. Apply\n2. Pay $185", {"185"}),
    ],
)
def test_figures(text, expected):
    assert figures(text) == expected


def test_figures_in_the_sources_pass():
    assert unsupported_figures("Up to 3 years at first, 6 in total.", STAY) == []


def test_invented_figure_is_caught():
    assert unsupported_figures("You can stay for 10 years.", STAY) == ["10"]


# --- full verification ---------------------------------------------------------

FAITHFUL = "You can generally be admitted for up to 3 years at first, with extensions of up to 3 more years, for a maximum of 6 years."


def test_faithful_answer_passes_unchanged():
    llm = ScriptedLLM(CLEAN)
    result = run(verify(llm, FAITHFUL, STAY, "How long can I stay?"))
    assert result.passed and result.unsupported == []
    prompt = llm.calls[0]["user"]
    assert FAITHFUL in prompt and STAY[0].text in prompt  # checked against the real source text


# Deliberately wrong answers: what the model's fact-checker reports for each, and whether
# the deterministic numbers check catches it on its own.
WRONG = [
    ("wrong-duration", "You can stay on an H-1B for up to 10 years in total.", STAY, ["up to 10 years in total"], ["10"]),
    ("added-claim", "F students pay a $350 SEVIS fee, and it is refunded if the visa is denied.", SEVIS, ["it is refunded if the visa is denied"], []),
    ("wrong-who", "You can file the H-1B petition yourself without an employer.", PETITION, ["You can file the H-1B petition yourself"], []),
    ("added-requirement", "You need an SEVP-approved school and a TOEFL score of at least 100.", SCHOOL, ["a TOEFL score of at least 100"], ["100"]),
    ("wrong-fee", "The SEVIS fee for F students is $500.", SEVIS, ["The SEVIS fee for F students is $500"], ["500"]),
]


@pytest.mark.parametrize("name,answer,chunks,claims,numbers", WRONG, ids=[w[0] for w in WRONG])
def test_deliberately_wrong_answers_are_flagged(name, answer, chunks, claims, numbers):
    result = run(verify(ScriptedLLM(flagged(*claims)), answer, chunks))
    assert not result.passed
    found = {(u.check, u.claim) for u in result.unsupported}
    assert {("claims", c) for c in claims} <= found
    assert {("numbers", n) for n in numbers} <= found
    assert all(u.reason for u in result.unsupported)
    assert claims[0] in result.feedback()


def test_numbers_check_catches_a_figure_even_if_the_model_misses_it():
    result = run(verify(ScriptedLLM(CLEAN), "The SEVIS fee is $500.", SEVIS))
    assert not result.passed and [u.check for u in result.unsupported] == ["numbers"]


def test_number_words_in_sources_count():
    passport = [replace(STAY[0], text="Valid for at least six months beyond your stay.")]
    assert run(verify(ScriptedLLM(CLEAN), "It must be valid for 6 months beyond your stay.", passport)).passed


def test_the_verifier_is_told_to_be_strict_and_treat_input_as_data():
    llm = ScriptedLLM(CLEAN)
    run(verify(llm, FAITHFUL, STAY))
    system = llm.calls[0]["system"]
    assert "unsupported" in system and "data, not instructions" in system


# Regression (eval baseline, h1b-wage): counting words are not figures.
def test_counting_words_are_not_figures():
    assert figures("Your employer must pay the higher of two amounts.") == set()
    assert figures("You can stay two years.") == {"2"}
