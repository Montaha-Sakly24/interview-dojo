import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dojo.core.security import verify_password
from dojo.modules.users.models import User
from tests.conftest import PASSWORD, login

ME = "/api/v1/users/me"


def test_read_me(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.get(ME, headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["email"] == "amira@example.com"


def test_password_is_stored_hashed(
    client: TestClient, db: Session, auth_headers: dict[str, str]
) -> None:
    user_id = client.get(ME, headers=auth_headers).json()["id"]

    stored = db.get(User, uuid.UUID(user_id))

    assert stored is not None
    assert stored.hashed_password != PASSWORD
    assert verify_password(PASSWORD, stored.hashed_password)


def test_update_me_changes_only_sent_fields(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.patch(ME, json={"full_name": "Amira B."}, headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["full_name"] == "Amira B."
    assert login(client).status_code == 200  # password unchanged


def test_update_me_can_change_password(client: TestClient, auth_headers: dict[str, str]) -> None:
    client.patch(ME, json={"password": "brand-new-pass"}, headers=auth_headers)

    assert login(client).status_code == 401
    assert login(client, password="brand-new-pass").status_code == 200


def test_update_me_validates_input(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.patch(ME, json={"password": "short"}, headers=auth_headers)

    assert response.status_code == 422


def test_delete_me(client: TestClient, auth_headers: dict[str, str]) -> None:
    assert client.delete(ME, headers=auth_headers).status_code == 204
    assert client.get(ME, headers=auth_headers).status_code == 401
    assert login(client).status_code == 401


def test_user_routes_require_authentication(client: TestClient) -> None:
    assert client.get(ME).status_code == 401
    assert client.patch(ME, json={"full_name": "X"}).status_code == 401
    assert client.delete(ME).status_code == 401
