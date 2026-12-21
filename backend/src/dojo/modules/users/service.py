"""Business logic for users: uniqueness, password hashing, transactions."""

import uuid

from sqlalchemy.orm import Session

from dojo.core.exceptions import ConflictError, NotFoundError
from dojo.core.security import hash_password
from dojo.modules.users.models import User
from dojo.modules.users.repository import UserRepository
from dojo.modules.users.schemas import UserCreate, UserUpdate


class UserService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = UserRepository(db)

    def create(self, data: UserCreate) -> User:
        email = data.email.lower()
        if self.repo.get_by_email(email):
            raise ConflictError("A user with this email already exists.")

        user = User(
            email=email,
            full_name=data.full_name,
            hashed_password=hash_password(data.password),
        )
        self.repo.add(user)
        self.db.commit()
        return user

    def get(self, user_id: uuid.UUID) -> User:
        user = self.repo.get(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        return user

    def list(self, offset: int, limit: int) -> tuple[list[User], int]:
        return self.repo.list(offset, limit)

    def update(self, user_id: uuid.UUID, data: UserUpdate) -> User:
        user = self.get(user_id)
        if data.full_name is not None:
            user.full_name = data.full_name
        if data.password is not None:
            user.hashed_password = hash_password(data.password)
        self.db.commit()
        self.db.refresh(user)
        return user

    def delete(self, user_id: uuid.UUID) -> None:
        user = self.get(user_id)
        self.repo.delete(user)
        self.db.commit()
