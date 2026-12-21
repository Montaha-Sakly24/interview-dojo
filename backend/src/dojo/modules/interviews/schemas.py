import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field

from dojo.ai.interview.schemas import Evaluation, Feedback


class InterviewCreate(BaseModel):
    """Both inputs are optional: without them the interview is general."""

    document_id: uuid.UUID | None = Field(default=None, description="An analyzed CV")
    job_offer_id: uuid.UUID | None = Field(default=None, description="An analyzed job offer")
    max_topics: int = Field(default=5, ge=1, le=8, description="Main questions to ask")


class AnswerSubmit(BaseModel):
    position: int = Field(
        ge=1,
        description="Position of the question being answered (protects against double submits)",
    )
    answer: str = Field(min_length=1, max_length=5000)


class EvaluationRead(Evaluation):
    overall: float


class TurnRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    topic: str
    question: str
    is_follow_up: bool
    answer: str | None
    evaluation: EvaluationRead | None
    feedback: Feedback | None
    answered_at: datetime | None


class InterviewSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    document_id: uuid.UUID | None
    job_offer_id: uuid.UUID | None
    max_topics: int
    topics: list[str]
    created_at: datetime
    completed_at: datetime | None


class InterviewRead(InterviewSummary):
    turns: list[TurnRead]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def current_question(self) -> TurnRead | None:
        """The question waiting for an answer, if the interview is still running."""
        if self.status != "in_progress" or not self.turns or self.turns[-1].answer is not None:
            return None
        return self.turns[-1]
