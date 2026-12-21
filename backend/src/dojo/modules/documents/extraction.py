"""Plain-text extraction from uploaded PDF, DOCX and TXT files.

The file type is checked from the first bytes (the "magic number"), not just
from the extension, so a renamed file can't slip through.
"""

import io
import re
import zipfile
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from dojo.core.exceptions import InvalidInputError, UnsupportedMediaTypeError

PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"  # DOCX files are ZIP archives

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
}


def detect_kind(filename: str, data: bytes) -> str:
    extension = Path(filename).suffix.lower().lstrip(".")
    if extension == "pdf" and data.startswith(PDF_MAGIC):
        return "pdf"
    if extension == "docx" and data.startswith(ZIP_MAGIC):
        return "docx"
    if extension == "txt" and b"\x00" not in data[:1024]:
        return "txt"
    raise UnsupportedMediaTypeError("Only PDF, DOCX and TXT files are supported.")


def extract_text(kind: str, data: bytes) -> str:
    try:
        if kind == "pdf":
            text = _extract_pdf(data)
        elif kind == "docx":
            text = _extract_docx(data)
        else:
            text = _decode_text(data)
    except (PdfReadError, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise InvalidInputError("The file is corrupted or could not be read.") from exc

    text = normalize_whitespace(text)
    if not text:
        raise InvalidInputError(
            "No text found in the file. Scanned PDFs (images) are not supported yet."
        )
    return text


def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_docx(data: bytes) -> str:
    document = DocxDocument(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:  # CVs often put skills or dates in tables
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)


def _decode_text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")
