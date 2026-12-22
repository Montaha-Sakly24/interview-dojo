import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dojo.modules.matches.models import SkillMatch


class MatchRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_for_user(self, user_id: uuid.UUID, match_id: uuid.UUID) -> SkillMatch | None:
        return self.db.scalar(
            select(SkillMatch).where(SkillMatch.id == match_id, SkillMatch.user_id == user_id)
        )

    def get_pair(self, document_id: uuid.UUID, job_offer_id: uuid.UUID) -> SkillMatch | None:
        return self.db.scalar(
            select(SkillMatch).where(
                SkillMatch.document_id == document_id, SkillMatch.job_offer_id == job_offer_id
            )
        )

    def list_for_user(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[SkillMatch], int]:
        query = select(SkillMatch).where(SkillMatch.user_id == user_id)
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        items = self.db.scalars(
            query.order_by(SkillMatch.updated_at.desc()).offset(offset).limit(limit)
        ).all()
        return list(items), total

    def add(self, match: SkillMatch) -> SkillMatch:
        self.db.add(match)
        self.db.flush()
        return match

    def delete(self, match: SkillMatch) -> None:
        self.db.delete(match)
