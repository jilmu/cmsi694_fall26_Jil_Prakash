"""CanadaScraperAgent — scrapes ircc.canada.ca for Canadian immigration data."""
import logging
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from agents.base.scraper import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://www.canada.ca/en/immigration-refugees-citizenship"

CANADA_MOCK_VISAS: list[dict[str, Any]] = [
    {
        "country": "CAN",
        "visa_code": "EE-CEC",
        "visa_name": "Express Entry — Canadian Experience Class",
        "category": "immigrant",
        "subcategory": "pr",
        "description": (
            "For skilled workers who have Canadian work experience and want to become "
            "permanent residents. Requires at least 1 year of skilled work experience in Canada."
        ),
        "duration_months": None,
        "is_renewable": False,
        "leads_to_pr": True,
        "processing_days_min": 180,
        "processing_days_max": 180,
        "quota_annual": None,
        "source_url": "https://www.canada.ca/en/immigration-refugees-citizenship/services/immigrate-canada/express-entry/eligibility/canadian-experience-class.html",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": "bachelor",
            "min_experience_yrs": 1,
            "language_min_score": {"IELTS": 7.0, "CELPIP": 7},
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Language test results (IELTS/CELPIP/TEF)",
                    "Educational Credential Assessment (ECA) if foreign-educated",
                    "Canadian work permit or work authorization proof",
                    "T4 slips and pay stubs",
                    "Reference letters from Canadian employers",
                    "Police certificate",
                    "Medical exam",
                    "IRCC profile photos",
                ]
            },
            "occupation_codes": ["NOC 0", "NOC A", "NOC B"],
            "sponsor_required": False,
            "job_offer_required": False,
            "points_minimum": 67,
            "medical_required": True,
            "police_clearance": True,
        },
        "fees": [
            {"fee_type": "Right of Permanent Residence Fee", "amount": 515, "currency": "CAD", "amount_usd": 380, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Principal Applicant Processing Fee", "amount": 850, "currency": "CAD", "amount_usd": 628, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Biometrics", "amount": 85, "currency": "CAD", "amount_usd": 63, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "CAN",
        "visa_code": "EE-FSW",
        "visa_name": "Express Entry — Federal Skilled Worker Program",
        "category": "immigrant",
        "subcategory": "pr",
        "description": (
            "For skilled workers with foreign work experience who want to immigrate to Canada permanently. "
            "Points-based system assessing age, education, language, experience, and adaptability."
        ),
        "duration_months": None,
        "is_renewable": False,
        "leads_to_pr": True,
        "processing_days_min": 180,
        "processing_days_max": 180,
        "quota_annual": None,
        "source_url": "https://www.canada.ca/en/immigration-refugees-citizenship/services/immigrate-canada/express-entry/eligibility/federal-skilled-workers.html",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": "bachelor",
            "min_experience_yrs": 1,
            "language_min_score": {"IELTS": 6.0},
            "min_funds_usd": 13310,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Language test results (IELTS/TEF)",
                    "Educational Credential Assessment (ECA)",
                    "Work experience proof (reference letters, pay stubs)",
                    "Proof of settlement funds",
                    "Police certificate",
                    "Medical exam",
                ]
            },
            "occupation_codes": ["NOC 0", "NOC A", "NOC B"],
            "sponsor_required": False,
            "job_offer_required": False,
            "points_minimum": 67,
            "medical_required": True,
            "police_clearance": True,
        },
        "fees": [
            {"fee_type": "Right of Permanent Residence Fee", "amount": 515, "currency": "CAD", "amount_usd": 380, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Principal Applicant Processing Fee", "amount": 850, "currency": "CAD", "amount_usd": 628, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Biometrics", "amount": 85, "currency": "CAD", "amount_usd": 63, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "CAN",
        "visa_code": "SWP",
        "visa_name": "Temporary Foreign Worker Program — LMIA Work Permit",
        "category": "non_immigrant",
        "subcategory": "work",
        "description": (
            "Allows Canadian employers to hire foreign workers when no qualified Canadian workers are available. "
            "Requires a Labour Market Impact Assessment (LMIA) from the employer."
        ),
        "duration_months": 24,
        "is_renewable": True,
        "leads_to_pr": True,
        "processing_days_min": 60,
        "processing_days_max": 120,
        "quota_annual": None,
        "source_url": "https://www.canada.ca/en/immigration-refugees-citizenship/services/work-canada/permit/temporary/work-permit.html",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": "diploma",
            "min_experience_yrs": 1,
            "language_min_score": {"IELTS": 5.0},
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "LMIA approval letter from employer",
                    "Job offer letter",
                    "Educational credentials",
                    "Work experience proof",
                    "Biometrics",
                    "Medical exam (if applicable)",
                ]
            },
            "occupation_codes": None,
            "sponsor_required": True,
            "job_offer_required": True,
            "points_minimum": None,
            "medical_required": False,
            "police_clearance": False,
        },
        "fees": [
            {"fee_type": "Work Permit Application", "amount": 155, "currency": "CAD", "amount_usd": 114, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Biometrics", "amount": 85, "currency": "CAD", "amount_usd": 63, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "LMIA Processing Fee (employer)", "amount": 1000, "currency": "CAD", "amount_usd": 738, "is_refundable": False, "who_pays": "employer"},
        ],
    },
    {
        "country": "CAN",
        "visa_code": "CSP",
        "visa_name": "Canadian Student Permit",
        "category": "non_immigrant",
        "subcategory": "study",
        "description": (
            "Required for most international students studying in Canada for programs longer than 6 months. "
            "Allows part-time work on campus and under certain conditions off campus."
        ),
        "duration_months": 48,
        "is_renewable": True,
        "leads_to_pr": False,
        "processing_days_min": 30,
        "processing_days_max": 90,
        "quota_annual": None,
        "source_url": "https://www.canada.ca/en/immigration-refugees-citizenship/services/study-canada/study-permit.html",
        "requirements": {
            "min_age": 16,
            "max_age": None,
            "min_education": "high_school",
            "min_experience_yrs": None,
            "language_min_score": {"IELTS": 5.5},
            "min_funds_usd": 10000,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Acceptance letter from Designated Learning Institution (DLI)",
                    "Proof of financial support (CAD 10,000/year + tuition)",
                    "Language test results",
                    "Statement of purpose",
                    "Biometrics",
                    "Upfront medical exam (some countries)",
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
            {"fee_type": "Study Permit Application", "amount": 150, "currency": "CAD", "amount_usd": 111, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Biometrics", "amount": 85, "currency": "CAD", "amount_usd": 63, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
]


class CanadaScraperAgent(BaseScraper):
    """Scrapes ircc.canada.ca for Canadian visa/immigration data."""

    TARGET_URLS = [
        f"{BASE_URL}/services/immigrate-canada/express-entry.html",
        f"{BASE_URL}/services/work-canada/permit/temporary/work-permit.html",
        f"{BASE_URL}/services/study-canada/study-permit.html",
    ]

    async def scrape(self) -> list[dict[str, Any]]:
        """Scrape Canadian immigration data. Falls back to mock on failure."""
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
            logger.error("Canada scraper failed: %s", exc)
            scrape_failed = True

        if scrape_failed or not results:
            logger.info("Using mock Canada visa data as fallback")
            results = CANADA_MOCK_VISAS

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

        desc_div = soup.find("div", class_="mwsgeneric-base-html") or soup.find("main")
        description = desc_div.get_text(separator=" ", strip=True)[:1000] if desc_div else ""

        if title:
            results.append({
                "country": "CAN",
                "visa_code": self._url_to_code(source_url),
                "visa_name": title,
                "category": "immigrant" if "immigrate" in source_url else "non_immigrant",
                "subcategory": "study" if "study" in source_url else "work",
                "description": description,
                "source_url": source_url,
            })

        return results

    def _url_to_code(self, url: str) -> str:
        if "express-entry" in url:
            return "EE"
        if "work-permit" in url:
            return "WP"
        if "study-permit" in url:
            return "SP"
        return "CA"
