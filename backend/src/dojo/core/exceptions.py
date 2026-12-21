"""Domain exceptions and their translation into HTTP responses.

Services raise these exceptions; they never import FastAPI. The handler below
turns them into consistent JSON errors, so the API layer stays thin.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DojoError(Exception):
    """Base class for every expected application error."""

    status_code: int = 400
    code: str = "bad_request"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DojoError):
    status_code = 404
    code = "not_found"


class ConflictError(DojoError):
    status_code = 409
    code = "conflict"


class UnauthorizedError(DojoError):
    status_code = 401
    code = "unauthorized"


class ForbiddenError(DojoError):
    status_code = 403
    code = "forbidden"


class InvalidInputError(DojoError):
    """Well-formed request whose content can't be processed (e.g. an empty PDF)."""

    status_code = 422
    code = "invalid_input"


class PayloadTooLargeError(DojoError):
    status_code = 413
    code = "payload_too_large"


class UnsupportedMediaTypeError(DojoError):
    status_code = 415
    code = "unsupported_media_type"


class ServiceUnavailableError(DojoError):
    """A dependency (database, LLM) is down. The client may retry later."""

    status_code = 503
    code = "service_unavailable"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DojoError)
    async def handle_dojo_error(_: Request, exc: DojoError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
            headers=headers,
        )
