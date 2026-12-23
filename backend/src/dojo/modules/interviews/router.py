import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, UploadFile, WebSocket, status

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.interview.templates import TEMPLATES
from dojo.ai.live import Captioner, get_captioner
from dojo.ai.speech import MAX_AUDIO_BYTES, Transcriber, get_transcriber
from dojo.core.database import DbSession, SessionFactory, get_session_factory
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.interviews.feedback import write_missing_feedback
from dojo.modules.interviews.live import LiveInterview
from dojo.modules.interviews.schemas import (
    AnswerSubmit,
    InterviewCreate,
    InterviewRead,
    InterviewSummary,
    RoleTemplateRead,
    TranscriptionRead,
)
from dojo.modules.interviews.service import InterviewService
from dojo.shared.schemas import Page, Pagination

router = APIRouter(prefix="/interviews", tags=["interviews"])


def get_interview_service(
    db: DbSession, engine: Annotated[InterviewEngine, Depends(get_interview_engine)]
) -> InterviewService:
    return InterviewService(db, engine)


Service = Annotated[InterviewService, Depends(get_interview_service)]
Engine = Annotated[InterviewEngine, Depends(get_interview_engine)]
Sessions = Annotated[SessionFactory, Depends(get_session_factory)]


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
    interview_id: uuid.UUID,
    data: AnswerSubmit,
    user: CurrentUser,
    service: Service,
    sessions: Sessions,
    engine: Engine,
    background: BackgroundTasks,
) -> InterviewRead:
    """Answer the current question. Returns its evaluation, the coach's feedback,
    and the next question, or a completed interview. In the modes that hide the feedback,
    it is written after this response: at the end, the last ones may take a moment."""
    interview = service.answer(user.id, interview_id, data)
    background.add_task(write_missing_feedback, sessions, engine, interview_id)
    return InterviewRead.model_validate(interview)


@router.post("/{interview_id}/transcribe", response_model=TranscriptionRead)
def transcribe_answer(
    interview_id: uuid.UUID,
    audio: UploadFile,
    user: CurrentUser,
    service: Service,
    transcriber: Annotated[Transcriber, Depends(get_transcriber)],
    replace: bool = False,
) -> TranscriptionRead:
    """Voice answers: turn a recording of the answer to the current question into text.

    The text is returned, not submitted: the candidate checks it (and fixes a
    misheard word) before sending it to `/answers`. The audio is not stored.
    `replace=true` discards earlier recordings of this answer (for the delivery measures).
    """
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    return TranscriptionRead.model_validate(
        service.transcribe(
            user.id, interview_id, data, audio.content_type, transcriber, replace=replace
        ),
        from_attributes=True,
    )


@router.websocket("/{interview_id}/live")
async def live_interview(
    socket: WebSocket,
    interview_id: uuid.UUID,
    sessions: Sessions,
    engine: Engine,
    transcriber: Annotated[Transcriber, Depends(get_transcriber)],
    captioner: Annotated[Captioner, Depends(get_captioner)],
) -> None:
    """The spoken conversation: live captions, then the agents' replies as they come.
    The protocol is described in live.py."""
    await LiveInterview(
        socket,
        interview_id,
        sessions=sessions,
        engine=engine,
        transcriber=transcriber,
        captioner=captioner,
    ).run()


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
