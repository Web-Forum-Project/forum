from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import CurrentUser, get_current_user, get_optional_user
from backend.core.exceptions import ConflictError, NotFoundError
from backend.main import app
from backend.services import tag_service, topic_service

USER = CurrentUser(2, "boris", "user", False)
OTHER_USER = CurrentUser(3, "maria", "user", False)
ADMIN = CurrentUser(1, "anna", "admin", False)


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


def _log_out():
    app.dependency_overrides.pop(get_current_user)
    app.dependency_overrides.pop(get_optional_user)


def _tag(tag_id=1, name="python", status="approved"):
    return {"id": tag_id, "name": name, "status": status, "requested_by": 2}


def _topic(topic_id=5, day=1, is_private=False):
    return {
        "id": topic_id,
        "author_id": USER.id,
        "author_username": "boris",
        "title": "A topic title that is long enough",
        "content": "Some topic content that is long enough to pass.",
        "is_locked": False,
        "is_private": is_private,
        "is_anonymous": False,
        "best_reply_id": None,
        "created_at": datetime(2026, 1, day),
    }


def _raise(error):
    def fake(*_args, **_kwargs):
        raise error
    return fake


def test_public_tag_routes_work_without_logging_in(api_client, monkeypatch):
    client, _identity = api_client
    _log_out()
    statuses = []
    monkeypatch.setattr(tag_service, "list_tags", lambda status=None: statuses.append(status) or [_tag()])
    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: _topic())
    monkeypatch.setattr(tag_service, "get_topic_tags", lambda _topic_id: [_tag()])

    assert client.get("/api/tags").json()[0]["name"] == "python"
    assert client.get("/api/topics/5/tags").json()[0]["name"] == "python"
    assert statuses == ["approved"]
    assert client.post("/api/tags/requests", json={"name": "docker"}).status_code == 401
    assert client.put("/api/topics/5/tags", json={"tags": ["python"]}).status_code == 401


def test_topic_tags_follow_private_topic_access(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    members = {"accepted": False}
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: _topic(is_private=True) if topic_id == 5 else None)
    monkeypatch.setattr(topic_service, "is_accepted_member", lambda *_args: members["accepted"])
    monkeypatch.setattr(tag_service, "get_topic_tags", lambda _topic_id: [_tag()])

    assert client.get("/api/topics/404/tags").status_code == 404
    assert client.get("/api/topics/5/tags").status_code == 404
    members["accepted"] = True
    assert client.get("/api/topics/5/tags").status_code == 200


def test_tag_request_is_saved_as_pending_and_validated(api_client, monkeypatch):
    client, _identity = api_client
    created = []
    monkeypatch.setattr(
        tag_service,
        "create_tag",
        lambda name, status, requested_by: created.append((name, status, requested_by)) or _tag(9, name, status),
    )

    response = client.post("/api/tags/requests", json={"name": "  Docker "})
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    assert created == [("docker", "pending", USER.id)]

    assert client.post("/api/tags/requests", json={"name": "docker", "status": "approved"}).status_code == 422

    monkeypatch.setattr(tag_service, "create_tag", _raise(ConflictError("Already requested", code="tag_pending")))
    response = client.post("/api/tags/requests", json={"name": "docker"})
    assert response.status_code == 409
    assert response.json()["code"] == "tag_pending"


def test_admin_can_replace_tags_of_someone_elses_topic(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = ADMIN
    saved = {}
    monkeypatch.setattr(topic_service, "get_by_id", lambda _topic_id: _topic())
    monkeypatch.setattr(tag_service, "resolve_tag_names", lambda _names: [1])
    monkeypatch.setattr(tag_service, "set_topic_tags", lambda topic_id, tag_ids: saved.update({topic_id: tag_ids}))
    monkeypatch.setattr(tag_service, "get_topic_tags", lambda _topic_id: [_tag()])

    assert client.put("/api/topics/5/tags", json={"tags": ["python"]}).status_code == 200
    assert saved == {5: [1]}


@pytest.mark.parametrize("tags", [[], [f"tag{number}" for number in range(9)]])
def test_topic_needs_between_one_and_eight_tags(api_client, tags):
    client, _identity = api_client
    assert client.put("/api/topics/5/tags", json={"tags": tags}).status_code == 422


def test_topics_can_be_filtered_by_tags_newest_first(api_client, monkeypatch):
    client, _identity = api_client
    asked = []
    monkeypatch.setattr(tag_service, "get_topic_ids_with_all_tags", lambda names: asked.append(names) or {5, 6})
    monkeypatch.setattr(topic_service, "get_all_topics", lambda _user: [_topic(5, 1), _topic(6, 2), _topic(7, 3)])
    monkeypatch.setattr(tag_service, "get_tag_names_for_topics", lambda ids: {i: ["python", "sql"] for i in ids})

    response = client.get("/api/topics/tagged?tag=Python&tag=sql&tag=PYTHON")

    assert response.status_code == 200
    assert asked == [["python", "sql"]]
    assert [topic["id"] for topic in response.json()] == [6, 5]
    assert response.json()[0]["tags"] == ["python", "sql"]


def test_tag_filter_passes_the_visitor_to_the_visibility_check(api_client, monkeypatch):
    client, _identity = api_client
    _log_out()
    visitors = []
    monkeypatch.setattr(tag_service, "get_topic_ids_with_all_tags", lambda _names: {5})
    monkeypatch.setattr(topic_service, "get_all_topics", lambda user: visitors.append(user) or [])
    monkeypatch.setattr(tag_service, "get_tag_names_for_topics", lambda _ids: {})

    assert client.get("/api/topics/tagged?tag=python").json() == []
    assert visitors == [None]


@pytest.mark.parametrize("query", ["", "?tag=ab", "?" + "&".join(f"tag=tag{n}" for n in range(9))])
def test_bad_tag_filter_returns_400(api_client, query):
    client, _identity = api_client

    response = client.get(f"/api/topics/tagged{query}")

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_tag_filter"


def test_admin_tag_routes_are_admin_only(api_client):
    client, identity = api_client

    for blocked_admin in (USER, CurrentUser(7, "olga", "admin", True)):
        identity["user"] = blocked_admin
        expected = "admin_required" if blocked_admin is USER else "account_blocked"
        for response in (
            client.get("/api/admin/tags"),
            client.post("/api/admin/tags", json={"name": "docker"}),
            client.patch("/api/admin/tags/8", json={"status": "approved"}),
            client.delete("/api/admin/tags/8"),
        ):
            assert response.status_code == 403
            assert response.json()["code"] == expected


def test_admin_tag_management_routes(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = ADMIN
    statuses, created, updates, deleted = [], [], [], []
    monkeypatch.setattr(tag_service, "list_tags", lambda status=None: statuses.append(status) or [])
    monkeypatch.setattr(
        tag_service,
        "create_tag",
        lambda name, status, requested_by: created.append((name, status, requested_by)) or _tag(9, name, status),
    )
    monkeypatch.setattr(tag_service, "update_tag", lambda tag_id, changes: updates.append((tag_id, changes)) or _tag(tag_id))
    monkeypatch.setattr(tag_service, "delete_tag", lambda tag_id: deleted.append(tag_id))

    assert client.get("/api/admin/tags").status_code == 200
    assert client.get("/api/admin/tags?status=pending").status_code == 200
    assert client.get("/api/admin/tags?status=deleted").status_code == 422
    assert client.post("/api/admin/tags", json={"name": "Docker"}).json()["status"] == "approved"
    assert client.patch("/api/admin/tags/4", json={"status": "approved"}).status_code == 200
    assert client.patch("/api/admin/tags/4", json={"name": " GoLang "}).status_code == 200
    assert client.patch("/api/admin/tags/4", json={"status": "pending"}).status_code == 422
    assert client.delete("/api/admin/tags/4").status_code == 204
    assert statuses == [None, "pending"]
    assert created == [("docker", "approved", ADMIN.id)]
    assert updates == [(4, {"status": "approved"}), (4, {"name": "golang"})]
    assert deleted == [4]


@pytest.mark.parametrize(
    ("method", "path", "body", "fake_name", "error", "status", "code"),
    [
        ("post", "/api/admin/tags", {"name": "python"}, "create_tag",
         ConflictError("Tag already exists", code="tag_exists"), 409, "tag_exists"),
        ("patch", "/api/admin/tags/404", {"status": "approved"}, "update_tag",
         NotFoundError("Tag not found", code="tag_not_found"), 404, "tag_not_found"),
        ("patch", "/api/admin/tags/4", {"name": "python"}, "update_tag",
         ConflictError("Tag already exists", code="tag_exists"), 409, "tag_exists"),
    ],
)
def test_admin_tag_route_errors(api_client, monkeypatch, method, path, body, fake_name, error, status, code):
    client, identity = api_client
    identity["user"] = ADMIN
    monkeypatch.setattr(tag_service, fake_name, _raise(error))

    response = getattr(client, method)(path, json=body)

    assert response.status_code == status
    assert response.json()["code"] == code


def test_admin_service_errors_reach_the_client(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = ADMIN
    monkeypatch.setattr(tag_service, "get_or_404", lambda tag_id: _tag(tag_id))
    monkeypatch.setattr(tag_service, "count_topics_using", lambda _tag_id: 3)

    assert client.patch("/api/admin/tags/4", json={}).json()["code"] == "empty_update"
    assert client.delete("/api/admin/tags/4").json()["code"] == "tag_in_use"

    monkeypatch.setattr(tag_service, "get_or_404", _raise(NotFoundError("Tag not found", code="tag_not_found")))
    assert client.delete("/api/admin/tags/404").json()["code"] == "tag_not_found"
