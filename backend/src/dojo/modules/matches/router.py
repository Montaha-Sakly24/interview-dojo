import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from dojo.ai.matching import MatchAdvisor, get_match_advisor
from dojo.core.database import DbSession
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.matches.schemas import MatchCreate, MatchRead, MatchSummary
from dojo.modules.matches.service import MatchService, to_read, to_summary
from dojo.shared.schemas import Page, Pagination

router = APIRouter(prefix="/matches", tags=["skill matching"])


def get_match_service(db: DbSession) -> MatchService:
    return MatchService(db)


Service = Annotated[MatchService, Depends(get_match_service)]
Advisor = Annotated[MatchAdvisor, Depends(get_match_advisor)]


@router.post("", response_model=MatchRead, status_code=status.HTTP_201_CREATED)
def analyze_match(
    data: MatchCreate, user: CurrentUser, service: Service, advisor: Advisor
) -> MatchRead:
    """Compare an analyzed CV with an analyzed job offer: score, skill gaps and a plan."""
    return to_read(service.analyze(user.id, data, advisor))


@router.get("", response_model=Page[MatchSummary])
def list_matches(
    user: CurrentUser, service: Service, page: Annotated[Pagination, Depends()]
) -> Page[MatchSummary]:
    items, total = service.list(user.id, page.offset, page.limit)
    return Page(
        items=[to_summary(m) for m in items], total=total, offset=page.offset, limit=page.limit
    )


@router.get("/{match_id}", response_model=MatchRead)
def get_match(match_id: uuid.UUID, user: CurrentUser, service: Service) -> MatchRead:
    return to_read(service.get(user.id, match_id))


@router.delete("/{match_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_match(match_id: uuid.UUID, user: CurrentUser, service: Service) -> None:
    service.delete(user.id, match_id)
