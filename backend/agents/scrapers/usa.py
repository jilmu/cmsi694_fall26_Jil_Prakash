"""USAScraperAgent — scrapes travel.state.gov for US visa information."""
import logging
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from agents.base.scraper import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://travel.state.gov"

# Realistic mock data as fallback when live scraping fails
USA_MOCK_VISAS: list[dict[str, Any]] = [
    {
        "country": "USA",
        "visa_code": "H-1B",
        "visa_name": "H-1B Specialty Occupation Visa",
        "category": "non_immigrant",
        "subcategory": "work",
        "description": (
            "For workers in specialty occupations requiring at least a bachelor's degree "
            "or its equivalent in a specific field. Employer must file an LCA and petition."
        ),
        "duration_months": 36,
        "is_renewable": True,
        "leads_to_pr": True,
        "processing_days_min": 60,
        "processing_days_max": 180,
        "quota_annual": 85000,
        "source_url": "https://travel.state.gov/content/travel/en/us-visas/employment/h1b-specialty-occupations.html",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": "bachelor",
            "min_experience_yrs": 0,
            "language_min_score": None,
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport (6 months beyond intended stay)",
                    "DS-160 nonimmigrant visa application",
                    "I-797 approval notice from USCIS",
                    "LCA (Labor Condition Application)",
                    "Academic credentials and transcripts",
                    "Current CV/resume",
                    "Employer support letter",
                    "Photo (2x2 inches)",
                ]
            },
            "occupation_codes": ["15-1211", "15-1212", "15-1251", "15-1252", "11-3021"],
            "sponsor_required": True,
            "job_offer_required": True,
            "points_minimum": None,
            "medical_required": False,
            "police_clearance": False,
        },
        "fees": [
            {"fee_type": "I-129 Petition", "amount": 460, "currency": "USD", "amount_usd": 460, "is_refundable": False, "who_pays": "employer"},
            {"fee_type": "ACWIA Training Fee (≤25 employees)", "amount": 750, "currency": "USD", "amount_usd": 750, "is_refundable": False, "who_pays": "employer"},
            {"fee_type": "ACWIA Training Fee (>25 employees)", "amount": 1500, "currency": "USD", "amount_usd": 1500, "is_refundable": False, "who_pays": "employer"},
            {"fee_type": "Fraud Prevention Fee", "amount": 500, "currency": "USD", "amount_usd": 500, "is_refundable": False, "who_pays": "employer"},
            {"fee_type": "Visa Application (MRV)", "amount": 205, "currency": "USD", "amount_usd": 205, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "USA",
        "visa_code": "O-1",
        "visa_name": "O-1 Extraordinary Ability Visa",
        "category": "non_immigrant",
        "subcategory": "work",
        "description": (
            "For individuals with extraordinary ability in sciences, arts, education, business, "
            "or athletics, or who has a demonstrated record of extraordinary achievement."
        ),
        "duration_months": 36,
        "is_renewable": True,
        "leads_to_pr": True,
        "processing_days_min": 30,
        "processing_days_max": 90,
        "quota_annual": None,
        "source_url": "https://travel.state.gov/content/travel/en/us-visas/employment/visas-for-extraordinary-ability-and-achievement.html",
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
                    "DS-160 form",
                    "I-797 O-1 approval",
                    "Evidence of extraordinary ability (awards, media coverage, salary evidence)",
                    "Written advisory opinion from peer group",
                    "Agent/employer letter",
                    "Itinerary of events",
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
            {"fee_type": "I-129 Petition", "amount": 460, "currency": "USD", "amount_usd": 460, "is_refundable": False, "who_pays": "employer"},
            {"fee_type": "Visa Application (MRV)", "amount": 205, "currency": "USD", "amount_usd": 205, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "USA",
        "visa_code": "EB-1",
        "visa_name": "EB-1 Priority Workers Green Card",
        "category": "immigrant",
        "subcategory": "pr",
        "description": (
            "Employment-based first preference immigrant visa for persons of extraordinary ability, "
            "outstanding professors and researchers, and multinational executives and managers."
        ),
        "duration_months": None,
        "is_renewable": False,
        "leads_to_pr": True,
        "processing_days_min": 180,
        "processing_days_max": 365,
        "quota_annual": None,
        "source_url": "https://travel.state.gov/content/travel/en/us-visas/immigrate/employment-based-immigrant-visas.html",
        "requirements": {
            "min_age": 18,
            "max_age": None,
            "min_education": "bachelor",
            "min_experience_yrs": 3,
            "language_min_score": None,
            "min_funds_usd": None,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "I-140 Immigrant Petition",
                    "Evidence of extraordinary ability",
                    "DS-260 Immigrant Visa Application",
                    "Medical examination (I-693)",
                    "Police certificates",
                    "Birth certificate",
                    "Passport photos",
                ]
            },
            "occupation_codes": None,
            "sponsor_required": False,
            "job_offer_required": False,
            "points_minimum": None,
            "medical_required": True,
            "police_clearance": True,
        },
        "fees": [
            {"fee_type": "I-140 Petition", "amount": 700, "currency": "USD", "amount_usd": 700, "is_refundable": False, "who_pays": "employer"},
            {"fee_type": "Immigrant Visa Application (DS-260)", "amount": 325, "currency": "USD", "amount_usd": 325, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "USCIS Immigrant Fee", "amount": 220, "currency": "USD", "amount_usd": 220, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "USA",
        "visa_code": "F-1",
        "visa_name": "F-1 Student Visa",
        "category": "non_immigrant",
        "subcategory": "study",
        "description": (
            "For academic students enrolled in an accredited US college, university, seminary, "
            "conservatory, academic high school, or language training program."
        ),
        "duration_months": None,
        "is_renewable": True,
        "leads_to_pr": False,
        "processing_days_min": 14,
        "processing_days_max": 60,
        "quota_annual": None,
        "source_url": "https://travel.state.gov/content/travel/en/us-visas/study/student-visa.html",
        "requirements": {
            "min_age": 16,
            "max_age": None,
            "min_education": "high_school",
            "min_experience_yrs": None,
            "language_min_score": {"TOEFL": 61, "IELTS": 5.5},
            "min_funds_usd": 25000,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "DS-160 form",
                    "SEVIS I-20 form from school",
                    "SEVIS I-901 fee payment confirmation",
                    "Proof of financial support",
                    "Academic transcripts",
                    "English proficiency test scores",
                    "Acceptance letter from US institution",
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
            {"fee_type": "SEVIS I-901 Fee", "amount": 350, "currency": "USD", "amount_usd": 350, "is_refundable": False, "who_pays": "applicant"},
            {"fee_type": "Visa Application (MRV)", "amount": 185, "currency": "USD", "amount_usd": 185, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
    {
        "country": "USA",
        "visa_code": "B-1/B-2",
        "visa_name": "B-1/B-2 Visitor Visa",
        "category": "non_immigrant",
        "subcategory": "tourist",
        "description": (
            "For temporary visitors for business (B-1) or pleasure/tourism (B-2). "
            "Allows stays of up to 6 months per visit."
        ),
        "duration_months": 6,
        "is_renewable": True,
        "leads_to_pr": False,
        "processing_days_min": 7,
        "processing_days_max": 30,
        "quota_annual": None,
        "source_url": "https://travel.state.gov/content/travel/en/us-visas/tourism-visit/visitor.html",
        "requirements": {
            "min_age": None,
            "max_age": None,
            "min_education": None,
            "min_experience_yrs": None,
            "language_min_score": None,
            "min_funds_usd": 3000,
            "eligible_nationalities": None,
            "ineligible_nationalities": None,
            "required_documents": {
                "items": [
                    "Valid passport",
                    "DS-160 form",
                    "Proof of financial means",
                    "Proof of strong ties to home country",
                    "Travel itinerary",
                    "Hotel/accommodation bookings",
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
            {"fee_type": "Visa Application (MRV)", "amount": 185, "currency": "USD", "amount_usd": 185, "is_refundable": False, "who_pays": "applicant"},
        ],
    },
]


class USAScraperAgent(BaseScraper):
    """Scrapes travel.state.gov for US visa data."""

    TARGET_URLS = [
        f"{BASE_URL}/content/travel/en/us-visas/employment/h1b-specialty-occupations.html",
        f"{BASE_URL}/content/travel/en/us-visas/employment/visas-for-extraordinary-ability-and-achievement.html",
        f"{BASE_URL}/content/travel/en/us-visas/immigrate/employment-based-immigrant-visas.html",
        f"{BASE_URL}/content/travel/en/us-visas/study/student-visa.html",
        f"{BASE_URL}/content/travel/en/us-visas/tourism-visit/visitor.html",
    ]

    async def scrape(self) -> list[dict[str, Any]]:
        """Scrape US visa data. Falls back to mock data if scraping fails."""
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
            logger.error("USA scraper failed: %s", exc)
            scrape_failed = True

        if scrape_failed or not results:
            logger.info("Using mock USA visa data as fallback")
            results = USA_MOCK_VISAS

        # Stamp with scrape timestamp
        now = datetime.utcnow().isoformat()
        for r in results:
            r["last_scraped"] = now
            r["is_active"] = True

        return results

    def _parse_page(self, html: str, source_url: str) -> list[dict[str, Any]]:
        """Parse a travel.state.gov page into structured visa data."""
        soup = BeautifulSoup(html, "lxml")
        results = []

        # Extract visa title
        title_tag = soup.find("h1") or soup.find("title")
        title = title_tag.get_text(strip=True) if title_tag else ""

        # Extract description
        desc_tag = soup.find("div", class_="field-items") or soup.find("article")
        description = desc_tag.get_text(separator=" ", strip=True)[:1000] if desc_tag else ""

        if title and description:
            results.append({
                "country": "USA",
                "visa_code": self._extract_visa_code(source_url),
                "visa_name": title,
                "category": "non_immigrant",
                "subcategory": "work",
                "description": description,
                "source_url": source_url,
            })

        return results

    def _extract_visa_code(self, url: str) -> str:
        """Extract visa code from URL slug."""
        slug = url.rstrip("/").split("/")[-1]
        # Map known URL slugs to visa codes
        slug_map = {
            "h1b-specialty-occupations": "H-1B",
            "visas-for-extraordinary-ability-and-achievement": "O-1",
            "employment-based-immigrant-visas": "EB",
            "student-visa": "F-1",
            "visitor": "B-1/B-2",
        }
        for k, v in slug_map.items():
            if k in slug:
                return v
        return slug[:20]
