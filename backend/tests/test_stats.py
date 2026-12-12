"""Public totals shown to signed-out visitors (GET /api/stats)."""
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import stats_service


def test_stats_service_counts_each_table(monkeypatch):
    answers = iter([{"n": 6}, {"n": 9}, {"n": 24}])
    monkeypatch.setattr(stats_service, "read_one", lambda _sql: next(answers))

    totals = stats_service.get_totals()

    assert (totals.users, totals.topics, totals.replies) == (6, 9, 24)


def test_stats_service_tolerates_a_missing_row(monkeypatch):
    monkeypatch.setattr(stats_service, "read_one", lambda _sql: None)

    totals = stats_service.get_totals()

    assert (totals.users, totals.topics, totals.replies) == (0, 0, 0)


def test_stats_endpoint_is_public(monkeypatch):
    monkeypatch.setattr(stats_service, "read_one", lambda _sql: {"n": 1})

    with TestClient(app) as client:
        response = client.get("/api/stats")

    assert response.status_code == 200
    assert response.json() == {"users": 1, "topics": 1, "replies": 1}
