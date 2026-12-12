"""Clarifying-question flow (story 3): find the one field we still need and ask for it.

Uses the Sprint 3 matcher (services/matching.py) to decide what is missing, so the
assistant and the form follow exactly the same rules. One question per turn.
"""
from dataclasses import dataclass
from typing import Optional

from services.matching import MatchResult, match_profile

# Ask in the order a person would naturally explain their situation.
FIELD_ORDER = ("intent", "nationality", "school", "program", "job_title", "offer_status", "current_status")

QUESTIONS = {
    "intent": "Are you hoping to study in the U.S. or to work there?",
    "nationality": "Which country are you a citizen of?",
    "school": "Which U.S. school or university are you planning to attend?",
    "program": "What program or degree will you be studying?",
    "job_title": "What job will you be doing in the U.S.?",
    "offer_status": "Do you have a job offer from a U.S. employer yet, or are you still looking or interviewing?",
    "current_status": "Where are you right now: in your home country, or already in the U.S. on a student, work or visitor visa?",
}

LABELS = {
    "intent": "Study or work",
    "nationality": "Nationality",
    "school": "School",
    "program": "Program",
    "job_title": "Job title",
    "offer_status": "Job offer",
    "current_status": "Current situation",
}


@dataclass(frozen=True)
class Clarification:
    field: str
    label: str
    question: str
    context: Optional[str] = None  # why we are asking, when the matcher gave a reason


def next_question(profile: dict, match: Optional[MatchResult] = None) -> Optional[Clarification]:
    """The single most useful field to ask for next, or None if the profile is complete and matched.

    current_status isn't used by the matcher but is required to save the profile, so it is
    asked last.
    """
    match = match or match_profile(profile)
    missing = {m.field: m for m in match.missing_fields}
    if not profile.get("current_status"):
        missing.setdefault("current_status", None)

    for field in FIELD_ORDER:
        if field in missing:
            detail = missing[field]
            question = QUESTIONS[field]
            context = None
            if field == "offer_status" and profile.get("offer_status") and profile["offer_status"] != "have_offer":
                # They answered, but without an offer the H-1B can't be matched.
                context = detail.message if detail else None
                question = "Let me know once you have a job offer - or, if you already do, just tell me."
            elif field == "nationality" and match.rule_id == "R1_us_citizen":
                context = match.reason
                question = "If you're not a U.S. citizen, which country are you a citizen of?"
            return Clarification(field=field, label=LABELS[field], question=question, context=context)
    return None
