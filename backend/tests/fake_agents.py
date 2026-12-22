"""Deterministic stand-ins for the Interviewer, Evaluator and Coach.

The evaluation depends on the answer text, so tests can drive every branch:
- contains "vague"   → low scores and needs_follow_up=True  → a follow-up is asked
- contains "flagged" → needs_follow_up=True but high scores → no follow-up (code overrides)
- anything else      → good scores, move on
"""

from dojo.ai.interview.agents import InterviewContext
from dojo.ai.interview.references import ReferenceQuestion
from dojo.ai.interview.schemas import Evaluation, Feedback, InterviewPlan, Question, Scores
from dojo.ai.interview.state import Turn
from dojo.core.exceptions import ServiceUnavailableError


class FakeInterviewAgents:
    def __init__(self, topics: list[str] | None = None, fail: bool = False) -> None:
        self.topics = topics or ["Python basics", "API design", "Teamwork"]
        self.fail = fail
        self.contexts: list[InterviewContext] = []
        self.plan_counts: list[int] = []
        self.references: list[list[ReferenceQuestion]] = []  # what each ask() was shown

    def plan(self, ctx: InterviewContext, count: int) -> InterviewPlan:
        if self.fail:
            raise ServiceUnavailableError("The AI model is unavailable. Is Ollama running?")
        self.contexts.append(ctx)
        self.plan_counts.append(count)
        return InterviewPlan(topics=self.topics[:count])

    def ask(
        self,
        ctx: InterviewContext,
        topic: str,
        transcript: list[Turn],
        follow_up_on: Turn | None,
        references: list[ReferenceQuestion] | None = None,
    ) -> Question:
        self.references.append(references or [])
        prefix = "Follow-up" if follow_up_on else "Question"
        return Question(question=f"{prefix} about {topic}?")

    def evaluate(self, ctx: InterviewContext, question: str, answer: str) -> Evaluation:
        if "vague" in answer:
            return Evaluation(
                scores=Scores(relevance=3, depth=1, structure=2, communication=3),
                strengths=[],
                weaknesses=["No concrete example"],
                needs_follow_up=True,
            )
        flagged = "flagged" in answer
        return Evaluation(
            scores=Scores(relevance=5, depth=4, structure=4, communication=5),
            strengths=["Clear and concrete"],
            weaknesses=[],
            needs_follow_up=flagged,
        )

    def coach(
        self, ctx: InterviewContext, question: str, answer: str, evaluation: Evaluation
    ) -> Feedback:
        return Feedback(feedback="Good effort.", tips=["Give a concrete example."])
