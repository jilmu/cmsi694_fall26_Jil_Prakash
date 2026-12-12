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
| `R5_no_h1b_sponsor` | `intent = work` with `job_title` and `offer_status = have_offer`, but `h1b_sponsor = no` | `undetermined` | — (nothing to fix; other visas are suggested instead) |
| `R4_work_h1b` | `intent = work` with `job_title` and `offer_status = have_offer` (and `h1b_sponsor` is `yes`, `unsure` or not given) | **`H-1B`** | — |

Text fields count as empty when they are missing or contain only whitespace.

`h1b_sponsor` (*Will your employer sponsor an H-1B?*) is optional and only asked with a job offer. It was added on 2026-12-11 after user testing: "I have a job offer but they cannot sponsor H-1B" still matched H-1B, because the offer alone was enough. Leaving it out keeps the old behaviour, so existing profiles match as before.

### Why a job offer is required for H-1B

H-1B status can't be self-petitioned: a U.S. employer has to file Form I-129 for you ([USCIS](https://www.uscis.gov/working-in-the-united-states/h-1b-specialty-occupations)). Without a confirmed offer we can't say H-1B applies, so the matcher asks the user to update their answer once they have one instead of guessing.

## Suggestions: other visas worth a look

Every match response also carries `suggestions`: other visas from the [visa catalog](visa-catalog.md), each with why it might fit and the condition it depends on. They come from `suggest()` in [`backend/services/catalog.py`](../backend/services/catalog.py), which is plain rules too:

- visas limited to the user's nationality come first (TN for Canada and Mexico, E-3 for Australia, H-1B1 for Chile and Singapore);
- study → F-1 and J-1; work → OPT and STEM OPT if they're on a student visa, H-1B unless their employer can't sponsor, then:
  - **with a job offer**: EB-3 (the employer may still sponsor a green card), the L-1s, O-1, H-2B, J-1, E-2, EB-2;
  - **without one**: the options that don't start with an employer first: O-1, EB-2 (National Interest Waiver), J-1, then the L-1s, E-2, H-2B;
- the matched visa and any visa the user said they can't use are left out.

When someone asks for just one ("give me the best one"), the assistant names the top suggestion (`best_pick()`) as the one to look at first, with its condition, and says it can't tell whether they qualify.

Suggestions are **never a match**. The profile can't establish eligibility for any of them, so each one names its condition ("only if your employer is moving you from an office abroad where you worked for a year") and links to its official page.

## Not covered yet

- Matching to visas other than F-1 and H-1B. Other visas are suggested, never matched.
- Detailed eligibility (degree level, cap-exempt employers, the specialty-occupation test). The results page lists these as requirements for the user to check, with sources.
