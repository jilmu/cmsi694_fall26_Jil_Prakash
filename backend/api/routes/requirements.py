"""Visa requirements endpoints: one endpoint for every supported visa type (Sprint 2, unified in Sprint 3)."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from schemas.requirements import (
    SupportedVisaTypesResponse,
    VisaRequirementsResponse,
    VisaType,
    parse_visa_type,
)
from services.requirements import RequirementsNotLoaded, requirements_service

router = APIRouter(prefix="/api/requirements", tags=["requirements"])


@router.get("", response_model=SupportedVisaTypesResponse)
async def list_visa_types(session: AsyncSession = Depends(get_session)) -> SupportedVisaTypesResponse:
    """Supported visa types and how many requirement entries each has loaded."""
    return await requirements_service.supported(session)


@router.get("/{visa_type}", response_model=VisaRequirementsResponse)
async def get_requirements(
    visa_type: str,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> VisaRequirementsResponse:
    """All eligibility rules, documents and process steps for one visa type, each with its citation.

    The X-Cache response header is HIT when the result came from the cache.
    """
    vt = parse_visa_type(visa_type)
    if vt is None:
        supported = ", ".join(v.value for v in VisaType)
        raise HTTPException(
            status_code=404,
            detail=f"Unsupported visa type '{visa_type}'. Supported: {supported}",
        )

    try:
        result, from_cache = await requirements_service.get(session, vt)
    except RequirementsNotLoaded:
        raise HTTPException(status_code=404, detail=f"No requirements loaded for {vt.value}")
    response.headers["X-Cache"] = "HIT" if from_cache else "MISS"
    return result
