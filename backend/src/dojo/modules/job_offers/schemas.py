import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from dojo.ai.schemas import JobRequirements


class JobOfferCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    description: str = Field(min_length=20, max_length=20_000)


class JobOfferUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, min_length=20, max_length=20_000)


class JobOfferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    company: str | None
    description: str
    requirements: JobRequirements | None
    analyzed_at: datetime | None
    created_at: datetime
    updated_at: datetime
