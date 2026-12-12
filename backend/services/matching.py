"""Rule-based visa matching (Sprint 3).

Maps a stored intake profile to F-1, H-1B or 'undetermined'. The rules are
documented in docs/matching-rules.md; keep the two in sync. Rules are checked
in order and the first one that applies wins. The matcher never guesses: if a
rule's required facts are missing, the result is 'undetermined' with the
missing fields listed.

Kept free of database/ORM imports so every branch can be unit tested.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from schemas.intake import Intent, OfferStatus, Sponsorship
from schemas.requirements import VisaType

RULES_VERSION = "2026-12-11"


class MatchStatus(str, Enum):
    matched = "matched"
    undetermined = "undetermined"


@dataclass(frozen=True)
class MissingField:
    field: str
    label: str
    message: str


@dataclass(frozen=True)
class MatchResult:
    status: MatchStatus
    rule_id: str
    reason: str
    visa_type: Optional[VisaType] = None
    missing_fields: list[MissingField] = field(default_factory=list)


_LABELS = {
    "nationality": "Nationality",
    "intent": "What you want to do",
    "school": "School / University",
    "program": "Program",
    "job_title": "Job title",
    "offer_status": "Job offer",
    "h1b_sponsor": "H-1B sponsorship",
}


def _value(profile: Any, name: str) -> Any:
    raw = profile.get(name) if isinstance(profile, dict) else getattr(profile, name, None)
    if isinstance(raw, str):
        raw = raw.strip() or None
    return raw


def _enum(enum_cls: type[Enum], raw: Any) -> Optional[Enum]:
    if raw is None or isinstance(raw, enum_cls):
        return raw
    try:
        return enum_cls(raw)
    except ValueError:
        return None


def _missing(name: str, message: str) -> MissingField:
    return MissingField(field=name, label=_LABELS[name], message=message)


def _required(profile: Any, names: tuple[str, ...]) -> list[MissingField]:
    return [
        _missing(n, f"{_LABELS[n]} is required.") for n in names if _value(profile, n) is None
    ]


def match_profile(profile: Any) -> MatchResult:
    """Apply the documented rules to a profile (an IntakeSubmission, IntakeRead or dict)."""
    # R0: no nationality -> cannot say whether a visa is needed at all.
    missing = _required(profile, ("nationality",))
    nationality = (_value(profile, "nationality") or "").upper()

    # R1: U.S. citizens do not need a U.S. visa.
    if nationality == "US":
        return MatchResult(
            status=MatchStatus.undetermined,
            rule_id="R1_us_citizen",
            reason="U.S. citizens do not need a U.S. visa to study or work in the United States.",
            missing_fields=[
                _missing("nationality", "Check your nationality: we only cover visas for non-U.S. citizens.")
            ],
        )

    intent = _enum(Intent, _value(profile, "intent"))
    if intent is None:
        # R2: intent decides which visa family applies.
        missing.append(_missing("intent", "Tell us whether you want to study or work."))
        return MatchResult(
            status=MatchStatus.undetermined,
            rule_id="R2_missing_intent",
            reason="We need to know whether you want to study or work.",
            missing_fields=missing,
        )

    if intent == Intent.study:
        # R3: study + school + program -> F-1.
        missing += _required(profile, ("school", "program"))
        if missing:
            return MatchResult(
                status=MatchStatus.undetermined,
                rule_id="R3_study_incomplete",
                reason="We need a few more answers before we can match you to the F-1 student visa.",
                missing_fields=missing,
            )
        return MatchResult(
            status=MatchStatus.matched,
            rule_id="R3_study_f1",
            reason="You want to study and named a school and program, which points to the F-1 student visa.",
            visa_type=VisaType.f1,
        )

    # R4: work + job title + confirmed job offer -> H-1B.
    missing += _required(profile, ("job_title",))
    offer = _enum(OfferStatus, _value(profile, "offer_status"))
    if offer is None:
        missing.append(_missing("offer_status", "Job offer is required."))
    elif offer != OfferStatus.have_offer:
        missing.append(
            _missing(
                "offer_status",
                "H-1B needs a U.S. employer to file a petition for you, so you need a job offer. "
                "Update your answer once you have one.",
            )
        )
    if missing:
        return MatchResult(
            status=MatchStatus.undetermined,
            rule_id="R4_work_incomplete",
            reason="We need a few more answers before we can match you to the H-1B work visa, "
            "which requires a confirmed job offer from a U.S. employer.",
            missing_fields=missing,
        )
    # R5: the employer can't or won't file an H-1B petition -> not H-1B. Only the employer
    # can file it, so the offer alone doesn't make H-1B a fit. Other visas are suggested
    # from the catalog (services/catalog.suggest).
    if _enum(Sponsorship, _value(profile, "h1b_sponsor")) == Sponsorship.no:
        return MatchResult(
            status=MatchStatus.undetermined,
            rule_id="R5_no_h1b_sponsor",
            reason="An H-1B can only be filed by your employer, and you said your employer can't sponsor one, "
            "so the H-1B doesn't fit. Other visas may: see the options below.",
        )
    return MatchResult(
        status=MatchStatus.matched,
        rule_id="R4_work_h1b",
        reason="You want to work and have a job offer, which points to the H-1B specialty occupation visa.",
        visa_type=VisaType.h1b,
    )
