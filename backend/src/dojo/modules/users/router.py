"""HTTP endpoints for users. Thin: validate input, call the service, shape output.

These routes are open for now; the authentication phase restricts them to the
logged-in user.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from dojo.core.database import DbSession
from dojo.modules.users.schemas import UserCreate, UserRead, UserUpdate
from dojo.modules.users.service import UserService
from dojo.shared.schemas import Page, Pagination

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(db: DbSession) -> UserService:
    return UserService(db)


Service = Annotated[UserService, Depends(get_user_service)]


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, service: Service) -> UserRead:
    return UserRead.model_validate(service.create(data))


@router.get("", response_model=Page[UserRead])
def list_users(service: Service, page: Annotated[Pagination, Depends()]) -> Page[UserRead]:
    items, total = service.list(page.offset, page.limit)
    return Page(
        items=[UserRead.model_validate(u) for u in items],
        total=total,
        offset=page.offset,
        limit=page.limit,
    )


@router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: uuid.UUID, service: Service) -> UserRead:
    return UserRead.model_validate(service.get(user_id))


@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: uuid.UUID, data: UserUpdate, service: Service) -> UserRead:
    return UserRead.model_validate(service.update(user_id, data))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: uuid.UUID, service: Service) -> None:
    service.delete(user_id)
