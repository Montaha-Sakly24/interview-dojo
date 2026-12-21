"""Database access for users. Only SQL lives here: no business rules, no HTTP."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dojo.modules.users.models import User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email))

    def list(self, offset: int, limit: int) -> tuple[list[User], int]:
        items = self.db.scalars(
            select(User).order_by(User.created_at).offset(offset).limit(limit)
        ).all()
        total = self.db.scalar(select(func.count()).select_from(User)) or 0
        return list(items), total

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user

    def delete(self, user: User) -> None:
        self.db.delete(user)
