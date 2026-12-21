"""Turns evaluated interview turns into report numbers. Pure functions: no DB, no LLM.

Numbers are computed in code, not asked from the LLM: they must be exact,
reproducible and comparable from one interview to the next.
"""

from collections import Counter
from dataclasses import dataclass, field
from statistics import mean
from typing import Any

CRITERIA = ("relevance", "depth", "structure", "communication")


@dataclass
class TopicScore:
    topic: str
    score: float
    questions: int


@dataclass
class ScoreSummary:
    overall: float
    criteria: dict[str, float]
    topics: list[TopicScore]
    answered: int
    follow_ups: int
    # Most frequent strengths and weaknesses across all answers.
    recurring_strengths: list[str] = field(default_factory=list)
    recurring_weaknesses: list[str] = field(default_factory=list)


def _round(value: float) -> float:
    return round(value, 2)


def summarize_scores(turns: list[dict[str, Any]]) -> ScoreSummary:
    """`turns`: dicts with topic, is_follow_up and evaluation (scores, overall, ...)."""
    evaluated = [t for t in turns if t.get("evaluation")]
    if not evaluated:
        raise ValueError("No evaluated answers to summarize.")

    criteria = {
        name: _round(mean(t["evaluation"]["scores"][name] for t in evaluated)) for name in CRITERIA
    }

    by_topic: dict[str, list[float]] = {}
    for turn in evaluated:  # dicts keep insertion order: topics stay in interview order
        by_topic.setdefault(turn["topic"], []).append(turn["evaluation"]["overall"])
    topics = [
        TopicScore(topic=topic, score=_round(mean(scores)), questions=len(scores))
        for topic, scores in by_topic.items()
    ]

    return ScoreSummary(
        overall=_round(mean(t["evaluation"]["overall"] for t in evaluated)),
        criteria=criteria,
        topics=topics,
        answered=len(evaluated),
        follow_ups=sum(1 for t in evaluated if t.get("is_follow_up")),
        recurring_strengths=_most_common(evaluated, "strengths"),
        recurring_weaknesses=_most_common(evaluated, "weaknesses"),
    )


def _most_common(turns: list[dict[str, Any]], key: str, limit: int = 5) -> list[str]:
    counter = Counter(
        item.strip() for t in turns for item in t["evaluation"].get(key, []) if item.strip()
    )
    return [item for item, _ in counter.most_common(limit)]
