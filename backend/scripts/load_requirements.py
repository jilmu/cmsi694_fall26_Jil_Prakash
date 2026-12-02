"""Load the requirements data files into the visa_requirements table.

Usage (from backend/):
    python -m scripts.load_requirements            # all files in data/requirements/
    python -m scripts.load_requirements f1.json    # one file

Each file is validated first; then all existing rows for that visa type are
replaced in a single transaction, so re-running is safe.
"""
import asyncio
import sys
from pathlib import Path

from pydantic import ValidationError
from sqlmodel import delete

from database.connection import AsyncSessionLocal, close_db, init_db
from database.models import VisaRequirement
from schemas.requirements import RequirementDataset
from scripts.dataset import DATA_DIR, dataset_files, load_dataset


async def replace_dataset(session, ds: RequirementDataset) -> None:
    """Replace every row for the dataset's visa type. Caller owns the transaction."""
    await session.execute(delete(VisaRequirement).where(VisaRequirement.visa_type == ds.visa_type))
    session.add_all(VisaRequirement(visa_type=ds.visa_type, **e.model_dump()) for e in ds.entries)


async def load(paths: list[Path]) -> int:
    datasets = []
    for path in paths:
        try:
            datasets.append((path, load_dataset(path)))
        except (ValidationError, ValueError) as exc:
            print(f"FAILED {path.name}: {exc}", file=sys.stderr)
            return 1

    await init_db()
    try:
        async with AsyncSessionLocal() as session, session.begin():
            for path, ds in datasets:
                await replace_dataset(session, ds)
                print(f"Loaded {len(ds.entries)} {ds.visa_type.value} entries from {path.name}")
    finally:
        await close_db()
    return 0


def main(argv: list[str]) -> int:
    paths = [DATA_DIR / a for a in argv] if argv else dataset_files()
    if not paths:
        print(f"No data files found in {DATA_DIR}", file=sys.stderr)
        return 1
    return asyncio.run(load(paths))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
