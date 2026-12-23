"""Offline AI (AI_BACKEND=offline): the stand-ins the end-to-end tests rely on."""

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import ValidationError

from dojo.ai import analysis, matching, reports
from dojo.ai.analysis import get_document_analyzer
from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.matching import get_match_advisor
from dojo.ai.offline import (
    OFFLINE_TRANSCRIPT,
    OfflineAnalyzer,
    OfflineEmbedder,
    OfflineInterviewAgents,
    OfflineMatchAdvisor,
    OfflineReportWriter,
    OfflineTranscriber,
)
from dojo.ai.reports import get_report_writer
from dojo.ai.speech import get_transcriber
from dojo.core.config import Settings

API = "/api/v1"

CV = """Sam Lee
Backend developer
Built FastAPI services on PostgreSQL, deployed with Docker and GitHub Actions."""

OFFER = """Backend Engineer
We need Python, FastAPI, PostgreSQL, Docker and Kubernetes experience."""


@pytest.fixture
def offline(client: TestClient) -> None:
    overrides = client.app.dependency_overrides
    engine = InterviewEngine(OfflineInterviewAgents(), InMemorySaver())  # one: it keeps state
    overrides[get_interview_engine] = lambda: engine
    overrides[get_document_analyzer] = OfflineAnalyzer
    overrides[get_match_advisor] = OfflineMatchAdvisor
    overrides[get_report_writer] = OfflineReportWriter
    overrides[get_transcriber] = OfflineTranscriber


@pytest.mark.usefixtures("offline")
def test_the_whole_journey_works_offline(client: TestClient, auth_headers: dict) -> None:
    files = {"file": ("cv.txt", CV.encode(), "text/plain")}
    cv = client.post(f"{API}/documents", files=files, headers=auth_headers).json()
    profile = client.post(f"{API}/documents/{cv['id']}/analyze", headers=auth_headers).json()
    offer = client.post(
        f"{API}/job-offers",
        json={"title": "Backend Engineer", "description": OFFER},
        headers=auth_headers,
    ).json()
    client.post(f"{API}/job-offers/{offer['id']}/analyze", headers=auth_headers)
    match = client.post(
        f"{API}/matches",
        json={"document_id": cv["id"], "job_offer_id": offer["id"]},
        headers=auth_headers,
    ).json()

    assert profile["profile"]["skills"] == ["FastAPI", "PostgreSQL", "Docker", "GitHub Actions"]
    assert match["required_covered"] == 3  # Python is missing from the CV text, Kubernetes too
    assert match["summary"].startswith(f"Your profile covers {match['score']}%")

    interview = client.post(
        f"{API}/interviews",
        json={"document_id": cv["id"], "job_offer_id": offer["id"], "max_topics": 2},
        headers=auth_headers,
    ).json()
    q = interview["current_question"]
    assert q["question"] == f"How have you used {q['topic']} in a project?"

    # A short answer gets a follow-up; a long one moves on.
    after_short = client.post(
        f"{API}/interviews/{interview['id']}/answers",
        json={"position": 1, "answer": "I used it a bit."},
        headers=auth_headers,
    ).json()
    assert after_short["current_question"]["is_follow_up"] is True

    spoken = client.post(
        f"{API}/interviews/{interview['id']}/transcribe",
        files={"audio": ("a.webm", b"audio", "audio/webm")},
        headers=auth_headers,
    ).json()
    assert spoken["text"] == OFFLINE_TRANSCRIPT

    long_answer = " ".join(["I designed the schema, added indexes and measured the plan."] * 3)
    position = after_short["current_question"]["position"]
    while (current := after_short["current_question"]) is not None:
        after_short = client.post(
            f"{API}/interviews/{interview['id']}/answers",
            json={"position": current["position"], "answer": long_answer},
            headers=auth_headers,
        ).json()
    assert after_short["status"] == "completed" and position == 2

    report = client.post(f"{API}/interviews/{interview['id']}/report", headers=auth_headers).json()
    assert report["summary"].startswith("You answered 3 questions")
    assert report["delivery"]["answers"] == 1  # the follow-up was spoken


def test_the_setting_switches_every_model(monkeypatch: pytest.MonkeyPatch) -> None:
    offline = Settings(ai_backend="offline")
    for module in (analysis, matching, reports):
        monkeypatch.setattr(module, "get_settings", lambda: offline)

    assert isinstance(get_document_analyzer(), OfflineAnalyzer)
    assert isinstance(get_match_advisor(), OfflineMatchAdvisor)
    assert isinstance(get_report_writer(), OfflineReportWriter)


def test_offline_is_refused_in_production() -> None:
    with pytest.raises(ValidationError, match="not production"):
        Settings(environment="production", jwt_secret_key="x" * 40, ai_backend="offline")


def test_offline_embeddings_are_normalized() -> None:
    vector = OfflineEmbedder().embed_query("SQL indexes")
    assert abs(sum(v * v for v in vector) - 1) < 1e-9
