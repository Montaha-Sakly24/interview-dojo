"""Skill mastery and review schedule. Pure functions: no DB, no LLM.

Like the report scores, everything here is computed in code, so the same
answers always give the same levels and every number can be explained.

- Mastery: weighted average of the answer scores (1-5) for a skill, where each
  older answer counts RECENCY_DECAY times less than the next one. Progress shows
  quickly, and one old bad answer doesn't stick forever.
- Level: weak < 2.5 <= developing < 3.5 <= strong.
- Spaced repetition: the weaker the skill, the sooner it comes back. A skill
  answered well twice in a row waits twice as long (mastered).
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

Level = Literal["weak", "developing", "strong"]
Trend = Literal["up", "down", "flat"]

RECENCY_DECAY = 0.7
WEAK_BELOW = 2.5
STRONG_FROM = 3.5
REVIEW_INTERVAL_DAYS: dict[Level, int] = {"weak": 1, "developing": 3, "strong": 7}
MASTERED_SCORE = 4.0  # two answers in a row at this level double the interval
TREND_MIN_ANSWERS = 4
TREND_THRESHOLD = 0.3  # change in score needed to call it a trend
CONFIDENT_FROM = 3  # fewer answers than this: the level is a first impression


@dataclass(frozen=True)
class Observation:
    score: float  # 1-5
    at: datetime


@dataclass
class SkillMastery:
    key: str
    name: str
    mastery: float
    level: Level
    answers: int
    confident: bool
    trend: Trend | None
    last_practiced: datetime
    next_review: datetime
    history: list[float] = field(default_factory=list)  # scores, oldest first

    def due(self, now: datetime) -> bool:
        return self.next_review <= now


def weighted_mastery(scores: list[float]) -> float:
    """Scores oldest first; the most recent has weight 1, the one before 0.7..."""
    weights = [RECENCY_DECAY ** (len(scores) - 1 - i) for i in range(len(scores))]
    return round(sum(w * s for w, s in zip(weights, scores, strict=True)) / sum(weights), 2)


def level_of(mastery: float) -> Level:
    if mastery < WEAK_BELOW:
        return "weak"
    return "developing" if mastery < STRONG_FROM else "strong"


def trend_of(scores: list[float]) -> Trend | None:
    """Average of the last two answers against the two before them."""
    if len(scores) < TREND_MIN_ANSWERS:
        return None
    change = (scores[-1] + scores[-2]) / 2 - (scores[-3] + scores[-4]) / 2
    if change >= TREND_THRESHOLD:
        return "up"
    return "down" if change <= -TREND_THRESHOLD else "flat"


def review_interval(level: Level, scores: list[float]) -> timedelta:
    days = REVIEW_INTERVAL_DAYS[level]
    if len(scores) >= 2 and min(scores[-2:]) >= MASTERED_SCORE:
        days *= 2
    return timedelta(days=days)


def skill_mastery(key: str, name: str, observations: list[Observation]) -> SkillMastery:
    ordered = sorted(observations, key=lambda o: o.at)
    scores = [o.score for o in ordered]
    mastery = weighted_mastery(scores)
    level = level_of(mastery)
    last = ordered[-1].at
    return SkillMastery(
        key=key,
        name=name,
        mastery=mastery,
        level=level,
        answers=len(scores),
        confident=len(scores) >= CONFIDENT_FROM,
        trend=trend_of(scores),
        last_practiced=last,
        next_review=last + review_interval(level, scores),
        history=scores,
    )


def review_order(skills: list[SkillMastery], now: datetime) -> list[SkillMastery]:
    """Due skills first; among them the weakest, then the longest overdue."""
    due = [s for s in skills if s.due(now)]
    return sorted(due, key=lambda s: (s.mastery, s.next_review))
