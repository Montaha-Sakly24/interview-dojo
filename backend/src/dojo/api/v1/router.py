"""Aggregates every v1 endpoint router. New modules register their router here."""

from fastapi import APIRouter

from dojo.api.v1.endpoints import health
from dojo.modules.users.router import router as users_router

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(users_router)
