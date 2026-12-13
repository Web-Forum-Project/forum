from contextlib import contextmanager

import pytest

from backend.core.exceptions import BadRequestError, ConflictError, NotFoundError
from backend.services import tag_service


class IntegrityError(Exception):
    """Same class name as the MariaDB driver's unique-constraint error."""


def _tag(tag_id=1, name="python", status="approved"):
    return {"id": tag_id, "name": name, "status": status, "requested_by": 1}


def _raise(error):
    def fake(*_args):
        raise error
    return fake


@pytest.mark.parametrize(("status", "where", "params"), [(None, False, ()), ("pending", True, ("pending",))])
def test_list_tags_filters_by_status_only_when_given(monkeypatch, status, where, params):
    calls = []
    monkeypatch.setattr(tag_service, "read_query", lambda *args: calls.append(args) or [_tag()])

    assert tag_service.list_tags(status=status) == [_tag()]
    assert ("WHERE status = ?" in calls[0][0]) is where
    assert calls[0][1:] == ((params,) if params else ())


def test_get_or_404(monkeypatch):
    monkeypatch.setattr(tag_service, "read_one", lambda *_args: _tag())
    assert tag_service.get_or_404(1) == _tag()

    monkeypatch.setattr(tag_service, "read_one", lambda *_args: None)
    with pytest.raises(NotFoundError) as error:
        tag_service.get_or_404(404)
    assert error.value.code == "tag_not_found"


def test_create_tag_inserts_and_returns_the_new_tag(monkeypatch):
    inserted = []
    monkeypatch.setattr(tag_service, "get_by_name", lambda _name: None)
    monkeypatch.setattr(tag_service, "insert_query", lambda sql, params: inserted.append(params) or 7)
    monkeypatch.setattr(tag_service, "get_or_404", lambda tag_id: _tag(tag_id, "rust"))

    assert tag_service.create_tag("rust", status="approved", requested_by=1)["id"] == 7
    assert inserted == [("rust", "approved", 1)]


@pytest.mark.parametrize(
    ("existing", "insert_error", "expected", "code"),
    [
        (_tag(name="rust", status="pending"), None, ConflictError, "tag_pending"),
        (_tag(name="rust"), None, ConflictError, "tag_exists"),
        (None, IntegrityError("Duplicate entry"), ConflictError, "tag_exists"),
        (None, RuntimeError("database is down"), RuntimeError, None),
    ],
)
def test_create_tag_errors(monkeypatch, existing, insert_error, expected, code):
    monkeypatch.setattr(tag_service, "get_by_name", lambda _name: existing)
    monkeypatch.setattr(tag_service, "insert_query", _raise(insert_error))

    with pytest.raises(expected) as error:
        tag_service.create_tag("rust", status="pending", requested_by=2)
    if code:
        assert error.value.code == code


@pytest.mark.parametrize(
    ("changes", "set_clause", "params"),
    [
        ({"name": "python"}, "SET name = ?", ("python", 1)),
        ({"status": "approved"}, "SET status = ?", ("approved", 1)),
        ({"name": "golang", "status": "approved"}, "SET name = ?, status = ?", ("golang", "approved", 1)),
    ],
)
def test_update_tag_renames_and_approves(monkeypatch, changes, set_clause, params):
    updates = []
    monkeypatch.setattr(tag_service, "get_or_404", lambda tag_id: _tag(tag_id, "pyton", "pending"))
    monkeypatch.setattr(tag_service, "get_by_name", lambda _name: None)
    monkeypatch.setattr(tag_service, "update_query", lambda *args: updates.append(args) or 1)

    tag_service.update_tag(1, changes)

    assert set_clause in updates[0][0]
    assert updates[0][1] == params


def test_update_tag_rename_conflicts_only_with_another_tag(monkeypatch):
    monkeypatch.setattr(tag_service, "get_or_404", lambda tag_id: _tag(tag_id))
    monkeypatch.setattr(tag_service, "update_query", lambda *_args: 0)

    monkeypatch.setattr(tag_service, "get_by_name", lambda name: _tag(1, name))
    assert tag_service.update_tag(1, {"name": "python"})["name"] == "python"

    monkeypatch.setattr(tag_service, "get_by_name", lambda name: _tag(2, name))
    with pytest.raises(ConflictError) as error:
        tag_service.update_tag(1, {"name": "python"})
    assert error.value.code == "tag_exists"


@pytest.mark.parametrize(
    ("changes", "update_error", "expected"),
    [
        ({}, None, BadRequestError),
        ({"name": "golang"}, IntegrityError("Duplicate entry"), ConflictError),
        ({"status": "approved"}, RuntimeError("database is down"), RuntimeError),
    ],
)
def test_update_tag_errors(monkeypatch, changes, update_error, expected):
    monkeypatch.setattr(tag_service, "get_or_404", lambda tag_id: _tag(tag_id))
    monkeypatch.setattr(tag_service, "get_by_name", lambda _name: None)
    monkeypatch.setattr(tag_service, "update_query", _raise(update_error))

    with pytest.raises(expected):
        tag_service.update_tag(1, changes)


@pytest.mark.parametrize(("row", "count"), [({"n": 3}, 3), (None, 0)])
def test_count_topics_using(monkeypatch, row, count):
    monkeypatch.setattr(tag_service, "read_one", lambda *_args: row)
    assert tag_service.count_topics_using(1) == count


def test_delete_tag_refuses_a_tag_in_use_and_deletes_an_unused_one(monkeypatch):
    deleted = []
    monkeypatch.setattr(tag_service, "get_or_404", lambda tag_id: _tag(tag_id))
    monkeypatch.setattr(tag_service, "update_query", lambda sql, params: deleted.append(params) or 1)

    monkeypatch.setattr(tag_service, "count_topics_using", lambda _tag_id: 2)
    with pytest.raises(ConflictError) as error:
        tag_service.delete_tag(4)
    assert error.value.code == "tag_in_use"
    assert "2 topic(s)" in error.value.detail
    assert deleted == []

    monkeypatch.setattr(tag_service, "count_topics_using", lambda _tag_id: 0)
    tag_service.delete_tag(4)
    assert deleted == [(4,)]


def test_delete_missing_tag_raises(monkeypatch):
    monkeypatch.setattr(tag_service, "read_one", lambda *_args: None)
    with pytest.raises(NotFoundError):
        tag_service.delete_tag(404)


def test_resolve_tag_names_keeps_order_and_asks_only_for_approved_tags(monkeypatch):
    calls = []
    rows = [{"id": 2, "name": "sql"}, {"id": 1, "name": "python"}]
    monkeypatch.setattr(tag_service, "read_query", lambda *args: calls.append(args) or rows)

    assert tag_service.resolve_tag_names(["python", "sql"]) == [1, 2]
    sql, params = calls[0]
    assert "status = 'approved'" in sql and "IN (?, ?)" in sql
    assert params == ("python", "sql")


def test_resolve_tag_names_lists_every_unknown_name(monkeypatch):
    monkeypatch.setattr(tag_service, "read_query", lambda *_args: [{"id": 1, "name": "python"}])

    with pytest.raises(BadRequestError) as error:
        tag_service.resolve_tag_names(["python", "cobol", "fortran"])

    assert error.value.code == "invalid_tags"
    assert "cobol, fortran" in error.value.detail


def test_topic_tag_lookups(monkeypatch):
    rows = [{"topic_id": 1, "name": "python"}, {"topic_id": 1, "name": "sql"}, {"topic_id": 2, "name": "rust"}]
    calls = []
    monkeypatch.setattr(tag_service, "read_query", lambda *args: calls.append(args) or rows)

    assert tag_service.get_topic_tags(5) == rows
    assert tag_service.get_tag_names_for_topics([1, 2, 3]) == {1: ["python", "sql"], 2: ["rust"], 3: []}
    assert calls[0][1] == (5,)
    assert calls[1][1] == (1, 2, 3)


def test_topic_ids_with_all_tags_must_match_every_tag(monkeypatch):
    calls = []
    rows = [{"topic_id": 5}, {"topic_id": 7}]
    monkeypatch.setattr(tag_service, "read_query", lambda *args: calls.append(args) or rows)

    assert tag_service.get_topic_ids_with_all_tags(["python", "sql"]) == {5, 7}
    sql, params = calls[0]
    assert "IN (?, ?)" in sql and "HAVING COUNT(DISTINCT t.id) = ?" in sql
    assert params == ("python", "sql", 2)


def test_empty_lookups_skip_the_database(monkeypatch):
    monkeypatch.setattr(tag_service, "read_query", _raise(AssertionError("database should not be called")))

    assert tag_service.get_tag_names_for_topics([]) == {}
    assert tag_service.get_topic_ids_with_all_tags([]) == set()


def test_set_topic_tags_replaces_all_tags_in_one_connection(monkeypatch):
    statements = []
    connections = []

    class FakeConnection:
        def cursor(self):
            return self

        def execute(self, sql, params):
            if "fail" in connections:
                raise RuntimeError("insert failed")
            statements.append((sql, params))

    @contextmanager
    def fake_get_connection():
        connections.append("opened")
        yield FakeConnection()

    monkeypatch.setattr(tag_service, "get_connection", fake_get_connection)

    tag_service.set_topic_tags(5, [1, 2])
    assert connections == ["opened"]
    assert statements == [
        ("DELETE FROM topic_tags WHERE topic_id = ?", (5,)),
        ("INSERT INTO topic_tags (topic_id, tag_id) VALUES (?, ?)", (5, 1)),
        ("INSERT INTO topic_tags (topic_id, tag_id) VALUES (?, ?)", (5, 2)),
    ]

    connections.append("fail")
    with pytest.raises(RuntimeError):
        tag_service.set_topic_tags(5, [1])
