import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient

from dojo.core.config import get_settings
from dojo.core.security import create_token
from tests.conftest import PASSWORD, login, register

AUTH = "/api/v1/auth"
ME = "/api/v1/users/me"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_returns_user_without_password(client: TestClient) -> None:
    user = register(client)

    assert user["email"] == "amira@example.com"
    assert "password" not in user and "hashed_password" not in user


def test_register_duplicate_email_is_rejected(client: TestClient) -> None:
    register(client, "Amira@Example.com")

    response = client.post(
        f"{AUTH}/register",
        json={"email": "amira@example.com", "full_name": "Other", "password": PASSWORD},
    )

    assert response.status_code == 409


def test_login_returns_token_pair(client: TestClient) -> None:
    register(client)

    response = login(client, "AMIRA@example.com")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"] and body["refresh_token"]


def test_login_with_wrong_password_or_unknown_email_gives_same_error(client: TestClient) -> None:
    register(client)

    wrong_password = login(client, password="not-the-password")
    unknown_email = login(client, email="nobody@example.com")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.headers["WWW-Authenticate"] == "Bearer"


def test_me_requires_a_token(client: TestClient) -> None:
    assert client.get(ME).status_code == 401


def test_me_rejects_a_garbage_token(client: TestClient) -> None:
    assert client.get(ME, headers=bearer("not-a-jwt")).status_code == 401


def test_me_rejects_an_expired_token(client: TestClient) -> None:
    user = register(client)
    settings = get_settings()
    past = datetime.now(UTC) - timedelta(hours=1)
    expired = jwt.encode(
        {"sub": user["id"], "type": "access", "iat": past, "exp": past + timedelta(minutes=1)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    response = client.get(ME, headers=bearer(expired))

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Token has expired."


def test_me_rejects_a_token_signed_with_another_key(client: TestClient) -> None:
    user = register(client)
    forged = jwt.encode(
        {"sub": user["id"], "type": "access", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        "some-other-secret-key-that-is-long-enough-for-hs256",
        algorithm="HS256",
    )

    assert client.get(ME, headers=bearer(forged)).status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(client: TestClient) -> None:
    register(client)
    refresh_token = login(client).json()["refresh_token"]

    response = client.get(ME, headers=bearer(refresh_token))

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Wrong token type."


def test_refresh_returns_a_new_working_access_token(client: TestClient) -> None:
    register(client)
    refresh_token = login(client).json()["refresh_token"]

    response = client.post(f"{AUTH}/refresh", json={"refresh_token": refresh_token})

    assert response.status_code == 200
    new_access = response.json()["access_token"]
    assert client.get(ME, headers=bearer(new_access)).status_code == 200


def test_access_token_cannot_be_used_to_refresh(client: TestClient) -> None:
    register(client)
    access_token = login(client).json()["access_token"]

    response = client.post(f"{AUTH}/refresh", json={"refresh_token": access_token})

    assert response.status_code == 401


def test_token_for_deleted_user_is_rejected(client: TestClient) -> None:
    token = create_token(uuid.uuid4(), "access")

    assert client.get(ME, headers=bearer(token)).status_code == 401
