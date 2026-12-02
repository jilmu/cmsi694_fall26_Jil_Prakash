"""Smoke test for a running VisaPath deployment (Sprint 5, story 8). Standard library only.

    python3 scripts/smoke_test.py --api https://visapath-api.onrender.com --web https://visapath-web.onrender.com
    python3 scripts/smoke_test.py --api http://localhost:8000 --web http://localhost:3000 --with-llm

Waits up to --wait seconds for the API to wake up (free hosting sleeps when idle).
--with-llm also asks the assistant one real question (one Claude round-trip, a few cents).
Exits 1 if any check fails.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

RESULTS: list[tuple[bool, str]] = []


def request(method: str, url: str, body=None, headers=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read().decode()
            return res.status, dict(res.headers), raw
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode()


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((ok, name))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  - ' + detail if detail and not ok else ''}")
    return ok


def wait_for(api: str, seconds: int) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            status, _, _ = request("GET", f"{api}/health", timeout=30)
            if status == 200:
                return True
        except Exception:
            pass
        print("  waiting for the API to start...")
        time.sleep(10)
    return False


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--api", required=True)
    p.add_argument("--web", required=True)
    p.add_argument("--wait", type=int, default=240)
    p.add_argument("--with-llm", action="store_true")
    a = p.parse_args()
    api, web = a.api.rstrip("/"), a.web.rstrip("/")

    if not check("API is up (GET /health)", wait_for(api, a.wait), f"no answer from {api} within {a.wait}s"):
        return 1
    _, _, raw = request("GET", f"{api}/health")
    check("database is healthy", json.loads(raw).get("database") == "healthy", raw)

    status, _, raw = request("GET", f"{api}/api/requirements")
    counts = {v["visa_type"]: v["entry_count"] for v in json.loads(raw).get("visa_types", [])} if status == 200 else {}
    check("F-1 and H-1B data loaded", counts.get("F-1", 0) > 0 and counts.get("H-1B", 0) > 0, str(counts))

    status, _, raw = request("GET", f"{api}/api/requirements/H-1B")
    items = [] if status != 200 else [i for g in ("eligibility", "documents", "process_steps") for i in json.loads(raw)[g]]
    check("every H-1B item cites a .gov source with a date",
          bool(items) and all(i["source_url"].startswith("https://") and ".gov" in i["source_url"] and i["verified_date"] for i in items))

    status, _, raw = request("POST", f"{api}/api/intake", {
        "nationality": "IN", "current_status": "in_home_country", "intent": "study",
        "school": "Arizona State University", "program": "M.S. Data Science",
    })
    profile_id = json.loads(raw).get("id") if status == 201 else None
    check("intake form submission is stored", bool(profile_id), f"{status} {raw[:200]}")
    if profile_id:
        status, _, raw = request("GET", f"{api}/api/match/{profile_id}")
        check("student profile matches F-1", status == 200 and json.loads(raw).get("visa_type") == "F-1", raw[:200])

    status, _, raw = request("POST", f"{api}/api/assistant/message", {"message": "What are my chances in the H-1B lottery?"})
    body = json.loads(raw) if status == 200 else {}
    check("assistant declines approval-odds questions", body.get("kind") == "declined", raw[:200])

    status, headers, _ = request("OPTIONS", f"{api}/api/assistant/message", headers={
        "Origin": web, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type",
    })
    allowed = {k.lower(): v for k, v in headers.items()}.get("access-control-allow-origin")
    check(f"API accepts browser requests from {web} (CORS)", allowed == web, f"status {status}, allow-origin {allowed!r}")

    if a.with_llm:
        status, _, raw = request("POST", f"{api}/api/assistant/message", {
            "message": "I'm a Brazilian engineer on a student visa and Google offered me a job. How long can I stay on an H-1B?",
        }, timeout=180)
        body = json.loads(raw) if status == 200 else {}
        check("assistant matches H-1B and gives a verified, cited answer",
              body.get("kind") == "answer" and (body.get("match") or {}).get("visa_type") == "H-1B" and body.get("citations")
              and (body.get("verification") or {}).get("status") in {"verified", "regenerated"}, raw[:300])

    # /intake and /chat read URL parameters, so their server HTML is only the app shell
    # (the content renders in the browser); for those, check the shell.
    for path, marker in [("/", "Find your U.S. visa path"), ("/intake", "VisaPath"), ("/chat", "VisaPath"),
                         ("/about", "About VisaPath"), (f"/results/{profile_id or 'x'}", "VisaPath")]:
        status, _, html = request("GET", f"{web}{path}", headers={"Accept": "text/html"})
        check(f"page {path} loads", status == 200 and marker in html, f"status {status}")

    failed = [name for ok, name in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
