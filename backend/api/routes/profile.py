"""User profile CRUD endpoints."""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from database.connection import get_session
from database.models import User
from schemas.visa import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.post("", response_model=UserRead, status_code=201)
async def create_profile(
    user_in: UserCreate,
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    """Create a new user profile."""
    # Check if email already exists
    result = await session.execute(
        select(User).where(User.email == user_in.email)
    )
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        id=uuid.uuid4(),
        email=user_in.email,
        nationality=user_in.nationality,
        age=user_in.age,
        education=user_in.education,
        experience_yrs=user_in.experience_yrs,
        language_scores=user_in.language_scores,
        funds_usd=user_in.funds_usd,
        occupation=user_in.occupation,
        destination_countries=user_in.destination_countries,
        visa_purpose=user_in.visa_purpose,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    session.add(user)
    await session.flush()

    return UserRead.model_validate(user)


@router.get("/{user_id}", response_model=UserRead)
async def get_profile(
    user_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    """Get a user profile by ID."""
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserRead.model_validate(user)


@router.patch("/{user_id}", response_model=UserRead)
async def update_profile(
    user_id: uuid.UUID,
    updates: UserUpdate,
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    """Update a user profile."""
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    update_data = updates.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)
    user.updated_at = datetime.utcnow()

    session.add(user)
    await session.flush()

    return UserRead.model_validate(user)


@router.delete("/{user_id}", status_code=204)
async def delete_profile(
    user_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete a user profile."""
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    await session.delete(user)
    await session.flush()


@router.post("/{user_id}/save-visa")
async def save_visa(
    user_id: uuid.UUID,
    visa_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Save a visa to the user's saved list."""
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    saved = user.saved_visas or []
    visa_id_str = str(visa_id)

    if visa_id_str not in [str(s) for s in saved]:
        saved.append(visa_id_str)
        user.saved_visas = saved
        user.updated_at = datetime.utcnow()
        session.add(user)
        await session.flush()

    return {"success": True, "saved_visas_count": len(saved)}
