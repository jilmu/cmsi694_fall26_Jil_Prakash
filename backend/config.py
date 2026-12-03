"""Application configuration via pydantic-settings."""
from functools import lru_cache
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_ignore_empty=True,
    )

    # App
    app_name: str = "VisaPath"
    app_version: str = "1.0.0"
    environment: str = Field(default="development")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")
    secret_key: str = Field(default="change-me-secret-key-32-chars-ok!!")

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://visapath:visapath_secret@localhost:5432/visapath"
    )

    @field_validator("database_url")
    @classmethod
    def use_asyncpg_driver(cls, v: str) -> str:
        # Hosts like Render hand out plain postgres:// URLs; the app needs the asyncpg driver.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+asyncpg://" + v[len(prefix):]
        return v

    # Sync database URL for Alembic
    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("postgresql+asyncpg://", "postgresql://")

    # Redis
    # Empty disables the Redis check in /health (the Sprint 3-5 app doesn't need Redis).
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/0")
    celery_result_backend: str = Field(default="redis://localhost:6379/1")

    # LLM
    anthropic_api_key: str = Field(default="")
    anthropic_model: str = Field(default="claude-opus-5-5")
    anthropic_max_tokens: int = Field(default=4096)
    # Sprint 4 assistant pipeline: fail fast instead of hanging a chat request.
    llm_timeout_seconds: float = Field(default=45.0)
    llm_max_retries: int = Field(default=1)

    # Local embeddings (sentence-transformers, no API key needed)
    # Run with fastembed (ONNX): same vectors as sentence-transformers, a fraction of the memory.
    embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")
    embedding_dimensions: int = Field(default=384)
    # Cosine similarity a chunk needs to count as relevant (see agents/retrieval.py).
    retrieval_min_score: float = Field(default=0.30)
    retrieval_top_k: int = Field(default=6)

    # Scraping
    scraper_rate_limit_delay: float = Field(default=2.0)
    scraper_max_retries: int = Field(default=3)
    scraper_timeout: int = Field(default=30)

    # FX
    fx_api_key: Optional[str] = Field(default=None)
    fx_base_currency: str = Field(default="USD")

    # CORS
    # Deployed frontends, e.g. https://visapath-web.onrender.com (see render.yaml).
    allowed_origin_regex: Optional[str] = Field(default=r"^https://visapath-web(-[a-z0-9]+)?\.onrender\.com$")
    # Sprint 0 scaffold routes (/api/chat websocket, /api/visas, /api/profile). They load
    # PyTorch at import and the current UI doesn't use them, so they're off unless asked for.
    enable_legacy_routes: bool = Field(default=False)
    # Sprint 5: GET /api/admin/traces needs this token in X-Admin-Token. Empty = endpoint off.
    admin_token: str = Field(default="")
    trace_retention_days: int = Field(default=30)
    # Lets "[demo:bad-answer]" in a chat message corrupt the first draft, to demo verification.
    demo_fault_injection: bool = Field(default=False)
    allowed_origins: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:3001"]
    )

    # Frontend
    next_public_api_url: str = Field(default="http://localhost:8000")

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in valid:
            raise ValueError(f"log_level must be one of {valid}")
        return upper


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
