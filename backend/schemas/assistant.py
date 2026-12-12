"""Request/response models for POST /api/assistant/message (Sprint 4)."""
import uuid
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.catalog import Suggestion

MESSAGE_MAX_LEN = 1000


class ReplyKind(str, Enum):
    clarify = "clarify"            # asked one follow-up question for a missing field
    matched = "matched"            # profile complete and matched to a visa
    no_match = "no_match"          # profile complete but no visa fits yet
    answer = "answer"              # grounded, cited answer to a question
    not_found = "not_found"        # question in scope but the sources don't cover it
    declined = "declined"          # guardrail: legal advice, odds, unsupported visa, ...
    use_form = "use_form"          # couldn't understand / AI unavailable: use the structured form
    unverified = "unverified"      # Sprint 5: answer failed verification twice; sources only
    suggestions = "suggestions"    # other visas to look into (visa catalog), with their conditions


class AssistantState(BaseModel):
    """Conversation state, stored server-side per session (assistant_sessions.state)."""

    model_config = ConfigDict(extra="forbid")

    profile: dict[str, str] = Field(default_factory=dict)
    asking_for: Optional[str] = None       # field the last clarifying question asked about
    pending_question: Optional[str] = None  # a question to answer once we know the visa
    profile_id: Optional[uuid.UUID] = None  # stored intake_submissions row for the current profile
    visa_type: Optional[str] = None         # matched visa, once known
    excluded_visas: list[str] = Field(default_factory=list)  # visas they said they can't use


class AssistantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    session_id: Optional[uuid.UUID] = None  # omit to start a new conversation

    @field_validator("message")
    @classmethod
    def valid_message(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Message is required")
        if len(v) > MESSAGE_MAX_LEN:
            raise ValueError(f"Message must be at most {MESSAGE_MAX_LEN} characters")
        return v


class CitationOut(BaseModel):
    title: str
    source_title: str
    source_url: str
    verified_date: str


class MatchOut(BaseModel):
    status: str
    visa_type: Optional[str] = None
    profile_id: uuid.UUID
    reason: str


class AskedField(BaseModel):
    field: str
    label: str


class VerificationOut(BaseModel):
    # verified: passed first time; regenerated: passed after one retry; unverified: failed
    # twice or couldn't run (reply is sources only); quoted: source text shown verbatim.
    status: str
    detail: Optional[str] = None


class AssistantReply(BaseModel):
    kind: ReplyKind
    reply: str
    citations: list[CitationOut] = []
    match: Optional[MatchOut] = None
    asked: Optional[AskedField] = None
    guardrail: Optional[str] = None
    verification: Optional[VerificationOut] = None
    suggestions: list[Suggestion] = []  # other visas worth a look (visa catalog)
    session_id: Optional[uuid.UUID] = None
    request_id: Optional[uuid.UUID] = None
    state: AssistantState


FEEDBACK_COMMENT_MAX_LEN = 500


class FeedbackRequest(BaseModel):
    """Thumbs up/down on one assistant reply (post-Sprint 5), to find wrong answers fast."""

    model_config = ConfigDict(extra="forbid")

    session_id: uuid.UUID
    request_id: uuid.UUID
    helpful: bool
    comment: Optional[str] = None

    @field_validator("comment")
    @classmethod
    def valid_comment(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = " ".join(v.split())
        if len(v) > FEEDBACK_COMMENT_MAX_LEN:
            raise ValueError(f"Comment must be at most {FEEDBACK_COMMENT_MAX_LEN} characters")
        return v or None


class FeedbackOut(BaseModel):
    recorded: bool = True


class HistoryMessage(BaseModel):
    role: str
    content: str
    reply: Optional[AssistantReply] = None  # full reply for assistant turns


class SessionOut(BaseModel):
    session_id: uuid.UUID
    state: AssistantState
    messages: list[HistoryMessage]
