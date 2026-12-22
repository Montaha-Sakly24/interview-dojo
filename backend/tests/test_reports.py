"""API tests for reports, with fake interview agents and a fake report writer."""

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.reports import CoachReport, get_report_writer
from dojo.core.exceptions import ServiceUnavailableError
from tests.conftest import login, register
from tests.fake_agents import FakeInterviewAgents

API = "/api/v1"


class FakeReportWriter:
    def __init__(self) -> None:
        self.received_scores: dict | None = None
        self.received_job: dict | None = None
        self.received_language: str | None = None

    def write(self, scores, transcript, job, language="en") -> CoachReport:
        self.received_scores = scores
        self.received_job = job
        self.received_language = language
        return CoachReport(
            summary="You did well overall.",
            strengths=["Clear answers"],
            improvements=["Add concrete examples"],
            next_steps=["Prepare two STAR stories"],
        )


@pytest.fixture
def writer(client: TestClient) -> FakeReportWriter:
    engine = InterviewEngine(FakeInterviewAgents(), InMemorySaver())
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    fake = FakeReportWriter()
    client.app.dependency_overrides[get_report_writer] = lambda: fake
    return fake


def run_interview(client: TestClient, headers: dict, answers: list[str], topics: int = 2) -> dict:
    interview = client.post(
        f"{API}/interviews", json={"max_topics": topics}, headers=headers
    ).json()
    for text in answers:
        position = interview["current_question"]["position"]
        interview = client.post(
            f"{API}/interviews/{interview['id']}/answers",
            json={"position": position, "answer": text},
            headers=headers,
        ).json()
    return interview


def report_url(interview: dict) -> str:
    return f"{API}/interviews/{interview['id']}/report"


def test_generate_report_for_completed_interview(
    client: TestClient, auth_headers: dict, writer: FakeReportWriter
) -> None:
    # Topic 1: vague (overall 2.25) then a good follow-up (4.5); topic 2: good (4.5).
    interview = run_interview(client, auth_headers, ["vague", "A solid answer.", "A solid answer."])
    assert interview["status"] == "completed"

    response = client.post(report_url(interview), headers=auth_headers)

    assert response.status_code == 201
    report = response.json()
    assert report["overall_score"] == 3.75  # (2.25 + 4.5 + 4.5) / 3
    assert report["answered"] == 3
    assert report["follow_ups"] == 1
    assert report["topic_scores"] == [
        {"topic": "Python basics", "score": 3.38, "questions": 2},
        {"topic": "API design", "score": 4.5, "questions": 1},
    ]
    assert report["criteria_scores"]["depth"] == 3.0  # (1 + 4 + 4) / 3
    assert report["summary"] == "You did well overall."
    assert report["next_steps"] == ["Prepare two STAR stories"]
    # The Coach receives the numbers computed in code.
    assert writer.received_scores["overall"] == 3.75

    assert client.get(report_url(interview), headers=auth_headers).json() == report


def test_regenerating_replaces_the_report(
    client: TestClient, auth_headers: dict, writer: FakeReportWriter
) -> None:
    interview = run_interview(client, auth_headers, ["A solid answer."], topics=1)

    first = client.post(report_url(interview), headers=auth_headers).json()
    second = client.post(report_url(interview), headers=auth_headers).json()

    assert first["id"] != second["id"]
    assert client.get(report_url(interview), headers=auth_headers).json()["id"] == second["id"]


def test_report_requires_a_completed_interview(
    client: TestClient, auth_headers: dict, writer: FakeReportWriter
) -> None:
    interview = run_interview(client, auth_headers, [])  # still in progress

    response = client.post(report_url(interview), headers=auth_headers)

    assert response.status_code == 409
    assert writer.received_scores is None  # no LLM call wasted


def test_missing_report_returns_404(
    client: TestClient, auth_headers: dict, writer: FakeReportWriter
) -> None:
    interview = run_interview(client, auth_headers, ["A solid answer."], topics=1)

    assert client.get(report_url(interview), headers=auth_headers).status_code == 404


def test_reports_are_private(
    client: TestClient, auth_headers: dict, writer: FakeReportWriter
) -> None:
    interview = run_interview(client, auth_headers, ["A solid answer."], topics=1)
    client.post(report_url(interview), headers=auth_headers)
    register(client, "other@example.com")
    token = login(client, "other@example.com").json()["access_token"]
    intruder = {"Authorization": f"Bearer {token}"}

    assert client.get(report_url(interview), headers=intruder).status_code == 404
    assert client.post(report_url(interview), headers=intruder).status_code == 404
    assert client.get(f"{API}/reports/progress", headers=intruder).json()["points"] == []


def test_delete_report(client: TestClient, auth_headers: dict, writer: FakeReportWriter) -> None:
    interview = run_interview(client, auth_headers, ["A solid answer."], topics=1)
    client.post(report_url(interview), headers=auth_headers)

    assert client.delete(report_url(interview), headers=auth_headers).status_code == 204
    assert client.get(report_url(interview), headers=auth_headers).status_code == 404


def test_progress_over_several_interviews(
    client: TestClient, auth_headers: dict, writer: FakeReportWriter
) -> None:
    weak = run_interview(client, auth_headers, ["vague", "vague"], topics=1)  # 2.25, 2.25
    strong = run_interview(client, auth_headers, ["A solid answer."], topics=1)  # 4.5
    for interview in (weak, strong):
        client.post(report_url(interview), headers=auth_headers)

    progress = client.get(f"{API}/reports/progress", headers=auth_headers).json()

    assert [p["overall_score"] for p in progress["points"]] == [2.25, 4.5]  # oldest first
    assert progress["best"] == 4.5
    assert progress["average"] == 3.38
    assert progress["trend"] == 2.25  # improving


def test_progress_is_empty_without_reports(client: TestClient, auth_headers: dict) -> None:
    progress = client.get(f"{API}/reports/progress", headers=auth_headers).json()

    assert progress == {"points": [], "average": None, "best": None, "trend": None}


def test_llm_down_returns_503_and_keeps_no_report(
    client: TestClient, auth_headers: dict, writer: FakeReportWriter
) -> None:
    interview = run_interview(client, auth_headers, ["A solid answer."], topics=1)

    class DownWriter:
        def write(self, scores, transcript, job, language="en"):
            raise ServiceUnavailableError("The AI model is unavailable. Is Ollama running?")

    client.app.dependency_overrides[get_report_writer] = DownWriter

    assert client.post(report_url(interview), headers=auth_headers).status_code == 503
    assert client.get(report_url(interview), headers=auth_headers).status_code == 404
