"""Password hashing and JWT helpers.

This module is framework-free on purpose: it knows nothing about FastAPI or
HTTP. It raises domain exceptions, which the exception handlers in
``backend.core.exceptions`` turn into JSON responses.

bcrypt truncates nothing by itself; it raises when the input exceeds 72 bytes,
so that boundary is validated explicitly here.
"""
import datetime as dt

import bcrypt
import jwt

from backend.core import config
from backend.core.exceptions import AuthenticationError, BadRequestError

MAX_PASSWORD_BYTES = 72
TOKEN_TYPE = "access"


def hash_password(password: str) -> str:
    """Return a bcrypt hash of ``password`` as a str ready for storage."""
    if not password:
        raise BadRequestError("Password must not be empty", code="invalid_password")

    password_bytes = password.encode("utf-8")
    if len(password_bytes) > MAX_PASSWORD_BYTES:
        raise BadRequestError(
            f"Password must be at most {MAX_PASSWORD_BYTES} bytes when UTF-8 encoded",
            code="invalid_password",
        )

    hashed = bcrypt.hashpw(
        password_bytes,
        bcrypt.gensalt(rounds=config.BCRYPT_ROUNDS),
    )
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Return True when ``password`` matches ``password_hash``.

    Any malformed hash or too-long input is treated as a mismatch rather than
    an error, so a corrupted database row can never crash a login.
    """
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(user_id: int) -> str:
    """Sign a JWT whose subject is the user id."""
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + dt.timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES),
        "type": TOKEN_TYPE,
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_access_token(token: str) -> int:
    """Validate ``token`` and return the user id it identifies.

    Raises ``AuthenticationError`` for any invalid, tampered or expired token.
    The ``code`` distinguishes "expired" (the client can re-authenticate) from
    "invalid" (the token should be discarded).
    """
    if not token:
        raise AuthenticationError("Not authenticated", code="not_authenticated")

    try:
        payload = jwt.decode(
            token,
            config.JWT_SECRET,
            algorithms=[config.JWT_ALGORITHM],
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.ExpiredSignatureError:
        raise AuthenticationError("Token has expired", code="token_expired") from None
    except jwt.InvalidTokenError:
        raise AuthenticationError("Invalid authentication credentials", code="invalid_token") from None

    if payload.get("type") != TOKEN_TYPE:
        raise AuthenticationError("Invalid authentication credentials", code="invalid_token")

    try:
        return int(payload["sub"])
    except (TypeError, ValueError, KeyError):
        raise AuthenticationError("Invalid authentication credentials", code="invalid_token") from None
