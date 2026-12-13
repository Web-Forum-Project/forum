import pytest

from backend.services import reply_service


@pytest.fixture
def db(monkeypatch):
    """Fake database: records every (sql, params) call; set db["one"], db["rows"], db["rowcount"]."""
    state = {"calls": [], "rows": [], "one": {"total": 0}, "rowcount": 1}
    record = lambda sql, params=(): state["calls"].append((sql, params))
    monkeypatch.setattr(reply_service, "read_query", lambda *args: record(*args) or state["rows"])
    monkeypatch.setattr(reply_service, "read_one", lambda *args: record(*args) or state["one"])
    monkeypatch.setattr(reply_service, "insert_query", lambda *args: record(*args) or 11)
    monkeypatch.setattr(reply_service, "update_query", lambda *args: record(*args) or state["rowcount"])
    return state


def test_create_returns_the_new_id(db):
    assert reply_service.create(5, 2, "Hello there") == 11
    assert db["calls"][0][1] == (5, 2, "Hello there")


def test_get_by_topic_returns_one_page_oldest_first(db):
    db["rows"], db["one"] = [{"id": 1}, {"id": 2}], {"total": 7}

    result = reply_service.get_by_topic(5, page=3, page_size=2)

    (count_sql, count_params), (list_sql, list_params) = db["calls"]
    assert result == {"items": [{"id": 1}, {"id": 2}], "total": 7, "page": 3, "page_size": 2}
    assert "COUNT(*)" in count_sql and count_params == (5,)
    assert "ORDER BY r.created_at, r.id LIMIT ? OFFSET ?" in list_sql
    assert list_params == (5, 2, 4)


def test_paging_defaults_and_missing_count(db):
    db["one"] = None

    result = reply_service.get_by_topic(5)

    assert (result["page"], result["page_size"], result["total"]) == (1, reply_service.DEFAULT_PAGE_SIZE, 0)
    assert db["calls"][1][1] == (5, reply_service.DEFAULT_PAGE_SIZE, 0)


def test_get_by_author_lists_newest_first(db):
    reply_service.get_by_author(2)

    [(sql, params)] = db["calls"]
    assert "r.author_id = ?" in sql and "ORDER BY r.created_at DESC" in sql
    assert params == (2,)


@pytest.mark.parametrize(("is_admin", "flag"), [(False, 0), (True, 1)])
def test_get_visible_by_author_checks_topic_access(db, is_admin, flag):
    reply_service.get_visible_by_author(2, viewer_id=3, viewer_is_admin=is_admin)

    (count_sql, count_params), (list_sql, list_params) = db["calls"]
    assert "JOIN topics t ON t.id = r.topic_id" in count_sql
    assert "t.is_private = 0" in list_sql and "tm.status = 'accepted'" in list_sql
    assert count_params == (2, flag, 3, 3)
    assert list_params == (2, flag, 3, 3, reply_service.DEFAULT_PAGE_SIZE, 0)


@pytest.mark.parametrize(("one", "expected"), [({"id": 8}, {"id": 8}), (None, None)])
def test_get_by_id(db, one, expected):
    db["one"] = one
    assert reply_service.get_by_id(8) == expected
    assert db["calls"][0][1] == (8,)


@pytest.mark.parametrize(("rowcount", "expected"), [(1, True), (0, False)])
def test_update_delete_and_remove_vote_report_whether_a_row_changed(db, rowcount, expected):
    db["rowcount"] = rowcount

    assert reply_service.update(8, "New text") is expected
    assert reply_service.delete(8) is expected
    assert reply_service.remove_vote(8, 3) is expected
    assert [params for _sql, params in db["calls"]] == [("New text", 8), (8,), (3, 8)]
    assert "DELETE FROM reply_votes" in db["calls"][2][0]


def test_voting_again_switches_the_vote(db):
    reply_service.vote(8, 3, 1)
    reply_service.vote(8, 3, -1)

    assert [params for _sql, params in db["calls"]] == [(3, 8, 1), (3, 8, -1)]
    assert "ON DUPLICATE KEY UPDATE value = VALUES(value)" in db["calls"][1][0]


@pytest.mark.parametrize(("reply_id", "params"), [(8, (8, 5)), (None, (None, 5))])
def test_set_best_reply_saves_or_clears_it(db, reply_id, params):
    reply_service.set_best_reply(5, reply_id)

    assert "UPDATE topics SET best_reply_id = ?" in db["calls"][0][0]
    assert db["calls"][0][1] == params


def test_top_users_by_vote_ratio(db):
    db["rows"] = [{"user_id": 2, "username": "boris", "upvotes": 4, "downvotes": 1, "ratio": 4.0}]

    assert reply_service.top_users_by_vote_ratio() == db["rows"]
    sql, params = db["calls"][0]
    assert params == (10,)
    assert "ORDER BY ratio DESC" in sql and "GREATEST(SUM(v.value = -1), 1)" in sql
