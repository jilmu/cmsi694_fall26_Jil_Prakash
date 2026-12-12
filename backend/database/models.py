"""SQLModel database models matching the VisaPath schema exactly."""
import uuid
from datetime import datetime, date, timezone
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, Column, Enum as SAEnum, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB, ARRAY, TEXT
from sqlmodel import Field, Relationship, SQLModel
from pgvector.sqlalchemy import Vector

from schemas.intake import CurrentStatus, Intent, OfferStatus
from schemas.requirements import RequirementCategory, VisaType


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class VisaCategory(str, Enum):
    immigrant = "immigrant"
    non_immigrant = "non_immigrant"


class VisaSubcategory(str, Enum):
    work = "work"
    study = "study"
    tourist = "tourist"
    pr = "pr"
    family = "family"
    nomad = "nomad"
    transit = "transit"


class EducationLevel(str, Enum):
    none = "none"
    high_school = "high_school"
    diploma = "diploma"
    bachelor = "bachelor"
    master = "master"
    phd = "phd"


class FeePayer(str, Enum):
    applicant = "applicant"
    sponsor = "sponsor"
    employer = "employer"


class ChangelogSeverity(str, Enum):
    info = "info"
    warning = "warning"
    critical = "critical"


# ---------------------------------------------------------------------------
# Visa
# ---------------------------------------------------------------------------

class Visa(SQLModel, table=True):
    __tablename__ = "visas"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    country: str = Field(max_length=3, index=True)  # ISO 3166-1 alpha-3
    visa_code: str = Field(max_length=50, index=True)
    visa_name: str
    category: VisaCategory = Field(index=True)
    subcategory: VisaSubcategory = Field(index=True)
    description: Optional[str] = Field(default=None)
    duration_months: Optional[int] = Field(default=None)  # NULL = permanent
    is_renewable: bool = Field(default=False)
    leads_to_pr: bool = Field(default=False)
    processing_days_min: Optional[int] = Field(default=None)
    processing_days_max: Optional[int] = Field(default=None)
    quota_annual: Optional[int] = Field(default=None)  # NULL = uncapped
    source_url: Optional[str] = Field(default=None)
    last_scraped: Optional[datetime] = Field(default=None)
    is_active: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    embedding: Optional[Any] = Field(
        default=None,
        sa_column=Column(Vector(384), nullable=True),
    )

    # Relationships
    requirements: list["Requirement"] = Relationship(back_populates="visa")
    fees: list["Fee"] = Relationship(back_populates="visa")
    changelog: list["Changelog"] = Relationship(back_populates="visa")


# ---------------------------------------------------------------------------
# Requirement
# ---------------------------------------------------------------------------

class Requirement(SQLModel, table=True):
    __tablename__ = "requirements"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    visa_id: uuid.UUID = Field(foreign_key="visas.id", index=True)
    min_age: Optional[int] = Field(default=None)
    max_age: Optional[int] = Field(default=None)
    min_education: Optional[EducationLevel] = Field(default=None)
    min_experience_yrs: Optional[int] = Field(default=None)
    language_min_score: Optional[dict] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    min_funds_usd: Optional[float] = Field(default=None)
    eligible_nationalities: Optional[list[str]] = Field(
        default=None,
        sa_column=Column(ARRAY(TEXT), nullable=True),
    )
    ineligible_nationalities: Optional[list[str]] = Field(
        default=None,
        sa_column=Column(ARRAY(TEXT), nullable=True),
    )
    required_documents: Optional[dict] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    occupation_codes: Optional[list[str]] = Field(
        default=None,
        sa_column=Column(ARRAY(TEXT), nullable=True),
    )
    sponsor_required: bool = Field(default=False)
    job_offer_required: bool = Field(default=False)
    points_minimum: Optional[int] = Field(default=None)
    medical_required: bool = Field(default=False)
    police_clearance: bool = Field(default=False)

    # Relationships
    visa: Optional[Visa] = Relationship(back_populates="requirements")


# ---------------------------------------------------------------------------
# Fee
# ---------------------------------------------------------------------------

class Fee(SQLModel, table=True):
    __tablename__ = "fees"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    visa_id: uuid.UUID = Field(foreign_key="visas.id", index=True)
    fee_type: str = Field(max_length=100)
    amount: float
    currency: str = Field(max_length=3)
    amount_usd: Optional[float] = Field(default=None)
    is_refundable: bool = Field(default=False)
    who_pays: FeePayer = Field(default=FeePayer.applicant)
    notes: Optional[str] = Field(default=None)
    effective_date: Optional[date] = Field(default=None)
    source_url: Optional[str] = Field(default=None)

    # Relationships
    visa: Optional[Visa] = Relationship(back_populates="fees")


# ---------------------------------------------------------------------------
# Changelog
# ---------------------------------------------------------------------------

class Changelog(SQLModel, table=True):
    __tablename__ = "changelog"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    visa_id: uuid.UUID = Field(foreign_key="visas.id", index=True)
    field_changed: str = Field(max_length=100)
    old_value: Optional[dict] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    new_value: Optional[dict] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    changed_at: datetime = Field(default_factory=datetime.utcnow)
    detected_by: Optional[str] = Field(default=None)
    source_url: Optional[str] = Field(default=None)
    notified_users: Optional[list[str]] = Field(
        default=None,
        sa_column=Column(ARRAY(PG_UUID(as_uuid=True)), nullable=True),
    )
    severity: ChangelogSeverity = Field(default=ChangelogSeverity.info)

    # Relationships
    visa: Optional[Visa] = Relationship(back_populates="changelog")


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------

class User(SQLModel, table=True):
    __tablename__ = "users"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    email: str = Field(unique=True, index=True)
    nationality: Optional[str] = Field(default=None, max_length=2)
    age: Optional[int] = Field(default=None)
    education: Optional[EducationLevel] = Field(default=None)
    experience_yrs: Optional[int] = Field(default=None)
    language_scores: Optional[dict] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    funds_usd: Optional[float] = Field(default=None)
    occupation: Optional[str] = Field(default=None)
    destination_countries: Optional[list[str]] = Field(
        default=None,
        sa_column=Column(ARRAY(TEXT), nullable=True),
    )
    visa_purpose: Optional[str] = Field(default=None)
    saved_visas: Optional[list[str]] = Field(
        default=None,
        sa_column=Column(ARRAY(PG_UUID(as_uuid=True)), nullable=True),
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Intake submission (Sprint 1) — see docs/schema/intake.md
# ---------------------------------------------------------------------------

class IntakeSubmission(SQLModel, table=True):
    __tablename__ = "intake_submissions"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    session_id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), nullable=False, index=True),
    )
    nationality: str = Field(max_length=2)  # ISO 3166-1 alpha-2
    current_status: CurrentStatus
    intent: Intent = Field(index=True)

    # Study branch (required when intent = study)
    school: Optional[str] = Field(default=None, max_length=120)
    program: Optional[str] = Field(default=None, max_length=120)

    # Work branch (required when intent = work)
    job_title: Optional[str] = Field(default=None, max_length=120)
    offer_status: Optional[OfferStatus] = Field(default=None)
    # "yes" / "no" / "unsure": will the employer file an H-1B? (schemas.intake.Sponsorship)
    h1b_sponsor: Optional[str] = Field(default=None, max_length=10)

    # Naive UTC to match the TIMESTAMP (without time zone) column.
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    __table_args__ = (
        CheckConstraint(
            "(intent = 'study' AND school IS NOT NULL AND program IS NOT NULL"
            " AND job_title IS NULL AND offer_status IS NULL)"
            " OR (intent = 'work' AND job_title IS NOT NULL AND offer_status IS NOT NULL"
            " AND school IS NULL AND program IS NULL)",
            name="ck_intake_branch_fields",
        ),
    )


# ---------------------------------------------------------------------------
# Visa requirements knowledge base (Sprint 2) — see docs/schema/requirements.md
# ---------------------------------------------------------------------------

class VisaRequirement(SQLModel, table=True):
    __tablename__ = "visa_requirements"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    # Store enum values ("F-1"), not member names ("f1").
    visa_type: VisaType = Field(
        sa_column=Column(
            SAEnum(VisaType, name="visatype", values_callable=lambda e: [m.value for m in e]),
            nullable=False,
            index=True,
        )
    )
    category: RequirementCategory = Field(index=True)
    slug: str = Field(max_length=80)
    title: str = Field(max_length=120)
    text: str
    purpose: Optional[str] = Field(default=None)
    step_order: Optional[int] = Field(default=None)
    source_url: str
    source_title: str
    verified_date: date
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    __table_args__ = (
        UniqueConstraint("visa_type", "slug", name="uq_visa_requirement_slug"),
        UniqueConstraint("visa_type", "category", "step_order", name="uq_visa_requirement_step"),
        CheckConstraint(
            "(category = 'document') = (purpose IS NOT NULL)",
            name="ck_visa_requirement_purpose",
        ),
        CheckConstraint(
            "(category = 'process_step') = (step_order IS NOT NULL AND step_order >= 1)",
            name="ck_visa_requirement_step_order",
        ),
        CheckConstraint(
            "source_url LIKE 'https://%' AND verified_date IS NOT NULL",
            name="ck_visa_requirement_citation",
        ),
    )


# ---------------------------------------------------------------------------
# Match decision log (Sprint 3) — see docs/matching-rules.md
# ---------------------------------------------------------------------------

class MatchDecision(SQLModel, table=True):
    """One row per /api/match call, kept for later evaluation of the rules."""

    __tablename__ = "match_decisions"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    profile_id: uuid.UUID = Field(
        sa_column=Column(PG_UUID(as_uuid=True), nullable=False, index=True),
    )
    status: str = Field(max_length=20, index=True)  # matched | undetermined
    visa_type: Optional[str] = Field(default=None, max_length=20)  # plain text so new types need no migration
    rule_id: str = Field(max_length=40)
    rules_version: str = Field(max_length=20)
    missing_fields: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSONB().with_variant(JSON(), "sqlite"), nullable=False),
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


# ---------------------------------------------------------------------------
# Requirement embeddings (Sprint 4) — vector store for the retrieval agent
# ---------------------------------------------------------------------------

class RequirementEmbedding(SQLModel, table=True):
    """One embedding per visa_requirements entry, with the citation copied alongside it.

    Keyed by (visa_type, slug) rather than the requirement row ID, because the loader
    replaces rows on every run. content_hash lets scripts.embed_requirements skip
    entries whose text hasn't changed.
    """

    __tablename__ = "requirement_embeddings"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    visa_type: str = Field(max_length=20, index=True)
    slug: str = Field(max_length=80)
    category: str = Field(max_length=20)
    title: str
    text: str
    purpose: Optional[str] = Field(default=None)
    source_url: str
    source_title: str
    verified_date: date
    content_hash: str = Field(max_length=64)
    model: str = Field(max_length=80)
    embedding: Any = Field(sa_column=Column(Vector(384), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    __table_args__ = (UniqueConstraint("visa_type", "slug", name="uq_requirement_embedding_slug"),)


# ---------------------------------------------------------------------------
# Assistant sessions and traces (Sprint 5) — see docs/assistant.md
# ---------------------------------------------------------------------------

def _json_column() -> Column:
    return Column(JSONB().with_variant(JSON(), "sqlite"), nullable=False)


class AssistantSession(SQLModel, table=True):
    """One conversation: its own profile and state. Messages live in assistant_messages."""

    __tablename__ = "assistant_sessions"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    state: dict = Field(default_factory=dict, sa_column=_json_column())
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class AssistantMessage(SQLModel, table=True):
    __tablename__ = "assistant_messages"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    session_id: uuid.UUID = Field(sa_column=Column(PG_UUID(as_uuid=True), nullable=False, index=True))
    role: str = Field(max_length=10)  # user | assistant
    content: str
    # Assistant replies only: kind, citations, match, verification (the API reply minus state).
    meta: dict = Field(default_factory=dict, sa_column=_json_column())
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class TraceEvent(SQLModel, table=True):
    """One pipeline stage of one request. Holds summaries, not raw personal data (agents/tracing.py)."""

    __tablename__ = "trace_events"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    )
    session_id: uuid.UUID = Field(sa_column=Column(PG_UUID(as_uuid=True), nullable=False, index=True))
    request_id: uuid.UUID = Field(sa_column=Column(PG_UUID(as_uuid=True), nullable=False, index=True))
    seq: int
    stage: str = Field(max_length=30)
    status: str = Field(max_length=20, index=True)  # ok | error | declined | verify_failed | retry | fallback | skipped
    duration_ms: int = 0
    detail: dict = Field(default_factory=dict, sa_column=_json_column())
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None), index=True)
