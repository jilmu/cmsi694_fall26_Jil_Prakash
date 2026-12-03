"""Health check endpoint."""
from datetime import datetime

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.connection import get_session
from schemas.visa import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(session: AsyncSession = Depends(get_session)) -> HealthResponse:
    """Check the health of all system components."""
    # Check database
    db_status = "healthy"
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"unhealthy: {exc}"

    # Check Redis (only used by the Sprint 0 scaffold; skipped when REDIS_URL is empty)
    redis_status = "not configured"
    if settings.redis_url:
        try:
            r = await aioredis.from_url(settings.redis_url, decode_responses=True)
            await r.ping()
            await r.aclose()
            redis_status = "healthy"
        except Exception as exc:
            redis_status = f"unhealthy: {exc}"

    return HealthResponse(
        status="ok" if db_status == "healthy" and not redis_status.startswith("unhealthy") else "degraded",
        version=settings.app_version,
        database=db_status,
        redis=redis_status,
        timestamp=datetime.utcnow(),
    )
