import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from dojo.shared.models import Base, TimestampMixin, UUIDPrimaryKeyMixin


class InterviewStatus(enum.StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Interview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One interview session. Its id is also the LangGraph thread id."""

    __tablename__ = "interviews"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # SET NULL: deleting a CV or an offer keeps the interview history.
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    job_offer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("job_offers.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), default=InterviewStatus.IN_PROGRESS)
    max_topics: Mapped[int]

    # Settings (ai/interview/settings.py). Columns, not one JSON blob, so the
    # history can be filtered by type, difficulty or mode.
    interview_type: Mapped[str] = mapped_column(String(20), server_default="mixed")
    difficulty: Mapped[str] = mapped_column(String(20), server_default="intermediate")
    language: Mapped[str] = mapped_column(String(5), server_default="en")
    mode: Mapped[str] = mapped_column(String(20), server_default="practice")
    answer_time_limit: Mapped[int | None]
    focus_topics: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    template: Mapped[str | None] = mapped_column(String(50))

    topics: Mapped[list[str]] = mapped_column(JSONB, default=list)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    turns: Mapped[list["InterviewTurn"]] = relationship(
        back_populates="interview",
        order_by="InterviewTurn.position",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class InterviewTurn(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One question, the candidate's answer, its evaluation and the coach's feedback."""

    __tablename__ = "interview_turns"
    __table_args__ = (UniqueConstraint("interview_id", "position"),)

    interview_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interviews.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]  # 1-based order in the interview
    topic: Mapped[str] = mapped_column(String(300))
    question: Mapped[str] = mapped_column(Text)
    is_follow_up: Mapped[bool] = mapped_column(default=False)
    answer: Mapped[str | None] = mapped_column(Text)
    evaluation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    feedback: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Skills this question exercises (learning/tagging.py). None: not tagged yet
    # (turns saved before tagging existed are tagged when progress is computed).
    skills: Mapped[list[str] | None] = mapped_column(JSONB)
    # Voice answers: raw delivery counts (pace, pauses, fillers), see ai/delivery.py.
    delivery: Mapped[dict | None] = mapped_column(JSONB)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    interview: Mapped[Interview] = relationship(back_populates="turns")
