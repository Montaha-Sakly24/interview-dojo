"""The Coach writes the narrative part of the final report.

It receives numbers already computed in code (scores per criterion and per
topic) plus the per-answer notes, and only turns them into readable advice.
"""

import json
import logging
from typing import Any, Protocol

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field, field_validator

from dojo.ai.interview.settings import LANGUAGE_NAMES, Language
from dojo.ai.llm.client import get_chat_model
from dojo.ai.text import clean_coach_text
from dojo.core.config import get_settings
from dojo.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)


class CoachReport(BaseModel):
    summary: str = Field(
        description="3 to 5 sentences addressed to the candidate ('you'): overall level, "
        "what went well, what to work on first. No placeholders like [Name], and don't "
        "announce a breakdown: the lists are separate fields."
    )
    strengths: list[str] = Field(
        description="2 to 4 key strengths shown in the interview, each under 20 words"
    )
    improvements: list[str] = Field(
        description="2 to 4 priority areas to improve, most important first, each under 20 words"
    )
    next_steps: list[str] = Field(
        description="2 to 4 concrete practice actions for the next interview, e.g. "
        "'Prepare a STAR story about a team conflict', each under 25 words"
    )

    @field_validator("summary")
    @classmethod
    def _clean_summary(cls, text: str) -> str:
        return clean_coach_text(text)

    @field_validator("strengths", "improvements", "next_steps")
    @classmethod
    def _cap(cls, items: list[str]) -> list[str]:
        return [item.strip() for item in items if item.strip()][:4]


REPORT_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are the Coach, a supportive interview trainer writing the final report of a "
            "practice interview. Scores are from 1 (poor) to 5 (excellent) and were computed "
            "from the Evaluator's notes: don't change or recompute them. Write to the "
            "candidate directly as 'you', never 'the candidate'. Be specific, honest, "
            "encouraging and concise. Base everything on the data given. "
            "Write everything in {language}{formality}.",
        ),
        (
            "human",
            "<job>\n{job}\n</job>\n\n<scores>\n{scores}\n</scores>\n\n"
            "<transcript>\n{transcript}\n</transcript>",
        ),
    ]
)


class ReportWriter(Protocol):
    def write(
        self,
        scores: dict[str, Any],
        transcript: list[dict[str, Any]],
        job: dict[str, Any] | None,
        language: str = "en",
    ) -> CoachReport: ...


class LLMReportWriter:
    def __init__(self) -> None:
        self.model = get_chat_model(temperature=0.3)

    def write(
        self,
        scores: dict[str, Any],
        transcript: list[dict[str, Any]],
        job: dict[str, Any] | None,
        language: str = "en",
    ) -> CoachReport:
        chain = REPORT_PROMPT | self.model.with_structured_output(CoachReport, method="json_schema")
        try:
            result = chain.invoke(
                {
                    "job": json.dumps(job, ensure_ascii=False) if job else "General interview.",
                    "scores": json.dumps(scores, ensure_ascii=False),
                    "transcript": _format(transcript),
                    "language": LANGUAGE_NAMES.get(Language(language), "English"),
                    "formality": ", addressing the candidate as 'vous'" if language == "fr" else "",
                }
            )
        except Exception as exc:
            logger.exception("Report generation failed")
            raise ServiceUnavailableError(
                "The AI model is unavailable. Is Ollama running?"
            ) from exc
        return CoachReport.model_validate(result)


def _format(transcript: list[dict[str, Any]]) -> str:
    """Compact transcript: the Coach needs the gist, not every word (context window)."""
    lines = []
    for turn in transcript:
        evaluation = turn.get("evaluation") or {}
        lines.append(
            f"[{turn['topic']}] Q: {turn['question']}\n"
            f"A: {(turn.get('answer') or '')[:600]}\n"
            f"Score: {evaluation.get('overall')} | Weaknesses: {evaluation.get('weaknesses', [])}"
        )
    return "\n\n".join(lines)


def get_report_writer() -> ReportWriter:
    """FastAPI dependency; tests override it with a fake."""
    if get_settings().ai_backend == "offline":
        from dojo.ai.offline import OfflineReportWriter

        return OfflineReportWriter()
    return LLMReportWriter()
