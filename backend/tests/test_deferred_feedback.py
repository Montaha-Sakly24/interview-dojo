"""Modes that hide the feedback: the candidate gets the next question without waiting for it."""

import time

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.live import get_captioner
from dojo.ai.reports import get_report_writer
from dojo.ai.speech import get_transcriber
from dojo.core.exceptions import ServiceUnavailableError
from dojo.modules.interviews import live
from tests.fake_agents import FakeInterviewAgents
from tests.test_live import FakeCaptioner, authenticate, connect, receive_until
from tests.test_reports import FakeReportWriter
from tests.test_voice import FakeTranscriber, start

API = "/api/v1"


class LoggingAgents(FakeInterviewAgents):
    """Records the order of the calls; the Coach can be broken for a while."""

    def __init__(self) -> None:
        super().__init__(topics=["SQL", "APIs"])
        self.calls: list[str] = []
        self.coach_down = False

    def ask(self, *args, **kwargs):
        self.calls.append("ask")
        return super().ask(*args, **kwargs)

    def evaluate(self, *args):
        self.calls.append("evaluate")
        return super().evaluate(*args)

    def coach(self, ctx, question, answer, evaluation):
        self.calls.append("coach")
        if self.coach_down:
            raise ServiceUnavailableError("The AI model is unavailable.")
        self.contexts.append(ctx)
        return super().coach(ctx, question, answer, evaluation)


@pytest.fixture
def agents(client: TestClient) -> LoggingAgents:
    agents = LoggingAgents()
    engine = InterviewEngine(agents, InMemorySaver())
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    client.app.dependency_overrides[get_report_writer] = FakeReportWriter
    client.app.dependency_overrides[get_transcriber] = FakeTranscriber
    client.app.dependency_overrides[get_captioner] = FakeCaptioner
    return agents


def answer(client: TestClient, headers: dict, interview: dict, text: str = "An index.") -> dict:
    response = client.post(
        f"{API}/interviews/{interview['id']}/answers",
        json={"position": interview["current_question"]["position"], "answer": text},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


def feedbacks(client: TestClient, headers: dict, interview: dict) -> list[bool]:
    turns = client.get(f"{API}/interviews/{interview['id']}", headers=headers).json()["turns"]
    return [t["feedback"] is not None for t in turns]


@pytest.mark.parametrize(
    ("mode", "order"),
    [
        ("practice", ["evaluate", "coach", "ask"]),  # the candidate reads the feedback first
        ("realistic", ["evaluate", "ask", "coach"]),
        ("timed", ["evaluate", "ask", "coach"]),
    ],
)
def test_the_next_question_only_waits_for_feedback_that_is_shown(
    client: TestClient, auth_headers: dict, agents: LoggingAgents, mode: str, order: list[str]
) -> None:
    interview = start(client, auth_headers, max_topics=2, mode=mode)
    agents.calls.clear()

    answer(client, auth_headers, interview)

    assert agents.calls == order


def test_the_coach_gets_the_interview_context(
    client: TestClient, auth_headers: dict, agents: LoggingAgents
) -> None:
    interview = start(client, auth_headers, mode="realistic", language="fr")
    answer(client, auth_headers, interview)

    ctx = agents.contexts[-1]
    assert ctx.settings.language == "fr"
    assert ctx.job["title"] == "Backend Developer"


def test_all_the_feedback_is_there_at_the_end(
    client: TestClient, auth_headers: dict, agents: LoggingAgents
) -> None:
    interview = start(client, auth_headers, max_topics=2, mode="realistic")
    interview = answer(client, auth_headers, interview, "vague")  # → a follow-up
    assert interview["current_question"]["is_follow_up"]
    interview = answer(client, auth_headers, interview)
    interview = answer(client, auth_headers, interview)

    assert interview["status"] == "completed"
    assert feedbacks(client, auth_headers, interview) == [True, True, True]
    assert agents.calls.count("coach") == 3  # once each


def test_a_broken_coach_never_blocks_and_the_next_answer_catches_up(
    client: TestClient, auth_headers: dict, agents: LoggingAgents
) -> None:
    interview = start(client, auth_headers, max_topics=2, mode="realistic")
    agents.coach_down = True
    interview = answer(client, auth_headers, interview)
    assert interview["current_question"]["position"] == 2

    agents.coach_down = False
    answer(client, auth_headers, interview)
    assert feedbacks(client, auth_headers, interview) == [True, True]


def test_practice_mode_goes_on_without_a_broken_coach(
    client: TestClient, auth_headers: dict, agents: LoggingAgents
) -> None:
    interview = start(client, auth_headers, max_topics=2)
    agents.coach_down = True
    interview = answer(client, auth_headers, interview)
    assert interview["turns"][0]["evaluation"] is not None
    assert interview["turns"][0]["feedback"] is None
    assert interview["current_question"]["position"] == 2

    agents.coach_down = False
    answer(client, auth_headers, interview)
    assert feedbacks(client, auth_headers, interview) == [True, True]


def test_the_report_catches_up_too(
    client: TestClient, auth_headers: dict, agents: LoggingAgents
) -> None:
    interview = start(client, auth_headers, mode="realistic")
    agents.coach_down = True
    answer(client, auth_headers, interview)
    assert feedbacks(client, auth_headers, interview) == [False]

    agents.coach_down = False
    report = client.post(f"{API}/interviews/{interview['id']}/report", headers=auth_headers)
    assert report.status_code == 201, report.text
    assert feedbacks(client, auth_headers, interview) == [True]


def test_it_works_the_same_over_the_live_connection(
    client: TestClient, auth_headers: dict, agents: LoggingAgents
) -> None:
    interview = start(client, auth_headers, mode="realistic")
    agents.calls.clear()
    with connect(client, interview["id"]) as socket:
        authenticate(socket, auth_headers)
        socket.send_json({"type": "answer", "position": 1, "answer": "An index."})
        reply, _ = receive_until(socket, "interview")
    assert reply["interview"]["status"] == "completed"

    assert feedbacks(client, auth_headers, interview) == [True]


def test_closing_the_connection_waits_for_the_feedback_being_written(
    client: TestClient, auth_headers: dict, agents: LoggingAgents, monkeypatch
) -> None:
    """It used to run on by itself, sharing the database with whatever came next."""
    write, done = live.write_missing_feedback, []

    def slow_write(*args) -> None:
        time.sleep(0.2)
        write(*args)
        done.append(True)

    monkeypatch.setattr(live, "write_missing_feedback", slow_write)
    interview = start(client, auth_headers, mode="realistic")
    with connect(client, interview["id"]) as socket:
        authenticate(socket, auth_headers)
        socket.send_json({"type": "answer", "position": 1, "answer": "An index."})
        receive_until(socket, "interview")

    assert done
    assert feedbacks(client, auth_headers, interview) == [True]


def test_a_broken_coach_over_the_live_connection(
    client: TestClient, auth_headers: dict, agents: LoggingAgents
) -> None:
    interview = start(client, auth_headers, max_topics=2)
    agents.coach_down = True
    with connect(client, interview["id"]) as socket:
        authenticate(socket, auth_headers)
        socket.send_json({"type": "answer", "position": 1, "answer": "An index."})
        reply, progress = receive_until(socket, "interview")
    assert progress == [{"type": "progress", "stage": "evaluate"}]
    assert reply["interview"]["current_question"]["position"] == 2
