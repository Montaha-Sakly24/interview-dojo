"""Deterministic clean-up of habits small LLMs have in free text."""

import re

# Sentences that announce content which is in another field (tips, lists...).
_ANNOUNCEMENT = re.compile(
    r"^(here(['’]s| is| are)|below|the following|let(['’]s| us) (break|look|dive))\b", re.I
)


def clean_coach_text(text: str) -> str:
    """Remove "[Name]"-style placeholders and trailing sentences that announce a list."""
    # Placeholders like "[Candidate's Name]", with the space before them.
    text = re.sub(r",?\s*\[[^\]]*\]", "", text)
    sentences = re.split(r"(?<=[.!?:])\s+", text.strip())
    while len(sentences) > 1 and (
        sentences[-1].endswith(":") or _ANNOUNCEMENT.match(sentences[-1])
    ):
        sentences.pop()
    return " ".join(sentences)
