import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, status

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.reports import ReportWriter, get_report_writer
from dojo.core.database import DbSession, SessionFactory, get_session_factory
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.interviews.feedback import write_missing_feedback
from dojo.modules.reports.schemas import Progress, ReportRead
from dojo.modules.reports.service import ReportService

router = APIRouter(tags=["reports"])


def get_report_service(db: DbSession) -> ReportService:
    return ReportService(db)


Service = Annotated[ReportService, Depends(get_report_service)]
Writer = Annotated[ReportWriter, Depends(get_report_writer)]


@router.post(
    "/interviews/{interview_id}/report",
    response_model=ReportRead,
    status_code=status.HTTP_201_CREATED,
)
def generate_report(
    interview_id: uuid.UUID,
    user: CurrentUser,
    service: Service,
    writer: Writer,
    sessions: Annotated[SessionFactory, Depends(get_session_factory)],
    engine: Annotated[InterviewEngine, Depends(get_interview_engine)],
    background: BackgroundTasks,
) -> ReportRead:
    """Generate (or regenerate) the final report of a completed interview."""
    report = service.generate(user.id, interview_id, writer)
    background.add_task(write_missing_feedback, sessions, engine, interview_id)  # catch up
    return ReportRead.model_validate(report)


@router.get("/interviews/{interview_id}/report", response_model=ReportRead)
def get_report(interview_id: uuid.UUID, user: CurrentUser, service: Service) -> ReportRead:
    return ReportRead.model_validate(service.get(user.id, interview_id))


@router.delete("/interviews/{interview_id}/report", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(interview_id: uuid.UUID, user: CurrentUser, service: Service) -> None:
    service.delete(user.id, interview_id)


@router.get("/reports/progress", response_model=Progress)
def get_progress(user: CurrentUser, service: Service) -> Progress:
    """Overall score of every reported interview over time, for the progress chart."""
    return service.progress(user.id)
