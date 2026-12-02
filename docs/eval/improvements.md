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
