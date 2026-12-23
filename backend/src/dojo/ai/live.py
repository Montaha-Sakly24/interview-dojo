"""Live captions: what the candidate is saying, while they are still speaking.

Whisper is not a streaming model: it reads a window of audio at once. So captions
re-read the recent audio every second or so, and the text corrects itself as more
context arrives. Two rules keep that cheap and honest:

- a small, fast model ("base") writes the captions; the text that is *evaluated*
  still comes from the accurate one ("small") on the whole answer, at the end;
- once the window is long, its finished segments are frozen and never read again, so
  a pass costs the same after ten seconds or four minutes.

Measured on a laptop CPU: "base" takes about 0.9 s per pass, "small" about 3 s, and
"tiny" is no faster than "base" but makes more mistakes.
"""

import io
import logging
import threading
import wave
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Protocol

from dojo.core.config import get_settings

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16_000  # what Whisper works with
BYTES_PER_SECOND = SAMPLE_RATE * 2  # 16-bit mono PCM

# Freeze the finished segments once the window reaches this length...
SETTLE_AFTER_SECONDS = 15
# ...and everything at this one: Whisper reads at most 30 s at a time.
MAX_WINDOW_SECONDS = 25


def pcm_to_wav(pcm: bytes) -> bytes:
    """Wrap raw 16 kHz mono PCM in a WAV header, so the usual decoder can read it."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    return buffer.getvalue()


@dataclass
class CaptionSegment:
    text: str
    end: float  # seconds from the start of the window


class Captioner(Protocol):
    def load(self) -> None:
        """Load the model ahead of the first caption."""

    def caption(self, pcm: bytes, *, language: str, context: str) -> list[CaptionSegment]: ...


class WhisperCaptioner:
    def __init__(self, model_size: str) -> None:
        self.model_size = model_size
        self._model = None
        self._lock = threading.Lock()

    def load(self) -> None:
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel  # slow import

                self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")

    def caption(self, pcm: bytes, *, language: str, context: str) -> list[CaptionSegment]:
        self.load()
        segments, _ = self._model.transcribe(
            io.BytesIO(pcm_to_wav(pcm)),
            language=language,
            initial_prompt=context,  # the question gives the vocabulary to expect
            vad_filter=True,  # Whisper invents words on silence
            beam_size=1,
            condition_on_previous_text=False,
        )
        return [CaptionSegment(s.text.strip(), s.end) for s in segments if s.text.strip()]


@dataclass
class CaptionStream:
    """One spoken answer: its audio so far, and its caption."""

    language: str
    context: str
    max_seconds: int
    audio: bytearray = field(default_factory=bytearray)
    _settled: list[str] = field(default_factory=list)
    _window_start: int = 0  # bytes; everything before is settled

    def feed(self, pcm: bytes) -> None:
        """Add audio. Beyond the longest answer we accept, it is ignored."""
        room = self.max_seconds * BYTES_PER_SECOND - len(self.audio)
        self.audio += pcm[: min(room, len(pcm) - len(pcm) % 2)]

    def update(self, captioner: Captioner) -> str:
        """Read the window again and return the whole caption."""
        window = bytes(self.audio[self._window_start :])
        seconds = len(window) / BYTES_PER_SECOND
        segments = captioner.caption(window, language=self.language, context=self.context)
        text = " ".join([*self._settled, *(s.text for s in segments)])

        if seconds >= MAX_WINDOW_SECONDS:
            self._settle(segments, seconds)
        elif seconds >= SETTLE_AFTER_SECONDS and len(segments) > 1:
            # The last segment may still be growing: keep it in the window.
            self._settle(segments[:-1], segments[-2].end)
        return text

    def _settle(self, segments: list[CaptionSegment], until: float) -> None:
        self._settled += [s.text for s in segments]
        self._window_start += int(until * SAMPLE_RATE) * 2  # on a whole sample


@lru_cache
def get_captioner() -> Captioner:
    if get_settings().ai_backend == "offline":
        from dojo.ai.offline import OfflineCaptioner

        return OfflineCaptioner()
    return WhisperCaptioner(get_settings().whisper_live_model)
