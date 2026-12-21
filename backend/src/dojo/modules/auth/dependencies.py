"""`CurrentUser`: add it to any endpoint's parameters to require a logged-in user.

@router.get("/something")
def endpoint(user: CurrentUser): ...
"""

from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from dojo.core.config import get_settings
from dojo.core.database import DbSession
from dojo.core.exceptions import UnauthorizedError
from dojo.core.security import decode_token
from dojo.modules.users.models import User
from dojo.modules.users.repository import UserRepository

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{get_settings().api_v1_prefix}/auth/login", auto_error=False
)


def get_current_user(db: DbSession, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    if token is None:
        raise UnauthorizedError("Not authenticated.")
    user_id = decode_token(token, expected_type="access")
    user = UserRepository(db).get(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Invalid token.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
