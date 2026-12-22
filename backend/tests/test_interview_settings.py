"""Interview settings: type, difficulty, language, mode, chosen topics and role templates."""

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import ValidationError

from dojo.ai.interview.agents import InterviewContext
from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.interview.settings import InterviewSettings
from dojo.ai.reports import CoachReport, get_report_writer
from tests.fake_agents import FakeInterviewAgents

INTERVIEWS = "/api/v1/interviews"


# --- Settings model ------------------------------------------------------------


def test_defaults() -> None:
    settings = InterviewSettings()

    assert (settings.interview_type, settings.difficulty, settings.language, settings.mode) == (
        "mixed",
        "intermediate",
        "en",
        "practice",
    )
    assert settings.shows_live_feedback


def test_time_limit_only_applies_to_timed_mode() -> None:
    assert InterviewSettings(mode="timed").answer_time_limit == 180  # default
    assert InterviewSettings(mode="timed", answer_time_limit=60).answer_time_limit == 60
    assert InterviewSettings(mode="practice", answer_time_limit=60).answer_time_limit is None
    with pytest.raises(ValidationError):
        InterviewSettings(mode="timed", answer_time_limit=5)


def test_focus_topics_are_trimmed_and_deduplicated() -> None:
    settings = InterviewSettings(focus_topics=["  SQL   joins ", "sql joins", "", "Docker"])

    assert settings.focus_topics == ["SQL joins", "Docker"]


def test_settings_become_prompt_instructions() -> None:
    ctx = InterviewContext(
        job=None,
        candidate=None,
        settings=InterviewSettings(
            interview_type="behavioral", difficulty="advanced", language="fr"
        ),
    )

    style = ctx.style()
    assert "BEHAVIORAL" in style and "STAR" in style
    assert "ADVANCED" in style
    assert "French" in style
    assert "'vous'" in style  # consistent formal address in French
    # The Coach only needs the language.
    assert ctx.style(interview_type=False, difficulty=False).startswith("Write every question")


# --- Graph -------------------------------------------------------------------


def start_engine(agents: FakeInterviewAgents, topics: int, **settings) -> list[str]:
    engine = InterviewEngine(agents, InMemorySaver())
    step = engine.start(
        "t1", job=None, candidate=None, max_topics=topics, settings=InterviewSettings(**settings)
    )
    return step.topics


def test_chosen_topics_come_first_and_the_interviewer_fills_the_rest() -> None:
    agents = FakeInterviewAgents()

    topics = start_engine(agents, 3, focus_topics=["SQL: joins and indexes"])

    assert topics == ["SQL: joins and indexes", "Python basics", "API design"]  # kept as typed
    assert agents.plan_counts == [3]  # the 2 missing topics + 1 spare


def test_no_planning_when_every_topic_is_chosen() -> None:
    agents = FakeInterviewAgents()

    topics = start_engine(agents, 2, focus_topics=["Docker", "Kubernetes"])

    assert topics == ["Docker", "Kubernetes"]
    assert agents.plan_counts == []


def test_planned_topics_never_duplicate_chosen_ones() -> None:
    agents = FakeInterviewAgents(topics=["python basics", "Teamwork", "API design"])

    topics = start_engine(agents, 3, focus_topics=["Python basics"])

    assert topics == ["Python basics", "Teamwork", "API design"]


def test_settings_reach_every_agent() -> None:
    agents = FakeInterviewAgents()

    start_engine(agents, 1, difficulty="beginner", language="fr")

    assert agents.contexts[0].settings.difficulty == "beginner"
    assert agents.contexts[0].settings.language == "fr"


def test_french_fallback_topics() -> None:
    agents = FakeInterviewAgents(topics=["only one"])

    topics = start_engine(agents, 2, language="fr")

    assert topics[1] == "Présentation et expérience la plus pertinente"


def test_old_checkpoints_without_settings_use_defaults() -> None:
    engine = InterviewEngine(FakeInterviewAgents(), InMemorySaver())

    step = engine.start("t1", job=None, candidate=None, max_topics=1)  # no settings argument

    assert step.next_question is not None


# --- API -----------------------------------------------------------------------


@pytest.fixture
def agents(client: TestClient) -> FakeInterviewAgents:
    agents = FakeInterviewAgents()
    engine = InterviewEngine(agents, InMemorySaver())
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    return agents


def start(client: TestClient, headers: dict, **body):
    return client.post(INTERVIEWS, json={"max_topics": 1, **body}, headers=headers)


def answer(client: TestClient, headers: dict, interview: dict, text: str) -> dict:
    response = client.post(
        f"{INTERVIEWS}/{interview['id']}/answers",
        json={"position": interview["current_question"]["position"], "answer": text},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_settings_are_saved_and_returned(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    response = start(
        client,
        auth_headers,
        max_topics=2,
        interview_type="technical",
        difficulty="advanced",
        language="fr",
        mode="timed",
        focus_topics=["RAG evaluation"],
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["interview_type"] == "technical"
    assert body["difficulty"] == "advanced"
    assert body["language"] == "fr"
    assert body["mode"] == "timed"
    assert body["answer_time_limit"] == 180
    assert body["topics"][0] == "RAG evaluation"
    # Also in the list endpoint, for filtering the history later.
    listed = client.get(INTERVIEWS, headers=auth_headers).json()["items"][0]
    assert listed["difficulty"] == "advanced"


def test_realistic_mode_hides_feedback_until_the_end(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    interview = start(client, auth_headers, max_topics=2, mode="realistic").json()

    interview = answer(client, auth_headers, interview, "A solid answer.")
    assert interview["status"] == "in_progress"
    assert interview["turns"][0]["answer"] == "A solid answer."
    assert interview["turns"][0]["evaluation"] is None
    assert interview["turns"][0]["feedback"] is None

    interview = answer(client, auth_headers, interview, "Another solid answer.")
    assert interview["status"] == "completed"
    assert interview["turns"][0]["evaluation"]["overall"] == 4.5  # revealed at the end
    assert interview["turns"][0]["feedback"] is not None


def test_practice_mode_shows_feedback_immediately(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    interview = start(client, auth_headers, max_topics=2).json()

    interview = answer(client, auth_headers, interview, "A solid answer.")

    assert interview["turns"][0]["evaluation"] is not None


def test_role_template_plays_the_job_offer(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    response = start(client, auth_headers, template="backend-developer")

    assert response.status_code == 201, response.text
    assert response.json()["template"] == "backend-developer"
    job = agents.contexts[0].job
    assert job["title"] == "Backend Developer"
    assert "SQL" in job["required_skills"]


def test_invalid_combinations_are_rejected(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    some_id = "00000000-0000-0000-0000-000000000000"

    assert start(client, auth_headers, template="astronaut").status_code == 422
    assert (
        start(client, auth_headers, template="ai-engineer", job_offer_id=some_id).status_code == 422
    )
    assert start(client, auth_headers, focus_topics=["A", "B"]).status_code == 422  # > max_topics
    assert start(client, auth_headers, difficulty="impossible").status_code == 422


def test_list_templates(client: TestClient, auth_headers: dict) -> None:
    response = client.get(f"{INTERVIEWS}/templates", headers=auth_headers)

    assert response.status_code == 200
    ids = [t["id"] for t in response.json()]
    assert "ai-engineer" in ids and "backend-developer" in ids
    assert client.get(f"{INTERVIEWS}/templates").status_code == 401


def test_report_uses_the_interview_language_and_template(
    client: TestClient, auth_headers: dict, agents: FakeInterviewAgents
) -> None:
    received: dict = {}

    class Writer:
        def write(self, scores, transcript, job, language="en"):
            received.update(job=job, language=language)
            return CoachReport(
                summary="Bon travail.", strengths=["a"], improvements=["b"], next_steps=["c"]
            )

    client.app.dependency_overrides[get_report_writer] = Writer
    interview = start(client, auth_headers, language="fr", template="ai-engineer").json()
    interview = answer(client, auth_headers, interview, "A solid answer.")

    response = client.post(f"{INTERVIEWS}/{interview['id']}/report", headers=auth_headers)

    assert response.status_code == 201, response.text
    assert received["language"] == "fr"
    assert received["job"]["title"] == "AI Engineer"
