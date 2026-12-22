from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from dojo.core.database import DbSession
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.learning.schemas import Progress, ReviewPlan
from dojo.modules.learning.service import LearningService

router = APIRouter(prefix="/learning", tags=["learning"])


def get_learning_service(db: DbSession) -> LearningService:
    return LearningService(db)


Service = Annotated[LearningService, Depends(get_learning_service)]


def now() -> datetime:
    """A dependency, so tests can move the clock (spaced repetition is about time)."""
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(now)]


@router.get("/progress", response_model=Progress)
def progress(user: CurrentUser, service: Service, at: Now) -> Progress:
    """Mastery of every skill practiced in interviews, and of the four criteria."""
    return service.progress(user.id, at)


@router.get("/review", response_model=ReviewPlan)
def review(
    user: CurrentUser, service: Service, at: Now, limit: Annotated[int, Query(ge=1, le=8)] = 3
) -> ReviewPlan:
    """The skills due for review, weakest first, with bank questions to practice them."""
    return service.review_plan(user.id, at, limit)
