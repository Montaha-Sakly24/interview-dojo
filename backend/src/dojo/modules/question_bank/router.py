from typing import Annotated

from fastapi import APIRouter, Depends, Query

from dojo.ai.embeddings import Embedder, get_embedder
from dojo.ai.interview.settings import Difficulty
from dojo.core.database import DbSession
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.question_bank.repository import QuestionBankRepository
from dojo.modules.question_bank.schemas import BankQuestionRead, Category, SearchHitRead
from dojo.modules.question_bank.search import search_questions
from dojo.shared.schemas import Page, Pagination

router = APIRouter(prefix="/question-bank", tags=["question bank"])


@router.get("", response_model=Page[BankQuestionRead])
def list_questions(
    _: CurrentUser,
    db: DbSession,
    page: Annotated[Pagination, Depends()],
    category: Category | None = None,
    difficulty: Difficulty | None = None,
    role: Annotated[str | None, Query(max_length=50, description="A role template id")] = None,
) -> Page[BankQuestionRead]:
    items, total = QuestionBankRepository(db).list(
        category=category, difficulty=difficulty, role=role, offset=page.offset, limit=page.limit
    )
    return Page(
        items=[BankQuestionRead.model_validate(q) for q in items],
        total=total,
        offset=page.offset,
        limit=page.limit,
    )


@router.get("/search", response_model=list[SearchHitRead])
def search(
    _: CurrentUser,
    db: DbSession,
    embedder: Annotated[Embedder, Depends(get_embedder)],
    q: Annotated[str, Query(min_length=2, max_length=300, description="What to search for")],
    category: Category | None = None,
    difficulty: Difficulty | None = None,
    role: Annotated[str | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> list[SearchHitRead]:
    """Semantic search: finds questions by meaning, not by exact words."""
    hits = search_questions(
        db, embedder, q, category=category, difficulty=difficulty, role=role, limit=limit
    )
    return [
        SearchHitRead(
            question=BankQuestionRead.model_validate(h.question),
            similarity=h.similarity,
            score=h.score,
        )
        for h in hits
    ]
