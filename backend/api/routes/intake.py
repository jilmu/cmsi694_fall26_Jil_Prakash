"""User intake endpoints (Sprint 1): receive and store intake form submissions."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from database.connection import get_session
from database.models import IntakeSubmission
from schemas.intake import IntakeCreate, IntakeCreated, IntakeOptions, IntakeRead, build_options

router = APIRouter(prefix="/api/intake", tags=["intake"])

_OPTIONS = build_options()


@router.get("/options", response_model=IntakeOptions)
async def get_intake_options() -> IntakeOptions:
    """Allowed values for the intake form's select fields."""
    return _OPTIONS


@router.post("", response_model=IntakeCreated, status_code=201)
async def create_intake(
    payload: IntakeCreate,
    session: AsyncSession = Depends(get_session),
) -> IntakeCreated:
    """Validate and persist an intake submission, returning the stored record ID."""
    submission = IntakeSubmission(
        id=uuid.uuid4(),
        session_id=payload.session_id or uuid.uuid4(),
        **payload.model_dump(exclude={"session_id"}),
    )
    session.add(submission)
    await session.flush()

    return IntakeCreated(
        id=submission.id,
        session_id=submission.session_id,
        created_at=submission.created_at,
    )


@router.get("/{submission_id}", response_model=IntakeRead)
async def get_intake(
    submission_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> IntakeRead:
    """Fetch a stored intake submission by ID."""
    result = await session.execute(
        select(IntakeSubmission).where(IntakeSubmission.id == submission_id)
    )
    submission = result.scalar_one_or_none()
    if not submission:
        raise HTTPException(status_code=404, detail="Intake submission not found")
    return IntakeRead.model_validate(submission)
