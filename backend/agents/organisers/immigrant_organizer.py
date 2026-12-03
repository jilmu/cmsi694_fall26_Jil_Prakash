"""ImmigrantOrganizerAgent: organizes and validates immigrant/PR visa records."""
import logging
from typing import Any

from agents.organisers.schema_normalizer import SchemaNormalizerAgent
from database.models import VisaCategory

logger = logging.getLogger(__name__)


class ImmigrantOrganizerAgent:
    """
    Handles immigrant (permanent residence) visa records.
    Applies business rules specific to immigrant visas:
    - PR visas must have leads_to_pr=True
    - Points-based systems require points_minimum in requirements
    - Immigrant visas with duration_months should be flagged
    """

    def __init__(self) -> None:
        self._normalizer = SchemaNormalizerAgent()

    def organize(self, raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Organize and validate a list of raw immigrant visa records.
        Returns normalized, validated records ready for DB insertion.
        """
        # Filter to immigrant category
        immigrant = [r for r in raw_records if self._is_immigrant(r)]
        normalized = self._normalizer.normalize_many(immigrant)
        validated = [self._apply_rules(v) for v in normalized]
        return validated

    def _is_immigrant(self, record: dict[str, Any]) -> bool:
        cat = str(record.get("category", "")).lower()
        sub = str(record.get("subcategory", "")).lower()
        return "immigrant" in cat or sub in {"pr", "permanent"}

    def _apply_rules(self, record: dict[str, Any]) -> dict[str, Any]:
        """Apply immigrant-specific business rules."""
        # PR visas should have leads_to_pr = True
        if record.get("subcategory") in {"pr"}:
            record["leads_to_pr"] = True

        # Permanent residence = no duration
        if record.get("subcategory") == "pr" and record.get("duration_months"):
            logger.debug(
                "PR visa %s has duration_months set — clearing to None",
                record.get("visa_code"),
            )
            record["duration_months"] = None

        # Category must be immigrant
        record["category"] = VisaCategory.immigrant

        # Points-based systems (Canada, Australia, NZ) should have points_minimum
        country = record.get("country", "")
        req = record.get("requirements", {})
        if country in {"CAN", "AUS", "NZL"} and not req.get("points_minimum"):
            logger.debug("Points-based country %s missing points_minimum for %s", country, record.get("visa_code"))

        return record

    def get_pathways_to_pr(self, non_immigrant_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        From a list of non-immigrant visas, find those that can lead to PR.
        Returns annotated dicts with pathway info.
        """
        pathways = []
        for r in non_immigrant_records:
            if r.get("leads_to_pr"):
                pathways.append({
                    **r,
                    "pr_pathway_note": f"This {r.get('visa_code', 'visa')} can lead to permanent residence.",
                })
        return pathways
