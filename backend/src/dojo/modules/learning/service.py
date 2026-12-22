import uuid
from collections import defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from dojo.modules.interviews.models import Interview, InterviewTurn
from dojo.modules.learning.mastery import (
    Observation,
    SkillMastery,
    level_of,
    review_order,
    skill_mastery,
    weighted_mastery,
)
from dojo.modules.learning.schemas import (
    BankQuestionRead,
    CriterionProgress,
    Progress,
    ReviewItem,
    ReviewPlan,
    SkillProgress,
)
from dojo.modules.learning.sources import skill_sources, tag_turn
from dojo.modules.learning.tagging import skill_key
from dojo.modules.matches.matching import mentions, normalize
from dojo.modules.question_bank.models import BankQuestion
from dojo.modules.reports.scoring import CRITERIA

QUESTIONS_PER_SKILL = 2
# Practice a weak skill with easier questions, a strong one with harder ones.
DIFFICULTY_FOR = {"weak": "beginner", "developing": "intermediate", "strong": "advanced"}
DIFFICULTIES = ["beginner", "intermediate", "advanced"]


class LearningService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def progress(self, user_id: uuid.UUID, now: datetime) -> Progress:
        turns = self._answered_turns(user_id)
        skills = self._skills(turns)
        criteria = [
            CriterionProgress(name=name, mastery=m, level=level_of(m))
            for name in CRITERIA
            if (m := self._criterion(turns, name)) is not None
        ]
        upcoming = [s.next_review for s in skills if not s.due(now)]
        return Progress(
            answered=len(turns),
            skills=[_read(s, now) for s in sorted(skills, key=lambda s: s.mastery)],
            criteria=criteria,
            due=sum(1 for s in skills if s.due(now)),
            next_review_at=min(upcoming) if upcoming else None,
        )

    def review_plan(self, user_id: uuid.UUID, now: datetime, limit: int) -> ReviewPlan:
        skills = self._skills(self._answered_turns(user_id))
        due = review_order(skills, now)[:limit]
        bank = list(self.db.scalars(select(BankQuestion)))
        items = [ReviewItem(skill=_read(s, now), questions=_questions_for(s, bank)) for s in due]
        upcoming = [s.next_review for s in skills if not s.due(now)]
        weakest = due[0].level if due else "developing"
        return ReviewPlan(
            items=items,
            focus_topics=[s.name for s in due],
            difficulty=DIFFICULTY_FOR[weakest],
            next_review_at=min(upcoming) if upcoming else None,
        )

    # --- internals -------------------------------------------------------------

    def _answered_turns(self, user_id: uuid.UUID) -> list[InterviewTurn]:
        turns = list(
            self.db.scalars(
                select(InterviewTurn)
                .join(Interview)
                .where(
                    Interview.user_id == user_id,
                    InterviewTurn.answered_at.is_not(None),
                    InterviewTurn.evaluation.is_not(None),
                )
                .order_by(InterviewTurn.answered_at, InterviewTurn.position)
            )
        )
        self._tag_untagged(turns)
        return turns

    def _tag_untagged(self, turns: list[InterviewTurn]) -> None:
        """Turns saved before tagging existed are tagged once, then stored."""
        untagged = [t for t in turns if t.skills is None]
        if not untagged:
            return
        by_interview: dict[uuid.UUID, list[InterviewTurn]] = defaultdict(list)
        for turn in untagged:
            by_interview[turn.interview_id].append(turn)
        for interview_id in by_interview:
            interview = self.db.get(Interview, interview_id)
            sources = skill_sources(self.db, interview)
            for turn in sorted(interview.turns, key=lambda t: t.position):
                if turn.skills is None:
                    earlier = [t for t in interview.turns if t.position < turn.position]
                    turn.skills = tag_turn(self.db, sources, turn, earlier)
        self.db.commit()

    def _skills(self, turns: list[InterviewTurn]) -> list[SkillMastery]:
        observations: dict[str, list[Observation]] = defaultdict(list)
        names: dict[str, str] = {}
        for turn in turns:
            score = (turn.evaluation or {}).get("overall")
            if score is None:
                continue
            for name in turn.skills or []:
                key = skill_key(name)
                observations[key].append(Observation(float(score), turn.answered_at))
                names[key] = name  # the most recent spelling wins
        return [skill_mastery(key, names[key], obs) for key, obs in observations.items()]

    @staticmethod
    def _criterion(turns: list[InterviewTurn], name: str) -> float | None:
        scores = [
            float(t.evaluation["scores"][name])
            for t in turns
            if t.evaluation and name in (t.evaluation.get("scores") or {})
        ]
        return weighted_mastery(scores) if scores else None


def _read(skill: SkillMastery, now: datetime) -> SkillProgress:
    return SkillProgress(
        key=skill.key,
        name=skill.name,
        mastery=skill.mastery,
        level=skill.level,
        answers=skill.answers,
        confident=skill.confident,
        trend=skill.trend,
        history=skill.history,
        last_practiced=skill.last_practiced,
        next_review=skill.next_review,
        due=skill.due(now),
    )


def _questions_for(skill: SkillMastery, bank: list[BankQuestion]) -> list[BankQuestionRead]:
    """Bank questions tagged with the skill (or naming it), at the right difficulty."""
    tagged = [q for q in bank if skill.key in {skill_key(s) for s in q.skills}]
    if not tagged:
        tagged = [q for q in bank if mentions(normalize(q.text), skill.key)]
    target = DIFFICULTIES.index(DIFFICULTY_FOR[skill.level])
    tagged.sort(key=lambda q: (abs(DIFFICULTIES.index(q.difficulty) - target), q.text))
    return [BankQuestionRead.model_validate(q) for q in tagged[:QUESTIONS_PER_SKILL]]
