"""The live interview WebSocket, the caption window, and the engine's progress events."""

import io
import wave

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.live import (
    BYTES_PER_SECOND,
    CaptionSegment,
    CaptionStream,
    get_captioner,
)
from dojo.ai.speech import get_transcriber
from dojo.modules.interviews.schemas import InterviewRead
from tests.conftest import login, register
from tests.fake_agents import FakeInterviewAgents
from tests.test_voice import FakeTranscriber, start

API = "/api/v1"
SECOND = b"\x01\x00" * (BYTES_PER_SECOND // 2)


class FakeCaptioner:
    """One segment per 5 seconds of audio: "s5 s10…", numbered from the window's start."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.windows: list[float] = []

    def load(self) -> None:
        if self.fail:
            raise RuntimeError("no model")

    def caption(self, pcm: bytes, *, language: str, context: str) -> list[CaptionSegment]:
        if self.fail:
            raise RuntimeError("no model")
        seconds = len(pcm) / BYTES_PER_SECOND
        self.windows.append(seconds)
        ends = [*range(5, int(seconds), 5), seconds]
        return [CaptionSegment(f"w{len(self.windows)}-{i}", end) for i, end in enumerate(ends)]


@pytest.fixture
def transcriber(client: TestClient) -> FakeTranscriber:
    engine = InterviewEngine(FakeInterviewAgents(topics=["SQL", "APIs"]), InMemorySaver())
    fake = FakeTranscriber()
    captioner = FakeCaptioner()
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    client.app.dependency_overrides[get_transcriber] = lambda: fake
    client.app.dependency_overrides[get_captioner] = lambda: captioner
    return fake


def token(headers: dict) -> str:
    return headers["Authorization"].removeprefix("Bearer ")


def connect(client: TestClient, interview_id: str):
    return client.websocket_connect(f"{API}/interviews/{interview_id}/live")


def authenticate(socket, headers: dict) -> None:
    socket.send_json({"type": "auth", "token": token(headers)})
    assert socket.receive_json() == {"type": "ready"}


def receive_until(socket, kind: str) -> tuple[dict, list[dict]]:
    before = []
    while (message := socket.receive_json())["type"] != kind:
        before.append(message)
    return message, before


# --- the conversation ----------------------------------------------------------


def test_a_spoken_answer_from_captions_to_the_next_question(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber, db: Session
) -> None:
    interview = start(client, auth_headers, max_topics=2)
    with connect(client, interview["id"]) as socket:
        authenticate(socket, auth_headers)

        socket.send_json({"type": "start"})
        socket.send_bytes(SECOND)
        assert socket.receive_json() == {"type": "caption", "text": "w1-0"}

        socket.send_bytes(SECOND)
        socket.send_json({"type": "stop"})
        transcript, _ = receive_until(socket, "transcript")
        assert transcript["text"] == transcriber.text

        assert transcriber.loaded  # while the question was read, not after the answer

        # The accurate model read the whole answer, as a normal audio file.
        call = transcriber.calls[0]
        with wave.open(io.BytesIO(call["audio"])) as wav:
            assert wav.getframerate() == 16_000
            assert wav.getnframes() == 2 * 16_000
        assert call["context"] == interview["current_question"]["question"]

        socket.send_json({"type": "answer", "position": 1, "answer": transcript["text"]})
        reply, progress = receive_until(socket, "interview")
        assert progress == [
            {"type": "progress", "stage": "evaluate"},
            {"type": "progress", "stage": "coach", "feedback": "Good effort."},
        ]
        assert reply["interview"]["current_question"]["position"] == 2

    # Saved like any other answer. Read back from the database, and compared as objects:
    # PostgreSQL may write the same instant in another time zone.
    db.expunge_all()
    saved = client.get(f"{API}/interviews/{interview['id']}", headers=auth_headers).json()
    assert InterviewRead.model_validate(saved) == InterviewRead.model_validate(reply["interview"])


@pytest.mark.parametrize("mode", ["realistic", "timed"])
def test_feedback_does_not_leak_when_the_mode_hides_it(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber, mode: str
) -> None:
    interview = start(client, auth_headers, max_topics=2, mode=mode)
    with connect(client, interview["id"]) as socket:
        authenticate(socket, auth_headers)
        socket.send_json({"type": "answer", "position": 1, "answer": "An index."})
        reply, progress = receive_until(socket, "interview")

    assert progress == [
        {"type": "progress", "stage": "evaluate"},
        {"type": "progress", "stage": "coach"},
    ]
    assert reply["interview"]["turns"][0]["feedback"] is None


def test_an_error_keeps_the_connection_usable(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber
) -> None:
    interview = start(client, auth_headers)
    with connect(client, interview["id"]) as socket:
        authenticate(socket, auth_headers)
        for message, status in [
            ({"type": "stop"}, 409),  # nothing is being recorded
            ({"type": "dance"}, 422),
            ({"type": "answer", "position": 1}, 422),
            ({"type": "answer", "position": 7, "answer": "x"}, 409),
        ]:
            socket.send_json(message)
            error = socket.receive_json()
            assert (error["type"], error["status"]) == ("error", status)
        socket.send_text("not json")
        assert socket.receive_json()["status"] == 422

        socket.send_json({"type": "start"})
        socket.send_json({"type": "stop"})  # no audio at all
        assert socket.receive_json()["message"] == "The recording is empty."

        socket.send_json({"type": "answer", "position": 1, "answer": "An index."})
        reply, _ = receive_until(socket, "interview")
        assert reply["interview"]["status"] == "completed"


def test_an_answer_is_saved_even_if_the_client_leaves(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber
) -> None:
    interview = start(client, auth_headers, max_topics=2)
    with connect(client, interview["id"]) as socket:
        authenticate(socket, auth_headers)
        socket.send_json({"type": "answer", "position": 1, "answer": "An index."})

    saved = client.get(f"{API}/interviews/{interview['id']}", headers=auth_headers).json()
    assert saved["turns"][0]["answer"] == "An index."
    assert saved["current_question"]["position"] == 2


def test_the_answer_goes_on_without_captions(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber
) -> None:
    client.app.dependency_overrides[get_captioner] = lambda: FakeCaptioner(fail=True)
    interview = start(client, auth_headers)
    with connect(client, interview["id"]) as socket:
        authenticate(socket, auth_headers)
        socket.send_json({"type": "start"})
        socket.send_bytes(SECOND * 2)
        socket.send_json({"type": "stop"})
        assert socket.receive_json()["type"] == "transcript"


# --- access --------------------------------------------------------------------


@pytest.mark.parametrize(
    "hello",
    [{"type": "auth", "token": "nope"}, {"type": "auth"}, {"type": "start"}, ["auth"]],
)
def test_a_valid_token_is_required_first(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber, hello
) -> None:
    interview = start(client, auth_headers)
    with connect(client, interview["id"]) as socket:
        socket.send_json(hello)
        assert socket.receive_json()["type"] == "error"
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == 4401


def test_another_users_interview_is_not_found(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber
) -> None:
    interview = start(client, auth_headers)
    register(client, "other@example.com")
    other = login(client, "other@example.com").json()["access_token"]
    with connect(client, interview["id"]) as socket:
        socket.send_json({"type": "auth", "token": other})
        assert socket.receive_json()["status"] == 404
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == 4404


# --- the caption window -----------------------------------------------------------


def test_finished_segments_are_frozen_and_not_read_again() -> None:
    stream = CaptionStream("en", "Question?", max_seconds=300)
    captioner = FakeCaptioner()

    stream.feed(SECOND * 16)  # segments end at 5, 10, 15 and 16 s
    assert stream.update(captioner) == "w1-0 w1-1 w1-2 w1-3"

    stream.feed(SECOND * 2)  # only what follows the 15th second is read
    assert stream.update(captioner) == "w1-0 w1-1 w1-2 w2-0"
    assert captioner.windows == [16, 3]


def test_the_window_never_outgrows_whisper() -> None:
    class OneLongSentence(FakeCaptioner):
        def caption(self, pcm, *, language, context):
            super().caption(pcm, language=language, context=context)
            return [CaptionSegment("and", len(pcm) / BYTES_PER_SECOND)]

    stream = CaptionStream("en", "Question?", max_seconds=300)
    captioner = OneLongSentence()
    for _ in range(60):
        stream.feed(SECOND)
        stream.update(captioner)
    assert max(captioner.windows) == 25


def test_audio_beyond_the_limit_or_cut_in_half_is_ignored() -> None:
    stream = CaptionStream("en", "Question?", max_seconds=2)
    stream.feed(b"\x01\x00\x01")  # an odd byte would shift every later sample
    assert len(stream.audio) == 2
    stream.feed(SECOND * 5)
    assert len(stream.audio) == 2 * BYTES_PER_SECOND
