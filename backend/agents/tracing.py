"""Tracing across agents (Sprint 5, story 5).

Every stage of every request is recorded under the session ID and a request ID, with
its status, duration and a summary of its input and output. Events are written to the
trace_events table at the end of the request and also logged as one JSON line each
(logger "visapath.trace"), so a run can be followed in the server log too.

Data minimization: traces are for debugging the pipeline, not for keeping a copy of
what people said. Raw user messages are never stored here - only their length and a
short hash. Free-text profile answers (school, program, job title) are stored as
"<provided>", and those values plus e-mail addresses and phone numbers are masked
in any text that is kept (rewritten questions, answers). Coded values that drive the
pipeline (intent, offer status, nationality code) are kept. Old events are deleted
after settings.trace_retention_days (scripts/traces.py --prune).
"""
import hashlib
import json
import logging
import re
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete

from config import settings
from database.models import TraceEvent

logger = logging.getLogger("visapath.trace")

FREE_TEXT_FIELDS = ("school", "program", "job_title")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


def message_fingerprint(message: str) -> dict:
    return {"chars": len(message), "sha256": hashlib.sha256(message.encode()).hexdigest()[:12]}


def profile_summary(profile: dict) -> dict:
    return {k: ("<provided>" if k in FREE_TEXT_FIELDS else v) for k, v in sorted(profile.items())}


@dataclass
class Tracer:
    session_id: uuid.UUID
    request_id: uuid.UUID = field(default_factory=uuid.uuid4)
    events: list[TraceEvent] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)  # free-text answers to mask in kept text

    def scrub(self, text: Optional[str]) -> Optional[str]:
        if text is None:
            return None
        for value in sorted(self.secrets, key=len, reverse=True):
            if len(value) >= 3:
                text = re.sub(re.escape(value), "<redacted>", text, flags=re.IGNORECASE)
        return _PHONE.sub("<phone>", _EMAIL.sub("<email>", text))

    def remember_profile(self, profile: dict) -> None:
        self.secrets = [str(profile[k]) for k in FREE_TEXT_FIELDS if profile.get(k)]

    def record(self, stage: str, status: str, duration_ms: int = 0, **detail: Any) -> None:
        event = TraceEvent(
            session_id=self.session_id, request_id=self.request_id, seq=len(self.events) + 1,
            stage=stage, status=status, duration_ms=duration_ms, detail=json.loads(json.dumps(detail, default=str)),
        )
        self.events.append(event)
        logger.info(json.dumps({
            "session_id": str(self.session_id), "request_id": str(self.request_id), "seq": event.seq,
            "stage": stage, "status": status, "ms": duration_ms, **event.detail,
        }, default=str))

    @contextmanager
    def stage(self, name: str) -> Iterator[dict]:
        """Time a stage. The caller fills the yielded dict: status (default ok) and detail fields."""
        info: dict = {}
        start = time.perf_counter()
        try:
            yield info
        except Exception as exc:
            info.setdefault("status", "error")
            info["error"] = f"{type(exc).__name__}: {self.scrub(str(exc))[:300]}"
            raise
        finally:
            ms = int((time.perf_counter() - start) * 1000)
            status = info.pop("status", "ok")
            self.record(name, status, ms, **info)

    async def flush(self, session: AsyncSession) -> None:
        """Persist this request's events. Tracing must never break a reply."""
        if not self.events:
            return
        try:
            async with session.begin_nested():
                session.add_all(self.events)
        except Exception:
            logger.exception("could not store trace events for request %s", self.request_id)


async def prune(session: AsyncSession, days: int = settings.trace_retention_days) -> int:
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    result = await session.execute(delete(TraceEvent).where(TraceEvent.created_at < cutoff))
    return result.rowcount or 0
