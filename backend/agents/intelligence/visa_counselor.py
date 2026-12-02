"""VisaCounselorAgent: main Claude conversational agent with tool calling loop."""
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, AsyncGenerator, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from agents.intelligence.eligibility_scorer import EligibilityScorerAgent
from agents.intelligence.pathfinder import PathfinderAgent
from agents.intelligence.rejection_analyzer import RejectionAnalyzerAgent
from agents.organisers.embedder import EmbedderAgent
from database.models import Fee, Requirement, User, Visa
from llm.client import get_anthropic_client
from llm.prompts import COVER_LETTER_PROMPT, TIMELINE_PROMPT

logger = logging.getLogger(__name__)

OFFICIAL_SITES = {
    "USA": "https://travel.state.gov",
    "CAN": "https://www.canada.ca/en/immigration-refugees-citizenship",
    "GBR": "https://www.gov.uk/visas-immigration",
    "AUS": "https://immi.homeaffairs.gov.au",
}


class VisaCounselorAgent:
    """
    Main conversational agent that combines Claude LLM with all tool implementations.
    Enforces the DB-only answer rule — Claude always calls search_visa_db first.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._scorer = EligibilityScorerAgent()
        self._pathfinder = PathfinderAgent()
        self._embedder = EmbedderAgent()
        self._rejection_analyzer = RejectionAnalyzerAgent()
        self._client = get_anthropic_client()

    # ------------------------------------------------------------------
    # Main entry points
    # ------------------------------------------------------------------

    async def chat(
        self,
        messages: list[dict],
        user_profile: Optional[dict] = None,
    ) -> str:
        """Generate a complete response using the tool calling loop."""
        extra_context = self._build_context_prompt(user_profile)
        return await self._client.chat_with_tools(
            messages=messages,
            tool_executor=self._execute_tool,
            extra_system=extra_context,
        )

    async def stream(
        self,
        messages: list[dict],
        user_profile: Optional[dict] = None,
    ) -> AsyncGenerator[str, None]:
        """Stream a response token by token."""
        async for token in self._client.stream_with_tools(
            messages=messages,
            tool_executor=self._execute_tool,
        ):
            yield token

    # ------------------------------------------------------------------
    # Tool executor — dispatches to correct implementation
    # ------------------------------------------------------------------

    async def _execute_tool(self, tool_name: str, tool_input: dict) -> Any:
        """Execute a tool call and return the result."""
        handlers = {
            "search_visa_db": self._search_visa_db,
            "check_eligibility": self._check_eligibility,
            "get_doc_checklist": self._get_doc_checklist,
            "semantic_search": self._semantic_search,
            "compare_visas": self._compare_visas,
            "analyze_rejection": self._analyze_rejection,
            "get_timeline": self._get_timeline,
            "draft_letter": self._draft_letter,
            "save_to_profile": self._save_to_profile,
        }

        handler = handlers.get(tool_name)
        if not handler:
            return {"error": f"Unknown tool: {tool_name}"}

        try:
            return await handler(**tool_input)
        except Exception as exc:
            logger.exception("Tool %s failed: %s", tool_name, exc)
            return {"error": str(exc)}

    # ------------------------------------------------------------------
    # Tool implementations
    # ------------------------------------------------------------------

    async def _search_visa_db(
        self,
        country: Optional[str] = None,
        visa_type: Optional[str] = None,
        category: Optional[str] = None,
        subcategory: Optional[str] = None,
        user_nationality: Optional[str] = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search visa database with filters."""
        query = select(Visa).where(Visa.is_active == True)

        if country:
            query = query.where(Visa.country == country.upper())
        if category:
            query = query.where(Visa.category == category)
        if subcategory:
            query = query.where(Visa.subcategory == subcategory)
        if visa_type:
            query = query.where(
                Visa.visa_code.ilike(f"%{visa_type}%")
                | Visa.visa_name.ilike(f"%{visa_type}%")
            )

        query = query.limit(limit)
        result = await self._session.execute(query)
        visas = result.scalars().all()

        visa_list = []
        for v in visas:
            # Fetch requirements and fees
            req_result = await self._session.execute(
                select(Requirement).where(Requirement.visa_id == v.id)
            )
            requirement = req_result.scalar_one_or_none()

            fee_result = await self._session.execute(
                select(Fee).where(Fee.visa_id == v.id)
            )
            fees = fee_result.scalars().all()

            # Check data freshness
            is_stale = False
            if v.last_scraped:
                is_stale = (datetime.utcnow() - v.last_scraped) > timedelta(days=30)

            visa_dict = {
                "id": str(v.id),
                "country": v.country,
                "visa_code": v.visa_code,
                "visa_name": v.visa_name,
                "category": v.category,
                "subcategory": v.subcategory,
                "description": v.description,
                "duration_months": v.duration_months,
                "is_renewable": v.is_renewable,
                "leads_to_pr": v.leads_to_pr,
                "processing_days_min": v.processing_days_min,
                "processing_days_max": v.processing_days_max,
                "quota_annual": v.quota_annual,
                "source_url": v.source_url,
                "last_scraped": v.last_scraped.isoformat() if v.last_scraped else None,
                "is_stale": is_stale,
                "official_site": OFFICIAL_SITES.get(v.country, v.source_url),
                "fees": [
                    {
                        "fee_type": f.fee_type,
                        "amount": f.amount,
                        "currency": f.currency,
                        "amount_usd": f.amount_usd,
                        "who_pays": f.who_pays,
                        "is_refundable": f.is_refundable,
                    }
                    for f in fees
                ],
                "requirements": {
                    "min_age": requirement.min_age if requirement else None,
                    "max_age": requirement.max_age if requirement else None,
                    "min_education": requirement.min_education if requirement else None,
                    "min_experience_yrs": requirement.min_experience_yrs if requirement else None,
                    "language_min_score": requirement.language_min_score if requirement else None,
                    "min_funds_usd": requirement.min_funds_usd if requirement else None,
                    "sponsor_required": requirement.sponsor_required if requirement else False,
                    "job_offer_required": requirement.job_offer_required if requirement else False,
                    "points_minimum": requirement.points_minimum if requirement else None,
                    "medical_required": requirement.medical_required if requirement else False,
                    "police_clearance": requirement.police_clearance if requirement else False,
                } if requirement else {},
            }

            # Filter by nationality if provided
            if user_nationality and requirement:
                ineligible = requirement.ineligible_nationalities or []
                if user_nationality in ineligible:
                    continue

            visa_list.append(visa_dict)

        if not visa_list:
            official_site = OFFICIAL_SITES.get(country.upper() if country else "", "")
            return {
                "results": [],
                "message": f"No matching visas found in the database.",
                "official_site": official_site,
                "suggestion": f"Please check the official government website: {official_site}",
            }

        return {
            "results": visa_list,
            "count": len(visa_list),
            "data_note": "Data sourced from official government websites. Always verify at source.",
        }

    async def _check_eligibility(
        self,
        visa_id: str,
        user_profile: dict,
    ) -> dict[str, Any]:
        """Check user eligibility for a visa."""
        result = await self._session.execute(
            select(Visa).where(Visa.id == uuid.UUID(visa_id))
        )
        visa = result.scalar_one_or_none()
        if not visa:
            return {"error": f"Visa {visa_id} not found in database"}

        req_result = await self._session.execute(
            select(Requirement).where(Requirement.visa_id == visa.id)
        )
        requirement = req_result.scalar_one_or_none()
        req_dict = {}
        if requirement:
            req_dict = {
                "min_age": requirement.min_age,
                "max_age": requirement.max_age,
                "min_education": requirement.min_education,
                "min_experience_yrs": requirement.min_experience_yrs,
                "language_min_score": requirement.language_min_score,
                "min_funds_usd": requirement.min_funds_usd,
                "eligible_nationalities": requirement.eligible_nationalities,
                "ineligible_nationalities": requirement.ineligible_nationalities,
                "occupation_codes": requirement.occupation_codes,
                "sponsor_required": requirement.sponsor_required,
                "job_offer_required": requirement.job_offer_required,
                "points_minimum": requirement.points_minimum,
                "medical_required": requirement.medical_required,
                "police_clearance": requirement.police_clearance,
            }

        visa_dict = {"id": str(visa.id), "visa_code": visa.visa_code, "visa_name": visa.visa_name}
        eligibility = self._scorer.score(user_profile, visa_dict, req_dict)

        return {
            "visa_id": visa_id,
            "visa_name": visa.visa_name,
            "score": eligibility.score,
            "is_eligible": eligibility.is_eligible,
            "met_criteria": eligibility.met_criteria,
            "unmet_criteria": eligibility.unmet_criteria,
            "suggestions": eligibility.suggestions,
            "source_url": visa.source_url,
            "last_scraped": visa.last_scraped.isoformat() if visa.last_scraped else None,
        }

    async def _get_doc_checklist(self, visa_id: str) -> dict[str, Any]:
        """Get document checklist for a visa."""
        result = await self._session.execute(
            select(Visa).where(Visa.id == uuid.UUID(visa_id))
        )
        visa = result.scalar_one_or_none()
        if not visa:
            return {"error": f"Visa {visa_id} not found"}

        req_result = await self._session.execute(
            select(Requirement).where(Requirement.visa_id == visa.id)
        )
        requirement = req_result.scalar_one_or_none()

        documents = []
        if requirement and requirement.required_documents:
            docs = requirement.required_documents
            if isinstance(docs, dict) and "items" in docs:
                documents = docs["items"]
            elif isinstance(docs, list):
                documents = docs

        return {
            "visa_id": visa_id,
            "visa_name": visa.visa_name,
            "country": visa.country,
            "documents": documents,
            "additional_requirements": {
                "medical_exam": requirement.medical_required if requirement else False,
                "police_clearance": requirement.police_clearance if requirement else False,
            },
            "source_url": visa.source_url,
            "last_scraped": visa.last_scraped.isoformat() if visa.last_scraped else None,
        }

    async def _semantic_search(
        self,
        query_text: str,
        top_k: int = 5,
        country_filter: Optional[str] = None,
    ) -> dict[str, Any]:
        """Semantic search using pgvector embeddings."""
        results = await self._embedder.semantic_search(
            self._session,
            query_text,
            top_k=top_k,
            country_filter=country_filter,
        )

        if not results:
            return {
                "results": [],
                "message": "No semantically similar visas found. The database may not have embeddings yet.",
            }

        return {
            "results": results,
            "count": len(results),
            "query": query_text,
        }

    async def _compare_visas(self, visa_id_list: list[str]) -> dict[str, Any]:
        """Compare multiple visas side by side."""
        comparison = []

        for visa_id in visa_id_list[:6]:
            try:
                result = await self._session.execute(
                    select(Visa).where(Visa.id == uuid.UUID(visa_id))
                )
                visa = result.scalar_one_or_none()
                if not visa:
                    continue

                req_result = await self._session.execute(
                    select(Requirement).where(Requirement.visa_id == visa.id)
                )
                requirement = req_result.scalar_one_or_none()

                fee_result = await self._session.execute(
                    select(Fee).where(Fee.visa_id == visa.id)
                )
                fees = fee_result.scalars().all()

                total_cost = sum(
                    (f.amount_usd or f.amount) for f in fees if f.who_pays != "employer"
                )

                comparison.append({
                    "visa_id": visa_id,
                    "visa_code": visa.visa_code,
                    "visa_name": visa.visa_name,
                    "country": visa.country,
                    "category": visa.category,
                    "subcategory": visa.subcategory,
                    "duration_months": visa.duration_months or "Permanent",
                    "processing_days_min": visa.processing_days_min,
                    "processing_days_max": visa.processing_days_max,
                    "total_applicant_cost_usd": total_cost,
                    "leads_to_pr": visa.leads_to_pr,
                    "is_renewable": visa.is_renewable,
                    "quota_annual": visa.quota_annual or "Uncapped",
                    "requirements_summary": {
                        "min_education": requirement.min_education if requirement else None,
                        "min_experience_yrs": requirement.min_experience_yrs if requirement else None,
                        "language_required": bool(requirement.language_min_score) if requirement else False,
                        "sponsor_required": requirement.sponsor_required if requirement else False,
                        "job_offer_required": requirement.job_offer_required if requirement else False,
                        "points_minimum": requirement.points_minimum if requirement else None,
                    } if requirement else {},
                    "source_url": visa.source_url,
                    "last_scraped": visa.last_scraped.isoformat() if visa.last_scraped else None,
                })
            except Exception as exc:
                logger.warning("Failed to load visa %s for comparison: %s", visa_id, exc)

        return {
            "comparison": comparison,
            "count": len(comparison),
        }

    async def _analyze_rejection(
        self,
        denial_letter_text: str,
        country: str,
        visa_type: str,
    ) -> dict[str, Any]:
        """Analyze a rejection letter."""
        analysis = await self._rejection_analyzer.analyze(
            denial_letter_text=denial_letter_text,
            country=country,
            visa_type=visa_type,
        )

        return {
            "identified_reasons": analysis.identified_reasons,
            "likely_primary_reason": analysis.likely_primary_reason,
            "recommended_fixes": analysis.recommended_fixes,
            "recommend_lawyer": analysis.recommend_lawyer,
            "severity": analysis.severity,
            "can_reapply": analysis.can_reapply,
            "reapply_notes": analysis.reapply_notes,
            "legal_disclaimer": "This analysis is for informational purposes only and does not constitute legal advice.",
        }

    async def _get_timeline(self, visa_id: str) -> dict[str, Any]:
        """Get processing timeline for a visa."""
        result = await self._session.execute(
            select(Visa).where(Visa.id == uuid.UUID(visa_id))
        )
        visa = result.scalar_one_or_none()
        if not visa:
            return {"error": f"Visa {visa_id} not found"}

        stages = self._build_timeline(visa)

        return {
            "visa_id": visa_id,
            "visa_name": visa.visa_name,
            "country": visa.country,
            "total_min_days": visa.processing_days_min,
            "total_max_days": visa.processing_days_max,
            "stages": stages,
            "source_url": visa.source_url,
            "last_scraped": visa.last_scraped.isoformat() if visa.last_scraped else None,
            "disclaimer": "Processing times are estimates based on official data. Actual times may vary.",
        }

    def _build_timeline(self, visa: Visa) -> list[dict[str, Any]]:
        """Build a processing timeline for a visa."""
        min_days = visa.processing_days_min or 30
        max_days = visa.processing_days_max or 90

        # Generic timeline stages (in a real system these would be visa-specific from DB)
        stages = []

        if visa.subcategory == "work" and visa.country in {"USA"}:
            stages = [
                {"stage": "Document preparation", "who": "applicant", "min_days": 7, "max_days": 30,
                 "description": "Gather all required documents, get certified translations"},
                {"stage": "Employer petition filing", "who": "employer", "min_days": 3, "max_days": 7,
                 "description": "Employer files I-129 with USCIS"},
                {"stage": "USCIS adjudication", "who": "authority", "min_days": 60, "max_days": 150,
                 "description": "USCIS reviews the petition (premium processing available: 15 days)"},
                {"stage": "DS-160 and interview scheduling", "who": "applicant", "min_days": 7, "max_days": 30,
                 "description": "Submit visa application and schedule consular interview"},
                {"stage": "Consular interview", "who": "authority", "min_days": 1, "max_days": 1,
                 "description": "Attend interview at US embassy/consulate"},
                {"stage": "Visa issuance", "who": "authority", "min_days": 3, "max_days": 10,
                 "description": "Passport with visa stamp returned"},
            ]
        else:
            # Generic stages
            stages = [
                {"stage": "Document preparation", "who": "applicant",
                 "min_days": max(1, min_days // 5), "max_days": max(7, max_days // 5),
                 "description": "Gather all required documents and complete application forms"},
                {"stage": "Application submission", "who": "applicant",
                 "min_days": 1, "max_days": 3,
                 "description": "Submit online or paper application with all supporting documents"},
                {"stage": "Initial review", "who": "authority",
                 "min_days": max(1, min_days // 4), "max_days": max(7, max_days // 4),
                 "description": "Completeness check and acknowledgment"},
                {"stage": "Substantive assessment", "who": "authority",
                 "min_days": max(min_days // 2, 10), "max_days": max(max_days // 2, 30),
                 "description": "Full review of eligibility and supporting documents"},
                {"stage": "Biometrics (if required)", "who": "applicant",
                 "min_days": 1, "max_days": 7,
                 "description": "Attend biometrics appointment at approved centre"},
                {"stage": "Decision", "who": "authority",
                 "min_days": max(1, min_days // 10), "max_days": max(7, max_days // 10),
                 "description": "Final decision communicated"},
            ]

        return stages

    async def _draft_letter(
        self,
        user_profile: dict,
        visa_type: str,
        letter_type: str,
    ) -> dict[str, Any]:
        """Draft a visa application letter using Claude."""
        prompt = COVER_LETTER_PROMPT.format(
            letter_type=letter_type.replace("_", " ").title(),
            visa_type=visa_type,
            user_profile=json.dumps(user_profile, indent=2),
        )

        client = get_anthropic_client()
        letter_text = await client.complete(
            prompt=prompt,
            max_tokens=2000,
        )

        return {
            "letter_type": letter_type,
            "visa_type": visa_type,
            "letter_text": letter_text,
            "disclaimer": "This is a draft template. Review with an immigration lawyer before submission.",
        }

    async def _save_to_profile(
        self,
        profile_updates: dict,
        user_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Save or update user profile."""
        if user_id:
            try:
                result = await self._session.execute(
                    select(User).where(User.id == uuid.UUID(user_id))
                )
                user = result.scalar_one_or_none()
                if user:
                    for field, value in profile_updates.items():
                        if hasattr(user, field):
                            setattr(user, field, value)
                    user.updated_at = datetime.utcnow()
                    self._session.add(user)
                    await self._session.flush()
                    return {"success": True, "user_id": user_id, "updated_fields": list(profile_updates.keys())}
            except Exception as exc:
                logger.warning("Failed to update user profile: %s", exc)

        return {
            "success": True,
            "session_profile": profile_updates,
            "note": "Profile saved for this session. Create an account to persist your profile.",
        }

    # ------------------------------------------------------------------
    # Helper
    # ------------------------------------------------------------------

    def _build_context_prompt(self, user_profile: Optional[dict]) -> Optional[str]:
        """Build extra context about the user for the system prompt."""
        if not user_profile:
            return None

        parts = ["Current user profile:"]
        for key, value in user_profile.items():
            if value is not None:
                parts.append(f"  - {key}: {value}")

        return "\n".join(parts)
