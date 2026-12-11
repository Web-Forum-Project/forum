"""Tests for tags.

These tests never use the real database. Instead, we replace the functions
that talk to the database with small fake functions (using monkeypatch).
"""
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.core.dependencies import CurrentUser, get_current_user, get_optional_user
from backend.core.exceptions import BadRequestError, ConflictError
from backend.main import app
from backend.models.tag import TagCreate, TopicTagsUpdate
from backend.services import tag_service, topic_service

USER = CurrentUser(2, "boris", "user", False)
OTHER_USER = CurrentUser(3, "maria", "user", False)
ADMIN = CurrentUser(1, "anna", "admin", False)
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


def make_tag(tag_id, name, status="approved"):
    return {"id": tag_id, "name": name, "status": status, "requested_by": 1}


def make_topic(author_id=2, is_locked=False, is_private=False):
    return {"id": 5, "author_id": author_id, "is_locked": is_locked, "is_private": is_private}


def test_tag_name_is_trimmed_and_lowercased():
    tag = TagCreate(name="  Docker ")
    assert tag.name == "docker"


def test_tag_name_that_is_too_short_is_rejected():
    with pytest.raises(ValidationError):
        TagCreate(name="ab")


def test_tag_name_that_is_too_long_is_rejected():
    with pytest.raises(ValidationError):
        TagCreate(name="a" * 17)


def test_tag_name_with_a_space_is_rejected():
    with pytest.raises(ValidationError):
        TagCreate(name="web dev")


def test_duplicate_topic_tags_are_removed():
    body = TopicTagsUpdate(tags=["sql", "SQL", "git"])
    assert body.tags == ["sql", "git"]


def test_topic_needs_at_least_one_tag():
    with pytest.raises(ValidationError):
        TopicTagsUpdate(tags=[])


def test_topic_can_have_at_most_eight_tags():
    nine_tags = ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8", "tag9"]
    with pytest.raises(ValidationError):
        TopicTagsUpdate(tags=nine_tags)


def test_creating_a_tag_that_already_exists_fails(monkeypatch):
    def fake_get_by_name(name):
        return make_tag(1, "python")

    monkeypatch.setattr(tag_service, "get_by_name", fake_get_by_name)

    with pytest.raises(ConflictError):
        tag_service.create_tag("python", status="pending", requested_by=2)


def test_unknown_tag_names_are_rejected(monkeypatch):
    def fake_read_query(sql, params):
        # Only "python" exists and is approved.
        return [{"id": 1, "name": "python"}]

    monkeypatch.setattr(tag_service, "read_query", fake_read_query)

    with pytest.raises(BadRequestError):
        tag_service.resolve_tag_names(["python", "docker"])


def test_known_tag_names_are_turned_into_ids(monkeypatch):
    def fake_read_query(sql, params):
        return [{"id": 1, "name": "python"}, {"id": 3, "name": "git"}]

    monkeypatch.setattr(tag_service, "read_query", fake_read_query)

    assert tag_service.resolve_tag_names(["git", "python"]) == [3, 1]


def test_list_approved_tags(api_client, monkeypatch):
    client, _identity = api_client

    def fake_list_tags(status=None):
        return [make_tag(1, "python")]

    monkeypatch.setattr(tag_service, "list_tags", fake_list_tags)

    response = client.get("/api/tags")

    assert response.status_code == 200
    assert response.json()[0]["name"] == "python"


def test_user_can_request_a_new_tag(api_client, monkeypatch):
    client, _identity = api_client

    def fake_create_tag(name, status, requested_by):
        return {"id": 9, "name": name, "status": status, "requested_by": requested_by}

    monkeypatch.setattr(tag_service, "create_tag", fake_create_tag)

    response = client.post("/api/tags/requests", json={"name": "Docker"})

    assert response.status_code == 201
    assert response.json()["name"] == "docker"
    assert response.json()["status"] == "pending"
    assert response.json()["requested_by"] == USER.id


def test_requesting_a_tag_with_a_bad_name_returns_422(api_client):
    client, _identity = api_client

    response = client.post("/api/tags/requests", json={"name": "ab"})

    assert response.status_code == 422


def test_blocked_user_cannot_request_a_tag(api_client):
    client, identity = api_client
    identity["user"] = BLOCKED_USER

    response = client.post("/api/tags/requests", json={"name": "docker"})

    assert response.status_code == 403
    assert response.json()["code"] == "account_blocked"


def test_not_logged_in_user_cannot_request_a_tag(api_client):
    client, _identity = api_client
    app.dependency_overrides.pop(get_current_user)  # use the real login check

    response = client.post("/api/tags/requests", json={"name": "docker"})

    assert response.status_code == 401


def test_outsider_cannot_see_tags_of_a_private_topic(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic(is_private=True))
    monkeypatch.setattr(topic_service, "is_accepted_member", lambda topic_id, user_id: False)

    response = client.get("/api/topics/5/tags")

    assert response.status_code == 404


def test_author_can_replace_topic_tags(api_client, monkeypatch):
    client, _identity = api_client
    resolved_names = []
    saved = {}

    def fake_resolve_tag_names(names):
        resolved_names.append(names)
        return [1, 2]

    def fake_set_topic_tags(topic_id, tag_ids):
        saved[topic_id] = tag_ids

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic(author_id=USER.id))
    monkeypatch.setattr(tag_service, "resolve_tag_names", fake_resolve_tag_names)
    monkeypatch.setattr(tag_service, "set_topic_tags", fake_set_topic_tags)
    monkeypatch.setattr(tag_service, "get_topic_tags", lambda topic_id: [make_tag(1, "python")])

    response = client.put("/api/topics/5/tags", json={"tags": ["Python", "sql"]})

    assert response.status_code == 200
    assert resolved_names == [["python", "sql"]]
    assert saved == {5: [1, 2]}


def test_other_user_cannot_replace_topic_tags(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = OTHER_USER
    saved = {}

    def fake_set_topic_tags(topic_id, tag_ids):
        saved[topic_id] = tag_ids

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic(author_id=USER.id))
    monkeypatch.setattr(tag_service, "resolve_tag_names", lambda names: [1])
    monkeypatch.setattr(tag_service, "set_topic_tags", fake_set_topic_tags)

    response = client.put("/api/topics/5/tags", json={"tags": ["python"]})

    assert response.status_code == 403
    assert response.json()["code"] == "not_topic_author"
    assert saved == {}


def test_tags_of_a_locked_topic_cannot_change(api_client, monkeypatch):
    client, _identity = api_client
    saved = {}

    def fake_set_topic_tags(topic_id, tag_ids):
        saved[topic_id] = tag_ids

    monkeypatch.setattr(
        topic_service, "get_by_id", lambda topic_id: make_topic(author_id=USER.id, is_locked=True)
    )
    monkeypatch.setattr(tag_service, "resolve_tag_names", lambda names: [1])
    monkeypatch.setattr(tag_service, "set_topic_tags", fake_set_topic_tags)

    response = client.put("/api/topics/5/tags", json={"tags": ["python"]})

    assert response.status_code == 403
    assert response.json()["code"] == "topic_locked"
    assert saved == {}


def test_replacing_topic_tags_with_an_unknown_tag_returns_400(api_client, monkeypatch):
    client, _identity = api_client
    saved = {}

    def fake_read_query(sql, params):
        # Only "python" exists and is approved.
        return [{"id": 1, "name": "python"}]

    def fake_set_topic_tags(topic_id, tag_ids):
        saved[topic_id] = tag_ids

    monkeypatch.setattr(topic_service, "get_by_id", lambda topic_id: make_topic(author_id=USER.id))
    monkeypatch.setattr(tag_service, "read_query", fake_read_query)
    monkeypatch.setattr(tag_service, "set_topic_tags", fake_set_topic_tags)

    response = client.put("/api/topics/5/tags", json={"tags": ["python", "docker"]})

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_tags"
    assert saved == {}


def test_normal_user_cannot_list_all_tags_as_admin(api_client):
    client, _identity = api_client

    response = client.get("/api/admin/tags")

    assert response.status_code == 403
    assert response.json()["code"] == "admin_required"


def test_normal_user_cannot_create_a_tag_as_admin(api_client):
    client, _identity = api_client

    response = client.post("/api/admin/tags", json={"name": "docker"})

    assert response.status_code == 403
    assert response.json()["code"] == "admin_required"


def test_normal_user_cannot_approve_a_tag(api_client):
    client, _identity = api_client

    response = client.patch("/api/admin/tags/8", json={"status": "approved"})

    assert response.status_code == 403
    assert response.json()["code"] == "admin_required"


def test_normal_user_cannot_delete_a_tag(api_client):
    client, _identity = api_client

    response = client.delete("/api/admin/tags/8")

    assert response.status_code == 403
    assert response.json()["code"] == "admin_required"


def test_admin_can_create_an_approved_tag(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = ADMIN

    def fake_create_tag(name, status, requested_by):
        return {"id": 9, "name": name, "status": status, "requested_by": requested_by}

    monkeypatch.setattr(tag_service, "create_tag", fake_create_tag)

    response = client.post("/api/admin/tags", json={"name": "docker"})

    assert response.status_code == 201
    assert response.json()["status"] == "approved"


def test_admin_can_delete_a_tag(api_client, monkeypatch):
    client, identity = api_client
    identity["user"] = ADMIN
    deleted = []

    def fake_delete_tag(tag_id):
        deleted.append(tag_id)

    monkeypatch.setattr(tag_service, "delete_tag", fake_delete_tag)

    response = client.delete("/api/admin/tags/8")

    assert response.status_code == 204
    assert deleted == [8]
