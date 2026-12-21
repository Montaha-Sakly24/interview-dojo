"""API tests for /interviews, with fake agents and an in-memory checkpointer."""

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from tests.conftest import FakeAnalyzer, login, register
from tests.fake_agents import FakeInterviewAgents
from tests.files import make_pdf

INTERVIEWS = "/api/v1/interviews"


@pytest.fixture
def agents(client: TestClient) -> FakeInterviewAgents:
    agents = FakeInterviewAgents()
    engine = InterviewEngine(agents, InMemorySaver())
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    return agents


def start(client: TestClient, headers: dict[str, str], **body) -> dict:
    response = client.post(INTERVIEWS, json={"max_topics": 2, **body}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def answer(client: TestClient, headers: dict[str, str], interview: dict, text: str):
    position = interview["current_question"]["position"]
    return client.post(
        f"{INTERVIEWS}/{interview['id']}/answers",
        json={"position": position, "answer": text},
        headers=headers,
    )


def test_start_returns_first_question(
    client: TestClient, auth_headers: dict[str, str], agents: FakeInterviewAgents
) -> None:
    interview = start(client, auth_headers)

    assert interview["status"] == "in_progress"
    assert interview["topics"] == ["Python basics", "API design"]
    assert interview["current_question"]["position"] == 1
    assert interview["current_question"]["answer"] is None


def test_full_interview_until_completed(
    client: TestClient, auth_headers: dict[str, str], agents: FakeInterviewAgents
) -> None:
    interview = start(client, auth_headers)

    interview = answer(client, auth_headers, interview, "Something vague.").json()
    assert interview["current_question"]["is_follow_up"] is True
    first = interview["turns"][0]
    assert first["evaluation"]["needs_follow_up"] is True
    assert first["feedback"]["tips"] == ["Give a concrete example."]

    interview = answer(client, auth_headers, interview, "Now a concrete example.").json()
    interview = answer(client, auth_headers, interview, "A solid answer.").json()

    assert interview["status"] == "completed"
    assert interview["completed_at"] is not None
    assert interview["current_question"] is None
    assert [t["position"] for t in interview["turns"]] == [1, 2, 3]
    assert all(t["evaluation"] for t in interview["turns"])

    # The stored interview matches what the answer endpoint returned.
    fetched = client.get(f"{INTERVIEWS}/{interview['id']}", headers=auth_headers).json()
    assert fetched["turns"] == interview["turns"]


def test_answering_a_stale_question_is_rejected(
    client: TestClient, auth_headers: dict[str, str], agents: FakeInterviewAgents
) -> None:
    interview = start(client, auth_headers)
    answer(client, auth_headers, interview, "A solid answer.")

    # Same position again, e.g. a double click in the browser.
    response = answer(client, auth_headers, interview, "A solid answer.")

    assert response.status_code == 409


def test_completed_interview_rejects_answers(
    client: TestClient, auth_headers: dict[str, str], agents: FakeInterviewAgents
) -> None:
    interview = start(client, auth_headers, max_topics=1)
    done = answer(client, auth_headers, interview, "A solid answer.").json()
    assert done["status"] == "completed"

    response = client.post(
        f"{INTERVIEWS}/{done['id']}/answers",
        json={"position": 2, "answer": "More"},
        headers=auth_headers,
    )

    assert response.status_code == 409


def test_cancel_interview(
    client: TestClient, auth_headers: dict[str, str], agents: FakeInterviewAgents
) -> None:
    interview = start(client, auth_headers)

    cancelled = client.post(f"{INTERVIEWS}/{interview['id']}/cancel", headers=auth_headers)

    assert cancelled.json()["status"] == "cancelled"
    assert answer(client, auth_headers, interview, "Too late.").status_code == 409


def test_start_requires_an_analyzed_cv(
    client: TestClient, auth_headers: dict[str, str], agents: FakeInterviewAgents
) -> None:
    files = {"file": ("cv.pdf", make_pdf("Python developer"), "application/pdf")}
    document = client.post("/api/v1/documents", files=files, headers=auth_headers).json()

    response = client.post(INTERVIEWS, json={"document_id": document["id"]}, headers=auth_headers)

    assert response.status_code == 422
    assert "Analyze the CV first" in response.json()["error"]["message"]


def test_agents_receive_the_analyzed_cv_and_job_offer(
    client: TestClient,
    auth_headers: dict[str, str],
    agents: FakeInterviewAgents,
    fake_analyzer: FakeAnalyzer,
) -> None:
    files = {"file": ("cv.pdf", make_pdf("Python developer"), "application/pdf")}
    document = client.post("/api/v1/documents", files=files, headers=auth_headers).json()
    client.post(f"/api/v1/documents/{document['id']}/analyze", headers=auth_headers)
    offer = client.post(
        "/api/v1/job-offers",
        json={"title": "Backend Dev", "description": "Build REST APIs in Python every day."},
        headers=auth_headers,
    ).json()
    client.post(f"/api/v1/job-offers/{offer['id']}/analyze", headers=auth_headers)

    start(client, auth_headers, document_id=document["id"], job_offer_id=offer["id"])

    ctx = agents.contexts[-1]
    assert ctx.candidate["headline"] == "Junior Python developer"
    assert ctx.job["title"] == "Backend Dev"
    assert ctx.job["required_skills"] == ["Python", "SQL"]


def test_interviews_are_private(
    client: TestClient, auth_headers: dict[str, str], agents: FakeInterviewAgents
) -> None:
    interview = start(client, auth_headers)
    register(client, "other@example.com")
    token = login(client, "other@example.com").json()["access_token"]
    intruder = {"Authorization": f"Bearer {token}"}

    assert client.get(f"{INTERVIEWS}/{interview['id']}", headers=intruder).status_code == 404
    assert answer(client, intruder, interview, "Hijack").status_code == 404
    assert client.get(INTERVIEWS, headers=intruder).json()["total"] == 0


def test_list_interviews(
    client: TestClient, auth_headers: dict[str, str], agents: FakeInterviewAgents
) -> None:
    start(client, auth_headers)
    start(client, auth_headers)

    body = client.get(INTERVIEWS, headers=auth_headers).json()

    assert body["total"] == 2
    assert "turns" not in body["items"][0]


def test_llm_down_returns_503_and_saves_nothing(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    engine = InterviewEngine(FakeInterviewAgents(fail=True), InMemorySaver())
    client.app.dependency_overrides[get_interview_engine] = lambda: engine

    response = client.post(INTERVIEWS, json={}, headers=auth_headers)

    assert response.status_code == 503
    assert client.get(INTERVIEWS, headers=auth_headers).json()["total"] == 0
