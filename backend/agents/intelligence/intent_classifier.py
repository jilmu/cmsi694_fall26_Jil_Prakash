"""IntentClassifierAgent: classifies user messages and extracts entities."""
import json
import logging
import re
from typing import Any, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)

INTENT_TYPES = [
    "new_search",
    "eligibility_check",
    "document_help",
    "rejection_analysis",
    "compare_visas",
    "timeline_query",
    "general_qa",
]

# Rule-based keyword patterns for fast classification (before LLM)
INTENT_PATTERNS: dict[str, list[str]] = {
    "new_search": [
        "what visa", "which visa", "how can i", "options for", "looking for",
        "want to move", "want to work", "want to study", "immigrate to",
        "best visa", "visa for", "work in", "study in", "live in",
    ],
    "eligibility_check": [
        "am i eligible", "can i apply", "do i qualify", "qualify for",
        "check if i", "am i qualified", "eligible for", "my chances",
        "will they accept", "good chance", "score",
    ],
    "document_help": [
        "documents", "checklist", "what do i need", "paperwork",
        "what to bring", "required documents", "document list",
        "what papers", "supporting documents",
    ],
    "rejection_analysis": [
        "rejected", "denied", "refusal", "refused", "appeal",
        "denial letter", "my visa was rejected", "got denied",
        "visa refusal", "why was my", "reason for rejection",
    ],
    "compare_visas": [
        "compare", "vs", "versus", "difference between", "better option",
        "which is better", "pros and cons", "h-1b vs", "compare visas",
    ],
    "timeline_query": [
        "how long", "processing time", "when will", "timeline",
        "how many days", "how many weeks", "how many months",
        "fast", "fastest", "quickest", "urgent",
    ],
}

# Entity extraction patterns
COUNTRY_CODES: dict[str, str] = {
    "usa": "USA", "united states": "USA", "america": "USA", "us": "USA",
    "canada": "CAN", "canadian": "CAN",
    "uk": "GBR", "united kingdom": "GBR", "britain": "GBR", "england": "GBR",
    "australia": "AUS", "australian": "AUS",
    "germany": "DEU", "german": "DEU",
    "france": "FRA", "french": "FRA",
    "new zealand": "NZL", "nz": "NZL",
    "singapore": "SGP",
    "uae": "ARE", "dubai": "ARE",
    "netherlands": "NLD",
    "ireland": "IRL",
}

NATIONALITY_KEYWORDS: dict[str, str] = {
    "indian": "IN", "india": "IN",
    "nigerian": "NG", "nigeria": "NG",
    "chinese": "CN", "china": "CN",
    "philippine": "PH", "filipino": "PH", "philippines": "PH",
    "bangladeshi": "BD", "bangladesh": "BD",
    "pakistani": "PK", "pakistan": "PK",
    "mexican": "MX", "mexico": "MX",
    "brazilian": "BR", "brazil": "BR",
    "kenyan": "KE", "kenya": "KE",
    "south african": "ZA", "south africa": "ZA",
    "ghanaian": "GH", "ghana": "GH",
    "egyptian": "EG", "egypt": "EG",
    "turkish": "TR", "turkey": "TR",
}

EDUCATION_KEYWORDS: dict[str, str] = {
    "phd": "phd", "doctorate": "phd", "doctoral": "phd",
    "master": "master", "mba": "master", "msc": "master",
    "bachelor": "bachelor", "bsc": "bachelor", "ba degree": "bachelor",
    "diploma": "diploma",
    "high school": "high_school",
}

PURPOSE_KEYWORDS: dict[str, str] = {
    "work": "work", "job": "work", "employment": "work", "career": "work",
    "study": "study", "student": "study", "university": "study", "college": "study",
    "pr": "pr", "permanent residence": "pr", "permanent resident": "pr", "green card": "pr",
    "nomad": "nomad", "digital nomad": "nomad", "remote work": "nomad",
    "family": "family", "spouse": "family", "partner": "family",
    "tourist": "tourist", "visit": "tourist", "vacation": "tourist", "holiday": "tourist",
}


class ClassifiedIntent(BaseModel):
    intent: str
    confidence: float
    nationality: Optional[str] = None
    destination: Optional[str] = None
    occupation: Optional[str] = None
    age: Optional[int] = None
    goal: Optional[str] = None
    visa_type: Optional[str] = None
    raw_message: str


class IntentClassifierAgent:
    """
    Classifies user messages and extracts structured entities.
    Uses rule-based patterns first, then falls back to LLM if needed.
    """

    def classify(self, message: str) -> ClassifiedIntent:
        """Classify a user message and extract entities."""
        lower_msg = message.lower()

        intent, confidence = self._classify_by_rules(lower_msg)
        entities = self._extract_entities(lower_msg, message)

        return ClassifiedIntent(
            intent=intent,
            confidence=confidence,
            raw_message=message,
            **entities,
        )

    def classify_from_llm_json(self, json_str: str, raw_message: str) -> ClassifiedIntent:
        """Parse a classification result from LLM JSON output."""
        try:
            data = json.loads(json_str)
            return ClassifiedIntent(
                intent=data.get("intent", "general_qa"),
                confidence=float(data.get("confidence", 0.7)),
                nationality=data.get("nationality"),
                destination=data.get("destination"),
                occupation=data.get("occupation"),
                age=data.get("age"),
                goal=data.get("goal"),
                visa_type=data.get("visa_type"),
                raw_message=raw_message,
            )
        except Exception as exc:
            logger.warning("Failed to parse LLM intent JSON: %s", exc)
            return self.classify(raw_message)

    def _classify_by_rules(self, lower_msg: str) -> tuple[str, float]:
        """Score each intent by keyword matching."""
        scores: dict[str, int] = {intent: 0 for intent in INTENT_TYPES}

        for intent, keywords in INTENT_PATTERNS.items():
            for kw in keywords:
                if kw in lower_msg:
                    scores[intent] += 1

        best_intent = max(scores, key=lambda k: scores[k])
        best_score = scores[best_intent]

        if best_score == 0:
            return "general_qa", 0.5

        total = sum(scores.values())
        confidence = round(best_score / total, 2) if total > 0 else 0.5

        return best_intent, min(0.95, max(0.5, confidence))

    def _extract_entities(self, lower_msg: str, original_msg: str) -> dict[str, Any]:
        """Extract named entities from the message."""
        entities: dict[str, Any] = {}

        # Destination country
        for keyword, code in COUNTRY_CODES.items():
            if keyword in lower_msg:
                entities["destination"] = code
                break

        # Nationality
        for keyword, code in NATIONALITY_KEYWORDS.items():
            if keyword in lower_msg:
                entities["nationality"] = code
                break

        # Age
        age_match = re.search(r"\b(\d{1,2})\s*(?:years?\s*old|yo|yrs?\.?\s*old)\b", lower_msg)
        if age_match:
            age = int(age_match.group(1))
            if 16 <= age <= 80:
                entities["age"] = age

        # Education
        for keyword, level in EDUCATION_KEYWORDS.items():
            if keyword in lower_msg:
                entities["education"] = level
                break

        # Purpose/goal
        for keyword, goal in PURPOSE_KEYWORDS.items():
            if keyword in lower_msg:
                entities["goal"] = goal
                break

        # Visa type (H-1B, F-1, etc.)
        visa_match = re.search(
            r"\b(H-?1B|O-?1|L-?1[AB]?|EB-?[1-5]|F-?1|B-?[12]|J-?1|"
            r"skilled\s+worker|global\s+talent|graduate\s+visa|"
            r"express\s+entry|subclass\s+\d{3}|TSS|482|189|190|820)\b",
            original_msg,
            re.IGNORECASE,
        )
        if visa_match:
            entities["visa_type"] = visa_match.group(1)

        # Occupation (rough extraction)
        occ_match = re.search(
            r"\b(software\s+engineer|developer|nurse|doctor|teacher|"
            r"accountant|lawyer|architect|data\s+scientist|"
            r"project\s+manager|analyst|designer|chef|electrician)\b",
            lower_msg,
        )
        if occ_match:
            entities["occupation"] = occ_match.group(1)

        return entities
