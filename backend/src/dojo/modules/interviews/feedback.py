"""The Coach's feedback for the modes that hide it until the end.

In realistic and timed modes nobody can read the feedback during the interview, so the
candidate must not wait for it (about 15 s per answer on a local model). It is written
here instead, after the next question was sent, while the candidate is answering.

Nothing else depends on it: follow-ups and the report use the evaluation.
"""

import logging
import uuid

from sqlalchemy import select

from dojo.ai.interview.engine import InterviewEngine
from dojo.core.database import SessionFactory
from dojo.modules.interviews.models import InterviewTurn

logger = logging.getLogger(__name__)


def write_missing_feedback(
    sessions: SessionFactory, engine: InterviewEngine, interview_id: uuid.UUID
) -> None:
    """Write the feedback of every evaluated turn that has none.

    Runs after the response, so it never raises. Looking for *every* missing one makes it
    self-healing: what a crash or a stopped model left out is written by the next call
    (the next answer, or the report).
    """
    try:
        with sessions() as db:
            missing = [
                t.id
                for t in db.scalars(
                    select(InterviewTurn)
                    .where(InterviewTurn.interview_id == interview_id)
                    .order_by(InterviewTurn.position)
                )
                if _needs_feedback(t)
            ]
        for turn_id in missing:
            _write(sessions, engine, interview_id, turn_id)
    except Exception:
        logger.warning("Feedback of interview %s is incomplete", interview_id, exc_info=True)


def _write(
    sessions: SessionFactory,
    engine: InterviewEngine,
    interview_id: uuid.UUID,
    turn_id: uuid.UUID,
) -> None:
    with sessions() as db:
        turn = db.get(InterviewTurn, turn_id)
        if turn is None or not _needs_feedback(turn):
            return
        question, answer, evaluation = turn.question, turn.answer, turn.evaluation

    # No session, so no lock, during the LLM call: the next answer must not wait for it.
    feedback = engine.coach(str(interview_id), question, answer, evaluation)

    with sessions() as db:
        turn = db.get(InterviewTurn, turn_id)
        if turn is not None:  # the interview may have been deleted meanwhile
            turn.feedback = feedback
            db.commit()


def _needs_feedback(turn: InterviewTurn) -> bool:
    return turn.evaluation is not None and turn.feedback is None
