"""Visa CRUD and search endpoints."""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from agents.intelligence.eligibility_scorer import EligibilityScorerAgent
from agents.organisers.embedder import EmbedderAgent
from database.connection import get_session
from database.models import Fee, Requirement, Visa, VisaCategory, VisaSubcategory
from schemas.visa import (
    EligibilityRequest,
    EligibilityResponse,
    FeeRead,
    RequirementRead,
    VisaRead,
    VisaSearchParams,
    VisaSearchResponse,
    VisaWithDetails,
)

router = APIRouter(prefix="/api/visas", tags=["visas"])


@router.get("", response_model=VisaSearchResponse)
async def list_visas(
    country: Optional[str] = Query(None, description="ISO 3166-1 alpha-3 country code"),
    category: Optional[VisaCategory] = Query(None),
    subcategory: Optional[VisaSubcategory] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
) -> VisaSearchResponse:
    """List visas with optional filtering."""
    query = select(Visa).where(Visa.is_active == True)

    if country:
        query = query.where(Visa.country == country.upper())
    if category:
        query = query.where(Visa.category == category)
    if subcategory:
        query = query.where(Visa.subcategory == subcategory)

    # Count
    count_query = query
    count_result = await session.execute(count_query)
    total = len(count_result.scalars().all())

    # Paginate
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await session.execute(query)
    visas = result.scalars().all()

    return VisaSearchResponse(
        total=total,
        page=page,
        page_size=page_size,
        results=[VisaRead.model_validate(v) for v in visas],
    )


@router.get("/search", response_model=VisaSearchResponse)
async def search_visas(
    q: str = Query(..., description="Search query"),
    country: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
) -> VisaSearchResponse:
    """Semantic search for visas using natural language query."""
    embedder = EmbedderAgent()

    try:
        results = await embedder.semantic_search(
            session,
            q,
            top_k=page_size,
            country_filter=country,
        )
    except Exception:
        # Fall back to text search
        query = select(Visa).where(
            Visa.is_active == True,
            Visa.visa_name.ilike(f"%{q}%") | Visa.description.ilike(f"%{q}%"),
        ).limit(page_size)

        if country:
            query = query.where(Visa.country == country.upper())

        result = await session.execute(query)
        visas = result.scalars().all()

        return VisaSearchResponse(
            total=len(visas),
            page=page,
            page_size=page_size,
            results=[VisaRead.model_validate(v) for v in visas],
        )

    # Fetch full visa records for search results
    visa_list = []
    for r in results:
        visa_id = r.get("id")
        if visa_id:
            db_result = await session.execute(
                select(Visa).where(Visa.id == uuid.UUID(visa_id))
            )
            visa = db_result.scalar_one_or_none()
            if visa:
                visa_list.append(VisaRead.model_validate(visa))

    return VisaSearchResponse(
        total=len(visa_list),
        page=page,
        page_size=page_size,
        results=visa_list,
    )


@router.get("/{visa_id}", response_model=VisaWithDetails)
async def get_visa(
    visa_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> VisaWithDetails:
    """Get a visa with full details (requirements + fees)."""
    result = await session.execute(
        select(Visa).where(Visa.id == visa_id, Visa.is_active == True)
    )
    visa = result.scalar_one_or_none()

    if not visa:
        raise HTTPException(status_code=404, detail=f"Visa {visa_id} not found")

    req_result = await session.execute(
        select(Requirement).where(Requirement.visa_id == visa.id)
    )
    requirements = req_result.scalars().all()

    fee_result = await session.execute(
        select(Fee).where(Fee.visa_id == visa.id)
    )
    fees = fee_result.scalars().all()

    visa_dict = VisaRead.model_validate(visa).model_dump()
    visa_dict["requirements"] = [RequirementRead.model_validate(r).model_dump() for r in requirements]
    visa_dict["fees"] = [FeeRead.model_validate(f).model_dump() for f in fees]

    return VisaWithDetails(**visa_dict)


@router.post("/eligibility", response_model=EligibilityResponse)
async def check_eligibility(
    request: EligibilityRequest,
    session: AsyncSession = Depends(get_session),
) -> EligibilityResponse:
    """Check user eligibility for a specific visa."""
    result = await session.execute(
        select(Visa).where(Visa.id == request.visa_id)
    )
    visa = result.scalar_one_or_none()
    if not visa:
        raise HTTPException(status_code=404, detail="Visa not found")

    req_result = await session.execute(
        select(Requirement).where(Requirement.visa_id == visa.id)
    )
    requirement = req_result.scalar_one_or_none()

    req_dict = {}
    if requirement:
        req_dict = {
            "min_age": requirement.min_age,
            "max_age": requirement.max_age,
            "min_education": requirement.min_education,
            "min_experience_yrs": requirement.min_experience_yrs,
            "language_min_score": requirement.language_min_score,
            "min_funds_usd": requirement.min_funds_usd,
            "eligible_nationalities": requirement.eligible_nationalities,
            "ineligible_nationalities": requirement.ineligible_nationalities,
            "occupation_codes": requirement.occupation_codes,
            "sponsor_required": requirement.sponsor_required,
            "job_offer_required": requirement.job_offer_required,
            "points_minimum": requirement.points_minimum,
        }

    scorer = EligibilityScorerAgent()
    visa_dict = {"id": str(visa.id)}
    result = scorer.score(request.user_profile, visa_dict, req_dict)

    return EligibilityResponse(
        visa_id=request.visa_id,
        score=result.score,
        met_criteria=result.met_criteria,
        unmet_criteria=result.unmet_criteria,
        suggestions=result.suggestions,
    )


@router.get("/{visa_id}/stats")
async def get_visa_stats(
    visa_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Get statistics and summary for a visa."""
    result = await session.execute(
        select(Visa).where(Visa.id == visa_id)
    )
    visa = result.scalar_one_or_none()
    if not visa:
        raise HTTPException(status_code=404, detail="Visa not found")

    fee_result = await session.execute(
        select(Fee).where(Fee.visa_id == visa.id)
    )
    fees = fee_result.scalars().all()

    total_cost = sum(
        (f.amount_usd or f.amount) for f in fees if f.who_pays != "employer"
    )

    return {
        "visa_id": str(visa_id),
        "visa_name": visa.visa_name,
        "total_applicant_fees_usd": round(total_cost, 2),
        "fee_count": len(fees),
        "processing_time": {
            "min_days": visa.processing_days_min,
            "max_days": visa.processing_days_max,
        },
        "is_renewable": visa.is_renewable,
        "leads_to_pr": visa.leads_to_pr,
        "quota_annual": visa.quota_annual,
    }
