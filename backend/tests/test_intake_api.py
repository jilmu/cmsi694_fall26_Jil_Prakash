"""API tests for POST /api/intake using an in-memory stand-in for the DB session."""
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.errors import register_error_handlers
from api.routes.intake import router
from database.connection import get_session
from database.models import IntakeSubmission

from tests.test_intake_validation import STUDY, WORK


class FakeSession:
    def __init__(self):
        self.added: list = []

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        pass


@pytest.fixture
def fake_session():
    return FakeSession()


@pytest.fixture
def client(fake_session):
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(router)

    async def override():
        yield fake_session

    app.dependency_overrides[get_session] = override
    return TestClient(app)


def test_valid_study_submission_is_persisted(client, fake_session):
    res = client.post("/api/intake", json=STUDY)
    assert res.status_code == 201
    body = res.json()
    assert len(fake_session.added) == 1
    stored = fake_session.added[0]
    assert isinstance(stored, IntakeSubmission)
    assert body["id"] == str(stored.id)
    assert stored.school == "University of Toronto"
    assert stored.job_title is None


def test_valid_work_submission_returns_record_id(client, fake_session):
    sid = str(uuid.uuid4())
    res = client.post("/api/intake", json={**WORK, "session_id": sid})
    assert res.status_code == 201
    body = res.json()
    uuid.UUID(body["id"])
    assert body["session_id"] == sid
    assert fake_session.added[0].offer_status.value == "have_offer"


def test_session_id_generated_when_absent(client):
    body = client.post("/api/intake", json=STUDY).json()
    uuid.UUID(body["session_id"])


def test_incomplete_submission_rejected_with_field_errors(client, fake_session):
    res = client.post("/api/intake", json={"intent": "study"})
    assert res.status_code == 422
    body = res.json()
    assert body["detail"] == "Validation failed"
    fields = {e["field"] for e in body["errors"]}
    assert {"nationality", "current_status"} <= fields
    assert any(e["message"] == "Nationality is required" for e in body["errors"])
    assert fake_session.added == []


def test_wrong_branch_rejected(client):
    res = client.post("/api/intake", json={**STUDY, "job_title": "Engineer"})
    assert res.status_code == 422
    assert "not allowed" in res.json()["errors"][0]["message"]


def test_malformed_json_rejected_with_400(client, fake_session):
    res = client.post("/api/intake", content="{not json", headers={"Content-Type": "application/json"})
    assert res.status_code == 400
    assert res.json()["detail"] == "Malformed JSON body"
    assert fake_session.added == []


@pytest.mark.parametrize("payload", [[], "hello", 42])
def test_non_object_body_rejected(client, payload):
    assert client.post("/api/intake", json=payload).status_code == 422


def test_empty_body_rejected(client):
    assert client.post("/api/intake").status_code == 422


def test_options_endpoint(client):
    body = client.get("/api/intake/options").json()
    assert {"value": "US", "label": "United States"} in body["countries"]
    assert [i["value"] for i in body["intents"]] == ["study", "work"]
    assert len(body["offer_statuses"]) == 3
