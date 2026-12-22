from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from dojo.modules.question_bank.schemas import BankQuestionRead

Level = Literal["weak", "developing", "strong"]


class SkillProgress(BaseModel):
    key: str = Field(description="Normalized name: two spellings of one skill share it")
    name: str
    mastery: float = Field(description="Recency-weighted average score, 1 to 5")
    level: Level
    answers: int
    confident: bool = Field(description="False with fewer than 3 answers: a first impression")
    trend: Literal["up", "down", "flat"] | None
    history: list[float] = Field(description="Answer scores, oldest first")
    last_practiced: datetime
    next_review: datetime
    due: bool


class CriterionProgress(BaseModel):
    name: str
    mastery: float
    level: Level


class Progress(BaseModel):
    answered: int = Field(description="Evaluated answers across all interviews")
    skills: list[SkillProgress] = Field(description="Weakest first")
    criteria: list[CriterionProgress]
    due: int = Field(description="Skills due for review now")
    next_review_at: datetime | None = Field(description="When the next skill becomes due")


class ReviewItem(BaseModel):
    skill: SkillProgress
    questions: list[BankQuestionRead] = Field(description="Bank questions to practice it")


class ReviewPlan(BaseModel):
    items: list[ReviewItem]
    focus_topics: list[str] = Field(description="Ready for a new interview's focus_topics")
    difficulty: Literal["beginner", "intermediate", "advanced"]
    next_review_at: datetime | None
