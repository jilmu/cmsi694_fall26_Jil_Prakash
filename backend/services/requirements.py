"""Unified requirements lookups for every supported visa type, with caching (Sprint 3).

Built responses are cached in-process per visa type. Each lookup first reads a
cheap data version for that visa type (row count + newest created_at); the
loader replaces all rows of a visa type on every run, so any data change gives a
new version and the stale entry is rebuilt. This keeps the cache correct even
when the data is reloaded from another process (scripts.load_requirements).
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from database.models import VisaRequirement
from schemas.requirements import (
    RequirementCategory,
    RequirementCounts,
    RequirementItem,
    SupportedVisaType,
    SupportedVisaTypesResponse,
    VisaRequirementsResponse,
    VisaType,
)

DataVersion = tuple[int, Optional[datetime]]


class RequirementsNotLoaded(LookupError):
    """The visa type is supported but has no rows in the database."""


class RequirementsService:
    def __init__(self) -> None:
        self._cache: dict[VisaType, tuple[DataVersion, VisaRequirementsResponse]] = {}
        self.hits = 0
        self.misses = 0

    def invalidate(self, visa_type: Optional[VisaType] = None) -> None:
        if visa_type is None:
            self._cache.clear()
        else:
            self._cache.pop(visa_type, None)

    async def data_version(self, session: AsyncSession, visa_type: VisaType) -> DataVersion:
        result = await session.execute(
            select(func.count(), func.max(VisaRequirement.created_at)).where(
                VisaRequirement.visa_type == visa_type
            )
        )
        count, newest = result.one()
        return int(count or 0), newest

    async def get(self, session: AsyncSession, visa_type: VisaType) -> tuple[VisaRequirementsResponse, bool]:
        """Return (response, served_from_cache). Raises RequirementsNotLoaded if there are no rows."""
        version = await self.data_version(session, visa_type)
        cached = self._cache.get(visa_type)
        if cached and cached[0] == version:
            self.hits += 1
            return cached[1], True

        self.misses += 1
        self._cache.pop(visa_type, None)
        if version[0] == 0:
            raise RequirementsNotLoaded(visa_type)
        response = await self._build(session, visa_type)
        self._cache[visa_type] = (version, response)
        return response, False

    async def _build(self, session: AsyncSession, visa_type: VisaType) -> VisaRequirementsResponse:
        result = await session.execute(
            select(VisaRequirement)
            .where(VisaRequirement.visa_type == visa_type)
            .order_by(VisaRequirement.step_order, VisaRequirement.title)
        )
        rows = result.scalars().all()
        if not rows:
            raise RequirementsNotLoaded(visa_type)

        def items(category: RequirementCategory) -> list[RequirementItem]:
            return [RequirementItem.model_validate(r) for r in rows if r.category == category]

        eligibility = items(RequirementCategory.eligibility)
        documents = items(RequirementCategory.document)
        steps = sorted(items(RequirementCategory.process_step), key=lambda i: i.step_order)

        return VisaRequirementsResponse(
            visa_type=visa_type,
            eligibility=eligibility,
            documents=documents,
            process_steps=steps,
            counts=RequirementCounts(
                eligibility=len(eligibility), documents=len(documents), process_steps=len(steps)
            ),
            last_verified=max(r.verified_date for r in rows),
        )

    async def supported(self, session: AsyncSession) -> SupportedVisaTypesResponse:
        result = await session.execute(
            select(VisaRequirement.visa_type, func.count()).group_by(VisaRequirement.visa_type)
        )
        counts = {vt: n for vt, n in result.all()}
        return SupportedVisaTypesResponse(
            visa_types=[SupportedVisaType(visa_type=vt, entry_count=counts.get(vt, 0)) for vt in VisaType]
        )


requirements_service = RequirementsService()
