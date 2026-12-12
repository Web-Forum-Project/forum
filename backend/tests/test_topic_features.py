"""Tests for topic visibility, ownership, anonymity, and private invitations.

Run from the forum directory:
    pytest backend/tests/test_topic_features.py -q

These tests mock the database layer; they do not require a running MariaDB server.
"""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import CurrentUser, get_current_user, get_optional_user
from backend.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from backend.main import app
from backend.routers import topic_router as topic_router_module
from backend.models.topic import TopicUpdate
from backend.services import tag_service, topic_service


@pytest.fixture(autouse=True)
def stub_tag_lookup(monkeypatch):
    """These tests mock SQL, so the tag join must not reach a real database."""
    monkeypatch.setattr(tag_service, "get_tag_names_for_topics", lambda _ids: {})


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
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)

    topic_service.reject_invitation(5, OTHER)

    assert calls[0][1] == (5, OTHER.id)
    assert calls[0][0].startswith("DELETE FROM topic_members")
    assert "status = 'invited'" in calls[0][0]


def test_reject_without_invitation_returns_404(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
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


# ---- Viewer-aware anonymity redaction ----

def test_anonymous_author_id_is_kept_for_the_author_and_admins():
    row = {**topic_row(is_anonymous=True), "author_username": "author", "author_id": AUTHOR.id}

    assert topic_service.prepare_topic_response(row, AUTHOR)["author_id"] == AUTHOR.id
    assert topic_service.prepare_topic_response(row, ADMIN)["author_id"] == AUTHOR.id
    assert topic_service.prepare_topic_response(row, OTHER)["author_id"] is None
    assert topic_service.prepare_topic_response(row, None)["author_id"] is None
    # The username must not survive redaction, or the identity leaks anyway.
    assert topic_service.prepare_topic_response(row, OTHER)["author_username"] is None
    assert topic_service.prepare_topic_response(row, None)["author_username"] is None
    assert topic_service.prepare_topic_response(row, AUTHOR)["author_username"] == "author"


def test_topic_list_exposes_author_username(monkeypatch):
    row = topic_row()
    row["author_username"] = "nikola"
    monkeypatch.setattr(topic_service, "read_query", lambda *_args, **_kwargs: [row])

    topics = topic_service.get_all_topics(OTHER)

    assert topics[0]["author_username"] == "nikola"


def test_topic_list_attaches_tag_names(monkeypatch):
    monkeypatch.setattr(topic_service, "read_query", lambda *_args, **_kwargs: [topic_row()])
    monkeypatch.setattr(
        tag_service,
        "get_tag_names_for_topics",
        lambda ids: {topic_id: ["python", "sql"] for topic_id in ids},
    )

    topics = topic_service.get_all_topics(OTHER)

    assert topics[0]["tags"] == ["python", "sql"]


def test_topic_without_tags_gets_an_empty_list(monkeypatch):
    monkeypatch.setattr(topic_service, "read_query", lambda *_args, **_kwargs: [topic_row()])

    topics = topic_service.get_all_topics(OTHER)

    assert topics[0]["tags"] == []


def test_anonymous_topic_list_keeps_author_id_for_the_author(monkeypatch):
    monkeypatch.setattr(
        topic_service,
        "read_query",
        lambda *_args, **_kwargs: [topic_row(is_anonymous=True)],
    )

    own = topic_service.get_all_topics(AUTHOR)
    other = topic_service.get_all_topics(OTHER)

    assert own[0]["author_id"] == AUTHOR.id
    assert other[0]["author_id"] is None


def test_anonymous_topic_detail_keeps_author_id_for_the_author(client, monkeypatch):
    test_client, _identity = client
    monkeypatch.setattr(topic_router_module, "get_visible_or_404", lambda *_: topic_row(is_anonymous=True))
    app.dependency_overrides[get_optional_user] = lambda: AUTHOR
    try:
        response = test_client.get("/api/topic/5")
    finally:
        app.dependency_overrides.pop(get_optional_user, None)

    assert response.status_code == 200
    assert response.json()["author_id"] == AUTHOR.id


# ---- Membership and invitation listings ----

def test_list_members_requires_topic_visibility(monkeypatch):
    def deny(*_args):
        raise NotFoundError("Topic not found")

    monkeypatch.setattr(topic_service, "get_visible_or_404", deny)

    with pytest.raises(NotFoundError):
        topic_service.list_members(5, OTHER)


def test_list_members_returns_roster(monkeypatch):
    captured = {}
    monkeypatch.setattr(topic_service, "get_visible_or_404", lambda *_args: topic_row(is_private=True))

    def fake_read_query(sql, params):
        captured["params"] = params
        return [{"user_id": 40, "username": "dana", "status": "accepted"}]

    monkeypatch.setattr(topic_service, "read_query", fake_read_query)

    members = topic_service.list_members(5, AUTHOR)

    assert members == [{"user_id": 40, "username": "dana", "status": "accepted"}]
    assert captured["params"] == (5,)


def test_list_invitations_returns_pending_topics(monkeypatch):
    captured = {}

    def fake_read_query(sql, params):
        captured["params"] = params
        return [{"topic_id": 5, "title": "Private study group"}]

    monkeypatch.setattr(topic_service, "read_query", fake_read_query)

    invitations = topic_service.list_invitations(OTHER)

    assert invitations == [{"topic_id": 5, "title": "Private study group"}]
    assert captured["params"] == (OTHER.id,)


def test_revoke_invitation_is_author_only(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))

    with pytest.raises(AuthorizationError):
        topic_service.revoke_invitation(5, 40, OTHER)


def test_revoke_invitation_deletes_pending_row(monkeypatch):
    calls = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)

    topic_service.revoke_invitation(5, 40, AUTHOR)

    assert calls[0][1] == (5, 40)
    assert "status = 'invited'" in calls[0][0]


def test_revoke_missing_invitation_returns_404(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(is_private=True))
    monkeypatch.setattr(topic_service, "update_query", lambda *_: 0)

    with pytest.raises(NotFoundError):
        topic_service.revoke_invitation(5, 40, AUTHOR)


# ---- New router endpoints ----

def test_invitations_route_is_not_shadowed_by_topic_id(client, monkeypatch):
    test_client, _identity = client
    monkeypatch.setattr(
        topic_router_module,
        "list_invitations",
        lambda _user: [{"topic_id": 5, "title": "Private study group"}],
    )

    response = test_client.get("/api/topic/invitations")

    assert response.status_code == 200
    assert response.json() == [{"topic_id": 5, "title": "Private study group"}]


def test_members_route_returns_roster(client, monkeypatch):
    test_client, identity = client
    identity["user"] = AUTHOR
    monkeypatch.setattr(
        topic_router_module,
        "list_members",
        lambda topic_id, user: [{"user_id": 40, "username": "dana", "status": "invited"}],
    )

    response = test_client.get("/api/topic/5/members")

    assert response.status_code == 200
    assert response.json() == [{"user_id": 40, "username": "dana", "status": "invited"}]


def test_revoke_route_refuses_non_author(client, monkeypatch):
    test_client, identity = client
    identity["user"] = OTHER

    def deny(*_args):
        raise AuthorizationError("You cannot revoke invitations")

    monkeypatch.setattr(topic_router_module, "revoke_invitation", deny)

    response = test_client.delete("/api/topic/5/invitations/40")

    assert response.status_code == 403
