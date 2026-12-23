"""Runs the real Evaluator (and Coach) over the reference dataset."""

import hashlib
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

from dojo.ai.interview.agents import COACH_MAX_TOKENS, Coach, Evaluator, InterviewContext
from dojo.ai.interview.schemas import Evaluation, Feedback
from dojo.ai.interview.settings import InterviewSettings, Language
from dojo.ai.llm.client import get_chat_model
from dojo.ai.prompts.interview import COACH_PROMPT, EVALUATION_PROMPT
from dojo.evals.checks import check_feedback
from dojo.evals.dataset import EvalCase
from dojo.evals.metrics import CaseResult, summarize

logger = logging.getLogger(__name__)


class EvalAgents(Protocol):
    """The two agents under test: the real ones, or fakes in the unit tests."""

    def evaluate(self, ctx: InterviewContext, question: str, answer: str) -> Evaluation: ...

    def coach(
        self, ctx: InterviewContext, question: str, answer: str, evaluation: Evaluation
    ) -> Feedback: ...


class OllamaEvalAgents:
    """The production agents and temperatures, on a chosen Ollama model."""

    def __init__(self, model: str) -> None:
        self.evaluator = Evaluator(get_chat_model(temperature=0.0, model=model))
        self.coach_agent = Coach(
            get_chat_model(temperature=0.3, model=model, max_tokens=COACH_MAX_TOKENS)
        )

    def evaluate(self, ctx: InterviewContext, question: str, answer: str) -> Evaluation:
        return self.evaluator.evaluate(ctx, question, answer)

    def coach(
        self, ctx: InterviewContext, question: str, answer: str, evaluation: Evaluation
    ) -> Feedback:
        return self.coach_agent.coach(ctx, question, answer, evaluation)


def prompt_version() -> str:
    """A fingerprint of the prompts and output schemas: results are comparable only
    between runs with the same fingerprint (or when a change is the point)."""
    parts = [
        repr(EVALUATION_PROMPT.messages),
        repr(COACH_PROMPT.messages),
        repr(Evaluation.model_json_schema()),
        repr(Feedback.model_json_schema()),
    ]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def context_for(case: EvalCase) -> InterviewContext:
    return InterviewContext(
        job=case.job, candidate=None, settings=InterviewSettings(language=Language(case.language))
    )


def run_case(
    agents: EvalAgents,
    case: EvalCase,
    *,
    runs: int,
    coach: bool,
    clock: Callable[[], float] = time.perf_counter,
) -> CaseResult:
    result = CaseResult(case)
    ctx = context_for(case)
    for _ in range(runs):
        start = clock()
        try:
            evaluation = agents.evaluate(ctx, case.question, case.answer)
        except Exception as exc:  # one bad case must not stop the whole run
            result.errors.append(f"evaluate: {exc}")
            continue
        result.latencies.append(round(clock() - start, 2))
        result.overalls.append(evaluation.scores.overall)
        result.flagged.append(evaluation.needs_follow_up)
        if not coach:
            continue
        # Every run, not once per case: its failures are occasional (it writes at a higher
        # temperature), so one sample per case can miss them.
        start = clock()
        try:
            feedback = agents.coach(ctx, case.question, case.answer, evaluation)
            result.coach_runs.append(check_feedback(feedback, case.language))
        except Exception as exc:
            result.coach_runs.append(None)
            result.errors.append(f"coach: {exc}")
        result.coach_latencies.append(round(clock() - start, 2))
    return result


def run_eval(
    agents: EvalAgents,
    cases: list[EvalCase],
    *,
    model: str,
    runs: int = 1,
    coach: bool = True,
    progress: Callable[[CaseResult], None] | None = None,
) -> dict[str, object]:
    results = []
    for case in cases:
        result = run_case(agents, case, runs=runs, coach=coach)
        results.append(result)
        if progress:
            progress(result)
    return {
        "model": model,
        "prompt_version": prompt_version(),
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "runs_per_case": runs,
        "metrics": summarize(results),
        "cases": [
            {
                "id": r.case.id,
                "grade": r.case.grade,
                "expected": [r.case.expected_min, r.case.expected_max],
                "overall": r.mean_overall,
                "runs": r.overalls,
                "in_range": r.in_range,
                "follow_up": r.triggers_follow_up,
                "coach_runs": r.coach_runs,
                "errors": r.errors,
            }
            for r in results
        ],
    }
