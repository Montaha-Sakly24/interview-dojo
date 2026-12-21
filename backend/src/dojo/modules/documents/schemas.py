import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from dojo.ai.schemas import CandidateProfile


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    content_type: str
    profile: CandidateProfile | None
    analyzed_at: datetime | None
    created_at: datetime


class DocumentDetail(DocumentRead):
    text: str
