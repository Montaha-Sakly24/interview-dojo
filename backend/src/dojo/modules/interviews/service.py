"""Runs interviews: connects the HTTP API, the database and the LangGraph engine."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from dojo.ai.delivery import DeliveryStats
from dojo.ai.interview.engine import EngineStep, InterviewEngine, ProgressCallback
from dojo.ai.interview.templates import TEMPLATES
from dojo.ai.speech import MAX_AUDIO_BYTES, Transcriber, Transcription
from dojo.core.exceptions import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from dojo.modules.documents.service import DocumentService
from dojo.modules.interviews.models import Interview, InterviewStatus, InterviewTurn
from dojo.modules.interviews.repository import InterviewRepository
from dojo.modules.interviews.schemas import AnswerSubmit, InterviewCreate
from dojo.modules.job_offers.service import JobOfferService
from dojo.modules.learning.sources import SkillSources, skill_sources, tag_turn


class InterviewService:
    def __init__(self, db: Session, engine: InterviewEngine) -> None:
        self.db = db
        self.engine = engine
        self.repo = InterviewRepository(db)
        self.documents = DocumentService(db)
        self.job_offers = JobOfferService(db)

    def start(self, user_id: uuid.UUID, data: InterviewCreate) -> Interview:
        candidate = self._candidate_profile(user_id, data.document_id)
        job = self._job_requirements(user_id, data.job_offer_id)
        if data.template is not None:
            template = TEMPLATES.get(data.template)
            if template is None:
                raise InvalidInputError(f"Unknown role template: {data.template}.")
            job = template.as_job()
        settings = data.settings()

        interview = Interview(
            user_id=user_id,
            document_id=data.document_id,
            job_offer_id=data.job_offer_id,
            template=data.template,
            max_topics=data.max_topics,
            interview_type=settings.interview_type,
            difficulty=settings.difficulty,
            language=settings.language,
            mode=settings.mode,
            answer_time_limit=settings.answer_time_limit,
            focus_topics=settings.focus_topics,
        )
        self.repo.add(interview)  # flush: we need the id as the graph thread id

        try:
            step = self.engine.start(
                str(interview.id),
                job=job,
                candidate=candidate,
                max_topics=data.max_topics,
                settings=settings,
            )
        except Exception:
            self.db.rollback()  # the LLM failed: don't keep a half-created interview
            raise
        interview.topics = step.topics
        self._apply(interview, step)
        self.db.commit()
        return interview

    def answer(
        self,
        user_id: uuid.UUID,
        interview_id: uuid.UUID,
        data: AnswerSubmit,
        on_progress: ProgressCallback | None = None,
    ) -> Interview:
        interview = self._get(user_id, interview_id, lock=True)
        if interview.status != InterviewStatus.IN_PROGRESS:
            raise ConflictError(f"This interview is {interview.status}.")

        current = interview.turns[-1] if interview.turns else None
        if current is None or current.answer is not None or current.position != data.position:
            raise ConflictError("This question was already answered. Reload the interview.")

        try:
            step = self.engine.answer(str(interview.id), data.answer, on_progress)
        except Exception:
            self.db.rollback()  # release the row lock; the candidate can retry
            raise
        self._apply(interview, step)
        self.db.commit()
        return interview

    def transcribe(
        self,
        user_id: uuid.UUID,
        interview_id: uuid.UUID,
        audio: bytes,
        content_type: str | None,
        transcriber: Transcriber,
        *,
        replace: bool = False,
    ) -> Transcription:
        """Transcribe a voice answer to the current question.

        The answer itself is not saved (the candidate reviews the text first); only the
        delivery counts are kept on the turn, added to those of earlier recordings of
        the same answer, or replacing them when the candidate records again.
        """
        if len(audio) > MAX_AUDIO_BYTES:
            raise PayloadTooLargeError("The recording is larger than 10 MB.")
        # Browsers record audio/webm (Chrome, Edge, Firefox) or audio/mp4 (Safari).
        if not content_type or not content_type.startswith(("audio/", "video/webm")):
            raise UnsupportedMediaTypeError("Send an audio recording.")
        if not audio:
            raise InvalidInputError("The recording is empty.")

        interview = self._get(user_id, interview_id)
        if interview.status != InterviewStatus.IN_PROGRESS:
            raise ConflictError(f"This interview is {interview.status}.")
        current = interview.turns[-1] if interview.turns else None
        if current is None or current.answer is not None:
            raise ConflictError("No question is waiting for an answer.")

        result = transcriber.transcribe(
            audio, language=interview.language, context=current.question
        )
        if not result.text:
            raise InvalidInputError("No speech was detected. Check your microphone and try again.")

        # Transcription took seconds: lock the row only now, and check the question
        # is still the one waiting for an answer.
        interview = self._get(user_id, interview_id, lock=True)
        turn = interview.turns[-1]
        if turn.position != current.position or turn.answer is not None:
            raise ConflictError("This question was already answered. Reload the interview.")
        delivery = result.delivery
        if delivery is not None and turn.delivery and not replace:
            delivery = DeliveryStats.model_validate(turn.delivery).merge(delivery)
        if delivery is not None or replace:
            turn.delivery = delivery.model_dump() if delivery else None
        self.db.commit()
        return result.model_copy(update={"delivery": delivery})

    def cancel(self, user_id: uuid.UUID, interview_id: uuid.UUID) -> Interview:
        interview = self._get(user_id, interview_id, lock=True)
        if interview.status != InterviewStatus.IN_PROGRESS:
            raise ConflictError(f"This interview is {interview.status}.")
        interview.status = InterviewStatus.CANCELLED
        self.db.commit()
        return interview

    def get(self, user_id: uuid.UUID, interview_id: uuid.UUID) -> Interview:
        return self._get(user_id, interview_id)

    def list(self, user_id: uuid.UUID, offset: int, limit: int) -> tuple[list[Interview], int]:
        return self.repo.list_for_user(user_id, offset, limit)

    # --- helpers -----------------------------------------------------------

    def _get(self, user_id: uuid.UUID, interview_id: uuid.UUID, *, lock: bool = False) -> Interview:
        interview = self.repo.get_for_user(user_id, interview_id, lock=lock)
        if interview is None:
            raise NotFoundError("Interview not found.")
        return interview

    def _candidate_profile(
        self, user_id: uuid.UUID, document_id: uuid.UUID | None
    ) -> dict[str, Any] | None:
        if document_id is None:
            return None
        document = self.documents.get(user_id, document_id)
        if document.profile is None:
            raise InvalidInputError("Analyze the CV first (POST /documents/{id}/analyze).")
        return document.profile

    def _job_requirements(
        self, user_id: uuid.UUID, job_offer_id: uuid.UUID | None
    ) -> dict[str, Any] | None:
        if job_offer_id is None:
            return None
        offer = self.job_offers.get(user_id, job_offer_id)
        if offer.requirements is None:
            raise InvalidInputError("Analyze the job offer first (POST /job-offers/{id}/analyze).")
        return {"title": offer.title, "company": offer.company, **offer.requirements}

    def _apply(self, interview: Interview, step: EngineStep) -> None:
        """Copy the graph's turns into our tables (the API's source of truth)."""
        existing = {turn.position: turn for turn in interview.turns}
        now = datetime.now(UTC)
        sources: SkillSources | None = None
        for position, data in enumerate(step.turns, start=1):
            turn = existing.get(position)
            if turn is None:
                turn = InterviewTurn(
                    position=position,
                    topic=data["topic"][:300],
                    question=data["question"],
                    is_follow_up=data["is_follow_up"],
                )
                sources = sources or skill_sources(self.db, interview)
                turn.skills = tag_turn(
                    self.db, sources, turn, interview.turns, data.get("reference_ids", [])
                )
                interview.turns.append(turn)
            if data.get("answer") is not None and turn.answer is None:
                turn.answer = data["answer"]
                turn.answered_at = now
            turn.evaluation = data.get("evaluation")
            if data.get("feedback"):  # absent when written later (see feedback.py)
                turn.feedback = data["feedback"]

        if step.done:
            interview.status = InterviewStatus.COMPLETED
            interview.completed_at = now
