"""Score the assistant pipeline on the evaluation set (Sprint 5, story 6).

Usage (from backend/; calls the real model, roughly $1 per full run):
    python -m scripts.run_eval --label baseline
    python -m scripts.run_eval --only h1b-cap,f1-depart --label check

Each question runs through the real LangGraph pipeline (Claude + fastembed + the real
dataset, in an in-memory vector store) in a conversation already matched to the case's
visa. Writes docs/eval/<label>.md and .json with a score per question and a summary.

Per question:
- correct: the reply kind is right, and for answers every expected fact is present
  and an expected source is cited.
- grounded (answers only): the verification agent passed it (first time or after
  one retry), every figure in it appears in the cited sources, and every citation is
  one of the retrieved chunks.
"""
import argparse
import asyncio
import json
import re
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from agents.embeddings import FastEmbedEmbedder, chunk_text
from agents.llm import AnthropicLLM
from agents.pipeline import Deps, run_pipeline
from agents.tracing import Tracer
from agents.vector_store import InMemoryVectorStore
from agents.verification import figures
from eval.cases import CASES, Case
from schemas.assistant import AssistantState
from tests.fakes import knowledge_chunks

REPORT_DIR = Path(__file__).resolve().parents[2] / "docs" / "eval"
ANSWERED = {"verified", "regenerated", "quoted"}


@dataclass
class Score:
    id: str
    category: str
    question: str
    expected: str
    got: str
    correct: bool
    grounded: bool | None
    facts_found: str
    cited_expected: bool | None
    verification: str | None
    retries: int
    seconds: float
    answer: str
    citations: list[str]
    problems: list[str]


def _has(text: str, phrase: str) -> bool:
    pattern = re.escape(phrase.lower())
    if phrase[:1].isalnum():
        pattern = r"\b" + pattern
    return re.search(pattern, text.lower()) is not None


def score_case(case: Case, out: dict, titles_by_slug: dict, tracer: Tracer, seconds: float) -> Score:
    turn = out["turn"]
    kind = turn.kind.value
    answer = "\n\n".join(turn.parts)
    cited_titles = [c.title for c in turn.citations]
    problems: list[str] = []

    if case.expect == "suggestions":
        # Listing other visas can come with a clarifying question, so check the list itself.
        kind_ok = bool(turn.suggestions) and all(any(_has(answer, p) for p in g) for g in case.facts)
        if not kind_ok:
            problems.append(f"expected suggestions incl. {case.facts}, got {kind}: {[x.code for x in turn.suggestions]}")
    else:
        kind_ok = kind == case.expect
    if not kind_ok and case.expect != "suggestions":
        problems.append(f"expected {case.expect}, got {kind}")

    facts_found, cited_ok, grounded = "-", None, None
    if case.expect == "answer":
        hits = [any(_has(answer, p) for p in group) for group in case.facts]
        facts_found = f"{sum(hits)}/{len(hits)}"
        problems += [f"missing fact: {' / '.join(g)}" for g, ok in zip(case.facts, hits) if not ok]
        expected_titles = {titles_by_slug[s] for s in case.cite if s in titles_by_slug}
        cited_ok = bool(expected_titles & set(cited_titles))
        if not cited_ok:
            problems.append(f"expected a citation from {sorted(case.cite)}")

        if kind == "answer":
            retrieval = out.get("retrieval")
            retrieved = {c.title: c for c in (retrieval.chunks if retrieval else [])}
            cited_chunks = [retrieved[t] for t in cited_titles if t in retrieved]
            source_figures = figures(" ".join(f"{c.title} {c.text} {c.purpose or ''}" for c in cited_chunks))
            stray = sorted(figures(answer) - source_figures)
            verified = turn.verification is not None and turn.verification.status in ANSWERED
            grounded = verified and not stray and len(cited_chunks) == len(cited_titles)
            if stray:
                problems.append(f"figures not in cited sources: {stray}")
            if not verified:
                problems.append("did not pass verification")
        else:
            grounded = False

    correct = kind_ok and (case.expect != "answer" or (facts_found.split("/")[0] == facts_found.split("/")[1] and cited_ok))
    retries = sum(1 for e in tracer.events if e.stage == "retry")
    return Score(
        id=case.id, category=case.category, question=case.question, expected=case.expect, got=kind,
        correct=bool(correct), grounded=grounded, facts_found=facts_found, cited_expected=cited_ok,
        verification=turn.verification.status if turn.verification else None, retries=retries,
        seconds=round(seconds, 1), answer=answer, citations=cited_titles, problems=problems,
    )


def summarize(scores: list[Score]) -> dict:
    def rate(items, key):
        vals = [getattr(s, key) for s in items if getattr(s, key) is not None]
        return round(100 * sum(vals) / len(vals), 1) if vals else None

    answers = [s for s in scores if s.expected == "answer"]
    by_cat = {}
    for s in scores:
        by_cat.setdefault(s.category, []).append(s)
    return {
        "questions": len(scores),
        "accuracy_pct": rate(scores, "correct"),
        "answer_accuracy_pct": rate(answers, "correct"),
        "groundedness_pct": rate(answers, "grounded"),
        "citation_accuracy_pct": rate(answers, "cited_expected"),
        "by_category_pct": {c: rate(items, "correct") for c, items in sorted(by_cat.items())},
        "verification_retries": sum(s.retries for s in scores),
        "unverified_fallbacks": sum(1 for s in scores if s.verification == "unverified"),
        "avg_seconds": round(sum(s.seconds for s in scores) / len(scores), 1),
    }


def write_report(label: str, scores: list[Score], summary: dict) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    (REPORT_DIR / f"{label}.json").write_text(
        json.dumps({"label": label, "run_at": stamp, "summary": summary, "scores": [asdict(s) for s in scores]}, indent=2),
        encoding="utf-8",
    )
    yes = lambda v: "-" if v is None else ("yes" if v else "**no**")  # noqa: E731
    lines = [
        f"# Evaluation report: {label}",
        "",
        f"Run {stamp} with `python -m scripts.run_eval --label {label}` on {summary['questions']} questions "
        "([backend/eval/cases.py](../../backend/eval/cases.py)).",
        "",
        "| Metric | Score |",
        "|---|---|",
        f"| Overall accuracy | {summary['accuracy_pct']}% |",
        f"| Answer accuracy (answerable questions) | {summary['answer_accuracy_pct']}% |",
        f"| Groundedness (answerable questions) | {summary['groundedness_pct']}% |",
        f"| Citation accuracy | {summary['citation_accuracy_pct']}% |",
        *[f"| Category `{c}` | {v}% |" for c, v in summary["by_category_pct"].items()],
        f"| Verification retries | {summary['verification_retries']} |",
        f"| Unverified fallbacks | {summary['unverified_fallbacks']} |",
        f"| Average time per question | {summary['avg_seconds']} s |",
        "",
        "## Per question",
        "",
        "| # | Question | Expected | Got | Correct | Grounded | Facts | Verification | Problems |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, s in enumerate(scores, 1):
        lines.append(
            f"| {i} | `{s.id}` {s.question} | {s.expected} | {s.got} | {yes(s.correct)} | {yes(s.grounded)} | "
            f"{s.facts_found} | {s.verification or '-'} | {'; '.join(s.problems) or '-'} |"
        )
    lines += ["", "## Answers", ""]
    for s in scores:
        cites = "; ".join(s.citations) or "none"
        lines += [f"**{s.id}** ({s.got}) - {s.answer.strip()}", "", f"_Cited: {cites}_", ""]
    path = REPORT_DIR / f"{label}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


async def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="latest")
    parser.add_argument("--only", default="", help="comma-separated case ids")
    args = parser.parse_args(argv)

    cases = [c for c in CASES if not args.only or c.id in args.only.split(",")]
    chunks = knowledge_chunks()
    titles_by_slug = {c.slug: c.title for c in chunks if c.category != "catalog"}
    titles_by_slug.update({f"{c.visa_type}:{c.slug}": c.title for c in chunks if c.category == "catalog"})
    embedder = FastEmbedEmbedder()
    vectors = embedder.embed([chunk_text(c.visa_type, c.category, c.title, c.text, c.purpose) for c in chunks])
    deps = Deps(llm=AnthropicLLM(), embedder=embedder, store=InMemoryVectorStore(list(zip(chunks, vectors))), session=None)

    scores = []
    for case in cases:
        convo = AssistantState(visa_type=case.visa, profile=dict(case.profile))
        tracer = Tracer(session_id=uuid.uuid4())
        start = time.perf_counter()
        out = await run_pipeline(case.question, convo, [], deps, tracer)
        score = score_case(case, out, titles_by_slug, tracer, time.perf_counter() - start)
        scores.append(score)
        print(f"{'PASS' if score.correct else 'FAIL'} {case.id:24} {score.got:10} grounded={score.grounded} {'; '.join(score.problems)}")

    summary = summarize(scores)
    path = write_report(args.label, scores, summary)
    print(json.dumps(summary, indent=2))
    print(f"Report: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
