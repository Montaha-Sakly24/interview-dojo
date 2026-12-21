import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dojo.modules.job_offers.models import JobOffer


class JobOfferRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_for_user(self, user_id: uuid.UUID, offer_id: uuid.UUID) -> JobOffer | None:
        return self.db.scalar(
            select(JobOffer).where(JobOffer.id == offer_id, JobOffer.user_id == user_id)
        )

    def list_for_user(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[JobOffer], int]:
        query = select(JobOffer).where(JobOffer.user_id == user_id)
        items = self.db.scalars(
            query.order_by(JobOffer.created_at.desc()).offset(offset).limit(limit)
        ).all()
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        return list(items), total

    def add(self, offer: JobOffer) -> JobOffer:
        self.db.add(offer)
        self.db.flush()
        return offer

    def delete(self, offer: JobOffer) -> None:
        self.db.delete(offer)
