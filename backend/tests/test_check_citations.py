"""Tests for scripts/check_citations.py."""
import json

import pytest

from scripts.check_citations import main
from tests.requirements_fixtures import sample_dataset


def write(tmp_path, data, name="f1.json"):
    (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")


def write_complete(tmp_path):
    write(tmp_path, sample_dataset("F-1"), "f1.json")
    write(tmp_path, sample_dataset("H-1B"), "h1b.json")


def test_passes_on_complete_dataset(tmp_path, capsys):
    write_complete(tmp_path)
    assert main([], data_dir=tmp_path) == 0
    out = capsys.readouterr().out
    assert "OK" in out and "F-1: 4 entries" in out and "H-1B: 4 entries" in out


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("source_url", None, "source_url is required"),
        ("source_url", "", "source_url is required"),
        ("source_url", "http://www.uscis.gov/x", "https"),
        ("source_url", "https://www.fmjfee.com/", ".gov"),
        ("source_title", "", "source_title is required"),
        ("verified_date", None, "verified_date is required"),
        ("verified_date", "", "verified_date is required"),
        ("verified_date", "yesterday", "verified_date invalid"),
        ("verified_date", "2999-01-01", "future"),
    ],
)
def test_fails_on_incomplete_entry(tmp_path, capsys, field, value, message):
    data = sample_dataset()
    data["entries"][2][field] = value
    write(tmp_path, data)
    assert main([], data_dir=tmp_path) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out and message in out and "get-i-20" in out


def test_fails_on_missing_field(tmp_path, capsys):
    data = sample_dataset()
    del data["entries"][0]["verified_date"]
    write(tmp_path, data)
    assert main([], data_dir=tmp_path) == 1
    assert "sevp-school" in capsys.readouterr().out


def test_reports_every_bad_entry(tmp_path, capsys):
    data = sample_dataset()
    for e in data["entries"]:
        e["source_url"] = ""
    write_complete(tmp_path)
    write(tmp_path, data)
    assert main([], data_dir=tmp_path) == 1
    assert "4 citation problem(s)" in capsys.readouterr().out


def test_scans_every_file(tmp_path, capsys):
    write(tmp_path, sample_dataset(), "a.json")
    bad = sample_dataset()
    bad["entries"][0]["source_url"] = None
    write(tmp_path, bad, "b.json")
    assert main([], data_dir=tmp_path) == 1
    assert "b.json" in capsys.readouterr().out


def test_fails_on_schema_problem(tmp_path, capsys):
    data = sample_dataset()
    data["entries"][3]["step_order"] = 5
    write(tmp_path, data)
    assert main([], data_dir=tmp_path) == 1
    assert "no gaps" in capsys.readouterr().out


def test_fails_on_invalid_json(tmp_path, capsys):
    (tmp_path / "f1.json").write_text("{not json", encoding="utf-8")
    assert main([], data_dir=tmp_path) == 1
    assert "cannot read file" in capsys.readouterr().out


def test_fails_when_no_files(tmp_path, capsys):
    assert main([], data_dir=tmp_path) == 1
    assert "no data files" in capsys.readouterr().out


def test_fails_when_a_visa_type_has_no_file(tmp_path, capsys):
    write(tmp_path, sample_dataset("F-1"))
    assert main([], data_dir=tmp_path) == 1
    assert "H-1B: no data file found" in capsys.readouterr().out


def test_fails_when_a_visa_type_is_in_two_files(tmp_path, capsys):
    write_complete(tmp_path)
    write(tmp_path, sample_dataset("H-1B"), "h1b-copy.json")
    assert main([], data_dir=tmp_path) == 1
    assert "H-1B: defined in more than one file" in capsys.readouterr().out


@pytest.mark.parametrize("name,visa", [("f1.json", "F-1"), ("h1b.json", "H-1B")])
def test_incomplete_entry_fails_for_either_visa_type(tmp_path, capsys, name, visa):
    write_complete(tmp_path)
    bad = sample_dataset(visa)
    bad["entries"][1]["verified_date"] = None
    write(tmp_path, bad, name)
    assert main([], data_dir=tmp_path) == 1
    out = capsys.readouterr().out
    assert f"{name} [form-i-20]: verified_date is required" in out


def test_real_dataset_passes(capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "F-1:" in out and "H-1B:" in out


def test_cli_exits_nonzero_on_failure(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    backend = Path(__file__).resolve().parent.parent
    res = subprocess.run(
        [sys.executable, "-c",
         f"import sys; from pathlib import Path; from scripts.check_citations import main; "
         f"sys.exit(main([], data_dir=Path({str(tmp_path)!r})))"],
        cwd=backend, capture_output=True, text=True,
    )
    assert res.returncode == 1 and "FAIL" in res.stdout


def test_stale_entries_are_warned_about_and_fail_only_when_strict(tmp_path, capsys):
    from datetime import date, timedelta

    write_complete(tmp_path)
    later = date.today() + timedelta(days=400)  # every entry is now over 180 days old
    assert main([], data_dir=tmp_path, today=later) == 0
    out = capsys.readouterr().out
    assert "WARNING" in out and "not re-checked in over 180 days" in out and "visas.json [TN]" in out
    assert main(["--strict-freshness"], data_dir=tmp_path, today=later) == 1
    assert "stale:" in capsys.readouterr().out


def test_fresh_entries_give_no_warning(tmp_path, capsys):
    write_complete(tmp_path)
    assert main([], data_dir=tmp_path) == 0
    assert "WARNING" not in capsys.readouterr().out


@pytest.mark.parametrize("status,final,expected", [
    (200, "https://www.uscis.gov/a", "ok"), (200, "https://www.uscis.gov/b", "moved"), (404, "https://www.uscis.gov/a", "broken"),
    (403, "https://travel.state.gov/a", "blocked"), (429, "https://www.uscis.gov/a", "blocked"),
])
def test_link_check_classifies_responses(status, final, expected):
    from scripts.check_links import classify, cited_urls

    url = final if expected == "blocked" else "https://www.uscis.gov/a"
    assert classify(status, final, url) == expected
    assert len(cited_urls()) >= 30
