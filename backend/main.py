"""FastAPI application entrypoint."""
import logging
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from api.errors import register_error_handlers
from api.middleware import RateLimitMiddleware, setup_cors
from api.routes.assistant import admin_router, router as assistant_router
from api.routes.catalog import router as catalog_router
from api.routes.health import router as health_router
from api.routes.intake import router as intake_router
from api.routes.match import router as match_router
from api.routes.requirements import router as requirements_router
from config import settings
from database.connection import close_db, init_db

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer() if settings.debug else structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.PrintLoggerFactory(),
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    logger.info("Starting VisaPath backend (env=%s)", settings.environment)
    await init_db()
    logger.info("Database initialized")
    try:  # keep the trace-retention promise made on the About page
        from agents.tracing import prune
        from database.connection import AsyncSessionLocal

        async with AsyncSessionLocal() as db, db.begin():
            logger.info("Pruned %d trace events older than %d days", await prune(db), settings.trace_retention_days)
    except Exception:
        logger.exception("trace pruning failed")
    yield
    logger.info("Shutting down VisaPath backend")
    await close_db()


# ---------------------------------------------------------------------------
# App creation
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    app = FastAPI(
        title="VisaPath API",
        description="AI-powered visa guidance platform backed by real-time government data",
        version=settings.app_version,
        docs_url="/docs" if settings.debug or settings.environment != "production" else None,
        redoc_url="/redoc" if settings.debug or settings.environment != "production" else None,
        lifespan=lifespan,
    )

    # Middleware
    setup_cors(app)
    app.add_middleware(RateLimitMiddleware, calls_per_minute=60)
    register_error_handlers(app)

    # Routes
    app.include_router(health_router)
    if settings.enable_legacy_routes:
        # Imported here: these pull in PyTorch and the Sprint 0 scraping stack.
        from api.routes.chat import router as chat_router
        from api.routes.profile import router as profile_router
        from api.routes.visas import router as visas_router

        app.include_router(chat_router)
        app.include_router(visas_router)
        app.include_router(profile_router)
    app.include_router(intake_router)
    app.include_router(requirements_router)
    app.include_router(match_router)
    app.include_router(catalog_router)
    app.include_router(assistant_router)
    app.include_router(admin_router)

    # Root redirect
    @app.get("/", include_in_schema=False)
    async def root():
        return JSONResponse(
            content={
                "service": "VisaPath API",
                "version": settings.app_version,
                "docs": "/docs",
                "health": "/health",
            }
        )

    return app


app = create_app()
