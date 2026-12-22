"""Unit tests for skill tagging and mastery: pure functions, no DB, no LLM."""

from datetime import UTC, datetime, timedelta

import pytest

from dojo.modules.learning.mastery import (
    Observation,
    level_of,
    review_interval,
    review_order,
    skill_mastery,
    trend_of,
    weighted_mastery,
)
from dojo.modules.learning.tagging import skill_key, skill_name, tag_skills

T0 = datetime(2026, 12, 1, tzinfo=UTC)
JOB = ["Python or Java", "experience with LLMs and prompt engineering", "vector databases", "SQL"]


# --- Tagging -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("experience with LLMs", "LLMs"), ("Solid knowledge of SQL", "SQL"), ("docker", "Docker")],
)
def test_skill_name_drops_filler_words(raw: str, expected: str) -> None:
    assert skill_name(raw) == expected


def test_two_spellings_share_a_key() -> None:
    assert skill_key("LLMs") == skill_key("large language models")
    assert skill_key("Vector databases") == skill_key("vector database")


def test_tags_job_skills_named_in_the_question() -> None:
    tags = tag_skills(
        "Data access", "How would you write this SQL query in Python?", job_skills=JOB
    )

    assert tags == ["Python", "SQL"]  # "Python or Java": the alternative actually named


def test_a_specific_tool_tags_its_category() -> None:
    tags = tag_skills("Search", "Why did you pick Qdrant for your assistant?", job_skills=JOB)

    assert tags == ["Vector databases"]


def test_and_requirements_tag_each_part_found() -> None:
    tags = tag_skills("Prompts", "How do you do prompt engineering?", job_skills=JOB)

    assert tags == ["Prompt engineering"]


def test_bank_reference_skills_come_first_and_duplicates_merge() -> None:
    tags = tag_skills(
        "RAG", "Explain your SQL schema.", job_skills=JOB, reference_skills=["RAG", "SQL"]
    )

    # "SQL" from the job is the same skill: not added twice. RAG is LLM work, so
    # the job's "LLMs" is tagged too (same category rule as the skill match).
    assert tags == ["RAG", "SQL", "LLMs"]


def test_follow_up_inherits_skills_and_adds_the_ones_it_names() -> None:
    assert tag_skills("Teamwork", "What did you learn?", previous=["Teamwork"]) == ["Teamwork"]
    assert tag_skills("Data", "And the SQL?", job_skills=JOB, previous=["PostgreSQL"]) == [
        "PostgreSQL",
        "SQL",
    ]
    assert tag_skills("Teamwork", "Tell me about a conflict.", job_skills=JOB) == []


# --- Mastery -----------------------------------------------------------------


def test_recent_answers_weigh_more() -> None:
    assert weighted_mastery([4.0]) == 4.0
    # weights 0.7 and 1: (0.7 × 2 + 1 × 4) / 1.7
    assert weighted_mastery([2.0, 4.0]) == 3.18
    assert weighted_mastery([4.0, 2.0]) < 3.0  # a recent drop shows


@pytest.mark.parametrize(
    ("mastery", "level"),
    [(2.49, "weak"), (2.5, "developing"), (3.49, "developing"), (3.5, "strong")],
)
def test_levels(mastery: float, level: str) -> None:
    assert level_of(mastery) == level


def test_trend_needs_four_answers() -> None:
    assert trend_of([2, 3, 4]) is None
    assert trend_of([2, 2, 4, 4]) == "up"
    assert trend_of([4, 4, 3, 3]) == "down"
    assert trend_of([3, 3, 3.2, 3]) == "flat"


def test_review_intervals_grow_with_mastery() -> None:
    assert review_interval("weak", [2]) == timedelta(days=1)
    assert review_interval("developing", [3]) == timedelta(days=3)
    assert review_interval("strong", [3.5, 3.8]) == timedelta(days=7)
    assert review_interval("strong", [4.0, 4.5]) == timedelta(days=14)  # mastered


def test_skill_mastery_schedules_the_next_review() -> None:
    skill = skill_mastery(
        "sql",
        "SQL",
        [Observation(2.0, T0 + timedelta(days=1)), Observation(1.5, T0)],  # any order
    )

    assert skill.history == [1.5, 2.0]
    assert skill.level == "weak"
    assert not skill.confident  # only two answers
    assert skill.last_practiced == T0 + timedelta(days=1)
    assert skill.next_review == T0 + timedelta(days=2)
    assert not skill.due(T0 + timedelta(days=1, hours=12))
    assert skill.due(T0 + timedelta(days=2))


def test_review_order_puts_the_weakest_due_skill_first() -> None:
    weak = skill_mastery("a", "A", [Observation(2.0, T0)])
    developing = skill_mastery("b", "B", [Observation(3.0, T0)])
    strong = skill_mastery("c", "C", [Observation(4.5, T0)])

    assert [s.name for s in review_order([strong, developing, weak], T0 + timedelta(days=4))] == [
        "A",
        "B",
    ]  # the strong skill waits a week
