"""How an answer was said, measured in code from Whisper's word timestamps.

Kept apart from the content evaluation on purpose: a candidate who speaks fast but
says the right things is not scored down, and these numbers never reach the
Evaluator. Only objective, explainable measures: pace, long pauses, filler words.
Nothing is inferred from the face or the voice tone (no emotion or stress
detection: unreliable, and not allowed for recruitment by the EU AI Act).

Known limit: Whisper tends to clean up disfluencies, so the filler count is a
lower bound.
"""

import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

LONG_PAUSE_SECONDS = 2.0
# Typical guidance for spoken explanations; applied to both languages.
SLOW_WPM, FAST_WPM = 110, 170
FILLERS = {
    "en": {"um", "uh", "erm", "er", "hmm", "you know", "i mean", "kind of", "sort of", "basically"},
    # Not "quoi" or "genre": too often real words ("c'est quoi un index ?").
    "fr": {"euh", "heu", "bah", "ben", "du coup", "en fait", "voilà"},
}


@dataclass
class Word:
    text: str
    start: float
    end: float


class DeliveryStats(BaseModel):
    """Additive raw counts, so several recordings of one answer can be merged."""

    words: int = 0
    speaking_seconds: float = 0.0  # from the first word to the last
    long_pauses: int = 0
    longest_pause: float = 0.0
    fillers: dict[str, int] = Field(default_factory=dict)

    @property
    def wpm(self) -> float | None:
        if self.speaking_seconds < 3:  # too short to mean anything
            return None
        return round(self.words / self.speaking_seconds * 60)

    @property
    def filler_count(self) -> int:
        return sum(self.fillers.values())

    @property
    def fillers_per_minute(self) -> float | None:
        if self.speaking_seconds < 3:
            return None
        return round(self.filler_count / self.speaking_seconds * 60, 1)

    def merge(self, other: "DeliveryStats") -> "DeliveryStats":
        fillers = dict(self.fillers)
        for word, n in other.fillers.items():
            fillers[word] = fillers.get(word, 0) + n
        return DeliveryStats(
            words=self.words + other.words,
            speaking_seconds=round(self.speaking_seconds + other.speaking_seconds, 2),
            long_pauses=self.long_pauses + other.long_pauses,
            longest_pause=max(self.longest_pause, other.longest_pause),
            fillers=fillers,
        )


def _tokens(words: list[Word]) -> list[str]:
    return [re.sub(r"[^\w'’-]", "", w.text.lower()) for w in words]


def count_fillers(words: list[Word], language: str) -> dict[str, int]:
    """Single-word and two-word fillers ("du coup", "you know")."""
    lexicon = FILLERS.get(language, FILLERS["en"])
    tokens = [t for t in _tokens(words) if t]
    counts: dict[str, int] = {}
    i = 0
    while i < len(tokens):
        pair = " ".join(tokens[i : i + 2])
        if i + 1 < len(tokens) and pair in lexicon:
            counts[pair] = counts.get(pair, 0) + 1
            i += 2
            continue
        if tokens[i] in lexicon:
            counts[tokens[i]] = counts.get(tokens[i], 0) + 1
        i += 1
    return counts


def measure(words: list[Word], language: str) -> DeliveryStats | None:
    if not words:
        return None
    gaps = [b.start - a.end for a, b in zip(words, words[1:], strict=False)]
    long = [g for g in gaps if g >= LONG_PAUSE_SECONDS]
    return DeliveryStats(
        words=len(words),
        speaking_seconds=round(max(words[-1].end - words[0].start, 0.0), 2),
        long_pauses=len(long),
        longest_pause=round(max(long, default=0.0), 1),
        fillers=count_fillers(words, language),
    )


@dataclass
class DeliverySummary:
    """The report's "How you spoke" section: numbers and observations, all from code."""

    answers: int
    wpm: float | None
    fillers_per_minute: float | None
    top_fillers: list[str]
    long_pauses: int
    longest_pause: float
    observations: list[str] = field(default_factory=list)


def summarize_delivery(stats: list[DeliveryStats]) -> DeliverySummary | None:
    """Merge the spoken answers of an interview; None if nothing was spoken."""
    if not stats:
        return None
    total = DeliveryStats()
    for s in stats:
        total = total.merge(s)
    top = sorted(total.fillers, key=lambda w: -total.fillers[w])[:3]
    return DeliverySummary(
        answers=len(stats),
        wpm=total.wpm,
        fillers_per_minute=total.fillers_per_minute,
        top_fillers=top,
        long_pauses=total.long_pauses,
        longest_pause=total.longest_pause,
        observations=observations(total),
    )


def observations(total: DeliveryStats) -> list[str]:
    notes = []
    wpm = total.wpm
    if wpm is not None:
        if wpm < SLOW_WPM:
            notes.append(
                f"Your pace was slow ({wpm} words per minute). Prepare the outline of your "
                "answer so you don't search for words while speaking."
            )
        elif wpm > FAST_WPM:
            notes.append(
                f"You spoke fast ({wpm} words per minute). Slow down on the key points: "
                "the interviewer needs time to take them in."
            )
        else:
            notes.append(f"Your pace was comfortable to follow ({wpm} words per minute).")
    per_minute = total.fillers_per_minute
    if per_minute is not None and per_minute > 4:
        words = ", ".join(
            f'"{w}"' for w in sorted(total.fillers, key=lambda w: -total.fillers[w])[:3]
        )
        notes.append(
            f"Filler words came often ({per_minute} per minute: {words}). A short silence "
            "sounds more confident than a filler."
        )
    if total.long_pauses >= 3:
        notes.append(
            f"There were {total.long_pauses} long pauses (2 s or more). Pausing to think is "
            'fine; announcing it ("let me think about that") keeps the conversation going.'
        )
    return notes
