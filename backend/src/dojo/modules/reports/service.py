import uuid
from dataclasses import asdict
from statistics import mean

from sqlalchemy.orm import Session

from dojo.ai.delivery import DeliveryStats, summarize_delivery
from dojo.ai.interview.templates import TEMPLATES
from dojo.ai.reports import ReportWriter
from dojo.core.exceptions import ConflictError, NotFoundError
from dojo.modules.interviews.models import InterviewStatus
from dojo.modules.interviews.repository import InterviewRepository
from dojo.modules.job_offers.models import JobOffer
from dojo.modules.reports.models import Report
from dojo.modules.reports.repository import ReportRepository
from dojo.modules.reports.schemas import Progress, ProgressPoint
from dojo.modules.reports.scoring import summarize_scores


class ReportService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = ReportRepository(db)
        self.interviews = InterviewRepository(db)

    def generate(self, user_id: uuid.UUID, interview_id: uuid.UUID, writer: ReportWriter) -> Report:
        interview = self.interviews.get_for_user(user_id, interview_id)
        if interview is None:
            raise NotFoundError("Interview not found.")
        if interview.status != InterviewStatus.COMPLETED:
            raise ConflictError("Finish the interview before generating its report.")

        turns = [
            {
                "topic": t.topic,
                "question": t.question,
                "answer": t.answer,
                "is_follow_up": t.is_follow_up,
                "evaluation": t.evaluation,
            }
            for t in interview.turns
        ]
        scores = summarize_scores(turns)
        job = self._job(interview.job_offer_id)
        if job is None and interview.template in TEMPLATES:
            job = TEMPLATES[interview.template].as_job()
        coach = writer.write(
            asdict(scores), turns, job, language=interview.language
        )  # LLM call before touching the DB

        existing = self.repo.get_for_interview(user_id, interview_id)
        if existing is not None:  # regenerate: replace the old report
            self.repo.delete(existing)
            self.db.flush()

        report = Report(
            interview_id=interview.id,
            user_id=user_id,
            overall_score=scores.overall,
            criteria_scores=scores.criteria,
            topic_scores=[asdict(t) for t in scores.topics],
            answered=scores.answered,
            follow_ups=scores.follow_ups,
            summary=coach.summary,
            strengths=coach.strengths,
            improvements=coach.improvements,
            next_steps=coach.next_steps,
            delivery=_delivery(interview.turns),
        )
        self.repo.add(report)
        self.db.commit()
        return report

    def get(self, user_id: uuid.UUID, interview_id: uuid.UUID) -> Report:
        report = self.repo.get_for_interview(user_id, interview_id)
        if report is None:
            raise NotFoundError("No report for this interview yet.")
        return report

    def delete(self, user_id: uuid.UUID, interview_id: uuid.UUID) -> None:
        self.repo.delete(self.get(user_id, interview_id))
        self.db.commit()

    def progress(self, user_id: uuid.UUID) -> Progress:
        points = [
            ProgressPoint(
                interview_id=report.interview_id,
                completed_at=completed_at,
                overall_score=report.overall_score,
                criteria_scores=report.criteria_scores,
            )
            for report, completed_at in self.repo.progress(user_id)
        ]
        scores = [p.overall_score for p in points]
        return Progress(
            points=points,
            average=round(mean(scores), 2) if scores else None,
            best=max(scores) if scores else None,
            trend=round(scores[-1] - scores[0], 2) if len(scores) >= 2 else None,
        )

    def _job(self, job_offer_id: uuid.UUID | None) -> dict | None:
        if job_offer_id is None:
            return None
        offer = self.db.get(JobOffer, job_offer_id)
        return {"title": offer.title, **(offer.requirements or {})} if offer else None


def _delivery(turns: list) -> dict | None:
    """Merge the delivery of the spoken answers (None if all were typed)."""
    spoken = [DeliveryStats.model_validate(t.delivery) for t in turns if t.delivery]
    summary = summarize_delivery(spoken)
    return asdict(summary) if summary else None
