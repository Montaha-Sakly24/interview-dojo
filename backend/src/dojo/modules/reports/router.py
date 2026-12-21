import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from dojo.ai.reports import ReportWriter, get_report_writer
from dojo.core.database import DbSession
from dojo.modules.auth.dependencies import CurrentUser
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
    interview_id: uuid.UUID, user: CurrentUser, service: Service, writer: Writer
) -> ReportRead:
    """Generate (or regenerate) the final report of a completed interview."""
    return ReportRead.model_validate(service.generate(user.id, interview_id, writer))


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
