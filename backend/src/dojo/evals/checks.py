"""Deterministic quality checks on the Coach's feedback (no LLM judge needed)."""

import re

from dojo.ai.interview.schemas import Feedback

FRENCH_WORDS = {
    "le",
    "la",
    "les",
    "des",
    "une",
    "est",
    "vous",
    "votre",
    "pour",
    "et",
    "avec",
    "dans",
    "pas",
}
ENGLISH_WORDS = {
    "the",
    "a",
    "an",
    "is",
    "you",
    "your",
    "for",
    "and",
    "with",
    "in",
    "not",
    "to",
    "of",
}

# Advice that fits every answer, so it helps with none.
GENERIC_ADVICE = re.compile(
    r"online (resources|courses?)|take a course|read (more|articles)|keep practicing|"
    r"ressources en ligne|suivre (un|des) cours|continuez à pratiquer",
    re.I,
)
MAX_TIP_WORDS = 40


def detect_language(text: str) -> str | None:
    words = re.findall(r"[a-zà-ÿ']+", text.lower())
    fr = sum(w in FRENCH_WORDS for w in words)
    en = sum(w in ENGLISH_WORDS for w in words)
    if fr == en:
        return None
    return "fr" if fr > en else "en"


def check_feedback(feedback: Feedback, language: str) -> list[str]:
    """Problems with one piece of feedback; an empty list means it passes."""
    issues = []
    if len(feedback.feedback.split()) < 8:
        issues.append("feedback too short")
    if not 1 <= len(feedback.tips) <= 3:
        issues.append(f"{len(feedback.tips)} tips (expected 1 to 3)")
    text = " ".join([feedback.feedback, *feedback.tips])
    if "[" in text and "]" in text:
        issues.append("placeholder left in the text")
    detected = detect_language(text)
    if detected and detected != language:
        issues.append(f"written in {detected}, expected {language}")
    if GENERIC_ADVICE.search(text):
        issues.append("generic advice")
    if any(len(tip.split()) > MAX_TIP_WORDS for tip in feedback.tips):
        issues.append(f"a tip longer than {MAX_TIP_WORDS} words")
    if language == "fr" and re.search(r"\b(tu|ton|ta|tes)\b", text, re.I):
        issues.append("informal 'tu' in French")
    return issues
