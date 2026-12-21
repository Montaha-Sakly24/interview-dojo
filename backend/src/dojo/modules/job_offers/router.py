import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from dojo.ai.analysis import DocumentAnalyzer, get_document_analyzer
from dojo.core.database import DbSession
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.job_offers.schemas import JobOfferCreate, JobOfferRead, JobOfferUpdate
from dojo.modules.job_offers.service import JobOfferService
from dojo.shared.schemas import Page, Pagination

router = APIRouter(prefix="/job-offers", tags=["job offers"])


def get_job_offer_service(db: DbSession) -> JobOfferService:
    return JobOfferService(db)


Service = Annotated[JobOfferService, Depends(get_job_offer_service)]
Analyzer = Annotated[DocumentAnalyzer, Depends(get_document_analyzer)]


@router.post("", response_model=JobOfferRead, status_code=status.HTTP_201_CREATED)
def create_job_offer(data: JobOfferCreate, user: CurrentUser, service: Service) -> JobOfferRead:
    return JobOfferRead.model_validate(service.create(user.id, data))


@router.get("", response_model=Page[JobOfferRead])
def list_job_offers(
    user: CurrentUser, service: Service, page: Annotated[Pagination, Depends()]
) -> Page[JobOfferRead]:
    items, total = service.list(user.id, page.offset, page.limit)
    return Page(
        items=[JobOfferRead.model_validate(o) for o in items],
        total=total,
        offset=page.offset,
        limit=page.limit,
    )


@router.get("/{offer_id}", response_model=JobOfferRead)
def get_job_offer(offer_id: uuid.UUID, user: CurrentUser, service: Service) -> JobOfferRead:
    return JobOfferRead.model_validate(service.get(user.id, offer_id))


@router.patch("/{offer_id}", response_model=JobOfferRead)
def update_job_offer(
    offer_id: uuid.UUID, data: JobOfferUpdate, user: CurrentUser, service: Service
) -> JobOfferRead:
    return JobOfferRead.model_validate(service.update(user.id, offer_id, data))


@router.delete("/{offer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job_offer(offer_id: uuid.UUID, user: CurrentUser, service: Service) -> None:
    service.delete(user.id, offer_id)


@router.post("/{offer_id}/analyze", response_model=JobOfferRead)
def analyze_job_offer(
    offer_id: uuid.UUID, user: CurrentUser, service: Service, analyzer: Analyzer
) -> JobOfferRead:
    """Extract structured requirements and interview focus areas with the LLM."""
    return JobOfferRead.model_validate(service.analyze(user.id, offer_id, analyzer))
