"""Embed every requirement entry, and the visa catalog, into the requirement_embeddings table (pgvector).

Usage (from backend/), after scripts.load_requirements:
    python -m scripts.embed_requirements

Repeatable: entries whose text and citation are unchanged are skipped, changed or new
entries are re-embedded, and embeddings for entries that no longer exist are deleted.
"""
import asyncio
import sys

from sqlmodel import delete, select

from agents.embeddings import Embedder, chunk_text, content_hash, get_embedder
from database.connection import AsyncSessionLocal, close_db, init_db
from agents.vector_store import Chunk
from database.models import RequirementEmbedding, VisaRequirement
from services.catalog import catalog_chunks


def _citation_key(r) -> str:
    return f"{r.source_url}|{r.source_title}|{r.verified_date.isoformat()}"


def _requirement_chunk(r: VisaRequirement) -> Chunk:
    return Chunk(
        visa_type=r.visa_type.value, slug=r.slug, category=r.category.value, title=r.title, text=r.text,
        purpose=r.purpose, source_url=r.source_url, source_title=r.source_title, verified_date=r.verified_date,
    )


async def sync_embeddings(session, embedder: Embedder, *, include_catalog: bool = True) -> dict[str, int]:
    """Bring requirement_embeddings in line with visa_requirements (and the visa catalog).

    Caller owns the transaction. Catalog chunks use the visa code as visa_type ("TN", "O-1"),
    so retrieval for a catalog visa works exactly like it does for F-1 and H-1B.
    """
    requirements = (await session.execute(select(VisaRequirement))).scalars().all()
    docs = [_requirement_chunk(r) for r in requirements] + (catalog_chunks() if include_catalog else [])
    existing = {
        (e.visa_type, e.slug): e
        for e in (await session.execute(select(RequirementEmbedding))).scalars().all()
    }

    todo = []
    for d in docs:
        chunk = chunk_text(d.visa_type, d.category, d.title, d.text, d.purpose)
        digest = content_hash(embedder.model_name, f"{chunk}\n{_citation_key(d)}")
        current = existing.pop((d.visa_type, d.slug), None)
        if current is not None and current.content_hash == digest:
            continue
        todo.append((d, chunk, digest, current))

    vectors = embedder.embed([chunk for _, chunk, _, _ in todo]) if todo else []
    for (d, _, digest, current), vector in zip(todo, vectors):
        row = current or RequirementEmbedding(visa_type=d.visa_type, slug=d.slug)
        row.category = d.category
        row.title, row.text, row.purpose = d.title, d.text, d.purpose
        row.source_url, row.source_title, row.verified_date = d.source_url, d.source_title, d.verified_date
        row.content_hash, row.model, row.embedding = digest, embedder.model_name, vector
        session.add(row)

    for stale in existing.values():
        await session.execute(delete(RequirementEmbedding).where(RequirementEmbedding.id == stale.id))

    return {
        "embedded": len(todo),
        "unchanged": len(docs) - len(todo),
        "deleted": len(existing),
    }


async def main() -> int:
    await init_db()
    try:
        async with AsyncSessionLocal() as session, session.begin():
            stats = await sync_embeddings(session, get_embedder())
    finally:
        await close_db()
    print(f"Embeddings: {stats['embedded']} embedded, {stats['unchanged']} unchanged, {stats['deleted']} deleted")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
