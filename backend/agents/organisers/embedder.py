"""EmbedderAgent: generates local sentence-transformer embeddings and stores in pgvector."""
import asyncio
import logging
from functools import lru_cache
from typing import Any, Optional

from sentence_transformers import SentenceTransformer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from config import settings
from database.models import Visa

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_model() -> SentenceTransformer:
    """Load the embedding model once and cache it (downloaded ~90MB on first use)."""
    logger.info("Loading embedding model: %s", settings.embedding_model)
    return SentenceTransformer(settings.embedding_model)


def _build_visa_text(visa_data: dict[str, Any]) -> str:
    """Build a rich text representation of a visa for embedding."""
    parts = [
        f"Visa: {visa_data.get('visa_name', '')}",
        f"Code: {visa_data.get('visa_code', '')}",
        f"Country: {visa_data.get('country', '')}",
        f"Category: {visa_data.get('category', '')}",
        f"Subcategory: {visa_data.get('subcategory', '')}",
        f"Description: {visa_data.get('description', '')}",
    ]

    req = visa_data.get("requirements", {})
    if req:
        if req.get("min_education"):
            parts.append(f"Minimum education: {req['min_education']}")
        if req.get("min_experience_yrs"):
            parts.append(f"Minimum experience: {req['min_experience_yrs']} years")
        if req.get("min_funds_usd"):
            parts.append(f"Minimum funds: USD {req['min_funds_usd']}")
        if req.get("sponsor_required"):
            parts.append("Sponsor required")
        if req.get("job_offer_required"):
            parts.append("Job offer required")
        if req.get("language_min_score"):
            scores = ", ".join(f"{k}: {v}" for k, v in req["language_min_score"].items())
            parts.append(f"Language requirements: {scores}")

    duration = visa_data.get("duration_months")
    if duration:
        parts.append(f"Duration: {duration} months")
    else:
        parts.append("Duration: permanent")

    processing_min = visa_data.get("processing_days_min")
    processing_max = visa_data.get("processing_days_max")
    if processing_min and processing_max:
        parts.append(f"Processing time: {processing_min}-{processing_max} days")

    if visa_data.get("leads_to_pr"):
        parts.append("Leads to permanent residence")

    return " | ".join(filter(None, parts))


def _encode_sync(text: str) -> list[float]:
    """Synchronous encode — run in a thread pool to avoid blocking the event loop."""
    model = _get_model()
    vector = model.encode(text, normalize_embeddings=True)
    return vector.tolist()


class EmbedderAgent:
    """
    Generates sentence-transformer embeddings for visa records and stores
    them as pgvector vectors in the database. Runs entirely locally —
    no API key required.
    """

    async def embed_text(self, text: str) -> list[float]:
        """Generate a 384-dim embedding vector for a text string (async-safe)."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, _encode_sync, text)

    async def embed_visa(self, visa_data: dict[str, Any]) -> list[float]:
        """Generate an embedding vector for a visa record dict."""
        text = _build_visa_text(visa_data)
        return await self.embed_text(text)

    async def embed_and_store(
        self,
        session: AsyncSession,
        visa: Visa,
        visa_data: Optional[dict[str, Any]] = None,
    ) -> None:
        """Generate embedding for a visa DB record and persist it."""
        if visa_data:
            text = _build_visa_text(visa_data)
        else:
            text = _build_visa_text({
                "visa_name": visa.visa_name,
                "visa_code": visa.visa_code,
                "country": visa.country,
                "category": visa.category,
                "subcategory": visa.subcategory,
                "description": visa.description,
            })

        try:
            embedding = await self.embed_text(text)
            visa.embedding = embedding
            session.add(visa)
            await session.flush()
            logger.debug("Embedded visa %s (%s)", visa.visa_code, visa.id)
        except Exception as exc:
            logger.error("Failed to embed visa %s: %s", visa.visa_code, exc)

    async def embed_all_visas(self, session: AsyncSession, batch_size: int = 10) -> int:
        """Re-embed all active visas in the database. Returns count of embedded visas."""
        result = await session.execute(select(Visa).where(Visa.is_active == True))
        visas = result.scalars().all()

        count = 0
        for i in range(0, len(visas), batch_size):
            batch = visas[i : i + batch_size]
            for visa in batch:
                try:
                    await self.embed_and_store(session, visa)
                    count += 1
                except Exception as exc:
                    logger.warning("Failed to embed visa %s: %s", visa.id, exc)
            await session.commit()
            logger.info("Embedded %d/%d visas", count, len(visas))

        return count

    async def semantic_search(
        self,
        session: AsyncSession,
        query_text: str,
        top_k: int = 5,
        country_filter: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Search visas using cosine similarity against the pgvector embedding column."""
        query_embedding = await self.embed_text(query_text)

        from sqlalchemy import text as sa_text

        vector_str = f"[{','.join(str(v) for v in query_embedding)}]"
        where_clause = "WHERE v.is_active = true"
        params: dict[str, Any] = {"vector": vector_str, "top_k": top_k}

        if country_filter:
            where_clause += " AND v.country = :country"
            params["country"] = country_filter.upper()

        sql = sa_text(f"""
            SELECT
                v.id::text,
                v.country,
                v.visa_code,
                v.visa_name,
                v.category,
                v.subcategory,
                v.description,
                v.processing_days_min,
                v.processing_days_max,
                v.source_url,
                v.last_scraped,
                1 - (v.embedding <=> :vector::vector) AS similarity
            FROM visas v
            {where_clause}
              AND v.embedding IS NOT NULL
            ORDER BY v.embedding <=> :vector::vector
            LIMIT :top_k
        """)

        try:
            result = await session.execute(sql, params)
            rows = result.mappings().all()
            return [dict(row) for row in rows]
        except Exception as exc:
            logger.error("Semantic search failed: %s", exc)
            return []
