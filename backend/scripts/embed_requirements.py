"""Embed every requirement entry into the requirement_embeddings table (pgvector).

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
from database.models import RequirementEmbedding, VisaRequirement


def _citation_key(r) -> str:
    return f"{r.source_url}|{r.source_title}|{r.verified_date.isoformat()}"


async def sync_embeddings(session, embedder: Embedder) -> dict[str, int]:
    """Bring requirement_embeddings in line with visa_requirements. Caller owns the transaction."""
    requirements = (await session.execute(select(VisaRequirement))).scalars().all()
    existing = {
        (e.visa_type, e.slug): e
        for e in (await session.execute(select(RequirementEmbedding))).scalars().all()
    }

    todo = []
    for r in requirements:
        vt = r.visa_type.value
        chunk = chunk_text(vt, r.category.value, r.title, r.text, r.purpose)
        digest = content_hash(embedder.model_name, f"{chunk}\n{_citation_key(r)}")
        current = existing.pop((vt, r.slug), None)
        if current is not None and current.content_hash == digest:
            continue
        todo.append((r, chunk, digest, current))

    vectors = embedder.embed([chunk for _, chunk, _, _ in todo]) if todo else []
    for (r, _, digest, current), vector in zip(todo, vectors):
        row = current or RequirementEmbedding(visa_type=r.visa_type.value, slug=r.slug)
        row.category = r.category.value
        row.title, row.text, row.purpose = r.title, r.text, r.purpose
        row.source_url, row.source_title, row.verified_date = r.source_url, r.source_title, r.verified_date
        row.content_hash, row.model, row.embedding = digest, embedder.model_name, vector
        session.add(row)

    for stale in existing.values():
        await session.execute(delete(RequirementEmbedding).where(RequirementEmbedding.id == stale.id))

    return {
        "embedded": len(todo),
        "unchanged": len(requirements) - len(todo),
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
