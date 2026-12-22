"""Unit tests for report numbers: pure functions, no DB, no LLM."""

import pytest

from dojo.modules.reports.scoring import summarize_scores


def turn(topic: str, scores: tuple[int, int, int, int], follow_up=False, weak=(), strong=()):
    names = ("relevance", "depth", "structure", "communication")
    return {
        "topic": topic,
        "is_follow_up": follow_up,
        "evaluation": {
            "scores": dict(zip(names, scores, strict=True)),
            "overall": sum(scores) / 4,
            "weaknesses": list(weak),
            "strengths": list(strong),
        },
    }


def test_averages_per_criterion_and_overall() -> None:
    summary = summarize_scores([turn("A", (5, 4, 3, 4)), turn("B", (3, 2, 3, 4))])

    assert summary.criteria == {
        "relevance": 4.0,
        "depth": 3.0,
        "structure": 3.0,
        "communication": 4.0,
    }
    assert summary.overall == 3.5
    assert summary.answered == 2


def test_follow_ups_count_towards_their_topic() -> None:
    summary = summarize_scores(
        [
            turn("RAG", (2, 2, 2, 2)),
            turn("RAG", (4, 4, 4, 4), follow_up=True),
            turn("Teamwork", (5, 5, 5, 5)),
        ]
    )

    assert [(t.topic, t.score, t.questions) for t in summary.topics] == [
        ("RAG", 3.0, 2),
        ("Teamwork", 5.0, 1),
    ]
    assert summary.follow_ups == 1


def test_recurring_feedback_is_ranked_by_frequency() -> None:
    summary = summarize_scores(
        [
            turn("A", (3, 3, 3, 3), weak=["No example", "Too long"]),
            turn("B", (3, 3, 3, 3), weak=["No example"], strong=["Clear"]),
        ]
    )

    assert summary.recurring_weaknesses == ["No example", "Too long"]
    assert summary.recurring_strengths == ["Clear"]


def test_unanswered_turns_are_ignored_and_empty_input_fails() -> None:
    summary = summarize_scores([turn("A", (4, 4, 4, 4)), {"topic": "B", "evaluation": None}])
    assert summary.answered == 1

    with pytest.raises(ValueError):
        summarize_scores([{"topic": "A", "evaluation": None}])


def test_alembic_ignores_tables_it_does_not_own() -> None:
    """LangGraph's checkpoint tables must never appear as DROP TABLE in a migration."""
    import importlib.util
    from pathlib import Path

    from alembic.config import Config
    from alembic.runtime.environment import EnvironmentContext
    from alembic.script import ScriptDirectory

    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    script = ScriptDirectory.from_config(config)
    with EnvironmentContext(config, script):
        spec = importlib.util.spec_from_file_location("env_under_test", script.env_py_location)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception:
            pass  # running migrations needs a live context; we only need include_object

    include = module.include_object
    assert include(None, "checkpoints", "table", reflected=True, compare_to=None) is False
    assert include(None, "users", "table", reflected=True, compare_to=object()) is True
    assert include(None, "reports", "table", reflected=False, compare_to=None) is True


def test_coach_text_cleanup_drops_announcements_and_placeholders() -> None:
    from dojo.ai.text import clean_coach_text

    text = (
        "Dear [Name], you showed solid RAG knowledge. Work on structure. "
        "Here is a detailed analysis of your performance based on the data."
    )

    assert clean_coach_text(text) == "Dear, you showed solid RAG knowledge. Work on structure."


def test_coach_text_cleanup_drops_echoed_field_names() -> None:
    from dojo.ai.text import clean_coach_text

    # Seen live: the Coach echoed the schema field name after announcing its tips.
    text = (
        "Your explanation of SQL indexes is a good start. "
        "Here are some tips to improve your answer: `tips`"
    )
    assert clean_coach_text(text) == "Your explanation of SQL indexes is a good start."


def test_coach_text_cleanup_handles_curly_apostrophes() -> None:
    from dojo.ai.text import clean_coach_text

    text = "It was a valuable experience. Here’s a detailed breakdown of your performance."

    assert clean_coach_text(text) == "It was a valuable experience."
