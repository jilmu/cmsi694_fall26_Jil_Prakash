"""Real API routes backed by an in-memory SQLite database, for API and end-to-end tests.

Only the tables the Sprint 1-3 routes use are created; they use no Postgres-only
column types. Tests call `run(...)` to drive the async client from plain pytest.
"""
import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

import httpx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.errors import register_error_handlers
from api.routes.assistant import admin_router, router as assistant_router
from api.routes.catalog import router as catalog_router
from api.routes.intake import router as intake_router
from api.routes.match import router as match_router
from api.routes.requirements import router as requirements_router
from database.connection import get_session
from database.models import (
    AssistantMessage, AssistantSession, IntakeSubmission, MatchDecision, RequirementEmbedding, TraceEvent, VisaRequirement,
)
from schemas.requirements import RequirementDataset
from scripts.dataset import dataset_files, load_dataset
from scripts.load_requirements import replace_dataset
from services.requirements import requirements_service

TABLES = [
    IntakeSubmission.__table__, VisaRequirement.__table__, MatchDecision.__table__, RequirementEmbedding.__table__,
    AssistantSession.__table__, AssistantMessage.__table__, TraceEvent.__table__,
]


def run(coro):
    return asyncio.run(coro)


class TestDB:
    __test__ = False  # not a pytest class

    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def load(self, datasets: list[RequirementDataset]) -> None:
        async with self.session_factory() as session, session.begin():
            for ds in datasets:
                await replace_dataset(session, ds)

    async def all(self, model) -> list:
        from sqlmodel import select

        async with self.session_factory() as session:
            return list((await session.execute(select(model))).scalars().all())


@asynccontextmanager
async def app_client(
    datasets: Optional[list[RequirementDataset]] = None,
    overrides: Optional[dict] = None,
) -> AsyncIterator[tuple[httpx.AsyncClient, TestDB]]:
    """Yield (client, db). `datasets` defaults to the real files in data/requirements/."""
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: VisaRequirement.metadata.create_all(c, tables=TABLES))
    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    db = TestDB(session_factory)
    await db.load(datasets if datasets is not None else [load_dataset(p) for p in dataset_files()])

    app = FastAPI()
    register_error_handlers(app)
    for router in (intake_router, match_router, catalog_router, requirements_router, assistant_router, admin_router):
        app.include_router(router)

    async def override():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_session] = override
    app.dependency_overrides.update(overrides or {})
    requirements_service.invalidate()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client, db
    finally:
        requirements_service.invalidate()
        await engine.dispose()
