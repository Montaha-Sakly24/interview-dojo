"""Test fixtures: a real PostgreSQL test database, reset after every test.

Each test runs inside a transaction that is rolled back at the end, so tests
never see each other's data and the database never needs cleaning by hand.
Services still call commit(): the session turns those into SAVEPOINTs.
"""

import os
from collections.abc import Iterator
from contextlib import nullcontext

# Tests use an in-memory checkpointer: don't touch LangGraph's Postgres tables.
os.environ["SETUP_CHECKPOINTER_ON_STARTUP"] = "false"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from dojo.ai.analysis import get_document_analyzer
from dojo.ai.schemas import CandidateProfile, JobRequirements
from dojo.core.config import get_settings
from dojo.core.database import get_db, get_session_factory
from dojo.main import create_app
from dojo.shared.all_models import Base

# Same server as the app (from .env), but a separate "dojo_test" database.
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL") or (
    make_url(get_settings().database_url).set(database="dojo_test").render_as_string(False)
)


def _ensure_database_exists(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": target.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    _ensure_database_exists(TEST_DATABASE_URL)
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:  # the question bank's vector column needs pgvector
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_session_factory] = lambda: lambda: nullcontext(db)
    with TestClient(app) as test_client:
        yield test_client


PASSWORD = "s3cret-pass"


def register(client: TestClient, email: str = "amira@example.com") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Amira Ben Ali", "password": PASSWORD},
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(client: TestClient, email: str = "amira@example.com", password: str = PASSWORD):
    return client.post("/api/v1/auth/login", data={"username": email, "password": password})


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    """Register a user and return the Authorization header for them."""
    register(client)
    token = login(client).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


class FakeAnalyzer:
    """Stands in for the LLM: deterministic, instant, records what it received."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def analyze_cv(self, text: str) -> CandidateProfile:
        self.calls.append(text)
        return CandidateProfile(
            full_name="Amira Ben Ali",
            headline="Junior Python developer",
            seniority="junior",
            skills=["Python", "FastAPI"],
        )

    def analyze_job_offer(self, text: str) -> JobRequirements:
        self.calls.append(text)
        return JobRequirements(
            role="Backend Developer",
            seniority="junior",
            required_skills=["Python", "SQL"],
            responsibilities=["Build REST APIs"],
            interview_focus=["API design", "Databases"],
        )


@pytest.fixture
def fake_analyzer(client: TestClient) -> FakeAnalyzer:
    analyzer = FakeAnalyzer()
    client.app.dependency_overrides[get_document_analyzer] = lambda: analyzer
    return analyzer
