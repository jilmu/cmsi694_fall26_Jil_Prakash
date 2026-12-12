"""Fail if any requirement entry is missing citation data.

Usage (from backend/):
    python -m scripts.check_citations          # scan data/requirements/*.json and data/catalog/visas.json
    python -m scripts.check_citations --db     # also scan the visa_requirements table

Every entry needs an https source_url on a .gov domain, a source_title, and a
verified_date that is a real date not in the future. Every supported visa type
(F-1, H-1B) must have exactly one data file. Exits 1 on any problem.
"""
import asyncio
import json
import sys
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from schemas.catalog import Catalog
from schemas.requirements import RequirementDataset, VisaType, check_source_url, check_verified_date
from scripts.dataset import DATA_DIR, dataset_files
from services.catalog import CATALOG_PATH


def check_entry(label: str, entry: dict) -> list[str]:
    problems = []
    try:
        check_source_url(entry.get("source_url"))
    except ValueError as exc:
        problems.append(f"{label}: {exc}")

    title = entry.get("source_title")
    if not isinstance(title, str) or not title.strip():
        problems.append(f"{label}: source_title is required")

    raw_date = entry.get("verified_date")
    if raw_date in (None, ""):
        problems.append(f"{label}: verified_date is required")
    else:
        try:
            parsed = raw_date if isinstance(raw_date, date) else date.fromisoformat(str(raw_date))
            check_verified_date(parsed)
        except ValueError as exc:
            problems.append(f"{label}: verified_date invalid ({exc})")
    return problems


def read_file(path: Path) -> tuple[object, list[str]]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), []
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"{path.name}: cannot read file ({exc})"]


def check_file(path: Path, data: object = None) -> list[str]:
    if data is None:
        data, problems = read_file(path)
        if problems:
            return problems

    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        return [f"{path.name}: no entries found"]

    problems = []
    for i, entry in enumerate(entries):
        slug = entry.get("slug", f"#{i}") if isinstance(entry, dict) else f"#{i}"
        if not isinstance(entry, dict):
            problems.append(f"{path.name} [{slug}]: entry is not an object")
            continue
        problems += check_entry(f"{path.name} [{slug}]", entry)

    # Full schema validation catches everything else (duplicates, step order, ...).
    if not problems:
        try:
            RequirementDataset.model_validate(data)
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"])
                problems.append(f"{path.name} {loc}: {err['msg'].removeprefix('Value error, ')}")
    return problems


def check_catalog(path: Path) -> tuple[list[str], int]:
    """Every catalog entry needs the same citation as a checklist entry. Returns (problems, entries)."""
    data, problems = read_file(path)
    if problems:
        return problems, 0
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        return [f"{path.name}: no entries found"], 0
    for i, entry in enumerate(entries):
        code = entry.get("code", f"#{i}") if isinstance(entry, dict) else f"#{i}"
        if not isinstance(entry, dict):
            problems.append(f"{path.name} [{code}]: entry is not an object")
            continue
        problems += check_entry(f"{path.name} [{code}]", entry)
    if not problems:
        try:
            Catalog.model_validate(data)
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"])
                problems.append(f"{path.name} {loc}: {err['msg'].removeprefix('Value error, ')}")
    return problems, len(entries)


async def check_db() -> list[str]:
    from sqlmodel import select

    from database.connection import AsyncSessionLocal, close_db
    from database.models import VisaRequirement

    problems = []
    try:
        async with AsyncSessionLocal() as session:
            rows = (await session.execute(select(VisaRequirement))).scalars().all()
    finally:
        await close_db()
    if not rows:
        return ["database: visa_requirements is empty (run scripts.load_requirements)"]
    for r in rows:
        problems += check_entry(
            f"database [{r.visa_type.value} {r.slug}]",
            {"source_url": r.source_url, "source_title": r.source_title, "verified_date": r.verified_date},
        )
    return problems


def main(argv: list[str], data_dir: Path = DATA_DIR, catalog_path: Path = CATALOG_PATH) -> int:
    files = dataset_files(data_dir)
    if not files:
        print(f"FAIL: no data files in {data_dir}")
        return 1

    problems: list[str] = []
    files_by_type: dict[str, list[str]] = {}
    entry_counts: dict[str, int] = {}
    for path in files:
        data, read_problems = read_file(path)
        if read_problems:
            problems += read_problems
            continue
        problems += check_file(path, data)
        if isinstance(data, dict):
            vt = str(data.get("visa_type"))
            files_by_type.setdefault(vt, []).append(path.name)
            entries = data.get("entries")
            entry_counts[vt] = entry_counts.get(vt, 0) + (len(entries) if isinstance(entries, list) else 0)

    for vt in VisaType:
        names = files_by_type.get(vt.value, [])
        if not names:
            problems.append(f"{vt.value}: no data file found (every supported visa type needs one)")
        elif len(names) > 1:
            problems.append(f"{vt.value}: defined in more than one file ({', '.join(names)})")

    catalog_problems, catalog_count = check_catalog(catalog_path)
    problems += catalog_problems

    if "--db" in argv:
        problems += asyncio.run(check_db())

    if problems:
        print(f"FAIL: {len(problems)} citation problem(s)")
        for p in problems:
            print(f"  - {p}")
        return 1
    summary = ", ".join(f"{vt.value}: {entry_counts.get(vt.value, 0)} entries" for vt in VisaType)
    print(f"OK: every entry in {len(files)} file(s) has a .gov source and verified date ({summary}; "
          f"visa catalog: {catalog_count} entries)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
