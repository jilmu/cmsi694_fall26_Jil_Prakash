"""Shared helpers for reading the requirements data files."""
import json
from pathlib import Path

from schemas.requirements import RequirementDataset

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "requirements"


def dataset_files(data_dir: Path = DATA_DIR) -> list[Path]:
    return sorted(data_dir.glob("*.json"))


def load_dataset(path: Path) -> RequirementDataset:
    """Parse and fully validate one data file. Raises ValidationError / ValueError."""
    with path.open(encoding="utf-8") as f:
        return RequirementDataset.model_validate(json.load(f))
