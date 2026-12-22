"""The question bank as the Interviewer's retriever (implements QuestionRetriever)."""

import logging
import uuid
from collections.abc import Callable

from sqlalchemy.orm import Session

from dojo.ai.embeddings import Embedder
from dojo.ai.interview.references import ReferenceQuestion
from dojo.modules.question_bank.search import search_questions

logger = logging.getLogger(__name__)

# Measured with nomic-embed-text on the seed bank: relevant matches score 0.62 to
# 0.75, unrelated queries ("cooking pasta") still reach 0.52 to 0.58.
MIN_SIMILARITY = 0.60
MAX_GAP = 0.05  # keep only references close to the best one

Translator = Callable[[str], str]


class BankRetriever:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        embedder: Embedder,
        translate: Translator | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.embedder = embedder
        # The bank and the embedding model are English: a French topic is
        # translated first (query rewriting), or it matches poorly.
        self.translate = translate

    def similar(
        self,
        query: str,
        *,
        category: str | None,
        difficulty: str,
        language: str,
        exclude: list[str],
        limit: int,
    ) -> list[ReferenceQuestion]:
        if language != "en" and self.translate is not None:
            try:
                query = self.translate(query) or query
            except Exception:
                logger.warning("Query translation failed, searching with the original")
        # Its own short session: the graph runs outside the request's transaction.
        with self.session_factory() as db:
            hits = search_questions(
                db,
                self.embedder,
                query,
                category=category,
                difficulty=difficulty,
                exclude=[uuid.UUID(i) for i in exclude],
                limit=limit,
                min_similarity=MIN_SIMILARITY,
                max_gap=MAX_GAP,
            )
            return [
                ReferenceQuestion(
                    id=str(h.question.id),
                    text=h.question.text,
                    key_points=list(h.question.key_points),
                    similarity=h.similarity,
                )
                for h in hits
            ]
