"""End-to-end API flow, one run per visa type: submit the intake form -> match -> requirements checklist.

Uses the real routes, the real data files and a real (SQLite) database, making the
same calls in the same order as the frontend results page (frontend/src/lib/results.ts).
The browser half of the flow is covered by frontend/src/__tests__/results-flow.test.tsx.
"""
import pytest

from tests.db_app import app_client, run

STUDENT_FORM = {
    "nationality": "IN",
    "current_status": "in_home_country",
    "intent": "study",
    "school": "Arizona State University",
    "program": "M.S. Data Science",
}
WORKER_FORM = {
    "nationality": "NG",
    "current_status": "student_visa",
    "intent": "work",
    "job_title": "Software Engineer",
    "offer_status": "have_offer",
}


def flow(form: dict):
    async def go():
        async with app_client() as (client, _):
            created = await client.post("/api/intake", json=form)
            assert created.status_code == 201, created.text
            match = await client.get(f"/api/match/{created.json()['id']}")
            assert match.status_code == 200, match.text
            body = match.json()
            if body["status"] != "matched":
                return body, None
            reqs = await client.get(f"/api/requirements/{body['visa_type']}")
            assert reqs.status_code == 200, reqs.text
            return body, reqs.json()

    return run(go())


@pytest.mark.parametrize(
    "form,visa,expected_doc",
    [(STUDENT_FORM, "F-1", "form-i-20"), (WORKER_FORM, "H-1B", "form-i-129")],
    ids=["student-F-1", "worker-H-1B"],
)
def test_form_submission_to_cited_checklist(form, visa, expected_doc):
    match, checklist = flow(form)
    assert match["visa_type"] == visa
    assert checklist["visa_type"] == visa

    for group in ("eligibility", "documents", "process_steps"):
        assert checklist[group], f"{visa} checklist has no {group}"
        for item in checklist[group]:
            assert item["source_url"].startswith("https://") and ".gov" in item["source_url"]
            assert item["source_title"] and item["verified_date"]

    assert expected_doc in {d["slug"] for d in checklist["documents"]}
    assert [s["step_order"] for s in checklist["process_steps"]] == list(
        range(1, len(checklist["process_steps"]) + 1)
    )


def test_worker_without_offer_gets_no_match_with_missing_info():
    match, checklist = flow({**WORKER_FORM, "offer_status": "no_offer"})
    assert checklist is None
    assert match["status"] == "undetermined"
    assert match["missing_fields"][0]["field"] == "offer_status"


def test_stored_answers_can_be_reloaded_to_fix_them():
    """The no-match page sends users back to the form pre-filled from GET /api/intake/{id}."""
    async def go():
        async with app_client() as (client, _):
            pid = (await client.post("/api/intake", json={**WORKER_FORM, "offer_status": "no_offer"})).json()["id"]
            stored = (await client.get(f"/api/intake/{pid}")).json()
            fixed = {k: stored[k] for k in WORKER_FORM} | {"offer_status": "have_offer"}
            new_id = (await client.post("/api/intake", json=fixed)).json()["id"]
            return (await client.get(f"/api/match/{new_id}")).json()

    assert run(go())["visa_type"] == "H-1B"
