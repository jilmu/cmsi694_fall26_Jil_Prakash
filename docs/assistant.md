# VisaPath assistant (Sprints 4-5)

The first AI layer: someone describes their situation in their own words, gets matched to a visa, then asks follow-up questions and gets plain-language answers that cite official sources.

```
message ─► guardrails ─► interpretation agent ─► clarifying question ─┐
              │                (Claude)            or Sprint 3 matcher │
              ▼                                                       ▼
          polite decline                   retrieval agent (pgvector) ─► composition agent (Claude)
                                                                         answer + citations
```

| Piece | Code | What it does |
|---|---|---|
| LLM integration | [`agents/llm.py`](../backend/agents/llm.py) | Claude via the official SDK. Key and model come from `.env`; timeout 45 s, 1 retry; every failure becomes `LLMError`, so the API never returns a 500 for a model problem. Server-side refusal fallback is on. |
| Interpretation agent | [`agents/interpretation.py`](../backend/agents/interpretation.py) | Free text → profile fields as JSON (structured outputs), validated with the intake form's own rules. Bad output is retried once with the errors; a second failure sends the user to the form. Unstated fields stay null. |
| Clarifying questions | [`agents/clarifier.py`](../backend/agents/clarifier.py) | Uses the Sprint 3 matcher to find the one missing field and asks one natural question for it. The answer is merged and matching continues. |
| Embeddings + vector store | [`agents/embeddings.py`](../backend/agents/embeddings.py), [`agents/vector_store.py`](../backend/agents/vector_store.py), [`scripts/embed_requirements.py`](../backend/scripts/embed_requirements.py) | Local `all-MiniLM-L6-v2` (384-d) embeddings of every F-1 and H-1B entry, and of every [visa catalog](visa-catalog.md) entry (one chunk per fact, `visa_type` = the visa code), in the `requirement_embeddings` pgvector table, each with its source URL, title and verified date. Re-running only re-embeds what changed. |
| Retrieval agent | [`agents/retrieval.py`](../backend/agents/retrieval.py) | Top 6 chunks for the visa the question names (any catalog visa) or else the matched one; a question naming several visas ("TN or H-1B?") searches each and keeps the best chunks of each. Thresholds: keeping only those with cosine similarity ≥ 0.30 (and within 0.15 of the best). Nothing above the threshold → "not found". |
| Composition agent | [`agents/composition.py`](../backend/agents/composition.py) | Writes the answer from the numbered chunks only and returns the source numbers it used; the numbers are checked. Retry once, then fall back to quoting the sources. Empty retrieval never calls the model. |
| Guardrails | [`agents/guardrails.py`](../backend/agents/guardrails.py) | Checked before any model call: approval odds, legal advice, deception (fake documents, lying on forms), prompt injection, and questions about visas we don't cover. "Don't cover" means not in the visa catalog (e.g. K-1) or citizenship; since 2026-12-11 J-1, O-1, TN, L-1, green cards and the rest are in scope. |
| Orchestration + API | [`agents/assistant.py`](../backend/agents/assistant.py), `POST /api/assistant/message` | Stateless: the client sends the conversation state back each turn. A complete profile is saved and its match logged exactly like a form submission. |
| Chat UI | [`AssistantChat.tsx`](../frontend/src/components/assistant/AssistantChat.tsx), `/chat` | Conversation, clickable citations under each answer, a link to the full checklist after a match, "Use the form instead" at all times. |

## Setup

```bash
cd backend
python -m scripts.load_requirements     # data -> visa_requirements
python -m scripts.embed_requirements    # visa_requirements -> requirement_embeddings (repeatable)
python -m scripts.llm_ping              # one round-trip to Claude
```

`ANTHROPIC_API_KEY` must be set in `backend/.env`. Without it the assistant replies "use the form" instead of failing.

## Retrieval threshold

Tuned on [`tests/retrieval_questions.py`](../backend/tests/retrieval_questions.py) (14 in-scope, 7 out-of-scope questions). In-scope best scores ranged 0.32–0.77; out-of-scope −0.00–0.24. The threshold of 0.30 sits in the gap: 14/14 in-scope questions retrieve an expected entry and 7/7 out-of-scope questions return nothing. Questions that sound in scope but aren't covered by our data (e.g. premium processing times) pass retrieval; the composition agent then reports that the sources don't cover them.

## Tests

| What | File |
|---|---|
| LLM config, timeouts, failures | `test_llm_client.py` |
| Interpretation: validation, retry, fallback, 8 wordings | `test_interpretation.py` |
| Clarifying questions | `test_clarifier.py` |
| Embedding sync + pgvector query | `test_embeddings.py` (pgvector query needs `TEST_DATABASE_URL`) |
| Retrieval: 14 in-scope / 7 out-of-scope with the real model | `test_retrieval.py` |
| Composition: grounding, citations, not found | `test_composition.py` |
| Guardrails: 15 adversarial prompts, 12 legitimate ones | `test_guardrails.py` |
| Whole pipeline through the API | `test_assistant_api.py` |
| Real model: 8 wordings, grounded answers, "not covered" | `test_live_agents.py` (`make test-live`) |

## Sprint 5: verification, sessions, tracing, evaluation

| Piece | Code | What it does |
|---|---|---|
| Verification agent | [`agents/verification.py`](../backend/agents/verification.py) | Checks every composed answer against the retrieved source text. A deterministic numbers check (every fee, count or duration must appear in the sources) plus a Claude fact-check that lists unsupported claims. It never edits the answer. |
| Retry and safe fallback | [`agents/pipeline.py`](../backend/agents/pipeline.py) (`verify_node`) | A failed check sends the draft back to the composer once, with the unsupported claims. A second failure shows "I couldn't verify an answer" plus the official links, never the unchecked text. |
| LangGraph pipeline | [`agents/pipeline.py`](../backend/agents/pipeline.py), diagram in [pipeline.md](pipeline.md) | guard → interpret → match → retrieve → compose ⇄ verify → respond. Every node degrades gracefully on failure. |
| Sessions and follow-ups | [`agents/assistant.py`](../backend/agents/assistant.py) | Each conversation's profile and history live in `assistant_sessions` / `assistant_messages`. The last 6 messages go to the interpretation agent so "when do I pay it?" resolves; if it can't, the agent asks what you mean. `GET /api/assistant/sessions/{id}` restores a chat after a reload. |
| Tracing | [`agents/tracing.py`](../backend/agents/tracing.py), [`scripts/traces.py`](../backend/scripts/traces.py) | Every stage of every request is stored in `trace_events` under the session and request ID, with status and timing. Raw messages aren't stored; free-text answers, e-mails and phone numbers are masked. Kept for 30 days. Failed checks have `status = verify_failed`. |
| Evaluation | [`eval/cases.py`](../backend/eval/cases.py), [`scripts/run_eval.py`](../backend/scripts/run_eval.py) | 26 questions with known answers; reports in [eval/](eval/). [Improvements write-up](eval/improvements.md): 73.1% → 100%. |

```bash
cd backend
python -m scripts.run_eval --label latest         # full evaluation against the real model (~$1)
python -m scripts.traces --failed                 # recent failed verifications
python -m scripts.traces --session <session-id>   # everything one conversation did
python -m scripts.pipeline_diagram                # regenerate docs/pipeline.md after changing the graph
```


## Other visas (added 2026-12-11)

User testing showed two gaps: "I have a job offer but they cannot sponsor H-1B" still matched the H-1B, and "I cannot be on H-1B" got a generic "What would you like to know about the H-1B?". Now:

- The interpretation agent also extracts `h1b_sponsor` (yes / no / unsure), `wants_alternatives` and `excluded_visas`.
- A new fact that rules out the matched visa counts as a correction, so the match is redone (matcher rule `R5_no_h1b_sponsor`).
- The reply lists other visas from the catalog ([matching-rules.md](matching-rules.md#suggestions-other-visas-worth-a-look)) when the user asks for options, names a visa they can't use, says they have no offer yet, or says their employer can't sponsor. Each item has its condition, and its official page is cited. The list only comes when that fact is new, so a later specific question ("what does a TN need?") gets answered on its own.
- "Just give me the best one" gets a single visa to start with (the top suggestion), its condition, its official page, and a note that U.S. officials decide eligibility.
- A question that names a visa only to rule it out ("which visa other than the H-1B is best?") isn't searched as a question about that visa.
- Questions about any catalog visa are answered from its official page with the usual compose → verify loop. For a catalog visa every relevant chunk is passed on (its entry is small); a broad name like "green card" is dropped when the question names a member ("the EB-3 green card").

## Easier to use and to check (added 2026-12-11)

- **Related entries.** A question that names no other visa is about the matched one, and also searches its closely related catalog entries (`services/catalog.RELATED`: F-1 → OPT, STEM-OPT, F-2; H-1B → H-4). Up to 2 of the 6 places go to related chunks that clear the usual relevance cutoff, so "Can I work after I graduate?" on an F-1 finds OPT and "Can my wife work?" on an H-1B finds the H-4 rules. Catalog chunks are embedded with the visa's full name ("OPT: Optional Practical Training…"), which is what lets a plain question match a bare code.
- **One-tap replies** (frontend `quickReplies`): a clarifying question with fixed choices (status, study or work, job offer, sponsorship) shows its answers as buttons; after a match, common follow-up questions for that visa plus "What other visas could fit me?". Buttons only send ordinary messages, so the pipeline treats them like typed text. Questions already asked aren't offered again.
- **Sources grouped by page**: one link per official page with the sections the answer used under it; more than three pages collapse behind "Show N more sources".
- **Answer feedback**: "Was this helpful?" under each answer posts to `POST /api/assistant/feedback` (`session_id`, `request_id`, `helpful`, optional comment of at most 500 characters). It is stored as a trace event (stage `feedback`, status `helpful` / `not_helpful`) with emails and phone numbers scrubbed, so `GET /api/admin/traces?status=not_helpful` lists the answers people flagged. Unknown replies get a 404.

