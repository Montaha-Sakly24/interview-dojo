"""Load the curated questions and compute their embeddings.

    uv run python -m dojo.modules.question_bank.seed            # add new, embed missing
    uv run python -m dojo.modules.question_bank.seed --reembed  # after changing the model

Idempotent: questions are matched by text, and a vector is only computed when it
is missing or was made by another model.
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from dojo.ai.embeddings import Embedder
from dojo.modules.question_bank.models import BankQuestion
from dojo.modules.question_bank.repository import QuestionBankRepository

SEED_FILE = Path(__file__).with_name("seed_questions.json")
BATCH = 16


@dataclass
class SeedResult:
    added: int
    updated: int
    embedded: int


def load_seed(path: Path = SEED_FILE) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def seed_questions(
    db: Session, embedder: Embedder, items: list[dict], *, reembed: bool = False
) -> SeedResult:
    repo = QuestionBankRepository(db)
    existing = repo.by_text()
    added = updated = 0
    for item in items:
        fields = {k: item[k] for k in ("category", "difficulty", "skills", "roles", "key_points")}
        question = existing.get(item["text"])
        if question is None:
            question = BankQuestion(text=item["text"], **fields)
            repo.add(question)
            existing[question.text] = question
            added += 1
        elif any(getattr(question, k) != v for k, v in fields.items()):
            for key, value in fields.items():
                setattr(question, key, value)
            question.embedding = None  # the skills are part of the embedded text
            updated += 1

    stale = [
        q
        for q in existing.values()
        if reembed or q.embedding is None or q.embedding_model != embedder.model_name
    ]
    for start in range(0, len(stale), BATCH):
        batch = stale[start : start + BATCH]
        vectors = embedder.embed_documents([q.embedding_text() for q in batch])
        for question, vector in zip(batch, vectors, strict=True):
            question.embedding = vector
            question.embedding_model = embedder.model_name
    db.commit()
    return SeedResult(added=added, updated=updated, embedded=len(stale))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reembed", action="store_true", help="recompute every vector")
    args = parser.parse_args()

    from dojo.ai.embeddings import get_embedder
    from dojo.core.config import get_settings
    from dojo.core.database import SessionLocal

    if get_settings().ai_backend == "offline":
        # Offline vectors would replace the real ones (another model name).
        print("offline AI: the question bank is left unchanged")
        return

    with SessionLocal() as db:
        result = seed_questions(db, get_embedder(), load_seed(), reembed=args.reembed)
    print(f"added {result.added}, updated {result.updated}, embedded {result.embedded}")


if __name__ == "__main__":
    main()
