import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from dojo.ai.interview.settings import Difficulty

Category = Literal["technical", "behavioral", "hr", "situational"]


class BankQuestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    text: str
    category: Category
    difficulty: Difficulty
    skills: list[str]
    roles: list[str]
    key_points: list[str]


class SearchHitRead(BaseModel):
    question: BankQuestionRead
    similarity: float = Field(description="Cosine similarity to the query, 1 = same meaning")
    score: float = Field(description="Similarity adjusted for difficulty and role")
