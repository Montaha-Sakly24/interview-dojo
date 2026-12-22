import uuid
from typing import Any

from sqlalchemy import ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dojo.shared.models import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Report(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Final report of a completed interview: computed scores + the Coach's summary."""

    __tablename__ = "reports"

    # One report per interview; regenerating replaces it.
    interview_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interviews.id", ondelete="CASCADE"), unique=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    # Computed in code (modules/reports/scoring.py).
    overall_score: Mapped[float]
    criteria_scores: Mapped[dict[str, float]] = mapped_column(JSONB)
    topic_scores: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    answered: Mapped[int]
    follow_ups: Mapped[int]

    # Written by the Coach agent.
    summary: Mapped[str] = mapped_column(Text)
    strengths: Mapped[list[str]] = mapped_column(JSONB)
    improvements: Mapped[list[str]] = mapped_column(JSONB)
    next_steps: Mapped[list[str]] = mapped_column(JSONB)
    # "How you spoke": only when some answers were given by voice (ai/delivery.py).
    delivery: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
