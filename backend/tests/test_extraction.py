"""Unit tests for text extraction: no database, no HTTP."""

import pytest

from dojo.core.exceptions import InvalidInputError, UnsupportedMediaTypeError
from dojo.modules.documents.extraction import detect_kind, extract_text, normalize_whitespace
from tests.files import make_docx, make_pdf


def test_extracts_pdf_text() -> None:
    data = make_pdf("Python developer with FastAPI")

    assert detect_kind("cv.PDF", data) == "pdf"
    assert extract_text("pdf", data) == "Python developer with FastAPI"


def test_extracts_docx_paragraphs_and_tables() -> None:
    data = make_docx(["Amira Ben Ali", "Skills"], table=[["Python", "SQL"]])

    text = extract_text(detect_kind("cv.docx", data), data)

    assert text == "Amira Ben Ali\nSkills\nPython | SQL"


def test_extracts_txt_with_utf8_accents() -> None:
    data = "Développeuse Python à Tunis".encode()

    assert extract_text(detect_kind("cv.txt", data), data) == "Développeuse Python à Tunis"


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("cv.pdf", b"this is not a pdf"),  # extension lies about the content
        ("cv.docx", make_pdf("x")),  # a PDF renamed to .docx
        ("cv.exe", b"MZ\x90\x00"),  # unsupported type
        ("cv.txt", b"\x00\x01binary"),  # binary content named .txt
    ],
)
def test_rejects_unsupported_or_disguised_files(filename: str, data: bytes) -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        detect_kind(filename, data)


def test_rejects_corrupted_docx() -> None:
    with pytest.raises(InvalidInputError):
        extract_text("docx", b"PK\x03\x04 truncated zip")


def test_rejects_file_without_text() -> None:
    with pytest.raises(InvalidInputError, match="No text found"):
        extract_text("txt", b"   \n\n  ")


def test_normalize_whitespace() -> None:
    raw = "Name:\t\tAmira  \r\n\r\n\r\n\r\n  Skills:   Python "

    assert normalize_whitespace(raw) == "Name: Amira\n\nSkills: Python"


def test_llm_skill_lists_are_flattened_and_deduplicated() -> None:
    from dojo.ai.schemas import CandidateProfile

    profile = CandidateProfile(
        headline="Student",
        seniority="intern",
        skills=["Backend: Python, FastAPI", "AI & GenAI: LLMs, python", "Docker"],
    )

    assert profile.skills == ["Python", "FastAPI", "LLMs", "Docker"]


def test_skill_flattening_keeps_commas_inside_parentheses() -> None:
    from dojo.ai.schemas import split_skill_list

    skills = split_skill_list(["Docker, open source models (Llama, Mistral); Git"])

    assert skills == ["Docker", "open source models (Llama, Mistral)", "Git"]


def test_a_prefix_that_names_a_skill_is_kept() -> None:
    from dojo.ai.schemas import split_skill_list

    skills = split_skill_list(
        [
            "Strong PostgreSQL skills: schema design, indexing, query optimization",
            "Backend: Python, FastAPI",  # a category: dropped
            "Good programming skills: Go",  # generic: dropped
        ]
    )

    assert skills == [
        "PostgreSQL (schema design, indexing, query optimization)",
        "Python",
        "FastAPI",
        "Go",
    ]
