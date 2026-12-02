"""Scheduled Celery tasks: nightly scrape, change detection, re-embedding, staleness, FX."""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

from celery import shared_task
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from agents.parsers.change_detector import ChangeDetectorAgent
from agents.scrapers.australia import AustraliaScraperAgent
from agents.scrapers.canada import CanadaScraperAgent
from agents.scrapers.uk import UKScraperAgent
from agents.scrapers.usa import USAScraperAgent
from agents.organisers.embedder import EmbedderAgent
from agents.organisers.schema_normalizer import SchemaNormalizerAgent
from database.connection import AsyncSessionLocal
from database.models import Fee, Requirement, Visa
from tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def run_async(coro) -> Any:
    """Run an async coroutine from a Celery task (sync context)."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Full nightly scrape
# ---------------------------------------------------------------------------

@celery_app.task(name="tasks.scheduled.full_scrape", bind=True, max_retries=3)
def full_scrape(self) -> dict[str, Any]:
    """
    Nightly scrape of all country sources.
    Runs at 02:00 UTC via celery beat.
    """
    logger.info("Starting full scrape run at %s", datetime.utcnow().isoformat())

    scrapers = [
        ("USA", USAScraperAgent),
        ("CAN", CanadaScraperAgent),
        ("GBR", UKScraperAgent),
        ("AUS", AustraliaScraperAgent),
    ]

    results = {}
    total_new = 0
    total_updated = 0

    for country_code, scraper_class in scrapers:
        try:
            country_result = run_async(_scrape_country(country_code, scraper_class))
            results[country_code] = country_result
            total_new += country_result.get("new", 0)
            total_updated += country_result.get("updated", 0)
            logger.info(
                "Scraped %s: %d new, %d updated",
                country_code,
                country_result.get("new", 0),
                country_result.get("updated", 0),
            )
        except Exception as exc:
            logger.error("Scrape failed for %s: %s", country_code, exc)
            results[country_code] = {"error": str(exc)}

    # Trigger change detection
    change_detection.delay()

    return {
        "scraped_at": datetime.utcnow().isoformat(),
        "countries": results,
        "total_new": total_new,
        "total_updated": total_updated,
    }


async def _scrape_country(country_code: str, scraper_class) -> dict[str, Any]:
    """Async implementation of country scraping and DB persistence."""
    normalizer = SchemaNormalizerAgent()
    detector = ChangeDetectorAgent()

    async with scraper_class() as scraper:
        raw_records = await scraper.scrape()

    normalized = normalizer.normalize_many(raw_records)

    new_count = 0
    updated_count = 0

    async with AsyncSessionLocal() as session:
        for record in normalized:
            try:
                result = await _upsert_visa(session, record, detector)
                if result == "new":
                    new_count += 1
                elif result == "updated":
                    updated_count += 1
            except Exception as exc:
                logger.warning("Failed to upsert visa %s: %s", record.get("visa_code"), exc)

        await session.commit()

    return {"new": new_count, "updated": updated_count, "total": len(normalized)}


async def _upsert_visa(
    session: AsyncSession,
    record: dict[str, Any],
    detector: ChangeDetectorAgent,
) -> str:
    """Upsert a single visa record. Returns 'new' or 'updated'."""
    # Try to find existing visa by country + visa_code
    result = await session.execute(
        select(Visa).where(
            Visa.country == record["country"],
            Visa.visa_code == record["visa_code"],
        )
    )
    existing_visa = result.scalar_one_or_none()

    if existing_visa:
        # Check for changes
        changes = await detector.detect_and_log(session, existing_visa, record)

        # Update visa fields
        for field in [
            "description", "duration_months", "is_renewable", "leads_to_pr",
            "processing_days_min", "processing_days_max", "quota_annual",
            "source_url", "is_active"
        ]:
            if field in record:
                setattr(existing_visa, field, record[field])

        existing_visa.last_scraped = datetime.utcnow()
        session.add(existing_visa)
        await session.flush()
        return "updated"
    else:
        # Create new visa
        visa = Visa(
            id=uuid.uuid4(),
            country=record["country"],
            visa_code=record["visa_code"],
            visa_name=record["visa_name"],
            category=record["category"],
            subcategory=record["subcategory"],
            description=record.get("description"),
            duration_months=record.get("duration_months"),
            is_renewable=record.get("is_renewable", False),
            leads_to_pr=record.get("leads_to_pr", False),
            processing_days_min=record.get("processing_days_min"),
            processing_days_max=record.get("processing_days_max"),
            quota_annual=record.get("quota_annual"),
            source_url=record.get("source_url"),
            last_scraped=datetime.utcnow(),
            is_active=record.get("is_active", True),
            created_at=datetime.utcnow(),
        )
        session.add(visa)
        await session.flush()

        # Create requirements
        req_data = record.get("requirements", {})
        if req_data:
            requirement = Requirement(
                id=uuid.uuid4(),
                visa_id=visa.id,
                min_age=req_data.get("min_age"),
                max_age=req_data.get("max_age"),
                min_education=req_data.get("min_education"),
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
            session.add(requirement)

        # Create fees
        for fee_data in record.get("fees", []):
            fee = Fee(
                id=uuid.uuid4(),
                visa_id=visa.id,
                fee_type=fee_data.get("fee_type", "Application Fee"),
                amount=fee_data.get("amount", 0),
                currency=fee_data.get("currency", "USD"),
                amount_usd=fee_data.get("amount_usd"),
                is_refundable=fee_data.get("is_refundable", False),
                who_pays=fee_data.get("who_pays", "applicant"),
                notes=fee_data.get("notes"),
                effective_date=fee_data.get("effective_date"),
            )
            session.add(fee)

        await session.flush()
        return "new"


# ---------------------------------------------------------------------------
# Change detection (runs after scrape)
# ---------------------------------------------------------------------------

@celery_app.task(name="tasks.scheduled.change_detection")
def change_detection() -> dict[str, Any]:
    """Analyze scraped data for field-level changes and log to changelog."""
    logger.info("Running change detection")
    # Change detection is embedded in the scrape process via ChangeDetectorAgent
    # This task triggers post-scrape notification logic
    return {
        "run_at": datetime.utcnow().isoformat(),
        "status": "completed",
        "note": "Field-level changes logged during scrape via ChangeDetectorAgent",
    }


# ---------------------------------------------------------------------------
# Re-embedding (weekly)
# ---------------------------------------------------------------------------

@celery_app.task(name="tasks.scheduled.re_embedding", bind=True, max_retries=2)
def re_embedding(self) -> dict[str, Any]:
    """Re-generate embeddings for all visa records. Runs Sunday 03:00 UTC."""
    logger.info("Starting weekly re-embedding")
    return run_async(_run_re_embedding())


async def _run_re_embedding() -> dict[str, Any]:
    embedder = EmbedderAgent()
    async with AsyncSessionLocal() as session:
        count = await embedder.embed_all_visas(session, batch_size=10)
        await session.commit()
    return {
        "completed_at": datetime.utcnow().isoformat(),
        "visas_embedded": count,
    }


# ---------------------------------------------------------------------------
# Staleness check (hourly)
# ---------------------------------------------------------------------------

@celery_app.task(name="tasks.scheduled.staleness_check")
def staleness_check() -> dict[str, Any]:
    """Flag visas older than 30 days as potentially stale."""
    return run_async(_run_staleness_check())


async def _run_staleness_check() -> dict[str, Any]:
    threshold = datetime.utcnow() - timedelta(days=30)
    stale_count = 0

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Visa).where(
                Visa.is_active == True,
                Visa.last_scraped < threshold,
            )
        )
        stale_visas = result.scalars().all()
        stale_count = len(stale_visas)

        if stale_count:
            logger.warning(
                "%d visas have not been scraped in over 30 days",
                stale_count
            )

    return {
        "checked_at": datetime.utcnow().isoformat(),
        "stale_visa_count": stale_count,
        "threshold_days": 30,
    }


# ---------------------------------------------------------------------------
# FX rate refresh (daily)
# ---------------------------------------------------------------------------

@celery_app.task(name="tasks.scheduled.fx_rate_refresh")
def fx_rate_refresh() -> dict[str, Any]:
    """Refresh USD exchange rates and update fee.amount_usd. Runs daily 01:00 UTC."""
    return run_async(_run_fx_refresh())


async def _run_fx_refresh() -> dict[str, Any]:
    """Update amount_usd for all fees using current exchange rates."""
    # Hardcoded FX rates as fallback (production would use an FX API)
    fx_rates = {
        "USD": 1.0,
        "GBP": 1.26,
        "EUR": 1.09,
        "AUD": 0.65,
        "CAD": 0.74,
        "NZD": 0.60,
        "SGD": 0.74,
        "INR": 0.012,
    }

    updated_count = 0

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Fee))
        fees = result.scalars().all()

        for fee in fees:
            rate = fx_rates.get(fee.currency.upper(), 1.0)
            fee.amount_usd = round(fee.amount * rate, 2)
            session.add(fee)
            updated_count += 1

        await session.commit()

    return {
        "refreshed_at": datetime.utcnow().isoformat(),
        "fees_updated": updated_count,
        "rates_used": fx_rates,
    }


# ---------------------------------------------------------------------------
# Health monitor (every 15 minutes)
# ---------------------------------------------------------------------------

@celery_app.task(name="tasks.scheduled.health_monitor")
def health_monitor() -> dict[str, Any]:
    """Monitor system health and log anomalies."""
    return run_async(_run_health_monitor())


async def _run_health_monitor() -> dict[str, Any]:
    issues = []

    try:
        async with AsyncSessionLocal() as session:
            from sqlalchemy import text
            await session.execute(text("SELECT 1"))
        db_healthy = True
    except Exception as exc:
        db_healthy = False
        issues.append(f"Database: {exc}")

    import redis.asyncio as aioredis
    from config import settings

    try:
        r = await aioredis.from_url(settings.redis_url, decode_responses=True)
        await r.ping()
        await r.aclose()
        redis_healthy = True
    except Exception as exc:
        redis_healthy = False
        issues.append(f"Redis: {exc}")

    if issues:
        logger.error("Health monitor detected issues: %s", issues)

    return {
        "checked_at": datetime.utcnow().isoformat(),
        "database": "healthy" if db_healthy else "unhealthy",
        "redis": "healthy" if redis_healthy else "unhealthy",
        "issues": issues,
    }
