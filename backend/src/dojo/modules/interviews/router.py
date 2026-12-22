import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.interview.templates import TEMPLATES
from dojo.core.database import DbSession
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.interviews.schemas import (
    AnswerSubmit,
    InterviewCreate,
    InterviewRead,
    InterviewSummary,
    RoleTemplateRead,
)
from dojo.modules.interviews.service import InterviewService
from dojo.shared.schemas import Page, Pagination

router = APIRouter(prefix="/interviews", tags=["interviews"])


def get_interview_service(
    db: DbSession, engine: Annotated[InterviewEngine, Depends(get_interview_engine)]
) -> InterviewService:
    return InterviewService(db, engine)


Service = Annotated[InterviewService, Depends(get_interview_service)]


@router.get("/templates", response_model=list[RoleTemplateRead])
def list_templates(_: CurrentUser) -> list[RoleTemplateRead]:
    """Ready-made roles to practice for without a job offer."""
    return [RoleTemplateRead.model_validate(t) for t in TEMPLATES.values()]


@router.post("", response_model=InterviewRead, status_code=status.HTTP_201_CREATED)
def start_interview(data: InterviewCreate, user: CurrentUser, service: Service) -> InterviewRead:
    """Plan the interview and return the first question (`current_question`)."""
    return InterviewRead.model_validate(service.start(user.id, data))


@router.post("/{interview_id}/answers", response_model=InterviewRead)
def answer_question(
    interview_id: uuid.UUID, data: AnswerSubmit, user: CurrentUser, service: Service
) -> InterviewRead:
    """Answer the current question. Returns its evaluation, the coach's feedback,
    and the next question, or a completed interview."""
    return InterviewRead.model_validate(service.answer(user.id, interview_id, data))


@router.get("", response_model=Page[InterviewSummary])
def list_interviews(
    user: CurrentUser, service: Service, page: Annotated[Pagination, Depends()]
) -> Page[InterviewSummary]:
    items, total = service.list(user.id, page.offset, page.limit)
    return Page(
        items=[InterviewSummary.model_validate(i) for i in items],
        total=total,
        offset=page.offset,
        limit=page.limit,
    )


@router.get("/{interview_id}", response_model=InterviewRead)
def get_interview(interview_id: uuid.UUID, user: CurrentUser, service: Service) -> InterviewRead:
    return InterviewRead.model_validate(service.get(user.id, interview_id))


@router.post("/{interview_id}/cancel", response_model=InterviewRead)
def cancel_interview(interview_id: uuid.UUID, user: CurrentUser, service: Service) -> InterviewRead:
    return InterviewRead.model_validate(service.cancel(user.id, interview_id))
