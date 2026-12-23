"""The interview workflow as a LangGraph state machine.

    START → plan → ask → wait_for_answer → evaluate → coach → decide_next
                    ↑                                              │
                    └──────────── (follow-up or next topic) ───────┘
                                                                   └→ END when all topics are done

- plan, ask: Interviewer agent      - evaluate: Evaluator agent
- ask first retrieves similar questions from the question bank (RAG), if a
  retriever is given; follow-ups don't, they dig into the last answer instead.
- coach: Coach agent                - decide_next: plain code (adaptive routing)
- coach only runs in practice mode. The other modes hide the feedback until the end, so
  it is written after the next question is sent (modules/interviews/feedback.py).
- wait_for_answer pauses the graph with `interrupt()`. The checkpointer saves
  the state, the HTTP request returns, and the next request resumes the graph
  with the candidate's answer (`Command(resume=answer)`).
"""

import logging
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from dojo.ai.interview.agents import InterviewAgents, InterviewContext
from dojo.ai.interview.references import QuestionRetriever, ReferenceQuestion
from dojo.ai.interview.schemas import Evaluation
from dojo.ai.interview.settings import InterviewSettings
from dojo.ai.interview.state import InterviewState, Turn
from dojo.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)

REFERENCES_PER_QUESTION = 3

# Used if the model returns no usable plan.
FALLBACK_TOPICS = [
    "Introduce yourself and your most relevant experience",
    "A technical project you are proud of",
    "How you approach debugging a hard problem",
    "Working in a team and handling disagreement",
    "Why this role interests you",
]
FALLBACK_TOPICS_FR = [
    "Présentation et expérience la plus pertinente",
    "Un projet technique dont vous êtes fier",
    "Votre méthode pour résoudre un bug difficile",
    "Travail en équipe et gestion des désaccords",
    "Pourquoi ce poste vous intéresse",
]

MAX_TOPIC_CHARS = 80

# A follow-up is asked when the Evaluator flags the answer AND it scored below this.
FOLLOW_UP_THRESHOLD = 3.5


def clean_topic(raw: str) -> str:
    """Small models sometimes return a whole paragraph as a "topic".

    Keep the title before the first ':' or '?', capped at MAX_TOPIC_CHARS on a word boundary.
    """
    topic = " ".join(raw.split())
    for separator in (":", "?"):
        head = topic.split(separator, 1)[0].strip()
        if len(head) >= 3:
            topic = head
    if len(topic) > MAX_TOPIC_CHARS:
        topic = topic[:MAX_TOPIC_CHARS].rsplit(" ", 1)[0]
    return topic


def clean_topics(raw_topics: list[str], count: int, language: str = "en") -> list[str]:
    """Exactly `count` distinct, short topics: the model's first, then fallbacks."""
    fallbacks = FALLBACK_TOPICS_FR if language == "fr" else FALLBACK_TOPICS
    topics: list[str] = []
    for raw in [*raw_topics, *fallbacks]:
        topic = clean_topic(raw)
        if topic and topic.lower() not in {t.lower() for t in topics}:
            topics.append(topic)
        if len(topics) == count:
            break
    return topics


def interview_context(state: InterviewState) -> InterviewContext:
    return InterviewContext(
        job=state.get("job"),
        candidate=state.get("candidate"),
        settings=InterviewSettings.model_validate(state.get("settings") or {}),
    )


def build_interview_graph(
    agents: InterviewAgents,
    checkpointer: BaseCheckpointSaver,
    retriever: QuestionRetriever | None = None,
) -> CompiledStateGraph:
    context = interview_context

    def plan(state: InterviewState) -> dict[str, Any]:
        ctx = context(state)
        count = state["max_topics"]
        chosen = ctx.settings.focus_topics[:count]
        # The candidate's own topics come first; the Interviewer only fills the rest.
        # One spare topic when some are chosen: the model may repeat one of them.
        missing = count - len(chosen)
        planned = agents.plan(ctx, missing + (1 if chosen else 0)).topics if missing > 0 else []
        # The candidate's topics are kept as typed; only the model's output is cleaned.
        taken = {t.lower() for t in chosen}
        extra = [
            t for t in clean_topics(planned, count, ctx.settings.language) if t.lower() not in taken
        ]
        topics = [*chosen, *extra][:count]
        return {"topics": topics, "topic_index": 0, "follow_up_pending": False, "turns": []}

    def references_for(state: InterviewState, topic: str) -> list[ReferenceQuestion]:
        """The closest bank questions, or none: retrieval must never stop an interview."""
        if retriever is None:
            return []
        settings = context(state).settings
        used = [i for turn in state["turns"] for i in turn.get("reference_ids", [])]
        interview_type = settings.interview_type
        try:
            # The topic alone: adding the job title to the query drowned the topic
            # (measured: the right question fell from rank 1 to rank 7).
            return retriever.similar(
                topic,
                category=None if interview_type == "mixed" else str(interview_type),
                difficulty=str(settings.difficulty),
                language=str(settings.language),
                exclude=used,  # don't inspire two questions with the same reference
                limit=REFERENCES_PER_QUESTION,
            )
        except Exception:
            logger.warning(
                "Question bank retrieval failed, asking without references", exc_info=True
            )
            return []

    def ask(state: InterviewState) -> dict[str, Any]:
        turns = state["turns"]
        follow_up = state["follow_up_pending"]
        topic = state["topics"][state["topic_index"]]
        references = [] if follow_up else references_for(state, topic)
        question = agents.ask(
            context(state),
            topic,
            turns,
            follow_up_on=turns[-1] if follow_up else None,
            references=references,
        )
        turn: Turn = {
            "topic": topic,
            "question": question.question,
            "is_follow_up": follow_up,
            "reference_ids": [r.id for r in references],
        }
        return {"turns": [*turns, turn]}

    def wait_for_answer(state: InterviewState) -> dict[str, Any]:
        turns = state["turns"]
        current = turns[-1]
        # Pause here. The value is what the API shows the candidate.
        answer = interrupt(
            {
                "position": len(turns),
                "topic": current["topic"],
                "question": current["question"],
                "is_follow_up": current["is_follow_up"],
            }
        )
        return {"turns": [*turns[:-1], {**current, "answer": answer}]}

    def evaluate(state: InterviewState) -> dict[str, Any]:
        turns = state["turns"]
        current = turns[-1]
        evaluation = agents.evaluate(context(state), current["question"], current["answer"] or "")
        result = {**evaluation.model_dump(), "overall": evaluation.scores.overall}
        return {"turns": [*turns[:-1], {**current, "evaluation": result}]}

    def coach(state: InterviewState) -> dict[str, Any]:
        turns = state["turns"]
        current = turns[-1]
        evaluation = Evaluation.model_validate(current["evaluation"])
        try:
            feedback = agents.coach(
                context(state), current["question"], current["answer"] or "", evaluation
            )
        except ServiceUnavailableError:
            # Helpful, not required: the interview goes on, and the feedback is written
            # after the next question, like in the other modes.
            return {}
        return {"turns": [*turns[:-1], {**current, "feedback": feedback.model_dump()}]}

    def decide_next(state: InterviewState) -> dict[str, Any]:
        """Adaptive routing, in code: predictable and unit-testable."""
        current = state["turns"][-1]
        evaluation = current["evaluation"] or {}
        wants_follow_up = (
            evaluation.get("needs_follow_up", False)
            and evaluation.get("overall", 5) < FOLLOW_UP_THRESHOLD
            and not current["is_follow_up"]  # at most one follow-up per topic
        )
        if wants_follow_up:
            return {"follow_up_pending": True}

        next_index = state["topic_index"] + 1
        return {
            "follow_up_pending": False,
            "topic_index": next_index,
            "done": next_index >= len(state["topics"]),
        }

    graph = StateGraph(InterviewState)
    graph.add_node("plan", plan)
    graph.add_node("ask", ask)
    graph.add_node("wait_for_answer", wait_for_answer)
    graph.add_node("evaluate", evaluate)
    graph.add_node("coach", coach)
    graph.add_node("decide_next", decide_next)

    graph.add_edge(START, "plan")
    graph.add_edge("plan", "ask")
    graph.add_edge("ask", "wait_for_answer")
    graph.add_edge("wait_for_answer", "evaluate")
    graph.add_conditional_edges(
        "evaluate",
        lambda state: "coach" if context(state).settings.shows_live_feedback else "decide_next",
        ["coach", "decide_next"],
    )
    graph.add_edge("coach", "decide_next")
    graph.add_conditional_edges(
        "decide_next", lambda state: END if state.get("done") else "ask", ["ask", END]
    )

    return graph.compile(checkpointer=checkpointer)
