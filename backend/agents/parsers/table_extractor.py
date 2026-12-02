"""TableExtractorAgent: extracts fee/salary/points tables from HTML or PDF text."""
import logging
import re
from typing import Any, Optional

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class TableExtractorAgent:
    """
    Specialized agent for extracting structured tables from HTML and text content.
    Focuses on:
    - Fee schedules
    - Points tables (for points-based systems like Australia/Canada)
    - Salary thresholds
    - Processing time tables
    """

    def extract_from_html(self, html: str) -> dict[str, list[dict[str, Any]]]:
        """Extract all relevant tables from HTML."""
        soup = BeautifulSoup(html, "lxml")
        return {
            "fees": self._extract_fee_tables(soup),
            "points": self._extract_points_tables(soup),
            "salary": self._extract_salary_tables(soup),
            "processing": self._extract_processing_tables(soup),
        }

    def extract_from_text(self, text: str) -> dict[str, list[dict[str, Any]]]:
        """Extract structured data from plain text (e.g., from PDFs)."""
        return {
            "fees": self._parse_fee_text(text),
            "points": self._parse_points_text(text),
            "salary": self._parse_salary_text(text),
        }

    # ------------------------------------------------------------------
    # HTML table extractors
    # ------------------------------------------------------------------

    def _extract_fee_tables(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """Extract fee schedule tables from HTML."""
        fees = []
        for table in soup.find_all("table"):
            headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
            full_header_text = " ".join(headers)

            if not any(kw in full_header_text for kw in ["fee", "cost", "amount", "charge", "price"]):
                continue

            for row in table.find_all("tr")[1:]:
                cells = [td.get_text(strip=True) for td in row.find_all(["td", "th"])]
                if len(cells) < 2:
                    continue

                fee = self._parse_fee_cells(cells)
                if fee:
                    fees.append(fee)

        return fees

    def _extract_points_tables(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """Extract points allocation tables."""
        points_table = []

        for table in soup.find_all("table"):
            headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
            if not any(kw in " ".join(headers) for kw in ["point", "score", "criterion"]):
                continue

            for row in table.find_all("tr")[1:]:
                cells = [td.get_text(strip=True) for td in row.find_all("td")]
                if len(cells) >= 2:
                    # Look for numeric points value
                    for cell in cells[1:]:
                        match = re.search(r"(\d+)\s*(?:points?)?", cell, re.IGNORECASE)
                        if match:
                            points_table.append({
                                "criterion": cells[0],
                                "points": int(match.group(1)),
                            })
                            break

        return points_table

    def _extract_salary_tables(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """Extract salary threshold tables."""
        salary_rows = []

        for table in soup.find_all("table"):
            headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
            if not any(kw in " ".join(headers) for kw in ["salary", "wage", "threshold", "remuneration"]):
                continue

            for row in table.find_all("tr")[1:]:
                cells = [td.get_text(strip=True) for td in row.find_all("td")]
                if len(cells) >= 2:
                    salary_match = re.search(r"[\$£€]?\s*([\d,]+)", cells[-1])
                    if salary_match:
                        try:
                            amount = float(salary_match.group(1).replace(",", ""))
                            salary_rows.append({
                                "category": cells[0] if cells else "General",
                                "amount": amount,
                                "currency": self._detect_currency(cells[-1]),
                            })
                        except ValueError:
                            pass

        return salary_rows

    def _extract_processing_tables(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """Extract processing time tables."""
        processing = []

        for table in soup.find_all("table"):
            headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
            if not any(kw in " ".join(headers) for kw in ["processing", "time", "duration", "days", "weeks"]):
                continue

            for row in table.find_all("tr")[1:]:
                cells = [td.get_text(strip=True) for td in row.find_all("td")]
                if len(cells) >= 2:
                    time_match = re.search(r"(\d+)\s*(?:to|-)\s*(\d+)\s*(day|week|month)", cells[-1], re.IGNORECASE)
                    if time_match:
                        unit = time_match.group(3).lower()
                        mult = {"day": 1, "week": 7, "month": 30}.get(unit, 1)
                        processing.append({
                            "visa_type": cells[0],
                            "min_days": int(time_match.group(1)) * mult,
                            "max_days": int(time_match.group(2)) * mult,
                        })

        return processing

    # ------------------------------------------------------------------
    # Text-based parsers (for PDF content)
    # ------------------------------------------------------------------

    def _parse_fee_text(self, text: str) -> list[dict[str, Any]]:
        """Parse fee information from plain text."""
        fees = []
        lines = text.split("\n")

        fee_section = False
        for line in lines:
            lower = line.lower()

            if any(kw in lower for kw in ["fee schedule", "application fee", "visa fee", "cost of"]):
                fee_section = True

            if fee_section:
                fee = self._parse_fee_line(line)
                if fee:
                    fees.append(fee)

            if fee_section and len(line.strip()) == 0:
                fee_section = False

        return fees

    def _parse_fee_line(self, line: str) -> Optional[dict[str, Any]]:
        """Parse a single line that might contain a fee."""
        match = re.search(r"([\$£€A-Z]{0,3})\s*([\d,]+\.?\d*)", line)
        if not match:
            return None

        currency_symbol = match.group(1).strip()
        amount_str = match.group(2).replace(",", "")

        try:
            amount = float(amount_str)
        except ValueError:
            return None

        if amount < 1 or amount > 100000:
            return None

        currency_map = {"$": "USD", "£": "GBP", "€": "EUR", "USD": "USD", "GBP": "GBP", "CAD": "CAD", "AUD": "AUD"}
        currency = currency_map.get(currency_symbol, "USD")

        fee_name = re.sub(r"[\$£€]?\s*[\d,]+\.?\d*", "", line).strip()
        if not fee_name:
            fee_name = "Application Fee"

        return {
            "fee_type": fee_name[:100],
            "amount": amount,
            "currency": currency,
            "amount_usd": None,
            "is_refundable": False,
            "who_pays": "applicant",
        }

    def _parse_points_text(self, text: str) -> list[dict[str, Any]]:
        """Parse points table from plain text."""
        points = []
        pattern = re.compile(r"(.+?)\s+(\d+)\s+points?", re.IGNORECASE)
        for match in pattern.finditer(text):
            criterion = match.group(1).strip()
            if len(criterion) > 5:
                points.append({
                    "criterion": criterion[:100],
                    "points": int(match.group(2)),
                })
        return points

    def _parse_salary_text(self, text: str) -> list[dict[str, Any]]:
        """Parse salary thresholds from plain text."""
        salary = []
        pattern = re.compile(r"([\$£€A-Z]{0,3})\s*([\d,]{4,})\s*(?:per\s+(?:year|annum|pa))?", re.IGNORECASE)
        for match in pattern.finditer(text):
            try:
                amount = float(match.group(2).replace(",", ""))
                if 10000 < amount < 1000000:
                    salary.append({
                        "amount": amount,
                        "currency": self._detect_currency(match.group(0)),
                    })
            except ValueError:
                pass
        return salary[:10]

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _parse_fee_cells(self, cells: list[str]) -> Optional[dict[str, Any]]:
        """Parse table cells into a fee dict."""
        for cell in cells[1:]:
            match = re.search(r"[\d,]+\.?\d*", cell)
            if match:
                try:
                    amount = float(match.group().replace(",", ""))
                    if amount < 1:
                        continue
                    return {
                        "fee_type": cells[0][:100],
                        "amount": amount,
                        "currency": self._detect_currency(cell),
                        "amount_usd": None,
                        "is_refundable": "refund" in cells[0].lower(),
                        "who_pays": "employer" if "employer" in cells[0].lower() else "applicant",
                    }
                except ValueError:
                    pass
        return None

    def _detect_currency(self, text: str) -> str:
        """Detect currency from text."""
        if "£" in text or "GBP" in text:
            return "GBP"
        if "A$" in text or "AUD" in text:
            return "AUD"
        if "CA$" in text or "CAD" in text:
            return "CAD"
        if "€" in text or "EUR" in text:
            return "EUR"
        return "USD"
