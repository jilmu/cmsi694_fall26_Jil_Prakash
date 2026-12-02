"""Unit tests for every branch of the rule-based matcher (docs/matching-rules.md)."""
from types import SimpleNamespace

import pytest

from schemas.intake import CurrentStatus, Intent, OfferStatus
from schemas.requirements import VisaType
from services.matching import MatchStatus, match_profile

STUDENT = {
    "nationality": "IN",
    "current_status": "in_home_country",
    "intent": "study",
    "school": "University of Toronto",
    "program": "M.S. Computer Science",
}
WORKER = {
    "nationality": "IN",
    "current_status": "student_visa",
    "intent": "work",
    "job_title": "Software Engineer",
    "offer_status": "have_offer",
}


def missing(result) -> list[str]:
    return [m.field for m in result.missing_fields]


# --- matches -----------------------------------------------------------------

def test_study_with_program_returns_f1():
    r = match_profile(STUDENT)
    assert (r.status, r.visa_type, r.rule_id) == (MatchStatus.matched, VisaType.f1, "R3_study_f1")
    assert r.missing_fields == []


def test_work_with_offer_returns_h1b():
    r = match_profile(WORKER)
    assert (r.status, r.visa_type, r.rule_id) == (MatchStatus.matched, VisaType.h1b, "R4_work_h1b")
    assert r.missing_fields == []


def test_accepts_orm_like_objects_with_enums():
    profile = SimpleNamespace(
        nationality="BR", current_status=CurrentStatus.other, intent=Intent.work,
        school=None, program=None, job_title="Data Analyst", offer_status=OfferStatus.have_offer,
    )
    assert match_profile(profile).visa_type == VisaType.h1b


@pytest.mark.parametrize("current_status", [s.value for s in CurrentStatus])
def test_current_status_does_not_change_the_match(current_status):
    assert match_profile({**STUDENT, "current_status": current_status}).visa_type == VisaType.f1


def test_lowercase_nationality_is_accepted():
    assert match_profile({**WORKER, "nationality": "in"}).visa_type == VisaType.h1b


# --- undetermined: never a guess ----------------------------------------------

@pytest.mark.parametrize("offer", ["interviewing", "no_offer"])
def test_work_without_confirmed_offer_is_undetermined(offer):
    r = match_profile({**WORKER, "offer_status": offer})
    assert r.status == MatchStatus.undetermined and r.visa_type is None
    assert r.rule_id == "R4_work_incomplete"
    assert missing(r) == ["offer_status"]
    assert "job offer" in r.missing_fields[0].message


def test_work_missing_offer_status():
    r = match_profile({**WORKER, "offer_status": None})
    assert missing(r) == ["offer_status"] and r.visa_type is None


def test_work_missing_job_title_and_offer():
    r = match_profile({**WORKER, "job_title": None, "offer_status": "no_offer"})
    assert missing(r) == ["job_title", "offer_status"]


@pytest.mark.parametrize("field", ["school", "program"])
def test_study_missing_field_is_undetermined(field):
    r = match_profile({**STUDENT, field: None})
    assert r.status == MatchStatus.undetermined and r.visa_type is None
    assert r.rule_id == "R3_study_incomplete"
    assert missing(r) == [field]


def test_study_missing_both_fields():
    assert missing(match_profile({**STUDENT, "school": None, "program": None})) == ["school", "program"]


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_whitespace_only_text_counts_as_missing(blank):
    assert missing(match_profile({**STUDENT, "program": blank})) == ["program"]
    assert missing(match_profile({**WORKER, "job_title": blank})) == ["job_title"]


@pytest.mark.parametrize("intent", [None, "", "tourism", "STUDY "])
def test_missing_or_unknown_intent_is_undetermined(intent):
    r = match_profile({**STUDENT, "intent": intent})
    assert r.status == MatchStatus.undetermined and r.rule_id == "R2_missing_intent"
    assert missing(r) == ["intent"]


def test_missing_nationality_is_reported():
    r = match_profile({**STUDENT, "nationality": None})
    assert r.status == MatchStatus.undetermined and missing(r) == ["nationality"]


def test_empty_profile_lists_everything_needed_to_continue():
    r = match_profile({})
    assert r.status == MatchStatus.undetermined
    assert missing(r) == ["nationality", "intent"]


def test_us_citizen_is_undetermined():
    r = match_profile({**WORKER, "nationality": "us"})
    assert r.status == MatchStatus.undetermined and r.rule_id == "R1_us_citizen"
    assert missing(r) == ["nationality"]


def test_branch_fields_from_other_intent_are_ignored():
    # A work profile with stray study fields must still follow the work rules.
    r = match_profile({**WORKER, "offer_status": "no_offer", "school": "MIT", "program": "PhD"})
    assert r.visa_type is None and missing(r) == ["offer_status"]


def test_every_undetermined_result_has_a_message_per_field():
    for profile in ({}, {**WORKER, "offer_status": "no_offer"}, {**STUDENT, "school": None}):
        r = match_profile(profile)
        assert r.reason
        assert all(m.label and m.message for m in r.missing_fields)
