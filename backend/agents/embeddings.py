"""Embeddings for the requirements data (Sprint 4, story 4).

Uses a local all-MiniLM-L6-v2 model (384 dimensions) so no extra API key is needed
and the same text always gives the same vector. Since Sprint 5 it runs on fastembed
(ONNX) instead of sentence-transformers/PyTorch: identical vectors, ~1/5 the memory,
which lets the API fit a 512 MB free hosting instance.
"""
import hashlib
import math
from dataclasses import dataclass
from functools import cached_property
from typing import Optional, Protocol, Sequence

from config import settings


class Embedder(Protocol):
    model_name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Unit-length vectors, one per text."""
        ...


@dataclass
class FastEmbedEmbedder:
    model_name: str = settings.embedding_model

    @cached_property
    def _model(self):
        from fastembed import TextEmbedding  # loads the ONNX model on first use

        return TextEmbedding(self.model_name)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out = []
        for v in self._model.embed(list(texts)):
            norm = math.sqrt(float((v * v).sum())) or 1.0
            out.append([float(x) / norm for x in v])
        return out


_default: Optional[Embedder] = None


def get_embedder() -> Embedder:
    global _default
    if _default is None:
        _default = FastEmbedEmbedder()
    return _default


CATEGORY_NAMES = {"eligibility": "eligibility requirement", "document": "required document", "process_step": "application step",
                  "catalog": "information"}


def chunk_text(visa_type: str, category: str, title: str, text: str, purpose: Optional[str]) -> str:
    """The text that gets embedded for one requirement entry."""
    parts = [f"{visa_type} visa {CATEGORY_NAMES.get(category, category)}: {title}.", text]
    if category == "catalog":
        # The full name ("OPT: Optional Practical Training for F-1 students") tells the model
        # what a bare code means; "can I work after I graduate?" didn't find OPT without it.
        from services.catalog import get

        entry = get(visa_type)
        if entry:
            parts.insert(0, f"{entry.name}.")
    if purpose:
        parts.append(f"Why it's needed: {purpose}")
    return " ".join(parts)


def content_hash(model_name: str, chunk: str) -> str:
    return hashlib.sha256(f"{model_name}\n{chunk}".encode()).hexdigest()
