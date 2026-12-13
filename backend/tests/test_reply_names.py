"""Replies must expose the author's username so the UI shows a handle.

reply_service already selects ``u.username AS author_username``; these tests
guard the second half of that contract, where the response model decides what
actually reaches the client.
"""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.core.dependencies import get_optional_user
from backend.main import app
from backend.models.reply import Reply
from backend.services import reply_service, topic_service


def _reply(**overrides):
    row = {
        "id": 1,
        "topic_id": 1,
        "author_id": 3,
        "author_username": "clara",
        "content": "Start with the official Python tutorial.",
        "created_at": datetime(2026, 3, 2, 11, 0),
        "upvote": 5,
        "downvote": 0,
    }
    row.update(overrides)
    return row


@pytest.fixture
def client():
    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_optional_user] = lambda: None
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def test_reply_response_model_keeps_author_username():
    payload = Reply(**_reply()).model_dump()

    assert payload["author_username"] == "clara"


def test_reply_list_endpoint_returns_author_username(client, monkeypatch):
    monkeypatch.setattr(
        topic_service,
        "get_visible_or_404",
        lambda *_args: {"id": 1, "author_id": 2, "is_private": False},
    )
    monkeypatch.setattr(
        reply_service,
        "get_by_topic",
        lambda _topic_id, page, page_size: {
            "items": [_reply()], "total": 1, "page": page, "page_size": page_size,
        },
    )

    response = client.get("/api/topics/1/replies")

    assert response.status_code == 200
    assert response.json()["items"][0]["author_username"] == "clara"


def test_single_reply_endpoint_returns_author_username(client, monkeypatch):
    monkeypatch.setattr(
        topic_service,
        "get_visible_or_404",
        lambda *_args: {"id": 1, "author_id": 2, "is_private": False},
    )
    monkeypatch.setattr(reply_service, "get_by_id", lambda _reply_id: _reply())

    response = client.get("/api/replies/1")

    assert response.status_code == 200
    assert response.json()["author_username"] == "clara"
