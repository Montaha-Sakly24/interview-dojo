"""The MCP server, driven by a real MCP client, against the real app.

The server's HTTP calls are routed into the FastAPI test app (real routes, real
auth, test database); only the LLM agents and the embedder are fakes.
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from mcp.client.client import Client
from sqlalchemy.orm import Session

from dojo.ai.embeddings import get_embedder
from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.reports import get_report_writer
from dojo.mcp_server.api import DojoApi
from dojo.mcp_server.server import build_server
from dojo.modules.learning.router import now
from dojo.modules.question_bank.seed import seed_questions
from tests.conftest import PASSWORD, register
from tests.fake_agents import FakeInterviewAgents
from tests.fake_embedder import FakeEmbedder
from tests.test_reports import FakeReportWriter

pytestmark = pytest.mark.anyio

EMAIL = "amira@example.com"
GOOD = "I would add an index on the filtered column and check the plan with EXPLAIN."
VAGUE = "Something vague."


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Recorder:
    """Routes httpx requests into the TestClient, and records them."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.calls: list[tuple[str, str, int]] = []
        self.expire_next = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        headers = dict(request.headers)
        if self.expire_next and "authorization" in headers:  # simulate an expired token
            self.expire_next = False
            headers["authorization"] = "Bearer expired"
        path = request.url.raw_path.decode()
        response = self.client.request(
            request.method, "/api/v1" + path, content=request.content, headers=headers
        )
        self.calls.append((request.method, request.url.path, response.status_code))
        return httpx.Response(
            response.status_code, content=response.content, headers=response.headers
        )


@pytest.fixture
def recorder(client: TestClient) -> Recorder:
    register(client, EMAIL)
    engine = InterviewEngine(
        FakeInterviewAgents(topics=["SQL queries", "Teamwork"]), InMemorySaver()
    )
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    writer = FakeReportWriter()  # no LLM in the tests (CI has no Ollama)
    client.app.dependency_overrides[get_report_writer] = lambda: writer
    return Recorder(client)


def mcp_client(recorder: Recorder, password: str = PASSWORD) -> Client:
    http = httpx.AsyncClient(transport=httpx.MockTransport(recorder), base_url="http://dojo")
    return Client(build_server(DojoApi(http, EMAIL, password)))


async def call(client: Client, tool: str, **arguments) -> dict | list:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    data = result.structured_content
    # A list result is wrapped as {"result": [...]} (structured output must be an object)
    return data["result"] if set(data) == {"result"} else data


async def test_lists_tools_and_the_prompt(recorder: Recorder) -> None:
    async with mcp_client(recorder) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        prompts = [p.name for p in (await client.list_prompts()).prompts]

    assert set(tools) == {
        "list_interview_options",
        "start_interview",
        "answer_question",
        "get_interview",
        "list_interviews",
        "get_report",
        "search_questions",
        "get_progress",
        "get_review_plan",
    }
    assert tools["get_progress"].annotations.read_only_hint is True
    assert tools["answer_question"].annotations.read_only_hint is False
    assert prompts == ["mock_interview"]


async def test_full_mock_interview_through_mcp(recorder: Recorder) -> None:
    async with mcp_client(recorder) as client:
        options = await call(client, "list_interview_options")
        assert "backend-developer" in [t["id"] for t in options["templates"]]

        started = await call(client, "start_interview", template="backend-developer", max_topics=2)
        interview_id = started["interview_id"]
        assert started["next_question"]["topic"] == "SQL queries"

        # A vague answer: evaluated, coached, and followed up
        step = await call(client, "answer_question", interview_id=interview_id, answer=VAGUE)
        assert step["answered"]["evaluation"]["overall"] < 3.5
        assert step["answered"]["feedback"]["tips"]
        assert step["next_question"]["is_follow_up"] is True

        for _ in range(2):
            step = await call(client, "answer_question", interview_id=interview_id, answer=GOOD)
        assert step["status"] == "completed"
        assert step["next_question"] is None
        assert "get_report" in step["hint"]

        report = await call(client, "get_report", interview_id=interview_id)
        assert 1 <= report["overall_score"] <= 5
        assert report["summary"]
        again = await call(
            client, "get_report", interview_id=interview_id
        )  # stored, not regenerated
        assert again == report

        listed = await call(client, "list_interviews")
        assert listed[0]["id"] == interview_id and listed[0]["status"] == "completed"
        transcript = await call(client, "get_interview", interview_id=interview_id)
        assert [t["answer"] for t in transcript["turns"]] == [VAGUE, GOOD, GOOD]

    # One login for the whole session; the report was generated only once
    assert sum(path == "/auth/login" for _, path, _ in recorder.calls) == 1
    assert sum(m == "POST" and p.endswith("/report") for m, p, _ in recorder.calls) == 1


async def test_progress_and_review_plan(recorder: Recorder, client: TestClient) -> None:
    async with mcp_client(recorder) as client_mcp:
        started = await call(
            client_mcp, "start_interview", template="backend-developer", max_topics=1
        )
        await call(
            client_mcp, "answer_question", interview_id=started["interview_id"], answer=VAGUE
        )
        await call(
            client_mcp, "answer_question", interview_id=started["interview_id"], answer=VAGUE
        )

        progress = await call(client_mcp, "get_progress")
        assert progress["answered"] == 2
        sql = progress["skills"][0]
        assert (sql["name"], sql["level"], sql["due_for_review"]) == ("SQL", "weak", False)

        client.app.dependency_overrides[now] = lambda: datetime.now(UTC) + timedelta(days=2)
        plan = await call(client_mcp, "get_review_plan")
        assert plan["focus_topics"] == ["SQL"]
        assert plan["difficulty"] == "beginner"


async def test_search_questions(recorder: Recorder, client: TestClient, db: Session) -> None:
    embedder = FakeEmbedder()
    client.app.dependency_overrides[get_embedder] = lambda: embedder
    seed_questions(
        db,
        embedder,
        [
            {
                "text": "How do you design a database index?",
                "category": "technical",
                "difficulty": "intermediate",
                "skills": ["SQL"],
                "roles": [],
                "key_points": ["B-tree", "selectivity"],
            }
        ],
    )
    async with mcp_client(recorder) as client_mcp:
        hits = await call(client_mcp, "search_questions", query="database index")

    assert hits[0]["question"] == "How do you design a database index?"
    assert hits[0]["key_points"] == ["B-tree", "selectivity"]


async def test_an_expired_token_is_refreshed(recorder: Recorder) -> None:
    async with mcp_client(recorder) as client:
        await call(client, "list_interviews")
        recorder.expire_next = True
        assert await call(client, "list_interviews") == []

    paths = [p for _, p, _ in recorder.calls]
    assert paths.count("/auth/login") == 1
    assert paths.count("/auth/refresh") == 1


async def test_api_errors_become_tool_errors(recorder: Recorder) -> None:
    async with mcp_client(recorder) as client:
        result = await client.call_tool(
            "get_interview", {"interview_id": "00000000-0000-0000-0000-000000000000"}
        )
    assert result.is_error
    assert "not found" in result.content[0].text.lower()


async def test_answering_a_finished_interview_is_a_clear_error(recorder: Recorder) -> None:
    async with mcp_client(recorder) as client:
        started = await call(client, "start_interview", template="backend-developer", max_topics=1)
        for answer in (GOOD,):
            await call(
                client, "answer_question", interview_id=started["interview_id"], answer=answer
            )
        result = await client.call_tool(
            "answer_question", {"interview_id": started["interview_id"], "answer": GOOD}
        )
    assert result.is_error
    assert "completed" in result.content[0].text


async def test_wrong_credentials_say_what_to_fix(recorder: Recorder) -> None:
    async with mcp_client(recorder, password="wrong-password") as client:
        result = await client.call_tool("get_progress", {})
    assert result.is_error
    assert "DOJO_EMAIL" in result.content[0].text
    assert "wrong-password" not in result.content[0].text  # never echo a credential
