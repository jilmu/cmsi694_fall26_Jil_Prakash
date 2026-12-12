"""Visa catalog schema (post-Sprint 5): every common U.S. visa, each entry cited.

Two tiers: F-1 and H-1B keep their full requirement checklists (data/requirements/);
every other visa has one catalog entry - who it is for, key requirements, who
applies, stay and dependents - taken from its official page. Same citation rules
as the checklists (https, .gov, real verified date).
"""
import re
from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from schemas.intake import COUNTRIES
from schemas.requirements import check_source_url, check_verified_date

_CODE = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,19}$")
TEXT_MAX = 400


class CatalogCategory(str, Enum):
    work = "work"
    study = "study"
    exchange = "exchange"
    visit = "visit"
    dependents = "dependents"
    green_card = "green_card"


CATEGORY_LABELS = {
    CatalogCategory.work: "Work",
    CatalogCategory.study: "Study",
    CatalogCategory.exchange: "Exchange and training",
    CatalogCategory.visit: "Visit",
    CatalogCategory.dependents: "Family members of visa holders",
    CatalogCategory.green_card: "Green cards (permanent residence)",
}


def _clean(v: object, field: str, max_len: int = TEXT_MAX) -> str:
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f"{field} is required")
    v = " ".join(v.split())
    if len(v) > max_len:
        raise ValueError(f"{field} must be at most {max_len} characters")
    return v


class CatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    category: CatalogCategory
    summary: str
    requirements: list[str]
    who_applies: Optional[str] = None
    stay: Optional[str] = None
    dependents: Optional[str] = None
    nationalities: Optional[list[str]] = None  # ISO codes when the visa is limited to them
    nationality_note: Optional[str] = None
    needs_job_offer: Optional[bool] = None
    full_checklist: bool = False  # F-1 and H-1B: full checklist in data/requirements/
    source_url: str
    source_title: str
    verified_date: date

    @field_validator("code")
    @classmethod
    def valid_code(cls, v: str) -> str:
        if not _CODE.match(v):
            raise ValueError("code must be upper-case letters, digits and hyphens, e.g. 'TN' or 'L-1A'")
        return v

    @field_validator("name", "summary", "source_title", mode="before")
    @classmethod
    def required_text(cls, v: object, info) -> str:
        return _clean(v, info.field_name)

    @field_validator("who_applies", "stay", "dependents", "nationality_note", mode="before")
    @classmethod
    def optional_text(cls, v: object, info) -> Optional[str]:
        return None if v is None else _clean(v, info.field_name)

    @field_validator("requirements", mode="before")
    @classmethod
    def valid_requirements(cls, v: object) -> list[str]:
        if not isinstance(v, list) or not 1 <= len(v) <= 6:
            raise ValueError("requirements must list 1 to 6 items")
        return [_clean(item, "requirement", 300) for item in v]

    @field_validator("nationalities")
    @classmethod
    def valid_nationalities(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        if v is None:
            return None
        bad = [c for c in v if c not in COUNTRIES]
        if bad or not v:
            raise ValueError(f"nationalities must be ISO 3166-1 alpha-2 codes, got {bad or v}")
        return v

    @field_validator("source_url", mode="before")
    @classmethod
    def valid_source(cls, v: object) -> str:
        return check_source_url(v)

    @field_validator("verified_date")
    @classmethod
    def valid_date(cls, v: date) -> date:
        return check_verified_date(v)


class Catalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entries: list[CatalogEntry]

    @model_validator(mode="after")
    def unique_codes(self) -> "Catalog":
        codes = [e.code for e in self.entries]
        dups = sorted({c for c in codes if codes.count(c) > 1})
        if dups:
            raise ValueError(f"duplicate codes: {', '.join(dups)}")
        if not self.entries:
            raise ValueError("catalog has no entries")
        return self


# --- API models ------------------------------------------------------------------

class CatalogGroup(BaseModel):
    key: CatalogCategory
    label: str
    entries: list[CatalogEntry]


class CatalogOut(BaseModel):
    categories: list[CatalogGroup]
    count: int


class Suggestion(BaseModel):
    code: str
    name: str
    category: CatalogCategory
    why: str
    condition: Optional[str] = None
    source_url: str
    source_title: str
    full_checklist: bool = False


class SuggestionsOut(BaseModel):
    profile_id: Optional[str] = None
    suggestions: list[Suggestion]
