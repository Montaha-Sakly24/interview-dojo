"""Question bank: seed data, pgvector search, retriever and API (fake embedder)."""

import json
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dojo.ai.embeddings import get_embedder
from dojo.ai.interview.settings import Difficulty
from dojo.ai.interview.templates import TEMPLATES
from dojo.modules.question_bank.models import BankQuestion
from dojo.modules.question_bank.retriever import BankRetriever
from dojo.modules.question_bank.search import search_questions
from dojo.modules.question_bank.seed import load_seed, seed_questions
from tests.fake_embedder import FakeEmbedder

API = "/api/v1/question-bank"

QUESTIONS = [
    {
        "text": "Explain how a retrieval augmented generation pipeline works.",
        "category": "technical",
        "difficulty": "intermediate",
        "skills": ["RAG", "Embeddings"],
        "roles": ["ai-engineer"],
        "key_points": ["chunking", "similarity search"],
    },
    {
        "text": "How would you evaluate a retrieval augmented generation system?",
        "category": "technical",
        "difficulty": "advanced",
        "skills": ["RAG", "Evaluation"],
        "roles": ["ai-engineer"],
        "key_points": ["retrieval metrics"],
    },
    {
        "text": "What is an SQL index and when should you add one?",
        "category": "technical",
        "difficulty": "beginner",
        "skills": ["SQL"],
        "roles": ["backend-developer"],
        "key_points": ["faster reads", "slower writes"],
    },
    {
        "text": "Describe a disagreement with a teammate and how you resolved it.",
        "category": "behavioral",
        "difficulty": "intermediate",
        "skills": ["Teamwork"],
        "roles": [],
        "key_points": ["STAR"],
    },
]


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def seeded(db: Session, embedder: FakeEmbedder) -> Session:
    seed_questions(db, embedder, QUESTIONS)
    return db


# --- Seed data ---------------------------------------------------------------


def test_seed_file_is_valid() -> None:
    items = load_seed()

    assert len(items) >= 60
    assert len({i["text"] for i in items}) == len(items)  # no duplicates
    for item in items:
        assert item["category"] in {"technical", "behavioral", "hr", "situational"}
        assert Difficulty(item["difficulty"])
        assert set(item["roles"]) <= set(TEMPLATES), item["text"]
        assert item["key_points"], item["text"]
    # Every role template has questions.
    for role in TEMPLATES:
        assert any(role in i["roles"] for i in items), role


def test_seed_is_idempotent(db: Session, embedder: FakeEmbedder) -> None:
    first = seed_questions(db, embedder, QUESTIONS)
    second = seed_questions(db, embedder, QUESTIONS)

    assert (first.added, first.embedded) == (4, 4)
    assert (second.added, second.updated, second.embedded) == (0, 0, 0)  # no new vectors
    question = db.query(BankQuestion).filter_by(text=QUESTIONS[2]["text"]).one()
    assert len(question.embedding) == 768
    assert question.embedding_model == "fake-embed"
    assert "(skills: SQL)" in embedder.documents[2]  # skills are embedded with the text


def test_changed_question_or_model_is_embedded_again(db: Session, embedder: FakeEmbedder) -> None:
    seed_questions(db, embedder, QUESTIONS)
    changed = [{**QUESTIONS[0], "skills": ["RAG", "LangChain"]}, *QUESTIONS[1:]]

    result = seed_questions(db, embedder, changed)
    assert (result.updated, result.embedded) == (1, 1)

    result = seed_questions(db, FakeEmbedder("other-model"), changed)
    assert result.embedded == 4


# --- Search ------------------------------------------------------------------


def test_search_finds_questions_by_meaning(seeded: Session, embedder: FakeEmbedder) -> None:
    hits = search_questions(seeded, embedder, "retrieval augmented generation pipeline")

    assert hits[0].question.text == QUESTIONS[0]["text"]
    assert hits[0].similarity > hits[-1].similarity
    assert embedder.queries == ["retrieval augmented generation pipeline"]


def test_search_filters_by_category(seeded: Session, embedder: FakeEmbedder) -> None:
    hits = search_questions(seeded, embedder, "teammate disagreement", category="technical")

    assert all(h.question.category == "technical" for h in hits)


def test_difficulty_reranks_close_matches(seeded: Session, embedder: FakeEmbedder) -> None:
    query = "retrieval augmented generation"
    intermediate = search_questions(seeded, embedder, query, difficulty="intermediate", limit=2)
    advanced = search_questions(seeded, embedder, query, difficulty="advanced", limit=2)

    assert intermediate[0].question.difficulty == "intermediate"
    assert advanced[0].question.difficulty == "advanced"


def test_search_excludes_and_applies_threshold(seeded: Session, embedder: FakeEmbedder) -> None:
    first = search_questions(seeded, embedder, "retrieval augmented generation pipeline")[0]

    hits = search_questions(
        seeded, embedder, "retrieval augmented generation pipeline", exclude=[first.question.id]
    )
    assert first.question.id not in {h.question.id for h in hits}
    assert search_questions(seeded, embedder, "kubernetes helm", min_similarity=0.5) == []


def test_retriever_returns_references(seeded: Session, embedder: FakeEmbedder) -> None:
    retriever = BankRetriever(lambda: nullcontext(seeded), embedder)

    refs = retriever.similar(
        "retrieval augmented generation pipeline",
        category="technical",
        difficulty="intermediate",
        language="en",
        exclude=[],
        limit=2,
    )

    assert refs[0].text == QUESTIONS[0]["text"]
    assert refs[0].key_points == ["chunking", "similarity search"]
    assert all(r.similarity >= 0.60 for r in refs)


def test_retriever_translates_non_english_topics(seeded: Session, embedder: FakeEmbedder) -> None:
    translations = {"Pipeline RAG": "retrieval augmented generation pipeline"}
    retriever = BankRetriever(lambda: nullcontext(seeded), embedder, translations.get)

    refs = retriever.similar(
        "Pipeline RAG", category=None, difficulty="intermediate", language="fr", exclude=[], limit=1
    )

    assert embedder.queries == ["retrieval augmented generation pipeline"]
    assert refs[0].text == QUESTIONS[0]["text"]


def test_retriever_falls_back_when_translation_fails(
    seeded: Session, embedder: FakeEmbedder
) -> None:
    def broken(text: str) -> str:
        raise ConnectionError("model down")

    retriever = BankRetriever(lambda: nullcontext(seeded), embedder, broken)
    retriever.similar(
        "SQL index", category=None, difficulty="beginner", language="fr", exclude=[], limit=1
    )

    assert embedder.queries == ["SQL index"]  # searched with the original text


def test_max_gap_keeps_only_results_close_to_the_best(
    seeded: Session, embedder: FakeEmbedder
) -> None:
    query = "SQL index"
    everything = search_questions(seeded, embedder, query)
    close = search_questions(seeded, embedder, query, max_gap=0.05)

    assert len(everything) > len(close) >= 1
    assert close[0].question.text == QUESTIONS[2]["text"]


# --- API ---------------------------------------------------------------------


@pytest.fixture
def api_embedder(client: TestClient, embedder: FakeEmbedder) -> FakeEmbedder:
    client.app.dependency_overrides[get_embedder] = lambda: embedder
    return embedder


def test_list_with_filters(
    client: TestClient, auth_headers: dict, seeded: Session, api_embedder: FakeEmbedder
) -> None:
    everything = client.get(API, headers=auth_headers).json()
    behavioral = client.get(f"{API}?category=behavioral", headers=auth_headers).json()
    ai = client.get(f"{API}?role=ai-engineer&difficulty=advanced", headers=auth_headers).json()

    assert everything["total"] == 4
    assert [q["text"] for q in behavioral["items"]] == [QUESTIONS[3]["text"]]
    assert [q["text"] for q in ai["items"]] == [QUESTIONS[1]["text"]]
    assert "embedding" not in everything["items"][0]  # vectors stay internal


def test_search_endpoint(
    client: TestClient, auth_headers: dict, seeded: Session, api_embedder: FakeEmbedder
) -> None:
    response = client.get(
        f"{API}/search", params={"q": "SQL index", "limit": 2}, headers=auth_headers
    )

    assert response.status_code == 200
    hits = response.json()
    assert len(hits) == 2
    assert hits[0]["question"]["text"] == QUESTIONS[2]["text"]
    assert 0 < hits[0]["similarity"] <= 1


def test_question_bank_requires_auth(client: TestClient) -> None:
    assert client.get(API).status_code == 401
    assert client.get(f"{API}/search?q=sql").status_code == 401


def test_seed_questions_are_json_serializable() -> None:
    assert json.dumps(load_seed())
