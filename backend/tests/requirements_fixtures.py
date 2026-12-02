"""Shared sample data for the requirements tests."""
import copy

SOURCE = {
    "source_url": "https://studyinthestates.dhs.gov/students/prepare/students-and-the-form-i-20",
    "source_title": "Students and the Form I-20 - Study in the States",
    "verified_date": "2026-10-12",
}

_DATASET = {
    "visa_type": "F-1",
    "entries": [
        {"slug": "sevp-school", "category": "eligibility", "title": "Accepted by an SEVP-certified school",
         "text": "You must be accepted by a school certified by SEVP.", **SOURCE},
        {"slug": "form-i-20", "category": "document", "title": "Form I-20",
         "text": "Certificate of Eligibility issued by your school.",
         "purpose": "Needed to pay the I-901 fee, apply for the visa and enter the U.S.", **SOURCE},
        {"slug": "get-i-20", "category": "process_step", "title": "Get your Form I-20",
         "text": "Your school's DSO issues the I-20 after admission.", "step_order": 1, **SOURCE},
        {"slug": "pay-sevis-fee", "category": "process_step", "title": "Pay the I-901 SEVIS fee",
         "text": "Pay the fee using information from your I-20.", "step_order": 2, **SOURCE},
    ],
}


def sample_dataset(visa_type: str = "F-1") -> dict:
    return {**copy.deepcopy(_DATASET), "visa_type": visa_type}


def sample_entry(category: str = "eligibility") -> dict:
    return copy.deepcopy(next(e for e in _DATASET["entries"] if e["category"] == category))
