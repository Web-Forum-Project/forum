from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.core.dependencies import CurrentUser, get_current_user
from backend.core.exceptions import AuthorizationError, BadRequestError, ConflictError, NotFoundError
from backend.main import app
from backend.models.topic import TopicUpdate
from backend.routers import topic_router
from backend.services import tag_service, topic_service

AUTHOR = CurrentUser(10, "author", "user", False)
OTHER = CurrentUser(20, "other", "user", False)
ADMIN = CurrentUser(1, "admin", "admin", False)


def topic_row(**overrides):
    row = {
        "id": 5,
        "author_id": AUTHOR.id,
        "author_username": "author",
        "title": "A sufficiently long topic title",
        "content": "A sufficiently long topic body for test coverage.",
        "is_locked": False,
        "best_reply_id": None,
        "reply_count": 2,
        "is_private": True,
        "is_anonymous": False,
        "created_at": datetime(2026, 12, 1),
    }
    row.update(overrides)
    return row


@pytest.fixture(autouse=True)
def stub_tags(monkeypatch):
    monkeypatch.setattr(tag_service, "get_tag_names_for_topics", lambda ids: {i: [] for i in ids})


@pytest.fixture
def api_client():
    old = app.dependency_overrides.copy()
    identity = {"user": AUTHOR}
    app.dependency_overrides[get_current_user] = lambda: identity["user"]
    try:
        with TestClient(app) as client:
            yield client, identity
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(old)


# M1 — admin-only lock/unlock and rejection of ignored update fields

def test_topic_update_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        TopicUpdate.model_validate({"is_locked": True})


def test_edit_route_returns_422_for_unknown_field(api_client):
    client, _identity = api_client
    response = client.patch("/api/topic/edit/5", json={"is_locked": True})
    assert response.status_code == 422


def test_admin_can_lock_topic(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = ADMIN
    calls = []
    monkeypatch.setattr(
        topic_router,
        "set_topic_lock",
        lambda topic_id, locked, user: calls.append((topic_id, locked, user)) or topic_row(is_locked=locked),
    )

    response = client.patch("/api/topic/5/lock", json={"is_locked": True})

    assert response.status_code == 200
    assert response.json()["is_locked"] is True
    assert calls == [(5, True, ADMIN)]


def test_non_admin_cannot_lock_topic(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = AUTHOR
    calls = []
    monkeypatch.setattr(topic_router, "set_topic_lock", lambda *args: calls.append(args))

    response = client.patch("/api/topic/5/lock", json={"is_locked": True})

    assert response.status_code == 403
    assert calls == []


def test_lock_service_updates_database_and_returns_topic(monkeypatch):
    calls = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)
    monkeypatch.setattr(topic_service, "get_by_id", lambda _id: topic_row(is_locked=True))

    result = topic_service.set_topic_lock(5, True, ADMIN)

    assert result["is_locked"] is True
    assert calls[0][1] == (True, 5)


# M2 — best reply selection, validation and clearing

def test_best_reply_can_be_selected_for_same_topic(monkeypatch):
    calls = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    monkeypatch.setattr(topic_service, "read_one", lambda *_: {"id": 88})
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)
    monkeypatch.setattr(topic_service, "get_by_id", lambda _id: topic_row(best_reply_id=88))

    result = topic_service.topic_edit(5, TopicUpdate(best_reply_id=88), AUTHOR)

    assert result["best_reply_id"] == 88
    assert calls[0][1] == (88, 5)


def test_best_reply_from_another_topic_is_rejected(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    monkeypatch.setattr(topic_service, "read_one", lambda *_: None)

    with pytest.raises(BadRequestError) as exc:
        topic_service.topic_edit(5, TopicUpdate(best_reply_id=99), AUTHOR)

    assert exc.value.code == "invalid_best_reply"


def test_best_reply_can_be_cleared_with_explicit_null(monkeypatch):
    calls = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row(best_reply_id=88))
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)
    monkeypatch.setattr(topic_service, "get_by_id", lambda _id: topic_row(best_reply_id=None))

    result = topic_service.topic_edit(5, TopicUpdate(best_reply_id=None), AUTHOR)

    assert result["best_reply_id"] is None
    assert "best_reply_id = ?" in calls[0][0]
    assert calls[0][1] == (None, 5)


def test_only_topic_author_or_admin_can_set_best_reply(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    with pytest.raises(AuthorizationError):
        topic_service.topic_edit(5, TopicUpdate(best_reply_id=None), OTHER)


# M4 and O1/O4a — title/content search, sorting, tag filter and database pagination

def test_paginated_search_query_filters_title_and_content_and_uses_limit(monkeypatch):
    sql_calls = []

    def fake_read_one(sql, params):
        sql_calls.append((sql, params))
        return {"total": 17}

    def fake_read_query(sql, params):
        sql_calls.append((sql, params))
        return [topic_row()]

    monkeypatch.setattr(topic_service, "read_one", fake_read_one)
    monkeypatch.setattr(topic_service, "read_query", fake_read_query)

    page = topic_service.get_topic_page(
        OTHER, q="git", sort="replies", tag="python", page=2, page_size=5
    )

    count_sql, count_params = sql_calls[0]
    page_sql, page_params = sql_calls[1]
    assert "t.title LIKE ? ESCAPE" in count_sql
    assert "t.content LIKE ? ESCAPE" in count_sql
    assert "r.content" not in count_sql
    assert "JOIN tags tg" in count_sql
    assert "ORDER BY reply_count DESC" in page_sql
    assert "LIMIT ? OFFSET ?" in page_sql
    assert page_params[-2:] == (5, 5)
    assert count_params[-3:] == ("%git%", "%git%", "python")
    assert page["total"] == 17
    assert page["page"] == 2
    assert page["page_size"] == 5
    assert page["items"][0]["reply_count"] == 2


def test_newest_sort_is_the_default_sort_order(monkeypatch):
    captured = {}
    monkeypatch.setattr(topic_service, "read_one", lambda *_: {"total": 1})

    def fake_read_query(sql, _params):
        captured["sql"] = sql
        return [topic_row()]

    monkeypatch.setattr(topic_service, "read_query", fake_read_query)
    topic_service.get_topic_page(AUTHOR)

    assert "ORDER BY t.created_at DESC, t.id DESC" in captured["sql"]


def test_topic_feed_endpoint_passes_search_sort_and_paging_to_service(api_client, monkeypatch):
    client, _identity = api_client
    calls = []
    monkeypatch.setattr(
        topic_router,
        "get_topic_page",
        lambda user, **kwargs: calls.append((user, kwargs))
        or {"items": [], "total": 0, "page": kwargs["page"], "page_size": kwargs["page_size"]},
    )

    response = client.get("/api/topic?q=git&sort=replies&tag=python&page=3&page_size=7")

    assert response.status_code == 200
    assert calls[0][1] == {"q": "git", "sort": "replies", "tag": "python", "page": 3, "page_size": 7}


def test_topic_feed_rejects_invalid_sort_and_pagination(api_client):
    client, _identity = api_client
    assert client.get("/api/topic?sort=oldest").status_code == 422
    assert client.get("/api/topic?page=0").status_code == 422
    assert client.get("/api/topic?page_size=101").status_code == 422


def test_author_topics_query_returns_only_that_author_including_private(monkeypatch):
    captured = {}

    def fake_read_query(sql, params):
        captured["sql"] = sql
        captured["params"] = params
        return [topic_row()]

    monkeypatch.setattr(topic_service, "read_query", fake_read_query)

    result = topic_service.get_topics_by_author(AUTHOR.id)

    assert "t.author_id = ?" in captured["sql"]
    assert captured["params"][-1] == AUTHOR.id
    assert result[0]["author_id"] == AUTHOR.id


# S1 and S2 — owner/admin removes accepted member; member can leave

def test_owner_can_remove_an_accepted_member(monkeypatch):
    calls = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)

    topic_service.remove_member(5, 40, AUTHOR)

    assert calls[0][1] == (5, 40)
    assert "status = 'accepted'" in calls[0][0]


def test_non_owner_cannot_remove_an_accepted_member(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    with pytest.raises(AuthorizationError):
        topic_service.remove_member(5, 40, OTHER)


def test_remove_member_returns_404_for_non_member(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    monkeypatch.setattr(topic_service, "update_query", lambda *_: 0)
    with pytest.raises(NotFoundError):
        topic_service.remove_member(5, 40, AUTHOR)


def test_accepted_member_can_leave_topic(monkeypatch):
    calls = []
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    monkeypatch.setattr(topic_service, "update_query", lambda sql, params: calls.append((sql, params)) or 1)

    topic_service.leave_topic(5, OTHER)

    assert calls[0][1] == (5, OTHER.id)
    assert "status = 'accepted'" in calls[0][0]


def test_topic_author_cannot_leave_own_topic(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    with pytest.raises(ConflictError):
        topic_service.leave_topic(5, AUTHOR)


def test_leave_requires_an_accepted_membership(monkeypatch):
    monkeypatch.setattr(topic_service, "get_or_404", lambda _id: topic_row())
    monkeypatch.setattr(topic_service, "update_query", lambda *_: 0)
    with pytest.raises(NotFoundError):
        topic_service.leave_topic(5, OTHER)


def test_member_management_routes_are_wired(api_client, monkeypatch):
    client, _identity = api_client
    calls = []
    monkeypatch.setattr(topic_router, "remove_member", lambda *args: calls.append(("remove", args)))
    monkeypatch.setattr(topic_router, "leave_topic", lambda *args: calls.append(("leave", args)))

    remove_response = client.delete("/api/topic/5/members/40")
    leave_response = client.delete("/api/topic/5/members/me")

    assert remove_response.status_code == 204
    assert leave_response.status_code == 204
    assert [item[0] for item in calls] == ["remove", "leave"]


# S3a — public top-ten topic lists

def test_top_topics_service_builds_two_database_limited_lists(monkeypatch):
    calls = []

    def fake_fetch(user, *, sort, limit, **_kwargs):
        calls.append((sort, limit))
        return [{"id": i} for i in range(10)]

    monkeypatch.setattr(topic_service, "_fetch_topics", fake_fetch)

    result = topic_service.get_top_topics(OTHER)

    assert calls == [("replies", 10), ("newest", 10)]
    assert len(result["most_replied"]) == 10
    assert len(result["most_recent"]) == 10


def test_top_topics_route_is_not_shadowed_by_topic_id(api_client, monkeypatch):
    client, _identity = api_client
    monkeypatch.setattr(
        topic_router,
        "get_top_topics",
        lambda _user: {"most_replied": [], "most_recent": []},
    )

    response = client.get("/api/topic/top")

    assert response.status_code == 200
    assert response.json() == {"most_replied": [], "most_recent": []}


def test_topic_response_model_no_longer_exposes_replies_ids():
    from backend.models.topic import Topic

    assert "replies_ids" not in Topic.model_fields
    assert "reply_count" in Topic.model_fields

# A lock stops NEW replies. It must not stop authors from fixing or removing
# their own replies, nor admins from moderating a locked thread.
def _reply_row():
    return {
        "id": 8,
        "topic_id": 5,
        "author_id": AUTHOR.id,
        "content": "Original reply",
        "created_at": datetime(2026, 12, 1),
        "upvote": 0,
        "downvote": 0,
    }


def test_locked_topic_still_allows_deleting_a_reply(api_client, monkeypatch):
    from backend.services import reply_service

    client, identity = api_client
    identity["user"] = ADMIN
    monkeypatch.setattr(topic_service, "get_by_id", lambda _id: topic_row(is_locked=True))
    monkeypatch.setattr(reply_service, "get_by_id", lambda _id: _reply_row())
    deleted = []
    monkeypatch.setattr(reply_service, "delete", lambda reply_id: deleted.append(reply_id) or True)

    response = client.delete("/api/replies/8")

    assert response.status_code == 204
    assert deleted == [8]


def test_locked_topic_still_allows_editing_your_own_reply(api_client, monkeypatch):
    from backend.services import reply_service

    client, _identity = api_client
    monkeypatch.setattr(topic_service, "get_by_id", lambda _id: topic_row(is_locked=True))
    monkeypatch.setattr(reply_service, "get_by_id", lambda _id: _reply_row())
    updated = []
    monkeypatch.setattr(reply_service, "update", lambda reply_id, content: updated.append((reply_id, content)) or True)

    response = client.put("/api/replies/8", json={"content": "Corrected reply text"})

    assert response.status_code == 200
    assert updated == [(8, "Corrected reply text")]


def test_locked_topic_still_blocks_new_replies(api_client, monkeypatch):
    from backend.services import reply_service

    client, _identity = api_client
    monkeypatch.setattr(
        topic_service,
        "get_visible_or_404",
        lambda *_args: topic_row(is_locked=True),
    )
    created = []
    monkeypatch.setattr(reply_service, "create", lambda *args: created.append(args) or 1)

    response = client.post("/api/topics/5/replies", json={"content": "A brand new reply"})

    assert response.status_code == 403
    assert response.json()["code"] == "topic_locked"
    assert created == []
