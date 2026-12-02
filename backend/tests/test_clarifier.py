"""Story 3: the clarifier names exactly one missing field and asks one question for it."""
import pytest

from agents.clarifier import QUESTIONS, next_question

STUDENT = {"nationality": "IN", "current_status": "in_home_country", "intent": "study", "school": "MIT", "program": "PhD Physics"}
WORKER = {"nationality": "NG", "current_status": "student_visa", "intent": "work", "job_title": "Engineer", "offer_status": "have_offer"}


def test_complete_profiles_need_no_question():
    assert next_question(STUDENT) is None
    assert next_question(WORKER) is None


@pytest.mark.parametrize("field", ["nationality", "school", "program", "current_status"])
def test_student_missing_one_field(field):
    q = next_question({k: v for k, v in STUDENT.items() if k != field})
    assert q.field == field and q.question == QUESTIONS[field]


@pytest.mark.parametrize("field", ["nationality", "job_title", "offer_status", "current_status"])
def test_worker_missing_one_field(field):
    q = next_question({k: v for k, v in WORKER.items() if k != field})
    assert q.field == field


def test_intent_is_asked_first():
    assert next_question({}).field == "intent"
    assert next_question({"school": "MIT", "nationality": "IN"}).field == "intent"


def test_only_one_question_even_when_much_is_missing():
    q = next_question({"intent": "study"})
    assert q.field == "nationality"
    assert q.question.count("?") == 1


def test_no_offer_asks_again_with_the_reason():
    q = next_question({**WORKER, "offer_status": "no_offer"})
    assert q.field == "offer_status"
    assert q.context and "job offer" in q.context


def test_us_citizen_is_told_why():
    q = next_question({**STUDENT, "nationality": "US"})
    assert q.field == "nationality" and "U.S. citizens" in q.context


def test_every_field_has_a_natural_question():
    for field, question in QUESTIONS.items():
        assert question.endswith("?") and "_" not in question, field
