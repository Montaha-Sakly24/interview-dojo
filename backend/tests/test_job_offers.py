from fastapi.testclient import TestClient

from tests.conftest import FakeAnalyzer, login, register

OFFERS = "/api/v1/job-offers"
OFFER = {
    "title": "Junior Backend Developer",
    "company": "Acme",
    "description": "We are looking for a junior developer to build REST APIs in Python.",
}


def create_offer(client: TestClient, headers: dict[str, str]) -> dict:
    response = client.post(OFFERS, json=OFFER, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_create_and_get_offer(client: TestClient, auth_headers: dict[str, str]) -> None:
    offer = create_offer(client, auth_headers)

    fetched = client.get(f"{OFFERS}/{offer['id']}", headers=auth_headers).json()

    assert fetched["title"] == OFFER["title"]
    assert fetched["requirements"] is None


def test_create_validates_input(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(OFFERS, json={"title": "", "description": "short"}, headers=auth_headers)

    assert response.status_code == 422


def test_list_offers_is_paginated(client: TestClient, auth_headers: dict[str, str]) -> None:
    for _ in range(3):
        create_offer(client, auth_headers)

    body = client.get(OFFERS, params={"limit": 2}, headers=auth_headers).json()

    assert body["total"] == 3
    assert len(body["items"]) == 2


def test_offers_are_private(client: TestClient, auth_headers: dict[str, str]) -> None:
    offer = create_offer(client, auth_headers)
    register(client, "other@example.com")
    token = login(client, "other@example.com").json()["access_token"]
    intruder = {"Authorization": f"Bearer {token}"}

    assert client.get(f"{OFFERS}/{offer['id']}", headers=intruder).status_code == 404
    patch = client.patch(f"{OFFERS}/{offer['id']}", json={"title": "Hacked"}, headers=intruder)
    assert patch.status_code == 404


def test_analyze_then_edit_clears_stale_analysis(
    client: TestClient, auth_headers: dict[str, str], fake_analyzer: FakeAnalyzer
) -> None:
    offer = create_offer(client, auth_headers)

    analyzed = client.post(f"{OFFERS}/{offer['id']}/analyze", headers=auth_headers).json()
    assert analyzed["requirements"]["required_skills"] == ["Python", "SQL"]
    assert "Junior Backend Developer" in fake_analyzer.calls[0]

    # Changing only the company keeps the analysis...
    kept = client.patch(
        f"{OFFERS}/{offer['id']}", json={"company": "Acme Inc"}, headers=auth_headers
    )
    assert kept.json()["requirements"] is not None

    # ...but changing the description makes it stale, so it is cleared.
    new_description = {"description": "Now a senior role focused on distributed systems design."}
    edited = client.patch(f"{OFFERS}/{offer['id']}", json=new_description, headers=auth_headers)
    assert edited.json()["requirements"] is None
    assert edited.json()["analyzed_at"] is None


def test_delete_offer(client: TestClient, auth_headers: dict[str, str]) -> None:
    offer = create_offer(client, auth_headers)

    assert client.delete(f"{OFFERS}/{offer['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"{OFFERS}/{offer['id']}", headers=auth_headers).status_code == 404


def test_deleting_account_deletes_its_offers(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    create_offer(client, auth_headers)

    assert client.delete("/api/v1/users/me", headers=auth_headers).status_code == 204
    # The DB-level ON DELETE CASCADE removed the offers with the user.
    register(client)
    token = login(client).json()["access_token"]
    listing = client.get(OFFERS, headers={"Authorization": f"Bearer {token}"}).json()
    assert listing["total"] == 0
