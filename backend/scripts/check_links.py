"""Check that every official source page VisaPath cites still loads (post-Sprint 5).

Usage (from backend/):
    python -m scripts.check_links

One polite request per unique URL (checklists and visa catalog), with a short pause
between them. A page that moved or disappeared (404, 410, a redirect to a different
page) needs its entries re-checked. A site that refuses automated requests (403, 429)
is reported as "blocked", not broken: check those pages in a browser. Exits 1 if any
page is broken. Not run in CI, so builds never depend on government sites being up.
"""
import json
import sys
import time

import httpx

from scripts.dataset import dataset_files
from services.catalog import CATALOG_PATH

USER_AGENT = "VisaPath-link-check/1.0 (course project; checks cited official pages)"
PAUSE_SECONDS = 1.0


def cited_urls() -> dict[str, int]:
    """URL -> number of entries citing it."""
    counts: dict[str, int] = {}
    for path in [*dataset_files(), CATALOG_PATH]:
        for e in json.loads(path.read_text(encoding="utf-8")).get("entries", []):
            counts[e["source_url"]] = counts.get(e["source_url"], 0) + 1
    return counts


def classify(status: int, final_url: str, url: str) -> str:
    if status in (403, 429):
        return "blocked"
    if status >= 400:
        return "broken"
    if final_url.rstrip("/") != url.rstrip("/"):
        return "moved"
    return "ok"


def main() -> int:
    urls = cited_urls()
    broken = 0
    with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=20) as client:
        for i, (url, entries) in enumerate(sorted(urls.items())):
            if i:
                time.sleep(PAUSE_SECONDS)
            try:
                res = client.get(url)
                result = classify(res.status_code, str(res.url), url)
                detail = f"{res.status_code}" + (f" -> {res.url}" if result == "moved" else "")
            except httpx.HTTPError as exc:
                result, detail = "broken", type(exc).__name__
            broken += result == "broken"
            print(f"{result:8} {detail:6} {url} ({entries} entr{'y' if entries == 1 else 'ies'})")
    print(f"{len(urls)} pages checked, {broken} broken")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
