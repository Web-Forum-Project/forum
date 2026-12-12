"""Aggregate counters used by the public home page."""
from backend.db.database import read_one
from backend.models.stats import ForumStats

_COUNT_QUERIES = {
    "users": "SELECT COUNT(*) AS n FROM users",
    "topics": "SELECT COUNT(*) AS n FROM topics",
    "replies": "SELECT COUNT(*) AS n FROM replies",
}


def _count(sql: str) -> int:
    row = read_one(sql)
    return int(row["n"]) if row else 0


def get_totals() -> ForumStats:
    """How many people use the forum, and how much content exists so far."""
    return ForumStats(
        users=_count(_COUNT_QUERIES["users"]),
        topics=_count(_COUNT_QUERIES["topics"]),
        replies=_count(_COUNT_QUERIES["replies"]),
    )
