import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from dojo.modules.documents.models import Document
from dojo.modules.job_offers.models import JobOffer
from dojo.shared.models import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SkillMatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """How well one CV fits one job offer: computed levels + the advisor's plan."""

    __tablename__ = "skill_matches"
    # One match per CV/offer pair; analyzing again replaces it.
    __table_args__ = (UniqueConstraint("document_id", "job_offer_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # CASCADE: a match means nothing without its CV and its offer.
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    job_offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("job_offers.id", ondelete="CASCADE"))

    # The analyses this match was computed from: if the CV or the offer is analyzed
    # again, these no longer equal theirs and the match is stale. (Comparing with
    # updated_at would mix the database clock with the Python clock.)
    cv_analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    offer_analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Computed in code (matching.py).
    score: Mapped[int]
    required_covered: Mapped[int]
    required_total: Mapped[int]
    skills: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)

    # Written by the Career Advisor.
    summary: Mapped[str] = mapped_column(Text)
    recommendations: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    focus_topics: Mapped[list[str]] = mapped_column(JSONB)
    language: Mapped[str] = mapped_column(String(5), default="en")

    document: Mapped[Document] = relationship(lazy="joined")
    job_offer: Mapped[JobOffer] = relationship(lazy="joined")
