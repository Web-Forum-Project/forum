from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import CurrentUser, get_current_user, get_optional_user
from backend.core.exceptions import NotFoundError
from backend.main import app
from backend.services import reply_service, topic_service, user_service

USER = CurrentUser(2, "boris", "user", False)
OTHER_USER = CurrentUser(3, "maria", "user", False)
ADMIN = CurrentUser(1, "anna", "admin", False)
BLOCKED_USER = CurrentUser(6, "spammer", "user", True)


@pytest.fixture
def api_client():
    original_overrides = app.dependency_overrides.copy()
    identity = {"user": USER}
    app.dependency_overrides[get_current_user] = lambda: identity["user"]
    app.dependency_overrides[get_optional_user] = lambda: identity["user"]
    try:
        with TestClient(app) as client:
            yield client, identity
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def _topic(is_private=False):
    return {"id": 5, "author_id": USER.id, "is_locked": False, "is_private": is_private}


def _reply(author_id=USER.id, topic_id=5, upvote=0, downvote=0):
    return {
        "id": 8,
        "topic_id": topic_id,
        "author_id": author_id,
        "author_username": "boris",
        "content": "A reply",
        "created_at": datetime(2026, 1, 1),
        "upvote": upvote,
        "downvote": downvote,
    }


def _page(items, total=None, page=1, page_size=20):
    return {"items": items, "total": len(items) if total is None else total, "page": page, "page_size": page_size}


def test_anyone_can_read_replies(api_client, monkeypatch):
    client, _identity = api_client
    app.dependency_overrides.pop(get_optional_user)
    pages = []
    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: _topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda _reply_id: _reply(upvote=3, downvote=1))
    monkeypatch.setattr(
        reply_service,
        "get_by_topic",
        lambda topic_id, page, page_size: pages.append((page, page_size)) or _page([_reply(upvote=3, downvote=1)]),
    )

    listed = client.get("/api/topics/5/replies").json()
    assert (listed["total"], listed["items"][0]["upvote"], listed["items"][0]["downvote"]) == (1, 3, 1)
    assert client.get("/api/replies/8").json()["content"] == "A reply"
    assert pages == [(1, reply_service.DEFAULT_PAGE_SIZE)]


def test_missing_or_hidden_replies_return_404(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: _topic(is_private=True))
    monkeypatch.setattr(topic_service, "is_accepted_member", lambda *_args: False)
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: _reply() if reply_id == 8 else None)
    created = []
    monkeypatch.setattr(reply_service, "create", lambda *args: created.append(args) or 8)

    for method, path, body in (
        ("get", "/api/replies/404", None),
        ("get", "/api/replies/8", None),
        ("put", "/api/replies/404", {"content": "Edited"}),
        ("delete", "/api/replies/404", None),
        ("put", "/api/replies/404/vote", {"vote": 1}),
        ("put", "/api/replies/8/vote", {"vote": 1}),
        ("post", "/api/topics/5/replies", {"content": "Hello"}),
    ):
        kwargs = {"json": body} if body is not None else {}
        assert getattr(client, method)(path, **kwargs).status_code == 404, (method, path)
    assert created == []

    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: None)
    assert client.post("/api/topics/404/replies", json={"content": "Hello"}).status_code == 404


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/topics/5/replies", {"content": "x" * 8193}),
        ("post", "/api/topics/5/replies", {}),
        ("put", "/api/replies/8", {"content": "x"}),
        ("put", "/api/replies/8/vote", {"vote": 0}),
        ("put", "/api/topics/5/best-reply", {"reply_id": 0}),
        ("get", "/api/topics/5/replies?page=0", None),
        ("get", "/api/users/2/replies?page_size=101", None),
    ],
)
def test_invalid_input_returns_422(api_client, method, path, body):
    client, _identity = api_client
    kwargs = {"json": body} if body is not None else {}
    assert getattr(client, method)(path, **kwargs).status_code == 422


def test_write_routes_need_an_active_login(api_client):
    client, identity = api_client
    requests = (
        ("put", "/api/replies/8", {"content": "Edited"}),
        ("put", "/api/replies/8/vote", {"vote": 1}),
        ("put", "/api/topics/5/best-reply", {"reply_id": 8}),
    )

    identity["user"] = BLOCKED_USER
    for method, path, body in requests:
        response = getattr(client, method)(path, json=body)
        assert response.status_code == 403
        assert response.json()["code"] == "account_blocked"

    app.dependency_overrides.pop(get_current_user)
    for method, path, body in requests:
        assert getattr(client, method)(path, json=body).status_code == 401
    assert client.delete("/api/replies/8").status_code == 401
    assert client.get("/api/users/2/replies").status_code == 401


def test_reply_author_routes(api_client, monkeypatch):
    client, identity = api_client
    deleted, votes, removed = [], [], []
    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: _topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda _reply_id: _reply(downvote=len(votes)))
    monkeypatch.setattr(reply_service, "delete", lambda reply_id: deleted.append(reply_id) or True)
    monkeypatch.setattr(reply_service, "vote", lambda *args: votes.append(args))
    monkeypatch.setattr(reply_service, "remove_vote", lambda *args: removed.append(args) or True)

    assert client.delete("/api/replies/8").status_code == 204

    identity["user"] = OTHER_USER
    response = client.put("/api/replies/8/vote", json={"vote": -1})
    assert response.status_code == 200
    assert response.json()["downvote"] == 1
    assert client.delete("/api/replies/8/vote").status_code == 204

    assert deleted == [8]
    assert votes == [(8, OTHER_USER.id, -1)]
    assert removed == [(8, OTHER_USER.id)]


def test_topic_author_can_choose_and_clear_the_best_reply(api_client, monkeypatch):
    client, _identity = api_client
    saved = []
    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: _topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda _reply_id: _reply(author_id=OTHER_USER.id))
    monkeypatch.setattr(reply_service, "set_best_reply", lambda *args: saved.append(args))

    response = client.put("/api/topics/5/best-reply", json={"reply_id": 8})
    assert response.status_code == 200
    assert response.json() == {"topic_id": 5, "best_reply_id": 8}
    assert client.delete("/api/topics/5/best-reply").status_code == 204
    assert saved == [(5, 8), (5, None)]


@pytest.mark.parametrize("user", [OTHER_USER, ADMIN])
def test_only_the_topic_author_chooses_the_best_reply(api_client, monkeypatch, user):
    client, identity = api_client
    identity["user"] = user
    saved = []
    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: _topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda _reply_id: _reply())
    monkeypatch.setattr(reply_service, "set_best_reply", lambda *args: saved.append(args))

    for response in (
        client.put("/api/topics/5/best-reply", json={"reply_id": 8}),
        client.delete("/api/topics/5/best-reply"),
    ):
        assert response.status_code == 403
        assert response.json()["code"] == "not_topic_author"
    assert saved == []


def test_best_reply_must_exist_in_the_topic(api_client, monkeypatch):
    client, _identity = api_client
    saved = []
    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: _topic())
    monkeypatch.setattr(reply_service, "get_by_id", lambda reply_id: _reply(topic_id=99) if reply_id == 8 else None)
    monkeypatch.setattr(reply_service, "set_best_reply", lambda *args: saved.append(args))

    response = client.put("/api/topics/5/best-reply", json={"reply_id": 8})
    assert response.status_code == 400
    assert response.json()["code"] == "reply_not_in_topic"
    assert client.put("/api/topics/5/best-reply", json={"reply_id": 404}).status_code == 404
    assert saved == []


def test_reply_lists_of_users(api_client, monkeypatch):
    client, identity = api_client
    calls = []
    monkeypatch.setattr(user_service, "get_user_by_id", lambda user_id: {"id": user_id})
    monkeypatch.setattr(
        reply_service,
        "get_by_author",
        lambda author_id: calls.append(("mine", author_id)) or [_reply()],
    )
    monkeypatch.setattr(
        reply_service,
        "get_visible_by_author",
        lambda *args, **kwargs: calls.append(("visible", args[0], *kwargs.values())) or _page([_reply()]),
    )

    assert client.get("/api/users/me/replies").json()[0]["content"] == "A reply"
    identity["user"] = OTHER_USER
    assert client.get("/api/users/2/replies").json()["items"][0]["content"] == "A reply"
    identity["user"] = ADMIN
    assert client.get("/api/users/2/replies").status_code == 200

    assert calls == [
        ("mine", USER.id),
        ("visible", 2, OTHER_USER.id, False, 1, reply_service.DEFAULT_PAGE_SIZE),
        ("visible", 2, ADMIN.id, True, 1, reply_service.DEFAULT_PAGE_SIZE),
    ]

    def missing_user(_user_id):
        raise NotFoundError("User not found", code="user_not_found")

    monkeypatch.setattr(user_service, "get_user_by_id", missing_user)
    assert client.get("/api/users/404/replies").status_code == 404


def test_top_voted_users_are_public(api_client, monkeypatch):
    client, _identity = api_client
    app.dependency_overrides.pop(get_current_user)
    rows = {"value": []}
    monkeypatch.setattr(reply_service, "top_users_by_vote_ratio", lambda: rows["value"])

    assert client.get("/api/users/top-voted").json() == []
    rows["value"] = [{"user_id": 2, "username": "boris", "upvotes": 5, "downvotes": 0, "ratio": 5.0}]
    assert client.get("/api/users/top-voted").json()[0]["username"] == "boris"
