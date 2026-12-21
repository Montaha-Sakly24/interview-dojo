import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dojo.core.security import verify_password
from dojo.modules.users.models import User

USERS = "/api/v1/users"


def make_user(client: TestClient, email: str = "amira@example.com") -> dict:
    response = client.post(
        USERS, json={"email": email, "full_name": "Amira Ben Ali", "password": "s3cret-pass"}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_user_hashes_password_and_hides_it(client: TestClient, db: Session) -> None:
    user = make_user(client)

    assert user["email"] == "amira@example.com"
    assert "password" not in user and "hashed_password" not in user

    stored = db.get(User, uuid.UUID(user["id"]))
    assert stored is not None
    assert stored.hashed_password != "s3cret-pass"
    assert verify_password("s3cret-pass", stored.hashed_password)


def test_email_is_normalized_and_unique(client: TestClient) -> None:
    make_user(client, "Amira@Example.com")

    response = client.post(
        USERS, json={"email": "amira@example.com", "full_name": "Other", "password": "another-pass"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_create_user_validates_input(client: TestClient) -> None:
    response = client.post(USERS, json={"email": "not-an-email", "full_name": "", "password": "x"})

    assert response.status_code == 422


def test_get_user(client: TestClient) -> None:
    user = make_user(client)

    response = client.get(f"{USERS}/{user['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == user["id"]


def test_get_unknown_user_returns_404(client: TestClient) -> None:
    response = client.get(f"{USERS}/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_list_users_is_paginated(client: TestClient) -> None:
    for i in range(3):
        make_user(client, f"user{i}@example.com")

    response = client.get(USERS, params={"offset": 1, "limit": 1})

    body = response.json()
    assert response.status_code == 200
    assert body["total"] == 3
    assert len(body["items"]) == 1
    assert body["items"][0]["email"] == "user1@example.com"


def test_update_user_changes_only_sent_fields(client: TestClient, db: Session) -> None:
    user = make_user(client)

    response = client.patch(f"{USERS}/{user['id']}", json={"full_name": "Amira B."})

    assert response.status_code == 200
    assert response.json()["full_name"] == "Amira B."
    stored = db.get(User, uuid.UUID(user["id"]))
    assert stored is not None
    assert verify_password("s3cret-pass", stored.hashed_password)


def test_delete_user(client: TestClient) -> None:
    user = make_user(client)

    assert client.delete(f"{USERS}/{user['id']}").status_code == 204
    assert client.get(f"{USERS}/{user['id']}").status_code == 404
