"""A small facade over the compiled graph: start an interview, answer a question.

The graph state lives in PostgreSQL (LangGraph's PostgresSaver), keyed by
thread_id = interview id. So an interview paused on a question survives a
server restart, and any API worker can resume it.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy.engine import make_url

from dojo.ai.interview.agents import InterviewAgents, LLMInterviewAgents
from dojo.ai.interview.graph import build_interview_graph, interview_context
from dojo.ai.interview.references import QuestionRetriever
from dojo.ai.interview.schemas import Evaluation
from dojo.ai.interview.settings import InterviewSettings
from dojo.ai.interview.state import Turn
from dojo.core.config import get_settings

# Called with the node that just finished ("evaluate", "coach") and the turn it updated.
ProgressCallback = Callable[[str, Turn], None]
REPORTED_NODES = ("evaluate", "coach")


@dataclass
class EngineStep:
    """What the graph produced since the last call."""

    turns: list[Turn] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    next_question: dict[str, Any] | None = None  # the interrupt payload, if paused

    @property
    def done(self) -> bool:
        return self.next_question is None


class InterviewEngine:
    def __init__(
        self,
        agents: InterviewAgents,
        checkpointer: BaseCheckpointSaver,
        retriever: QuestionRetriever | None = None,
    ) -> None:
        self.agents = agents
        self.graph = build_interview_graph(agents, checkpointer, retriever)

    def start(
        self,
        thread_id: str,
        *,
        job: dict[str, Any] | None,
        candidate: dict[str, Any] | None,
        max_topics: int,
        settings: InterviewSettings | None = None,
    ) -> EngineStep:
        state = {
            "job": job,
            "candidate": candidate,
            "max_topics": max_topics,
            "settings": (settings or InterviewSettings()).model_dump(mode="json"),
        }
        return self._step(self.graph.invoke(state, self._config(thread_id)))

    def answer(
        self, thread_id: str, answer: str, on_progress: ProgressCallback | None = None
    ) -> EngineStep:
        """Resume the graph with the answer, up to the next question (or the end).

        Three agents run in turn, which takes a while: `on_progress` gets each result as
        soon as it exists, so a live client can read the feedback aloud meanwhile.
        """
        config = self._config(thread_id)
        if self.graph.get_state(config).interrupts:
            command: Command | None = Command(resume=answer)
        else:
            # A previous call failed midway (e.g. Ollama crashed during evaluation).
            # The answer is already in the checkpoint: continue where it stopped.
            command = None
        if on_progress is None:
            return self._step(self.graph.invoke(command, config))

        for update in self.graph.stream(command, config, stream_mode="updates"):
            for node in REPORTED_NODES:
                if update.get(node):  # None when the Coach failed
                    on_progress(node, update[node]["turns"][-1])
        snapshot = self.graph.get_state(config)
        return self._step({**snapshot.values, "__interrupt__": snapshot.interrupts})

    def coach(
        self, thread_id: str, question: str, answer: str, evaluation: dict[str, Any]
    ) -> dict[str, Any]:
        """The Coach's feedback on one answer, outside the graph (for the modes that hide it)."""
        state = self.graph.get_state(self._config(thread_id)).values
        feedback = self.agents.coach(
            interview_context(state), question, answer, Evaluation.model_validate(evaluation)
        )
        return feedback.model_dump()

    @staticmethod
    def _config(thread_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread_id}}

    @staticmethod
    def _step(result: dict[str, Any]) -> EngineStep:
        interrupts = result.get("__interrupt__") or []
        return EngineStep(
            turns=list(result.get("turns", [])),
            topics=list(result.get("topics", [])),
            next_question=interrupts[0].value if interrupts else None,
        )


_pool: ConnectionPool | None = None


def _checkpointer_dsn() -> str:
    # LangGraph uses psycopg directly, so drop SQLAlchemy's "+psycopg" driver suffix.
    url = make_url(get_settings().database_url).set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


def setup_checkpointer() -> None:
    """Create LangGraph's checkpoint tables if missing. Call once at startup.

    Never call this inside a request: setup() runs CREATE INDEX CONCURRENTLY,
    which waits for every open transaction to finish, including the request's
    own, so it would wait forever (a self-deadlock).
    """
    with PostgresSaver.from_conn_string(_checkpointer_dsn()) as checkpointer:
        checkpointer.setup()


@lru_cache
def get_interview_engine() -> InterviewEngine:
    """FastAPI dependency: built on first use; tests override it."""
    global _pool
    _pool = ConnectionPool(
        _checkpointer_dsn(),
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        max_size=10,
        open=True,
    )
    from dojo.ai.embeddings import get_embedder, translate_to_english
    from dojo.core.database import SessionLocal
    from dojo.modules.question_bank.retriever import BankRetriever

    if get_settings().ai_backend == "offline":
        from dojo.ai.offline import OfflineInterviewAgents

        retriever = BankRetriever(SessionLocal, get_embedder(), lambda topic: topic)
        return InterviewEngine(OfflineInterviewAgents(), PostgresSaver(_pool), retriever)
    retriever = BankRetriever(SessionLocal, get_embedder(), translate_to_english)
    return InterviewEngine(LLMInterviewAgents(), PostgresSaver(_pool), retriever)


def close_interview_engine() -> None:
    if _pool is not None:
        _pool.close()
