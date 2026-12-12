"""Visa catalog (post-Sprint 5): every common U.S. visa, cited; suggestions; the sponsorship fix.

Found in user testing: "I have a job offer but they cannot sponsor H-1B" still matched the
H-1B, and "I cannot be on H-1B" got a generic reply instead of other options.
"""
import json

import pytest
from pydantic import ValidationError

from schemas.catalog import Catalog
from services.catalog import CATALOG_PATH, catalog_chunks, load_catalog, resolve, suggest
from services.matching import MatchStatus, match_profile
from tests.db_app import app_client, run
from tests.fakes import ScriptedLLM, profile_json
from tests.test_assistant_api import VERIFIED, StaticStore, answer, converse

H1B_WORKER = dict(nationality="NG", current_status="in_home_country", intent="work", job_title="Assistant Nurse",
                  offer_status="have_offer")


# --- Dataset ---------------------------------------------------------------------------

def test_catalog_covers_the_common_visas_with_citations():
    entries = load_catalog().entries
    codes = {e.code for e in entries}
    for code in ("F-1", "H-1B", "J-1", "O-1", "TN", "L-1A", "L-1B", "E-3", "H-1B1", "OPT", "STEM-OPT", "B-1",
                 "EB-1", "EB-2", "EB-3", "EB-5", "IR", "DV", "H-4", "F-2"):
        assert code in codes
    assert len(entries) >= 30
    for e in entries:
        assert e.source_url.startswith("https://") and ".gov/" in e.source_url
        assert e.requirements and e.summary
    assert {e.code for e in entries if e.full_checklist} == {"F-1", "H-1B"}


def test_catalog_rejects_entries_without_a_gov_source():
    data = json.loads(CATALOG_PATH.read_text())
    data["entries"][0]["source_url"] = "https://example.com/visa"
    with pytest.raises(ValidationError):
        Catalog.model_validate(data)


def test_catalog_rejects_duplicate_codes():
    data = json.loads(CATALOG_PATH.read_text())
    data["entries"].append(data["entries"][0])
    with pytest.raises(ValidationError, match="duplicate"):
        Catalog.model_validate(data)


@pytest.mark.parametrize("mention,codes", [
    ("TN", ["TN"]), ("tn visa", ["TN"]), ("L1", ["L-1A", "L-1B"]), ("l-1b", ["L-1B"]), ("O1 visa", ["O-1"]),
    ("H1B", ["H-1B"]), ("stem opt", ["STEM-OPT"]), ("NIW", ["EB-2"]), ("K-1", []), ("citizenship", []),
])
def test_resolve_mentions(mention, codes):
    assert resolve(mention) == codes


def test_catalog_chunks_skip_the_deep_tier_and_keep_citations():
    chunks = catalog_chunks()
    assert not {c.visa_type for c in chunks} & {"F-1", "H-1B"}
    assert all(c.source_url and c.verified_date for c in chunks)
    assert {"overview", "requirement-1"} <= {c.slug for c in chunks if c.visa_type == "TN"}


# --- Matching and suggestions -----------------------------------------------------------

def test_employer_that_cannot_sponsor_is_not_an_h1b_match():
    assert match_profile(H1B_WORKER).visa_type.value == "H-1B"
    assert match_profile({**H1B_WORKER, "h1b_sponsor": "unsure"}).visa_type.value == "H-1B"
    result = match_profile({**H1B_WORKER, "h1b_sponsor": "no"})
    assert result.status == MatchStatus.undetermined and result.rule_id == "R5_no_h1b_sponsor"
    assert result.visa_type is None and result.missing_fields == []


def test_suggestions_put_nationality_visas_first_and_skip_h1b_without_a_sponsor():
    canadian = suggest({**H1B_WORKER, "nationality": "CA"}, no_h1b_sponsor=True)
    assert canadian[0].code == "TN" and "Canada" in canadian[0].why
    assert "H-1B" not in [s.code for s in canadian]
    assert "EB-3" in [s.code for s in canadian]  # an employer may still sponsor a green card
    assert suggest({**H1B_WORKER, "nationality": "AU"})[0].code == "E-3"
    assert suggest({**H1B_WORKER, "nationality": "SG"})[0].code == "H-1B1"
    assert all(s.condition for s in canadian)  # every suggestion says what it depends on


def test_study_suggestions():
    codes = [s.code for s in suggest({"nationality": "IN", "intent": "study"}, exclude=["F-1"])]
    assert codes[0] == "J-1" and "TN" not in codes


# --- API --------------------------------------------------------------------------------

def test_catalog_api_groups_entries_and_looks_up_codes():
    async def go():
        async with app_client() as (client, _):
            listing = (await client.get("/api/catalog")).json()
            tn = await client.get("/api/catalog/tn")
            missing = await client.get("/api/catalog/K-1")
            return listing, tn, missing

    listing, tn, missing = run(go())
    assert listing["count"] == len(load_catalog().entries)
    assert [g["key"] for g in listing["categories"]][:2] == ["work", "study"]
    assert tn.status_code == 200 and tn.json()["code"] == "TN" and tn.json()["nationalities"] == ["CA", "MX"]
    assert missing.status_code == 404


def test_intake_stores_sponsorship_and_match_returns_suggestions():
    async def go():
        async with app_client() as (client, _):
            created = await client.post("/api/intake", json={**H1B_WORKER, "nationality": "MX", "h1b_sponsor": "no"})
            pid = created.json()["id"]
            return created, (await client.get(f"/api/intake/{pid}")).json(), (await client.get(f"/api/match/{pid}")).json()

    created, stored, match = run(go())
    assert created.status_code == 201 and stored["h1b_sponsor"] == "no"
    assert match["status"] == "undetermined" and match["rule_id"] == "R5_no_h1b_sponsor"
    codes = [s["code"] for s in match["suggestions"]]
    assert codes[0] == "TN" and "H-1B" not in codes
    assert all(s["source_url"].startswith("https://") for s in match["suggestions"])


def test_sponsorship_is_not_allowed_for_study():
    async def go():
        async with app_client() as (client, _):
            return await client.post("/api/intake", json={
                "nationality": "IN", "current_status": "in_home_country", "intent": "study",
                "school": "ASU", "program": "MS CS", "h1b_sponsor": "no"})

    assert run(go()).status_code == 422


# --- Assistant: the transcript from user testing ----------------------------------------

def test_cannot_sponsor_after_an_h1b_match_rematches_and_suggests(monkeypatch):
    llm = ScriptedLLM(
        profile_json(**H1B_WORKER),
        profile_json(offer_status="have_offer", h1b_sponsor="no", visa_types_mentioned=["H-1B"]),
    )
    replies, saved, _ = converse(["Nigerian, offered an assistant nurse job in the US, I'm at home",
                                  "i have job offer but they cannot sponsor h1b visa"], llm, monkeypatch=monkeypatch)
    first, second = replies
    assert first["kind"] == "matched" and "If they can't" in first["reply"]
    assert second["kind"] == "no_match" and second["state"]["visa_type"] is None
    assert "can only be filed by your employer" in second["reply"]
    codes = [s["code"] for s in second["suggestions"]]
    assert codes and "H-1B" not in codes and "L-1A" in codes and "EB-3" in codes
    assert "Here are other visas you could look into" in second["reply"]
    assert any(c["source_url"].startswith("https://www.uscis.gov/") for c in second["citations"])
    assert saved[-1].h1b_sponsor == "no"


def test_asking_for_other_options_lists_alternatives(monkeypatch):
    llm = ScriptedLLM(
        profile_json(**{**H1B_WORKER, "nationality": "CA"}),
        profile_json(wants_alternatives=True, excluded_visas=["H-1B"], visa_types_mentioned=["H-1B"]),
    )
    replies, _, _ = converse(["Canadian with a nurse offer, at home", "i cannot be on h1b"], llm, monkeypatch=monkeypatch)
    reply = replies[1]
    assert reply["kind"] == "suggestions"
    codes = [s["code"] for s in reply["suggestions"]]
    assert codes[0] == "TN" and "H-1B" not in codes
    assert reply["state"]["excluded_visas"] == ["H-1B"]
    assert "What would you like to know" not in reply["reply"]


def test_no_offer_yet_gets_suggestions_too(monkeypatch):
    llm = ScriptedLLM(profile_json(**{**H1B_WORKER, "offer_status": "no_offer"}))
    replies, _, _ = converse(["I want to work in the US but I don't have a job offer yet"], llm, monkeypatch=monkeypatch)
    assert replies[0]["kind"] == "no_match" and replies[0]["suggestions"]


def test_question_about_a_catalog_visa_is_answered_from_its_page(monkeypatch):
    store = StaticStore("overview", "requirement-1")
    llm = ScriptedLLM(
        profile_json(question="What is the TN visa?", visa_types_mentioned=["TN"]),
        answer("The TN lets Canadian and Mexican citizens work in the U.S. at a professional level.", ids=(1,)),
        VERIFIED,
    )
    replies, _, _ = converse(["what is TN visa"], llm, store=store, monkeypatch=monkeypatch)
    reply = replies[0]
    assert reply["kind"] == "answer" and store.searches == ["TN"]
    assert reply["citations"][0]["source_url"].endswith("/tn-usmca-professionals")


def test_comparing_two_visas_searches_both(monkeypatch):
    store = StaticStore("overview", "requirement-1", "specialty-occupation")
    llm = ScriptedLLM(
        profile_json(question="What is the difference between the TN and the H-1B?", visa_types_mentioned=["TN", "H-1B"]),
        answer("Both are for professional work.", ids=(1, 2)),
        VERIFIED,
    )
    replies, _, _ = converse(["difference between TN and H-1B?"], llm, store=store, monkeypatch=monkeypatch)
    assert sorted(store.searches) == ["H-1B", "TN"] and replies[0]["kind"] == "answer"


def test_suggestions_come_as_soon_as_h1b_is_ruled_out_mid_conversation(monkeypatch):
    # Live run: "I want to work but no offer yet" kept re-asking about the offer with no alternatives.
    llm = ScriptedLLM(
        profile_json(intent="work", nationality="AL", job_title="Assistant Nurse", offer_status="no_offer"),
        profile_json(offer_status="have_offer", h1b_sponsor="no"),
    )
    replies, saved, _ = converse(["work in the US, Albanian assistant nurse, no offer yet",
                                  "i have job offer but they cannot sponsor h1b visa"], llm, monkeypatch=monkeypatch)
    first, second = replies
    assert first["suggestions"] and first["asked"]["field"] == "offer_status"
    assert first["reply"].index("Here are other visas") < first["reply"].index("job offer - or")  # question stays last
    assert second["suggestions"] and "H-1B" not in [s["code"] for s in second["suggestions"]]
    assert second["asked"]["field"] == "current_status" and saved == []


def test_asking_again_for_alternatives_doesnt_resave_or_repeat(monkeypatch):
    llm = ScriptedLLM(
        profile_json(**H1B_WORKER, h1b_sponsor="no"),
        profile_json(wants_alternatives=True, excluded_visas=["H-1B"], h1b_sponsor="no"),
    )
    replies, saved, decisions = converse(["nurse offer, employer can't sponsor H-1B, I'm Nigerian, at home",
                                          "i cannot be on h1b"], llm, monkeypatch=monkeypatch)
    assert replies[0]["kind"] == "no_match" and replies[1]["kind"] == "suggestions"
    assert "I can't match you" not in replies[1]["reply"]
    assert len(saved) == 1 and len(decisions) == 1
    assert "- L-1A intracompany transferee (executive or manager). Transfers" in replies[1]["reply"]


def test_an_incomplete_profile_doesnt_undo_a_match(monkeypatch):
    # Eval regression: a follow-up that implies "study" restates part of the profile.
    from agents.pipeline import _question_visa
    from schemas.assistant import AssistantState

    assert _question_visa("Can I just study on a tourist visa instead?", AssistantState(visa_type="F-1")) == "F-1"


def test_restating_the_profile_doesnt_repeat_suggestions(monkeypatch):
    store = StaticStore("overview", "requirement-1")
    llm = ScriptedLLM(
        profile_json(**{**H1B_WORKER, "nationality": "CA"}, h1b_sponsor="no", excluded_visas=["H-1B"]),
        # The model restates what it already knows alongside the new question.
        profile_json(**{**H1B_WORKER, "nationality": "CA"}, h1b_sponsor="no", question="What do I need for the TN?",
                     visa_types_mentioned=["TN"], wants_alternatives=True, excluded_visas=["H-1B"]),
        answer("You must be a citizen of Canada or Mexico."),
        VERIFIED,
    )
    replies, _, _ = converse(["Canadian nurse, offer, they won't sponsor H-1B, at home", "what do I need for the TN?"],
                             llm, store=store, monkeypatch=monkeypatch)
    assert replies[0]["suggestions"]
    assert replies[1]["kind"] == "answer" and not replies[1]["suggestions"]
    assert "Here are other visas" not in replies[1]["reply"]


ALBANIAN_NURSE = dict(nationality="AL", current_status="in_home_country", intent="work", job_title="Assistant Nurse",
                      offer_status="have_offer", h1b_sponsor="no")


def test_just_give_me_the_best_one_picks_one_with_its_condition(monkeypatch):
    # Live testing: "just give me only one but best" was rewritten as "Which single visa (other
    # than the H-1B) is the best fit for me?", searched as an H-1B question, and came back "can't find".
    llm = ScriptedLLM(
        profile_json(**ALBANIAN_NURSE),
        profile_json(**ALBANIAN_NURSE, wants_best_option=True,
                     question="Which single visa (other than the H-1B) is the best fit for me as an assistant nurse?",
                     visa_types_mentioned=["H-1B"]),
    )
    store = StaticStore("specialty-occupation")
    replies, saved, _ = converse(["Albanian assistant nurse, have an offer, they can't sponsor H-1B, I'm at home",
                                  "just give me only one but best"], llm, store=store, monkeypatch=monkeypatch)
    reply = replies[1]
    assert reply["kind"] == "suggestions" and store.searches == []  # no H-1B search
    assert [s["code"] for s in reply["suggestions"]] == ["EB-3"]
    assert "If you want just one to start with, look at the EB-3" in reply["reply"]
    assert "It only works if your employer will sponsor a green card" in reply["reply"]
    assert "can't tell whether you qualify" in reply["reply"]
    assert [c["source_url"] for c in reply["citations"]] == [
        "https://www.uscis.gov/working-in-the-united-states/permanent-workers/employment-based-immigration-third-preference-eb-3"]
    assert len(saved) == 1


def test_best_pick_prefers_a_nationality_visa():
    from services.catalog import best_pick

    assert best_pick({**ALBANIAN_NURSE, "nationality": "CA"}, no_h1b_sponsor=True).code == "TN"
    assert best_pick(ALBANIAN_NURSE, no_h1b_sponsor=True).code == "EB-3"
    assert best_pick({**ALBANIAN_NURSE, "offer_status": "no_offer", "h1b_sponsor": None}, exclude=["H-1B"]).code == "O-1"


def test_a_real_question_about_another_visa_is_still_answered(monkeypatch):
    store = StaticStore("overview")
    llm = ScriptedLLM(
        profile_json(**ALBANIAN_NURSE),
        profile_json(wants_alternatives=True, question="What is the EB-3?", visa_types_mentioned=["EB-3"]),
        answer("The EB-3 is a green card for skilled workers, professionals and other workers."),
        VERIFIED,
    )
    replies, _, _ = converse(["Albanian nurse, offer, no H-1B sponsor, at home", "what is the EB-3?"], llm, store=store,
                             monkeypatch=monkeypatch)
    assert replies[1]["kind"] == "answer" and store.searches == ["EB-3"]


@pytest.mark.parametrize("mentions,codes", [
    (["EB-3", "green card"], ["EB-3"]),
    (["green card", "H-1B"], ["EB-1", "EB-2", "EB-3", "EB-5", "IR", "F1-F4", "DV", "H-1B"]),
    (["L1", "L-1B"], ["L-1B"]),
    (["TN", "H-1B"], ["TN", "H-1B"]),
])
def test_question_targets_drop_a_broad_name_when_a_member_is_named(mentions, codes):
    from services.catalog import resolve_question

    assert resolve_question(mentions) == codes


def test_both_writer_and_fact_checker_see_which_visa_each_source_is_for():
    # Eval flake: comparing TN and H-1B, the fact-checker rejected "the H-1B needs a bachelor's
    # degree" because the H-1B source never names the H-1B. Sources now carry their visa.
    from agents import composition, verification
    from tests.fakes import knowledge_chunks

    chunk = next(c for c in knowledge_chunks() if c.visa_type == "H-1B")
    assert 'visa="H-1B"' in composition._sources_block([chunk])
    assert 'visa="H-1B"' in verification._sources_block([chunk])
    assert '"visa" attribute' in verification.SYSTEM_PROMPT


def test_matched_visa_questions_also_search_related_entries_with_reserved_slots():
    from dataclasses import replace

    from agents.retrieval import retrieve
    from tests.fakes import HashEmbedder, knowledge_chunks

    chunks = {c.visa_type: c for c in knowledge_chunks()}

    class Store:
        def __init__(self):
            self.searched = []

        async def search(self, visa_type, vector, k):
            self.searched.append(visa_type)
            if visa_type == "F-1":
                return [replace(chunks["F-1"], slug=f"f{i}", score=0.70 - i * 0.01) for i in range(8)]
            if visa_type == "OPT":
                return [replace(chunks["OPT"], score=0.60)]
            return []

    store = Store()
    out = run(retrieve("Can I work after I graduate?", "F-1", embedder=HashEmbedder(), store=store, related=("OPT", "F-2")))
    assert store.searched == ["F-1", "OPT", "F-2"]
    assert len(out.chunks) == 6 and [c.visa_type for c in out.chunks].count("OPT") == 1  # kept despite 8 closer F-1 chunks
