"""Visa matching endpoint (Sprint 3): stored intake profile -> visa type or 'undetermined'."""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from database.connection import get_session
from database.models import IntakeSubmission, MatchDecision
from schemas.match import MatchResponse
from services.catalog import suggest_for_match
from services.matching import RULES_VERSION, MatchResult, match_profile

router = APIRouter(prefix="/api/match", tags=["match"])
logger = logging.getLogger(__name__)


async def match_and_log(session: AsyncSession, profile: IntakeSubmission) -> tuple[MatchResult, MatchDecision]:
    """Run the matcher on a stored profile and log the decision. Shared with the assistant."""
    outcome = match_profile(profile)
    decision = MatchDecision(
        id=uuid.uuid4(),
        profile_id=profile.id,
        status=outcome.status.value,
        visa_type=outcome.visa_type.value if outcome.visa_type else None,
        rule_id=outcome.rule_id,
        rules_version=RULES_VERSION,
        missing_fields=[m.field for m in outcome.missing_fields],
    )
    session.add(decision)
    await session.flush()
    logger.info(
        "match decision profile=%s status=%s visa_type=%s rule=%s missing=%s",
        profile.id, decision.status, decision.visa_type, decision.rule_id, decision.missing_fields,
    )
    return outcome, decision


@router.get("/{profile_id}", response_model=MatchResponse)
async def match(
    profile_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> MatchResponse:
    """Match a stored intake profile to a visa type, logging the decision."""
    result = await session.execute(
        select(IntakeSubmission).where(IntakeSubmission.id == profile_id)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail=f"No intake profile found with ID {profile_id}")

    outcome, decision = await match_and_log(session, profile)
    response = MatchResponse.from_result(profile_id, decision.id, outcome, RULES_VERSION)
    response.suggestions = suggest_for_match(profile, outcome)
    return response
