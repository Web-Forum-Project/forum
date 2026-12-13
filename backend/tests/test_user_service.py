from datetime import datetime

import pytest

from backend.core import config
from backend.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from backend.models.user import RegisterRequest, UserUpdateRequest
from backend.core.security import create_access_token, create_email_token, decode_email_token
from backend.services import user_service


def _profile(user_id=3):
    return {
        "id": user_id,
        "first_name": "Ada",
        "last_name": "Lovelace",
        "email": "ada@example.com",
        "username": "ada",
        "role": "user",
        "is_blocked": False,
        "email_confirmed": True,
        "profile_picture": None,
        "created_at": datetime(2026, 1, 1),
    }


def test_get_user_by_id(monkeypatch):
    profile = _profile()
    monkeypatch.setattr(user_service, "read_one", lambda *_args: profile)

    assert user_service.get_user_by_id(3) is profile


def test_get_user_by_id_raises_for_missing_user(monkeypatch):
    monkeypatch.setattr(user_service, "read_one", lambda *_args: None)

    with pytest.raises(NotFoundError):
        user_service.get_user_by_id(404)


@pytest.mark.parametrize(
    ("existing", "email", "code"),
    [
        ({"id": 1, "email": "ada@example.com"}, "ada@example.com", "email_taken"),
        ({"id": 1, "email": "other@example.com"}, "ada@example.com", "username_taken"),
    ],
)
def test_register_rejects_duplicate_email_or_username(monkeypatch, existing, email, code):
    monkeypatch.setattr(user_service, "read_one", lambda *_args: existing)
    payload = RegisterRequest(
        first_name="Ada",
        last_name="Lovelace",
        email=email,
        username="ada",
        password="a secure password",
    )

    with pytest.raises(ConflictError) as error:
        user_service.register_user(payload)

    assert error.value.code == code


def test_register_hashes_password_and_returns_created_user(monkeypatch):
    profile = _profile()
    captured = {}
    monkeypatch.setattr(user_service, "read_one", lambda *_args: None)
    monkeypatch.setattr(user_service, "hash_password", lambda password: f"hashed:{password}")
    monkeypatch.setattr(user_service, "insert_query", lambda sql, params: captured.update(sql=sql, params=params) or 3)
    monkeypatch.setattr(user_service, "get_user_by_id", lambda user_id: profile)
    payload = RegisterRequest(
        first_name="Ada",
        last_name="Lovelace",
        email="ADA@example.com",
        username="ada",
        password="a secure password",
    )

    result = user_service.register_user(payload)

    assert result is profile
    assert captured["params"] == (
        "Ada",
        "Lovelace",
        "ada@example.com",
        "ada",
        "hashed:a secure password",
    )
    assert "'user', 0" in captured["sql"]


def test_register_translates_integrity_error(monkeypatch):
    class IntegrityError(Exception):
        pass

    monkeypatch.setattr(user_service, "read_one", lambda *_args: None)
    monkeypatch.setattr(user_service, "hash_password", lambda _password: "hash")

    def fail_insert(*_args):
        raise IntegrityError()

    monkeypatch.setattr(user_service, "insert_query", fail_insert)
    payload = RegisterRequest(
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.com",
        username="ada",
        password="a secure password",
    )

    with pytest.raises(ConflictError) as error:
        user_service.register_user(payload)

    assert error.value.code == "conflict"


def test_register_emails_a_confirmation_link_for_the_new_user(monkeypatch):
    sent = []
    monkeypatch.setattr(user_service, "read_one", lambda *_args: None)
    monkeypatch.setattr(user_service, "hash_password", lambda _password: "hash")
    monkeypatch.setattr(user_service, "insert_query", lambda *_args: 3)
    monkeypatch.setattr(user_service, "get_user_by_id", lambda user_id: _profile(user_id))
    monkeypatch.setattr(user_service, "send_confirmation_email", lambda email, link: sent.append((email, link)))
    payload = RegisterRequest(
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.com",
        username="ada",
        password="a secure password",
    )

    user_service.register_user(payload)

    [(email, link)] = sent
    prefix = f"{config.APP_BASE_URL}/api/auth/confirm-email?token="
    assert email == "ada@example.com"
    assert link.startswith(prefix)
    assert decode_email_token(link.removeprefix(prefix)) == 3


def test_confirm_email_marks_the_user_as_confirmed(monkeypatch):
    updates = []
    monkeypatch.setattr(user_service, "get_user_by_id", lambda user_id: _profile(user_id))
    monkeypatch.setattr(user_service, "update_query", lambda sql, params: updates.append((sql, params)) or 1)

    user_service.confirm_email(create_email_token(3))

    assert updates == [("UPDATE users SET email_confirmed = TRUE WHERE id = ?", (3,))]


def _missing_user(_user_id):
    raise NotFoundError("User not found", code="user_not_found")


@pytest.mark.parametrize(
    ("token", "get_user", "error"),
    [
        ("not-a-jwt", _profile, AuthenticationError),
        (create_access_token(3), _profile, AuthenticationError),
        (create_email_token(3), _missing_user, NotFoundError),
    ],
    ids=["garbage", "login-token", "deleted-user"],
)
def test_confirm_email_rejects_bad_links_without_updating(monkeypatch, token, get_user, error):
    updates = []
    monkeypatch.setattr(user_service, "get_user_by_id", get_user)
    monkeypatch.setattr(user_service, "update_query", lambda *args: updates.append(args))

    with pytest.raises(error):
        user_service.confirm_email(token)

    assert updates == []


def test_authenticate_returns_user_without_password_hash(monkeypatch):
    row = {**_profile(), "password_hash": "stored-hash"}
    monkeypatch.setattr(user_service, "read_one", lambda *_args: row)
    monkeypatch.setattr(user_service, "verify_password", lambda *_args: True)

    result = user_service.authenticate("ada", "password")

    assert result is row
    assert "password_hash" not in result


@pytest.mark.parametrize("row", [None, {**_profile(), "password_hash": "stored-hash"}])
def test_authenticate_rejects_unknown_user_or_wrong_password(monkeypatch, row):
    monkeypatch.setattr(user_service, "read_one", lambda *_args: row)
    monkeypatch.setattr(user_service, "verify_password", lambda *_args: False)

    with pytest.raises(AuthenticationError):
        user_service.authenticate("ada", "wrong")


@pytest.mark.parametrize(
    ("password_ok", "error", "code"),
    [
        (True, AuthorizationError, "email_not_confirmed"),
        # A wrong password must not reveal that the account is unconfirmed.
        (False, AuthenticationError, "invalid_credentials"),
    ],
)
def test_authenticate_refuses_unconfirmed_users(monkeypatch, password_ok, error, code):
    row = {**_profile(), "email_confirmed": False, "password_hash": "stored-hash"}
    monkeypatch.setattr(user_service, "read_one", lambda *_args: row)
    monkeypatch.setattr(user_service, "verify_password", lambda *_args: password_ok)

    with pytest.raises(error) as raised:
        user_service.authenticate("ada", "password")

    assert raised.value.code == code


def test_update_profile_updates_only_supplied_fields(monkeypatch):
    profile = _profile()
    updates = []
    monkeypatch.setattr(user_service, "read_one", lambda *_args: None if "LOWER(email)" in _args[0] else profile)
    monkeypatch.setattr(user_service, "update_query", lambda sql, params: updates.append((sql, params)))
    payload = UserUpdateRequest(first_name="Augusta")

    result = user_service.update_profile(3, payload)

    assert result is profile
    assert updates == [("UPDATE users SET first_name = ? WHERE id = ?", ("Augusta", 3))]


def test_update_profile_rejects_empty_changes_and_duplicate_email(monkeypatch):
    with pytest.raises(BadRequestError):
        user_service.update_profile(3, UserUpdateRequest())

    profile = _profile()
    monkeypatch.setattr(
        user_service,
        "read_one",
        lambda sql, *_args: profile if "SELECT id, first_name" in sql else {"id": 4},
    )
    with pytest.raises(ConflictError) as error:
        user_service.update_profile(3, UserUpdateRequest(email="other@example.com"))

    assert error.value.code == "email_taken"


def test_update_profile_translates_concurrent_email_conflict(monkeypatch):
    class IntegrityError(Exception):
        pass

    profile = _profile()
    monkeypatch.setattr(
        user_service,
        "read_one",
        lambda sql, *_args: None if "LOWER(email)" in sql else profile,
    )

    def fail_update(*_args):
        raise IntegrityError()

    monkeypatch.setattr(user_service, "update_query", fail_update)

    with pytest.raises(ConflictError) as error:
        user_service.update_profile(3, UserUpdateRequest(email="new@example.com"))

    assert error.value.code == "email_taken"


def test_change_password_validates_and_stores_new_hash(monkeypatch):
    updates = []
    monkeypatch.setattr(user_service, "read_one", lambda *_args: {"password_hash": "old-hash"})
    monkeypatch.setattr(user_service, "verify_password", lambda *_args: True)
    monkeypatch.setattr(user_service, "hash_password", lambda password: f"hash:{password}")
    monkeypatch.setattr(user_service, "update_query", lambda sql, params: updates.append((sql, params)))

    user_service.change_password(3, "old", "new")

    assert updates == [("UPDATE users SET password_hash = ? WHERE id = ?", ("hash:new", 3))]


def test_change_password_rejects_missing_user_or_wrong_current_password(monkeypatch):
    monkeypatch.setattr(user_service, "read_one", lambda *_args: None)
    with pytest.raises(NotFoundError):
        user_service.change_password(3, "old", "new")

    monkeypatch.setattr(user_service, "read_one", lambda *_args: {"password_hash": "stored"})
    monkeypatch.setattr(user_service, "verify_password", lambda *_args: False)
    with pytest.raises(BadRequestError) as error:
        user_service.change_password(3, "wrong", "new")

    assert error.value.code == "invalid_current_password"


def test_search_users_builds_bound_filters_and_pagination(monkeypatch):
    profile = _profile()
    captured = {}

    def fake_read_one(sql, params):
        captured["count_sql"] = sql
        captured["count_params"] = params
        return {"total": 1}

    def fake_read_query(sql, params):
        captured["list_sql"] = sql
        captured["list_params"] = params
        return [profile]

    monkeypatch.setattr(user_service, "read_one", fake_read_one)
    monkeypatch.setattr(user_service, "read_query", fake_read_query)

    result = user_service.search_users("%_", "user", False, page=2, page_size=10)

    assert result == {"items": [profile], "total": 1, "page": 2, "page_size": 10}
    assert captured["count_params"] == ("%_", "%_", "%_", "%_", "user", False)
    assert captured["list_params"] == ("%_", "%_", "%_", "%_", "user", False, 10, 10)
    assert "INSTR(LOWER(username)" in captured["count_sql"]


def test_search_users_matches_numeric_member_id(monkeypatch):
    profile = _profile(user_id=42)
    captured = {}

    def fake_read_one(sql, params):
        captured["count"] = (sql, params)
        return {"total": 1}

    def fake_read_query(sql, params):
        captured["list"] = (sql, params)
        return [profile]

    monkeypatch.setattr(user_service, "read_one", fake_read_one)
    monkeypatch.setattr(user_service, "read_query", fake_read_query)

    result = user_service.search_users("42", page_size=2)

    assert result["items"] == [profile]
    assert "CAST(id AS CHAR) = ?" in captured["count"][0]
    assert captured["count"][1] == ("42", "42", "42", "42", "42")
    assert captured["list"][1] == ("42", "42", "42", "42", "42", 2, 0)


def test_last_active_admin_cannot_be_removed(monkeypatch):
    admin = {"id": 3, "role": "admin", "is_blocked": False}
    monkeypatch.setattr(user_service, "read_one", lambda *_args: {"total": 1})

    with pytest.raises(ConflictError) as error:
        user_service._ensure_active_admin_remains(admin, removing_admin=True)

    assert error.value.code == "last_active_admin"


def test_user_state_lookup_and_admin_mutations_protect_last_active_admin(monkeypatch):
    admin = {"id": 4, "role": "admin", "is_blocked": False}
    monkeypatch.setattr(user_service, "_get_user_state", lambda _user_id: admin)
    monkeypatch.setattr(user_service, "read_one", lambda *_args: {"total": 1})

    with pytest.raises(ConflictError):
        user_service.set_role(4, 3, "user")
    with pytest.raises(ConflictError):
        user_service.set_blocked(4, 3, True)
    with pytest.raises(ConflictError):
        user_service.delete_self(4)
    with pytest.raises(ConflictError):
        user_service.admin_delete_user(4, 3)


def test_user_state_lookup_returns_not_found(monkeypatch):
    monkeypatch.setattr(user_service, "read_one", lambda *_args: None)

    with pytest.raises(NotFoundError):
        user_service._get_user_state(404)


def test_set_role_guards_self_action_and_updates_other_user(monkeypatch):
    user = {"id": 4, "role": "user", "is_blocked": False}
    profile = _profile(4)
    updates = []
    monkeypatch.setattr(user_service, "_get_user_state", lambda _user_id: user)
    monkeypatch.setattr(user_service, "_ensure_active_admin_remains", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(user_service, "update_query", lambda sql, params: updates.append((sql, params)))
    monkeypatch.setattr(user_service, "get_user_by_id", lambda _user_id: profile)

    with pytest.raises(ConflictError):
        user_service.set_role(3, 3, "admin")

    assert user_service.set_role(4, 3, "admin") is profile
    assert updates == [("UPDATE users SET role = ? WHERE id = ?", ("admin", 4))]


def test_set_blocked_is_idempotent_and_updates_changed_state(monkeypatch):
    user = {"id": 4, "role": "user", "is_blocked": False}
    profile = _profile(4)
    updates = []
    monkeypatch.setattr(user_service, "_get_user_state", lambda _user_id: user)
    monkeypatch.setattr(user_service, "_ensure_active_admin_remains", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(user_service, "update_query", lambda sql, params: updates.append((sql, params)))
    monkeypatch.setattr(user_service, "get_user_by_id", lambda _user_id: profile)

    assert user_service.set_blocked(4, 3, False) is profile
    assert updates == []
    assert user_service.set_blocked(4, 3, True) is profile
    assert updates == [("UPDATE users SET is_blocked = ? WHERE id = ?", (True, 4))]


def test_delete_self_and_admin_delete_guard_admin_and_self(monkeypatch):
    user = {"id": 4, "role": "user", "is_blocked": False}
    deletes = []
    monkeypatch.setattr(user_service, "_get_user_state", lambda _user_id: user)
    monkeypatch.setattr(user_service, "_ensure_active_admin_remains", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(user_service, "update_query", lambda sql, params: deletes.append((sql, params)))

    with pytest.raises(ConflictError):
        user_service.admin_delete_user(3, 3)
    user_service.delete_self(4)
    user_service.admin_delete_user(4, 3)

    assert deletes == [
        ("DELETE FROM users WHERE id = ?", (4,)),
        ("DELETE FROM users WHERE id = ?", (4,)),
    ]
