"""RejectionAnalyzerAgent: analyzes visa rejections and provides actionable guidance."""
import logging
import re
from typing import Any, Optional

from pydantic import BaseModel

from llm.client import get_anthropic_client
from llm.prompts import REJECTION_ANALYSIS_PROMPT

logger = logging.getLogger(__name__)

# Common rejection reasons by keyword
REJECTION_PATTERNS: dict[str, dict[str, Any]] = {
    "financial": {
        "keywords": ["financial", "funds", "income", "bank statement", "afford", "financial means", "insufficient funds"],
        "reason": "Insufficient proof of financial means",
        "fixes": [
            "Provide 6 months of bank statements showing consistent balance",
            "Show savings above the required threshold by at least 20%",
            "Include fixed deposit certificates, property deeds, or investment accounts",
            "Get a sponsor letter if applicable",
        ],
    },
    "ties": {
        "keywords": ["ties to home", "home country", "return", "immigrant intent", "overstay risk", "strong ties"],
        "reason": "Insufficient ties to home country / immigrant intent suspected",
        "fixes": [
            "Provide evidence of property ownership in home country",
            "Show employment letter confirming leave of absence and return date",
            "Include family ties documentation (marriage certificate, children's birth certificates)",
            "Show enrollment in ongoing studies/program in home country",
            "Demonstrate business ownership or contractual obligations at home",
        ],
    },
    "documents": {
        "keywords": ["document", "missing", "incomplete", "not provided", "evidence", "insufficient documentation"],
        "reason": "Missing or incomplete documentation",
        "fixes": [
            "Create a comprehensive document checklist and tick off each item",
            "Use official certified translations for non-English documents",
            "Ensure all documents are recent (typically within 6 months)",
            "Notarize documents as required by the consulate",
        ],
    },
    "criminal": {
        "keywords": ["criminal", "criminal record", "conviction", "arrest", "offence", "offense", "ineligible"],
        "reason": "Criminal record or inadmissibility",
        "fixes": [
            "Consult an immigration lawyer immediately — this is complex",
            "Obtain a criminal record certificate and assess expungement eligibility",
            "Some countries allow waivers for old or minor offences",
        ],
        "recommend_lawyer": True,
    },
    "prior_overstay": {
        "keywords": ["overstay", "overstayed", "unauthorized stay", "violation", "deportation", "removal"],
        "reason": "Prior overstay or immigration violation",
        "fixes": [
            "You are strongly advised to consult an immigration lawyer",
            "Wait out any applicable bar period before reapplying",
            "Obtain a waiver if available for your specific situation",
        ],
        "recommend_lawyer": True,
    },
    "purpose": {
        "keywords": ["purpose of visit", "intent", "interview", "inconsistent", "not credible", "implausible"],
        "reason": "Purpose of visit not credible or inconsistent statements",
        "fixes": [
            "Prepare a clear, detailed cover letter explaining your travel purpose",
            "Ensure all statements are consistent across all documents",
            "Practice your interview answers — be specific and honest",
            "Provide supporting documents that corroborate your stated purpose",
        ],
    },
    "health": {
        "keywords": ["medical", "health", "disease", "condition", "examination"],
        "reason": "Health/medical requirements not met",
        "fixes": [
            "Consult with an approved panel physician",
            "Some conditions require a medical waiver application",
            "Get proper documentation of any treated conditions",
        ],
        "recommend_lawyer": True,
    },
}


class RejectionAnalysis(BaseModel):
    identified_reasons: list[str]
    likely_primary_reason: str
    recommended_fixes: list[str]
    recommend_lawyer: bool
    severity: str  # "minor" | "moderate" | "severe"
    can_reapply: bool
    reapply_notes: str


class RejectionAnalyzerAgent:
    """
    Analyzes visa rejection letters to identify likely denial reasons
    and provide actionable reapplication guidance.
    """

    async def analyze(
        self,
        denial_letter_text: str,
        country: str,
        visa_type: str,
        use_llm: bool = True,
    ) -> RejectionAnalysis:
        """
        Analyze a denial letter.

        Args:
            denial_letter_text: Raw text of the denial letter
            country: ISO 3166-1 alpha-3 country code
            visa_type: Visa type that was denied
            use_llm: Whether to use Claude for deeper analysis

        Returns:
            RejectionAnalysis with identified reasons and fixes
        """
        # Rule-based analysis first
        rule_analysis = self._rule_based_analysis(denial_letter_text)

        if use_llm and denial_letter_text:
            try:
                llm_analysis = await self._llm_analysis(denial_letter_text, country, visa_type)
                # Merge rule-based and LLM findings
                return self._merge_analyses(rule_analysis, llm_analysis)
            except Exception as exc:
                logger.warning("LLM rejection analysis failed: %s", exc)

        return rule_analysis

    def _rule_based_analysis(self, text: str) -> RejectionAnalysis:
        """Perform rule-based rejection reason identification."""
        lower_text = text.lower()
        identified: list[str] = []
        all_fixes: list[str] = []
        recommend_lawyer = False

        for reason_key, pattern in REJECTION_PATTERNS.items():
            if any(kw in lower_text for kw in pattern["keywords"]):
                identified.append(pattern["reason"])
                all_fixes.extend(pattern["fixes"])
                if pattern.get("recommend_lawyer"):
                    recommend_lawyer = True

        if not identified:
            identified = ["Rejection reason unclear from letter text"]
            all_fixes = [
                "Request a detailed reason for rejection from the consulate",
                "Consult an immigration attorney to review your case",
                "Review all submitted documents for completeness and accuracy",
            ]

        # Determine severity
        critical_reasons = {"Criminal record or inadmissibility", "Prior overstay or immigration violation"}
        if any(r in critical_reasons for r in identified):
            severity = "severe"
            can_reapply = False
            reapply_notes = "Due to the severity of the grounds, please consult an immigration lawyer before attempting to reapply."
        elif len(identified) > 2:
            severity = "moderate"
            can_reapply = True
            reapply_notes = "Multiple issues identified. Address all concerns before reapplying. Allow 6-12 months."
        else:
            severity = "minor"
            can_reapply = True
            reapply_notes = "Rejections for these reasons can often be overcome with improved documentation. You may reapply once issues are addressed."

        return RejectionAnalysis(
            identified_reasons=identified,
            likely_primary_reason=identified[0],
            recommended_fixes=list(dict.fromkeys(all_fixes)),  # deduplicate
            recommend_lawyer=recommend_lawyer,
            severity=severity,
            can_reapply=can_reapply,
            reapply_notes=reapply_notes,
        )

    async def _llm_analysis(
        self,
        denial_letter_text: str,
        country: str,
        visa_type: str,
    ) -> dict[str, Any]:
        """Use Claude to perform deeper analysis of the denial letter."""
        client = get_anthropic_client()
        prompt = REJECTION_ANALYSIS_PROMPT.format(
            denial_text=denial_letter_text[:3000],
            country=country,
            visa_type=visa_type,
        )
        response = await client.complete(
            prompt=prompt,
            max_tokens=1500,
        )
        return {"llm_response": response}

    def _merge_analyses(
        self,
        rule_analysis: RejectionAnalysis,
        llm_analysis: dict[str, Any],
    ) -> RejectionAnalysis:
        """Combine rule-based and LLM analyses."""
        llm_response = llm_analysis.get("llm_response", "")
        if llm_response:
            # Append LLM insight as an additional fix
            rule_analysis.recommended_fixes.append(
                f"\n**Additional Analysis:**\n{llm_response[:500]}"
            )
        return rule_analysis
