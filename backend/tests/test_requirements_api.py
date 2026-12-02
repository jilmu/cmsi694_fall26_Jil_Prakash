"""API tests for GET /api/requirements, backed by an in-memory SQLite database."""
from datetime import date

import pytest

from schemas.requirements import RequirementDataset
from services.requirements import requirements_service
from tests.db_app import app_client, run
from tests.requirements_fixtures import sample_dataset

CITATION_FIELDS = ("source_url", "source_title", "verified_date")


def sample() -> list[RequirementDataset]:
    return [RequirementDataset.model_validate(sample_dataset())]


def get(path: str, datasets=None):
    async def go():
        async with app_client(datasets) as (client, _):
            return await client.get(path)

    return run(go())


@pytest.mark.parametrize("path", ["F-1", "f-1", "F1", "f1"])
def test_valid_visa_type_returns_all_groups(path):
    res = get(f"/api/requirements/{path}", sample())
    assert res.status_code == 200
    body = res.json()
    assert body["visa_type"] == "F-1"
    assert body["counts"] == {"eligibility": 1, "documents": 1, "process_steps": 2}
    assert len(body["eligibility"]) == 1 and len(body["documents"]) == 1


@pytest.mark.parametrize("path,visa", [("F-1", "F-1"), ("H-1B", "H-1B"), ("h1b", "H-1B"), ("H 1B", "H-1B")])
def test_one_endpoint_serves_every_supported_type(path, visa):
    res = get(f"/api/requirements/{path}")
    assert res.status_code == 200
    body = res.json()
    assert body["visa_type"] == visa
    assert all(body["counts"][k] > 0 for k in ("eligibility", "documents", "process_steps"))


@pytest.mark.parametrize("path", ["F-1", "H-1B"])
def test_every_item_has_citation_fields(path):
    body = get(f"/api/requirements/{path}").json()
    items = body["eligibility"] + body["documents"] + body["process_steps"]
    assert items
    for item in items:
        for field in CITATION_FIELDS:
            assert item[field], f"{item['slug']} missing {field}"
        assert item["source_url"].startswith("https://")
        date.fromisoformat(item["verified_date"])


def test_documents_include_purpose():
    doc = get("/api/requirements/F-1", sample()).json()["documents"][0]
    assert doc["purpose"]


def test_process_steps_returned_in_order():
    steps = get("/api/requirements/F-1", sample()).json()["process_steps"]
    assert [s["step_order"] for s in steps] == [1, 2]


def test_last_verified_date():
    assert get("/api/requirements/F-1", sample()).json()["last_verified"] == "2026-10-12"


@pytest.mark.parametrize("path", ["XYZ", "F-2", "student", "J-1", "H-1"])
def test_unsupported_visa_type_returns_404(path):
    res = get(f"/api/requirements/{path}", sample())
    assert res.status_code == 404
    assert "Unsupported visa type" in res.json()["detail"]
    assert "H-1B" in res.json()["detail"]


def test_supported_type_with_no_data_returns_404():
    res = get("/api/requirements/H-1B", sample())  # only F-1 loaded
    assert res.status_code == 404
    assert res.json()["detail"] == "No requirements loaded for H-1B"


def test_list_supported_types():
    body = get("/api/requirements", sample()).json()
    assert body == {"visa_types": [
        {"visa_type": "F-1", "entry_count": 4},
        {"visa_type": "H-1B", "entry_count": 0},
    ]}


def test_list_supported_types_when_empty():
    body = get("/api/requirements", []).json()
    assert all(v["entry_count"] == 0 for v in body["visa_types"])


# ---------------------------------------------------------------------------
# Caching
# ---------------------------------------------------------------------------

def test_repeat_lookup_is_served_from_cache():
    async def go():
        async with app_client(sample()) as (client, _):
            first = await client.get("/api/requirements/F-1")
            second = await client.get("/api/requirements/f1")
            return first, second

    first, second = run(go())
    assert first.headers["X-Cache"] == "MISS"
    assert second.headers["X-Cache"] == "HIT"
    assert first.json() == second.json()


def test_cache_is_per_visa_type():
    async def go():
        async with app_client() as (client, _):
            a = await client.get("/api/requirements/F-1")
            b = await client.get("/api/requirements/H-1B")
            return a.headers["X-Cache"], b.headers["X-Cache"], b.json()["visa_type"]

    assert run(go()) == ("MISS", "MISS", "H-1B")


def test_cache_clears_when_data_changes():
    async def go():
        async with app_client(sample()) as (client, db):
            before = await client.get("/api/requirements/F-1")
            changed = sample_dataset()
            changed["entries"][0]["title"] = "Accepted by an SEVP-approved school (updated)"
            await db.load([RequirementDataset.model_validate(changed)])
            after = await client.get("/api/requirements/F-1")
            return before, after

    before, after = run(go())
    assert before.headers["X-Cache"] == "MISS"
    assert after.headers["X-Cache"] == "MISS"
    assert after.json()["eligibility"][0]["title"].endswith("(updated)")


def test_cache_drops_entry_when_data_is_removed():
    async def go():
        async with app_client(sample()) as (client, db):
            await client.get("/api/requirements/F-1")
            async with db.session_factory() as session, session.begin():
                from sqlmodel import delete

                from database.models import VisaRequirement

                await session.execute(delete(VisaRequirement))
            return await client.get("/api/requirements/F-1")

    assert run(go()).status_code == 404


def test_invalidate_forces_rebuild():
    async def go():
        async with app_client(sample()) as (client, _):
            await client.get("/api/requirements/F-1")
            requirements_service.invalidate()
            return await client.get("/api/requirements/F-1")

    assert run(go()).headers["X-Cache"] == "MISS"
