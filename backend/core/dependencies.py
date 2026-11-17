"""FastAPI dependencies that turn a request into an authenticated principal.

Role and blocked status are re-read from the database on every request, so
promotions, demotions and blocks take effect immediately instead of waiting
for a JWT to expire.
"""
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.core.exceptions import AuthenticationError, AuthorizationError
from backend.core.security import decode_access_token
from backend.db.database import read_one

ROLE_USER = "user"
ROLE_ADMIN = "admin"

# auto_error=False keeps our own 401 shape; FastAPI's default would emit a
# different body and bypass the exception handlers.
bearer_scheme = HTTPBearer(auto_error=False)

_USER_COLUMNS = "id, username, role, is_blocked"


@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str
    role: str
    is_blocked: bool


def _load_current_user(credentials: HTTPAuthorizationCredentials | None) -> CurrentUser:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Not authenticated", code="not_authenticated")

    user_id = decode_access_token(credentials.credentials)
    row = read_one(f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?", (user_id,))
    if row is None:
        # The token was valid but the account is gone (e.g. self-deleted).
        raise AuthenticationError("Not authenticated", code="not_authenticated")

    return CurrentUser(
        id=row["id"],
        username=row["username"],
        role=row["role"],
        is_blocked=bool(row["is_blocked"]),
    )


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser | None:
    """Resolve the current user, or return None when no token was supplied.

    Used by public endpoints that behave differently when authenticated, e.g.
    anonymous users can read but not like a reply.
    """
    if credentials is None:
        return None
    return _load_current_user(credentials)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    """Return the authenticated user or raise 401."""
    return _load_current_user(credentials)


def require_active_user(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Return the user, refusing accounts blocked by an admin (403).

    Wire this into every write endpoint: a blocked user must not create or
    edit topics and replies.
    """
    if user.is_blocked:
        raise AuthorizationError("Your account is blocked", code="account_blocked")
    return user


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Return the user only when they are an unblocked admin.

    A blocked admin loses admin privileges: is_blocked is checked first so the
    client can distinguish "banned" from "not an admin".
    """
    if user.is_blocked:
        raise AuthorizationError("Your account is blocked", code="account_blocked")
    if user.role != ROLE_ADMIN:
        raise AuthorizationError("Admin privileges required", code="admin_required")
    return user
