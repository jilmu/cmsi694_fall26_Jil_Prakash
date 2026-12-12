# Visa catalog (added 2026-12-11)

VisaPath covers U.S. visas in two tiers:

| Tier | Visas | What VisaPath holds |
|---|---|---|
| Full checklist | F-1, H-1B | Every eligibility rule, document and application step, each cited ([data/requirements/](../backend/data/requirements/)). Matching, results page, checklist. |
| Catalog | 33 more (see below) | One entry per visa: who it's for, up to six key requirements, who applies, how long you can stay, family members, and the official page ([data/catalog/visas.json](../backend/data/catalog/visas.json)). Suggested, searchable, and answerable by the assistant, but never matched. |

## Where it shows up

- **All Visas page** (`/visas`): every entry grouped by category, with search and category filters.
- **Results page**: "Other visas to look into" under a match or a no-match.
- **Assistant**: lists other visas when someone asks for options or the H-1B is ruled out, and answers questions about any catalog visa from its official page.
- **API**: `GET /api/catalog` (grouped) and `GET /api/catalog/{code}` (accepts `tn`, `L1A`, `o-1`), plus `suggestions` on `GET /api/match/{profile_id}`.

## Visas in the catalog

| Category | Codes |
|---|---|
| Work | H-1B, H-1B1, E-3, TN, L-1A, L-1B, O-1, P-1A, P-1B, H-2A, H-2B, R-1, E-1, E-2, I |
| Study | F-1, OPT, STEM-OPT |
| Exchange and training | J-1, H-3, Q-1 |
| Visit | B-1, VWP (Visa Waiver Program), ESTA |
| Family members of visa holders | H-4 (work permit), F-2, J-2, L-2 |
| Green cards | EB-1, EB-2 (incl. National Interest Waiver), EB-3, EB-5, IR (immediate relatives), F1-F4 (family preference), DV (Diversity Visa) |

## Sources and rules

- Every entry cites one official https `.gov` page (USCIS, CBP or DHS Study in the States) and the date it was checked. The same validation as the checklists applies: `python -m scripts.check_citations` checks both, and `schemas/catalog.py` rejects entries with a non-.gov source, a future date, duplicate codes or unknown country codes.
- The text restates only what the cited page says. Where a page was ambiguous, the entry says so and sends people to the page instead of stating a figure (for example, the EB-5 minimum investment amounts).
- Facts were gathered on 2026-12-11 by reading each official page.

### Known gaps

- **M-1** (vocational students) and **B-2** (tourists): no official USCIS or CBP page for them could be found and checked, so they aren't in the catalog. A question about them is declined with a pointer to uscis.gov and travel.state.gov.
- **J-1**: the State Department's J-1 site couldn't be read (it blocks automated access), so the entry cites the USCIS Exchange Visitors page instead.
- **H-1B1**: there's no dedicated USCIS page; the entry cites the USCIS temporary workers index and only states what that page says.
- Not covered at all: K visas (fiancé(e)), U and T visas, asylum and refugee status, citizenship and naturalization.

## Updating an entry

1. Edit `backend/data/catalog/visas.json` from the official page and set `verified_date`.
2. `python -m scripts.check_citations`
3. `python -m scripts.embed_requirements` (re-embeds only what changed; `start.sh` runs it on every deploy).
