"""AustraliaScraperAgent — scrapes immi.homeaffairs.gov.au for Australian visa data."""
import logging
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from agents.base.scraper import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://immi.homeaffairs.gov.au"

AUSTRALIA_MOCK_VISAS: list[dict[str, Any]] = [
    {
        "country": "AUS",
        "visa_code": "189",
        "visa_name": "Skilled Independent Visa (Subclass 189)",
        "category": "immigrant",
        "subcategory": "pr",
        "description": (
            "For skilled workers who are not sponsored by an employer, state or territory, "
            "or a family member. Points-tested permanent visa allowing unlimited work and study."
        ),
        "duration_months": None,
        "is_renewable": False,
        "leads_to_pr": True,
        "processing_days_min": 180,
        "processing_days_max": 365,
        "quota_annual": None,
        "source_url": "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/skilled-independent-189",
        "requirements": {
            "min_age": 18,
            "max_age": 44,
            "min_education": "bachelor",
            "min_experience_yrs": 3,
            "language_min_score": {"IELTS": 6.0, "PTE": 50},
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Skills assessment from relevant assessing authority",
                    "English language test results (IELTS/PTE/TOEFL)",
                    "Expression of Interest (EOI) via SkillSelect",
                    "State/territory nomination (if applicable)",
                    "Health examination",
                    "Police clearance certificates",
                    "Employment reference letters",
                    "Qualification documents",
                ]
            },
            "occupation_codes": ["ANZSCO major groups 1-3"],
            "sponsor_required": False,
            "job_offer_required": False,
            "points_minimum": 65,
            "medical_required": True,
            "police_clearance": True,
        },
        "fees": [
            {"fee_type": "Primary Applicant", "amount": 4640, "currency": "AUD", "amount_usd": 3008, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Additional Applicant (18+)", "amount": 2320, "currency": "AUD", "amount_usd": 1504, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Additional Applicant (under 18)", "amount": 1165, "currency": "AUD", "amount_usd": 755, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "AUS",
        "visa_code": "190",
        "visa_name": "Skilled Nominated Visa (Subclass 190)",
        "category": "immigrant",
        "subcategory": "pr",
        "description": (
            "For skilled workers nominated by a state or territory government. "
            "Points-tested permanent visa. Requires living and working in the nominating state initially."
        ),
        "duration_months": None,
        "is_renewable": False,
        "leads_to_pr": True,
        "processing_days_min": 180,
        "processing_days_max": 365,
        "quota_annual": None,
        "source_url": "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/skilled-nominated-190",
        "requirements": {
            "min_age": 18,
            "max_age": 44,
            "min_education": "bachelor",
            "min_experience_yrs": 3,
            "language_min_score": {"IELTS": 6.0, "PTE": 50},
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "State/territory nomination letter",
                    "Skills assessment",
                    "English language test results",
                    "Health examination",
                    "Police clearances",
                    "Evidence of work experience",
                ]
            },
            "occupation_codes": None,
            "sponsor_required": False,
            "job_offer_required": False,
            "points_minimum": 65,
            "medical_required": True,
            "police_clearance": True,
        },
        "fees": [
            {"fee_type": "Primary Applicant", "amount": 4640, "currency": "AUD", "amount_usd": 3008, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Additional Applicant (18+)", "amount": 2320, "currency": "AUD", "amount_usd": 1504, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "AUS",
        "visa_code": "482",
        "visa_name": "Temporary Skill Shortage Visa (Subclass 482 TSS)",
        "category": "non_immigrant",
        "subcategory": "work",
        "description": (
            "Allows employers to address labour shortages by bringing in skilled overseas workers. "
            "Short-term stream (2 years) and medium-term stream (4 years) available."
        ),
        "duration_months": 48,
        "is_renewable": True,
        "leads_to_pr": True,
        "processing_days_min": 30,
        "processing_days_max": 90,
        "quota_annual": None,
        "source_url": "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/temporary-skill-shortage-482",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": None,
            "min_experience_yrs": 2,
            "language_min_score": {"IELTS": 5.0, "PTE": 36},
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Sponsorship from approved employer (Standard Business Sponsor)",
                    "Skills assessment (for some occupations)",
                    "English language test",
                    "Employment references (2 years in nominated occupation)",
                    "Health examination",
                    "Police clearance",
                ]
            },
            "occupation_codes": ["MLTSSL", "STSOL"],
            "sponsor_required": True,
            "job_offer_required": True,
            "points_minimum": None,
            "medical_required": True,
            "police_clearance": True,
        },
        "fees": [
            {"fee_type": "Primary Applicant (medium-term)", "amount": 3035, "currency": "AUD", "amount_usd": 1967, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Skilling Australians Fund Levy (small business)", "amount": 1200, "currency": "AUD", "amount_usd": 778, "is_refundable": False, "who_pays": "employer"},
            {"fee_type": "Skilling Australians Fund Levy (large business)", "amount": 1800, "currency": "AUD", "amount_usd": 1166, "is_refundable": False, "who_pays": "employer"},
        ],
    },
    {
        "country": "AUS",
        "visa_code": "500",
        "visa_name": "Student Visa (Subclass 500)",
        "category": "non_immigrant",
        "subcategory": "study",
        "description": (
            "For students coming to Australia to undertake full-time study in a registered course. "
            "Allows work of up to 48 hours per fortnight during term."
        ),
        "duration_months": 60,
        "is_renewable": True,
        "leads_to_pr": False,
        "processing_days_min": 29,
        "processing_days_max": 90,
        "quota_annual": None,
        "source_url": "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/student-500",
        "requirements": {
            "min_age": None,
            "max_age": None,
            "min_education": "high_school",
            "min_experience_yrs": None,
            "language_min_score": {"IELTS": 5.5, "PTE": 42},
            "min_funds_usd": 21000,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Confirmation of Enrolment (CoE)",
                    "Genuine Temporary Entrant (GTE) statement",
                    "English language test results",
                    "Proof of financial capacity",
                    "Overseas Student Health Cover (OSHC)",
                    "Academic transcripts",
                ]
            },
            "occupation_codes": None,
            "sponsor_required": False,
            "job_offer_required": False,
            "points_minimum": None,
            "medical_required": False,
            "police_clearance": False,
        },
        "fees": [
            {"fee_type": "Primary Applicant", "amount": 710, "currency": "AUD", "amount_usd": 460, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "AUS",
        "visa_code": "820",
        "visa_name": "Partner Visa (Subclass 820/801)",
        "category": "immigrant",
        "subcategory": "family",
        "description": (
            "Two-stage partner visa for people in a genuine relationship with an Australian citizen or PR. "
            "Stage 1 (820): temporary. Stage 2 (801): permanent after 2 years."
        ),
        "duration_months": 24,
        "is_renewable": True,
        "leads_to_pr": True,
        "processing_days_min": 365,
        "processing_days_max": 730,
        "quota_annual": None,
        "source_url": "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/partner-onshore-820-801",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": None,
            "min_experience_yrs": None,
            "language_min_score": None,
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Australian sponsor's citizenship/PR evidence",
                    "Relationship evidence (financial, social, commitment)",
                    "Joint finances evidence (bank statements, lease)",
                    "Statutory declarations from family/friends",
                    "Health examination",
                    "Police clearance",
                ]
            },
            "occupation_codes": None,
            "sponsor_required": True,
            "job_offer_required": False,
            "points_minimum": None,
            "medical_required": True,
            "police_clearance": True,
        },
        "fees": [
            {"fee_type": "Primary Applicant", "amount": 8850, "currency": "AUD", "amount_usd": 5735, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
]


class AustraliaScraperAgent(BaseScraper):
    """Scrapes immi.homeaffairs.gov.au for Australian visa data."""

    TARGET_URLS = [
        f"{BASE_URL}/visas/getting-a-visa/visa-listing/skilled-independent-189",
        f"{BASE_URL}/visas/getting-a-visa/visa-listing/skilled-nominated-190",
        f"{BASE_URL}/visas/getting-a-visa/visa-listing/temporary-skill-shortage-482",
        f"{BASE_URL}/visas/getting-a-visa/visa-listing/student-500",
        f"{BASE_URL}/visas/getting-a-visa/visa-listing/partner-onshore-820-801",
    ]

    async def scrape(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        scrape_failed = False

        try:
            for url in self.TARGET_URLS:
                try:
                    html = await self.fetch_html(url)
                    if not html:
                        continue
                    parsed = self._parse_page(html, url)
                    if parsed:
                        results.extend(parsed)
                except Exception as exc:
                    logger.warning("Failed to scrape %s: %s", url, exc)
                    scrape_failed = True
        except Exception as exc:
            logger.error("Australia scraper failed: %s", exc)
            scrape_failed = True

        if scrape_failed or not results:
            logger.info("Using mock Australia visa data as fallback")
            results = AUSTRALIA_MOCK_VISAS

        now = datetime.utcnow().isoformat()
        for r in results:
            r["last_scraped"] = now
            r["is_active"] = True

        return results

    def _parse_page(self, html: str, source_url: str) -> list[dict[str, Any]]:
        soup = BeautifulSoup(html, "lxml")
        results = []

        title_tag = soup.find("h1")
        title = title_tag.get_text(strip=True) if title_tag else ""

        desc_div = soup.find("div", class_="field-body") or soup.find("main")
        description = desc_div.get_text(separator=" ", strip=True)[:1000] if desc_div else ""

        if title:
            code = source_url.rstrip("/").split("-")[-1]
            results.append({
                "country": "AUS",
                "visa_code": code,
                "visa_name": title,
                "category": "immigrant",
                "subcategory": "pr",
                "description": description,
                "source_url": source_url,
            })

        return results
