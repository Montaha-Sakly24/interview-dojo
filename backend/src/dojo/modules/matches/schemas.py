import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from dojo.ai.interview.settings import Language


class MatchCreate(BaseModel):
    document_id: uuid.UUID = Field(description="An analyzed CV")
    job_offer_id: uuid.UUID = Field(description="An analyzed job offer")
    language: Language = Language.EN


class SkillMatchItem(BaseModel):
    skill: str
    importance: Literal["required", "nice_to_have"]
    level: Literal["strong", "basic", "partial", "missing"]
    matched_with: str | None
    evidence: str | None


class RecommendationRead(BaseModel):
    skill: str
    action: str


class MatchSummary(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    job_offer_id: uuid.UUID
    document_name: str
    job_title: str
    score: int
    required_covered: int
    required_total: int
    stale: bool = Field(description="The CV or the offer was re-analyzed since this match")
    updated_at: datetime


class MatchRead(MatchSummary):
    model_config = ConfigDict(from_attributes=True)

    skills: list[SkillMatchItem]
    summary: str
    recommendations: list[RecommendationRead]
    focus_topics: list[str]
    language: Language
