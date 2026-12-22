import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dojo.modules.question_bank.models import BankQuestion


class QuestionBankRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def nearest(
        self,
        vector: list[float],
        *,
        category: str | None = None,
        exclude: list[uuid.UUID] | None = None,
        limit: int = 10,
    ) -> list[tuple[BankQuestion, float]]:
        """Closest questions by cosine distance (0 = same direction, 2 = opposite)."""
        distance = BankQuestion.embedding.cosine_distance(vector)
        query = select(BankQuestion, distance.label("distance")).where(
            BankQuestion.embedding.is_not(None)
        )
        if category:
            query = query.where(BankQuestion.category == category)
        if exclude:
            query = query.where(BankQuestion.id.not_in(exclude))
        rows = self.db.execute(query.order_by(distance).limit(limit)).all()
        return [(row[0], float(row[1])) for row in rows]

    def list(
        self,
        *,
        category: str | None,
        difficulty: str | None,
        role: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[BankQuestion], int]:
        query = select(BankQuestion)
        if category:
            query = query.where(BankQuestion.category == category)
        if difficulty:
            query = query.where(BankQuestion.difficulty == difficulty)
        if role:
            query = query.where(BankQuestion.roles.contains([role]))
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        items = self.db.scalars(
            query.order_by(BankQuestion.category, BankQuestion.text).offset(offset).limit(limit)
        ).all()
        return list(items), total

    def by_text(self) -> dict[str, BankQuestion]:
        return {q.text: q for q in self.db.scalars(select(BankQuestion))}

    def add(self, question: BankQuestion) -> None:
        self.db.add(question)
