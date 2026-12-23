"""The three specialized agents. Each wraps one prompt + one output schema.

The graph depends on the `InterviewAgents` protocol, so tests can plug in
deterministic fakes and run the whole workflow without an LLM.
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel

from dojo.ai.interview.guard import guard_evaluation
from dojo.ai.interview.references import ReferenceQuestion, format_references
from dojo.ai.interview.schemas import Evaluation, Feedback, InterviewPlan, Question
from dojo.ai.interview.settings import LANGUAGE_NAMES, InterviewSettings, Language
from dojo.ai.interview.state import Turn
from dojo.ai.llm.client import get_chat_model
from dojo.ai.prompts.interview import (
    COACH_PROMPT,
    DIFFICULTY_GUIDANCE,
    EVALUATION_PROMPT,
    FOLLOW_UP_INSTRUCTION,
    FRENCH_RULE,
    LANGUAGE_RULE,
    PLAN_PROMPT,
    QUESTION_PROMPT,
    TYPE_GUIDANCE,
)
from dojo.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)

# A backstop. The schema already bounds the text (see Feedback): this must stay above that
# bound, because cutting the output here would leave invalid JSON.
COACH_MAX_TOKENS = 600


@dataclass
class InterviewContext:
    """What every agent may know about the interview."""

    job: dict[str, Any] | None
    candidate: dict[str, Any] | None
    settings: InterviewSettings = field(default_factory=InterviewSettings)

    def style(self, *, interview_type: bool = True, difficulty: bool = True) -> str:
        """The settings as instructions for a system prompt."""
        parts = []
        if interview_type:
            parts.append(TYPE_GUIDANCE[self.settings.interview_type])
        if difficulty:
            parts.append(DIFFICULTY_GUIDANCE[self.settings.difficulty])
        parts.append(LANGUAGE_RULE.format(language=LANGUAGE_NAMES[self.settings.language]))
        if self.settings.language == Language.FR:
            parts.append(FRENCH_RULE)
        return "\n".join(parts)

    def job_text(self) -> str:
        return json.dumps(self.job, ensure_ascii=False) if self.job else "General interview."

    def candidate_text(self) -> str:
        return json.dumps(self.candidate, ensure_ascii=False) if self.candidate else "Unknown."


class InterviewAgents(Protocol):
    def plan(self, ctx: InterviewContext, count: int) -> InterviewPlan: ...

    def ask(
        self,
        ctx: InterviewContext,
        topic: str,
        transcript: list[Turn],
        follow_up_on: Turn | None,
        references: list[ReferenceQuestion] | None = None,
    ) -> Question: ...

    def evaluate(self, ctx: InterviewContext, question: str, answer: str) -> Evaluation: ...

    def coach(
        self, ctx: InterviewContext, question: str, answer: str, evaluation: Evaluation
    ) -> Feedback: ...


def _run[T: BaseModel](
    model: BaseChatModel, prompt: ChatPromptTemplate, schema: type[T], **inputs: Any
) -> T:
    chain = prompt | model.with_structured_output(schema, method="json_schema")
    try:
        return schema.model_validate(chain.invoke(inputs))
    except Exception as exc:
        logger.exception("Agent call failed (%s)", schema.__name__)
        raise ServiceUnavailableError("The AI model is unavailable. Is Ollama running?") from exc


def format_transcript(turns: list[Turn]) -> str:
    lines = []
    for turn in turns:
        lines.append(f"Interviewer: {turn['question']}")
        if turn.get("answer") is not None:
            lines.append(f"Candidate: {turn['answer']}")
    return "\n".join(lines) or "(the interview is starting)"


class Interviewer:
    """Plans the interview and asks questions, adapting to previous answers."""

    def __init__(self, model: BaseChatModel) -> None:
        self.model = model

    def plan(self, ctx: InterviewContext, count: int) -> InterviewPlan:
        style = ctx.style()
        if ctx.settings.focus_topics:
            chosen = "; ".join(ctx.settings.focus_topics)
            style += f"\nThe candidate already chose these topics, don't repeat them: {chosen}."
        plan = _run(
            self.model,
            PLAN_PROMPT,
            InterviewPlan,
            style=style,
            count=count,
            job=ctx.job_text(),
            candidate=ctx.candidate_text(),
        )
        return InterviewPlan(topics=plan.topics[:count])

    def ask(
        self,
        ctx: InterviewContext,
        topic: str,
        transcript: list[Turn],
        follow_up_on: Turn | None,
        references: list[ReferenceQuestion] | None = None,
    ) -> Question:
        instruction = ""
        if follow_up_on is not None:
            weaknesses = (follow_up_on.get("evaluation") or {}).get("weaknesses") or []
            instruction = FOLLOW_UP_INSTRUCTION.format(
                weaknesses="; ".join(weaknesses) or "details"
            )
        return _run(
            self.model,
            QUESTION_PROMPT,
            Question,
            style=ctx.style(),
            follow_up_instruction=instruction,
            job=ctx.job_text(),
            candidate=ctx.candidate_text(),
            transcript=format_transcript(transcript[-6:]),  # recent context only
            references=format_references(references or []) or "None.",
            topic=topic,
        )


class Evaluator:
    """Scores one answer against fixed criteria."""

    def __init__(self, model: BaseChatModel) -> None:
        self.model = model

    def evaluate(self, ctx: InterviewContext, question: str, answer: str) -> Evaluation:
        evaluation = _run(
            self.model,
            EVALUATION_PROMPT,
            Evaluation,
            style=ctx.style(interview_type=False),
            job=ctx.job_text(),
            question=question,
            answer=answer,
        )
        return guard_evaluation(answer, evaluation)


class Coach:
    """Turns an evaluation into constructive, actionable feedback."""

    def __init__(self, model: BaseChatModel) -> None:
        self.model = model

    def coach(
        self, ctx: InterviewContext, question: str, answer: str, evaluation: Evaluation
    ) -> Feedback:
        return _run(
            self.model,
            COACH_PROMPT,
            Feedback,
            style=ctx.style(interview_type=False, difficulty=False),
            question=question,
            answer=answer,
            scores=evaluation.scores.model_dump(),
            strengths=evaluation.strengths,
            weaknesses=evaluation.weaknesses,
        )


class LLMInterviewAgents:
    """The real agents. Each gets a temperature suited to its job."""

    def __init__(self) -> None:
        self.interviewer = Interviewer(get_chat_model(temperature=0.7))  # varied questions
        self.evaluator = Evaluator(get_chat_model(temperature=0.0))  # consistent scoring
        self.coach_agent = Coach(get_chat_model(temperature=0.3, max_tokens=COACH_MAX_TOKENS))

    def plan(self, ctx: InterviewContext, count: int) -> InterviewPlan:
        return self.interviewer.plan(ctx, count)

    def ask(
        self,
        ctx: InterviewContext,
        topic: str,
        transcript: list[Turn],
        follow_up_on: Turn | None,
        references: list[ReferenceQuestion] | None = None,
    ) -> Question:
        return self.interviewer.ask(ctx, topic, transcript, follow_up_on, references)

    def evaluate(self, ctx: InterviewContext, question: str, answer: str) -> Evaluation:
        return self.evaluator.evaluate(ctx, question, answer)

    def coach(
        self, ctx: InterviewContext, question: str, answer: str, evaluation: Evaluation
    ) -> Feedback:
        return self.coach_agent.coach(ctx, question, answer, evaluation)
