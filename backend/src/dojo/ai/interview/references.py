"""Reference questions from the question bank, given to the Interviewer (RAG).

Defined here, on the AI side, as a Protocol: the graph only needs "something that
finds similar questions". The pgvector implementation lives in
modules/question_bank/retriever.py and tests use a fake.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ReferenceQuestion:
    id: str
    text: str
    key_points: list[str]
    similarity: float


class QuestionRetriever(Protocol):
    def similar(
        self,
        query: str,
        *,
        category: str | None,
        difficulty: str,
        language: str,
        exclude: list[str],
        limit: int,
    ) -> list[ReferenceQuestion]: ...


def format_references(references: list[ReferenceQuestion]) -> str:
    """The prompt block: each reference with what a good answer covers."""
    lines = []
    for ref in references:
        points = "; ".join(ref.key_points)
        lines.append(f"- {ref.text}" + (f" (a good answer covers: {points})" if points else ""))
    return "\n".join(lines)
