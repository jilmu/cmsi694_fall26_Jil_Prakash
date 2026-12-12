"""Test doubles for the Sprint 4 agents: a scripted LLM and a tiny deterministic embedder."""
import hashlib
import math
import re
from typing import Callable, Sequence, Union

from agents.embeddings import chunk_text
from agents.llm import LLMError
from agents.vector_store import Chunk, InMemoryVectorStore
from scripts.dataset import dataset_files, load_dataset

Reply = Union[dict, str, Exception, Callable[[str, str], Union[dict, str]]]


class ScriptedLLM:
    """Returns queued replies in order. A reply can be a dict (JSON), a str, an exception to
    raise, or a function of (system, user). Every call is recorded in `calls`."""

    def __init__(self, *replies: Reply) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def _next(self, system: str, user: str):
        self.calls.append({"system": system, "user": user})
        if not self.replies:
            raise AssertionError(f"unexpected LLM call #{len(self.calls)}: {user[:200]}")
        reply = self.replies.pop(0)
        if callable(reply) and not isinstance(reply, Exception):
            reply = reply(system, user)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def json(self, *, system: str, user: str, schema: dict, effort: str = "low") -> dict:
        reply = self._next(system, user)
        if not isinstance(reply, dict):
            raise LLMError(f"invalid JSON from model: {reply!r}")
        return reply

    async def text(self, *, system: str, user: str, effort: str = "low") -> str:
        return str(self._next(system, user))


def profile_json(**fields) -> dict:
    """An interpretation-agent reply with every field present (null unless given)."""
    base = {k: None for k in ("nationality", "current_status", "intent", "school", "program", "job_title", "offer_status",
                              "h1b_sponsor", "question", "needs_clarification")}
    return {**base, "visa_types_mentioned": [], "wants_alternatives": False, "excluded_visas": [],
            "wants_best_option": False, **fields}


class HashEmbedder:
    """Bag-of-words hashing embedder: fast, deterministic, no model download.
    Good enough for plumbing tests; retrieval quality is tested with the real model."""

    model_name = "test-hash-embedder"
    dims = 384  # same as the real model, so vectors fit the pgvector column

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * self.dims
            for word in re.findall(r"[a-z0-9]+", t.lower()):
                v[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dims] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out


def dataset_chunks() -> list[Chunk]:
    chunks = []
    for path in dataset_files():
        ds = load_dataset(path)
        for e in ds.entries:
            chunks.append(Chunk(
                visa_type=ds.visa_type.value, slug=e.slug, category=e.category.value, title=e.title,
                text=e.text, purpose=e.purpose, source_url=e.source_url, source_title=e.source_title,
                verified_date=e.verified_date,
            ))
    return chunks


def knowledge_chunks() -> list[Chunk]:
    """Everything the assistant can search: both checklists plus the visa catalog."""
    from services.catalog import catalog_chunks

    return dataset_chunks() + catalog_chunks()


def memory_store(embedder) -> InMemoryVectorStore:
    """The real dataset and visa catalog, embedded with `embedder`, in an in-memory store."""
    chunks = knowledge_chunks()
    vectors = embedder.embed([chunk_text(c.visa_type, c.category, c.title, c.text, c.purpose) for c in chunks])
    return InMemoryVectorStore(list(zip(chunks, vectors)))
