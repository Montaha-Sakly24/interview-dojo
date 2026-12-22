"""API tests for /learning: real interviews with fake agents, a movable clock."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import update
from sqlalchemy.orm import Session

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.modules.interviews.models import InterviewTurn
from dojo.modules.learning.router import now
from dojo.modules.question_bank.seed import seed_questions
from tests.conftest import login, register
from tests.fake_agents import FakeInterviewAgents
from tests.fake_embedder import FakeEmbedder

API = "/api/v1"
TOPICS = ["SQL queries", "Python code", "Teamwork"]


@pytest.fixture
def agents(client: TestClient) -> FakeInterviewAgents:
    agents = FakeInterviewAgents(topics=TOPICS)
    engine = InterviewEngine(agents, InMemorySaver())
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    return agents


def set_clock(client: TestClient, at: datetime) -> None:
    client.app.dependency_overrides[now] = lambda: at


def run_interview(client: TestClient, headers: dict, answers: list[str]) -> dict:
    """Backend Developer template: SQL and Python are skills of the role."""
    interview = client.post(
        f"{API}/interviews",
        json={"template": "backend-developer", "max_topics": 3},
        headers=headers,
    ).json()
    for text in answers:
        if interview["status"] != "in_progress":
            break
        interview = client.post(
            f"{API}/interviews/{interview['id']}/answers",
            json={"position": interview["current_question"]["position"], "answer": text},
            headers=headers,
        ).json()
    return interview


GOOD = "A solid answer with an example."  # fake Evaluator: overall 4.5
VAGUE = "vague"  # overall 2.25 and a follow-up


def test_turns_are_tagged_with_skills(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    interview = run_interview(client, auth_headers, [VAGUE, GOOD, GOOD, GOOD])

    skills = [(t["topic"], t["skills"]) for t in interview["turns"]]
    progress = client.get(f"{API}/learning/progress", headers=auth_headers).json()

    assert interview["status"] == "completed"
    by_name = {s["name"]: s for s in progress["skills"]}
    # SQL: the vague answer (2.25) then its follow-up (4.5), which inherits the skill.
    assert by_name["SQL"]["history"] == [2.25, 4.5]
    assert by_name["Python"]["history"] == [4.5]
    assert "Teamwork" not in by_name  # no skill named: counted in the criteria only
    assert progress["answered"] == 4
    assert [c["name"] for c in progress["criteria"]] == [
        "relevance",
        "depth",
        "structure",
        "communication",
    ]
    assert skills == [
        ("SQL queries", ["SQL"]),
        ("SQL queries", ["SQL"]),  # the follow-up
        ("Python code", ["Python"]),
        ("Teamwork", []),
    ]


def test_progress_lists_weakest_first_and_schedules_reviews(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    run_interview(client, auth_headers, [VAGUE, VAGUE, GOOD, GOOD])  # SQL stays weak

    start = datetime.now(UTC)
    set_clock(client, start)
    today = client.get(f"{API}/learning/progress", headers=auth_headers).json()
    set_clock(client, start + timedelta(days=2))
    later = client.get(f"{API}/learning/progress", headers=auth_headers).json()

    assert today["skills"][0]["name"] == "SQL"
    assert today["skills"][0]["level"] == "weak"
    assert today["due"] == 0
    assert today["next_review_at"] is not None
    assert later["skills"][0]["due"] is True  # weak skills come back after a day
    assert later["due"] >= 1


def test_review_plan_offers_bank_questions_at_the_right_level(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents, db: Session
) -> None:
    seed_questions(
        db,
        FakeEmbedder(),
        [
            {
                "text": "Write a SQL join between orders and customers.",
                "category": "technical",
                "difficulty": "beginner",
                "skills": ["SQL"],
                "roles": [],
                "key_points": ["join condition"],
            },
            {
                "text": "Tune a slow SQL query with millions of rows.",
                "category": "technical",
                "difficulty": "advanced",
                "skills": ["SQL"],
                "roles": [],
                "key_points": ["EXPLAIN"],
            },
        ],
    )
    run_interview(client, auth_headers, [VAGUE, VAGUE, GOOD, GOOD])
    set_clock(client, datetime.now(UTC) + timedelta(days=2))

    plan = client.get(f"{API}/learning/review", headers=auth_headers).json()

    assert plan["focus_topics"][0] == "SQL"
    assert plan["difficulty"] == "beginner"  # weakest skill: start easy
    first = plan["items"][0]
    assert first["skill"]["name"] == "SQL"
    assert first["questions"][0]["text"] == "Write a SQL join between orders and customers."


def test_nothing_due_means_an_empty_plan(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    run_interview(client, auth_headers, [GOOD, GOOD, GOOD])
    set_clock(client, datetime.now(UTC))

    plan = client.get(f"{API}/learning/review", headers=auth_headers).json()

    assert plan["items"] == []
    assert plan["next_review_at"] is not None


def test_old_turns_are_tagged_when_progress_is_read(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents, db: Session
) -> None:
    run_interview(client, auth_headers, [GOOD, GOOD, GOOD])
    db.execute(update(InterviewTurn).values(skills=None))  # as before Phase 11
    db.flush()

    progress = client.get(f"{API}/learning/progress", headers=auth_headers).json()

    assert {s["name"] for s in progress["skills"]} == {"SQL", "Python"}
    assert all(t.skills is not None for t in db.query(InterviewTurn))  # stored


def test_progress_is_private_and_requires_auth(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    run_interview(client, auth_headers, [GOOD, GOOD, GOOD])
    register(client, "other@example.com")
    token = login(client, "other@example.com").json()["access_token"]

    other = client.get(
        f"{API}/learning/progress", headers={"Authorization": f"Bearer {token}"}
    ).json()

    assert other["answered"] == 0 and other["skills"] == []
    assert client.get(f"{API}/learning/progress").status_code == 401
    assert client.get(f"{API}/learning/review").status_code == 401


def test_only_the_closest_bank_reference_tags_the_question(
    client: TestClient, auth_headers: dict, db: Session
) -> None:
    from dojo.ai.interview.references import ReferenceQuestion
    from dojo.modules.question_bank.models import BankQuestion

    seed_questions(
        db,
        FakeEmbedder(),
        [
            {
                "text": f"Question {name}",
                "category": "technical",
                "difficulty": "intermediate",
                "skills": skills,
                "roles": [],
                "key_points": ["x"],
            }
            for name, skills in [("index", ["Indexing"]), ("orm", ["ORM"])]
        ],
    )
    ids = {q.text: str(q.id) for q in db.query(BankQuestion)}

    class Retriever:
        def similar(self, query, **kwargs):
            return [  # ranked: the closest first
                ReferenceQuestion(ids["Question index"], "Question index", [], 0.7),
                ReferenceQuestion(ids["Question orm"], "Question orm", [], 0.66),
            ]

    engine = InterviewEngine(FakeInterviewAgents(topics=TOPICS), InMemorySaver(), Retriever())
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    interview = client.post(
        f"{API}/interviews",
        json={"template": "backend-developer", "max_topics": 1},
        headers=auth_headers,
    ).json()

    assert interview["turns"][0]["skills"] == ["Indexing", "SQL"]  # not "ORM"
