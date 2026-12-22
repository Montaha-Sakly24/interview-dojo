"""How an interview is run: type, difficulty, language, mode and chosen topics.

The settings are stored with the interview, saved in the graph state, and turned
into short instructions that every agent receives in its system prompt.
"""

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator


class InterviewType(StrEnum):
    MIXED = "mixed"
    TECHNICAL = "technical"
    BEHAVIORAL = "behavioral"
    HR = "hr"
    SITUATIONAL = "situational"


class Difficulty(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class InterviewMode(StrEnum):
    PRACTICE = "practice"  # scores and feedback after every answer
    REALISTIC = "realistic"  # no feedback until the end, like a real interview
    TIMED = "timed"  # realistic + a time limit per answer


class Language(StrEnum):
    EN = "en"
    FR = "fr"


LANGUAGE_NAMES = {Language.EN: "English", Language.FR: "French"}

DEFAULT_TIME_LIMIT_SECONDS = 180
MAX_FOCUS_TOPICS = 8


class InterviewSettings(BaseModel):
    interview_type: InterviewType = InterviewType.MIXED
    difficulty: Difficulty = Difficulty.INTERMEDIATE
    language: Language = Language.EN
    mode: InterviewMode = InterviewMode.PRACTICE
    answer_time_limit: int | None = Field(
        default=None, ge=30, le=900, description="Seconds per answer (timed mode only)"
    )
    focus_topics: list[str] = Field(
        default_factory=list,
        max_length=MAX_FOCUS_TOPICS,
        description="Topics the candidate wants to be asked about, in order",
    )

    @field_validator("focus_topics")
    @classmethod
    def _clean_topics(cls, topics: list[str]) -> list[str]:
        cleaned: list[str] = []
        for topic in topics:
            topic = " ".join(topic.split())[:80]
            if topic and topic.lower() not in {t.lower() for t in cleaned}:
                cleaned.append(topic)
        return cleaned

    @model_validator(mode="after")
    def _time_limit_only_when_timed(self) -> "InterviewSettings":
        if self.mode == InterviewMode.TIMED:
            self.answer_time_limit = self.answer_time_limit or DEFAULT_TIME_LIMIT_SECONDS
        else:
            self.answer_time_limit = None
        return self

    @property
    def shows_live_feedback(self) -> bool:
        return self.mode == InterviewMode.PRACTICE
