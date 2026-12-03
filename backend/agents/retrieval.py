"""Retrieval agent (story 5): the most relevant requirement chunks for a question, or nothing.

A chunk is returned only if its cosine similarity reaches `min_score`; when no chunk
does, the result is empty ("not found") rather than a list of weak matches. The
threshold was tuned on tests/retrieval_questions.py (in-scope vs out-of-scope).
"""
from dataclasses import dataclass

from agents.embeddings import Embedder
from agents.vector_store import Chunk, VectorStore
from config import settings

# Keep chunks close to the best one; drops a long tail of loosely related entries.
RELATIVE_CUTOFF = 0.15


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
    visa_type: str,
    *,
    embedder: Embedder,
    store: VectorStore,
    k: int = settings.retrieval_top_k,
    min_score: float = settings.retrieval_min_score,
) -> Retrieval:
    [vector] = embedder.embed([question])
    candidates = await store.search(visa_type, vector, k)
    best = candidates[0].score if candidates else 0.0
    chunks = [c for c in candidates if c.score >= min_score and c.score >= best - RELATIVE_CUTOFF]
    return Retrieval(question=question, visa_type=visa_type, chunks=chunks, best_score=best)
