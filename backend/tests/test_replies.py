"""Tests for replies.

These tests never use the real database. Instead, we replace the functions
that talk to the database with small fake functions (using monkeypatch).
Admin edit/delete rules are tested in test_user_api.py.
"""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.core.dependencies import CurrentUser, get_current_user, get_optional_user
from backend.main import app
from backend.models.reply import ReplyCreate, VoteCreate
from backend.services import reply_service, topic_service

USER = CurrentUser(2, "boris", "user", False)
OTHER_USER = CurrentUser(3, "maria", "user", False)
BLOCKED_USER = CurrentUser(6, "spammer", "user", True)


@pytest.fixture
def api_client():
    """A test client. Change identity["user"] to choose who is logged in."""
    original_overrides = app.dependency_overrides.copy()
    identity = {"user": USER}
    # Endpoints that need a login use get_current_user.
    # Endpoints that anyone can read use get_optional_user. We replace both.
    app.dependency_overrides[get_current_user] = lambda: identity["user"]
    app.dependency_overrides[get_optional_user] = lambda: identity["user"]
    try:
        with TestClient(app) as client:
            yield client, identity
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def make_topic(is_locked=False, is_private=False):
    return {"id": 5, "author_id": 2, "is_locked": is_locked, "is_private": is_private}


def make_reply(author_id=2, content="A reply"):
    return {
        "id": 8,
        "topic_id": 5,
        "author_id": author_id,
        "content": content,
        "created_at": datetime(2026, 1, 1),
        "upvote": 0,
        "downvote": 0,
    }


def make_page(items, total=None, page=1, page_size=20):
    return {"items": items, "total": len(items) if total is None else total,
            "page": page, "page_size": page_size}


def test_reply_content_must_have_at_least_two_characters():
    with pytest.raises(ValidationError):
        ReplyCreate(content="x")


def test_reply_content_cannot_be_longer_than_8192_characters():
    with pytest.raises(ValidationError):
        ReplyCreate(content="x" * 8193)


def test_vote_must_be_1_or_minus_1():
    assert VoteCreate(vote=1).vote == 1
    assert VoteCreate(vote=-1).vote == -1
    with pytest.raises(ValidationError):
        VoteCreate(vote=5)


def test_create_reply_returns_the_new_id(monkeypatch):
    def fake_insert_query(sql, params):
        return 11

    monkeypatch.setattr(reply_service, "insert_query", fake_insert_query)

    assert reply_service.create(5, 2, "Hello there") == 11


def test_delete_returns_false_when_nothing_was_deleted(monkeypatch):
    def fake_update_query(sql, params):
        return 0

    monkeypatch.setattr(reply_service, "update_query", fake_update_query)

    assert reply_service.delete(99) is False


def test_list_replies_of_a_topic(api_client, monkeypatch):
    client, _identity = api_client
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "get_by_topic", lambda topic_id, page, page_size: make_page([make_reply()]))

    response = client.get("/api/topics/5/replies")

    assert response.status_code == 200
    assert response.json()["items"][0]["content"] == "A reply"


def test_replies_of_a_missing_topic_return_404(api_client, monkeypatch):
    client, _identity = api_client
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: None)

    response = client.get("/api/topics/404/replies")

    assert response.status_code == 404


def test_outsider_cannot_see_replies_of_a_private_topic(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic(is_private=True))
    monkeypatch.setattr(topic_service, "is_accepted_member", lambda topic_id, user_id: False)

    response = client.get("/api/topics/5/replies")

    assert response.status_code == 404


def test_member_can_see_replies_of_a_private_topic(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic(is_private=True))
    monkeypatch.setattr(topic_service, "is_accepted_member", lambda topic_id, user_id: True)
    monkeypatch.setattr(reply_service, "get_by_topic", lambda topic_id, page, page_size: make_page([make_reply()]))

    response = client.get("/api/topics/5/replies")

    assert response.status_code == 200


def test_user_can_create_a_reply(api_client, monkeypatch):
    client, _identity = api_client
    created = []

    def fake_create(topic_id, author_id, content):
        created.append((topic_id, author_id, content))
        return 8

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "create", fake_create)
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: make_reply(content="Hello there"))

    response = client.post("/api/topics/5/replies", json={"content": "Hello there"})

    assert response.status_code == 201
    assert response.json()["content"] == "Hello there"
    assert created == [(5, USER.id, "Hello there")]


def test_reply_that_is_too_short_returns_422(api_client):
    client, _identity = api_client

    response = client.post("/api/topics/5/replies", json={"content": "x"})

    assert response.status_code == 422


def test_cannot_reply_to_a_locked_topic(api_client, monkeypatch):
    client, _identity = api_client
    created = []

    def fake_create(topic_id, author_id, content):
        created.append(topic_id)
        return 8

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic(is_locked=True))
    monkeypatch.setattr(reply_service, "create", fake_create)

    response = client.post("/api/topics/5/replies", json={"content": "Hello"})

    assert response.status_code == 403
    assert response.json()["code"] == "topic_locked"
    assert created == []


def test_blocked_user_cannot_reply(api_client):
    client, identity = api_client
    identity["user"] = BLOCKED_USER

    response = client.post("/api/topics/5/replies", json={"content": "Hello"})

    assert response.status_code == 403
    assert response.json()["code"] == "account_blocked"


def test_not_logged_in_user_cannot_reply(api_client):
    client, _identity = api_client
    app.dependency_overrides.pop(get_current_user)  # use the real login check

    response = client.post("/api/topics/5/replies", json={"content": "Hello"})

    assert response.status_code == 401


def test_author_can_edit_their_reply(api_client, monkeypatch):
    client, _identity = api_client
    reply = make_reply(author_id=USER.id, content="Original")

    def fake_update(reply_id, content):
        reply["content"] = content

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: reply)
    monkeypatch.setattr(reply_service, "update", fake_update)

    response = client.put("/api/replies/8", json={"content": "Edited"})

    assert response.status_code == 200
    assert response.json()["content"] == "Edited"


def test_user_cannot_edit_someone_elses_reply(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    updated = []

    def fake_update(reply_id, content):
        updated.append(reply_id)

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: make_reply(author_id=USER.id))
    monkeypatch.setattr(reply_service, "update", fake_update)

    response = client.put("/api/replies/8", json={"content": "Hijacked"})

    assert response.status_code == 403
    assert response.json()["code"] == "not_reply_author"
    assert updated == []


def test_user_cannot_delete_someone_elses_reply(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    deleted = []

    def fake_delete(reply_id):
        deleted.append(reply_id)

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: make_reply(author_id=USER.id))
    monkeypatch.setattr(reply_service, "delete", fake_delete)

    response = client.delete("/api/replies/8")

    assert response.status_code == 403
    assert response.json()["code"] == "not_reply_author"
    assert deleted == []


def test_user_can_vote_on_someone_elses_reply(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    votes = []

    def fake_vote(reply_id, user_id, value):
        votes.append((reply_id, user_id, value))

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: make_reply(author_id=USER.id))
    monkeypatch.setattr(reply_service, "vote", fake_vote)

    response = client.put("/api/replies/8/vote", json={"vote": 1})

    assert response.status_code == 200
    assert votes == [(8, OTHER_USER.id, 1)]


def test_user_cannot_vote_on_their_own_reply(api_client, monkeypatch):
    client, _identity = api_client
    votes = []

    def fake_vote(reply_id, user_id, value):
        votes.append((reply_id, user_id, value))

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: make_reply(author_id=USER.id))
    monkeypatch.setattr(reply_service, "vote", fake_vote)

    response = client.put("/api/replies/8/vote", json={"vote": 1})

    assert response.status_code == 403
    assert response.json()["code"] == "own_reply_vote"
    assert votes == []


def test_removing_a_vote_that_does_not_exist_returns_404(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: make_reply(author_id=USER.id))
    monkeypatch.setattr(reply_service, "remove_vote", lambda reply_id, user_id: False)

    response = client.delete("/api/replies/8/vote")

    assert response.status_code == 404
    assert response.json()["code"] == "vote_not_found"


def test_list_replies_passes_the_page_to_the_service(api_client, monkeypatch):
    client, _identity = api_client
    asked = []

    def fake_get_by_topic(topic_id, page, page_size):
        asked.append((topic_id, page, page_size))
        return make_page([make_reply()], total=31, page=page, page_size=page_size)

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())
    monkeypatch.setattr(reply_service, "get_by_topic", fake_get_by_topic)

    response = client.get("/api/topics/5/replies?page=2&page_size=15")

    assert response.status_code == 200
    assert asked == [(5, 2, 15)]
    assert response.json()["total"] == 31
    assert response.json()["page"] == 2


def test_list_replies_rejects_a_page_size_over_the_limit(api_client, monkeypatch):
    client, _identity = api_client
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())

    response = client.get("/api/topics/5/replies?page_size=101")

    assert response.status_code == 422


def test_list_replies_rejects_page_zero(api_client, monkeypatch):
    client, _identity = api_client
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic())

    response = client.get("/api/topics/5/replies?page=0")

    assert response.status_code == 422


def test_top_voted_users_are_listed(api_client, monkeypatch):
    client, _identity = api_client
    rows = [
        {"user_id": 2, "username": "boris", "upvotes": 6, "downvotes": 2, "ratio": 3.0},
        {"user_id": 3, "username": "maria", "upvotes": 2, "downvotes": 0, "ratio": 2.0},
    ]
    monkeypatch.setattr(reply_service, "top_users_by_vote_ratio", lambda: rows)

    response = client.get("/api/users/top-voted")

    assert response.status_code == 200
    assert [user["username"] for user in response.json()] == ["boris", "maria"]
    assert response.json()[0]["ratio"] == 3.0
