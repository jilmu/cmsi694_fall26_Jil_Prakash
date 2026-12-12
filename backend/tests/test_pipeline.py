"""Sprint 5: the LangGraph pipeline - retry and safe fallback, graceful degradation at
every stage, sessions and follow-ups, and tracing. Runs through the real API and DB."""
import uuid
from pathlib import Path

import pytest

from agents import pipeline
from agents.llm import LLMError
from api.routes import assistant as assistant_route
from config import settings
from database.models import AssistantMessage, AssistantSession, TraceEvent
from tests.db_app import app_client, run
from tests.fakes import HashEmbedder, ScriptedLLM, profile_json
from tests.test_assistant_api import StaticStore, answer

WORKER = profile_json(nationality="NG", current_status="student_visa", intent="work", job_title="Software Engineer", offer_status="have_offer")
STUDENT = profile_json(nationality="IN", current_status="in_home_country", intent="study", school="Arizona State University", program="M.S. Data Science")
OK = {"unsupported_claims": []}
BAD = {"unsupported_claims": [{"claim": "most applications are approved within 3 days", "reason": "not in the sources"}]}
STAY_Q = profile_json(question="How long can I stay on an H-1B?")


def chat(monkeypatch, messages, llm, store=None, *, sessions=None, admin_token=""):
    """Send (session_label, message) pairs; each label is its own conversation.
    Returns (replies, db) after the run. Plain strings all go to one session."""
    monkeypatch.setattr(assistant_route, "llm_dep", lambda: llm)
    monkeypatch.setattr(settings, "admin_token", admin_token)
    overrides = {assistant_route.embedder_dep: lambda: HashEmbedder(), assistant_route.store_dep: lambda: store or StaticStore("period-of-stay")}

    async def go():
        async with app_client(overrides=overrides) as (client, db):
            ids, replies = {}, []
            for item in messages:
                label, text = item if isinstance(item, tuple) else ("a", item)
                res = await client.post("/api/assistant/message", json={"message": text, "session_id": ids.get(label)})
                assert res.status_code == 200, res.text
                ids[label] = res.json()["session_id"]
                replies.append(res.json())
            extra = {}
            if admin_token is not None:
                extra["client"] = client
                extra["traces_all"] = await client.get("/api/admin/traces", headers={"X-Admin-Token": admin_token})
                extra["traces_failed"] = await client.get("/api/admin/traces?status=verify_failed", headers={"X-Admin-Token": admin_token})
                extra["history"] = await client.get(f"/api/assistant/sessions/{ids.get('a')}") if ids.get("a") else None
            return replies, {
                "sessions": await db.all(AssistantSession), "messages": await db.all(AssistantMessage),
                "traces": await db.all(TraceEvent), **{k: v for k, v in extra.items() if k != "client"},
            }

    return run(go())


def stages(traces, request_id):
    return [(t.stage, t.status) for t in sorted((t for t in traces if str(t.request_id) == request_id), key=lambda t: t.seq)]


# --- Story 2: retry and safe fallback -------------------------------------------

def test_failed_verification_triggers_one_retry_then_passes(monkeypatch):
    llm = ScriptedLLM(WORKER, STAY_Q, answer("Approved in 3 days."), BAD, answer("Up to 6 years."), OK)
    replies, db = chat(monkeypatch, ["...", "how long?"], llm)
    r = replies[1]
    assert r["kind"] == "answer" and r["reply"] == "Up to 6 years."
    assert r["verification"]["status"] == "regenerated"
    assert "most applications are approved within 3 days" in llm.calls[4]["user"]  # feedback reached the composer
    assert stages(db["traces"], r["request_id"]) == [
        ("guard", "ok"), ("interpret", "ok"), ("match", "ok"), ("retrieve", "ok"), ("compose", "ok"),
        ("verify", "verify_failed"), ("retry", "retry"), ("compose", "ok"), ("verify", "ok"), ("respond", "ok"),
    ]


def test_repeated_failure_shows_safe_fallback_with_source_links(monkeypatch):
    llm = ScriptedLLM(WORKER, STAY_Q, answer("Approved in 3 days."), BAD, answer("Still 3 days."), BAD)
    replies, db = chat(monkeypatch, ["...", "how long?"], llm)
    r = replies[1]
    assert r["kind"] == "unverified" and r["verification"]["status"] == "unverified"
    assert r["reply"].startswith("I couldn't verify an answer")
    assert "3 days" not in r["reply"]  # the unverified text is never shown
    assert r["citations"] and r["citations"][0]["source_url"].startswith("https://")
    assert ("fallback", "fallback") in stages(db["traces"], r["request_id"])
    assert len(llm.calls) == 6  # exactly one retry


def test_faithful_answer_is_shown_unchanged(monkeypatch):
    replies, _ = chat(monkeypatch, ["...", "how long?"], ScriptedLLM(WORKER, STAY_Q, answer("Up to 6 years in total."), OK))
    assert replies[1]["reply"] == "Up to 6 years in total." and replies[1]["verification"]["status"] == "verified"


def test_demo_fault_injection_is_caught_by_verification(monkeypatch):
    monkeypatch.setattr(settings, "demo_fault_injection", True)
    llm = ScriptedLLM(WORKER, STAY_Q, answer("Up to 6 years."), BAD, answer("Up to 6 years."), OK)
    replies, db = chat(monkeypatch, ["...", "how long? [demo:bad-answer]"], llm)
    assert pipeline.DEMO_BAD_CLAIM.strip() in llm.calls[3]["user"]  # the corrupted draft went to the verifier
    assert "[demo" not in llm.calls[1]["user"]  # the marker never reaches the model as text
    assert replies[1]["reply"] == "Up to 6 years." and replies[1]["verification"]["status"] == "regenerated"
    composes = [t for t in db["traces"] if t.stage == "compose" and str(t.request_id) == replies[1]["request_id"]]
    assert composes[0].detail.get("demo_fault_injected") is True


def test_demo_marker_is_ignored_when_injection_is_off(monkeypatch):
    replies, _ = chat(monkeypatch, ["...", "how long? [demo:bad-answer]"], ScriptedLLM(WORKER, STAY_Q, answer("Up to 6 years."), OK))
    assert replies[1]["verification"]["status"] == "verified"


# --- Story 3: graceful degradation at every stage ---------------------------------

class Boom:
    def __init__(self, inner, stage):
        self.inner, self.stage = inner, stage

    async def search(self, *a, **k):
        raise RuntimeError("vector store down")


def test_guard_failure_does_not_block(monkeypatch):
    monkeypatch.setattr(pipeline.guardrails, "check_message", lambda m: 1 / 0)
    replies, db = chat(monkeypatch, ["..."], ScriptedLLM(WORKER))
    assert replies[0]["kind"] == "matched"
    assert ("guard", "error") in stages(db["traces"], replies[0]["request_id"])


def test_interpret_crash_degrades_to_form(monkeypatch):
    async def crash(*a, **k):
        raise KeyError("unexpected")

    monkeypatch.setattr(pipeline, "interpret", crash)
    replies, db = chat(monkeypatch, ["hello"], ScriptedLLM())
    assert replies[0]["kind"] == "use_form" and "form" in replies[0]["reply"]
    assert ("interpret", "error") in stages(db["traces"], replies[0]["request_id"])


def test_llm_outage_during_interpret_degrades_to_form(monkeypatch):
    replies, _ = chat(monkeypatch, ["hello"], ScriptedLLM(LLMError("timeout"), LLMError("timeout")))
    assert replies[0]["kind"] == "use_form"


def test_match_crash_degrades_to_form(monkeypatch):
    monkeypatch.setattr(pipeline, "match_profile", lambda p: 1 / 0)
    replies, _ = chat(monkeypatch, ["..."], ScriptedLLM(WORKER))
    assert replies[0]["kind"] == "use_form"


def test_retrieval_failure_says_search_is_unavailable(monkeypatch):
    replies, db = chat(monkeypatch, ["...", "how long?"], ScriptedLLM(WORKER, STAY_Q), Boom(None, "retrieve"))
    assert replies[1]["kind"] == "not_found" and "can't search" in replies[1]["reply"]
    assert ("retrieve", "error") in stages(db["traces"], replies[1]["request_id"])


def test_compose_crash_falls_back_to_sources(monkeypatch):
    async def crash(*a, **k):
        raise ValueError("bad")

    monkeypatch.setattr(pipeline, "compose", crash)
    replies, _ = chat(monkeypatch, ["...", "how long?"], ScriptedLLM(WORKER, STAY_Q))
    assert replies[1]["kind"] == "unverified" and replies[1]["citations"]


def test_verifier_outage_never_shows_an_unchecked_answer(monkeypatch):
    replies, db = chat(monkeypatch, ["...", "how long?"], ScriptedLLM(WORKER, STAY_Q, answer("Unchecked text."), LLMError("timeout")))
    r = replies[1]
    assert r["kind"] == "unverified" and "Unchecked text." not in r["reply"] and r["citations"]
    assert ("verify", "error") in stages(db["traces"], r["request_id"])


def test_pipeline_diagram_doc_matches_the_graph():
    doc = (Path(__file__).resolve().parents[2] / "docs" / "pipeline.md").read_text()
    assert pipeline.GRAPH.get_graph().draw_mermaid().strip() in doc, "run: python -m scripts.pipeline_diagram"


# --- Story 4: sessions and follow-ups ----------------------------------------------

def test_each_session_keeps_its_own_profile_and_history(monkeypatch):
    llm = ScriptedLLM(WORKER, STUDENT)
    replies, db = chat(monkeypatch, [("a", "worker text"), ("b", "student text")], llm)
    assert replies[0]["session_id"] != replies[1]["session_id"]
    assert replies[0]["match"]["visa_type"] == "H-1B" and replies[1]["match"]["visa_type"] == "F-1"
    assert len(db["sessions"]) == 2
    by_session = {}
    for m in db["messages"]:
        by_session.setdefault(str(m.session_id), []).append(m.content)
    assert sorted(len(v) for v in by_session.values()) == [2, 2]
    assert "worker text" not in str(by_session[replies[1]["session_id"]])
    assert "worker text" not in llm.calls[1]["user"]  # session b's model call never saw session a


def test_history_is_passed_to_the_interpretation_agent(monkeypatch):
    llm = ScriptedLLM(WORKER, profile_json(question="How long can I stay on an H-1B?"), answer(), OK)
    chat(monkeypatch, ["I'm a Nigerian engineer with an offer", "how long can I stay?"], llm)
    second = llm.calls[1]["user"]
    assert "<history>" in second and "user: I'm a Nigerian engineer with an offer" in second
    assert "assistant: Based on what you've told me, the H-1B work visa fits" in second


# Three follow-up scenarios. The scripted model returns what a correct reading produces;
# test_live_agents.py runs the same scenarios against the real model.
@pytest.mark.parametrize(
    "first,follow_up,resolved,visa",
    [
        ("How much is the SEVIS fee?", "when do I pay it?", "When do I pay the F-1 SEVIS fee?", "F-1"),
        ("What documents do I need for my F-1 interview?", "and the photo?", "What are the photo requirements for the F-1 visa application?", "F-1"),
        ("How long can I stay on an H-1B?", "can it be extended?", "Can an H-1B be extended beyond the first 3 years?", "H-1B"),
    ],
)
def test_follow_ups_resolve_with_earlier_context(monkeypatch, first, follow_up, resolved, visa):
    llm = ScriptedLLM(
        profile_json(question=first, visa_types_mentioned=[visa]), answer("First answer."), OK,
        profile_json(question=resolved), answer("Second answer."), OK,
    )
    store = StaticStore("sevis-fee-paid", "photo", "period-of-stay")
    replies, db = chat(monkeypatch, [first, follow_up], llm, store)
    assert replies[1]["kind"] == "answer" and replies[1]["reply"] == "Second answer."
    assert first in llm.calls[3]["user"]  # the earlier turn was in the follow-up's context
    retrieve = [t for t in db["traces"] if t.stage == "retrieve" and str(t.request_id) == replies[1]["request_id"]][0]
    assert retrieve.detail["question"] == resolved and retrieve.detail["visa"] == visa


def test_unresolvable_follow_up_gets_a_clarifying_question(monkeypatch):
    llm = ScriptedLLM(profile_json(needs_clarification="Which part do you mean - the fee, the documents or the timeline?"))
    replies, _ = chat(monkeypatch, ["what about that one?"], llm)
    assert replies[0]["kind"] == "clarify" and replies[0]["reply"].startswith("Which part do you mean")


def test_history_endpoint_returns_the_conversation(monkeypatch):
    replies, db = chat(monkeypatch, ["...", "how long?"], ScriptedLLM(WORKER, STAY_Q, answer("Up to 6 years."), OK))
    body = db["history"].json()
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user", "assistant"]
    assert body["messages"][3]["reply"]["citations"] and body["state"]["visa_type"] == "H-1B"


def test_unknown_session_history_is_404(monkeypatch):
    async def go():
        async with app_client() as (client, _):
            return await client.get(f"/api/assistant/sessions/{uuid.uuid4()}")

    assert run(go()).status_code == 404


def test_unknown_session_id_starts_a_new_conversation(monkeypatch):
    monkeypatch.setattr(assistant_route, "llm_dep", lambda: ScriptedLLM(WORKER))
    stale = str(uuid.uuid4())

    async def go():
        async with app_client(overrides={assistant_route.embedder_dep: lambda: HashEmbedder(), assistant_route.store_dep: lambda: StaticStore()}) as (client, _):
            return (await client.post("/api/assistant/message", json={"message": "...", "session_id": stale})).json()

    body = run(go())
    assert body["kind"] == "matched" and body["session_id"] != stale


# --- Story 5: tracing ----------------------------------------------------------------

def test_every_request_is_traceable_by_session_id(monkeypatch):
    replies, db = chat(monkeypatch, ["...", "how long?"], ScriptedLLM(WORKER, STAY_Q, answer("Up to 6 years."), OK))
    sid = replies[0]["session_id"]
    assert {str(t.session_id) for t in db["traces"]} == {sid}
    assert {str(t.request_id) for t in db["traces"]} == {r["request_id"] for r in replies}
    assert all(t.duration_ms >= 0 for t in db["traces"])


def test_traces_hold_no_raw_message_or_free_text_answers(monkeypatch):
    llm = ScriptedLLM(profile_json(nationality="NG", current_status="student_visa", intent="work", job_title="Quantum Llama Wrangler",
                                    offer_status="have_offer", question="Can a Quantum Llama Wrangler email me at jo@x.com?"))
    secret = "I'm Jo, call me at +1 415 555 0199, I'm a Quantum Llama Wrangler"
    replies, db = chat(monkeypatch, [secret], llm, StaticStore())
    dump = str([(t.stage, t.detail) for t in db["traces"]])
    for leak in ("Quantum Llama Wrangler", "415 555", "jo@x.com", "I'm Jo"):
        assert leak not in dump
    interpret = [t for t in db["traces"] if t.stage == "interpret"][0]
    assert interpret.detail["updates"]["job_title"] == "<provided>" and interpret.detail["updates"]["intent"] == "work"
    guard = [t for t in db["traces"] if t.stage == "guard"][0]
    assert guard.detail["message"]["chars"] == len(secret)


def test_failed_verifications_are_easy_to_find(monkeypatch):
    llm = ScriptedLLM(WORKER, STAY_Q, answer("bad"), BAD, answer("Up to 6 years."), OK)
    replies, db = chat(monkeypatch, ["...", "how long?"], llm, admin_token="secret-token")
    failed = db["traces_failed"].json()
    assert db["traces_failed"].status_code == 200 and len(failed) == 1
    assert failed[0]["stage"] == "verify" and failed[0]["request_id"] == replies[1]["request_id"]
    assert failed[0]["detail"]["unsupported"][0]["claim"] == "most applications are approved within 3 days"


def test_admin_traces_need_the_token(monkeypatch):
    _, db = chat(monkeypatch, ["..."], ScriptedLLM(WORKER), admin_token="secret-token")
    assert db["traces_all"].status_code == 200

    async def go(headers):
        async with app_client() as (client, _):
            return (await client.get("/api/admin/traces", headers=headers)).status_code

    assert run(go({"X-Admin-Token": "wrong"})) == 401
    monkeypatch.setattr(settings, "admin_token", "")
    assert run(go({"X-Admin-Token": ""})) == 404  # disabled without a configured token


# Regression (eval baseline, 5 of 7 failures): details that agree with the match keep it.
def test_follow_up_that_adds_profile_detail_keeps_the_matched_visa(monkeypatch):
    llm = ScriptedLLM(
        WORKER,
        profile_json(job_title="Software Engineer", intent="work", question="How long can I stay on an H-1B?"),
        answer("Up to 6 years."), OK,
    )
    replies, _ = chat(monkeypatch, ["...", "as a software engineer, how long can I stay?"], llm)
    r = replies[1]
    assert r["kind"] == "answer" and r["reply"] == "Up to 6 years." and r["asked"] is None
    assert r["state"]["visa_type"] == "H-1B"


def test_a_correction_still_rematches(monkeypatch):
    llm = ScriptedLLM(WORKER, profile_json(offer_status="no_offer"))
    replies, _ = chat(monkeypatch, ["...", "actually the offer fell through"], llm)
    assert replies[1]["kind"] == "no_match" and replies[1]["state"]["visa_type"] is None


# Regression (demo rehearsal): the model restates the unchanged profile alongside a
# clarifying question; the question must still be asked.
def test_clarifying_question_survives_a_restated_profile(monkeypatch):
    restated = {**WORKER, "needs_clarification": "Which fee do you mean: the registration fee or the filing fee?"}
    replies, _ = chat(monkeypatch, ["...", "when do I pay it?"], ScriptedLLM(WORKER, restated))
    assert replies[1]["kind"] == "clarify" and replies[1]["reply"].startswith("Which fee do you mean")
    assert replies[1]["state"]["visa_type"] == "H-1B"


def test_old_trace_events_are_pruned():
    from datetime import datetime, timedelta

    from agents.tracing import prune

    async def go():
        async with app_client() as (_, db):
            now = datetime.utcnow()
            async with db.session_factory() as s, s.begin():
                for days in (1, 29, 31, 90):
                    s.add(TraceEvent(session_id=uuid.uuid4(), request_id=uuid.uuid4(), seq=1, stage="guard", status="ok",
                                     created_at=now - timedelta(days=days)))
            async with db.session_factory() as s, s.begin():
                deleted = await prune(s, days=30)
            return deleted, len(await db.all(TraceEvent))

    assert run(go()) == (2, 2)


# --- Answer feedback (post-Sprint 5) ---------------------------------------------------

def test_feedback_on_a_reply_is_stored_scrubbed_and_listed_for_admins(monkeypatch):
    monkeypatch.setattr(assistant_route, "llm_dep", lambda: ScriptedLLM(WORKER))
    monkeypatch.setattr(settings, "admin_token", "t0ken")

    async def go():
        overrides = {assistant_route.embedder_dep: lambda: HashEmbedder(), assistant_route.store_dep: lambda: StaticStore()}
        async with app_client(overrides=overrides) as (client, db):
            reply = (await client.post("/api/assistant/message", json={"message": "..."})).json()
            ids = {"session_id": reply["session_id"], "request_id": reply["request_id"]}
            ok = await client.post("/api/assistant/feedback", json={**ids, "helpful": False, "comment": "Wrong fee, email me at a@b.com"})
            unknown = await client.post("/api/assistant/feedback", json={**ids, "request_id": str(uuid.uuid4()), "helpful": True})
            too_long = await client.post("/api/assistant/feedback", json={**ids, "helpful": True, "comment": "x" * 501})
            flagged = await client.get("/api/admin/traces?status=not_helpful", headers={"X-Admin-Token": "t0ken"})
            return ok, unknown, too_long, flagged.json()

    ok, unknown, too_long, flagged = run(go())
    assert ok.status_code == 200 and ok.json() == {"recorded": True}
    assert unknown.status_code == 404 and too_long.status_code == 422
    assert len(flagged) == 1 and flagged[0]["stage"] == "feedback"
    assert flagged[0]["detail"]["comment"] == "Wrong fee, email me at <email>"
