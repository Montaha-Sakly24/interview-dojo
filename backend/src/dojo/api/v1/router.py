"""Aggregates every v1 endpoint router. New modules register their router here."""

from fastapi import APIRouter

from dojo.api.v1.endpoints import health
from dojo.modules.auth.router import router as auth_router
from dojo.modules.documents.router import router as documents_router
from dojo.modules.interviews.router import router as interviews_router
from dojo.modules.job_offers.router import router as job_offers_router
from dojo.modules.learning.router import router as learning_router
from dojo.modules.matches.router import router as matches_router
from dojo.modules.question_bank.router import router as question_bank_router
from dojo.modules.reports.router import router as reports_router
from dojo.modules.users.router import router as users_router

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(documents_router)
api_router.include_router(job_offers_router)
api_router.include_router(interviews_router)
api_router.include_router(reports_router)
api_router.include_router(matches_router)
api_router.include_router(question_bank_router)
api_router.include_router(learning_router)
