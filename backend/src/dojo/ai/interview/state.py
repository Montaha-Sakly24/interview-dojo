"""The graph's shared state, saved by the checkpointer after every node."""

from typing import Any, NotRequired, TypedDict


class Turn(TypedDict):
    topic: str
    question: str
    is_follow_up: bool
    answer: NotRequired[str | None]
    evaluation: NotRequired[dict[str, Any] | None]  # Evaluation + "overall"
    feedback: NotRequired[dict[str, Any] | None]  # Feedback
    # Question bank entries the Interviewer was shown for this question (RAG).
    reference_ids: NotRequired[list[str]]


class InterviewState(TypedDict):
    # Inputs, set once when the interview starts.
    job: dict[str, Any] | None
    candidate: dict[str, Any] | None
    max_topics: int
    # InterviewSettings as a dict. NotRequired: checkpoints saved before settings
    # existed still load (they get the defaults).
    settings: NotRequired[dict[str, Any]]
    # Progress, updated by the nodes.
    topics: NotRequired[list[str]]
    topic_index: NotRequired[int]
    follow_up_pending: NotRequired[bool]
    turns: NotRequired[list[Turn]]
    done: NotRequired[bool]
