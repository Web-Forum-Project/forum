from fastapi.testclient import TestClient

from backend.main import app


def test_frontend_page_and_static_assets_are_served():
    with TestClient(app) as client:
        page = client.get("/")
        stylesheet = client.get("/static/css/app.css")
        script = client.get("/static/js/app.js")

    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'id="main-content"' in page.text
    assert 'id="reply-create-form"' in page.text
    assert 'id="topic-list"' in page.text
    assert 'id="new-topic-toggle"' in page.text
    assert 'id="topic-create-private"' in page.text
    assert 'id="topic-create-anonymous"' in page.text
    assert 'id="topic-edit-anonymous"' in page.text
    assert 'id="topic-invite-form"' in page.text
    assert 'id="invitations-section"' in page.text
    assert 'id="tag-filter"' in page.text
    assert 'id="tag-request-form"' in page.text
    assert 'id="topic-create-tags"' in page.text
    assert 'id="topic-detail-tags"' in page.text
    assert 'id="topic-tag-form"' in page.text
    assert 'id="feed-sort"' in page.text
    assert 'id="feed-pager"' in page.text
    assert 'id="feed-next"' in page.text
    assert 'id="stats-strip"' in page.text
    assert 'id="my-activity"' in page.text
    assert 'id="my-topics-list"' in page.text
    assert 'id="my-replies-list"' in page.text
    assert "/static/css/app.css" in page.text
    assert stylesheet.status_code == 200
    assert "--accent-coral: #F2644E" in stylesheet.text
    assert ".badge-anonymous" in stylesheet.text
    assert ".tag-choice" in stylesheet.text
    assert ".feed-pager" in stylesheet.text
    assert script.status_code == 200
    assert "async function apiFetch" in script.text
    assert "async function loadInvitations" in script.text
    assert "async function loadTags" in script.text
    assert "async function loadStats" in script.text
    assert "async function loadMyActivity" in script.text
