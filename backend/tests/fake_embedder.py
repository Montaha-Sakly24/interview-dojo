"""A deterministic embedder for tests: no Ollama needed.

Each word is hashed to one of the 768 dimensions (bag of words), then the vector
is normalized. Texts that share words get a high cosine similarity, so search
behaves like the real thing on small, clear examples.
"""

import hashlib
import math
import re

from dojo.ai.embeddings import EMBEDDING_DIMENSIONS

STOP_WORDS = {"a", "an", "and", "the", "of", "to", "in", "how", "what", "you", "do", "is", "for"}


def _vector(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in STOP_WORDS:
            continue
        index = int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS
        vector[index] += 1.0
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector] if any(vector) else [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)


class FakeEmbedder:
    def __init__(self, model_name: str = "fake-embed") -> None:
        self.model_name = model_name
        self.documents: list[str] = []
        self.queries: list[str] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.documents.extend(texts)
        return [_vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return _vector(text)
