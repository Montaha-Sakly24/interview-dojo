"""API tests for /matches, with the fake document analyzer and a fake advisor."""

import pytest
from fastapi.testclient import TestClient

from dojo.ai.matching import MatchAdvice, Recommendation, get_match_advisor
from dojo.core.exceptions import ServiceUnavailableError
from tests.conftest import FakeAnalyzer, login, register
from tests.files import make_pdf

API = "/api/v1"


class FakeAdvisor:
    def __init__(self) -> None:
        self.received: dict | None = None
        self.language: str | None = None

    def advise(self, match, candidate, job, language="en") -> MatchAdvice:
        self.received = match
        self.language = language
        return MatchAdvice(
            summary="You are a good fit, but SQL is missing.",
            recommendations=[Recommendation(skill="SQL", action="Practice joins and indexes.")],
            focus_topics=["SQL joins", "SQL joins", "Database design"],
        )


@pytest.fixture
def advisor(client: TestClient, fake_analyzer: FakeAnalyzer) -> FakeAdvisor:
    fake = FakeAdvisor()
    client.app.dependency_overrides[get_match_advisor] = lambda: fake
    return fake


def analyzed_pair(client: TestClient, headers: dict, analyze: bool = True) -> tuple[str, str]:
    files = {"file": ("cv.pdf", make_pdf("Python developer"), "application/pdf")}
    document = client.post(f"{API}/documents", files=files, headers=headers).json()
    offer = client.post(
        f"{API}/job-offers",
        json={"title": "Backend Dev", "description": "Build REST APIs in Python every day."},
        headers=headers,
    ).json()
    if analyze:
        client.post(f"{API}/documents/{document['id']}/analyze", headers=headers)
        client.post(f"{API}/job-offers/{offer['id']}/analyze", headers=headers)
    return document["id"], offer["id"]


def analyze(client: TestClient, headers: dict, document_id: str, offer_id: str, **extra):
    return client.post(
        f"{API}/matches",
        json={"document_id": document_id, "job_offer_id": offer_id, **extra},
        headers=headers,
    )


def test_analyze_match(client: TestClient, auth_headers: dict, advisor: FakeAdvisor) -> None:
    document_id, offer_id = analyzed_pair(client, auth_headers)

    response = analyze(client, auth_headers, document_id, offer_id)

    assert response.status_code == 201, response.text
    match = response.json()
    # Fake CV: Python, FastAPI (no experiences). Fake offer requires Python and SQL.
    # Python listed only = basic (2 × 0.7), SQL missing (2 × 0) → 1.4 / 4 = 35.
    assert match["score"] == 35
    assert (match["required_covered"], match["required_total"]) == (1, 2)
    assert {s["skill"]: s["level"] for s in match["skills"]} == {
        "Python": "basic",
        "SQL": "missing",
    }
    assert match["summary"] == "You are a good fit, but SQL is missing."
    assert match["recommendations"] == [{"skill": "SQL", "action": "Practice joins and indexes."}]
    assert match["focus_topics"] == ["SQL joins", "Database design"]  # deduplicated
    assert match["document_name"] == "cv.pdf"
    assert match["job_title"] == "Backend Dev"
    assert match["stale"] is False
    # The advisor receives the numbers computed in code.
    assert advisor.received["score"] == 35
    assert advisor.received["gaps"] == ["SQL"]


def test_analyzing_again_replaces_the_match(
    client: TestClient, auth_headers: dict, advisor: FakeAdvisor
) -> None:
    document_id, offer_id = analyzed_pair(client, auth_headers)

    first = analyze(client, auth_headers, document_id, offer_id).json()
    second = analyze(client, auth_headers, document_id, offer_id, language="fr").json()

    assert first["id"] != second["id"]
    assert second["language"] == "fr"
    assert advisor.language == "fr"
    listed = client.get(f"{API}/matches", headers=auth_headers).json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == second["id"]
    assert client.get(f"{API}/matches/{first['id']}", headers=auth_headers).status_code == 404


def test_match_becomes_stale_when_the_cv_is_analyzed_again(
    client: TestClient, auth_headers: dict, advisor: FakeAdvisor
) -> None:
    document_id, offer_id = analyzed_pair(client, auth_headers)
    match = analyze(client, auth_headers, document_id, offer_id).json()

    client.post(f"{API}/documents/{document_id}/analyze", headers=auth_headers)

    assert client.get(f"{API}/matches/{match['id']}", headers=auth_headers).json()["stale"] is True


def test_requires_analyzed_inputs(
    client: TestClient, auth_headers: dict, advisor: FakeAdvisor
) -> None:
    document_id, offer_id = analyzed_pair(client, auth_headers, analyze=False)

    response = analyze(client, auth_headers, document_id, offer_id)

    assert response.status_code == 422
    assert "Analyze the CV first" in response.json()["error"]["message"]
    assert advisor.received is None  # no LLM call wasted


def test_matches_are_private(client: TestClient, auth_headers: dict, advisor: FakeAdvisor) -> None:
    document_id, offer_id = analyzed_pair(client, auth_headers)
    match = analyze(client, auth_headers, document_id, offer_id).json()
    register(client, "other@example.com")
    token = login(client, "other@example.com").json()["access_token"]
    intruder = {"Authorization": f"Bearer {token}"}

    assert client.get(f"{API}/matches/{match['id']}", headers=intruder).status_code == 404
    assert analyze(client, intruder, document_id, offer_id).status_code == 404  # not their CV
    assert client.get(f"{API}/matches", headers=intruder).json()["total"] == 0


def test_deleting_the_offer_deletes_its_matches(
    client: TestClient, auth_headers: dict, advisor: FakeAdvisor
) -> None:
    document_id, offer_id = analyzed_pair(client, auth_headers)
    match = analyze(client, auth_headers, document_id, offer_id).json()

    client.delete(f"{API}/job-offers/{offer_id}", headers=auth_headers)

    assert client.get(f"{API}/matches/{match['id']}", headers=auth_headers).status_code == 404


def test_delete_match(client: TestClient, auth_headers: dict, advisor: FakeAdvisor) -> None:
    document_id, offer_id = analyzed_pair(client, auth_headers)
    match = analyze(client, auth_headers, document_id, offer_id).json()

    assert client.delete(f"{API}/matches/{match['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"{API}/matches/{match['id']}", headers=auth_headers).status_code == 404


def test_llm_down_returns_503_and_saves_nothing(
    client: TestClient, auth_headers: dict, advisor: FakeAdvisor
) -> None:
    document_id, offer_id = analyzed_pair(client, auth_headers)

    class DownAdvisor:
        def advise(self, match, candidate, job, language="en"):
            raise ServiceUnavailableError("The AI model is unavailable. Is Ollama running?")

    client.app.dependency_overrides[get_match_advisor] = DownAdvisor

    assert analyze(client, auth_headers, document_id, offer_id).status_code == 503
    assert client.get(f"{API}/matches", headers=auth_headers).json()["total"] == 0
