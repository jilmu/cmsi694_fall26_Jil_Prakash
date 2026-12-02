"""Read pipeline traces from the database (Sprint 5, story 5).

Usage (from backend/):
    python -m scripts.traces --session <session-id>   # every request in one conversation
    python -m scripts.traces --failed                 # recent failed verifications
    python -m scripts.traces --errors                 # recent stage errors
    python -m scripts.traces --prune                  # delete events older than TRACE_RETENTION_DAYS
"""
import argparse
import asyncio
import json
import sys
import uuid

from sqlmodel import select

from agents.tracing import prune
from database.connection import AsyncSessionLocal, close_db
from database.models import TraceEvent


def show(events: list[TraceEvent]) -> None:
    request = None
    for e in events:
        if e.request_id != request:
            request = e.request_id
            print(f"\nrequest {e.request_id}  session {e.session_id}  {e.created_at:%Y-%m-%d %H:%M:%S}")
        detail = json.dumps(e.detail, ensure_ascii=False)
        print(f"  {e.seq:>2}. {e.stage:<10} {e.status:<14} {e.duration_ms:>6} ms  {detail[:220]}")


async def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--session", type=uuid.UUID)
    g.add_argument("--failed", action="store_true")
    g.add_argument("--errors", action="store_true")
    g.add_argument("--prune", action="store_true")
    p.add_argument("--limit", type=int, default=50)
    args = p.parse_args(argv)
    try:
        async with AsyncSessionLocal() as db:
            if args.prune:
                async with db.begin():
                    print(f"Deleted {await prune(db)} old trace events")
                return 0
            query = select(TraceEvent)
            if args.session:
                query = query.where(TraceEvent.session_id == args.session).order_by(TraceEvent.created_at, TraceEvent.seq)
            else:
                status = "verify_failed" if args.failed else "error"
                failed_requests = select(TraceEvent.request_id).where(TraceEvent.status == status).order_by(TraceEvent.created_at.desc()).limit(args.limit)
                query = query.where(TraceEvent.request_id.in_(failed_requests)).order_by(TraceEvent.created_at, TraceEvent.seq)
            events = (await db.execute(query)).scalars().all()
            if not events:
                print("No matching trace events.")
            show(events)
    finally:
        await close_db()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
