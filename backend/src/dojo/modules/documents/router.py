import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile, status

from dojo.ai.analysis import DocumentAnalyzer, get_document_analyzer
from dojo.core.database import DbSession
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.documents.schemas import DocumentDetail, DocumentRead
from dojo.modules.documents.service import MAX_UPLOAD_BYTES, DocumentService
from dojo.shared.schemas import Page, Pagination

router = APIRouter(prefix="/documents", tags=["documents"])


def get_document_service(db: DbSession) -> DocumentService:
    return DocumentService(db)


Service = Annotated[DocumentService, Depends(get_document_service)]
Analyzer = Annotated[DocumentAnalyzer, Depends(get_document_analyzer)]


@router.post("", response_model=DocumentDetail, status_code=status.HTTP_201_CREATED)
def upload_document(file: UploadFile, user: CurrentUser, service: Service) -> DocumentDetail:
    """Upload a CV (PDF, DOCX or TXT, max 5 MB). Its text is extracted immediately."""
    # Read one byte past the limit: enough to detect an oversized file
    # without loading a huge upload into memory.
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    document = service.upload(user.id, file.filename or "upload", data)
    return DocumentDetail.model_validate(document)


@router.get("", response_model=Page[DocumentRead])
def list_documents(
    user: CurrentUser, service: Service, page: Annotated[Pagination, Depends()]
) -> Page[DocumentRead]:
    items, total = service.list(user.id, page.offset, page.limit)
    return Page(
        items=[DocumentRead.model_validate(d) for d in items],
        total=total,
        offset=page.offset,
        limit=page.limit,
    )


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: uuid.UUID, user: CurrentUser, service: Service) -> DocumentDetail:
    return DocumentDetail.model_validate(service.get(user.id, document_id))


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: uuid.UUID, user: CurrentUser, service: Service) -> None:
    service.delete(user.id, document_id)


@router.post("/{document_id}/analyze", response_model=DocumentRead)
def analyze_document(
    document_id: uuid.UUID, user: CurrentUser, service: Service, analyzer: Analyzer
) -> DocumentRead:
    """Extract a structured candidate profile from the CV with the LLM."""
    return DocumentRead.model_validate(service.analyze(user.id, document_id, analyzer))
