"""PDFParserAgent: extracts text and tables from PDFs using pdfplumber and PyMuPDF."""
import io
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False
    logger.warning("pdfplumber not available")

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False
    logger.warning("PyMuPDF not available")

try:
    import pytesseract
    from PIL import Image
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False
    logger.warning("Tesseract/PIL not available — OCR disabled")


class PDFParserAgent:
    """
    Extracts structured data from PDF documents.
    Strategy:
    1. Try pdfplumber (best for text PDFs with tables)
    2. Fall back to PyMuPDF for text extraction
    3. Fall back to Tesseract OCR for image-based PDFs
    """

    def parse_bytes(self, pdf_bytes: bytes, source_url: str = "") -> dict[str, Any]:
        """Parse a PDF from raw bytes and return structured data."""
        text = self._extract_text(pdf_bytes)
        tables = self._extract_tables(pdf_bytes)

        return {
            "text": text,
            "tables": tables,
            "source_url": source_url,
            "page_count": self._get_page_count(pdf_bytes),
            "fees": self._parse_fee_tables(tables),
        }

    def _extract_text(self, pdf_bytes: bytes) -> str:
        """Extract all text from a PDF."""
        # Try pdfplumber first
        if PDFPLUMBER_AVAILABLE:
            try:
                with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                    pages_text = []
                    for page in pdf.pages:
                        text = page.extract_text()
                        if text:
                            pages_text.append(text)
                    if pages_text:
                        return "\n\n".join(pages_text)
            except Exception as exc:
                logger.warning("pdfplumber failed: %s", exc)

        # Fall back to PyMuPDF
        if PYMUPDF_AVAILABLE:
            try:
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                text_parts = []
                for page in doc:
                    text_parts.append(page.get_text())
                doc.close()
                combined = "\n\n".join(text_parts)
                if combined.strip():
                    return combined
            except Exception as exc:
                logger.warning("PyMuPDF failed: %s", exc)

        # Fall back to OCR
        if TESSERACT_AVAILABLE and PYMUPDF_AVAILABLE:
            try:
                return self._ocr_pdf(pdf_bytes)
            except Exception as exc:
                logger.warning("OCR failed: %s", exc)

        return ""

    def _ocr_pdf(self, pdf_bytes: bytes) -> str:
        """Use Tesseract OCR on PDF pages rendered as images."""
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            texts = []
            for page in doc:
                mat = fitz.Matrix(2, 2)  # 2x zoom for better OCR
                pix = page.get_pixmap(matrix=mat)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                text = pytesseract.image_to_string(img, lang="eng")
                texts.append(text)
            doc.close()
            return "\n\n".join(texts)
        except Exception as exc:
            logger.error("OCR error: %s", exc)
            return ""

    def _extract_tables(self, pdf_bytes: bytes) -> list[list[list[str]]]:
        """Extract tables from a PDF."""
        if not PDFPLUMBER_AVAILABLE:
            return []

        tables = []
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                for page in pdf.pages:
                    page_tables = page.extract_tables()
                    for table in page_tables:
                        # Clean None values
                        cleaned = [
                            [(cell or "").strip() for cell in row]
                            for row in table
                        ]
                        if cleaned:
                            tables.append(cleaned)
        except Exception as exc:
            logger.warning("Table extraction failed: %s", exc)

        return tables

    def _get_page_count(self, pdf_bytes: bytes) -> int:
        """Return the number of pages in the PDF."""
        if PDFPLUMBER_AVAILABLE:
            try:
                with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                    return len(pdf.pages)
            except Exception:
                pass
        if PYMUPDF_AVAILABLE:
            try:
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                count = doc.page_count
                doc.close()
                return count
            except Exception:
                pass
        return 0

    def _parse_fee_tables(self, tables: list[list[list[str]]]) -> list[dict[str, Any]]:
        """Parse extracted tables to find fee information."""
        import re

        fees = []
        for table in tables:
            if not table:
                continue
            headers = [cell.lower() for cell in table[0]]
            if not any(kw in " ".join(headers) for kw in ["fee", "cost", "amount", "charge"]):
                continue

            for row in table[1:]:
                if len(row) < 2:
                    continue
                fee_type = row[0].strip()
                for cell in row[1:]:
                    match = re.search(r"[\d,]+\.?\d*", cell)
                    if match:
                        try:
                            amount = float(match.group().replace(",", ""))
                            # Detect currency
                            currency = "USD"
                            if "£" in cell or "GBP" in cell:
                                currency = "GBP"
                            elif "A$" in cell or "AUD" in cell:
                                currency = "AUD"
                            elif "CA$" in cell or "CAD" in cell:
                                currency = "CAD"

                            fees.append({
                                "fee_type": fee_type,
                                "amount": amount,
                                "currency": currency,
                                "amount_usd": None,
                                "is_refundable": False,
                                "who_pays": "applicant",
                            })
                            break
                        except ValueError:
                            pass

        return fees
