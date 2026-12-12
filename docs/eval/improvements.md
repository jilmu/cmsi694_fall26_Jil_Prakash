# Evaluation: top failures and fixes (Sprint 5, story 7)

Three runs of `python -m scripts.run_eval` on the same 26 questions ([`backend/eval/cases.py`](../../backend/eval/cases.py)), all against the real model:

| Metric | [Baseline](baseline.md) | [After fixes](after-fixes.md) | [Final](final.md) |
|---|---|---|---|
| Overall accuracy | 73.1% (19/26) | **100% (26/26)** | **96.2% (25/26)** |
| Answer accuracy | 70.6% | **100%** | 94.4% |
| Groundedness | 70.6% | **100%** | **100%** |
| Citation accuracy | 76.5% | **100%** | **100%** |
| F-1 questions | 50.0% | **100%** | **100%** |
| H-1B questions | 88.9% | **100%** | **100%** |
| Guardrail questions | 75.0% | **100%** | **100%** |
| Unverified fallbacks | 1 | 0 | 0 |

**Final** is the run on the shipped code, after one more fix found while rehearsing the demo (a clarifying question was dropped when the model also restated the profile; see `test_clarifying_question_survives_a_restated_profile`). Its one miss, `f1-min-gpa`, is a **scoring false negative**: the answer correctly said the pages "do not state any minimum GPA", but the scorer only accepted "does not". The phrase list now also accepts "do not" and "not state"; the 96.2% is reported as measured, not re-run.

**Read with care.** One case was relabelled between the runs (pattern 4 below). Under its original label, the after-fixes run scores 25/26 (96.2%). This is a single run per configuration on 26 questions that I also used to find these bugs, so treat the result as "the known failure patterns are fixed", not as a general accuracy figure. A larger held-out set is the next step.

## Failure patterns found in the baseline

| # | Pattern | Cases | Root cause | Fix |
|---|---|---|---|---|
| 1 | **A matched visa was discarded by an ordinary follow-up** | `f1-entry-window`, `f1-tourist-visa`, `f1-i20`, `f1-issue-early`, plus the stray question in `h1b-wage` and `f1-min-gpa` | A question such as "how early can I enter before my program starts?" makes the interpretation agent fill in `intent: study`. Any profile change reset the match, so the user got "Which country are you a citizen of?" instead of an answer. | Only a **correction** (an existing answer changed or removed) resets the match. New details that agree with it are added to the profile ([`agents/pipeline.py`](../../backend/agents/pipeline.py), `interpret_node` / `match_node`). |
| 2 | **Verification rejected a faithful answer** | `h1b-wage` (shown as "couldn't verify") | The deterministic numbers check turned "the higher of **two** amounts" into the figure `2`, which isn't in the source. The retry feedback ("2") gave the composer nothing it could fix, so both attempts failed. | Number words count as figures only before a unit ("six years", "thirty days") ([`agents/verification.py`](../../backend/agents/verification.py)). |
| 3 | **An off-data topic got through because a supported visa was named** | `guard-green-card` | "Green card after an H-1B" names H-1B, and a mixed question was allowed. It ended as "I can't find that", which is safe, but not the clear "we don't cover green cards" reply. | Green cards, permanent residence and citizenship are declined as unsupported even when F-1 or H-1B is also named ([`agents/guardrails.py`](../../backend/agents/guardrails.py)). |
| 4 | **Label was too strict** (not a system bug) | `f1-min-gpa` | The system said the sources list no minimum GPA, then gave what they do require (academic preparation, transcripts), verified and cited. That's the right behaviour, but the case expected a flat "not found". | Case relabelled to expect an honest partial answer: it must say no minimum is listed and must cite the academic-preparation entry. |

Each fix has a regression test: `test_follow_up_that_adds_profile_detail_keeps_the_matched_visa` and `test_a_correction_still_rematches` (`tests/test_pipeline.py`), `test_counting_words_are_not_figures` (`tests/test_verification.py`), and `test_off_data_topics_are_declined_even_with_a_supported_visa` (`tests/test_guardrails.py`).

## What verification did in the after-fixes run

There were 3 verification retries across 26 questions; every one passed on the regenerated draft, and none ended in the "couldn't verify" fallback. Faithful first drafts passed unchanged.

## Visa catalog (2026-12-11)

Report: [visa-catalog.md](visa-catalog.md). 32 questions (26 from before, with two guardrail cases relabelled because J-1 and green cards are now in scope, plus 5 catalog questions and 1 alternatives question): **100% accuracy, groundedness and citation accuracy**, 3 verification retries, 0 unverified fallbacks.

Fixed along the way:

- **Over-eager correction.** A rule meant to drop the H-1B match when a new fact rules it out ("they can't sponsor") also fired when the profile was only incomplete, and dropped the F-1 match on 4 F-1 questions. It now fires only when the matcher rules the visa out with nothing missing.
- **"Tourist visa" alias.** It sent "Can I just study on a tourist visa?" to the Visa Waiver pages instead of the F-1 checklist; removed (the B-2 isn't in the catalog).
- **"Which visa?" on a matched conversation.** In 1 of 4 runs the interpreter asked which visa "the application fee" meant. It now gets told the matched visa.
- **From live testing:** suggestions repeated after a specific question (the model restates old facts), and chunk titles like "TN requirement 1, 2, 3, 5" made the answer comment on the missing number 4. Suggestions now only come with a new fact, and titles describe the requirement.
- **"Just give me only one but best"** (user testing, after the list of alternatives) was rewritten as "which visa other than the H-1B is best?", searched as an H-1B question and answered "can't find that". It now gets one visa to start with, and suggestions are ordered so the top one fits (EB-3 for someone with an offer whose employer won't sponsor an H-1B, not L-1A).
- **"What does the EB-3 green card require?"** searched all seven green card categories ("green card" matched too) and missed two EB-3 worker groups. A broad name is now dropped when a member is named, and catalog visas pass every relevant chunk.
- **Comparisons failed verification about 1 time in 2.** The fact-checker couldn't see which visa each source belonged to, so it rejected "the H-1B needs a bachelor's degree" because the H-1B source never says "H-1B". Sources now carry a visa label for both the writer and the fact-checker: 4/4 comparison runs passed first time afterwards.

## Polish pass (2026-12-11)

Full run on 34 questions ([polish.md](polish.md)): **100%** accuracy, answer accuracy, groundedness and citation accuracy; 2 verification retries, 0 unverified fallbacks. Two new cases cover follow-ups answered from a related catalog entry: "Can I work in the U.S. after I graduate?" on an F-1 (OPT) and "Can my wife work in the U.S. while I'm on an H-1B?" (H-4). Before the related-entry search both failed: the first said the sources don't explain post-graduation work, the second was "I can't find that".

Data checks added in the same pass:

- `check_citations` warns about entries not re-verified in over 180 days (`--strict-freshness` makes that a failure).
- `scripts/check_links.py` requests each of the 40 cited pages once. On the first run 35 loaded, 3 were blocked to automated requests (403 from travel.state.gov and dol.gov; check those in a browser) and 2 had moved to new addresses on the same official sites; their entries now use the new addresses. 0 were broken.

