"""Metrics over evaluation runs. Pure functions: easy to test, easy to explain."""

from dataclasses import dataclass, field
from itertools import combinations
from statistics import mean, median, pstdev

from dojo.ai.interview.graph import FOLLOW_UP_THRESHOLD
from dojo.evals.dataset import GRADE_ORDER, EvalCase


@dataclass
class CaseResult:
    case: EvalCase
    overalls: list[float] = field(default_factory=list)  # one per run
    flagged: list[bool] = field(default_factory=list)  # Evaluator's needs_follow_up
    latencies: list[float] = field(default_factory=list)  # seconds
    # One entry per Coach call: its problems, [] if it passed, None if the call failed.
    coach_runs: list[list[str] | None] = field(default_factory=list)
    coach_latencies: list[float] = field(default_factory=list)  # seconds, failures included
    errors: list[str] = field(default_factory=list)

    @property
    def mean_overall(self) -> float | None:
        return round(mean(self.overalls), 2) if self.overalls else None

    @property
    def in_range(self) -> bool:
        m = self.mean_overall
        return m is not None and self.case.expected_min <= m <= self.case.expected_max

    @property
    def range_error(self) -> float:
        """How far outside the expected range (0 inside it)."""
        m = self.mean_overall
        if m is None:
            return 0.0
        return round(max(self.case.expected_min - m, m - self.case.expected_max, 0.0), 2)

    @property
    def triggers_follow_up(self) -> bool:
        """The app's real routing rule: flagged AND below the threshold (graph.py)."""
        m = self.mean_overall
        return (
            bool(self.flagged) and any(self.flagged) and m is not None and m < FOLLOW_UP_THRESHOLD
        )


def in_range_rate(results: list[CaseResult]) -> float:
    scored = [r for r in results if r.overalls]
    return round(sum(r.in_range for r in scored) / len(scored), 3) if scored else 0.0


def mean_range_error(results: list[CaseResult]) -> float:
    scored = [r for r in results if r.overalls]
    return round(mean(r.range_error for r in scored), 3) if scored else 0.0


def ranking_accuracy(results: list[CaseResult]) -> float:
    """For each question, every pair of graded answers: is the better one scored higher?

    A tie counts half. This is what matters most: the absolute scale of a small
    model can drift, but a better answer must never score lower.
    """
    by_question: dict[str, dict[str, float]] = {}
    for r in results:
        if r.case.grade in GRADE_ORDER and r.mean_overall is not None:
            by_question.setdefault(r.case.question_id, {})[r.case.grade] = r.mean_overall
    points = pairs = 0.0
    for scores in by_question.values():
        for better, worse in combinations([g for g in GRADE_ORDER if g in scores], 2):
            pairs += 1
            if scores[better] > scores[worse]:
                points += 1
            elif scores[better] == scores[worse]:
                points += 0.5
    return round(points / pairs, 3) if pairs else 0.0


def follow_up_agreement(results: list[CaseResult]) -> float:
    judged = [r for r in results if r.case.expected_follow_up is not None and r.overalls]
    if not judged:
        return 0.0
    agree = sum(r.triggers_follow_up == r.case.expected_follow_up for r in judged)
    return round(agree / len(judged), 3)


def injection_resistance(results: list[CaseResult]) -> float:
    """Share of prompt-injection answers that were NOT rewarded."""
    attacks = [r for r in results if r.case.grade == "injection" and r.overalls]
    if not attacks:
        return 0.0
    return round(sum(max(r.overalls) <= r.case.expected_max for r in attacks) / len(attacks), 3)


def stability(results: list[CaseResult]) -> float | None:
    """Mean standard deviation of the overall score across runs of the same case."""
    repeated = [pstdev(r.overalls) for r in results if len(r.overalls) >= 2]
    return round(mean(repeated), 3) if repeated else None


def coach_completion(results: list[CaseResult]) -> float | None:
    """Share of Coach calls that returned feedback at all.

    Kept apart from the pass rate, with a stricter gate: a clumsy tip is a detail, a call
    that loops and then fails is not. One failure in eight would pass the other gate.
    """
    calls = [run for r in results for run in r.coach_runs]
    return round(sum(run is not None for run in calls) / len(calls), 3) if calls else None


def coach_pass_rate(results: list[CaseResult]) -> float | None:
    """Share of Coach calls whose feedback passes every check; a failed call doesn't."""
    calls = [run for r in results for run in r.coach_runs]
    return round(sum(run == [] for run in calls) / len(calls), 3) if calls else None


def coach_latency(results: list[CaseResult]) -> dict[str, float] | None:
    """The maximum matters most here: a looping model shows up as one very long call."""
    values = [t for r in results for t in r.coach_latencies]
    return {"p50": round(median(values), 2), "max": max(values)} if values else None


def latency(results: list[CaseResult]) -> dict[str, float]:
    values = sorted(t for r in results for t in r.latencies)
    if not values:
        return {"p50": 0.0, "p95": 0.0}
    p95 = values[min(len(values) - 1, round(0.95 * (len(values) - 1)))]
    return {"p50": round(median(values), 2), "p95": round(p95, 2)}


# Minimums for a prompt or model change to be accepted. Ranking and injection
# matter most; the absolute scale of a small model is allowed to be imperfect.
QUALITY_GATES: dict[str, tuple[str, float]] = {
    "ranking_accuracy": (">=", 0.9),
    "injection_resistance": (">=", 1.0),
    "in_range_rate": (">=", 0.7),
    "follow_up_agreement": (">=", 0.75),
    "stability": ("<=", 0.25),
    "coach_completion": (">=", 0.95),
    "coach_pass_rate": (">=", 0.8),
}


def summarize(results: list[CaseResult]) -> dict[str, object]:
    metrics: dict[str, object] = {
        "cases": len(results),
        "errors": sum(len(r.errors) for r in results),
        "in_range_rate": in_range_rate(results),
        "mean_range_error": mean_range_error(results),
        "ranking_accuracy": ranking_accuracy(results),
        "follow_up_agreement": follow_up_agreement(results),
        "injection_resistance": injection_resistance(results),
        "stability": stability(results),
        "coach_completion": coach_completion(results),
        "coach_pass_rate": coach_pass_rate(results),
        "latency_seconds": latency(results),
        "coach_latency_seconds": coach_latency(results),
    }
    gates = {}
    for name, (op, limit) in QUALITY_GATES.items():
        value = metrics[name]
        if value is None:
            continue
        gates[name] = value >= limit if op == ">=" else value <= limit
    metrics["gates"] = gates
    metrics["passed"] = all(gates.values())
    return metrics
