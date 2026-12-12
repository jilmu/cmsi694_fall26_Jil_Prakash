"""Visa catalog lookups and alternative-visa suggestions.

- `load_catalog()` reads and validates data/catalog/visas.json (cached).
- `resolve(mention)` maps what people write ("L1", "green card", "OPT") to catalog codes.
- `suggest(profile, ...)` lists other visas worth looking into, with the reason and the
  condition each one depends on. These are pointers, never a match: the matcher still
  only matches F-1 and H-1B, and every suggestion says what it depends on.
"""
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

from schemas.catalog import Catalog, CatalogCategory, CatalogEntry, Suggestion

CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "catalog" / "visas.json"


@lru_cache(maxsize=1)
def load_catalog(path: Path = CATALOG_PATH) -> Catalog:
    return Catalog.model_validate(json.loads(path.read_text(encoding="utf-8")))


def by_code() -> dict[str, CatalogEntry]:
    return {e.code: e for e in load_catalog().entries}


def get(code: str) -> Optional[CatalogEntry]:
    return by_code().get(code)


def _key(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


# Names and shorthand people use, mapped to catalog codes. Codes themselves are matched
# with punctuation ignored ("L1A", "l-1a" -> L-1A).
_ALIASES: dict[str, list[str]] = {
    "L1": ["L-1A", "L-1B"], "P1": ["P-1A", "P-1B"], "E3": ["E-3"],
    "GREENCARD": ["EB-1", "EB-2", "EB-3", "EB-5", "IR", "F1-F4", "DV"],
    "PERMANENTRESIDENCE": ["EB-1", "EB-2", "EB-3", "EB-5", "IR", "F1-F4", "DV"],
    "PERMANENTRESIDENT": ["EB-1", "EB-2", "EB-3", "EB-5", "IR", "F1-F4", "DV"],
    "NATIONALINTERESTWAIVER": ["EB-2"], "NIW": ["EB-2"],
    "STEMOPT": ["STEM-OPT"], "OPT": ["OPT"],
    "VISAWAIVER": ["VWP"], "VISAWAIVERPROGRAM": ["VWP"], "ESTA": ["ESTA"],
    "TNVISA": ["TN"], "TNSTATUS": ["TN"],
    "EXCHANGEVISITORVISA": ["J-1"], "EXCHANGEVISITOR": ["J-1"],
    "INVESTORVISA": ["E-2", "EB-5"], "TREATYINVESTOR": ["E-2"], "TREATYTRADER": ["E-1"],
    # No "tourist visa": the B-2 isn't in the catalog, and the Visa Waiver Program isn't a visa.
    "STUDENTVISA": ["F-1"], "WORKVISA": ["H-1B"],
    "DIVERSITYVISA": ["DV"], "GREENCARDLOTTERY": ["DV"], "LOTTERY": [],
    "DEPENDENTVISA": ["H-4", "F-2", "J-2", "L-2"], "SPOUSEVISA": ["H-4", "F-2", "J-2", "L-2", "IR"],
}


def resolve(mention: str) -> list[str]:
    """Catalog codes a mention refers to; [] if VisaPath has no data on it."""
    key = _key(mention)
    if not key:
        return []
    codes = by_code()
    for code in codes:
        if _key(code) == key:
            return [code]
    if key in _ALIASES:
        return [c for c in _ALIASES[key] if c in codes]
    if key.endswith("VISA") and key[:-4] and key[:-4] != key:
        return resolve(key[:-4])
    return []


def resolve_all(mentions: Iterable[str]) -> tuple[list[str], list[str]]:
    """(codes found, mentions VisaPath has no data on)."""
    found, unknown = [], []
    for m in mentions:
        codes = resolve(m)
        if codes:
            found += [c for c in codes if c not in found]
        else:
            unknown.append(m)
    return found, unknown


# Catalog entries that answer common follow-ups about a matched visa ("can I work after I
# graduate?" on an F-1 is OPT; "can my wife work?" on an H-1B is H-4).
RELATED = {"F-1": ("OPT", "STEM-OPT", "F-2"), "H-1B": ("H-4",)}


def resolve_question(mentions: Iterable[str]) -> list[str]:
    """Codes a question is about. A broad name ("green card", "L1") is dropped when the
    question also names one of its members ("the EB-3 green card" -> just EB-3); otherwise
    "What does the EB-3 green card require?" searched all seven green card categories."""
    groups = [resolve(m) for m in mentions]
    specific = {codes[0] for codes in groups if len(codes) == 1}
    out: list[str] = []
    for codes in groups:
        if len(codes) > 1 and specific & set(codes):
            continue
        out += [c for c in codes if c not in out]
    return out


# --- Search chunks -----------------------------------------------------------------

CATALOG_CHUNK_CATEGORY = "catalog"


def catalog_chunks():
    """Catalog entries as searchable chunks, one per fact, keyed by (code, slug).

    F-1 and H-1B are skipped: their full checklists are already embedded.
    """
    from agents.vector_store import Chunk

    out = []
    for e in load_catalog().entries:
        if e.full_checklist:
            continue

        def add(slug: str, title: str, text: str) -> None:
            out.append(Chunk(
                visa_type=e.code, slug=slug, category=CATALOG_CHUNK_CATEGORY, title=title, text=text, purpose=None,
                source_url=e.source_url, source_title=e.source_title, verified_date=e.verified_date,
            ))

        overview = e.summary + (f" {e.nationality_note}" if e.nationality_note else "")
        add("overview", f"What the {e.code} is", overview)
        for i, req in enumerate(e.requirements, 1):
            add(f"requirement-{i}", f"{e.code}: {_short(req)}", req)
        if e.who_applies:
            add("who-applies", f"Who applies for the {e.code}", e.who_applies)
        if e.stay:
            add("stay", f"How long you can stay on the {e.code}", e.stay)
        if e.dependents:
            add("dependents", f"Family members on the {e.code}", e.dependents)
    return out


def _short(text: str, limit: int = 70) -> str:
    """A requirement's opening words, for its title (no numbering: the model reads gaps in it)."""
    first = text.replace("U.S.", "U\0S\0").split(". ")[0].split(": ")[0].rstrip(".").replace("U\0S\0", "U.S.")
    if len(first) <= limit:
        return first
    return first[:limit].rsplit(" ", 1)[0] + "…"


# --- Suggestions ---------------------------------------------------------------------

def _s(code: str, why: str, condition: Optional[str] = None) -> Optional[Suggestion]:
    e = get(code)
    if e is None:
        return None
    return Suggestion(
        code=e.code, name=e.name, category=e.category, why=why, condition=condition,
        source_url=e.source_url, source_title=e.source_title, full_checklist=e.full_checklist,
    )


def suggest(
    profile: dict,
    *,
    exclude: Iterable[str] = (),
    no_h1b_sponsor: bool = False,
    limit: int = 8,
) -> list[Suggestion]:
    """Other visas worth looking into for this profile, nationality-specific ones first.

    `profile` uses the intake fields (nationality, current_status, intent, ...). Every
    suggestion carries the condition it depends on, because the profile alone can't
    establish eligibility for any of these.
    """
    nationality = (profile.get("nationality") or "").upper()
    intent = profile.get("intent")
    status = profile.get("current_status")
    out: list[Optional[Suggestion]] = []

    for e in load_catalog().entries:
        if e.nationalities and nationality in e.nationalities and e.category == CatalogCategory.work and intent != "study":
            out.append(_s(e.code, f"It is only for citizens of {_countries(e.nationalities)}, which includes you.",
                          "if the job qualifies (see its requirements)"))

    if intent == "study":
        out += [
            _s("F-1", "The standard visa for full-time study at an SEVP-approved school.", "if you've been accepted by such a school"),
            _s("J-1", "For study, research or training through a designated exchange program.", "if a designated exchange program sponsors you"),
        ]
    else:
        if status == "student_visa":
            out += [
                _s("OPT", "F-1 students can work in their field for up to 12 months.", "if you're an F-1 student and the job relates to your major"),
                _s("STEM-OPT", "Adds 24 months of OPT for STEM graduates.", "if you have a STEM degree and an E-Verify employer"),
            ]
        if intent == "work" and not no_h1b_sponsor:
            out.append(_s("H-1B", "The main work visa for specialty occupations.", "if a U.S. employer will file the petition"))
        l1 = [
            _s("L-1A", "Transfers an executive or manager within the same company.", "if your employer is moving you from an office abroad where you worked for a year"),
            _s("L-1B", "Transfers an employee with specialized company knowledge.", "if your employer is moving you from an office abroad where you worked for a year"),
        ]
        o1 = _s("O-1", "For extraordinary ability in sciences, arts, education, business or athletics.", "if you have sustained national or international acclaim")
        j1 = _s("J-1", "For training, teaching or research through an exchange program.", "if a designated exchange program sponsors you")
        h2b = _s("H-2B", "For temporary or seasonal jobs outside agriculture.", "if the job is temporary and the employer has a labor certification")
        e2 = _s("E-2", "For investors who direct a U.S. business they invest in.", "if you're a treaty-country national investing substantial capital")
        eb2 = _s("EB-2", "A green card; with a National Interest Waiver you can apply without an employer.", "if your work has substantial merit and national importance")
        if profile.get("offer_status") == "have_offer":
            # With an offer in hand, the visas that build on it come first. An employer that
            # won't do an H-1B may still sponsor a green card (EB-3) - live testing put L-1A
            # first for a nurse with a new employer, which made a poor "best" pick.
            eb3 = _s("EB-3", "A green card based on a permanent, full-time job offer.",
                     "if your employer will sponsor a green card (labor certification)")
            out += [eb3, *l1, o1, h2b, j1, e2, eb2]
        else:
            # No offer: the options that don't start with an employer come first.
            out += [o1, eb2, j1, *l1, e2, h2b]
        if not intent:
            out += [
                _s("B-1", "For short business trips such as meetings or negotiations.", "if you'll only visit, not work"),
                _s("VWP", "Short business or tourist trips of up to 90 days without a visa.", "if you're a citizen of a participating country"),
            ]

    seen, result = set(exclude), []
    for s in out:
        if s and s.code not in seen:
            seen.add(s.code)
            result.append(s)
    return result[:limit]


PROFILE_KEYS = ("nationality", "current_status", "intent", "school", "program", "job_title", "offer_status", "h1b_sponsor")


def best_pick(profile: dict, *, exclude: Iterable[str] = (), no_h1b_sponsor: bool = False) -> Optional[Suggestion]:
    """The one visa most worth checking first, when someone asks for a single answer.

    It's the top of `suggest()`: nationality-specific visas, then what builds on a job offer,
    then the rest. A pointer to start with, not a judgment that they qualify.
    """
    picks = suggest(profile, exclude=exclude, no_h1b_sponsor=no_h1b_sponsor, limit=1)
    return picks[0] if picks else None


def suggest_for_match(profile, result, *, limit: int = 6) -> list[Suggestion]:
    """Suggestions to show next to a match result (results page and assistant).

    `profile` is an IntakeSubmission, IntakeRead or dict; `result` a MatchResult.
    """
    data = {}
    for k in PROFILE_KEYS:
        v = profile.get(k) if isinstance(profile, dict) else getattr(profile, k, None)
        data[k] = getattr(v, "value", v)
    matched = result.visa_type.value if result.visa_type else None
    return suggest(
        data,
        exclude=[matched] if matched else [],
        no_h1b_sponsor=data.get("h1b_sponsor") == "no",
        limit=limit,
    )


def _countries(codes: list[str]) -> str:
    from schemas.intake import COUNTRIES

    names = [COUNTRIES.get(c, c) for c in codes]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
