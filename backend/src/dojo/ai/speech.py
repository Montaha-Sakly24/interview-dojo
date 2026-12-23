"""Speech-to-text for voice interviews: local Whisper (faster-whisper), no cloud API.

The audio is transcribed in memory and never stored. The transcription becomes an
ordinary text answer, so the three agents and the evaluation are unchanged: a voice
answer is judged on its content, exactly like a typed one.
"""

import io
import logging
import threading
from functools import lru_cache
from typing import Protocol

from pydantic import BaseModel

from dojo.ai.delivery import DeliveryStats, Word, measure
from dojo.core.config import get_settings
from dojo.core.exceptions import InvalidInputError, ServiceUnavailableError

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB: minutes of compressed browser audio
MAX_AUDIO_SECONDS = 300  # the longest answer we accept (5 minutes)


class Transcription(BaseModel):
    text: str
    language: str
    duration: float  # seconds of audio
    delivery: DeliveryStats | None = None  # pace, pauses, fillers (None: no words)


class Transcriber(Protocol):
    def load(self) -> None:
        """Load the model ahead of the first answer."""

    def transcribe(
        self, audio: bytes, *, language: str | None = None, context: str | None = None
    ) -> Transcription: ...


class WhisperTranscriber:
    """Whisper on CPU, int8. The model loads on first use (seconds once downloaded).

    Measured on the same 12 s answer: "base" wrote "rights" for "writes", "small"
    made no error and took about 2 s. A wrong word changes what the Evaluator reads,
    so "small" is the default (WHISPER_MODEL to change it).
    """

    def __init__(self, model_size: str) -> None:
        self.model_size = model_size
        self._model = None
        self._lock = threading.Lock()

    def load(self) -> None:
        self._load()

    def _load(self):  # noqa: ANN202 - faster_whisper is imported lazily (slow import)
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                try:
                    self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
                except Exception as exc:
                    logger.exception("Could not load Whisper %s", self.model_size)
                    raise ServiceUnavailableError("Speech recognition is unavailable.") from exc
            return self._model

    def transcribe(
        self, audio: bytes, *, language: str | None = None, context: str | None = None
    ) -> Transcription:
        model = self._load()
        try:
            segments, info = model.transcribe(
                io.BytesIO(audio),
                language=language,
                # The question gives Whisper the vocabulary to expect (B-tree, EXPLAIN…).
                initial_prompt=context,
                # Long silences are kept in the timeline: VAD only skips them for
                # decoding, word timestamps stay in the original audio's time.
                vad_filter=True,
                beam_size=1,
                word_timestamps=True,  # for the delivery measures (pace, pauses)
            )
        except Exception as exc:  # undecodable or corrupt audio
            raise InvalidInputError("The audio could not be read. Please record again.") from exc
        if info.duration > MAX_AUDIO_SECONDS:
            raise InvalidInputError(
                f"The recording is longer than {MAX_AUDIO_SECONDS // 60} minutes."
            )
        segments = list(segments)
        text = " ".join(segment.text.strip() for segment in segments).strip()
        words = [
            Word(w.word, w.start, w.end) for segment in segments for w in (segment.words or [])
        ]
        return Transcription(
            text=text,
            language=info.language,
            duration=round(info.duration, 1),
            delivery=measure(words, info.language),
        )


@lru_cache
def get_transcriber() -> Transcriber:
    if get_settings().ai_backend == "offline":
        from dojo.ai.offline import OfflineTranscriber

        return OfflineTranscriber()
    return WhisperTranscriber(get_settings().whisper_model)
