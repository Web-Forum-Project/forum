from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import CurrentUser, get_current_user
from backend.core.exceptions import AuthenticationError, NotFoundError
from backend.main import app
from backend.models import user as user_models
from backend.services import reply_service, topic_service, user_service


@pytest.fixture
def api_client():
    original_overrides = app.dependency_overrides.copy()
    identity = {"user": CurrentUser(2, "boris", "user", False)}
    app.dependency_overrides[get_current_user] = lambda: identity["user"]
    try:
        with TestClient(app) as client:
            yield client, identity
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def _profile(user_id=2):
    return {
        "id": user_id,
        "first_name": "Boris",
        "last_name": "Ivanov",
        "email": "boris@example.com",
        "username": "boris",
        "role": "user",
        "is_blocked": False,
        "profile_picture": None,
        "created_at": datetime(2026, 1, 1),
    }


def test_profile_routes_work_and_other_users_are_forbidden(api_client, monkeypatch):
    client, _identity = api_client
    profile = _profile()
    monkeypatch.setattr(user_service, "get_user_by_id", lambda _user_id: profile)

    assert client.get("/api/users/me").status_code == 200
    assert client.get("/api/users/2").status_code == 200

    response = client.get("/api/users/3")
    assert response.status_code == 403
    assert response.json()["code"] == "admin_required"


def test_profile_requires_a_bearer_token(api_client):
    client, _identity = api_client
    app.dependency_overrides.pop(get_current_user)

    response = client.get("/api/users/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_profile_update_password_and_self_delete_routes(api_client, monkeypatch):
    client, _identity = api_client
    profile = _profile()
    updates = []
    password_changes = []
    deleted_users = []
    monkeypatch.setattr(user_service, "update_profile", lambda user_id, payload: updates.append((user_id, payload)) or profile)
    monkeypatch.setattr(user_service, "change_password", lambda *args: password_changes.append(args))
    monkeypatch.setattr(user_service, "delete_self", lambda user_id: deleted_users.append(user_id))

    response = client.patch("/api/users/me", json={"first_name": "Augusta"})
    assert response.status_code == 200
    assert updates[0][0] == 2
    assert isinstance(updates[0][1], user_models.UserUpdateRequest)

    response = client.put(
        "/api/users/me/password",
        json={"current_password": "old-password", "new_password": "new-password"},
    )
    assert response.status_code == 204
    assert password_changes == [(2, "old-password", "new-password")]

    response = client.delete("/api/users/me")
    assert response.status_code == 204
    assert deleted_users == [2]


def test_admin_search_is_admin_only_and_passes_filters(api_client, monkeypatch):
    client, identity = api_client
    result = {"items": [_profile()], "total": 1, "page": 2, "page_size": 5}
    calls = []
    monkeypatch.setattr(
        user_service,
        "search_users",
        lambda *args: calls.append(args) or result,
    )

    denied = client.get("/api/admin/users?q=ada")
    assert denied.status_code == 403

    identity["user"] = CurrentUser(1, "ana_admin", "admin", False)
    response = client.get(
        "/api/admin/users",
        params={"q": "ada", "role": "user", "is_blocked": "false", "page": 2, "page_size": 5},
    )
    assert response.status_code == 200
    assert calls == [("ada", "user", False, 2, 5)]


def test_admin_user_management_routes(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = CurrentUser(1, "ana_admin", "admin", False)
    profile = _profile(4)
    role_changes = []
    block_changes = []
    deleted_users = []
    monkeypatch.setattr(user_service, "get_user_by_id", lambda _user_id: profile)
    monkeypatch.setattr(
        user_service,
        "set_role",
        lambda *args: role_changes.append(args) or profile,
    )
    monkeypatch.setattr(
        user_service,
        "set_blocked",
        lambda *args: block_changes.append(args) or profile,
    )
    monkeypatch.setattr(
        user_service,
        "admin_delete_user",
        lambda *args: deleted_users.append(args),
    )

    assert client.get("/api/admin/users/4").status_code == 200
    assert client.patch("/api/admin/users/4/role", json={"role": "admin"}).status_code == 200
    assert client.post("/api/admin/users/4/block").status_code == 200
    assert client.post("/api/admin/users/4/unblock").status_code == 200
    assert client.delete("/api/admin/users/4").status_code == 204
    assert role_changes == [(4, 1, "admin")]
    assert block_changes == [(4, 1, True), (4, 1, False)]
    assert deleted_users == [(4, 1)]


@pytest.mark.parametrize("reply_author_id", [1, 2])
def test_admin_cannot_edit_replies_even_when_they_are_the_author(
    api_client,
    monkeypatch,
    reply_author_id,
):
    client, identity = api_client
    identity["user"] = CurrentUser(1, "ana_admin", "admin", False)
    reply = {"id": 8, "topic_id": 3, "author_id": reply_author_id, "content": "Original reply"}
    updates = []
    monkeypatch.setattr(reply_service, "get_by_id", lambda _reply_id: reply)
    monkeypatch.setattr(topic_service, "get_visible_or_404", lambda *_args: None)
    monkeypatch.setattr(reply_service, "update", lambda *args: updates.append(args))

    response = client.put("/api/replies/8", json={"content": "Edited reply"})

    assert response.status_code == 403
    assert response.json()["code"] == "admin_edit_forbidden"
    assert updates == []


def test_admin_can_still_delete_replies(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = CurrentUser(1, "ana_admin", "admin", False)
    reply = {"id": 8, "topic_id": 3, "author_id": 2, "content": "Reply"}
    deletions = []
    monkeypatch.setattr(reply_service, "get_by_id", lambda _reply_id: reply)
    monkeypatch.setattr(topic_service, "get_visible_or_404", lambda *_args: None)
    monkeypatch.setattr(reply_service, "delete", lambda reply_id: deletions.append(reply_id))

    response = client.delete("/api/replies/8")

    assert response.status_code == 204
    assert deletions == [8]


def test_member_can_still_edit_their_own_reply(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = CurrentUser(2, "boris", "user", False)
    reply = {
        "id": 8,
        "topic_id": 3,
        "author_id": 2,
        "content": "Original reply",
        "created_at": datetime(2026, 1, 1),
    }
    monkeypatch.setattr(reply_service, "get_by_id", lambda _reply_id: reply)
    monkeypatch.setattr(topic_service, "get_visible_or_404", lambda *_args: None)
    monkeypatch.setattr(reply_service, "update", lambda _reply_id, content: reply.update(content=content))

    response = client.put("/api/replies/8", json={"content": "Edited reply"})

    assert response.status_code == 200
    assert response.json()["content"] == "Edited reply"


@pytest.mark.parametrize(
    ("error", "location"),
    [
        (None, "/?email_confirmed=1#login"),
        (AuthenticationError("Token has expired", code="token_expired"), "/?email_confirmed=0#login"),
        (NotFoundError("User not found", code="user_not_found"), "/?email_confirmed=0#login"),
    ],
    ids=["confirmed", "bad-link", "deleted-user"],
)
def test_confirm_email_link_redirects_to_the_login_page(api_client, monkeypatch, error, location):
    client, _identity = api_client
    tokens = []

    def fake_confirm(token):
        tokens.append(token)
        if error:
            raise error

    monkeypatch.setattr(user_service, "confirm_email", fake_confirm)

    response = client.get("/api/auth/confirm-email?token=abc", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == location
    assert tokens == ["abc"]


def test_confirm_email_needs_a_token(api_client):
    client, _identity = api_client
    assert client.get("/api/auth/confirm-email").status_code == 422
