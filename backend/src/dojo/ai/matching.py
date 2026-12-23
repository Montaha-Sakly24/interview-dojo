"""The Career Advisor turns a computed skill match into a preparation plan.

The score and the level of every skill are computed in code
(modules/matches/matching.py). The LLM only explains them and plans what to
practice: it must not change the numbers.
"""

import json
import logging
from typing import Any, Protocol

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field, field_validator

from dojo.ai.interview.settings import LANGUAGE_NAMES, Language
from dojo.ai.llm.client import get_chat_model
from dojo.ai.text import drop_pleasantries, shorten
from dojo.core.config import get_settings
from dojo.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)


class Recommendation(BaseModel):
    skill: str = Field(description="The skill to work on, as named in the job offer")
    action: str = Field(
        description="One concrete exercise or mini-project in one sentence (under 30 words), "
        "built on what the candidate already did, e.g. 'Add a LangGraph agent to your RAG "
        "assistant and explain the routing in an interview answer.' Never 'read online "
        "resources' or 'take a course'."
    )

    @field_validator("action")
    @classmethod
    def _short_action(cls, text: str) -> str:
        return shorten(text, 40)


class MatchAdvice(BaseModel):
    summary: str = Field(
        description="2 or 3 sentences to the candidate ('you'). Start directly with the "
        "assessment (no greeting, no 'I'm happy to help'): how well the profile fits, the "
        "strongest evidence and the most important gap."
    )
    recommendations: list[Recommendation] = Field(
        description="2 to 5 preparation steps, most important gap first"
    )
    focus_topics: list[str] = Field(
        description="2 to 5 interview topic titles (under 8 words) that an interviewer for "
        "this job would ask about, e.g. 'Prompt design for a RAG assistant', not bare skill "
        "names"
    )

    @field_validator("summary")
    @classmethod
    def _clean_summary(cls, text: str) -> str:
        return shorten(drop_pleasantries(text), 90)

    @field_validator("recommendations")
    @classmethod
    def _cap_recommendations(cls, items: list[Recommendation]) -> list[Recommendation]:
        return [r for r in items if r.skill.strip() and r.action.strip()][:5]

    @field_validator("focus_topics")
    @classmethod
    def _cap_topics(cls, items: list[str]) -> list[str]:
        topics: list[str] = []
        for item in items:
            topic = " ".join(item.split())[:80]
            if topic and topic.lower() not in {t.lower() for t in topics}:
                topics.append(topic)
        return topics[:5]


ADVICE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are the Career Advisor of an interview-preparation app. You receive a skill "
            "match between a candidate's CV and a job offer, already computed: score from 0 to "
            "100 and a level per skill (strong = listed and used in an experience, basic = "
            "listed or mentioned only, partial = a related skill, missing = no trace). Don't "
            "change or recompute them. Explain the fit honestly and plan the preparation: "
            "missing required skills first, then partial ones, then skills that are listed "
            "but never demonstrated. Be specific: name the candidate's real projects and "
            "tools. No greeting, no introduction of yourself. Write to the candidate as "
            "'you'. Write everything in {language}{formality}.",
        ),
        (
            "human",
            "<job>\n{job}\n</job>\n\n<candidate>\n{candidate}\n</candidate>\n\n"
            "<match>\n{match}\n</match>",
        ),
    ]
)


class MatchAdvisor(Protocol):
    def advise(
        self,
        match: dict[str, Any],
        candidate: dict[str, Any],
        job: dict[str, Any],
        language: str = "en",
    ) -> MatchAdvice: ...


class LLMMatchAdvisor:
    def __init__(self) -> None:
        self.model = get_chat_model(temperature=0.3)

    def advise(
        self,
        match: dict[str, Any],
        candidate: dict[str, Any],
        job: dict[str, Any],
        language: str = "en",
    ) -> MatchAdvice:
        chain = ADVICE_PROMPT | self.model.with_structured_output(MatchAdvice, method="json_schema")
        # The advisor needs the gist of the CV, not every field (context window).
        profile = {
            "headline": candidate.get("headline"),
            "seniority": candidate.get("seniority"),
            "experiences": candidate.get("experiences", [])[:6],
        }
        try:
            result = chain.invoke(
                {
                    "job": json.dumps(job, ensure_ascii=False),
                    "candidate": json.dumps(profile, ensure_ascii=False),
                    "match": json.dumps(match, ensure_ascii=False),
                    "language": LANGUAGE_NAMES.get(Language(language), "English"),
                    "formality": ", addressing the candidate as 'vous'" if language == "fr" else "",
                }
            )
        except Exception as exc:
            logger.exception("Match advice failed")
            raise ServiceUnavailableError(
                "The AI model is unavailable. Is Ollama running?"
            ) from exc
        advice = MatchAdvice.model_validate(result)
        if not advice.summary:  # the model only wrote pleasantries
            advice.summary = fallback_summary(match, language)
        return advice


def fallback_summary(match: dict[str, Any], language: str = "en") -> str:
    """A plain summary built from the computed match, when the model's is unusable."""
    covered, total, score = match["required_covered"], match["required_total"], match["score"]
    gaps = ", ".join(match["gaps"][:3])
    if language == "fr":
        text = f"Votre profil couvre {covered} des {total} compétences requises ({score} %)."
        return f"{text} À travailler en priorité : {gaps}." if gaps else text
    text = f"Your profile covers {covered} of the {total} required skills ({score}%)."
    return f"{text} Work on these first: {gaps}." if gaps else text


def get_match_advisor() -> MatchAdvisor:
    """FastAPI dependency; tests override it with a fake."""
    if get_settings().ai_backend == "offline":
        from dojo.ai.offline import OfflineMatchAdvisor

        return OfflineMatchAdvisor()
    return LLMMatchAdvisor()
