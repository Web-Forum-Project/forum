"""Business logic for users and authentication.

Routers call these functions; these functions know nothing about HTTP. Any
expected failure is raised as an ``AppError`` subclass, which the exception
handlers turn into a JSON response.
"""
from backend.core import config
from backend.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from backend.core.security import (
    create_email_token,
    decode_email_token,
    hash_password,
    verify_password,
)
from backend.db.database import insert_query, read_one, read_query, update_query
from backend.models.user import RegisterRequest, UserUpdateRequest
from backend.services.email_service import send_confirmation_email

_USER_PROFILE_COLUMNS = (
    "id, first_name, last_name, email, username, role, is_blocked, "
    "email_confirmed, profile_picture, created_at"
)


def _is_integrity_error(exc: BaseException) -> bool:
    """True for MariaDB unique-constraint violations, without importing the driver."""
    return exc.__class__.__name__ == "IntegrityError"


def get_user_by_id(user_id: int) -> dict:
    """Retrieve a user's profile by ID."""
    row = read_one(
        f"SELECT {_USER_PROFILE_COLUMNS} FROM users WHERE id = ?",
        (user_id,),
    )
    if row is None:
        raise NotFoundError("User not found", code="user_not_found")
    return row


def register_user(payload: RegisterRequest) -> dict:
    existing = read_one(
        "SELECT id, email FROM users "
        "WHERE LOWER(email) = LOWER(?) OR LOWER(username) = LOWER(?) LIMIT 1",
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

    # The account exists now, so it can get its confirmation link.
    token = create_email_token(user_id)
    send_confirmation_email(payload.email, f"{config.APP_BASE_URL}/api/auth/confirm-email?token={token}")

    return get_user_by_id(user_id)



def confirm_email(token: str) -> None:
    """Mark the user in a confirmation-link token as confirmed.

    Opening the same link twice is harmless: the second time changes nothing.
    """
    user_id = decode_email_token(token)
    get_user_by_id(user_id)  # 404 when the account was deleted after registering
    update_query("UPDATE users SET email_confirmed = TRUE WHERE id = ?", (user_id,))


def authenticate(identifier: str, password: str) -> dict:
    row = read_one(
        f"SELECT {_USER_PROFILE_COLUMNS}, password_hash FROM users "
        "WHERE LOWER(email) = LOWER(?) OR LOWER(username) = LOWER(?) LIMIT 1",
        (identifier, identifier),
    )
    if row is None or not verify_password(password, row["password_hash"]):
        raise AuthenticationError("Invalid username/email or password", code="invalid_credentials")
    # Checked only after the password, so a stranger cannot find out which
    # accounts exist and are still unconfirmed.
    if not row["email_confirmed"]:
        raise AuthorizationError(
            "Please confirm your email first: open the link we sent you when you registered",
            code="email_not_confirmed",
        )

    row.pop("password_hash", None)
    return row


def update_profile(user_id: int, payload: UserUpdateRequest) -> dict:
    changes = payload.changes()
    if not changes:
        raise BadRequestError("At least one profile field must be provided", code="empty_update")

    get_user_by_id(user_id)
    if "email" in changes:
        existing = read_one(
            "SELECT id FROM users WHERE LOWER(email) = LOWER(?) AND id != ? LIMIT 1",
            (changes["email"], user_id),
        )
        if existing is not None:
            raise ConflictError("Email is already registered", code="email_taken")

    columns = ("first_name", "last_name", "email")
    fields = [column for column in columns if column in changes]
    assignments = ", ".join(f"{field} = ?" for field in fields)
    try:
        update_query(
            f"UPDATE users SET {assignments} WHERE id = ?",
            (*[changes[field] for field in fields], user_id),
        )
    except Exception as exc:
        if "email" in fields and _is_integrity_error(exc):
            raise ConflictError("Email is already registered", code="email_taken") from exc
        raise
    return get_user_by_id(user_id)


def change_password(user_id: int, current_password: str, new_password: str) -> None:
    row = read_one("SELECT password_hash FROM users WHERE id = ?", (user_id,))
    if row is None:
        raise NotFoundError("User not found", code="user_not_found")
    if not verify_password(current_password, row["password_hash"]):
        raise BadRequestError("Current password is incorrect", code="invalid_current_password")

    update_query(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (hash_password(new_password), user_id),
    )


def _get_user_state(user_id: int) -> dict:
    row = read_one(
        "SELECT id, role, is_blocked FROM users WHERE id = ?",
        (user_id,),
    )
    if row is None:
        raise NotFoundError("User not found", code="user_not_found")
    row["is_blocked"] = bool(row["is_blocked"])
    return row


def _ensure_active_admin_remains(user: dict, *, removing_admin: bool) -> None:
    if user["role"] != "admin" or user["is_blocked"] or not removing_admin:
        return
    result = read_one(
        "SELECT COUNT(*) AS total FROM users WHERE role = 'admin' AND is_blocked = 0"
    )
    if result["total"] <= 1:
        raise ConflictError(
            "The last active admin cannot be removed",
            code="last_active_admin",
        )


def _reject_self_action(user_id: int, acting_user_id: int) -> None:
    if user_id == acting_user_id:
        raise ConflictError("Admins cannot perform this action on themselves", code="self_action")


def _search_filter(q: str | None) -> tuple[str | None, list[str]]:
    """Build the shared text-search WHERE fragment and its bound parameters.

    Returns ``(None, [])`` when there is nothing to search for. Names, username
    and email are matched with INSTR (no LIKE wildcards to escape), and a purely
    numeric query also matches the member id.
    """
    if q is None or not q.strip():
        return None, []

    query = q.strip()
    id_filter = " OR CAST(id AS CHAR) = ?" if query.isascii() and query.isdecimal() else ""
    clause = (
        "(INSTR(LOWER(username), LOWER(?)) > 0 "
        "OR INSTR(LOWER(email), LOWER(?)) > 0 "
        "OR INSTR(LOWER(first_name), LOWER(?)) > 0 "
        "OR INSTR(LOWER(last_name), LOWER(?)) > 0"
        f"{id_filter})"
    )
    params = [query] * 4
    if id_filter:
        params.append(query)
    return clause, params


def search_users(
    q: str | None = None,
    role: str | None = None,
    is_blocked: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    filters: list[str] = []
    params: list[str | int | bool] = []

    text_filter, text_params = _search_filter(q)
    if text_filter is not None:
        filters.append(text_filter)
        params.extend(text_params)
    if role is not None:
        filters.append("role = ?")
        params.append(role)
    if is_blocked is not None:
        filters.append("is_blocked = ?")
        params.append(is_blocked)

    where_clause = f" WHERE {' AND '.join(filters)}" if filters else ""
    count = read_one(f"SELECT COUNT(*) AS total FROM users{where_clause}", tuple(params))
    items = read_query(
        f"SELECT {_USER_PROFILE_COLUMNS} FROM users{where_clause} "
        "ORDER BY id LIMIT ? OFFSET ?",
        (*params, page_size, (page - 1) * page_size),
    )
    return {
        "items": items,
        "total": count["total"],
        "page": page,
        "page_size": page_size,
    }


_MEMBER_COLUMNS = "id, username, first_name, last_name"


def search_members(q: str, page: int = 1, page_size: int = 10) -> dict:
    """Search members for a non-admin caller: names and usernames only.

    Used by the private-topic invite flow, so it must not expose email, role or
    the blocked flag that ``search_users`` returns to admins.
    """
    clause, params = _search_filter(q)
    where_clause = f" WHERE {clause}" if clause else ""

    count = read_one(f"SELECT COUNT(*) AS total FROM users{where_clause}", tuple(params))
    items = read_query(
        f"SELECT {_MEMBER_COLUMNS} FROM users{where_clause} "
        "ORDER BY username LIMIT ? OFFSET ?",
        (*params, page_size, (page - 1) * page_size),
    )
    return {
        "items": items,
        "total": count["total"] if count else 0,
        "page": page,
        "page_size": page_size,
    }


def set_role(user_id: int, acting_user_id: int, role: str) -> dict:
    _reject_self_action(user_id, acting_user_id)
    user = _get_user_state(user_id)
    if user["role"] == role:
        return get_user_by_id(user_id)
    _ensure_active_admin_remains(
        user,
        removing_admin=(role != "admin"),
    )
    update_query("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
    return get_user_by_id(user_id)


def set_blocked(user_id: int, acting_user_id: int, is_blocked: bool) -> dict:
    _reject_self_action(user_id, acting_user_id)
    user = _get_user_state(user_id)
    if user["is_blocked"] == is_blocked:
        return get_user_by_id(user_id)
    _ensure_active_admin_remains(user, removing_admin=is_blocked)
    update_query("UPDATE users SET is_blocked = ? WHERE id = ?", (is_blocked, user_id))
    return get_user_by_id(user_id)


def _delete_user(user: dict) -> None:
    _ensure_active_admin_remains(user, removing_admin=True)
    update_query("DELETE FROM users WHERE id = ?", (user["id"],))


def delete_self(user_id: int) -> None:
    user = _get_user_state(user_id)
    _delete_user(user)


def admin_delete_user(user_id: int, acting_user_id: int) -> None:
    _reject_self_action(user_id, acting_user_id)
    user = _get_user_state(user_id)
    _delete_user(user)
