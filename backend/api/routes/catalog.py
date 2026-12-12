"""Visa catalog endpoints (post-Sprint 5): every common U.S. visa, grouped by category, each cited."""
from fastapi import APIRouter, HTTPException

from schemas.catalog import CATEGORY_LABELS, CatalogCategory, CatalogEntry, CatalogOut
from services.catalog import load_catalog, resolve

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


@router.get("", response_model=CatalogOut)
async def list_catalog() -> CatalogOut:
    """All catalog entries, grouped by category in a fixed order."""
    entries = load_catalog().entries
    categories = [
        {"key": c.value, "label": CATEGORY_LABELS[c], "entries": [e for e in entries if e.category == c]}
        for c in CatalogCategory
    ]
    return CatalogOut(categories=[c for c in categories if c["entries"]], count=len(entries))


@router.get("/{code}", response_model=CatalogEntry)
async def get_entry(code: str) -> CatalogEntry:
    """One catalog entry. Accepts the usual spellings ("tn", "L1A", "o-1")."""
    codes = resolve(code)
    if len(codes) != 1:
        raise HTTPException(status_code=404, detail=f"No visa in the catalog matches '{code}'")
    return next(e for e in load_catalog().entries if e.code == codes[0])
