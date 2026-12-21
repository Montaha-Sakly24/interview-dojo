"""Reusable Pydantic schemas."""

from pydantic import BaseModel, Field


class Pagination(BaseModel):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class Page[T](BaseModel):
    items: list[T]
    total: int
    offset: int
    limit: int
