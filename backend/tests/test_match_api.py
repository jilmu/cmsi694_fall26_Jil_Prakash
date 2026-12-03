"""API tests for GET /api/match/{profile_id}, backed by an in-memory SQLite database."""
import uuid

import pytest

from database.models import MatchDecision
from tests.db_app import app_client, run
from tests.test_intake_validation import STUDY, WORK


def submit_and_match(payload: dict):
    async def go():
        async with app_client() as (client, db):
            created = await client.post("/api/intake", json=payload)
            assert created.status_code == 201, created.text
            profile_id = created.json()["id"]
            res = await client.get(f"/api/match/{profile_id}")
            return profile_id, res, await db.all(MatchDecision)

    return run(go())


def test_student_profile_matches_f1():
    profile_id, res, _ = submit_and_match(STUDY)
    assert res.status_code == 200
    body = res.json()
    assert body["profile_id"] == profile_id
    assert (body["status"], body["visa_type"], body["rule_id"]) == ("matched", "F-1", "R3_study_f1")
    assert body["missing_fields"] == []


def test_worker_profile_matches_h1b():
    _, res, _ = submit_and_match({**WORK, "offer_status": "have_offer"})
    assert (res.json()["status"], res.json()["visa_type"]) == ("matched", "H-1B")


@pytest.mark.parametrize("offer", ["interviewing", "no_offer"])
def test_worker_without_offer_is_undetermined(offer):
    _, res, _ = submit_and_match({**WORK, "offer_status": offer})
    body = res.json()
    assert res.status_code == 200
    assert body["status"] == "undetermined" and body["visa_type"] is None
    assert [m["field"] for m in body["missing_fields"]] == ["offer_status"]
    assert body["missing_fields"][0]["message"]


def test_unknown_profile_id_returns_clear_404():
    async def go():
        async with app_client() as (client, db):
            pid = uuid.uuid4()
            return pid, await client.get(f"/api/match/{pid}"), await db.all(MatchDecision)

    pid, res, decisions = run(go())
    assert res.status_code == 404
    assert res.json()["detail"] == f"No intake profile found with ID {pid}"
    assert decisions == []


def test_malformed_profile_id_returns_422():
    async def go():
        async with app_client() as (client, _):
            return await client.get("/api/match/not-a-uuid")

    res = run(go())
    assert res.status_code == 422
    assert res.json()["errors"][0]["field"] == "profile_id"


def test_every_decision_is_logged(caplog):
    caplog.set_level("INFO", logger="api.routes.match")
    profile_id, res, decisions = submit_and_match({**WORK, "offer_status": "no_offer"})
    assert len(decisions) == 1
    d = decisions[0]
    assert str(d.profile_id) == profile_id
    assert str(d.id) == res.json()["decision_id"]
    assert (d.status, d.visa_type, d.rule_id) == ("undetermined", None, "R4_work_incomplete")
    assert d.missing_fields == ["offer_status"]
    assert d.rules_version == res.json()["rules_version"]
    assert any(profile_id in r.getMessage() for r in caplog.records)


def test_repeat_matches_are_each_logged():
    async def go():
        async with app_client() as (client, db):
            pid = (await client.post("/api/intake", json=STUDY)).json()["id"]
            await client.get(f"/api/match/{pid}")
            await client.get(f"/api/match/{pid}")
            return await db.all(MatchDecision)

    decisions = run(go())
    assert len(decisions) == 2 and all(d.visa_type == "F-1" for d in decisions)
