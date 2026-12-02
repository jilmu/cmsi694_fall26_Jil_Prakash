"""UKScraperAgent — scrapes gov.uk/visas-immigration for UK visa data."""
import logging
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from agents.base.scraper import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://www.gov.uk"

UK_MOCK_VISAS: list[dict[str, Any]] = [
    {
        "country": "GBR",
        "visa_code": "SW",
        "visa_name": "Skilled Worker Visa",
        "category": "non_immigrant",
        "subcategory": "work",
        "description": (
            "For workers coming to the UK to do an eligible job with a licensed sponsor. "
            "Replaced the Tier 2 (General) work visa. Requires a job offer from an approved employer."
        ),
        "duration_months": 60,
        "is_renewable": True,
        "leads_to_pr": True,
        "processing_days_min": 3,
        "processing_days_max": 56,
        "quota_annual": None,
        "source_url": "https://www.gov.uk/skilled-worker-visa",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": None,
            "min_experience_yrs": 0,
            "language_min_score": {"IELTS": 4.0, "B1": 4.0},
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport or travel document",
                    "Certificate of Sponsorship (CoS) reference number",
                    "Proof of English language ability",
                    "Bank statement (if needed for maintenance)",
                    "Criminal record certificate (if required by role)",
                    "Tuberculosis test results (if from listed country)",
                    "ATAS certificate (if PhD-level job in sensitive subject)",
                ]
            },
            "occupation_codes": None,
            "sponsor_required": True,
            "job_offer_required": True,
            "points_minimum": 70,
            "medical_required": False,
            "police_clearance": False,
        },
        "fees": [
            {"fee_type": "Visa Application Fee (up to 3 years)", "amount": 827, "currency": "GBP", "amount_usd": 1041, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Visa Application Fee (over 3 years)", "amount": 1636, "currency": "GBP", "amount_usd": 2059, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Immigration Health Surcharge (per year)", "amount": 1035, "currency": "GBP", "amount_usd": 1303, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Sponsor Licence Fee (medium/large employer)", "amount": 1476, "currency": "GBP", "amount_usd": 1858, "is_refundable": False, "who_pays": "employer"},
        ],
    },
    {
        "country": "GBR",
        "visa_code": "GTV",
        "visa_name": "Global Talent Visa",
        "category": "non_immigrant",
        "subcategory": "work",
        "description": (
            "For leaders or potential leaders in academia, research, arts, culture, or digital technology. "
            "No job offer required. Endorsed by a UK Home Office-approved body."
        ),
        "duration_months": 60,
        "is_renewable": True,
        "leads_to_pr": True,
        "processing_days_min": 5,
        "processing_days_max": 28,
        "quota_annual": None,
        "source_url": "https://www.gov.uk/global-talent",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": None,
            "min_experience_yrs": 0,
            "language_min_score": None,
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Endorsement from approved endorsing body (e.g. Tech Nation, Royal Society)",
                    "Evidence of exceptional talent or promise",
                    "Two referee letters",
                    "CV",
                    "Published work or portfolio (where applicable)",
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
            {"fee_type": "Endorsement Application", "amount": 456, "currency": "GBP", "amount_usd": 574, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Visa Application", "amount": 167, "currency": "GBP", "amount_usd": 210, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Immigration Health Surcharge (per year)", "amount": 1035, "currency": "GBP", "amount_usd": 1303, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "GBR",
        "visa_code": "GRV",
        "visa_name": "Graduate Route Visa",
        "category": "non_immigrant",
        "subcategory": "work",
        "description": (
            "Allows international students who have completed a UK degree to work or look for work "
            "in the UK for up to 2 years (3 years for PhD graduates). No sponsor required."
        ),
        "duration_months": 24,
        "is_renewable": False,
        "leads_to_pr": False,
        "processing_days_min": 5,
        "processing_days_max": 28,
        "quota_annual": None,
        "source_url": "https://www.gov.uk/graduate-visa",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": "bachelor",
            "min_experience_yrs": None,
            "language_min_score": None,
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Proof of completion of UK degree (transcript/certificate)",
                    "Proof of Student visa held for required period",
                    "Biometric Residence Permit (BRP)",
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
            {"fee_type": "Visa Application", "amount": 822, "currency": "GBP", "amount_usd": 1035, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Immigration Health Surcharge (2 years)", "amount": 2070, "currency": "GBP", "amount_usd": 2606, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "GBR",
        "visa_code": "ILR",
        "visa_name": "Indefinite Leave to Remain (ILR)",
        "category": "immigrant",
        "subcategory": "pr",
        "description": (
            "Permanent residence status in the UK. Allows indefinite stay and work in the UK. "
            "Typically requires 5 years of lawful residence (3 for some categories)."
        ),
        "duration_months": None,
        "is_renewable": False,
        "leads_to_pr": True,
        "processing_days_min": 5,
        "processing_days_max": 10,
        "quota_annual": None,
        "source_url": "https://www.gov.uk/indefinite-leave-to-remain",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": None,
            "min_experience_yrs": None,
            "language_min_score": {"IELTS": 5.5, "B1": 5.5},
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "Current Biometric Residence Permit (BRP)",
                    "Evidence of 5 years' lawful residence",
                    "English language qualification (B1 level)",
                    "Life in the UK test pass certificate",
                    "Absence record (max 180 days/year)",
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
            {"fee_type": "ILR Application", "amount": 2885, "currency": "GBP", "amount_usd": 3633, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
]


class UKScraperAgent(BaseScraper):
    """Scrapes gov.uk/visas-immigration for UK visa data."""

    TARGET_URLS = [
        f"{BASE_URL}/skilled-worker-visa",
        f"{BASE_URL}/global-talent",
        f"{BASE_URL}/graduate-visa",
        f"{BASE_URL}/indefinite-leave-to-remain",
    ]

    async def scrape(self) -> list[dict[str, Any]]:
        """Scrape UK visa data. Falls back to mock on failure."""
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
            logger.error("UK scraper failed: %s", exc)
            scrape_failed = True

        if scrape_failed or not results:
            logger.info("Using mock UK visa data as fallback")
            results = UK_MOCK_VISAS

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

        desc_div = soup.find("div", class_="govuk-govspeak") or soup.find("main")
        description = desc_div.get_text(separator=" ", strip=True)[:1000] if desc_div else ""

        if title:
            results.append({
                "country": "GBR",
                "visa_code": self._url_to_code(source_url),
                "visa_name": title,
                "category": "non_immigrant",
                "subcategory": "work",
                "description": description,
                "source_url": source_url,
            })

        return results

    def _url_to_code(self, url: str) -> str:
        slug = url.rstrip("/").split("/")[-1]
        code_map = {
            "skilled-worker-visa": "SW",
            "global-talent": "GTV",
            "graduate-visa": "GRV",
            "indefinite-leave-to-remain": "ILR",
        }
        return code_map.get(slug, slug[:10])
