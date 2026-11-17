"""Raw-SQL MariaDB data layer. No ORM.

All SQL uses qmark ('?') placeholders. MariaDB Connector/Python supports this
paramstyle, so values are always bound and never interpolated into SQL.

Each helper opens and closes its own connection. Keep multi-statement business
operations inside a single SQL statement, or add an explicit transaction helper
here when a use case really needs one.
"""
import os
from contextlib import contextmanager

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306") or "3306")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "forum")


def _connect():
    try:
        import mariadb
    except ImportError as exc:
        raise RuntimeError(
            "MariaDB driver is not installed. Run: pip install -r backend/requirements.txt"
        ) from exc

    return mariadb.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
    )


def _rows(cursor) -> list[dict]:
    """Return rows as plain dicts."""
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, tuple(r))) for r in cursor.fetchall()]


@contextmanager
def get_connection():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def read_query(sql: str, params: tuple = ()) -> list[dict]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return _rows(cur)


def read_one(sql: str, params: tuple = ()) -> dict | None:
    rows = read_query(sql, params)
    return rows[0] if rows else None


def insert_query(sql: str, params: tuple = ()) -> int:
    """Run an INSERT and return the new row id."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur.lastrowid


def update_query(sql: str, params: tuple = ()) -> int:
    """Run an UPDATE/DELETE and return the number of affected rows."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur.rowcount
