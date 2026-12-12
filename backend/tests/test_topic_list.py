from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import CurrentUser, get_optional_user
from backend.main import app
from backend.services import tag_service, topic_service


@pytest.fixture(autouse=True)
def stub_tag_lookup(monkeypatch):
    """These tests mock SQL, so the tag join must not reach a real database."""
    monkeypatch.setattr(tag_service, "get_tag_names_for_topics", lambda _ids: {})


def _topic(topic_id: int, *, author_id: int = 1, is_private: bool = False) -> dict:
    return {
        "id": topic_id,
        "author_id": author_id,
        "title": f"Topic {topic_id}",
        "content": "x" * 32,
        "is_locked": False,
        "is_private": is_private,
        "is_anonymous": False,
        "best_reply_id": None,
        "created_at": datetime(2026, 1, 1),
    }


ROWS = [
    _topic(1),
    _topic(2, author_id=2, is_private=True),
]


@pytest.fixture
def topics(monkeypatch):
    def fake_read_query(sql, params=()):
        # Emulate the database WHERE clause so these tests stay SQL-mocked.
        if "WHERE t.is_private = FALSE" in sql:
            return [dict(row) for row in ROWS if not row["is_private"]]
        return [dict(row) for row in ROWS]

    monkeypatch.setattr(topic_service, "read_query", fake_read_query)
    monkeypatch.setattr(topic_service, "read_one", lambda *_args, **_kwargs: {"total": 1})


def test_anonymous_listing_hides_private_topics(topics):
    assert [topic["id"] for topic in topic_service.get_all_topics()] == [1]


def test_author_sees_own_private_topic(topics):
    author = CurrentUser(2, "boris", "user", False)
    assert [topic["id"] for topic in topic_service.get_all_topics(author)] == [1, 2]


def test_admin_sees_private_topics(topics):
    admin = CurrentUser(9, "anna", "admin", False)
    assert [topic["id"] for topic in topic_service.get_all_topics(admin)] == [1, 2]


def test_search_escapes_like_wildcards(monkeypatch):
    captured = {}
    monkeypatch.setattr(topic_service, "read_one", lambda *_args: {"total": 0})

    def fake_read_query(sql, params):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr(topic_service, "read_query", fake_read_query)

    topic_service.get_topic_page(None, q="100%_x", page=1, page_size=10)

    assert "ESCAPE '!'" in captured["sql"]
    assert captured["params"][0] == "%100!%!_x%"


def test_topic_list_endpoint_omits_private_topics(topics):
    app.dependency_overrides[get_optional_user] = lambda: None
    try:
        with TestClient(app) as client:
            response = client.get("/api/topic")
    finally:
        app.dependency_overrides.pop(get_optional_user, None)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [1]
