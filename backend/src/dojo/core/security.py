"""Password hashing (Argon2) and JSON Web Tokens.

Two kinds of tokens:
- access token: short-lived (minutes), sent on every request.
- refresh token: long-lived (days), only used to get a new access token.
The "type" claim stops a refresh token from being used as an access token.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from dojo.core.config import get_settings
from dojo.core.exceptions import UnauthorizedError

TokenType = Literal["access", "refresh"]

_hasher = PasswordHasher()

# Hash of a random password, verified when the email is unknown so that a
# login attempt takes the same time whether or not the account exists.
_DUMMY_HASH = _hasher.hash(uuid.uuid4().hex)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def burn_password_check(password: str) -> None:
    """Spend the same time as a real check, for unknown emails."""
    verify_password(password, _DUMMY_HASH)


def create_token(subject: uuid.UUID, token_type: TokenType) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    lifetime = (
        timedelta(minutes=settings.access_token_expire_minutes)
        if token_type == "access"
        else timedelta(days=settings.refresh_token_expire_days)
    )
    payload = {
        "sub": str(subject),
        "type": token_type,
        "iat": now,
        "exp": now + lifetime,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str, expected_type: TokenType) -> uuid.UUID:
    """Return the user id inside a valid token, or raise UnauthorizedError."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "type", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid token.") from exc

    if payload["type"] != expected_type:
        raise UnauthorizedError("Wrong token type.")
    try:
        return uuid.UUID(payload["sub"])
    except ValueError as exc:
        raise UnauthorizedError("Invalid token.") from exc
