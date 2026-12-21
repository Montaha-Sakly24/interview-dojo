"""Imports every model so Base.metadata knows all tables.

Alembic and the test setup import this module. Add new modules' models here.
"""

from dojo.modules.users.models import User
from dojo.shared.models import Base

__all__ = ["Base", "User"]
