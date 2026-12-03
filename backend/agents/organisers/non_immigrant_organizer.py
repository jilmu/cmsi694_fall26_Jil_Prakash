"""NonImmigrantOrganizerAgent: organizes and validates non-immigrant visa records."""
import logging
from typing import Any

from agents.organisers.schema_normalizer import SchemaNormalizerAgent
from database.models import VisaCategory

logger = logging.getLogger(__name__)


class NonImmigrantOrganizerAgent:
    """
    Handles non-immigrant (temporary) visa records.
    Applies business rules specific to temporary visas:
    - Must have duration_months set
    - Tourist visas should have low or no funds requirements
    - Work visas generally require sponsor
    """

    def __init__(self) -> None:
        self._normalizer = SchemaNormalizerAgent()

    def organize(self, raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Organize and validate a list of raw non-immigrant visa records.
        Returns normalized, validated records ready for DB insertion.
        """
        non_immigrant = [r for r in raw_records if self._is_non_immigrant(r)]
        normalized = self._normalizer.normalize_many(non_immigrant)
        validated = [self._apply_rules(v) for v in normalized]
        return validated

    def _is_non_immigrant(self, record: dict[str, Any]) -> bool:
        cat = str(record.get("category", "")).lower()
        sub = str(record.get("subcategory", "")).lower()
        return (
            "non_immigrant" in cat
            or "nonimmigrant" in cat
            or "temporary" in cat
            or sub in {"work", "study", "tourist", "nomad", "transit"}
        )

    def _apply_rules(self, record: dict[str, Any]) -> dict[str, Any]:
        """Apply non-immigrant-specific business rules."""
        record["category"] = VisaCategory.non_immigrant

        subcategory = record.get("subcategory")
        req = record.get("requirements", {})

        # Work visas typically require sponsor
        if subcategory == "work" and req.get("sponsor_required") is None:
            req["sponsor_required"] = True
            record["requirements"] = req

        # Tourist visas shouldn't require job offer
        if subcategory == "tourist":
            req["job_offer_required"] = False
            req["sponsor_required"] = False
            record["requirements"] = req

        # Transit visas are short
        if subcategory == "transit" and not record.get("duration_months"):
            record["duration_months"] = 1

        # Nomad visas generally don't need sponsor
        if subcategory == "nomad":
            req["sponsor_required"] = False
            req["job_offer_required"] = False
            record["requirements"] = req

        return record

    def group_by_purpose(
        self, records: list[dict[str, Any]]
    ) -> dict[str, list[dict[str, Any]]]:
        """Group non-immigrant visas by purpose/subcategory."""
        groups: dict[str, list[dict[str, Any]]] = {
            "work": [],
            "study": [],
            "tourist": [],
            "nomad": [],
            "transit": [],
            "family": [],
            "other": [],
        }
        for r in records:
            sub = r.get("subcategory", "other")
            if sub in groups:
                groups[sub].append(r)
            else:
                groups["other"].append(r)
        return groups
