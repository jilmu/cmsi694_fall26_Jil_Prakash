"""EligibilityScorerAgent: scores user eligibility for a visa 0-100."""
import logging
from typing import Any, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class EligibilityResult(BaseModel):
    visa_id: str
    score: int  # 0-100
    met_criteria: list[str]
    unmet_criteria: list[str]
    suggestions: list[str]
    is_eligible: bool  # score >= 60


class EligibilityScorerAgent:
    """
    Scores how eligible a user is for a given visa.

    Scoring system (100 points total):
    - Age in range: 10 points
    - Education meets minimum: 20 points
    - Experience meets minimum: 20 points
    - Language scores met: 15 points
    - Funds meet minimum: 15 points
    - Nationality not ineligible: 10 points
    - Occupation on eligible list: 10 points
    """

    EDUCATION_RANK: dict[str, int] = {
        "none": 0,
        "high_school": 1,
        "diploma": 2,
        "bachelor": 3,
        "master": 4,
        "phd": 5,
    }

    def score(
        self,
        user_profile: dict[str, Any],
        visa_data: dict[str, Any],
        requirements: dict[str, Any],
    ) -> EligibilityResult:
        """
        Score user eligibility for a visa.

        Args:
            user_profile: User attributes (nationality, age, education, experience_yrs, language_scores, funds_usd, occupation)
            visa_data: Visa record from DB
            requirements: Requirements record from DB

        Returns:
            EligibilityResult with score and detailed breakdown
        """
        score = 0
        met: list[str] = []
        unmet: list[str] = []
        suggestions: list[str] = []

        # --- Age (10 points) ---
        user_age = user_profile.get("age")
        min_age = requirements.get("min_age")
        max_age = requirements.get("max_age")

        age_ok = True
        if min_age and user_age and user_age < min_age:
            age_ok = False
            unmet.append(f"Age: you are {user_age}, minimum required is {min_age}")
        if max_age and user_age and user_age > max_age:
            age_ok = False
            unmet.append(f"Age: you are {user_age}, maximum allowed is {max_age}")
        if age_ok:
            score += 10
            if user_age:
                met.append(f"Age: {user_age} is within the allowed range")

        # --- Education (20 points) ---
        user_edu = user_profile.get("education", "none")
        min_edu = requirements.get("min_education")
        if min_edu:
            user_rank = self.EDUCATION_RANK.get(user_edu, 0)
            req_rank = self.EDUCATION_RANK.get(min_edu, 0)
            if user_rank >= req_rank:
                score += 20
                met.append(f"Education: {user_edu} meets minimum requirement of {min_edu}")
            else:
                unmet.append(f"Education: you have {user_edu}, minimum required is {min_edu}")
                gap = req_rank - user_rank
                edu_levels = ["none", "high_school", "diploma", "bachelor", "master", "phd"]
                next_level = edu_levels[min(user_rank + 1, len(edu_levels) - 1)]
                suggestions.append(f"Consider upgrading your education to at least {min_edu} level")
        else:
            score += 20  # No education requirement
            met.append("Education: no minimum education requirement")

        # --- Experience (20 points) ---
        user_exp = user_profile.get("experience_yrs", 0)
        min_exp = requirements.get("min_experience_yrs")
        if min_exp:
            if user_exp >= min_exp:
                score += 20
                met.append(f"Experience: {user_exp} years meets minimum of {min_exp} years")
            else:
                deficit = min_exp - user_exp
                unmet.append(f"Experience: you have {user_exp} years, need {min_exp} years")
                suggestions.append(f"You need {deficit} more year(s) of relevant work experience")
        else:
            score += 20
            met.append("Experience: no minimum experience requirement")

        # --- Language (15 points) ---
        lang_req = requirements.get("language_min_score")
        user_lang = user_profile.get("language_scores", {})
        if lang_req:
            lang_met = self._check_language(user_lang, lang_req)
            if lang_met:
                score += 15
                met.append("Language: your scores meet the minimum requirements")
            else:
                req_str = ", ".join(f"{k} {v}" for k, v in lang_req.items())
                unmet.append(f"Language: required {req_str}")
                suggestions.append(f"Take/retake a language test to achieve: {req_str}")
        else:
            score += 15
            met.append("Language: no language test required")

        # --- Funds (15 points) ---
        user_funds = user_profile.get("funds_usd", 0)
        min_funds = requirements.get("min_funds_usd")
        if min_funds:
            if user_funds and user_funds >= min_funds:
                score += 15
                met.append(f"Funds: USD {user_funds:,.0f} meets minimum of USD {min_funds:,.0f}")
            else:
                unmet.append(f"Funds: you have USD {user_funds or 0:,.0f}, need USD {min_funds:,.0f}")
                deficit = min_funds - (user_funds or 0)
                suggestions.append(f"You need an additional USD {deficit:,.0f} in accessible funds")
        else:
            score += 15
            met.append("Funds: no minimum funds requirement")

        # --- Nationality (10 points) ---
        user_nat = user_profile.get("nationality", "")
        ineligible = requirements.get("ineligible_nationalities", []) or []
        eligible = requirements.get("eligible_nationalities", []) or []

        if user_nat and ineligible and user_nat in ineligible:
            unmet.append(f"Nationality: {user_nat} is not eligible for this visa")
            suggestions.append("Consult an immigration lawyer — nationality restrictions may apply")
        elif user_nat and eligible and user_nat not in eligible:
            unmet.append(f"Nationality: this visa is restricted to specific nationalities")
        else:
            score += 10
            met.append("Nationality: no nationality restrictions apply to you")

        # --- Occupation (10 points) ---
        user_occ = user_profile.get("occupation", "")
        occ_codes = requirements.get("occupation_codes", []) or []

        if occ_codes and user_occ:
            # Simple text-based match (real implementation would use NOC/SOC lookup)
            occ_match = any(
                code.lower() in user_occ.lower() or user_occ.lower() in code.lower()
                for code in occ_codes
            )
            if occ_match:
                score += 10
                met.append(f"Occupation: {user_occ} is in the eligible list")
            else:
                unmet.append(f"Occupation: {user_occ} may not be on the eligible occupation list")
                suggestions.append("Verify your occupation code is on the eligible list for this visa")
        else:
            score += 10
            met.append("Occupation: no specific occupation restriction")

        score = min(100, max(0, score))

        return EligibilityResult(
            visa_id=str(visa_data.get("id", "")),
            score=score,
            met_criteria=met,
            unmet_criteria=unmet,
            suggestions=suggestions,
            is_eligible=score >= 60,
        )

    def _check_language(
        self,
        user_scores: dict[str, Any],
        required_scores: dict[str, Any],
    ) -> bool:
        """Check if user's language scores meet requirements."""
        if not required_scores:
            return True
        if not user_scores:
            return False

        # User only needs to meet ONE of the accepted tests
        for test_name, min_score in required_scores.items():
            user_score = user_scores.get(test_name) or user_scores.get(test_name.lower())
            if user_score is not None:
                try:
                    if float(user_score) >= float(min_score):
                        return True
                except (ValueError, TypeError):
                    pass

        return False
