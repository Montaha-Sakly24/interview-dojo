"""Delivery measures (pace, pauses, fillers): pure functions, then through the API."""

import pytest
from fastapi.testclient import TestClient

from dojo.ai.delivery import (
    DeliveryStats,
    Word,
    count_fillers,
    measure,
    summarize_delivery,
)
from dojo.ai.reports import get_report_writer
from dojo.ai.speech import Transcription, get_transcriber
from tests.test_reports import FakeReportWriter
from tests.test_voice import FakeTranscriber, start, transcriber, upload  # noqa: F401 (fixture)

API = "/api/v1"


def words(text: str, *, step: float = 0.4, pauses: dict[int, float] | None = None) -> list[Word]:
    """One word every `step` seconds; `pauses` adds silence before word i."""
    result, t = [], 0.0
    for i, w in enumerate(text.split()):
        t += (pauses or {}).get(i, 0.0)
        result.append(Word(w, t, t + step * 0.8))
        t += step
    return result


def test_pace_pauses_and_fillers() -> None:
    # 30 words over ~12 s, with one 3 s silence before word 10
    text = " ".join(["word"] * 30)
    stats = measure(words(text, pauses={10: 3.0}), "en")

    assert stats.words == 30
    assert stats.long_pauses == 1
    assert stats.longest_pause == 3.1  # 3 s of silence + the normal gap between words
    assert stats.wpm == round(30 / stats.speaking_seconds * 60)


def test_fillers_single_and_two_word() -> None:
    en = words("Um I mean the index is uh basically a B-tree you know")
    assert count_fillers(en, "en") == {"um": 1, "i mean": 1, "uh": 1, "basically": 1, "you know": 1}

    fr = words("Euh du coup l'index c'est quoi en fait ? Un B-tree, voilà.")
    assert count_fillers(fr, "fr") == {
        "euh": 1,
        "du coup": 1,
        "en fait": 1,
        "voilà": 1,
    }  # not "quoi"


def test_short_answers_have_no_rate() -> None:
    stats = measure(words("Yes indeed"), "en")
    assert stats.wpm is None and stats.fillers_per_minute is None
    assert measure([], "en") is None


def test_recordings_merge() -> None:
    a = DeliveryStats(
        words=10, speaking_seconds=5, long_pauses=1, longest_pause=2.5, fillers={"um": 1}
    )
    b = DeliveryStats(
        words=20, speaking_seconds=10, long_pauses=0, longest_pause=0, fillers={"um": 2, "uh": 1}
    )
    merged = a.merge(b)
    assert (merged.words, merged.speaking_seconds, merged.long_pauses) == (30, 15, 1)
    assert merged.fillers == {"um": 3, "uh": 1}
    assert merged.wpm == 120


def test_summary_observations_are_computed_in_code() -> None:
    fast = DeliveryStats(
        words=100, speaking_seconds=30, fillers={"um": 4, "like": 0}, long_pauses=3
    )
    summary = summarize_delivery([fast])

    assert summary.wpm == 200
    assert summary.fillers_per_minute == 8.0
    notes = " ".join(summary.observations)
    assert "fast (200 words per minute)" in notes
    assert "Filler words came often" in notes
    assert "3 long pauses" in notes

    calm = summarize_delivery([DeliveryStats(words=70, speaking_seconds=30)])
    assert calm.observations == ["Your pace was comfortable to follow (140 words per minute)."]
    assert summarize_delivery([]) is None


# --- through the API ---------------------------------------------------------


def spoken(n_words: int, seconds: float, fillers: dict | None = None) -> Transcription:
    stats = DeliveryStats(words=n_words, speaking_seconds=seconds, fillers=fillers or {})
    return Transcription(
        text="I would add an index.", language="en", duration=seconds, delivery=stats
    )


class ScriptedTranscriber(FakeTranscriber):
    def __init__(self, results: list[Transcription]) -> None:
        super().__init__()
        self.results = results

    def transcribe(self, audio, *, language=None, context=None) -> Transcription:
        super().transcribe(audio, language=language, context=context)
        return self.results.pop(0)


@pytest.mark.usefixtures("transcriber")  # the fake engine and transcriber
def test_recordings_of_one_answer_add_up_unless_replaced(
    client: TestClient, auth_headers: dict
) -> None:
    scripted = ScriptedTranscriber([spoken(20, 10), spoken(40, 20), spoken(30, 12)])
    client.app.dependency_overrides[get_transcriber] = lambda: scripted
    interview = start(client, auth_headers)
    iid = interview["id"]

    assert upload(client, auth_headers, iid).json()["delivery"]["words"] == 20
    second = upload(client, auth_headers, iid).json()["delivery"]  # "Record more"
    assert (second["words"], second["speaking_seconds"], second["wpm"]) == (60, 30, 120)

    replaced = client.post(
        f"{API}/interviews/{iid}/transcribe?replace=true",
        files={"audio": ("a.webm", b"audio", "audio/webm")},
        headers=auth_headers,
    ).json()["delivery"]
    assert replaced["words"] == 30  # earlier recordings discarded

    turn = client.get(f"{API}/interviews/{iid}", headers=auth_headers).json()["turns"][0]
    assert turn["delivery"]["words"] == 30


@pytest.mark.usefixtures("transcriber")
def test_report_has_a_delivery_section_only_for_voice_answers(
    client: TestClient, auth_headers: dict
) -> None:
    writer = FakeReportWriter()
    client.app.dependency_overrides[get_report_writer] = lambda: writer
    good = "I would add an index on the filtered column and check the plan with EXPLAIN."

    # A typed interview: no delivery section
    typed = start(client, auth_headers)
    client.post(
        f"{API}/interviews/{typed['id']}/answers",
        json={"position": 1, "answer": good},
        headers=auth_headers,
    )
    report = client.post(f"{API}/interviews/{typed['id']}/report", headers=auth_headers).json()
    assert report["delivery"] is None

    # A spoken one
    scripted = ScriptedTranscriber([spoken(100, 30, {"um": 5})])
    client.app.dependency_overrides[get_transcriber] = lambda: scripted
    voice = start(client, auth_headers)
    upload(client, auth_headers, voice["id"])
    client.post(
        f"{API}/interviews/{voice['id']}/answers",
        json={"position": 1, "answer": good},
        headers=auth_headers,
    )
    report = client.post(f"{API}/interviews/{voice['id']}/report", headers=auth_headers).json()

    delivery = report["delivery"]
    assert (delivery["answers"], delivery["wpm"], delivery["fillers_per_minute"]) == (1, 200, 10.0)
    assert delivery["top_fillers"] == ["um"]
    assert any("fast" in note for note in delivery["observations"])
    # The content scores don't depend on how it was said
    assert (
        report["overall_score"]
        == client.get(f"{API}/interviews/{typed['id']}/report", headers=auth_headers).json()[
            "overall_score"
        ]
    )
