"""Retrieval agent (story 5): the most relevant requirement chunks for a question, or nothing.

A chunk is returned only if its cosine similarity reaches `min_score`; when no chunk
does, the result is empty ("not found") rather than a list of weak matches. The
threshold was tuned on tests/retrieval_questions.py (in-scope vs out-of-scope).
"""
from dataclasses import dataclass
from typing import Sequence, Union

from agents.embeddings import Embedder
from agents.vector_store import Chunk, VectorStore
from config import settings
from schemas.requirements import VisaType

_CHECKLIST_VISAS = {v.value for v in VisaType}

# Keep chunks close to the best one; drops a long tail of loosely related entries.
RELATIVE_CUTOFF = 0.15
# A catalog visa has at most ~9 short chunks: pass all the relevant ones, so "what does the
# EB-3 require?" sees every worker group instead of just the closest one (live testing).
CATALOG_K = 10
RELATED_SLOTS = 2


@dataclass(frozen=True)
class Retrieval:
    question: str
    visa_type: str
    chunks: list[Chunk]
    best_score: float

    @property
    def found(self) -> bool:
        return bool(self.chunks)


async def retrieve(
    question: str,
    visa_type: Union[str, Sequence[str]],
    *,
    embedder: Embedder,
    store: VectorStore,
    k: int = settings.retrieval_top_k,
    min_score: float = settings.retrieval_min_score,
    related: Sequence[str] = (),
) -> Retrieval:
    """Search one visa's chunks, or several ("TN vs H-1B") with the results merged by score."""
    types = [visa_type] if isinstance(visa_type, str) else list(dict.fromkeys(visa_type))
    [vector] = embedder.embed([question])
    candidates: list[Chunk] = []
    for vt in types:
        candidates += await store.search(vt, vector, k if vt in _CHECKLIST_VISAS else max(k, CATALOG_K))
    if related and len(types) == 1:
        # Closely related catalog entries compete on score with the visa's own chunks; the
        # usual cutoff keeps only those about as relevant as the best one.
        for vt in related:
            candidates += await store.search(vt, vector, k)
    candidates.sort(key=lambda c: c.score, reverse=True)
    best = candidates[0].score if candidates else 0.0
    if len(types) > 1:
        # Comparing visas: keep the best chunks of each, so one visa can't crowd out the other.
        per_type = max(2, k // len(types))
        candidates = [c for vt in types for c in [x for x in candidates if x.visa_type == vt][:per_type]]
        candidates.sort(key=lambda c: c.score, reverse=True)
        chunks = [c for c in candidates if c.score >= min_score]
    elif types[0] not in _CHECKLIST_VISAS:
        chunks = [c for c in candidates if c.score >= min_score]
    else:
        kept = [c for c in candidates if c.score >= min_score and c.score >= best - RELATIVE_CUTOFF]
        # Up to RELATED_SLOTS places for related entries that clear the cutoff, so seven
        # close F-1 chunks can't push out the one OPT chunk that answers "work after I graduate?".
        rel = [c for c in kept if c.visa_type in related][:RELATED_SLOTS]
        own = [c for c in kept if c.visa_type not in related][: k - len(rel)]
        chunks = sorted(own + rel, key=lambda c: c.score, reverse=True)
    return Retrieval(question=question, visa_type=" / ".join(types), chunks=chunks, best_score=best)
