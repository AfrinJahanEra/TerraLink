"""Turns text into vectors for document search with Gemini's embedding model (docs/DOCUMENT_SEARCH.md).

Passages and questions are embedded with different task types (RETRIEVAL_DOCUMENT and RETRIEVAL_QUERY), which is how the
model is meant to be used: a short question and the long passage that answers it end up close together.

The calls are blocking, like the rest of the Gemini code: services run them with asyncio.to_thread.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Sequence
from typing import Any, Protocol

from app.core.config import Settings
from app.integrations.gemini_keys import GeminiKeys

log = logging.getLogger("terralink.embeddings")

# The table column is vector(768) (migration 20260101001900). Changing this means a migration and re-reading every file.
DIMENSIONS = 768
# The API takes up to 100 texts at once; fewer keeps one request small enough to retry cheaply.
BATCH_SIZE = 50
RETRY_CODES = {429, 500, 503, 504}


class EmbeddingUnavailable(Exception):
    """Gemini could not be reached or kept refusing (quota). The ingest job tries again later."""


class Embedder(Protocol):
    model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def unit_length(vector: list[float]) -> list[float]:
    """A 768-number answer is a cut of the 3072-number one, which is no longer length 1: put it back."""
    norm = math.sqrt(sum(x * x for x in vector))
    return [x / norm for x in vector] if norm else vector


class GeminiEmbedder:
    def __init__(
        self,
        *,
        api_key: str | Sequence[str],
        model: str = "gemini-embedding-001",
        client: Any = None,
        make_client: Callable[[str], Any] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        retries: int = 5,
    ):
        self.model = model
        self._keys = GeminiKeys(api_key, model=model, client=client, make_client=make_client)
        self._sleep = sleep
        self._retries = retries

    @classmethod
    def from_settings(cls, settings: Settings) -> GeminiEmbedder | None:
        keys = settings.gemini_api_key_chain
        return cls(api_key=keys, model=settings.gemini_embedding_model) if keys else None

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        from google.genai import errors, types

        config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=DIMENSIONS)
        for attempt in range(self._retries + 1):
            try:
                # Every key is tried before this counts as one failed attempt (app/integrations/gemini_keys.py).
                response = self._keys.call(
                    lambda client: client.models.embed_content(model=self.model, contents=texts, config=config)
                )
                vectors = [unit_length(list(item.values)) for item in response.embeddings or []]
                if len(vectors) != len(texts) or any(len(v) != DIMENSIONS for v in vectors):
                    raise EmbeddingUnavailable("Gemini returned embeddings of an unexpected shape.")
                return vectors
            except errors.APIError as error:
                # The free key is shared and rate limited: 429 is expected during a big upload, so wait and try again.
                if error.code not in RETRY_CODES or attempt == self._retries:
                    raise EmbeddingUnavailable(f"Gemini embeddings failed ({error.code}).") from error
                delay = 2.0 * 2**attempt
                log.warning("Gemini embeddings answered %s; retrying in %.0f s", error.code, delay)
                self._sleep(delay)
        raise EmbeddingUnavailable("Gemini embeddings failed.")  # unreachable: the loop returns or raises

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            vectors.extend(self._embed(texts[start : start + BATCH_SIZE], "RETRIEVAL_DOCUMENT"))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]
