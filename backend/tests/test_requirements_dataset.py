"""Checks on the real data files shipped in data/requirements/."""
import pytest

from schemas.requirements import RequirementCategory, VisaType
from scripts.dataset import DATA_DIR, load_dataset

FILES = {VisaType.f1: DATA_DIR / "f1.json", VisaType.h1b: DATA_DIR / "h1b.json"}

CORE_DOCUMENTS = {
    VisaType.f1: ["form-i-20", "ds-160-confirmation", "sevis-fee-receipt", "passport"],
    VisaType.h1b: ["form-i-129", "certified-lca-form", "i-797-approval-notice", "passport", "ds-160-confirmation"],
}


@pytest.fixture(scope="module", params=list(FILES), ids=lambda vt: vt.value)
def dataset(request):
    return request.param, load_dataset(FILES[request.param])


def test_every_supported_visa_type_has_a_file():
    assert set(FILES) == set(VisaType)


def test_file_passes_schema_validation(dataset):
    visa_type, ds = dataset
    assert ds.visa_type == visa_type


@pytest.mark.parametrize("category", list(RequirementCategory))
def test_has_every_category(dataset, category):
    assert any(e.category == category for e in dataset[1].entries)


def test_steps_are_sequential(dataset):
    orders = sorted(e.step_order for e in dataset[1].entries if e.category == RequirementCategory.process_step)
    assert orders == list(range(1, len(orders) + 1))


def test_has_core_documents(dataset):
    visa_type, ds = dataset
    docs = {e.slug for e in ds.entries if e.category == RequirementCategory.document}
    assert set(CORE_DOCUMENTS[visa_type]) <= docs


def test_every_entry_cites_a_gov_source(dataset):
    for e in dataset[1].entries:
        assert e.source_url.startswith("https://") and ".gov" in e.source_url
        assert e.verified_date


def test_h1b_covers_petition_lca_and_process():
    ds = load_dataset(FILES[VisaType.h1b])
    slugs = {e.slug for e in ds.entries}
    assert {"specialty-occupation", "certified-lca", "us-employer-petition"} <= slugs
    assert {"employer-registers", "employer-gets-lca", "employer-files-i-129"} <= slugs
