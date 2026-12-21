"""Endpoints for the logged-in user's own account.

Accounts are created through POST /auth/register. A user can only read,
change or delete their own account, so there is no /users/{id} route.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from dojo.core.database import DbSession
from dojo.modules.auth.dependencies import CurrentUser
from dojo.modules.users.schemas import UserRead, UserUpdate
from dojo.modules.users.service import UserService

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(db: DbSession) -> UserService:
    return UserService(db)


Service = Annotated[UserService, Depends(get_user_service)]


@router.get("/me", response_model=UserRead)
def read_me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.patch("/me", response_model=UserRead)
def update_me(data: UserUpdate, user: CurrentUser, service: Service) -> UserRead:
    return UserRead.model_validate(service.update(user.id, data))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(user: CurrentUser, service: Service) -> None:
    service.delete(user.id)
