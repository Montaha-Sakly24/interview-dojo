import uuid
from dataclasses import asdict
from typing import Any

from sqlalchemy.orm import Session

from dojo.ai.matching import MatchAdvisor
from dojo.core.exceptions import InvalidInputError, NotFoundError
from dojo.modules.documents.service import DocumentService
from dojo.modules.job_offers.service import JobOfferService
from dojo.modules.matches.matching import match_profile
from dojo.modules.matches.models import SkillMatch
from dojo.modules.matches.repository import MatchRepository
from dojo.modules.matches.schemas import MatchCreate, MatchRead, MatchSummary


class MatchService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = MatchRepository(db)
        self.documents = DocumentService(db)
        self.job_offers = JobOfferService(db)

    def analyze(self, user_id: uuid.UUID, data: MatchCreate, advisor: MatchAdvisor) -> SkillMatch:
        document = self.documents.get(user_id, data.document_id)  # 404 if not the user's
        offer = self.job_offers.get(user_id, data.job_offer_id)
        if document.profile is None:
            raise InvalidInputError("Analyze the CV first (POST /documents/{id}/analyze).")
        if offer.requirements is None:
            raise InvalidInputError("Analyze the job offer first (POST /job-offers/{id}/analyze).")

        job = {"title": offer.title, **offer.requirements}
        try:
            result = match_profile(document.profile, job)
        except ValueError as exc:
            raise InvalidInputError(str(exc)) from exc
        computed = asdict(result)
        advice = advisor.advise(computed, document.profile, job, data.language)  # before any write

        existing = self.repo.get_pair(document.id, offer.id)
        if existing is not None:  # analyzing again replaces the old match
            self.repo.delete(existing)
            self.db.flush()
        match = SkillMatch(
            user_id=user_id,
            document_id=document.id,
            job_offer_id=offer.id,
            cv_analyzed_at=document.analyzed_at,
            offer_analyzed_at=offer.analyzed_at,
            score=result.score,
            required_covered=result.required_covered,
            required_total=result.required_total,
            skills=computed["skills"],
            summary=advice.summary,
            recommendations=[r.model_dump() for r in advice.recommendations],
            focus_topics=advice.focus_topics,
            language=data.language,
        )
        self.repo.add(match)
        self.db.commit()
        self.db.refresh(match)
        return match

    def get(self, user_id: uuid.UUID, match_id: uuid.UUID) -> SkillMatch:
        match = self.repo.get_for_user(user_id, match_id)
        if match is None:
            raise NotFoundError("Match not found.")
        return match

    def list(self, user_id: uuid.UUID, offset: int, limit: int) -> tuple[list[SkillMatch], int]:
        return self.repo.list_for_user(user_id, offset, limit)

    def delete(self, user_id: uuid.UUID, match_id: uuid.UUID) -> None:
        self.repo.delete(self.get(user_id, match_id))
        self.db.commit()


def _read_fields(match: SkillMatch) -> dict[str, Any]:
    """The table's columns plus what the API derives from the CV and the offer."""
    stale = (
        match.document.analyzed_at != match.cv_analyzed_at
        or match.job_offer.analyzed_at != match.offer_analyzed_at
    )
    columns = {c.key: getattr(match, c.key) for c in match.__table__.columns}
    return {
        **columns,
        "document_name": match.document.filename,
        "job_title": match.job_offer.title,
        "stale": stale,
    }


def to_summary(match: SkillMatch) -> MatchSummary:
    return MatchSummary.model_validate(_read_fields(match))


def to_read(match: SkillMatch) -> MatchRead:
    return MatchRead.model_validate(_read_fields(match))
