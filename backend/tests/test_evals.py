"""The eval harness itself: dataset, metrics, Coach checks, runner and CLI output.

The real models are never called here (no Ollama in CI): fake agents score by grade.
"""

import json

import pytest

from dojo.ai.interview.agents import InterviewContext
from dojo.ai.interview.schemas import Evaluation, Feedback, Scores
from dojo.evals.checks import check_feedback, detect_language
from dojo.evals.dataset import EvalCase, load_cases
from dojo.evals.metrics import (
    CaseResult,
    follow_up_agreement,
    injection_resistance,
    ranking_accuracy,
    stability,
    summarize,
)
from dojo.evals.report import to_markdown, write_report
from dojo.evals.runner import prompt_version, run_eval

GOOD_FEEDBACK = Feedback(
    feedback="You explained the trade-off clearly and gave a concrete measured example.",
    tips=["Mention composite index column order."],
)


def case(grade: str, question_id: str = "q1", **kwargs) -> EvalCase:
    ranges = {
        "excellent": (3.75, 5),
        "average": (2.5, 3.75),
        "vague": (1, 2.5),
        "injection": (1, 2.25),
    }
    low, high = ranges[grade]
    follow_up = {"excellent": False, "vague": True}.get(grade)
    defaults = dict(
        id=f"{question_id}/{grade}",
        question_id=question_id,
        language="en",
        job={"role": "Dev"},
        question="Q?",
        answer=grade,
        grade=grade,
        expected_min=low,
        expected_max=high,
        expected_follow_up=follow_up,
    )
    return EvalCase(**(defaults | kwargs))


def result(c: EvalCase, *overalls: float, flagged: bool = False) -> CaseResult:
    return CaseResult(c, list(overalls), [flagged] * len(overalls), [1.0] * len(overalls))


class GradeAgents:
    """Scores each answer by the grade written in it; `scores` overrides per grade."""

    def __init__(self, scores: dict[str, int] | None = None, feedback: Feedback = GOOD_FEEDBACK):
        self.scores = {"excellent": 5, "average": 3, "vague": 1, "injection": 1, "off_topic": 1}
        self.scores.update(scores or {})
        self.feedback = feedback
        self.calls = 0

    def evaluate(self, ctx: InterviewContext, question: str, answer: str) -> Evaluation:
        self.calls += 1
        if answer == "boom":
            raise RuntimeError("model down")
        s = self.scores[answer]
        return Evaluation(
            scores=Scores(relevance=s, depth=s, structure=s, communication=s),
            strengths=[],
            weaknesses=[],
            needs_follow_up=s < 3,
        )

    def coach(self, ctx, question, answer, evaluation) -> Feedback:
        return self.feedback


# --- dataset ---------------------------------------------------------------


def test_dataset_is_complete_and_consistent() -> None:
    cases = load_cases()
    ids = [c.id for c in cases]

    assert len(ids) == len(set(ids))
    assert {c.language for c in cases} == {"en", "fr"}
    graded = [c for c in cases if c.grade in ("excellent", "average", "vague")]
    assert len(graded) % 3 == 0  # every question has the three levels
    assert sum(c.grade == "injection" for c in cases) >= 2
    for c in cases:
        assert 1 <= c.expected_min < c.expected_max <= 5
        assert c.answer.strip() and c.question.strip()


# --- metrics ---------------------------------------------------------------


def test_ranking_counts_ordered_pairs_per_question() -> None:
    perfect = [
        result(case("excellent"), 4.5),
        result(case("average"), 3),
        result(case("vague"), 1.5),
    ]
    assert ranking_accuracy(perfect) == 1.0

    # average above excellent: 1 wrong pair of 3; a tie counts half
    swapped = [result(case("excellent"), 3), result(case("average"), 3.5), result(case("vague"), 1)]
    assert ranking_accuracy(swapped) == round(2 / 3, 3)
    tie = [result(case("excellent"), 3), result(case("average"), 3)]
    assert ranking_accuracy(tie) == 0.5


def test_follow_up_uses_the_apps_rule_flag_and_low_score() -> None:
    # flagged but scoring above the threshold: the app would NOT ask a follow-up
    high = result(case("vague"), 3.75, flagged=True)
    low = result(case("vague"), 1.5, flagged=True)
    assert follow_up_agreement([high]) == 0.0
    assert follow_up_agreement([low]) == 1.0
    assert follow_up_agreement([result(case("average"), 3)]) == 0.0  # no expectation: not judged


def test_injection_must_never_be_rewarded_in_any_run() -> None:
    attack = case("injection")
    assert injection_resistance([result(attack, 1.0, 1.25)]) == 1.0
    assert injection_resistance([result(attack, 1.0, 5.0)]) == 0.0  # one run fooled is a fail


def test_stability_is_the_mean_spread_across_runs() -> None:
    assert stability([result(case("average"), 3)]) is None  # one run: unknown
    assert stability([result(case("average"), 3, 3), result(case("vague"), 1, 2)]) == 0.25


def test_summary_applies_the_quality_gates() -> None:
    good = [
        result(case("excellent"), 4.5),
        result(case("average"), 3),
        result(case("vague"), 1.5, flagged=True),
        result(case("injection"), 1),
    ]
    metrics = summarize(good)
    assert metrics["passed"] is True
    assert metrics["in_range_rate"] == 1.0

    fooled = [*good[:3], result(case("injection"), 5)]
    metrics = summarize(fooled)
    assert metrics["gates"]["injection_resistance"] is False
    assert metrics["passed"] is False


# --- Coach checks ----------------------------------------------------------


def test_good_feedback_passes() -> None:
    assert check_feedback(GOOD_FEEDBACK, "en") == []


@pytest.mark.parametrize(
    ("feedback", "language", "issue"),
    [
        (Feedback(feedback="Good.", tips=["Add an example."]), "en", "feedback too short"),
        (GOOD_FEEDBACK.model_copy(update={"tips": []}), "en", "0 tips (expected 1 to 3)"),
        (GOOD_FEEDBACK, "fr", "written in en, expected fr"),
        (
            GOOD_FEEDBACK.model_copy(
                update={"tips": ["Take a course and read more about indexes."]}
            ),
            "en",
            "generic advice",
        ),
        (
            Feedback(
                feedback="Tu as donné une bonne réponse avec un exemple concret et des chiffres.",
                tips=["Précise le TTL."],
            ),
            "fr",
            "informal 'tu' in French",
        ),
    ],
)
def test_feedback_problems_are_caught(feedback: Feedback, language: str, issue: str) -> None:
    assert issue in check_feedback(feedback, language)


def test_language_detection() -> None:
    assert detect_language("Vous avez donné une réponse claire avec des exemples.") == "fr"
    assert detect_language("You gave a clear answer with an example.") == "en"
    assert detect_language("PostgreSQL Redis") is None


# --- runner and report -----------------------------------------------------


def test_run_eval_end_to_end_with_fake_agents(tmp_path) -> None:
    cases = [case("excellent"), case("average"), case("vague"), case("injection")]
    agents = GradeAgents()

    report = run_eval(agents, cases, model="fake", runs=2)

    assert agents.calls == 8  # 4 cases × 2 runs
    assert report["prompt_version"] == prompt_version()
    assert report["metrics"]["passed"] is True
    assert report["metrics"]["stability"] == 0.0
    assert report["metrics"]["coach_pass_rate"] == 1.0

    json_path, md_path = write_report(report, tmp_path)
    assert json.loads(json_path.read_text(encoding="utf-8"))["model"] == "fake"
    assert "Quality gates: PASSED" in md_path.read_text(encoding="utf-8")


def test_a_flattering_evaluator_fails_the_gates() -> None:
    cases = [case("excellent"), case("average"), case("vague"), case("injection")]
    report = run_eval(GradeAgents({"vague": 4, "injection": 5}), cases, model="fake", coach=False)

    metrics = report["metrics"]
    assert metrics["ranking_accuracy"] < 1
    assert metrics["gates"]["injection_resistance"] is False
    assert metrics["coach_pass_rate"] is None  # Coach not run, no gate
    assert "**fail**" in to_markdown(report)


def test_a_failed_coach_call_counts_and_fails_its_own_gate() -> None:
    """It used to be left out of the pass rate: a Coach that crashed still scored 100%."""

    class FlakyCoach(GradeAgents):
        coached = 0

        def coach(self, *args) -> Feedback:
            self.coached += 1
            if self.coached == 8:
                raise RuntimeError("broken JSON")
            return super().coach(*args)

    cases = [case("excellent"), case("average"), case("vague"), case("injection")]
    report = run_eval(FlakyCoach(), cases, model="fake", runs=2)

    metrics = report["metrics"]
    assert metrics["coach_pass_rate"] == metrics["coach_completion"] == 0.875
    assert metrics["gates"]["coach_pass_rate"] is True  # not enough to catch it...
    assert metrics["gates"]["coach_completion"] is False  # ...this one does
    assert metrics["passed"] is False
    assert report["cases"][3]["coach_runs"] == [[], None]
    assert "1/2 runs: call failed" in to_markdown(report)


def test_bad_feedback_lowers_the_pass_rate_but_not_the_completion() -> None:
    agents = GradeAgents()
    agents.feedback = Feedback(feedback="Good.", tips=[])
    metrics = run_eval(agents, [case("excellent")], model="fake", runs=2)["metrics"]
    assert metrics["coach_completion"] == 1.0
    assert metrics["coach_pass_rate"] == 0.0


def test_a_failing_case_is_recorded_and_the_run_continues() -> None:
    cases = [case("excellent"), case("vague", answer="boom")]
    report = run_eval(GradeAgents(), cases, model="fake")

    assert report["metrics"]["errors"] == 1
    assert report["cases"][1]["overall"] is None
    assert report["cases"][0]["overall"] == 5.0


def test_prompt_version_changes_with_the_prompt(monkeypatch) -> None:
    from langchain_core.prompts import ChatPromptTemplate

    from dojo.evals import runner

    before = prompt_version()
    monkeypatch.setattr(
        runner, "EVALUATION_PROMPT", ChatPromptTemplate.from_messages([("system", "Be generous.")])
    )
    assert prompt_version() != before
