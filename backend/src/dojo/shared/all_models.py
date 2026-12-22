"""Imports every model so Base.metadata knows all tables.

Alembic and the test setup import this module. Add new modules' models here.
"""

from dojo.modules.documents.models import Document
from dojo.modules.interviews.models import Interview, InterviewTurn
from dojo.modules.job_offers.models import JobOffer
from dojo.modules.matches.models import SkillMatch
from dojo.modules.question_bank.models import BankQuestion
from dojo.modules.reports.models import Report
from dojo.modules.users.models import User
from dojo.shared.models import Base

__all__ = [
    "BankQuestion",
    "Base",
    "Document",
    "Interview",
    "InterviewTurn",
    "JobOffer",
    "Report",
    "SkillMatch",
    "User",
]
