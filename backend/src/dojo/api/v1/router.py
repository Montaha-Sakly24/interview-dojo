"""Aggregates every v1 endpoint router. New modules register their router here."""

from fastapi import APIRouter

from dojo.api.v1.endpoints import health

api_router = APIRouter()
api_router.include_router(health.router)
