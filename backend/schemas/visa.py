"""Pydantic schemas for API request/response models."""
import uuid
from datetime import datetime, date
from typing import Any, Optional

from pydantic import BaseModel, Field

from database.models import (
    ChangelogSeverity,
    EducationLevel,
    FeePayer,
    VisaCategory,
    VisaSubcategory,
)


# ---------------------------------------------------------------------------
# Visa schemas
# ---------------------------------------------------------------------------

class VisaBase(BaseModel):
    country: str
    visa_code: str
    visa_name: str
    category: VisaCategory
    subcategory: VisaSubcategory
    description: Optional[str] = None
    duration_months: Optional[int] = None
    is_renewable: bool = False
    leads_to_pr: bool = False
    processing_days_min: Optional[int] = None
    processing_days_max: Optional[int] = None
    quota_annual: Optional[int] = None
    source_url: Optional[str] = None


class VisaRead(VisaBase):
    id: uuid.UUID
    last_scraped: Optional[datetime] = None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class VisaWithDetails(VisaRead):
    requirements: list["RequirementRead"] = []
    fees: list["FeeRead"] = []


# ---------------------------------------------------------------------------
# Requirement schemas
# ---------------------------------------------------------------------------

class RequirementRead(BaseModel):
    id: uuid.UUID
    visa_id: uuid.UUID
    min_age: Optional[int] = None
    max_age: Optional[int] = None
    min_education: Optional[EducationLevel] = None
    min_experience_yrs: Optional[int] = None
    language_min_score: Optional[dict] = None
    min_funds_usd: Optional[float] = None
    eligible_nationalities: Optional[list[str]] = None
    ineligible_nationalities: Optional[list[str]] = None
    required_documents: Optional[dict] = None
    occupation_codes: Optional[list[str]] = None
    sponsor_required: bool
    job_offer_required: bool
    points_minimum: Optional[int] = None
    medical_required: bool
    police_clearance: bool

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Fee schemas
# ---------------------------------------------------------------------------

class FeeRead(BaseModel):
    id: uuid.UUID
    visa_id: uuid.UUID
    fee_type: str
    amount: float
    currency: str
    amount_usd: Optional[float] = None
    is_refundable: bool
    who_pays: FeePayer
    notes: Optional[str] = None
    effective_date: Optional[date] = None
    source_url: Optional[str] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Changelog schemas
# ---------------------------------------------------------------------------

class ChangelogRead(BaseModel):
    id: uuid.UUID
    visa_id: uuid.UUID
    field_changed: str
    old_value: Optional[dict] = None
    new_value: Optional[dict] = None
    changed_at: datetime
    detected_by: Optional[str] = None
    source_url: Optional[str] = None
    severity: ChangelogSeverity

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# User schemas
# ---------------------------------------------------------------------------

class UserCreate(BaseModel):
    email: str
    nationality: Optional[str] = None
    age: Optional[int] = None
    education: Optional[EducationLevel] = None
    experience_yrs: Optional[int] = None
    language_scores: Optional[dict] = None
    funds_usd: Optional[float] = None
    occupation: Optional[str] = None
    destination_countries: Optional[list[str]] = None
    visa_purpose: Optional[str] = None


class UserUpdate(BaseModel):
    nationality: Optional[str] = None
    age: Optional[int] = None
    education: Optional[EducationLevel] = None
    experience_yrs: Optional[int] = None
    language_scores: Optional[dict] = None
    funds_usd: Optional[float] = None
    occupation: Optional[str] = None
    destination_countries: Optional[list[str]] = None
    visa_purpose: Optional[str] = None
    saved_visas: Optional[list[uuid.UUID]] = None


class UserRead(BaseModel):
    id: uuid.UUID
    email: str
    nationality: Optional[str] = None
    age: Optional[int] = None
    education: Optional[EducationLevel] = None
    experience_yrs: Optional[int] = None
    language_scores: Optional[dict] = None
    funds_usd: Optional[float] = None
    occupation: Optional[str] = None
    destination_countries: Optional[list[str]] = None
    visa_purpose: Optional[str] = None
    saved_visas: Optional[list[uuid.UUID]] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Chat / message schemas
# ---------------------------------------------------------------------------

class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str
    metadata: Optional[dict] = None


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    user_id: Optional[uuid.UUID] = None
    user_profile: Optional[dict] = None


class ChatResponse(BaseModel):
    session_id: str
    message: str
    visa_results: Optional[list[dict]] = None
    sources: Optional[list[str]] = None
    intent: Optional[str] = None


# ---------------------------------------------------------------------------
# Search schemas
# ---------------------------------------------------------------------------

class VisaSearchParams(BaseModel):
    country: Optional[str] = None
    category: Optional[VisaCategory] = None
    subcategory: Optional[VisaSubcategory] = None
    query: Optional[str] = None
    nationality: Optional[str] = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class VisaSearchResponse(BaseModel):
    total: int
    page: int
    page_size: int
    results: list[VisaRead]


# ---------------------------------------------------------------------------
# Eligibility schemas
# ---------------------------------------------------------------------------

class EligibilityRequest(BaseModel):
    visa_id: uuid.UUID
    user_profile: dict


class EligibilityResponse(BaseModel):
    visa_id: uuid.UUID
    score: int = Field(ge=0, le=100)
    met_criteria: list[str]
    unmet_criteria: list[str]
    suggestions: list[str]


# ---------------------------------------------------------------------------
# Health schema
# ---------------------------------------------------------------------------

class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    redis: str
    timestamp: datetime


# Update forward refs
VisaWithDetails.model_rebuild()
