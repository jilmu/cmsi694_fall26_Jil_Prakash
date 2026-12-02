# Visa matching rules (Sprint 3)

The matcher maps a stored intake profile (`intake_submissions`, see [intake.md](schema/intake.md)) to one visa type or to `undetermined`. It is plain, rule-based code with no AI in it.

- Code: [`backend/services/matching.py`](../backend/services/matching.py) (`match_profile`)
- API: `GET /api/match/{profile_id}` in [`backend/api/routes/match.py`](../backend/api/routes/match.py)
- Tests: [`backend/tests/test_matching.py`](../backend/tests/test_matching.py)
- Rules version: `RULES_VERSION` in the code. Bump it whenever a rule below changes; every logged decision records it.

## Principles

1. **Never guess.** If a rule needs a fact the profile doesn't have, the result is `undetermined` and lists each missing field with a message the user can act on.
2. **First match wins.** Rules are checked top to bottom.
3. **Every decision is logged** to the `match_decisions` table, with the rule ID and rules version, so decisions can be evaluated later.

## Rules

| ID | When | Result | Missing fields reported |
|---|---|---|---|
| `R1_us_citizen` | `nationality` is `US` | `undetermined` | `nationality`: U.S. citizens don't need a U.S. visa |
| `R2_missing_intent` | `intent` is empty or not `study`/`work` | `undetermined` | `intent`, plus `nationality` if it is empty |
| `R3_study_incomplete` | `intent = study`, and `school`, `program` or `nationality` is empty | `undetermined` | each empty field |
| `R3_study_f1` | `intent = study` with `school` and `program` | **`F-1`** | — |
| `R4_work_incomplete` | `intent = work`, and `job_title` or `nationality` is empty, or `offer_status` is not `have_offer` | `undetermined` | each empty field; `offer_status` when there is no confirmed offer (`interviewing`, `no_offer` or empty) |
| `R4_work_h1b` | `intent = work` with `job_title` and `offer_status = have_offer` | **`H-1B`** | — |

Text fields count as empty when they are missing or contain only whitespace.

### Why a job offer is required for H-1B

H-1B status can't be self-petitioned: a U.S. employer has to file Form I-129 for you ([USCIS](https://www.uscis.gov/working-in-the-united-states/h-1b-specialty-occupations)). Without a confirmed offer we can't say H-1B applies, so the matcher asks the user to update their answer once they have one instead of guessing.

## Not covered yet

- Other visa types (J-1, M-1, L-1, O-1, TN, …). Profiles that would fit them still land on F-1, H-1B or `undetermined`.
- Detailed eligibility (degree level, cap-exempt employers, the specialty-occupation test). The results page lists these as requirements for the user to check, with sources.
