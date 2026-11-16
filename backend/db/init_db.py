"""Build the dummy SQLite database: python -m backend.db.init_db (run from the repo root)."""
import sqlite3
from pathlib import Path

from backend.db.database import SQLITE_PATH

DB_DIR = Path(__file__).resolve().parents[2] / "database"


def main() -> None:
    Path(SQLITE_PATH).unlink(missing_ok=True)
    conn = sqlite3.connect(SQLITE_PATH)
    for name in ("schema_sqlite.sql", "seed.sql"):
        conn.executescript((DB_DIR / name).read_text(encoding="utf-8"))
    conn.commit()
    conn.close()
    print(f"Created {SQLITE_PATH}")


if __name__ == "__main__":
    main()
