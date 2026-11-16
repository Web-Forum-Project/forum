"""Raw-SQL database layer. Switch engines with DB_BACKEND=sqlite|mariadb.

All SQL in services/repositories uses '?' placeholders. That works as-is with
sqlite3 and the official `mariadb` connector, so moving to MariaDB means
changing environment variables, not queries.
"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_BACKEND = os.getenv("DB_BACKEND", "sqlite")
SQLITE_PATH = os.getenv("SQLITE_PATH", str(Path(__file__).parent / "forum.db"))


def _connect():
    if DB_BACKEND == "mariadb":
        import mariadb  # pip install mariadb
        return mariadb.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "forum"),
        )
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _rows(cursor) -> list[dict]:
    """Return rows as plain dicts on either engine."""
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
