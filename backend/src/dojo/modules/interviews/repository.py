import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dojo.modules.interviews.models import Interview


class InterviewRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_for_user(
        self, user_id: uuid.UUID, interview_id: uuid.UUID, *, lock: bool = False
    ) -> Interview | None:
        query = select(Interview).where(Interview.id == interview_id, Interview.user_id == user_id)
        if lock:
            # SELECT ... FOR UPDATE: two answers sent at the same time are
            # processed one after the other, never in parallel.
            query = query.with_for_update()
        return self.db.scalar(query)

    def list_for_user(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[Interview], int]:
        query = select(Interview).where(Interview.user_id == user_id)
        items = self.db.scalars(
            query.order_by(Interview.created_at.desc()).offset(offset).limit(limit)
        ).all()
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        return list(items), total

    def add(self, interview: Interview) -> Interview:
        self.db.add(interview)
        self.db.flush()
        return interview
