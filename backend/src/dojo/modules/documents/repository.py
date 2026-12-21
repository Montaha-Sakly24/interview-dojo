import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dojo.modules.documents.models import Document


class DocumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_for_user(self, user_id: uuid.UUID, document_id: uuid.UUID) -> Document | None:
        """Filter by owner in SQL, so one user can never load another's document."""
        return self.db.scalar(
            select(Document).where(Document.id == document_id, Document.user_id == user_id)
        )

    def list_for_user(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[Document], int]:
        query = select(Document).where(Document.user_id == user_id)
        items = self.db.scalars(
            query.order_by(Document.created_at.desc()).offset(offset).limit(limit)
        ).all()
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        return list(items), total

    def add(self, document: Document) -> Document:
        self.db.add(document)
        self.db.flush()
        return document

    def delete(self, document: Document) -> None:
        self.db.delete(document)
