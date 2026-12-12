"""Public, aggregate counters for the home page."""
from pydantic import BaseModel


class ForumStats(BaseModel):
    """Only totals are exposed: no topic, reply or member content leaks here."""

    users: int = 0
    topics: int = 0
    replies: int = 0
