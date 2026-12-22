"""Semantic search over the question bank: pgvector finds, code re-ranks."""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from dojo.ai.embeddings import Embedder
from dojo.ai.interview.settings import Difficulty
from dojo.modules.question_bank.models import BankQuestion
from dojo.modules.question_bank.repository import QuestionBankRepository

LEVELS = [Difficulty.BEGINNER, Difficulty.INTERMEDIATE, Difficulty.ADVANCED]
DIFFICULTY_PENALTY = 0.04  # per level of distance from the requested difficulty
ROLE_BONUS = 0.03  # the question was written for this role
CANDIDATES = 4  # fetch this many times the limit, then re-rank


@dataclass
class SearchHit:
    question: BankQuestion
    similarity: float  # cosine similarity, 1 = same meaning
    score: float  # similarity adjusted for difficulty and role


def search_questions(
    db: Session,
    embedder: Embedder,
    query: str,
    *,
    category: str | None = None,
    difficulty: str | None = None,
    role: str | None = None,
    exclude: list[uuid.UUID] | None = None,
    limit: int = 5,
    min_similarity: float = 0.0,
    max_gap: float | None = None,
) -> list[SearchHit]:
    """Nearest questions, re-ranked.

    min_similarity drops weak matches. max_gap keeps only results close to the best
    one: with nomic-embed-text, unrelated texts still score around 0.5, so a
    relative cut-off rejects noise better than a fixed threshold alone.
    """
    vector = embedder.embed_query(query)
    rows = QuestionBankRepository(db).nearest(
        vector, category=category, exclude=exclude, limit=limit * CANDIDATES
    )
    hits = []
    for question, distance in rows:
        similarity = 1 - distance
        if similarity < min_similarity:
            continue
        score = similarity
        if difficulty in LEVELS and question.difficulty in LEVELS:
            gap = abs(
                LEVELS.index(Difficulty(difficulty)) - LEVELS.index(Difficulty(question.difficulty))
            )
            score -= DIFFICULTY_PENALTY * gap
        if role and role in question.roles:
            score += ROLE_BONUS
        hits.append(SearchHit(question, round(similarity, 4), round(score, 4)))
    if max_gap is not None and hits:
        best = max(h.similarity for h in hits)
        hits = [h for h in hits if h.similarity >= best - max_gap]
    return sorted(hits, key=lambda h: h.score, reverse=True)[:limit]
