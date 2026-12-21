from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from dojo.core.database import DbSession
from dojo.modules.auth.schemas import RefreshRequest, TokenPair
from dojo.modules.auth.service import AuthService
from dojo.modules.users.schemas import UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


def get_auth_service(db: DbSession) -> AuthService:
    return AuthService(db)


Service = Annotated[AuthService, Depends(get_auth_service)]


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(data: UserCreate, service: Service) -> UserRead:
    return UserRead.model_validate(service.register(data))


@router.post("/login", response_model=TokenPair)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], service: Service) -> TokenPair:
    """OAuth2 password flow: send `username` (your email) and `password` as form data."""
    return service.login(form.username, form.password)


@router.post("/refresh", response_model=TokenPair)
def refresh(data: RefreshRequest, service: Service) -> TokenPair:
    return service.refresh(data.refresh_token)
