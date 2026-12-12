"""Intake form schemas and validation rules (Sprint 1).

Kept free of database/ORM imports so the validation rules can be unit
tested in isolation (see tests/test_intake_validation.py).
"""
import re
import unicodedata
import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from babel import Locale
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Intent(str, Enum):
    study = "study"
    work = "work"


class CurrentStatus(str, Enum):
    in_home_country = "in_home_country"
    student_visa = "student_visa"
    work_visa = "work_visa"
    visitor_visa = "visitor_visa"
    permanent_resident = "permanent_resident"
    other = "other"


class OfferStatus(str, Enum):
    have_offer = "have_offer"
    interviewing = "interviewing"
    no_offer = "no_offer"


class Sponsorship(str, Enum):
    """Will the employer file an H-1B petition? Only asked when there is a job offer."""

    yes = "yes"
    no = "no"
    unsure = "unsure"


SPONSORSHIP_LABELS: dict[Sponsorship, str] = {
    Sponsorship.yes: "Yes, they will sponsor an H-1B",
    Sponsorship.no: "No, they can't or won't sponsor an H-1B",
    Sponsorship.unsure: "I'm not sure",
}

CURRENT_STATUS_LABELS: dict[CurrentStatus, str] = {
    CurrentStatus.in_home_country: "Living in my home country",
    CurrentStatus.student_visa: "On a student visa abroad",
    CurrentStatus.work_visa: "On a work visa abroad",
    CurrentStatus.visitor_visa: "On a visitor / tourist visa abroad",
    CurrentStatus.permanent_resident: "Permanent resident abroad",
    CurrentStatus.other: "Other",
}

OFFER_STATUS_LABELS: dict[OfferStatus, str] = {
    OfferStatus.have_offer: "I have a job offer",
    OfferStatus.interviewing: "Interviewing / offer pending",
    OfferStatus.no_offer: "No offer yet",
}

INTENT_LABELS: dict[Intent, str] = {
    Intent.study: "Study",
    Intent.work: "Work",
}

# ISO 3166-1 alpha-2 codes -> English names (from CLDR via babel).
# Babel also lists regions ("001", "150") and pseudo-codes; keep only real countries.
_NON_COUNTRY_CODES = {"EU", "EZ", "UN", "QO", "XA", "XB", "ZZ"}
COUNTRIES: dict[str, str] = dict(
    sorted(
        (
            (code, name)
            for code, name in Locale("en").territories.items()
            if len(code) == 2 and code.isalpha() and code not in _NON_COUNTRY_CODES
        ),
        key=lambda item: item[1],
    )
)


# ---------------------------------------------------------------------------
# Free-text rules
# ---------------------------------------------------------------------------

TEXT_MIN_LEN = 2
TEXT_MAX_LEN = 120

# Letters (any script), digits, spaces and common punctuation found in
# school / program / job names, e.g. "St. John's", "M.S. (Computer Science)",
# "R&D Engineer", "C++ Developer", "Université de Montréal".
_ALLOWED_TEXT = re.compile(r"^[\w\s&'’.,\-()/+#:]+$")


def clean_text(value: object, field_label: str) -> str:
    """Normalize and validate a free-text field. Raises ValueError with a user-facing message."""
    if not isinstance(value, str):
        raise ValueError(f"{field_label} must be text")
    value = unicodedata.normalize("NFC", value)
    value = " ".join(value.split())  # trim + collapse internal whitespace
    if not value:
        raise ValueError(f"{field_label} is required")
    if len(value) < TEXT_MIN_LEN:
        raise ValueError(f"{field_label} must be at least {TEXT_MIN_LEN} characters")
    if len(value) > TEXT_MAX_LEN:
        raise ValueError(f"{field_label} must be at most {TEXT_MAX_LEN} characters")
    if "_" in value or not _ALLOWED_TEXT.match(value):
        raise ValueError(
            f"{field_label} contains unsupported characters "
            "(letters, numbers, spaces and & ' . , - ( ) / + # : are allowed)"
        )
    if not any(ch.isalnum() for ch in value):
        raise ValueError(f"{field_label} must contain letters or numbers")
    return value


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------

_STUDY_FIELDS = ("school", "program")
_WORK_FIELDS = ("job_title", "offer_status")
_FIELD_LABELS = {
    "school": "School",
    "program": "Program",
    "job_title": "Job title",
    "offer_status": "Offer status",
    "h1b_sponsor": "H-1B sponsorship",
}


class IntakeCreate(BaseModel):
    """Payload for POST /api/intake."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    session_id: Optional[uuid.UUID] = None
    nationality: str
    current_status: CurrentStatus
    intent: Intent

    # Study branch
    school: Optional[str] = None
    program: Optional[str] = None

    # Work branch
    job_title: Optional[str] = None
    offer_status: Optional[OfferStatus] = None
    h1b_sponsor: Optional[Sponsorship] = None  # optional; "no" rules out the H-1B match

    @field_validator("nationality", mode="before")
    @classmethod
    def validate_nationality(cls, v: object) -> str:
        if not isinstance(v, str) or not v.strip():
            raise ValueError("Nationality is required")
        code = v.strip().upper()
        if code not in COUNTRIES:
            raise ValueError("Nationality must be a valid ISO 3166-1 alpha-2 country code")
        return code

    @field_validator("school", "program", "job_title", mode="before")
    @classmethod
    def validate_text(cls, v: object, info) -> Optional[str]:
        if v is None:
            return None
        return clean_text(v, _FIELD_LABELS[info.field_name])

    @model_validator(mode="after")
    def check_branch(self) -> "IntakeCreate":
        required, forbidden = (
            (_STUDY_FIELDS, _WORK_FIELDS)
            if self.intent == Intent.study
            else (_WORK_FIELDS, _STUDY_FIELDS)
        )
        missing = [f for f in required if getattr(self, f) is None]
        if missing:
            labels = ", ".join(_FIELD_LABELS[f] for f in missing)
            raise ValueError(f"{labels} required when intent is '{self.intent.value}'")
        extra = [f for f in forbidden if getattr(self, f) is not None]
        if self.intent == Intent.study and self.h1b_sponsor is not None:
            extra.append("h1b_sponsor")
        if extra:
            labels = ", ".join(_FIELD_LABELS[f] for f in extra)
            raise ValueError(f"{labels} not allowed when intent is '{self.intent.value}'")
        return self


    def to_record(self) -> dict:
        """Fields for an IntakeSubmission row (enums the DB stores as text become plain strings)."""
        data = self.model_dump(exclude={"session_id"})
        data["h1b_sponsor"] = self.h1b_sponsor.value if self.h1b_sponsor else None
        return data


class IntakeCreated(BaseModel):
    """Confirmation returned after a submission is stored."""

    id: uuid.UUID
    session_id: uuid.UUID
    created_at: datetime
    message: str = "Intake submission stored"


class IntakeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    nationality: str
    current_status: CurrentStatus
    intent: Intent
    school: Optional[str] = None
    program: Optional[str] = None
    job_title: Optional[str] = None
    offer_status: Optional[OfferStatus] = None
    h1b_sponsor: Optional[Sponsorship] = None
    created_at: datetime


class Option(BaseModel):
    value: str
    label: str


class IntakeOptions(BaseModel):
    countries: list[Option]
    current_statuses: list[Option]
    intents: list[Option]
    offer_statuses: list[Option]
    sponsorship_statuses: list[Option] = []
    text_min_length: int = TEXT_MIN_LEN
    text_max_length: int = TEXT_MAX_LEN


def build_options() -> IntakeOptions:
    return IntakeOptions(
        countries=[Option(value=c, label=n) for c, n in COUNTRIES.items()],
        current_statuses=[Option(value=s.value, label=l) for s, l in CURRENT_STATUS_LABELS.items()],
        intents=[Option(value=i.value, label=l) for i, l in INTENT_LABELS.items()],
        offer_statuses=[Option(value=o.value, label=l) for o, l in OFFER_STATUS_LABELS.items()],
        sponsorship_statuses=[Option(value=o.value, label=l) for o, l in SPONSORSHIP_LABELS.items()],
    )
