"""What each agent must return. Sent to Ollama as JSON schemas (structured output).

Lists are required fields (no default): with an optional list, small models
just skip it. Validators clean up the remaining habits deterministically.
"""

import re

from pydantic import BaseModel, Field, field_validator

from dojo.ai.text import clean_coach_text


class InterviewPlan(BaseModel):
    """Interviewer agent, once at the start: which topics to cover, in order."""

    topics: list[str] = Field(
        description=(
            "Interview topics in a natural order, from warm-up to hardest. Each topic is a "
            "short title of 3 to 8 words naming an ability to probe, e.g. 'Designing a REST "
            "API'. Topics are titles, not questions."
        )
    )


class Question(BaseModel):
    """Interviewer agent, once per turn."""

    question: str = Field(description="One clear interview question, without numbering")


class Scores(BaseModel):
    relevance: int = Field(ge=1, le=5, description="Does the answer address the question?")
    depth: int = Field(ge=1, le=5, description="Technical depth, precision and examples")
    structure: int = Field(ge=1, le=5, description="Is the answer organized and easy to follow?")
    communication: int = Field(ge=1, le=5, description="Clarity and professionalism")

    @field_validator("*", mode="before")
    @classmethod
    def _clamp(cls, value: int) -> int:
        """Small models sometimes answer 0 or 10: clamp instead of failing."""
        return min(max(int(value), 1), 5)

    @property
    def overall(self) -> float:
        return round((self.relevance + self.depth + self.structure + self.communication) / 4, 2)


class Evaluation(BaseModel):
    """Evaluator agent, once per answer."""

    scores: Scores
    strengths: list[str] = Field(description="What was good, 0 to 3 short phrases")
    weaknesses: list[str] = Field(
        description="What was missing or wrong, 1 to 3 short phrases (empty only if perfect)"
    )
    needs_follow_up: bool = Field(
        description="True if the answer was vague or incomplete and a follow-up would help"
    )


# Limits for the model, in the JSON schema only: Ollama's grammar then forces it to close
# the text, so a small model that starts looping still returns valid JSON, quickly.
# They are not validation rules: feedback saved before them must stay readable.
MAX_FEEDBACK_CHARS = 450
MAX_TIP_CHARS = 220


class Feedback(BaseModel):
    """Coach agent, once per answer."""

    feedback: str = Field(
        description="Two or three complete, encouraging sentences. Put advice in tips, not here.",
        json_schema_extra={"maxLength": MAX_FEEDBACK_CHARS},
    )
    tips: list[str] = Field(
        description="1 to 3 concrete ways to improve this answer, each one sentence (max 25 words)",
        json_schema_extra={
            "maxItems": 3,
            "items": {"type": "string", "maxLength": MAX_TIP_CHARS},
        },
    )

    @field_validator("feedback")
    @classmethod
    def _clean_feedback(cls, text: str) -> str:
        if len(text) >= MAX_FEEDBACK_CHARS:  # cut by the limit: end on a whole sentence
            text = re.sub(r"(?<=[.!?])\s[^.!?]*$", "", text)
        return clean_coach_text(text)

    @field_validator("tips")
    @classmethod
    def _clean_tips(cls, tips: list[str]) -> list[str]:
        # Strip numbering like "1. " or "2) " and keep the 3 first non-empty tips.
        cleaned = [re.sub(r"^\s*\d+[.)]\s*", "", tip).strip() for tip in tips]
        return [tip for tip in cleaned if tip][:3]
