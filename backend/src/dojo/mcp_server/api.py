"""An async client for the Interview Dojo REST API, logged in as one user."""

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class DojoApiError(Exception):
    """An API error, with the message the API sent (safe to show to the user)."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class DojoApi:
    """Logs in with the user's credentials, refreshes the access token when it expires.

    The credentials come from the MCP client's configuration (environment variables);
    they are sent only to the Dojo API, never returned in a tool result.
    """

    def __init__(self, http: httpx.AsyncClient, email: str, password: str) -> None:
        self.http = http
        self._email = email
        self._password = password
        self._access: str | None = None
        self._refresh: str | None = None

    async def _login(self) -> None:
        response = await self.http.post(
            "/auth/login", data={"username": self._email, "password": self._password}
        )
        if response.status_code != 200:
            raise DojoApiError(
                response.status_code,
                "Login to Interview Dojo failed: check DOJO_EMAIL and DOJO_PASSWORD.",
            )
        self._store(response.json())

    async def _refresh_tokens(self) -> bool:
        if not self._refresh:
            return False
        response = await self.http.post("/auth/refresh", json={"refresh_token": self._refresh})
        if response.status_code != 200:
            return False
        self._store(response.json())
        return True

    def _store(self, tokens: dict[str, str]) -> None:
        self._access = tokens["access_token"]
        self._refresh = tokens["refresh_token"]

    async def request(self, method: str, path: str, **kwargs: Any) -> Any:
        if self._access is None:
            await self._login()
        response = await self._send(method, path, **kwargs)
        if response.status_code == 401:  # access token expired: refresh, else log in again
            if not await self._refresh_tokens():
                await self._login()
            response = await self._send(method, path, **kwargs)
        if response.status_code >= 400:
            raise DojoApiError(response.status_code, _error_message(response))
        return response.json() if response.content else None

    async def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._access}"}
        return await self.http.request(method, path, headers=headers, **kwargs)

    async def get(self, path: str, **params: Any) -> Any:
        clean = {k: v for k, v in params.items() if v is not None}
        return await self.request("GET", path, params=clean)

    async def post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return await self.request("POST", path, json=body)


def _error_message(response: httpx.Response) -> str:
    """The API's {"error": {"message"}} (or FastAPI's validation details)."""
    try:
        data = response.json()
    except ValueError:
        return f"Interview Dojo API error {response.status_code}."
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        return str(data["error"].get("message", data["error"]))
    if isinstance(data, dict) and "detail" in data:
        return str(data["detail"])
    return f"Interview Dojo API error {response.status_code}."
