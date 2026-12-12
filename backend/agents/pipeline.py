"""The assistant pipeline as a LangGraph graph (Sprint 5, story 3).

    guard -> interpret -> match -> retrieve -> compose <-> verify -> respond

Each node is one agent. A node that raises never crashes the request: its error
handler records the failure in the trace and degrades to the most useful honest reply
(use the form / can't search right now / can't verify, here are the sources). Routing
is explicit: every node sets `next`. The diagram in docs/pipeline.md is generated from
this graph (python -m scripts.pipeline_diagram).
"""
import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from agents import guardrails
from agents.clarifier import QUESTIONS, next_question
from agents.composition import Composed, compose
from agents.embeddings import Embedder
from agents.interpretation import PROFILE_FIELDS, InterpretationFailed, InterpretedProfile, interpret
from agents.llm import LLM, LLMError
from agents.retrieval import Retrieval, retrieve
from agents.tracing import Tracer, message_fingerprint, profile_summary
from agents.vector_store import VectorStore
from agents.verification import Verification, verify
from api.routes.match import match_and_log
from config import settings
from database.models import IntakeSubmission
from schemas.assistant import AskedField, AssistantState, CitationOut, MatchOut, ReplyKind, VerificationOut
from schemas.intake import IntakeCreate
from schemas.catalog import Suggestion
from services import catalog
from services.matching import MatchStatus, match_profile

logger = logging.getLogger(__name__)

MAX_COMPOSE_ATTEMPTS = 2  # first draft + one regeneration after a failed verification
VISA_NAMES = {"F-1": "F-1 student visa", "H-1B": "H-1B work visa"}
BRANCH_FIELDS = {"study": ("school", "program"), "work": ("job_title", "offer_status")}
OPTIONAL_BRANCH_FIELDS = {"work": ("h1b_sponsor",)}  # dropped with the branch, never required
DEMO_MARKER = "[demo:bad-answer]"
DEMO_BAD_CLAIM = " The visa application fee is fully refundable, and most applications are approved within 3 days."

GREETING = (
    "Tell me a bit about your situation - for example, \"I'm from India and I've been admitted to a "
    "master's program at Arizona State\" - and I'll find the visa that fits and answer your questions about it."
)
USE_FORM_REPLY = (
    "Sorry, I couldn't quite understand that. You can try saying it another way, or use the "
    "step-by-step form instead."
)
UNVERIFIED_REPLY = (
    "I couldn't verify an answer to that against the official sources, so I'd rather not guess. "
    "These official pages are the most relevant to your question:"
)
SEARCH_DOWN_REPLY = "I can't search the official sources right now. Please try again in a minute, or check uscis.gov and travel.state.gov."


@dataclass
class Deps:
    llm: LLM
    embedder: Embedder
    store: VectorStore
    session: AsyncSession


@dataclass
class Turn:
    """The reply being built up as the message moves through the graph."""

    parts: list[str] = field(default_factory=list)
    kind: Optional[ReplyKind] = None
    citations: list[CitationOut] = field(default_factory=list)
    match: Optional[MatchOut] = None
    asked: Optional[AskedField] = None
    guardrail: Optional[str] = None
    verification: Optional[VerificationOut] = None
    suggestions: list[Suggestion] = field(default_factory=list)


class PipelineState(TypedDict, total=False):
    message: str
    history: list[tuple[str, str]]
    convo: AssistantState
    turn: Turn
    next: str
    demo_fault: bool
    question: Optional[str]
    target_visa: Optional[str]
    retrieval: Optional[Retrieval]
    draft: Optional[Composed]
    attempts: int
    feedback: str
    changed: bool
    conflict: bool
    mentioned: tuple[str, ...]
    alternatives: bool
    best: bool
    related: tuple[str, ...]


# ---------------------------------------------------------------------------
# Node plumbing: tracing + graceful degradation for every stage
# ---------------------------------------------------------------------------

def _ctx(config: RunnableConfig) -> tuple[Deps, Tracer]:
    c = config["configurable"]
    return c["deps"], c["tracer"]


def node(name: str, on_error: Callable[[PipelineState, Exception], dict]):
    """Wrap a stage: time it, trace it, and turn any exception into a degraded reply."""

    def decorate(fn):
        async def run(state: PipelineState, config: RunnableConfig) -> dict:
            deps, tracer = _ctx(config)
            info: dict = {}
            start = time.perf_counter()
            try:
                update = await fn(state, deps, tracer, info)
            except Exception as exc:  # noqa: BLE001 - every failure must degrade, not crash
                logger.exception("stage %s failed", name)
                info.update(status="error", error=f"{type(exc).__name__}: {tracer.scrub(str(exc))[:300]}")
                update = on_error(state, exc)
            after = info.pop("after", [])
            tracer.record(name, info.pop("status", "ok"), int((time.perf_counter() - start) * 1000), **info)
            for stage, status, detail in after:  # follow-up events (retry, fallback) go after this stage
                tracer.record(stage, status, **detail)
            return update

        run.__name__ = fn.__name__
        return run

    return decorate


def _use_form(state: PipelineState, exc: Exception) -> dict:
    turn = state["turn"]
    turn.kind = ReplyKind.use_form
    message = exc.user_message if isinstance(exc, LLMError) else "Something went wrong on our side."
    turn.parts = [f"{message} You can use the step-by-step form instead." if isinstance(exc, LLMError) else USE_FORM_REPLY]
    return {"turn": turn, "next": "respond"}


def _sources_only(state: PipelineState, reason: str) -> dict:
    """Safe fallback: no generated text, just the official pages we found."""
    turn = state["turn"]
    retrieval = state.get("retrieval")
    chunks = retrieval.chunks if retrieval else []
    turn.kind = ReplyKind.unverified if chunks else ReplyKind.not_found
    turn.parts.append(UNVERIFIED_REPLY if chunks else SEARCH_DOWN_REPLY)
    turn.citations = [_citation(c) for c in chunks]
    turn.verification = VerificationOut(status="unverified", detail=reason)
    return {"turn": turn, "next": "respond"}


def _citation(c) -> CitationOut:
    return CitationOut(title=c.title, source_title=c.source_title, source_url=c.source_url, verified_date=c.verified_date.isoformat())


# ---------------------------------------------------------------------------
# Helpers carried over from Sprint 4 (profile merging, saving, matching)
# ---------------------------------------------------------------------------

def _merge(profile: dict[str, str], updates: dict) -> dict[str, str]:
    merged = dict(profile)
    for k, v in updates.items():
        merged[k] = v.value if isinstance(v, Enum) else str(v)
    intent = merged.get("intent")
    if intent in BRANCH_FIELDS:
        other = "work" if intent == "study" else "study"
        for f in (*BRANCH_FIELDS[other], *OPTIONAL_BRANCH_FIELDS.get(other, ())):
            merged.pop(f, None)
    return {k: v for k, v in merged.items() if k in PROFILE_FIELDS}


def _complete(profile: dict[str, str]) -> bool:
    intent = profile.get("intent")
    needed = ("nationality", "current_status", "intent", *BRANCH_FIELDS.get(intent, ()))
    return intent in BRANCH_FIELDS and all(profile.get(f) for f in needed)


MAX_COMPARED_VISAS = 8


def _question_visa(question: str, convo: AssistantState, mentioned: tuple[str, ...] = ()):
    """The visa(s) a question is about: the ones it names (any catalog visa), else the matched visa.

    Returns one code, a list of codes when it names several ("TN or H-1B?", "green card"),
    or None when it names none and nothing is matched yet.
    """
    codes = catalog.resolve_question([*guardrails.visa_mentions(question), *mentioned])
    if len(codes) == 1:
        return codes[0]
    if codes:
        return codes[:MAX_COMPARED_VISAS]
    return convo.visa_type


SUGGESTIONS_INTRO = "Here are other visas you could look into:"
SUGGESTIONS_OUTRO = (
    "These aren't matches: each one depends on the condition shown, and the official page has the details. "
    "Ask me about any of them, or see every visa on the All Visas page."
)


def _suggestions(profile: dict[str, str], convo: AssistantState) -> list[Suggestion]:
    excluded = list(convo.excluded_visas)
    if convo.visa_type:
        excluded.append(convo.visa_type)
    return catalog.suggest(profile, exclude=excluded, no_h1b_sponsor=profile.get("h1b_sponsor") == "no"
                           or "H-1B" in convo.excluded_visas)


def _suggestions_text(suggestions: list[Suggestion]) -> str:
    lines = [SUGGESTIONS_INTRO]
    for sug in suggestions:
        name = sug.name if sug.name.startswith(sug.code) else f"{sug.code} ({sug.name})"
        condition = f" Only {sug.condition}." if sug.condition else ""
        lines.append(f"- {name}. {sug.why}{condition}")
    lines.append(SUGGESTIONS_OUTRO)
    return "\n".join(lines)


BEST_DISCLAIMER = (
    "I can't tell whether you qualify or which visa is right for your case: U.S. officials decide that, "
    "and an immigration attorney can advise on your situation."
)


def _add_best(turn: Turn, profile: dict[str, str], convo: AssistantState) -> None:
    """One visa to start with, for "just give me the best one". Same rules as the list."""
    suggestions = _suggestions(profile, convo)
    if not suggestions:
        turn.parts.append("I don't have another visa to point you to from what you've told me. "
                          "You can browse every visa on the All Visas page.")
        return
    top = suggestions[0]
    condition = f" It only works {top.condition}." if top.condition else ""
    text = (f"If you want just one to start with, look at the {top.name}. {top.why}{condition} "
            f"{BEST_DISCLAIMER} Ask me what the {top.code} requires, or see the other options on the All Visas page.")
    if turn.asked and turn.parts:
        turn.parts.insert(len(turn.parts) - 1, text)
    else:
        turn.parts.append(text)
    turn.suggestions = [top]
    _cite_suggestions(turn, [top])


def _cite_suggestions(turn: Turn, suggestions: list[Suggestion]) -> None:
    entries = catalog.by_code()
    seen = {c.source_url for c in turn.citations}
    for sug in suggestions:
        e = entries[sug.code]
        if e.source_url not in seen:
            seen.add(e.source_url)
            turn.citations.append(CitationOut(title=e.name, source_title=e.source_title, source_url=e.source_url,
                                              verified_date=e.verified_date.isoformat()))


def _add_suggestions(turn: Turn, profile: dict[str, str], convo: AssistantState) -> None:
    """Add the suggestion list, before the clarifying question if one was asked."""
    suggestions = _suggestions(profile, convo)
    if not suggestions:
        return
    turn.suggestions = suggestions
    text = _suggestions_text(suggestions)
    if turn.asked and turn.parts:
        turn.parts.insert(len(turn.parts) - 1, text)
    else:
        turn.parts.append(text)
    _cite_suggestions(turn, suggestions)


async def _save_and_match(session: AsyncSession, profile: dict[str, str]):
    try:
        payload = IntakeCreate(**profile)
    except ValidationError as exc:
        logger.warning("assistant profile failed intake validation: %s", exc)
        return None
    submission = IntakeSubmission(id=uuid.uuid4(), session_id=uuid.uuid4(), **payload.to_record())
    session.add(submission)
    await session.flush()
    outcome, _ = await match_and_log(session, submission)
    return submission, outcome


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

@node("guard", on_error=lambda s, e: {"next": "interpret"})  # a broken guard must not block the user
async def guard(state: PipelineState, deps: Deps, tracer: Tracer, info: dict) -> dict:
    message = state["message"]
    demo = settings.demo_fault_injection and DEMO_MARKER in message
    if demo:
        message = " ".join(message.replace(DEMO_MARKER, " ").split()) or "hello"
    info.update(message=message_fingerprint(message), demo_fault=demo)
    decline = guardrails.check_message(message)
    if decline:
        turn = state["turn"]
        turn.kind, turn.guardrail, turn.parts = ReplyKind.declined, decline.kind.value, [decline.reply]
        info.update(status="declined", guardrail=decline.kind.value)
        return {"turn": turn, "next": "respond"}
    return {"message": message, "demo_fault": demo, "next": "interpret"}


@node("interpret", on_error=_use_form)
async def interpret_node(state: PipelineState, deps: Deps, tracer: Tracer, info: dict) -> dict:
    convo, turn = state["convo"], state["turn"]
    try:
        out: InterpretedProfile = await interpret(
            deps.llm, state["message"], asking_for=convo.asking_for, known=convo.profile, history=state.get("history"),
            matched_visa=convo.visa_type,
        )
    except InterpretationFailed as exc:
        info.update(status="fallback", reason=str(exc)[:200])
        turn.kind, turn.parts = ReplyKind.use_form, [USE_FORM_REPLY]
        return {"turn": turn, "next": "respond"}

    tracer.remember_profile({**convo.profile, **{k: str(v) for k, v in out.profile_updates().items()}})
    info.update(
        updates=profile_summary({k: getattr(v, "value", v) for k, v in out.profile_updates().items()}),
        question=tracer.scrub(out.question), needs_clarification=out.needs_clarification,
        visa_mentions=out.visa_types_mentioned,
    )

    if out.question:
        decline = guardrails.check_question_scope(out.question)
        if decline:
            turn.kind, turn.guardrail, turn.parts = ReplyKind.declined, decline.kind.value, [decline.reply]
            info.update(status="declined", guardrail=decline.kind.value)
            return {"turn": turn, "next": "respond"}

    convo = convo.model_copy(deep=True)
    updates = out.profile_updates()
    previous = dict(convo.profile)
    merged = _merge(convo.profile, updates)
    # A correction (an answer changed or dropped) invalidates the current match; new details
    # that agree with it don't (eval fix: a follow-up implying "study" used to discard F-1).
    conflict = any(convo.profile.get(k) != merged.get(k) for k in convo.profile)
    changed = merged != convo.profile
    if changed and convo.visa_type and not conflict:
        # A new detail that rules out the matched visa (e.g. "they can't sponsor an H-1B") is
        # a correction too: found in user testing, where the H-1B match survived it.
        # Only when the facts rule it out; a profile that's merely incomplete isn't a correction.
        rematch = match_profile(merged)
        differs = rematch.visa_type is None or rematch.visa_type.value != convo.visa_type
        conflict = differs and not rematch.missing_fields
    convo.profile = merged
    newly_excluded = [c for c in catalog.resolve_all(out.excluded_visas)[0] if c not in convo.excluded_visas]
    convo.excluded_visas += newly_excluded
    # Also offer other visas the moment we learn the H-1B can't work yet: no offer, or an
    # employer that won't sponsor (user testing: these turns used to just repeat the question).
    # Only when that fact is new: the model often restates the profile on later turns.
    before = previous
    no_h1b_yet = merged.get("intent") == "work" and (
        (before.get("offer_status") != merged.get("offer_status") and merged.get("offer_status") not in (None, "have_offer"))
        or (before.get("h1b_sponsor") != "no" and merged.get("h1b_sponsor") == "no")
    )
    # A specific question ("what does a TN need?") gets answered, not a generic list; the model
    # sometimes flags it as wanting alternatives and restates old exclusions (live testing).
    question = out.question
    if question and (out.wants_alternatives or out.wants_best_option):
        # "Which visa other than the H-1B is best for me?" names a visa only to rule it out.
        # Live testing: that got searched as an H-1B question and came back "can't find".
        ruled_out = set(convo.excluded_visas) | ({"H-1B"} if merged.get("h1b_sponsor") == "no" else set())
        named, _ = catalog.resolve_all([*guardrails.visa_mentions(question), *out.visa_types_mentioned])
        if not set(named) - ruled_out:
            question = None
    best = out.wants_best_option and not question
    alternatives = (out.wants_alternatives and not question) or bool(newly_excluded) or no_h1b_yet
    info.update(changed=changed, conflict=conflict, alternatives=alternatives, best=best)

    # A follow-up we can't resolve: ask what they mean. Checked after merging, because the
    # model often restates the (unchanged) profile alongside it - found in the demo rehearsal,
    # where "when do I pay it?" after an answer about two fees lost its clarifying question.
    if out.needs_clarification and not question and not conflict and not alternatives and not best:
        turn.kind, turn.parts = ReplyKind.clarify, [out.needs_clarification]
        info["status"] = "clarify"
        return {"convo": convo, "turn": turn, "next": "respond"}

    return {"convo": convo, "question": question, "mentioned": tuple(out.visa_types_mentioned), "next": "match",
            "changed": changed, "conflict": conflict, "alternatives": alternatives, "best": best}


@node("match", on_error=_use_form)
async def match_node(state: PipelineState, deps: Deps, tracer: Tracer, info: dict) -> dict:
    convo, turn, question = state["convo"].model_copy(deep=True), state["turn"], state.get("question")
    profile = convo.profile
    changed = state.get("changed", False)
    mentioned = state.get("mentioned", ())
    target = _question_visa(question, convo, mentioned) if question else None
    info.update(profile=profile_summary(profile), changed=changed)

    conflict = state.get("conflict", False)
    alternatives = state.get("alternatives", False)
    # Asking for alternatives with nothing new to match: just list them (no re-save, no repeat).
    rematch_needed = changed or (not target and not ((alternatives or state.get("best")) and convo.profile_id))
    if conflict or (convo.visa_type is None and rematch_needed):
        result = match_profile(profile)
        clarification = next_question(profile, result)
        if conflict:
            convo.visa_type, convo.profile_id = None, None
        info.update(rule=result.rule_id, match_status=result.status.value)

        if _complete(profile):
            saved = await _save_and_match(deps.session, profile)
            if saved is None:
                turn.kind, turn.parts = ReplyKind.use_form, [USE_FORM_REPLY]
                info["status"] = "fallback"
                return {"convo": convo, "turn": turn, "next": "respond"}
            submission, outcome = saved
            convo.profile_id = submission.id
            turn.match = MatchOut(
                status=outcome.status.value,
                visa_type=outcome.visa_type.value if outcome.visa_type else None,
                profile_id=submission.id,
                reason=outcome.reason,
            )
            info.update(saved_profile=str(submission.id), visa=turn.match.visa_type)
            if outcome.status == MatchStatus.matched:
                convo.visa_type, convo.asking_for = outcome.visa_type.value, None
                turn.kind = ReplyKind.matched
                turn.parts.append(
                    f"Based on what you've told me, the {VISA_NAMES[convo.visa_type]} fits your plans. "
                    "Your full checklist of requirements, documents and steps is ready, with every item "
                    "linked to its official source. Ask me anything about it."
                )
                if convo.visa_type == "H-1B" and profile.get("h1b_sponsor") != "yes":
                    turn.parts.append(
                        "This assumes your employer will file the H-1B petition for you. If they can't, "
                        "tell me and I'll suggest other visas."
                    )
            else:
                turn.kind = ReplyKind.no_match
                turn.parts.append(f"I can't match you to a visa yet. {outcome.reason}")
                alternatives = alternatives or profile.get("intent") == "work"

        if clarification and convo.visa_type is None:
            convo.asking_for = clarification.field
            turn.asked = AskedField(field=clarification.field, label=clarification.label)
            turn.kind = turn.kind or ReplyKind.clarify
            if clarification.context and turn.kind != ReplyKind.no_match:
                turn.parts.append(clarification.context)
            if question and not target:
                convo.pending_question = question
                turn.parts.append("I'll answer your question once I know which visa fits you.")
            turn.parts.append(clarification.question)
            info["asked"] = clarification.field

    if state.get("best"):
        _add_best(turn, profile, convo)
        turn.kind = turn.kind or ReplyKind.suggestions
        info["suggested"] = [sug.code for sug in turn.suggestions]
    elif alternatives:
        _add_suggestions(turn, profile, convo)
        turn.kind = turn.kind or ReplyKind.suggestions
        info["suggested"] = [sug.code for sug in turn.suggestions]

    if not question and convo.visa_type and convo.pending_question:
        question, mentioned = convo.pending_question, ()
    target = _question_visa(question, convo, mentioned) if question else None
    if question and target:
        convo.pending_question = None
        info["answering_for"] = target if isinstance(target, str) else ", ".join(target)
        # A question that names no visa is about the matched one: also search its related entries.
        named = catalog.resolve_question([*guardrails.visa_mentions(question), *mentioned])
        related = catalog.RELATED.get(target, ()) if isinstance(target, str) and set(named) <= {target} else ()
        return {"convo": convo, "turn": turn, "question": question, "target_visa": target, "related": related,
                "attempts": 0, "feedback": "", "next": "retrieve"}

    if not turn.parts:
        turn.kind = ReplyKind.clarify
        if convo.asking_for:
            turn.parts.append(QUESTIONS[convo.asking_for])
        else:
            turn.parts.append(
                f"What would you like to know about the {VISA_NAMES[convo.visa_type]}?" if convo.visa_type else GREETING
            )
    return {"convo": convo, "turn": turn, "next": "respond"}


@node("retrieve", on_error=lambda s, e: _sources_only(s, "search unavailable"))
async def retrieve_node(state: PipelineState, deps: Deps, tracer: Tracer, info: dict) -> dict:
    retrieval = await retrieve(state["question"], state["target_visa"], embedder=deps.embedder, store=deps.store,
                               related=state.get("related", ()))
    info.update(
        visa=retrieval.visa_type, question=tracer.scrub(retrieval.question), best_score=round(retrieval.best_score, 3),
        chunks=[{"slug": c.slug, "score": round(c.score, 3)} for c in retrieval.chunks],
    )
    if not retrieval.found:
        info["status"] = "not_found"
    return {"retrieval": retrieval, "next": "compose"}


@node("compose", on_error=lambda s, e: _sources_only(s, "composition failed"))
async def compose_node(state: PipelineState, deps: Deps, tracer: Tracer, info: dict) -> dict:
    turn, retrieval = state["turn"], state["retrieval"]
    attempt = state.get("attempts", 0) + 1
    draft = await compose(deps.llm, retrieval, feedback=state.get("feedback", ""))
    if state.get("demo_fault") and attempt == 1 and draft.found and not draft.fallback:
        draft = Composed(answer=draft.answer + DEMO_BAD_CLAIM, found=True, citations=draft.citations)
        info["demo_fault_injected"] = True
    info.update(attempt=attempt, found=draft.found, extractive=draft.fallback, answer=tracer.scrub(draft.answer),
                cited=[c.title for c in draft.citations])

    if not draft.found:
        turn.kind, turn.citations = ReplyKind.not_found, []
        turn.parts.append(draft.answer)
        info["status"] = "not_found"
        return {"turn": turn, "draft": draft, "attempts": attempt, "next": "respond"}
    if draft.fallback:
        # Quoted straight from the sources: nothing generated, so nothing to verify.
        turn.kind, turn.citations = ReplyKind.answer, [CitationOut(**c.__dict__) for c in draft.citations]
        turn.parts.append(draft.answer)
        turn.verification = VerificationOut(status="quoted")
        info["status"] = "fallback"
        return {"turn": turn, "draft": draft, "attempts": attempt, "next": "respond"}
    return {"draft": draft, "attempts": attempt, "next": "verify"}


@node("verify", on_error=lambda s, e: _sources_only(s, "verification unavailable"))
async def verify_node(state: PipelineState, deps: Deps, tracer: Tracer, info: dict) -> dict:
    turn, draft, attempt = state["turn"], state["draft"], state["attempts"]
    result: Verification = await verify(deps.llm, draft.answer, state["retrieval"].chunks, state["question"])
    info.update(attempt=attempt, passed=result.passed,
                unsupported=[{"claim": tracer.scrub(u.claim), "reason": u.reason, "check": u.check} for u in result.unsupported])

    if result.passed:
        turn.kind = ReplyKind.answer
        turn.parts.append(draft.answer)
        turn.citations = [CitationOut(**c.__dict__) for c in draft.citations]
        turn.verification = VerificationOut(status="verified" if attempt == 1 else "regenerated")
        return {"turn": turn, "next": "respond"}

    info["status"] = "verify_failed"
    if attempt < MAX_COMPOSE_ATTEMPTS:
        info["after"] = [("retry", "retry", {"attempt": attempt, "reason": "verification failed",
                                             "feedback": tracer.scrub(result.feedback())})]
        return {"feedback": result.feedback(), "next": "compose"}
    info["after"] = [("fallback", "fallback", {"attempt": attempt, "reason": "verification failed twice"})]
    return _sources_only(state, "verification failed twice")


@node("respond", on_error=lambda s, e: {"next": END})
async def respond(state: PipelineState, deps: Deps, tracer: Tracer, info: dict) -> dict:
    turn = state["turn"]
    turn.kind = turn.kind or ReplyKind.clarify
    if not turn.parts:
        turn.parts.append(GREETING)
    info.update(kind=turn.kind.value, verification=turn.verification.status if turn.verification else None,
                citations=len(turn.citations))
    return {"turn": turn, "next": END}


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

STAGES: dict[str, Any] = {
    "guard": (guard, ["interpret", "respond"]),
    "interpret": (interpret_node, ["match", "respond"]),
    "match": (match_node, ["retrieve", "respond"]),
    "retrieve": (retrieve_node, ["compose", "respond"]),
    "compose": (compose_node, ["verify", "respond"]),
    "verify": (verify_node, ["compose", "respond"]),
    "respond": (respond, [END]),
}


def build_graph():
    graph = StateGraph(PipelineState)
    for name, (fn, _) in STAGES.items():
        graph.add_node(name, fn)
    graph.add_edge(START, "guard")
    for name, (_, targets) in STAGES.items():
        if targets == [END]:
            graph.add_edge(name, END)
        else:
            graph.add_conditional_edges(name, lambda s: s["next"], {t: t for t in targets})
    return graph.compile()


GRAPH = build_graph()


async def run_pipeline(message: str, convo: AssistantState, history: list[tuple[str, str]], deps: Deps, tracer: Tracer) -> PipelineState:
    return await GRAPH.ainvoke(
        {"message": message, "convo": convo, "history": history, "turn": Turn(), "attempts": 0, "feedback": ""},
        config={"configurable": {"deps": deps, "tracer": tracer}},
    )
