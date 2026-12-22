"""Where a turn's skills come from: the interview's job and CV, and the bank."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from dojo.ai.interview.templates import TEMPLATES
from dojo.modules.documents.models import Document
from dojo.modules.interviews.models import Interview, InterviewTurn
from dojo.modules.job_offers.models import JobOffer
from dojo.modules.learning.tagging import tag_skills
from dojo.modules.question_bank.models import BankQuestion


@dataclass(frozen=True)
class SkillSources:
    job_skills: list[str]
    candidate_skills: list[str]


def skill_sources(db: Session, interview: Interview) -> SkillSources:
    job: dict = {}
    if interview.job_offer_id is not None:
        offer = db.get(JobOffer, interview.job_offer_id)
        job = (offer.requirements or {}) if offer else {}
    elif interview.template in TEMPLATES:
        job = TEMPLATES[interview.template].as_job()
    profile: dict = {}
    if interview.document_id is not None:
        document = db.get(Document, interview.document_id)
        profile = (document.profile or {}) if document else {}
    return SkillSources(
        job_skills=[*job.get("required_skills", []), *job.get("nice_to_have_skills", [])],
        candidate_skills=list(profile.get("skills", [])),
    )


def reference_skills(db: Session, reference_ids: Sequence[str]) -> list[str]:
    ids = []
    for value in reference_ids:
        try:
            ids.append(uuid.UUID(value))
        except ValueError:
            continue
    if not ids:
        return []
    rows = db.scalars(select(BankQuestion.skills).where(BankQuestion.id.in_(ids)))
    return [skill for skills in rows for skill in skills]


def tag_turn(
    db: Session,
    sources: SkillSources,
    turn: InterviewTurn,
    earlier: Sequence[InterviewTurn],
    reference_ids: Sequence[str] = (),
) -> list[str]:
    """Tags a turn; a follow-up inherits the skills of the question it follows."""
    previous = next(
        (t.skills for t in reversed(earlier) if t.topic == turn.topic and t.skills), None
    )
    return tag_skills(
        turn.topic,
        turn.question,
        job_skills=sources.job_skills,
        candidate_skills=sources.candidate_skills,
        # Only the closest reference: the second one was measured to add skills the
        # question doesn't exercise ("ORM" on a question about SQL indexes).
        reference_skills=reference_skills(db, reference_ids[:1]),
        previous=previous if turn.is_follow_up else None,
    )
