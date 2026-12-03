"""Vector store for requirement chunks (story 4).

PgVectorStore searches the requirement_embeddings table with pgvector's cosine
distance. InMemoryVectorStore does the same math in Python and is used by tests and
for evaluating retrieval without a database.
"""
import math
from dataclasses import dataclass, replace
from datetime import date
from typing import Optional, Protocol, Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from database.models import RequirementEmbedding


@dataclass(frozen=True)
class Chunk:
    visa_type: str
    slug: str
    category: str
    title: str
    text: str
    purpose: Optional[str]
    source_url: str
    source_title: str
    verified_date: date
    score: float = 0.0  # cosine similarity to the query, -1..1


class VectorStore(Protocol):
    async def search(self, visa_type: str, vector: Sequence[float], k: int) -> list[Chunk]:
        """Top-k chunks for one visa type, most similar first."""
        ...


def _chunk(row, score: float) -> Chunk:
    return Chunk(
        visa_type=row.visa_type, slug=row.slug, category=row.category, title=row.title, text=row.text,
        purpose=row.purpose, source_url=row.source_url, source_title=row.source_title,
        verified_date=row.verified_date, score=score,
    )


class PgVectorStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search(self, visa_type: str, vector: Sequence[float], k: int) -> list[Chunk]:
        distance = RequirementEmbedding.embedding.cosine_distance(list(vector)).label("distance")
        result = await self.session.execute(
            select(RequirementEmbedding, distance)
            .where(RequirementEmbedding.visa_type == visa_type)
            .order_by(distance)
            .limit(k)
        )
        return [_chunk(row, 1.0 - float(dist)) for row, dist in result.all()]


class InMemoryVectorStore:
    def __init__(self, items: Sequence[tuple[Chunk, Sequence[float]]]) -> None:
        self.items = list(items)

    async def search(self, visa_type: str, vector: Sequence[float], k: int) -> list[Chunk]:
        def cosine(a: Sequence[float], b: Sequence[float]) -> float:
            dot = sum(x * y for x, y in zip(a, b))
            norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
            return dot / norm if norm else 0.0

        scored = [replace(c, score=cosine(v, vector)) for c, v in self.items if c.visa_type == visa_type]
        return sorted(scored, key=lambda c: c.score, reverse=True)[:k]
