"""SchemaNormalizerAgent: maps raw scraped dicts to VisaRecord (DB model) format."""
import logging
import uuid
from datetime import datetime
from typing import Any, Optional

from database.models import EducationLevel, VisaCategory, VisaSubcategory

logger = logging.getLogger(__name__)

# Education level normalization map
EDUCATION_MAP: dict[str, EducationLevel] = {
    "phd": EducationLevel.phd,
    "doctorate": EducationLevel.phd,
    "doctoral": EducationLevel.phd,
    "master": EducationLevel.master,
    "masters": EducationLevel.master,
    "mba": EducationLevel.master,
    "postgraduate": EducationLevel.master,
    "bachelor": EducationLevel.bachelor,
    "bachelors": EducationLevel.bachelor,
    "degree": EducationLevel.bachelor,
    "undergraduate": EducationLevel.bachelor,
    "diploma": EducationLevel.diploma,
    "certificate": EducationLevel.diploma,
    "college": EducationLevel.diploma,
    "high_school": EducationLevel.high_school,
    "high school": EducationLevel.high_school,
    "secondary": EducationLevel.high_school,
    "none": EducationLevel.none,
}

# Category normalization
CATEGORY_MAP: dict[str, VisaCategory] = {
    "immigrant": VisaCategory.immigrant,
    "immigration": VisaCategory.immigrant,
    "permanent": VisaCategory.immigrant,
    "pr": VisaCategory.immigrant,
    "non_immigrant": VisaCategory.non_immigrant,
    "nonimmigrant": VisaCategory.non_immigrant,
    "temporary": VisaCategory.non_immigrant,
    "non-immigrant": VisaCategory.non_immigrant,
}

# Subcategory normalization
SUBCATEGORY_MAP: dict[str, VisaSubcategory] = {
    "work": VisaSubcategory.work,
    "employment": VisaSubcategory.work,
    "skilled": VisaSubcategory.work,
    "business": VisaSubcategory.work,
    "study": VisaSubcategory.study,
    "student": VisaSubcategory.study,
    "education": VisaSubcategory.study,
    "tourist": VisaSubcategory.tourist,
    "tourism": VisaSubcategory.tourist,
    "visitor": VisaSubcategory.tourist,
    "travel": VisaSubcategory.tourist,
    "pr": VisaSubcategory.pr,
    "permanent": VisaSubcategory.pr,
    "residence": VisaSubcategory.pr,
    "family": VisaSubcategory.family,
    "spouse": VisaSubcategory.family,
    "partner": VisaSubcategory.family,
    "dependent": VisaSubcategory.family,
    "nomad": VisaSubcategory.nomad,
    "digital": VisaSubcategory.nomad,
    "remote": VisaSubcategory.nomad,
    "freelance": VisaSubcategory.nomad,
    "transit": VisaSubcategory.transit,
}


class SchemaNormalizerAgent:
    """
    Maps raw scraped visa dictionaries to normalized database-ready format.
    Handles type coercion, enum normalization, and data validation.
    """

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Normalize a raw scraped visa dict into DB-ready format."""
        normalized = {}

        # Required fields
        normalized["country"] = str(raw.get("country", "")).upper()[:3]
        normalized["visa_code"] = str(raw.get("visa_code", ""))[:50]
        normalized["visa_name"] = str(raw.get("visa_name", ""))[:500]

        # Category
        raw_cat = str(raw.get("category", "non_immigrant")).lower()
        normalized["category"] = self._normalize_category(raw_cat)

        # Subcategory
        raw_sub = str(raw.get("subcategory", "work")).lower()
        normalized["subcategory"] = self._normalize_subcategory(raw_sub)

        # Optional text fields
        normalized["description"] = raw.get("description")
        normalized["source_url"] = raw.get("source_url")

        # Integer fields
        normalized["duration_months"] = self._safe_int(raw.get("duration_months"))
        normalized["processing_days_min"] = self._safe_int(raw.get("processing_days_min"))
        normalized["processing_days_max"] = self._safe_int(raw.get("processing_days_max"))
        normalized["quota_annual"] = self._safe_int(raw.get("quota_annual"))

        # Boolean fields
        normalized["is_renewable"] = bool(raw.get("is_renewable", False))
        normalized["leads_to_pr"] = bool(raw.get("leads_to_pr", False))
        normalized["is_active"] = bool(raw.get("is_active", True))

        # Timestamps
        raw_scraped = raw.get("last_scraped")
        if isinstance(raw_scraped, str):
            try:
                normalized["last_scraped"] = datetime.fromisoformat(raw_scraped)
            except ValueError:
                normalized["last_scraped"] = datetime.utcnow()
        elif isinstance(raw_scraped, datetime):
            normalized["last_scraped"] = raw_scraped
        else:
            normalized["last_scraped"] = datetime.utcnow()

        # Nested requirements
        normalized["requirements"] = self._normalize_requirements(raw.get("requirements", {}))

        # Nested fees
        normalized["fees"] = self._normalize_fees(raw.get("fees", []))

        return normalized

    def normalize_many(self, raw_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Normalize a list of raw visa dicts."""
        normalized = []
        for raw in raw_list:
            try:
                normalized.append(self.normalize(raw))
            except Exception as exc:
                logger.warning("Failed to normalize visa record: %s — %s", raw.get("visa_code"), exc)
        return normalized

    def _normalize_requirements(self, req: Any) -> dict[str, Any]:
        """Normalize requirements dict."""
        if not req or not isinstance(req, dict):
            return {}

        normalized: dict[str, Any] = {}

        normalized["min_age"] = self._safe_int(req.get("min_age"))
        normalized["max_age"] = self._safe_int(req.get("max_age"))
        normalized["min_experience_yrs"] = self._safe_int(req.get("min_experience_yrs"))
        normalized["min_funds_usd"] = self._safe_float(req.get("min_funds_usd"))
        normalized["points_minimum"] = self._safe_int(req.get("points_minimum"))

        # Education
        raw_edu = req.get("min_education")
        if raw_edu:
            normalized["min_education"] = self._normalize_education(str(raw_edu).lower())

        # Language scores
        lang_scores = req.get("language_min_score")
        if isinstance(lang_scores, dict):
            normalized["language_min_score"] = lang_scores

        # Arrays
        for field in ["eligible_nationalities", "ineligible_nationalities", "occupation_codes"]:
            val = req.get(field)
            if isinstance(val, list):
                normalized[field] = val

        # Documents
        req_docs = req.get("required_documents")
        if isinstance(req_docs, dict):
            normalized["required_documents"] = req_docs
        elif isinstance(req_docs, list):
            normalized["required_documents"] = {"items": req_docs}

        # Booleans
        for field in ["sponsor_required", "job_offer_required", "medical_required", "police_clearance"]:
            normalized[field] = bool(req.get(field, False))

        return normalized

    def _normalize_fees(self, fees: Any) -> list[dict[str, Any]]:
        """Normalize fees list."""
        if not fees or not isinstance(fees, list):
            return []

        normalized = []
        for fee in fees:
            if not isinstance(fee, dict):
                continue
            normalized.append({
                "fee_type": str(fee.get("fee_type", "Application Fee"))[:100],
                "amount": self._safe_float(fee.get("amount")) or 0.0,
                "currency": str(fee.get("currency", "USD"))[:3].upper(),
                "amount_usd": self._safe_float(fee.get("amount_usd")),
                "is_refundable": bool(fee.get("is_refundable", False)),
                "who_pays": fee.get("who_pays", "applicant"),
                "notes": fee.get("notes"),
                "effective_date": fee.get("effective_date"),
                "source_url": fee.get("source_url"),
            })
        return normalized

    def _normalize_category(self, raw: str) -> VisaCategory:
        for key, val in CATEGORY_MAP.items():
            if key in raw:
                return val
        return VisaCategory.non_immigrant

    def _normalize_subcategory(self, raw: str) -> VisaSubcategory:
        for key, val in SUBCATEGORY_MAP.items():
            if key in raw:
                return val
        return VisaSubcategory.work

    def _normalize_education(self, raw: str) -> Optional[EducationLevel]:
        for key, val in EDUCATION_MAP.items():
            if key in raw:
                return val
        return None

    def _safe_int(self, val: Any) -> Optional[int]:
        if val is None:
            return None
        try:
            return int(str(val).replace(",", "").strip())
        except (ValueError, TypeError):
            return None

    def _safe_float(self, val: Any) -> Optional[float]:
        if val is None:
            return None
        try:
            return float(str(val).replace(",", "").replace("$", "").replace("£", "").strip())
        except (ValueError, TypeError):
            return None
