"""HTMLParserAgent: structured data extraction using BeautifulSoup CSS selectors."""
import logging
import re
from typing import Any, Optional

from bs4 import BeautifulSoup, Tag

logger = logging.getLogger(__name__)


class HTMLParserAgent:
    """
    Extracts structured visa information from raw HTML.
    Uses CSS selectors and heuristic text parsing to find:
    - Fee tables
    - Processing time information
    - Requirement lists
    - Document checklists
    """

    def parse(self, html: str, source_url: str = "") -> dict[str, Any]:
        """Parse an HTML page and return structured extracted data."""
        soup = BeautifulSoup(html, "lxml")
        return {
            "title": self._extract_title(soup),
            "description": self._extract_description(soup),
            "fees": self._extract_fees(soup),
            "processing_time": self._extract_processing_time(soup),
            "requirements": self._extract_requirements(soup),
            "documents": self._extract_documents(soup),
            "source_url": source_url,
        }

    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract page title."""
        for selector in ["h1", "h1.page-title", "title"]:
            tag = soup.select_one(selector)
            if tag:
                return tag.get_text(strip=True)
        return ""

    def _extract_description(self, soup: BeautifulSoup) -> str:
        """Extract main description text."""
        for selector in [
            "div.field-items",
            "article .body",
            "div.govuk-govspeak",
            "div.mwsgeneric-base-html",
            "main p",
        ]:
            tags = soup.select(selector)
            if tags:
                text = " ".join(t.get_text(separator=" ", strip=True) for t in tags[:3])
                if len(text) > 100:
                    return text[:2000]
        return ""

    def _extract_fees(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """Extract fee information from tables."""
        fees = []
        for table in soup.find_all("table"):
            headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
            if not any(kw in " ".join(headers) for kw in ["fee", "cost", "amount", "price", "charge"]):
                continue

            for row in table.find_all("tr")[1:]:  # skip header row
                cells = [td.get_text(strip=True) for td in row.find_all("td")]
                if len(cells) >= 2:
                    fee_entry = self._parse_fee_row(cells, headers)
                    if fee_entry:
                        fees.append(fee_entry)

        return fees

    def _parse_fee_row(self, cells: list[str], headers: list[str]) -> Optional[dict]:
        """Parse a table row into a fee dict."""
        if not cells:
            return None

        # Find amount cell
        amount_str = ""
        fee_type = cells[0] if cells else "Application Fee"

        for cell in cells[1:]:
            # Look for currency patterns
            match = re.search(r"[\$£€A-Z]{0,3}\s*[\d,]+\.?\d*", cell)
            if match:
                amount_str = cell
                break

        if not amount_str:
            return None

        amount, currency = self._parse_currency(amount_str)
        if amount is None:
            return None

        return {
            "fee_type": fee_type,
            "amount": amount,
            "currency": currency or "USD",
            "amount_usd": None,  # Will be converted by FX agent
            "is_refundable": "refund" in fee_type.lower() or "refundable" in fee_type.lower(),
            "who_pays": "applicant",
        }

    def _parse_currency(self, text: str) -> tuple[Optional[float], str]:
        """Extract amount and currency from a text string."""
        currency_map = {"$": "USD", "£": "GBP", "€": "EUR", "A$": "AUD", "CA$": "CAD"}
        currency = "USD"

        for symbol, code in currency_map.items():
            if symbol in text:
                currency = code
                break

        # Check for 3-letter currency codes
        code_match = re.search(r"\b(USD|GBP|EUR|AUD|CAD|NZD)\b", text)
        if code_match:
            currency = code_match.group(1)

        # Extract numeric amount
        amount_match = re.search(r"[\d,]+\.?\d*", text.replace(",", ""))
        if amount_match:
            try:
                amount = float(amount_match.group().replace(",", ""))
                return amount, currency
            except ValueError:
                pass

        return None, currency

    def _extract_processing_time(self, soup: BeautifulSoup) -> dict[str, Optional[int]]:
        """Extract min/max processing days from page text."""
        text = soup.get_text(separator=" ", strip=True)

        # Look for patterns like "3 to 6 weeks", "60-90 days", "2 months"
        patterns = [
            r"(\d+)\s*(?:to|-)\s*(\d+)\s*(day|week|month)",
            r"approximately\s*(\d+)\s*(day|week|month)",
            r"processing\s+time[:\s]+(\d+)\s*(day|week|month)",
        ]

        multipliers = {"day": 1, "week": 7, "month": 30}

        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                groups = match.groups()
                unit = groups[-1].lower()
                mult = multipliers.get(unit, 1)

                if len(groups) == 3:
                    return {
                        "min": int(groups[0]) * mult,
                        "max": int(groups[1]) * mult,
                    }
                elif len(groups) == 2:
                    days = int(groups[0]) * mult
                    return {"min": days, "max": days * 2}

        return {"min": None, "max": None}

    def _extract_requirements(self, soup: BeautifulSoup) -> dict[str, Any]:
        """Extract eligibility requirements from the page."""
        text = soup.get_text(separator=" ", strip=True)
        requirements: dict[str, Any] = {}

        # Age
        age_match = re.search(r"(?:age[d\s]+)?(\d+)\s*(?:to|-)\s*(\d+)\s*year", text, re.IGNORECASE)
        if age_match:
            requirements["min_age"] = int(age_match.group(1))
            requirements["max_age"] = int(age_match.group(2))

        # Education
        for level, keywords in [
            ("phd", ["phd", "doctorate", "doctoral"]),
            ("master", ["master", "mba", "postgraduate"]),
            ("bachelor", ["bachelor", "degree", "undergraduate", "university"]),
            ("diploma", ["diploma", "certificate", "college"]),
            ("high_school", ["high school", "secondary school", "gcse"]),
        ]:
            if any(kw in text.lower() for kw in keywords):
                requirements.setdefault("min_education", level)
                break

        # Experience
        exp_match = re.search(r"(\d+)\s*(?:years?|yrs?)\s*(?:of\s+)?(?:work\s+)?experience", text, re.IGNORECASE)
        if exp_match:
            requirements["min_experience_yrs"] = int(exp_match.group(1))

        # Funds
        funds_match = re.search(r"(?:USD|CAD|AUD|GBP|£|\$)\s*([\d,]+)", text)
        if funds_match:
            try:
                requirements["min_funds_usd"] = float(funds_match.group(1).replace(",", ""))
            except ValueError:
                pass

        # Sponsor required
        requirements["sponsor_required"] = bool(
            re.search(r"sponsor(?:ship|ed)?|employer\s+support", text, re.IGNORECASE)
        )

        # Job offer
        requirements["job_offer_required"] = bool(
            re.search(r"job\s+offer|employment\s+offer|certificate\s+of\s+sponsorship", text, re.IGNORECASE)
        )

        return requirements

    def _extract_documents(self, soup: BeautifulSoup) -> list[str]:
        """Extract document checklist from the page."""
        documents = []

        # Look for lists near "document" or "require" headings
        for heading in soup.find_all(["h2", "h3", "h4"]):
            heading_text = heading.get_text(strip=True).lower()
            if any(kw in heading_text for kw in ["document", "require", "need", "checklist", "apply"]):
                next_list = heading.find_next(["ul", "ol"])
                if next_list:
                    for li in next_list.find_all("li"):
                        item = li.get_text(strip=True)
                        if item and len(item) > 5:
                            documents.append(item)

        return documents[:20]  # cap at 20 items
