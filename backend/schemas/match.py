"""Response models for GET /api/match/{profile_id} (Sprint 3)."""
import uuid
from typing import Optional

from pydantic import BaseModel

from schemas.catalog import Suggestion
from schemas.requirements import VisaType
from services.matching import MatchResult, MatchStatus


class MissingFieldOut(BaseModel):
    field: str
    label: str
    message: str


class MatchResponse(BaseModel):
    profile_id: uuid.UUID
    decision_id: uuid.UUID
    status: MatchStatus
    visa_type: Optional[VisaType] = None
    rule_id: str
    rules_version: str
    reason: str
    missing_fields: list[MissingFieldOut]
    # Other visas worth a look (from the visa catalog), each with the condition it depends on.
    suggestions: list[Suggestion] = []

    @classmethod
    def from_result(
        cls, profile_id: uuid.UUID, decision_id: uuid.UUID, result: MatchResult, rules_version: str
    ) -> "MatchResponse":
        return cls(
            profile_id=profile_id,
            decision_id=decision_id,
            status=result.status,
            visa_type=result.visa_type,
            rule_id=result.rule_id,
            rules_version=rules_version,
            reason=result.reason,
            missing_fields=[MissingFieldOut(**m.__dict__) for m in result.missing_fields],
        )
