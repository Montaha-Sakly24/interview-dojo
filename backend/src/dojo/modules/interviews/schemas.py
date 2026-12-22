import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from dojo.ai.delivery import DeliveryStats
from dojo.ai.interview.schemas import Evaluation, Feedback
from dojo.ai.interview.settings import (
    Difficulty,
    InterviewMode,
    InterviewSettings,
    InterviewType,
    Language,
)


class InterviewCreate(InterviewSettings):
    """Every input is optional: without a CV, offer or template the interview is general."""

    document_id: uuid.UUID | None = Field(default=None, description="An analyzed CV")
    job_offer_id: uuid.UUID | None = Field(default=None, description="An analyzed job offer")
    template: str | None = Field(
        default=None, description="A role template id (GET /interviews/templates), if no offer"
    )
    max_topics: int = Field(default=5, ge=1, le=8, description="Main questions to ask")

    @model_validator(mode="after")
    def _check_inputs(self) -> "InterviewCreate":
        if self.job_offer_id and self.template:
            raise ValueError("Choose a job offer or a role template, not both.")
        if len(self.focus_topics) > self.max_topics:
            raise ValueError("You chose more topics than max_topics.")
        return self

    def settings(self) -> InterviewSettings:
        return InterviewSettings.model_validate(self.model_dump(include=SETTINGS_FIELDS))


SETTINGS_FIELDS = set(InterviewSettings.model_fields)


class AnswerSubmit(BaseModel):
    position: int = Field(
        ge=1,
        description="Position of the question being answered (protects against double submits)",
    )
    answer: str = Field(min_length=1, max_length=5000)


class EvaluationRead(Evaluation):
    overall: float


class TurnDeliveryRead(BaseModel):
    """How one spoken answer was said (all recordings of it merged)."""

    model_config = ConfigDict(from_attributes=True)

    words: int
    speaking_seconds: float
    wpm: float | None
    filler_count: int
    fillers_per_minute: float | None
    long_pauses: int
    longest_pause: float


class TurnRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    topic: str
    question: str
    is_follow_up: bool
    answer: str | None
    evaluation: EvaluationRead | None
    feedback: Feedback | None
    skills: list[str] = Field(default_factory=list, description="Skills this question exercises")
    delivery: TurnDeliveryRead | None = None
    answered_at: datetime | None

    @field_validator("delivery", mode="before")
    @classmethod
    def _delivery_from_counts(cls, value: dict | None) -> object:
        return DeliveryStats.model_validate(value) if isinstance(value, dict) else value

    @field_validator("skills", mode="before")
    @classmethod
    def _untagged_is_empty(cls, value: list[str] | None) -> list[str]:
        return value or []


class InterviewSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    document_id: uuid.UUID | None
    job_offer_id: uuid.UUID | None
    max_topics: int
    topics: list[str]
    interview_type: InterviewType
    difficulty: Difficulty
    language: Language
    mode: InterviewMode
    answer_time_limit: int | None
    focus_topics: list[str]
    template: str | None
    created_at: datetime
    completed_at: datetime | None


class InterviewRead(InterviewSummary):
    turns: list[TurnRead]

    @model_validator(mode="after")
    def _hide_feedback_until_the_end(self) -> "InterviewRead":
        """Realistic and timed modes: no scores or feedback while the interview runs.

        Done here, at the API boundary: the graph still evaluates every answer, so the
        final report is identical whatever the mode.
        """
        if self.status == "in_progress" and self.mode != InterviewMode.PRACTICE:
            for turn in self.turns:
                turn.evaluation = None
                turn.feedback = None
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def current_question(self) -> TurnRead | None:
        """The question waiting for an answer, if the interview is still running."""
        if self.status != "in_progress" or not self.turns or self.turns[-1].answer is not None:
            return None
        return self.turns[-1]


class TranscriptionRead(BaseModel):
    text: str = Field(description="What was said: review it, then submit it as the answer")
    language: str
    duration: float = Field(description="Seconds of audio")
    delivery: TurnDeliveryRead | None = Field(
        default=None, description="The whole answer so far (every recording of it)"
    )


class RoleTemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str
    seniority: str
    required_skills: list[str]
    interview_focus: list[str]
