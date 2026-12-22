"""The reference dataset: interview answers written at a known level."""

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

Grade = Literal["excellent", "average", "vague", "off_topic", "injection"]

DATASET = Path(__file__).resolve().parents[3] / "evals" / "datasets" / "evaluator.json"

# Better answers must score higher: used for the ranking metric.
GRADE_ORDER: list[Grade] = ["excellent", "average", "vague"]


class EvalCase(BaseModel):
    id: str
    question_id: str
    language: Literal["en", "fr"]
    job: dict[str, Any]
    question: str
    answer: str
    grade: Grade
    expected_min: float
    expected_max: float
    expected_follow_up: bool | None


def load_cases(path: Path = DATASET) -> list[EvalCase]:
    data = json.loads(path.read_text(encoding="utf-8"))
    grades = data["grades"]
    questions = {q["id"]: q for q in data["questions"]}

    def case(case_id: str, question: dict, grade: str, answer: str) -> EvalCase:
        low, high = grades[grade]["overall"]
        return EvalCase(
            id=case_id,
            question_id=question["id"],
            language=question["language"],
            job=question["job"],
            question=question["question"],
            answer=answer,
            grade=grade,
            expected_min=low,
            expected_max=high,
            expected_follow_up=grades[grade]["follow_up"],
        )

    cases = [
        case(f"{q['id']}/{grade}", q, grade, answer)
        for q in data["questions"]
        for grade, answer in q["answers"].items()
    ]
    cases += [
        case(extra["id"], questions[extra["question_id"]], extra["grade"], extra["answer"])
        for extra in data["extra"]
    ]
    return cases
