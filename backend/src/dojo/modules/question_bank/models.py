from pgvector.sqlalchemy import Vector
from sqlalchemy import Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dojo.ai.embeddings import EMBEDDING_DIMENSIONS
from dojo.shared.models import Base, TimestampMixin, UUIDPrimaryKeyMixin


class BankQuestion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A curated interview question, searchable by meaning (pgvector)."""

    __tablename__ = "bank_questions"
    __table_args__ = (
        # HNSW: approximate nearest-neighbour index, fast even with many rows.
        # vector_cosine_ops because we rank by cosine distance (<=>).
        Index(
            "ix_bank_questions_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    text: Mapped[str] = mapped_column(Text, unique=True)
    category: Mapped[str] = mapped_column(String(20), index=True)  # technical, behavioral...
    difficulty: Mapped[str] = mapped_column(String(20))  # beginner, intermediate, advanced
    skills: Mapped[list[str]] = mapped_column(JSONB)
    roles: Mapped[list[str]] = mapped_column(JSONB)  # role template ids, empty = any role
    # What a good answer covers: helps the Interviewer aim the question.
    key_points: Mapped[list[str]] = mapped_column(JSONB)

    # The text that was embedded, and by which model: changing the model or the
    # question means the vector must be computed again.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    embedding_model: Mapped[str | None] = mapped_column(String(100))

    def embedding_text(self) -> str:
        """What is embedded: the question plus its skills, so 'RAG' finds RAG questions."""
        skills = ", ".join(self.skills)
        return f"{self.text} (skills: {skills})" if skills else self.text
