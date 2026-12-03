"""Unit tests for intake validation rules (schemas/intake.py)."""
import uuid

import pytest
from pydantic import ValidationError

from schemas.intake import (
    COUNTRIES,
    TEXT_MAX_LEN,
    TEXT_MIN_LEN,
    IntakeCreate,
    Intent,
    OfferStatus,
    clean_text,
)

STUDY = {
    "nationality": "IN",
    "current_status": "in_home_country",
    "intent": "study",
    "school": "University of Toronto",
    "program": "M.S. Computer Science",
}
WORK = {
    "nationality": "BR",
    "current_status": "student_visa",
    "intent": "work",
    "job_title": "Software Engineer",
    "offer_status": "have_offer",
}


def errors_for(payload: dict) -> str:
    with pytest.raises(ValidationError) as exc:
        IntakeCreate(**payload)
    return str(exc.value)


# ---------------------------------------------------------------------------
# Valid inputs
# ---------------------------------------------------------------------------

class TestValid:
    def test_study_payload(self):
        m = IntakeCreate(**STUDY)
        assert m.intent == Intent.study
        assert m.school == "University of Toronto"
        assert m.job_title is None

    def test_work_payload(self):
        m = IntakeCreate(**WORK)
        assert m.intent == Intent.work
        assert m.offer_status == OfferStatus.have_offer

    def test_session_id_is_optional_and_parsed(self):
        sid = uuid.uuid4()
        assert IntakeCreate(**STUDY, session_id=str(sid)).session_id == sid
        assert IntakeCreate(**STUDY).session_id is None

    def test_nationality_normalized_to_uppercase(self):
        assert IntakeCreate(**{**STUDY, "nationality": " ca "}).nationality == "CA"

    def test_whitespace_trimmed_and_collapsed(self):
        m = IntakeCreate(**{**STUDY, "school": "  Univ.   of   Oxford  "})
        assert m.school == "Univ. of Oxford"

    @pytest.mark.parametrize(
        "text",
        ["St. John's College", "R&D Engineer", "C++ / C# Developer", "Université de Montréal",
         "MBA (Finance)", "東京大学", "Level 3: Analyst", "Data Scientist - ML"],
    )
    def test_special_characters_allowed(self, text):
        assert clean_text(text, "Field") == text

    def test_country_list_contains_real_countries_only(self):
        assert COUNTRIES["US"] == "United States"
        assert "IN" in COUNTRIES and "XK" in COUNTRIES
        assert "EU" not in COUNTRIES and "ZZ" not in COUNTRIES
        assert all(len(c) == 2 and c.isalpha() for c in COUNTRIES)


# ---------------------------------------------------------------------------
# Invalid inputs
# ---------------------------------------------------------------------------

class TestInvalid:
    @pytest.mark.parametrize("field", ["nationality", "current_status", "intent"])
    def test_basic_fields_required(self, field):
        payload = {k: v for k, v in STUDY.items() if k != field}
        assert field in errors_for(payload)

    @pytest.mark.parametrize("value", ["", "   ", "XX", "USA", "India", 42, None])
    def test_invalid_nationality(self, value):
        errors_for({**STUDY, "nationality": value})

    def test_invalid_current_status(self):
        errors_for({**STUDY, "current_status": "astronaut"})

    @pytest.mark.parametrize("value", ["travel", "STUDY", "", None])
    def test_invalid_intent(self, value):
        errors_for({**STUDY, "intent": value})

    @pytest.mark.parametrize("missing", ["school", "program"])
    def test_study_branch_requires_school_and_program(self, missing):
        payload = {k: v for k, v in STUDY.items() if k != missing}
        assert "required when intent is 'study'" in errors_for(payload)

    @pytest.mark.parametrize("missing", ["job_title", "offer_status"])
    def test_work_branch_requires_job_title_and_offer_status(self, missing):
        payload = {k: v for k, v in WORK.items() if k != missing}
        assert "required when intent is 'work'" in errors_for(payload)

    def test_study_rejects_work_fields(self):
        assert "not allowed when intent is 'study'" in errors_for({**STUDY, "job_title": "Engineer"})

    def test_work_rejects_study_fields(self):
        assert "not allowed when intent is 'work'" in errors_for({**WORK, "school": "MIT"})

    def test_invalid_offer_status(self):
        errors_for({**WORK, "offer_status": "maybe"})

    def test_unknown_fields_rejected(self):
        errors_for({**STUDY, "is_admin": True})

    @pytest.mark.parametrize("value", ["", "    ", "\t\n"])
    def test_blank_strings_rejected(self, value):
        assert "School is required" in errors_for({**STUDY, "school": value})

    @pytest.mark.parametrize(
        "value",
        ["<script>alert(1)</script>", "Robert'); DROP TABLE--;", "school_name", "Uni 🎓",
         "Null\x00byte", "a;b", 'say "hi"', "{json}"],
    )
    def test_unsupported_characters_rejected(self, value):
        assert "unsupported characters" in errors_for({**STUDY, "program": value})

    @pytest.mark.parametrize("value", ["---", "...", "()", "& /"])
    def test_punctuation_only_rejected(self, value):
        assert "must contain letters or numbers" in errors_for({**STUDY, "program": value})

    def test_non_string_text_rejected(self):
        assert "must be text" in errors_for({**STUDY, "school": 123})

    def test_invalid_session_id(self):
        errors_for({**STUDY, "session_id": "not-a-uuid"})


# ---------------------------------------------------------------------------
# Boundaries
# ---------------------------------------------------------------------------

class TestBoundaries:
    def test_min_length_accepted(self):
        assert clean_text("A" * TEXT_MIN_LEN, "Field") == "A" * TEXT_MIN_LEN

    def test_below_min_length_rejected(self):
        assert "at least" in errors_for({**STUDY, "school": "A" * (TEXT_MIN_LEN - 1)})

    def test_max_length_accepted(self):
        assert IntakeCreate(**{**STUDY, "school": "A" * TEXT_MAX_LEN}).school == "A" * TEXT_MAX_LEN

    def test_above_max_length_rejected(self):
        assert "at most" in errors_for({**STUDY, "school": "A" * (TEXT_MAX_LEN + 1)})

    def test_length_measured_after_trimming(self):
        padded = "  " + "A" * TEXT_MAX_LEN + "  "
        assert IntakeCreate(**{**STUDY, "school": padded}).school == "A" * TEXT_MAX_LEN
