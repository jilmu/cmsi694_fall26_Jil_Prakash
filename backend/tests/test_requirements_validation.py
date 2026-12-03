"""Unit tests for requirements dataset validation (schemas/requirements.py)."""
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from schemas.requirements import (
    RequirementDataset,
    RequirementEntry,
    VisaType,
    check_source_url,
    parse_visa_type,
)
from tests.requirements_fixtures import sample_dataset, sample_entry


def entry_error(**overrides) -> str:
    data = {**sample_entry(overrides.pop("_category", "eligibility")), **overrides}
    data = {k: v for k, v in data.items() if v is not ...}
    with pytest.raises(ValidationError) as exc:
        RequirementEntry(**data)
    return str(exc.value)


def dataset_error(data: dict) -> str:
    with pytest.raises(ValidationError) as exc:
        RequirementDataset.model_validate(data)
    return str(exc.value)


class TestValid:
    def test_sample_dataset_is_valid(self):
        ds = RequirementDataset.model_validate(sample_dataset())
        assert ds.visa_type == VisaType.f1
        assert len(ds.entries) == 4

    def test_text_whitespace_collapsed(self):
        e = RequirementEntry(**{**sample_entry(), "text": "  Must  be\naccepted.  "})
        assert e.text == "Must be accepted."

    @pytest.mark.parametrize("raw", ["F-1", "f-1", "F1", "f1", " F 1 "])
    def test_visa_type_aliases(self, raw):
        assert parse_visa_type(raw) == VisaType.f1

    @pytest.mark.parametrize("raw", ["H-1B", "h1b", "H 1B", " h-1b "])
    def test_h1b_aliases(self, raw):
        assert parse_visa_type(raw) == VisaType.h1b

    @pytest.mark.parametrize("raw", ["H-1", "H-2B", "F-2", "", "XYZ", "F-11"])
    def test_unsupported_visa_types(self, raw):
        assert parse_visa_type(raw) is None

    @pytest.mark.parametrize("url", ["https://www.uscis.gov/x", "https://travel.state.gov/a/b.html",
                                     "https://studyinthestates.dhs.gov/students"])
    def test_gov_urls_accepted(self, url):
        assert check_source_url(url) == url


class TestCitations:
    @pytest.mark.parametrize("value", [..., None, "", "   "])
    def test_source_url_required(self, value):
        msg = entry_error(source_url=value)
        assert "source_url is required" in msg or "Field required" in msg

    def test_http_rejected(self):
        assert "https" in entry_error(source_url="http://www.uscis.gov/page")

    @pytest.mark.parametrize("url", ["https://www.fmjfee.com/", "https://example.com/uscis.gov",
                                     "https://uscis.gov.evil.com/", "https://wikipedia.org/F-1"])
    def test_non_gov_rejected(self, url):
        assert ".gov" in entry_error(source_url=url)

    @pytest.mark.parametrize("value", [..., None, "", "not-a-date", "2026-13-01"])
    def test_verified_date_required_and_valid(self, value):
        assert "verified_date" in entry_error(verified_date=value)

    def test_future_date_rejected(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        assert "future" in entry_error(verified_date=tomorrow)

    @pytest.mark.parametrize("value", [..., None, "  "])
    def test_source_title_required(self, value):
        entry_error(source_title=value)


class TestCategoryRules:
    def test_document_needs_purpose(self):
        assert "need a purpose" in entry_error(_category="document", purpose=None)

    def test_only_documents_have_purpose(self):
        assert "only document entries" in entry_error(purpose="Why")

    def test_step_needs_order(self):
        assert "step_order" in entry_error(_category="process_step", step_order=None)

    def test_step_order_positive(self):
        entry_error(_category="process_step", step_order=0)

    def test_only_steps_have_order(self):
        assert "only process steps" in entry_error(step_order=3)

    def test_unknown_category(self):
        entry_error(category="fees")

    def test_bad_slug(self):
        entry_error(slug="Has Spaces")

    def test_unknown_field_rejected(self):
        entry_error(note="extra")

    @pytest.mark.parametrize("field", ["title", "text"])
    def test_blank_text_rejected(self, field):
        entry_error(**{field: "   "})


class TestDatasetRules:
    def test_duplicate_slug(self):
        data = sample_dataset()
        data["entries"][1]["slug"] = data["entries"][0]["slug"]
        assert "duplicate slugs" in dataset_error(data)

    def test_duplicate_title_in_category(self):
        data = sample_dataset()
        dup = {**data["entries"][0], "slug": "another"}
        data["entries"].append(dup)
        assert "duplicate eligibility title" in dataset_error(data)

    def test_steps_must_be_contiguous(self):
        data = sample_dataset()
        data["entries"][3]["step_order"] = 3
        assert "no gaps" in dataset_error(data)

    def test_duplicate_step_order(self):
        data = sample_dataset()
        data["entries"][3]["step_order"] = 1
        assert "no gaps" in dataset_error(data)

    def test_every_category_present(self):
        data = sample_dataset()
        data["entries"] = [e for e in data["entries"] if e["category"] != "document"]
        assert "missing categories: document" in dataset_error(data)

    def test_empty_dataset(self):
        assert "no entries" in dataset_error({"visa_type": "F-1", "entries": []})

    def test_unsupported_visa_type_in_file(self):
        dataset_error({**sample_dataset(), "visa_type": "Z-9"})
