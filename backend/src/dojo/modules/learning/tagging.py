"""Which skills an interview question exercises. Pure functions, no LLM.

A turn is tagged with the skills, written as the job offer or the question bank
writes them, that appear in its topic or question:
- the job's required and nice-to-have skills (a specific tool counts for its
  category, as in the skill match: "Qdrant" counts for "vector databases"),
- the candidate's CV skills,
- the skills of the closest bank question the Interviewer was shown (RAG).
A follow-up keeps the skills of the question it follows, plus any it names.
"""

import re

from dojo.modules.matches.matching import (
    CATEGORIES,
    FILLER,
    alternatives,
    mentions,
    normalize,
)

MAX_SKILLS_PER_TURN = 5


def skill_name(raw: str) -> str:
    """'experience with LLMs' → 'LLMs': the readable name, filler words removed."""
    text = " ".join(raw.split()).strip(" .")
    stripped = FILLER.sub("", text.lower())
    name = (
        text[len(text) - len(stripped) :] if stripped and text.lower().endswith(stripped) else text
    )
    return name[:1].upper() + name[1:] if name else name


def skill_key(name: str) -> str:
    """Two spellings of one skill ('RAG', 'retrieval-augmented generation') share a key."""
    return normalize(name)


def tag_skills(
    topic: str,
    question: str,
    *,
    job_skills: list[str] = (),
    candidate_skills: list[str] = (),
    reference_skills: list[str] = (),
    previous: list[str] | None = None,
) -> list[str]:
    text = normalize(f"{topic} {question}")
    tags: dict[str, str] = {}  # key → display name

    def add(raw: str) -> None:
        name = skill_name(raw)
        key = skill_key(name)
        if key and key not in tags:
            tags[key] = name

    for skill in previous or []:  # a follow-up digs into the same subject
        add(skill)
    for skill in reference_skills:  # the bank question was chosen for this topic
        add(skill)
    for skill in [*job_skills, *candidate_skills]:
        # "FastAPI or another backend framework": the first alternative found is
        # enough. "LLMs and prompt engineering": each part found counts.
        for alt in alternatives(skill):
            found = [p for p in re.split(r"\s+and\s+|\s*&\s*|\s*,\s*", alt) if _in(text, p)]
            for part in found:
                add(part)
            if found:
                break
    return list(tags.values())[:MAX_SKILLS_PER_TURN]


def _in(text: str, skill: str) -> bool:
    key = normalize(skill)
    return bool(key) and any(mentions(text, a) for a in {key, *CATEGORIES.get(key, set())})
