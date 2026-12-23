"""Voice answers: the transcription endpoint and the Whisper wrapper (no model download)."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from dojo.ai.interview.engine import InterviewEngine, get_interview_engine
from dojo.ai.speech import MAX_AUDIO_BYTES, Transcription, WhisperTranscriber, get_transcriber
from dojo.core.exceptions import InvalidInputError
from tests.conftest import login, register
from tests.fake_agents import FakeInterviewAgents

API = "/api/v1"
AUDIO = b"fake-webm-bytes"


class FakeTranscriber:
    def __init__(self, text: str = "I would add an index and check the plan with EXPLAIN.") -> None:
        self.text = text
        self.calls: list[dict] = []
        self.loaded = False

    def load(self) -> None:
        self.loaded = True

    def transcribe(self, audio: bytes, *, language=None, context=None) -> Transcription:
        self.calls.append({"audio": audio, "language": language, "context": context})
        return Transcription(text=self.text, language=language or "en", duration=7.5)


@pytest.fixture
def transcriber(client: TestClient) -> FakeTranscriber:
    engine = InterviewEngine(FakeInterviewAgents(topics=["SQL queries"]), InMemorySaver())
    client.app.dependency_overrides[get_interview_engine] = lambda: engine
    fake = FakeTranscriber()
    client.app.dependency_overrides[get_transcriber] = lambda: fake
    return fake


def start(client: TestClient, headers: dict, **settings) -> dict:
    body = {"template": "backend-developer", "max_topics": 1} | settings
    response = client.post(f"{API}/interviews", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def upload(client, headers, interview_id, data=AUDIO, content_type="audio/webm"):
    return client.post(
        f"{API}/interviews/{interview_id}/transcribe",
        files={"audio": ("answer.webm", data, content_type)},
        headers=headers,
    )


def test_transcribes_the_answer_without_submitting_it(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber
) -> None:
    interview = start(client, auth_headers, language="fr")

    response = upload(client, auth_headers, interview["id"])

    assert response.status_code == 200, response.text
    assert response.json() == {
        "text": transcriber.text,
        "language": "fr",
        "duration": 7.5,
        "delivery": None,  # the fake gives no word timestamps
    }
    call = transcriber.calls[0]
    assert call["audio"] == AUDIO
    assert call["language"] == "fr"  # the interview's language
    assert call["context"] == interview["current_question"]["question"]  # vocabulary hint

    # Nothing was answered: the candidate reviews the text, then submits it
    after = client.get(f"{API}/interviews/{interview['id']}", headers=auth_headers).json()
    assert after["current_question"]["answer"] is None


def test_the_reviewed_transcript_is_answered_like_typed_text(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber
) -> None:
    interview = start(client, auth_headers)
    text = upload(client, auth_headers, interview["id"]).json()["text"]

    response = client.post(
        f"{API}/interviews/{interview['id']}/answers",
        json={"position": 1, "answer": text},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["turns"][0]["answer"] == text


@pytest.mark.parametrize("content_type", ["audio/webm;codecs=opus", "audio/mp4", "video/webm"])
def test_browser_recording_formats_are_accepted(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber, content_type: str
) -> None:
    interview = start(client, auth_headers)
    assert (
        upload(client, auth_headers, interview["id"], content_type=content_type).status_code == 200
    )


@pytest.mark.parametrize(
    ("data", "content_type", "status", "code"),
    [
        (AUDIO, "application/pdf", 415, "unsupported_media_type"),
        (b"", "audio/webm", 422, "invalid_input"),
        (b"x" * (MAX_AUDIO_BYTES + 1), "audio/webm", 413, "payload_too_large"),
    ],
)
def test_bad_uploads_are_rejected_before_transcription(
    client: TestClient,
    auth_headers: dict,
    transcriber: FakeTranscriber,
    data: bytes,
    content_type: str,
    status: int,
    code: str,
) -> None:
    interview = start(client, auth_headers)
    response = upload(client, auth_headers, interview["id"], data, content_type)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert transcriber.calls == []


def test_silence_is_a_clear_error(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber
) -> None:
    transcriber.text = ""
    interview = start(client, auth_headers)
    response = upload(client, auth_headers, interview["id"])
    assert response.status_code == 422
    assert "No speech" in response.json()["error"]["message"]


def test_only_a_running_interview_of_your_own(
    client: TestClient, auth_headers: dict, transcriber: FakeTranscriber
) -> None:
    interview = start(client, auth_headers)

    register(client, "other@example.com")
    other = {"Authorization": f"Bearer {login(client, 'other@example.com').json()['access_token']}"}
    assert upload(client, other, interview["id"]).status_code == 404

    client.post(f"{API}/interviews/{interview['id']}/cancel", headers=auth_headers)
    assert upload(client, auth_headers, interview["id"]).status_code == 409
    assert upload(client, {}, interview["id"]).status_code == 401
    assert transcriber.calls == []


# --- the Whisper wrapper, with a stub model ---------------------------------


class StubModel:
    def __init__(self, duration: float = 6.0, error: Exception | None = None) -> None:
        self.duration = duration
        self.error = error
        self.kwargs: dict = {}

    def transcribe(self, audio, **kwargs):
        if self.error:
            raise self.error
        self.kwargs = kwargs
        w = SimpleNamespace
        segments = iter(
            [
                w(
                    text=" An index is ",
                    words=[
                        w(word=" An", start=0.0, end=0.3),
                        w(word=" index", start=0.4, end=0.8),
                        w(word=" is", start=0.9, end=1.0),
                    ],
                ),
                w(
                    text="a B-tree. ",
                    words=[
                        w(word=" a", start=3.5, end=3.6),
                        w(word=" B-tree.", start=3.7, end=4.2),
                    ],
                ),
            ]
        )
        return segments, SimpleNamespace(duration=self.duration, language="en")


def whisper_with(model: StubModel) -> WhisperTranscriber:
    transcriber = WhisperTranscriber("small")
    transcriber._model = model  # skip loading the real model
    return transcriber


def test_whisper_joins_segments_and_passes_the_hints() -> None:
    model = StubModel()
    result = whisper_with(model).transcribe(b"audio", language="en", context="What is an index?")

    assert (result.text, result.language, result.duration) == ("An index is a B-tree.", "en", 6.0)
    assert result.delivery.words == 5
    assert result.delivery.long_pauses == 1  # 1.0 s -> 3.5 s
    assert model.kwargs["word_timestamps"] is True
    assert model.kwargs["language"] == "en"
    assert model.kwargs["initial_prompt"] == "What is an index?"
    assert model.kwargs["vad_filter"] is True


def test_whisper_rejects_long_or_unreadable_audio() -> None:
    with pytest.raises(InvalidInputError, match="longer than 5 minutes"):
        whisper_with(StubModel(duration=301)).transcribe(b"audio")
    with pytest.raises(InvalidInputError, match="could not be read"):
        whisper_with(StubModel(error=ValueError("bad data"))).transcribe(b"audio")
