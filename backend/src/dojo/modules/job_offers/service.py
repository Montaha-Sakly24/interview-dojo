import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from dojo.ai.analysis import DocumentAnalyzer
from dojo.core.exceptions import NotFoundError
from dojo.modules.job_offers.models import JobOffer
from dojo.modules.job_offers.repository import JobOfferRepository
from dojo.modules.job_offers.schemas import JobOfferCreate, JobOfferUpdate


class JobOfferService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = JobOfferRepository(db)

    def create(self, user_id: uuid.UUID, data: JobOfferCreate) -> JobOffer:
        offer = JobOffer(user_id=user_id, **data.model_dump())
        self.repo.add(offer)
        self.db.commit()
        return offer

    def get(self, user_id: uuid.UUID, offer_id: uuid.UUID) -> JobOffer:
        offer = self.repo.get_for_user(user_id, offer_id)
        if offer is None:
            raise NotFoundError("Job offer not found.")
        return offer

    def list(self, user_id: uuid.UUID, offset: int, limit: int) -> tuple[list[JobOffer], int]:
        return self.repo.list_for_user(user_id, offset, limit)

    def update(self, user_id: uuid.UUID, offer_id: uuid.UUID, data: JobOfferUpdate) -> JobOffer:
        offer = self.get(user_id, offer_id)
        changes = data.model_dump(exclude_unset=True)
        for field, value in changes.items():
            setattr(offer, field, value)
        if changes.keys() & {"title", "description"}:
            # The old analysis no longer matches the offer.
            offer.requirements = None
            offer.analyzed_at = None
        self.db.commit()
        self.db.refresh(offer)
        return offer

    def delete(self, user_id: uuid.UUID, offer_id: uuid.UUID) -> None:
        self.repo.delete(self.get(user_id, offer_id))
        self.db.commit()

    def analyze(
        self, user_id: uuid.UUID, offer_id: uuid.UUID, analyzer: DocumentAnalyzer
    ) -> JobOffer:
        offer = self.get(user_id, offer_id)
        text = f"Title: {offer.title}\nCompany: {offer.company or '-'}\n\n{offer.description}"
        requirements = analyzer.analyze_job_offer(text)
        offer.requirements = requirements.model_dump(mode="json")
        offer.analyzed_at = datetime.now(UTC)
        self.db.commit()
        return offer
