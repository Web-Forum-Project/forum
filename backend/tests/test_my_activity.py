"""The signed-in user's own topics and replies (GET /users/me/...)."""
import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import CurrentUser, get_current_user
from backend.main import app
from backend.services import reply_service, topic_service

USER = CurrentUser(7, "nikola", "user", False)


@pytest.fixture
def client():
    old = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_user] = lambda: USER
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(old)


def _topic(author_id: int) -> dict:
    return {
        "id": 3,
        "author_id": author_id,
        "author_username": "nikola",
        "title": "A topic I created earlier",
        "content": "x" * 32,
        "is_locked": False,
        "is_private": True,
        "is_anonymous": False,
        "best_reply_id": None,
        "reply_count": 2,
        "tags": [],
        "created_at": "2026-01-01T00:00:00",
    }


def test_my_topics_scopes_to_the_caller_and_keeps_private_topics(client, monkeypatch):
    captured = {}

    def fake_get_topics_by_author(author_id):
        captured["author_id"] = author_id
        return [_topic(author_id)]

    monkeypatch.setattr(topic_service, "get_topics_by_author", fake_get_topics_by_author)

    response = client.get("/api/users/me/topics")

    assert response.status_code == 200
    assert captured["author_id"] == USER.id
    assert response.json()[0]["is_private"] is True


def test_my_replies_uses_the_author_query(client, monkeypatch):
    monkeypatch.setattr(
        reply_service,
        "get_by_author",
        lambda user_id: [
            {
                "id": 9,
                "topic_id": 3,
                "author_id": user_id,
                "author_username": "nikola",
                "content": "my reply",
                "created_at": "2026-01-01T00:00:00",
                "upvote": 1,
                "downvote": 0,
            }
        ],
    )

    response = client.get("/api/users/me/replies")

    assert response.status_code == 200
    assert response.json()[0]["author_id"] == USER.id
    assert response.json()[0]["author_username"] == "nikola"


def test_my_content_requires_authentication(client):
    app.dependency_overrides.pop(get_current_user)

    assert client.get("/api/users/me/topics").status_code == 401
    assert client.get("/api/users/me/replies").status_code == 401
