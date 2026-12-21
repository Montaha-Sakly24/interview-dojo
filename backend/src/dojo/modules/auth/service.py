"""Authentication logic: register, check credentials, issue and refresh tokens."""

from sqlalchemy.orm import Session

from dojo.core.exceptions import UnauthorizedError
from dojo.core.security import burn_password_check, create_token, decode_token, verify_password
from dojo.modules.auth.schemas import TokenPair
from dojo.modules.users.models import User
from dojo.modules.users.repository import UserRepository
from dojo.modules.users.schemas import UserCreate
from dojo.modules.users.service import UserService

# One message for "unknown email" and "wrong password": the API never reveals
# which emails have an account.
INVALID_CREDENTIALS = "Incorrect email or password."


class AuthService:
    def __init__(self, db: Session) -> None:
        self.users = UserService(db)
        self.repo = UserRepository(db)

    def register(self, data: UserCreate) -> User:
        return self.users.create(data)

    def login(self, email: str, password: str) -> TokenPair:
        user = self.repo.get_by_email(email.lower())
        if user is None:
            burn_password_check(password)
            raise UnauthorizedError(INVALID_CREDENTIALS)
        if not verify_password(password, user.hashed_password):
            raise UnauthorizedError(INVALID_CREDENTIALS)
        if not user.is_active:
            raise UnauthorizedError("This account is disabled.")
        return self._issue_tokens(user)

    def refresh(self, refresh_token: str) -> TokenPair:
        user_id = decode_token(refresh_token, expected_type="refresh")
        user = self.repo.get(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Invalid token.")
        return self._issue_tokens(user)

    @staticmethod
    def _issue_tokens(user: User) -> TokenPair:
        return TokenPair(
            access_token=create_token(user.id, "access"),
            refresh_token=create_token(user.id, "refresh"),
        )
