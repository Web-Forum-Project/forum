"""Business logic for users and authentication.

Routers call these functions; these functions know nothing about HTTP. Any
expected failure is raised as an ``AppError`` subclass, which the exception
handlers turn into a JSON response.
"""
from backend.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from backend.core.security import hash_password, verify_password
from backend.db.database import insert_query, read_one
from backend.models.user import RegisterRequest

_SELF_COLUMNS = (
    "id, first_name, last_name, email, username, role, is_blocked, "
    "profile_picture, created_at"
)


def _is_integrity_error(exc: BaseException) -> bool:
    """True for MariaDB unique-constraint violations, without importing the driver."""
    return exc.__class__.__name__ == "IntegrityError"


def get_self(user_id: int) -> dict:
    row = read_one(f"SELECT {_SELF_COLUMNS} FROM users WHERE id = ?", (user_id,))
    if row is None:
        raise NotFoundError("User not found", code="user_not_found")
    return row


def register_user(payload: RegisterRequest) -> dict:
    existing = read_one(
        "SELECT id, email FROM users WHERE email = ? OR LOWER(username) = LOWER(?) LIMIT 1",
        (payload.email, payload.username),
    )
    if existing is not None:
        if existing["email"] == payload.email:
            raise ConflictError("Email is already registered", code="email_taken")
        raise ConflictError("Username is already taken", code="username_taken")

    password_hash = hash_password(payload.password)

    try:
        user_id = insert_query(
            "INSERT INTO users "
            "(first_name, last_name, email, username, password_hash, role, is_blocked) "
            "VALUES (?, ?, ?, ?, ?, 'user', 0)",
            (
                payload.first_name,
                payload.last_name,
                payload.email,
                payload.username,
                password_hash,
            ),
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            raise ConflictError("Email or username is already taken", code="conflict") from exc
        raise

    return get_self(user_id)


def authenticate(identifier: str, password: str) -> dict:
    row = read_one(
        f"SELECT {_SELF_COLUMNS}, password_hash FROM users "
        "WHERE LOWER(email) = LOWER(?) OR LOWER(username) = LOWER(?) LIMIT 1",
        (identifier, identifier),
    )
    if row is None or not verify_password(password, row["password_hash"]):
        raise AuthenticationError("Invalid username/email or password", code="invalid_credentials")

    row.pop("password_hash", None)
    return row

def get_user_by_id(user_id: int) -> dict:
    """Retrieve a user's full profile by ID."""
    row = read_one(f"SELECT {_SELF_COLUMNS} FROM users WHERE id = ?", (user_id,))
    if row is None:
        raise NotFoundError("User not found", code="user_not_found")
    return row
