import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from dojo.ai.analysis import DocumentAnalyzer
from dojo.core.exceptions import NotFoundError, PayloadTooLargeError
from dojo.modules.documents.extraction import CONTENT_TYPES, detect_kind, extract_text
from dojo.modules.documents.models import Document
from dojo.modules.documents.repository import DocumentRepository

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


class DocumentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = DocumentRepository(db)

    def upload(self, user_id: uuid.UUID, filename: str, data: bytes) -> Document:
        if len(data) > MAX_UPLOAD_BYTES:
            raise PayloadTooLargeError("The file is larger than 5 MB.")

        kind = detect_kind(filename, data)
        document = Document(
            user_id=user_id,
            filename=filename[:255],
            content_type=CONTENT_TYPES[kind],
            text=extract_text(kind, data),
        )
        self.repo.add(document)
        self.db.commit()
        return document

    def get(self, user_id: uuid.UUID, document_id: uuid.UUID) -> Document:
        document = self.repo.get_for_user(user_id, document_id)
        if document is None:
            # 404, not 403: don't reveal that another user's document exists.
            raise NotFoundError("Document not found.")
        return document

    def list(self, user_id: uuid.UUID, offset: int, limit: int) -> tuple[list[Document], int]:
        return self.repo.list_for_user(user_id, offset, limit)

    def delete(self, user_id: uuid.UUID, document_id: uuid.UUID) -> None:
        self.repo.delete(self.get(user_id, document_id))
        self.db.commit()

    def analyze(
        self, user_id: uuid.UUID, document_id: uuid.UUID, analyzer: DocumentAnalyzer
    ) -> Document:
        document = self.get(user_id, document_id)
        profile = analyzer.analyze_cv(document.text)
        document.profile = profile.model_dump(mode="json")
        document.analyzed_at = datetime.now(UTC)
        self.db.commit()
        return document
