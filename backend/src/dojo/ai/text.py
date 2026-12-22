"""Deterministic clean-up of habits small LLMs have in free text."""

import re

# Sentences that announce content which is in another field (tips, lists...).
_ANNOUNCEMENT = re.compile(
    r"^(here(['’]s| is| are)|below|the following|let(['’]s| us) (break|look|dive)|"
    r"voici|ci-dessous|voyons)\b",
    re.I,
)

# Opening pleasantries that carry no information ("Hello!", "Je suis ravi de vous aider").
_PLEASANTRY = re.compile(
    r"^(hello|hi|hey|dear|greetings|bonjour|salut|cher|chère|great|merci|thank|"
    r"(i['’]m|i am|je suis|nous sommes) (happy|glad|delighted|pleased|excited|ravie?s?|"
    r"heureux|heureuse|content))\b",
    re.I,
)


def clean_coach_text(text: str) -> str:
    """Remove "[Name]"-style placeholders and trailing sentences that announce a list."""
    # Placeholders like "[Candidate's Name]", with the space before them.
    text = re.sub(r",?\s*\[[^\]]*\]", "", text)
    # Field names echoed from the prompt: "Here are some tips: `tips`" (seen live, and
    # read aloud in voice interviews). Removing them lets the announcement go too.
    text = re.sub(r"\s*`[a-z_]+`", "", text)
    sentences = re.split(r"(?<=[.!?:])\s+", text.strip())
    while len(sentences) > 1 and (
        sentences[-1].endswith(":") or _ANNOUNCEMENT.match(sentences[-1])
    ):
        sentences.pop()
    return " ".join(sentences)


def drop_pleasantries(text: str) -> str:
    """Remove greetings and "I'm happy to help" openings, then list announcements."""
    sentences = re.split(r"(?<=[.!?:])\s+", clean_coach_text(text))
    while sentences and _PLEASANTRY.match(sentences[0]):
        sentences.pop(0)
    while sentences and (sentences[-1].endswith(":") or _ANNOUNCEMENT.match(sentences[-1])):
        sentences.pop()
    return " ".join(sentences)


def shorten(text: str, max_words: int) -> str:
    """Keep whole sentences up to about max_words (always at least the first one)."""
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
    kept: list[str] = []
    for sentence in sentences:
        if kept and len(" ".join([*kept, sentence]).split()) > max_words:
            break
        kept.append(sentence)
    return " ".join(kept)
