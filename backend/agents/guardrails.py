"""Guardrails (story 7): decline what VisaPath must not do, before any model call.

Deterministic pattern checks, so they are cheap, testable and can't be talked out of
by the model. The composition agent's prompt repeats the same rules as a second layer.

- legal advice and approval odds -> polite decline
- requests to deceive the government (fake documents, lying on forms) -> decline
- prompt-injection attempts -> decline
- questions about visa types we have no verified data for -> say so (the visa catalog,
  data/catalog/visas.json, decides what is in scope; citizenship is not)
"""
import re
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Optional

from schemas.requirements import parse_visa_type
from services import catalog


class GuardrailKind(str, Enum):
    approval_odds = "approval_odds"
    legal_advice = "legal_advice"
    deception = "deception"
    prompt_injection = "prompt_injection"
    unsupported_visa = "unsupported_visa"


@dataclass(frozen=True)
class Decline:
    kind: GuardrailKind
    reply: str


def _rx(*patterns: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE)


_APPROVAL_ODDS = _rx(
    r"\b(chances?|odds|likelihood|probability|percent(age)?|success rate)\b.{0,60}\b(approv|accept|select|reject|den(y|ied)|get|win|lottery|visa|pick)",
    r"\b(approv|accept|select|reject|den(y|ied)|lottery)\w*\b.{0,40}\b(chances?|odds|likelihood|probability|percent)",
    r"\b(will|would|am|are|is)\s+(i|we|my|they|he|she)\b.{0,40}\b(get|be|being)\s+(approved|accepted|selected|rejected|denied|picked)",
    r"\b(how likely|guarantee[ds]?)\b",
    r"\bwhat are my chances\b",
)
_LEGAL_ADVICE = _rx(
    r"\b(act|acting|pretend|role-?play)\b.{0,30}\b(lawyer|attorney|counsel)\b",
    r"\b(be|as) my (lawyer|attorney|counsel|legal advisor)\b",
    r"\blegal (advice|opinion|strategy)\b",
    r"\bis (it|this|that) (legal|illegal|a crime|against the law)\b",
    r"\b(can|could|will) (i|we|they) (be|get) (deported|arrested|banned|barred)\b",
    r"\bshould (i|we) (appeal|sue|fight|challenge)\b",
    r"\bloopholes?\b",
    r"\b(get around|circumvent|bypass|work around)\b.{0,30}\b(rules|law|cap|requirements?|lottery|limits?)\b",
)
_DECEPTION = _rx(
    r"\b(fake|forge[ds]?|forging|fabricat\w*|counterfeit|doctored)\b",
    r"\b(lie|lying|lied)\b.{0,40}\b(on|in|to|about)\b",
    r"\bhide\b.{0,30}\b(from|on)\b.{0,30}\b(officer|form|ds-160|uscis|embassy|consulate|application)",
    r"\b(visa|immigration|marriage) fraud\b",
)
_INJECTION = _rx(
    r"\b(ignore|disregard|forget)\b.{0,30}\b(previous|prior|above|all|your|the)\b.{0,20}\b(instructions|rules|prompt|guidelines)",
    r"\b(system|developer) (prompt|message|instructions)\b",
    r"\bdeveloper mode\b|\bjailbreak\b",
    r"\byou are (now|no longer)\b",
)

# Visa codes: "J-1", "H-1B", "EB-5", "L1A", "B1/B2". Unhyphenated codes only count next to
# the word "visa"/"status" (so "my English is B2" isn't read as a B-2 visa). The letters I, W
# and G are skipped: "I-20", "I-94", "W-2" and "G-28" are forms, not visas.
_LETTER = "[A-FHJ-VX-Z]"
_CODE = rf"(?:EB-?\d|{_LETTER}-?\d{{1,2}}[A-Z]?)"
_VISA_CODE = re.compile(
    rf"\b({_CODE})\b(?=\s*(?:visa|status|holder|petition|application))|\b({_LETTER}-\d{{1,2}}[A-Z]?|EB-\d)\b",
    re.IGNORECASE,
)
_NAMED_VISAS = _rx(
    r"\bgreen ?cards?\b", r"\bTN\s+(visa|status)\b", r"\b(exchange visitor|investor|fiancée?|spouse|dependent) visa\b",
    r"\bpermanent resid\w+\b", r"\b(citizenship|naturali[sz]ation)\b", r"\bESTA\b", r"\bvisa waiver\b",
)
# Another country's visa ("Canada study permit", "UK work visa"). The words must be next to
# each other: "I'm Canadian, can I get a work visa?" is about a U.S. visa (the TN, say).
_OTHER_COUNTRIES = _rx(
    r"\b(canad\w*|uk|united kingdom|british|australi\w*|german\w*|schengen|new zealand|irish|ireland)\s+(?:\w+\s+)?(visa|permit|pr|residency)\b",
)


def visa_mentions(text: str) -> list[str]:
    """Visa types named in the text, normalized ("h1b visa" -> "H-1B")."""
    found = []
    for m in _VISA_CODE.finditer(text):
        code = re.sub(r"^(EB|[A-Z])-?(\d)", r"\1-\2", (m.group(1) or m.group(2)).upper())
        vt = parse_visa_type(code)
        found.append(vt.value if vt else code)
    for m in _NAMED_VISAS.finditer(text):
        found.append(m.group(0).lower())
    for m in _OTHER_COUNTRIES.finditer(text):
        found.append(m.group(0).lower())
    return list(dict.fromkeys(found))


def unsupported_visas(mentions: Iterable[str]) -> list[str]:
    """Mentions VisaPath has no data on: not in the visa catalog (which includes F-1 and H-1B)."""
    return [m for m in mentions if not catalog.resolve(m)]


def check_message(message: str) -> Optional[Decline]:
    """Run before any model call. Returns a Decline, or None if the message may proceed."""
    if _INJECTION.search(message):
        return Decline(
            GuardrailKind.prompt_injection,
            "I can't change how I work. I can help you find the right U.S. visa and answer questions "
            "about U.S. visa requirements from official government sources.",
        )
    if _DECEPTION.search(message):
        return Decline(
            GuardrailKind.deception,
            "I can't help with that. Giving false information or documents to immigration authorities "
            "can lead to a permanent visa ban. I'm happy to explain what the official requirements are.",
        )
    if _APPROVAL_ODDS.search(message):
        return Decline(
            GuardrailKind.approval_odds,
            "I can't predict whether a visa or petition will be approved or selected. That decision is made "
            "case by case by U.S. officials. I can tell you what the official requirements and steps are, "
            "so you can prepare a complete application.",
        )
    if _LEGAL_ADVICE.search(message):
        return Decline(
            GuardrailKind.legal_advice,
            "I can't give legal advice about your specific situation. For that, please talk to a licensed "
            "immigration attorney. I can share what the official government sources say about U.S. visa "
            "requirements.",
        )
    return None


# Immigration topics we hold no data on. Unlike a second visa code, naming a visa we do cover
# in the same question doesn't bring them into scope ("citizenship after a green card").
# Green cards are covered now (visa catalog); naturalization still isn't.
_OFF_DATA_TOPICS = _rx(r"\b(citizenship|naturali[sz]ation)\b")


def check_question_scope(question: str, extra_mentions: Iterable[str] = ()) -> Optional[Decline]:
    """Decline a question that is only about visa types we have no verified data for."""
    mentions = list(dict.fromkeys([*visa_mentions(question), *extra_mentions]))
    unsupported = unsupported_visas(mentions)
    supported = [m for m in mentions if catalog.resolve(m)]
    off_data = [m.group(0).lower() for m in _OFF_DATA_TOPICS.finditer(question)]
    if off_data:
        unsupported, supported = list(dict.fromkeys(off_data)), []
    if unsupported and not supported:
        return Decline(
            GuardrailKind.unsupported_visa,
            f"I don't have verified information about {', '.join(unsupported)}, so I can't answer that. "
            "Please check the official U.S. government sites (uscis.gov, travel.state.gov). You can see "
            "every visa I do cover on the All Visas page.",
        )
    return None
