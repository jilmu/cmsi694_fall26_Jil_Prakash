"""Visa requirements knowledge base schemas and validation rules (Sprint 2).

Kept free of database/ORM imports so the rules can be unit tested in isolation
and reused by scripts/check_citations.py.
"""
import re
import uuid
from datetime import date
from enum import Enum
from typing import Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from schemas.intake import clean_text


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class VisaType(str, Enum):
    f1 = "F-1"
    h1b = "H-1B"


class RequirementCategory(str, Enum):
    eligibility = "eligibility"
    document = "document"
    process_step = "process_step"


def parse_visa_type(raw: str) -> Optional[VisaType]:
    """Map user-facing spellings ("F-1", "f1", "F 1") to a VisaType; None if unsupported."""
    key = re.sub(r"[^A-Z0-9]", "", raw.upper())
    for vt in VisaType:
        if re.sub(r"[^A-Z0-9]", "", vt.value) == key:
            return vt
    return None


# ---------------------------------------------------------------------------
# Citation rules
# ---------------------------------------------------------------------------

def check_source_url(value: object) -> str:
    """Require an https link on an official U.S. government (.gov) domain."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("source_url is required")
    url = value.strip()
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValueError("source_url must use https")
    host = (parsed.hostname or "").lower()
    if not (host == "gov" or host.endswith(".gov")):
        raise ValueError("source_url must be an official .gov page")
    return url


def check_verified_date(value: date) -> date:
    if value > date.today():
        raise ValueError("verified_date cannot be in the future")
    return value


_SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TEXT_MAX_LEN = 600


# ---------------------------------------------------------------------------
# Dataset entry (one row of data/requirements/<visa>.json)
# ---------------------------------------------------------------------------

class RequirementEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    category: RequirementCategory
    title: str
    text: str
    purpose: Optional[str] = None
    step_order: Optional[int] = None
    source_url: str
    source_title: str
    verified_date: date

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        if not _SLUG.match(v):
            raise ValueError("slug must be lowercase words separated by hyphens")
        return v

    @field_validator("title", mode="before")
    @classmethod
    def validate_title(cls, v: object) -> str:
        return clean_text(v, "Title")

    @field_validator("text", "purpose", "source_title", mode="before")
    @classmethod
    def validate_long_text(cls, v: object, info) -> Optional[str]:
        if v is None and info.field_name == "purpose":
            return None
        if not isinstance(v, str) or not v.strip():
            raise ValueError(f"{info.field_name} is required")
        v = " ".join(v.split())
        if len(v) > TEXT_MAX_LEN:
            raise ValueError(f"{info.field_name} must be at most {TEXT_MAX_LEN} characters")
        return v

    @field_validator("source_url", mode="before")
    @classmethod
    def validate_source_url(cls, v: object) -> str:
        return check_source_url(v)

    @field_validator("verified_date")
    @classmethod
    def validate_verified_date(cls, v: date) -> date:
        return check_verified_date(v)

    @model_validator(mode="after")
    def check_category_fields(self) -> "RequirementEntry":
        if self.category == RequirementCategory.document and not self.purpose:
            raise ValueError("document entries need a purpose")
        if self.category != RequirementCategory.document and self.purpose:
            raise ValueError("only document entries have a purpose")
        if self.category == RequirementCategory.process_step:
            if self.step_order is None or self.step_order < 1:
                raise ValueError("process steps need a step_order of 1 or more")
        elif self.step_order is not None:
            raise ValueError("only process steps have a step_order")
        return self


class RequirementDataset(BaseModel):
    """A whole data file for one visa type."""

    model_config = ConfigDict(extra="forbid")

    visa_type: VisaType
    entries: list[RequirementEntry]

    @model_validator(mode="after")
    def check_dataset(self) -> "RequirementDataset":
        if not self.entries:
            raise ValueError("dataset has no entries")

        slugs = [e.slug for e in self.entries]
        dup_slugs = sorted({s for s in slugs if slugs.count(s) > 1})
        if dup_slugs:
            raise ValueError(f"duplicate slugs: {', '.join(dup_slugs)}")

        seen: dict[tuple, str] = {}
        for e in self.entries:
            key = (e.category, e.title.casefold())
            if key in seen:
                raise ValueError(f"duplicate {e.category.value} title: {e.title!r}")
            seen[key] = e.slug

        orders = sorted(
            e.step_order for e in self.entries if e.category == RequirementCategory.process_step
        )
        if orders and orders != list(range(1, len(orders) + 1)):
            raise ValueError(f"process steps must be numbered 1..{len(orders)} with no gaps, got {orders}")

        missing = {c for c in RequirementCategory} - {e.category for e in self.entries}
        if missing:
            raise ValueError(f"dataset is missing categories: {', '.join(sorted(c.value for c in missing))}")
        return self


# ---------------------------------------------------------------------------
# API response models
# ---------------------------------------------------------------------------

class RequirementItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    title: str
    text: str
    purpose: Optional[str] = None
    step_order: Optional[int] = None
    source_url: str
    source_title: str
    verified_date: date


class RequirementCounts(BaseModel):
    eligibility: int
    documents: int
    process_steps: int


class VisaRequirementsResponse(BaseModel):
    visa_type: VisaType
    eligibility: list[RequirementItem]
    documents: list[RequirementItem]
    process_steps: list[RequirementItem]
    counts: RequirementCounts
    last_verified: date


class SupportedVisaType(BaseModel):
    visa_type: VisaType
    entry_count: int


class SupportedVisaTypesResponse(BaseModel):
    visa_types: list[SupportedVisaType]
