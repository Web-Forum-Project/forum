"""Tests for topic visibility, ownership, anonymity, and private invitations.

Run from the forum directory:
    pytest backend/tests/test_topic_features.py -q

These tests mock the database layer; they do not require a running MariaDB server.
"""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import CurrentUser, get_current_user
from backend.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from backend.main import app
from backend.routers import topic_router as topic_router_module
from backend.models.topic import TopicUpdate
from backend.services import topic_service


AUTHOR = CurrentUser(10, "author", "user", False)
OTHER = CurrentUser(20, "other", "user", False)
ADMIN = CurrentUser(1, "admin", "admin", False)
BLOCKED = CurrentUser(30, "blocked", "user", True)


def topic_row(**overrides):
    row = {
        "id": 5,
        "author_id": AUTHOR.id,
        "title": "A sufficiently long topic title",
        "content": "This is a sufficiently long topic body for testing.",
        "is_locked": False,
        "is_private": False,
        "is_anonymous": False,
        "best_reply_id": None,
        "created_at": datetime(2026, 1, 1),
    }
    row.update(overrides)
    return row


@pytest.fixture
def client():
    old_overrides = app.dependency_overrides.copy()
    identity = {"user": AUTHOR}
    app.dependency_overrides[get_current_user] = lambda: identity["user"]
    try:
        with TestClient(app) as test_client:
            yield test_client, identity
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(old_overrides)


# ---- Visibility and anonymous responses ----

def test_public_topic_is_visible_to_anonymous_user():
    assert topic_service.can_view(topic_row(), None) is True


def test_private_topic_is_hidden_from_anonymous_user():
    assert topic_service.can_view(topic_row(is_private=True), None) is False


def test_private_topic_is_visible_to_author():
    assert topic_service.can_view(topic_row(is_private=True), AUTHOR) is True


def test_private_topic_is_visible_to_admin():
    assert topic_service.can_view(topic_row(is_private=True), ADMIN) is True


def test_private_topic_is_visible_to_accepted_member(monkeypatch):
    monkeypatch.setattr(topic_service, "is_accepted_member", lambda topic_id, user_id: True)
    assert topic_service.can_view(topic_row(is_private=True), OTHER) is True


def test_private_topic_is_hidden_from_unaccepted_user(monkeypatch):
    monkeypatch.setattr(topic_service, "is_accepted_member", lambda topic_id, user_id: False)
    assert topic_service.can_view(topic_row(is_private=True), OTHER) is False


def test_anonymous_topic_response_hides_author_id():
    row = topic_row(is_anonymous=True)
    response = topic_service.prepare_topic_response(row)

    assert response["author_id"] is None
    # Redaction must not mutate the database row used for authorization.
    assert row["author_id"] == AUTHOR.id


def test_get_topic_endpoint_returns_404_for_outsider(client, monkeypatch):
    test_client, identity = client
    identity["user"] = OTHER
    monkeypatch.setattr(
        topic_router_module,
        "get_visible_or_404",
        lambda topic_id, user: (_ for _ in ()).throw(NotFoundError("Topic not found")),
    )

    response = test_client.get("/api/topic/5")

    assert response.status_code == 404


def test_get_topic_endpoint_redacts_anonymous_author(client, monkeypatch):
    test_client, identity = client
    identity["user"] = None
    monkeypatch.setattr(topic_router_module, "get_visible_or_404", lambda *_: topic_row(is_anonymous=True))

    response = test_client.get("/api/topic/5")

    assert response.status_code == 200
    assert response.json()["author_id"] is None


# ---- Edit/delete authorization and locked topics ----

def test_non_owner_cannot_edit_topic(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())

    with pytest.raises(AuthorizationError):
        topic_service.topic_edit(5, TopicUpdate(title="A changed title that is long enough"), OTHER)


def test_admin_can_edit_topic(monkeypatch):
    row = topic_row()
    updated = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: row)
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: updated.append((sql, params)) or 1)
    monkeypatch.setattr(topic_service, "get_by_id", lambda _id: {**row, "title": "An updated title that is long enough"})

    result = topic_service.topic_edit(
        5,
        TopicUpdate(title="An updated title that is long enough"),
        ADMIN,
    )

    assert result["title"] == "An updated title that is long enough"
    assert updated


def test_locked_topic_cannot_be_edited(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_locked=True))

    with pytest.raises(AuthorizationError) as exc:
        topic_service.topic_edit(5, TopicUpdate(content="A changed body with enough characters."), AUTHOR)

    assert exc.value.code == "topic_locked"


def test_non_owner_cannot_delete_topic(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())

    with pytest.raises(AuthorizationError):
        topic_service.del_topic(5, OTHER)


def test_admin_can_delete_topic(monkeypatch):
    deleted = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: deleted.append(params) or 1)

    topic_service.del_topic(5, ADMIN)

    assert deleted == [(5,)]


# ---- Private-topic invitations ----

def test_only_owner_or_admin_can_invite(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))

    with pytest.raises(AuthorizationError):
        topic_service.invite_member(5, 40, OTHER)


def test_cannot_invite_to_public_topic(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=False))

    with pytest.raises(AuthorizationError):
        topic_service.invite_member(5, 40, AUTHOR)


def test_inviting_topic_author_is_conflict(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))

    with pytest.raises(ConflictError):
        topic_service.invite_member(5, AUTHOR.id, AUTHOR)


def test_invite_member_inserts_pending_invitation(monkeypatch):
    reads = iter([{"id": 40}, None])
    inserted = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
    monkeypatch.setattr(topic_service, "read_one", lambda *_: next(reads))
    monkeypatch.setattr(topic_service, "insert_query", lambda sql, params: inserted.append((sql, params)) or 1)

    topic_service.invite_member(5, 40, AUTHOR)

    assert inserted
    assert inserted[0][1] == (5, 40)


def test_cannot_invite_nonexistent_user(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
    monkeypatch.setattr(topic_service, "read_one", lambda *_: None)

    with pytest.raises(NotFoundError):
        topic_service.invite_member(5, 40, AUTHOR)


def test_cannot_send_duplicate_invitation(monkeypatch):
    reads = iter([{"id": 40}, {"status": "invited"}])
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
    monkeypatch.setattr(topic_service, "read_one", lambda *_: next(reads))

    with pytest.raises(ConflictError):
        topic_service.invite_member(5, 40, AUTHOR)


def test_accept_invitation_updates_only_invited_membership(monkeypatch):
    calls = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)

    topic_service.accept_invitation(5, OTHER)

    assert calls[0][1] == (5, OTHER.id)
    assert "status = 'accepted'" in calls[0][0]
    assert "status = 'invited'" in calls[0][0]


def test_accept_without_invitation_returns_404(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
    monkeypatch.setattr(topic_service, "update_query", lambda *_: 0)

    with pytest.raises(NotFoundError):
        topic_service.accept_invitation(5, OTHER)


def test_reject_invitation_deletes_pending_membership(monkeypatch):
    calls = []
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)

    topic_service.reject_invitation(5, OTHER)

    assert calls[0][1] == (5, OTHER.id)
    assert calls[0][0].startswith("DELETE FROM topic_members")
    assert "status = 'invited'" in calls[0][0]


def test_reject_without_invitation_returns_404(monkeypatch):
    monkeypatch.setattr(topic_service, "update_query", lambda *_: 0)

    with pytest.raises(NotFoundError):
        topic_service.reject_invitation(5, OTHER)


# ---- Router wiring and blocked-account protection ----

def test_invitation_routes_call_service(client, monkeypatch):
    test_client, identity = client
    identity["user"] = AUTHOR
    calls = []
    monkeypatch.setattr(topic_router_module, "invite_member", lambda *args: calls.append(("invite", args)))
    monkeypatch.setattr(topic_router_module, "accept_invitation", lambda *args: calls.append(("accept", args)))
    monkeypatch.setattr(topic_router_module, "reject_invitation", lambda *args: calls.append(("reject", args)))

    invite = test_client.post("/api/topic/5/invitations", json={"user_id": 40})
    accept = test_client.post("/api/topic/5/invitations/accept")
    reject = test_client.post("/api/topic/5/invitations/reject")

    assert invite.status_code == 201
    assert accept.status_code == 200
    assert reject.status_code == 200
    assert [call[0] for call in calls] == ["invite", "accept", "reject"]


def test_blocked_user_cannot_create_edit_or_delete_topic(client, monkeypatch):
    test_client, identity = client
    identity["user"] = BLOCKED
    calls = []
    monkeypatch.setattr(topic_service, "create_topic", lambda *args: calls.append("create"))
    monkeypatch.setattr(topic_service, "topic_edit", lambda *args: calls.append("edit"))
    monkeypatch.setattr(topic_service, "del_topic", lambda *args: calls.append("delete"))

    create = test_client.post(
        "/api/topic/create",
        json={
            "title": "A sufficiently long topic title",
            "content": "This is a sufficiently long topic body for testing.",
        },
    )
    edit = test_client.patch(
        "/api/topic/edit/5",
        json={"title": "A sufficiently long changed title"},
    )
    delete = test_client.delete("/api/topic/delete/5")

    assert create.status_code == 403
    assert edit.status_code == 403
    assert delete.status_code == 403
    assert calls == []
