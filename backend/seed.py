"""Seed the database with mock visa data from all scraper agents."""
import asyncio
import logging
import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from database.connection import AsyncSessionLocal, init_db
from database.models import Fee, Requirement, Visa, VisaCategory, VisaSubcategory, EducationLevel, FeePayer
from agents.scrapers.canada import CANADA_MOCK_VISAS
from agents.scrapers.usa import USA_MOCK_VISAS
from agents.scrapers.uk import UK_MOCK_VISAS
from agents.scrapers.australia import AUSTRALIA_MOCK_VISAS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _parse_category(val: str) -> VisaCategory:
    return VisaCategory.immigrant if val == "immigrant" else VisaCategory.non_immigrant


def _parse_subcategory(val: str) -> VisaSubcategory:
    mapping = {
        "work": VisaSubcategory.work,
        "study": VisaSubcategory.study,
        "tourist": VisaSubcategory.tourist,
        "pr": VisaSubcategory.pr,
        "family": VisaSubcategory.family,
        "nomad": VisaSubcategory.nomad,
        "transit": VisaSubcategory.transit,
    }
    return mapping.get(val, VisaSubcategory.work)


def _parse_education(val: str | None) -> EducationLevel | None:
    if not val:
        return None
    mapping = {
        "none": EducationLevel.none,
        "high_school": EducationLevel.high_school,
        "diploma": EducationLevel.diploma,
        "bachelor": EducationLevel.bachelor,
        "master": EducationLevel.master,
        "phd": EducationLevel.phd,
    }
    return mapping.get(val)


def _parse_who_pays(val: str) -> FeePayer:
    mapping = {
        "applicant": FeePayer.applicant,
        "sponsor": FeePayer.sponsor,
        "employer": FeePayer.employer,
    }
    return mapping.get(val, FeePayer.applicant)


async def seed_visas(session: AsyncSession, visas_data: list[dict], source_name: str) -> int:
    count = 0
    for data in visas_data:
        # Check if already exists
        result = await session.execute(
            select(Visa).where(
                Visa.visa_code == data["visa_code"],
                Visa.country == data["country"],
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            logger.info("Skipping existing visa: %s", data["visa_code"])
            continue

        visa = Visa(
            id=uuid.uuid4(),
            country=data["country"],
            visa_code=data["visa_code"],
            visa_name=data["visa_name"],
            category=_parse_category(data["category"]),
            subcategory=_parse_subcategory(data["subcategory"]),
            description=data.get("description"),
            duration_months=data.get("duration_months"),
            is_renewable=data.get("is_renewable", False),
            leads_to_pr=data.get("leads_to_pr", False),
            processing_days_min=data.get("processing_days_min"),
            processing_days_max=data.get("processing_days_max"),
            quota_annual=data.get("quota_annual"),
            source_url=data.get("source_url"),
            last_scraped=datetime.utcnow(),
            is_active=True,
            created_at=datetime.utcnow(),
        )
        session.add(visa)
        await session.flush()

        # Requirements
        req_data = data.get("requirements", {})
        if req_data:
            req = Requirement(
                id=uuid.uuid4(),
                visa_id=visa.id,
                min_age=req_data.get("min_age"),
                max_age=req_data.get("max_age"),
                min_education=_parse_education(req_data.get("min_education")),
                min_experience_yrs=req_data.get("min_experience_yrs"),
                language_min_score=req_data.get("language_min_score"),
                min_funds_usd=req_data.get("min_funds_usd"),
                eligible_nationalities=req_data.get("eligible_nationalities"),
                ineligible_nationalities=req_data.get("ineligible_nationalities"),
                required_documents=req_data.get("required_documents"),
                occupation_codes=req_data.get("occupation_codes"),
                sponsor_required=req_data.get("sponsor_required", False),
                job_offer_required=req_data.get("job_offer_required", False),
                points_minimum=req_data.get("points_minimum"),
                medical_required=req_data.get("medical_required", False),
                police_clearance=req_data.get("police_clearance", False),
            )
            session.add(req)

        # Fees
        for fee_data in data.get("fees", []):
            fee = Fee(
                id=uuid.uuid4(),
                visa_id=visa.id,
                fee_type=fee_data.get("fee_type", "application_fee"),
                amount=fee_data.get("amount", 0),
                currency=fee_data.get("currency", "USD"),
                amount_usd=fee_data.get("amount_usd", fee_data.get("amount", 0)),
                is_refundable=fee_data.get("is_refundable", False),
                who_pays=_parse_who_pays(fee_data.get("who_pays", "applicant")),
                notes=fee_data.get("notes"),
                source_url=data.get("source_url"),
            )
            session.add(fee)

        count += 1
        logger.info("Added: [%s] %s", data["country"], data["visa_name"])

    await session.commit()
    return count


async def main():
    logger.info("Initialising database...")
    await init_db()

    async with AsyncSessionLocal() as session:
        total = 0

        for name, dataset in [
            ("Canada", CANADA_MOCK_VISAS),
            ("USA", USA_MOCK_VISAS),
            ("UK", UK_MOCK_VISAS),
            ("Australia", AUSTRALIA_MOCK_VISAS),
        ]:
            try:
                n = await seed_visas(session, dataset, name)
                logger.info("Seeded %d visas for %s", n, name)
                total += n
            except Exception as e:
                logger.error("Failed to seed %s: %s", name, e)
                await session.rollback()

    logger.info("Done. Total visas seeded: %d", total)


if __name__ == "__main__":
    asyncio.run(main())
