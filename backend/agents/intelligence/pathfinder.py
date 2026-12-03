"""PathfinderAgent: ranks visas by eligibility score, cost, processing time, and success rate."""
import logging
from typing import Any, Optional

from pydantic import BaseModel

from agents.intelligence.eligibility_scorer import EligibilityScorerAgent

logger = logging.getLogger(__name__)


class RankedVisa(BaseModel):
    visa_id: str
    visa_code: str
    visa_name: str
    country: str
    eligibility_score: int
    processing_days_min: Optional[int]
    processing_days_max: Optional[int]
    total_cost_usd: float
    leads_to_pr: bool
    subcategory: str
    source_url: Optional[str]
    rank_score: float  # composite ranking score


class PathfinderAgent:
    """
    Ranks visas by multiple factors to find the best options for a user.

    Ranking formula:
    - Eligibility score: 50% weight
    - Processing speed: 25% weight (faster = better)
    - Cost (inverse): 15% weight (cheaper = better)
    - Leads to PR: 10% bonus
    """

    WEIGHTS = {
        "eligibility": 0.50,
        "speed": 0.25,
        "cost": 0.15,
        "pr_bonus": 0.10,
    }

    def __init__(self) -> None:
        self._scorer = EligibilityScorerAgent()

    def rank(
        self,
        user_profile: dict[str, Any],
        visa_records: list[dict[str, Any]],
        preferences: Optional[dict[str, Any]] = None,
    ) -> list[RankedVisa]:
        """
        Score and rank a list of visa records for a given user.

        Args:
            user_profile: User profile dict
            visa_records: List of visa dicts with requirements and fees
            preferences: Optional user preferences (e.g., prefer_fast=True, max_cost_usd=5000)

        Returns:
            Sorted list of RankedVisa objects, best match first.
        """
        if not visa_records:
            return []

        prefs = preferences or {}
        max_cost = prefs.get("max_cost_usd")
        prefer_pr = prefs.get("prefer_pr", False)
        destination = prefs.get("destination")

        ranked: list[RankedVisa] = []

        for visa in visa_records:
            visa_id = str(visa.get("id", ""))
            requirements = visa.get("requirements") or {}
            fees = visa.get("fees") or []

            # Skip if destination filter doesn't match
            if destination and visa.get("country", "").upper() != destination.upper():
                continue

            # Calculate eligibility score
            try:
                eligibility = self._scorer.score(user_profile, visa, requirements)
                elig_score = eligibility.score
            except Exception as exc:
                logger.warning("Scoring failed for visa %s: %s", visa_id, exc)
                elig_score = 0

            # Calculate total cost
            total_cost = self._calculate_total_cost(fees)

            # Skip if over budget
            if max_cost and total_cost > max_cost:
                continue

            # Calculate speed score (faster = higher score, 0-100)
            processing_min = visa.get("processing_days_min")
            processing_max = visa.get("processing_days_max")
            speed_score = self._calculate_speed_score(processing_min, processing_max)

            # Calculate cost score (cheaper = higher score, 0-100)
            cost_score = self._calculate_cost_score(total_cost)

            # PR bonus
            pr_bonus = 100 if visa.get("leads_to_pr") else 0

            # Composite rank score
            rank_score = (
                elig_score * self.WEIGHTS["eligibility"]
                + speed_score * self.WEIGHTS["speed"]
                + cost_score * self.WEIGHTS["cost"]
                + pr_bonus * self.WEIGHTS["pr_bonus"]
            )

            # Extra boost if user prefers PR pathways
            if prefer_pr and visa.get("leads_to_pr"):
                rank_score *= 1.15

            ranked.append(
                RankedVisa(
                    visa_id=visa_id,
                    visa_code=visa.get("visa_code", ""),
                    visa_name=visa.get("visa_name", ""),
                    country=visa.get("country", ""),
                    eligibility_score=elig_score,
                    processing_days_min=processing_min,
                    processing_days_max=processing_max,
                    total_cost_usd=total_cost,
                    leads_to_pr=bool(visa.get("leads_to_pr")),
                    subcategory=visa.get("subcategory", ""),
                    source_url=visa.get("source_url"),
                    rank_score=round(rank_score, 2),
                )
            )

        # Sort by rank score descending
        ranked.sort(key=lambda v: v.rank_score, reverse=True)
        return ranked

    def _calculate_total_cost(self, fees: list[dict[str, Any]]) -> float:
        """Sum all applicant-facing fees in USD."""
        total = 0.0
        for fee in fees:
            who_pays = fee.get("who_pays", "applicant")
            if who_pays != "employer":
                amount_usd = fee.get("amount_usd")
                if amount_usd:
                    total += float(amount_usd)
                else:
                    # Rough conversion for non-USD
                    amount = float(fee.get("amount", 0))
                    currency = fee.get("currency", "USD")
                    fx = {"USD": 1.0, "GBP": 1.26, "EUR": 1.09, "AUD": 0.65, "CAD": 0.74}
                    total += amount * fx.get(currency, 1.0)
        return round(total, 2)

    def _calculate_speed_score(
        self,
        processing_min: Optional[int],
        processing_max: Optional[int],
    ) -> float:
        """Convert processing time to a 0-100 score (faster = higher)."""
        if not processing_max:
            return 50.0  # Unknown = neutral

        avg_days = ((processing_min or processing_max) + processing_max) / 2

        # Score: < 14 days = 100, > 365 days = 0
        if avg_days <= 14:
            return 100.0
        if avg_days >= 365:
            return 0.0
        return round(100 * (1 - (avg_days - 14) / (365 - 14)), 1)

    def _calculate_cost_score(self, total_cost_usd: float) -> float:
        """Convert cost to a 0-100 score (cheaper = higher)."""
        if total_cost_usd <= 0:
            return 100.0
        if total_cost_usd >= 10000:
            return 0.0
        return round(100 * (1 - total_cost_usd / 10000), 1)
