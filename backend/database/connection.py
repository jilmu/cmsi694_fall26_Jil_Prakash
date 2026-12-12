"""Database engine, session factory, and initialization helpers."""
import logging
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text
from sqlmodel import SQLModel

from config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

engine: AsyncEngine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    pool_recycle=3600,
)

AsyncSessionLocal = sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# ---------------------------------------------------------------------------
# Session dependency
# ---------------------------------------------------------------------------

async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# ---------------------------------------------------------------------------
# DB initialization
# ---------------------------------------------------------------------------

async def init_db() -> None:
    """Create tables and enable pgvector extension."""
    async with engine.begin() as conn:
        # Enable pgvector
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))

        # Create all tables
        await conn.run_sync(SQLModel.metadata.create_all)

        # create_all never alters an existing enum; add visa types introduced after the
        # table was first created (H-1B in Sprint 3).
        from schemas.requirements import VisaType

        for vt in VisaType:
            await conn.execute(text(f"ALTER TYPE visatype ADD VALUE IF NOT EXISTS '{vt.value}'"))

        # Columns added after the first deploy (create_all never alters existing tables).
        await conn.execute(text("ALTER TABLE intake_submissions ADD COLUMN IF NOT EXISTS h1b_sponsor VARCHAR(10)"))

    logger.info("Database initialized successfully")


async def close_db() -> None:
    """Dispose the engine connection pool."""
    await engine.dispose()
    logger.info("Database connections closed")
