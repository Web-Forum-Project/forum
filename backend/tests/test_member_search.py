"""Tests for the non-admin member lookup used by the private-topic invite flow."""
import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import CurrentUser, get_current_user
from backend.main import app
from backend.services import user_service

MEMBER = CurrentUser(2, "boris", "user", False)


@pytest.fixture
def api_client():
    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_user] = lambda: MEMBER
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def _rows():
    # Deliberately includes columns MemberResponse must never expose.
    return [
        {
            "id": 3,
            "username": "clara",
            "first_name": "Clara",
            "last_name": "Dimitrova",
            "email": "clara@example.com",
            "role": "admin",
            "is_blocked": True,
        }
    ]


def test_member_search_returns_only_public_fields(api_client, monkeypatch):
    monkeypatch.setattr(user_service, "read_one", lambda *_args: {"total": 1})
    monkeypatch.setattr(user_service, "read_query", lambda *_args: _rows())

    response = api_client.get("/api/users", params={"q": "cla"})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item == {"id": 3, "username": "clara", "first_name": "Clara", "last_name": "Dimitrova"}


def test_member_search_requires_authentication(api_client):
    app.dependency_overrides.pop(get_current_user)

    response = api_client.get("/api/users", params={"q": "cla"})

    assert response.status_code == 401


def test_member_search_bounds_page_size(api_client):
    response = api_client.get("/api/users", params={"q": "cla", "page_size": 26})

    assert response.status_code == 422


def test_member_search_rejects_blank_query(api_client):
    response = api_client.get("/api/users", params={"q": ""})

    assert response.status_code == 422


def test_search_members_builds_bound_filters_and_never_selects_email(monkeypatch):
    captured = {}

    def fake_read_one(sql, params):
        captured["count"] = (sql, params)
        return {"total": 0}

    def fake_read_query(sql, params):
        captured["list"] = (sql, params)
        return []

    monkeypatch.setattr(user_service, "read_one", fake_read_one)
    monkeypatch.setattr(user_service, "read_query", fake_read_query)

    user_service.search_members("42", page=2, page_size=5)

    assert captured["count"][1] == ("42", "42", "42", "42", "42")
    assert captured["list"][1] == ("42", "42", "42", "42", "42", 5, 5)
    assert captured["list"][0].startswith("SELECT id, username, first_name, last_name FROM users")
    assert user_service._MEMBER_COLUMNS == "id, username, first_name, last_name"
