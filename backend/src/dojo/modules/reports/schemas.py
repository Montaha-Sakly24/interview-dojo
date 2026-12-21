import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TopicScoreRead(BaseModel):
    topic: str
    score: float
    questions: int


class ReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    interview_id: uuid.UUID
    overall_score: float
    criteria_scores: dict[str, float]
    topic_scores: list[TopicScoreRead]
    answered: int
    follow_ups: int
    summary: str
    strengths: list[str]
    improvements: list[str]
    next_steps: list[str]
    created_at: datetime


class ProgressPoint(BaseModel):
    """One completed, reported interview: a point on the progress chart."""

    interview_id: uuid.UUID
    completed_at: datetime
    overall_score: float
    criteria_scores: dict[str, float]


class Progress(BaseModel):
    points: list[ProgressPoint]  # oldest first
    average: float | None
    best: float | None
    trend: float | None  # last score minus first score; > 0 means improving
