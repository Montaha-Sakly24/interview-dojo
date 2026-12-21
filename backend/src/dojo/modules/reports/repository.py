import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from dojo.modules.interviews.models import Interview
from dojo.modules.reports.models import Report


class ReportRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_for_interview(self, user_id: uuid.UUID, interview_id: uuid.UUID) -> Report | None:
        return self.db.scalar(
            select(Report).where(Report.interview_id == interview_id, Report.user_id == user_id)
        )

    def progress(self, user_id: uuid.UUID) -> list[tuple[Report, datetime]]:
        """Every report of the user with its interview's completion date, oldest first."""
        rows = self.db.execute(
            select(Report, Interview.completed_at)
            .join(Interview, Interview.id == Report.interview_id)
            .where(Report.user_id == user_id)
            .order_by(Interview.completed_at)
        ).all()
        return [(report, completed_at) for report, completed_at in rows]

    def add(self, report: Report) -> Report:
        self.db.add(report)
        self.db.flush()
        return report

    def delete(self, report: Report) -> None:
        self.db.delete(report)
