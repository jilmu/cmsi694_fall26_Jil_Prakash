"""Story 4: every entry gets an embedding with its citation, and re-running is safe.

The sync logic runs against SQLite (pgvector's column type stores the vector as text
there). The pgvector similarity query itself is tested against Postgres when
TEST_DATABASE_URL points at a database with the vector extension.
"""
import asyncio
from datetime import date
import os

import pytest
from sqlmodel import select

from agents.vector_store import PgVectorStore
from database.models import RequirementEmbedding, VisaRequirement
from schemas.requirements import RequirementDataset
from scripts.embed_requirements import sync_embeddings
from tests.db_app import app_client, run
from tests.fakes import HashEmbedder
from tests.requirements_fixtures import sample_dataset


async def embed_all(db, embedder=None, include_catalog=False):
    async with db.session_factory() as session, session.begin():
        return await sync_embeddings(session, embedder or HashEmbedder(), include_catalog=include_catalog)


async def rows(db):
    return await db.all(RequirementEmbedding)


def test_every_entry_gets_an_embedding_with_source_metadata():
    async def go():
        async with app_client() as (_, db):
            stats = await embed_all(db)
            return stats, await rows(db), await db.all(VisaRequirement)

    stats, embedded, requirements = run(go())
    assert stats == {"embedded": len(requirements), "unchanged": 0, "deleted": 0}
    assert {(e.visa_type, e.slug) for e in embedded} == {(r.visa_type.value, r.slug) for r in requirements}
    for e in embedded:
        assert len(e.embedding) == HashEmbedder.dims
        assert e.source_url.startswith("https://") and e.source_title and e.verified_date
        assert e.model == HashEmbedder.model_name


def test_visa_catalog_is_embedded_alongside_the_checklists():
    from services.catalog import catalog_chunks, load_catalog

    async def go():
        async with app_client() as (_, db):
            first = await embed_all(db, include_catalog=True)
            again = await embed_all(db, include_catalog=True)
            return first, again, await rows(db), await db.all(VisaRequirement)

    first, again, embedded, requirements = run(go())
    chunks = catalog_chunks()
    assert first["embedded"] == len(requirements) + len(chunks)
    assert again == {"embedded": 0, "unchanged": len(requirements) + len(chunks), "deleted": 0}
    codes = {e.visa_type for e in embedded}
    deep = {e.code for e in load_catalog().entries if e.full_checklist}
    assert {e.code for e in load_catalog().entries} - deep <= codes  # every catalog visa is searchable
    tn = [e for e in embedded if e.visa_type == "TN"]
    assert tn and all(e.category == "catalog" and e.source_url.startswith("https://www.uscis.gov/") for e in tn)


def test_rerun_without_changes_does_nothing():
    async def go():
        async with app_client() as (_, db):
            await embed_all(db)
            return await embed_all(db)

    stats = run(go())
    assert stats["embedded"] == 0 and stats["deleted"] == 0 and stats["unchanged"] > 0


def test_changed_added_and_removed_entries_are_synced():
    async def go():
        async with app_client([RequirementDataset.model_validate(sample_dataset())]) as (_, db):
            await embed_all(db)
            data = sample_dataset()
            data["entries"][0]["text"] = "Updated text from the official page."
            data["entries"].pop(1)  # remove the document entry... keep one document:
            data["entries"].insert(1, {
                "slug": "passport", "category": "document", "title": "Passport", "text": "A valid passport.",
                "purpose": "Identity.", **{k: data["entries"][0][k] for k in ("source_url", "source_title", "verified_date")},
            })
            await db.load([RequirementDataset.model_validate(data)])
            stats = await embed_all(db)
            return stats, {e.slug: e for e in await rows(db)}

    stats, by_slug = run(go())
    assert stats == {"embedded": 2, "unchanged": 2, "deleted": 1}
    assert "form-i-20" not in by_slug and "passport" in by_slug
    assert by_slug["sevp-school"].text == "Updated text from the official page."


def test_citation_change_triggers_reembed():
    async def go():
        async with app_client([RequirementDataset.model_validate(sample_dataset())]) as (_, db):
            await embed_all(db)
            data = sample_dataset()
            data["entries"][2]["verified_date"] = "2026-11-01"
            await db.load([RequirementDataset.model_validate(data)])
            return await embed_all(db)

    assert run(go())["embedded"] == 1


PG_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not PG_URL, reason="set TEST_DATABASE_URL to a Postgres database with pgvector")
def test_pgvector_similarity_query():
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker

    async def go():
        engine = create_async_engine(PG_URL)
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await conn.run_sync(lambda c: RequirementEmbedding.metadata.create_all(c, tables=[RequirementEmbedding.__table__]))
        factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        try:
            async with factory() as session:
                async with session.begin():
                    await session.execute(text("DELETE FROM requirement_embeddings WHERE visa_type = 'TEST'"))
                    embedder = HashEmbedder()
                    for slug, words in [("fee", "sevis fee payment"), ("photo", "passport photo"), ("steps", "interview steps")]:
                        session.add(RequirementEmbedding(
                            visa_type="TEST", slug=slug, category="document", title=slug, text=words, source_url="https://x.gov",
                            source_title="X", verified_date=date(2026, 10, 27), content_hash=slug, model="test",
                            embedding=embedder.embed([words])[0],
                        ))
            async with factory() as session:
                q = HashEmbedder().embed(["how do I pay the sevis fee"])[0]
                results = await PgVectorStore(session).search("TEST", q, 2)
            async with factory() as session, session.begin():
                await session.execute(text("DELETE FROM requirement_embeddings WHERE visa_type = 'TEST'"))
            return results
        finally:
            await engine.dispose()

    results = asyncio.run(go())
    assert [r.slug for r in results][0] == "fee"
    assert results[0].score > results[1].score and results[0].source_url == "https://x.gov"
