import uuid

from fastapi.testclient import TestClient

from tests.conftest import FakeAnalyzer, login, register
from tests.files import make_docx, make_pdf

DOCS = "/api/v1/documents"


def upload(client: TestClient, headers: dict[str, str], name: str, data: bytes, mime: str):
    return client.post(DOCS, files={"file": (name, data, mime)}, headers=headers)


def upload_cv(client: TestClient, headers: dict[str, str]) -> dict:
    response = upload(client, headers, "cv.pdf", make_pdf("Python developer"), "application/pdf")
    assert response.status_code == 201, response.text
    return response.json()


def other_user_headers(client: TestClient) -> dict[str, str]:
    register(client, "other@example.com")
    token = login(client, "other@example.com").json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_upload_pdf_extracts_text(client: TestClient, auth_headers: dict[str, str]) -> None:
    document = upload_cv(client, auth_headers)

    assert document["filename"] == "cv.pdf"
    assert document["content_type"] == "application/pdf"
    assert document["text"] == "Python developer"
    assert document["profile"] is None


def test_upload_docx(client: TestClient, auth_headers: dict[str, str]) -> None:
    data = make_docx(["Amira", "FastAPI and PostgreSQL"])

    response = upload(client, auth_headers, "cv.docx", data, "application/octet-stream")

    assert response.status_code == 201
    assert response.json()["text"] == "Amira\nFastAPI and PostgreSQL"


def test_upload_rejects_disguised_file(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = upload(client, auth_headers, "cv.pdf", b"not really a pdf", "application/pdf")

    assert response.status_code == 415


def test_upload_rejects_file_over_5_mb(client: TestClient, auth_headers: dict[str, str]) -> None:
    big = b"a" * (5 * 1024 * 1024 + 1)

    response = upload(client, auth_headers, "cv.txt", big, "text/plain")

    assert response.status_code == 413


def test_upload_requires_authentication(client: TestClient) -> None:
    response = client.post(DOCS, files={"file": ("cv.txt", b"hello", "text/plain")})

    assert response.status_code == 401


def test_list_and_get_documents(client: TestClient, auth_headers: dict[str, str]) -> None:
    document = upload_cv(client, auth_headers)

    listing = client.get(DOCS, headers=auth_headers).json()
    detail = client.get(f"{DOCS}/{document['id']}", headers=auth_headers).json()

    assert listing["total"] == 1
    assert "text" not in listing["items"][0]  # the list stays light
    assert detail["text"] == "Python developer"


def test_users_cannot_see_each_others_documents(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    document = upload_cv(client, auth_headers)
    intruder = other_user_headers(client)

    assert client.get(f"{DOCS}/{document['id']}", headers=intruder).status_code == 404
    assert client.delete(f"{DOCS}/{document['id']}", headers=intruder).status_code == 404
    assert client.get(DOCS, headers=intruder).json()["total"] == 0


def test_delete_document(client: TestClient, auth_headers: dict[str, str]) -> None:
    document = upload_cv(client, auth_headers)

    assert client.delete(f"{DOCS}/{document['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"{DOCS}/{document['id']}", headers=auth_headers).status_code == 404


def test_analyze_stores_the_profile(
    client: TestClient, auth_headers: dict[str, str], fake_analyzer: FakeAnalyzer
) -> None:
    document = upload_cv(client, auth_headers)

    response = client.post(f"{DOCS}/{document['id']}/analyze", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["profile"]["seniority"] == "junior"
    assert body["profile"]["skills"] == ["Python", "FastAPI"]
    assert body["analyzed_at"] is not None
    assert fake_analyzer.calls == ["Python developer"]
    # The profile is persisted, not only returned.
    stored = client.get(f"{DOCS}/{document['id']}", headers=auth_headers).json()
    assert stored["profile"] == body["profile"]


def test_analyze_unknown_document_returns_404(
    client: TestClient, auth_headers: dict[str, str], fake_analyzer: FakeAnalyzer
) -> None:
    response = client.post(f"{DOCS}/{uuid.uuid4()}/analyze", headers=auth_headers)

    assert response.status_code == 404
    assert fake_analyzer.calls == []


def test_analyze_returns_503_when_llm_is_down(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    from dojo.ai.analysis import get_document_analyzer
    from dojo.core.exceptions import ServiceUnavailableError

    class DownAnalyzer(FakeAnalyzer):
        def analyze_cv(self, text: str):
            raise ServiceUnavailableError("The AI model is unavailable. Is Ollama running?")

    client.app.dependency_overrides[get_document_analyzer] = DownAnalyzer
    document = upload_cv(client, auth_headers)

    response = client.post(f"{DOCS}/{document['id']}/analyze", headers=auth_headers)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
