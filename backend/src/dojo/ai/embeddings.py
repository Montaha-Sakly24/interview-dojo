"""Turns text into vectors for semantic search, with a local Ollama model.

nomic-embed-text expects a task prefix: documents (the stored questions) and
queries (what we search with) are embedded differently, which improves retrieval.
"""

import logging
from functools import lru_cache
from typing import Protocol

from langchain_ollama import OllamaEmbeddings

from dojo.core.config import get_settings
from dojo.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)

EMBEDDING_DIMENSIONS = 768  # nomic-embed-text


class Embedder(Protocol):
    model_name: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class OllamaEmbedder:
    def __init__(self, model: str, base_url: str) -> None:
        self.model_name = model
        self._client = OllamaEmbeddings(model=model, base_url=base_url)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        try:
            return self._client.embed_documents([f"search_document: {t}" for t in texts])
        except Exception as exc:
            logger.exception("Embedding failed")
            raise ServiceUnavailableError(
                f"The embedding model is unavailable. Run: ollama pull {self.model_name}"
            ) from exc

    def embed_query(self, text: str) -> list[float]:
        try:
            return self._client.embed_query(f"search_query: {text}")
        except Exception as exc:
            logger.exception("Embedding failed")
            raise ServiceUnavailableError(
                f"The embedding model is unavailable. Run: ollama pull {self.model_name}"
            ) from exc


@lru_cache
def get_embedder() -> Embedder:
    """FastAPI dependency; tests override it with a deterministic fake."""
    settings = get_settings()
    if settings.ai_backend == "offline":
        from dojo.ai.offline import OfflineEmbedder

        return OfflineEmbedder()
    return OllamaEmbedder(settings.ollama_embedding_model, settings.ollama_base_url)


def translate_to_english(text: str) -> str:
    """Query rewriting for retrieval: a short topic, translated by the chat model."""
    from dojo.ai.llm.client import get_chat_model

    reply = get_chat_model(temperature=0.0).invoke(
        [
            (
                "system",
                "Translate this job interview topic into English. "
                "Reply with the translation only, no quotes.",
            ),
            ("human", text),
        ]
    )
    return " ".join(str(reply.content).split()).strip("\"'")[:200]
