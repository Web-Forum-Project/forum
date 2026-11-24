"""Topic lookups and access checks, shared by the topic and reply routers."""
from backend.core.dependencies import CurrentUser, ROLE_ADMIN
from backend.core.exceptions import AuthorizationError, NotFoundError
from backend.db.database import read_one


def get_by_id(topic_id: int) -> dict | None:
    return read_one(
        "SELECT id, author_id, title, content, is_locked, is_private, best_reply_id, created_at "
        "FROM topics WHERE id = ?",
        (topic_id,),
    )


def get_or_404(topic_id: int) -> dict:
    topic = get_by_id(topic_id)
    if topic is None:
        raise NotFoundError("Topic not found")
    return topic


def is_accepted_member(topic_id: int, user_id: int) -> bool:
    return read_one(
        "SELECT 1 AS ok FROM topic_members WHERE topic_id = ? AND user_id = ? AND status = 'accepted'",
        (topic_id, user_id),
    ) is not None


def can_view(topic: dict, user: CurrentUser | None) -> bool:
    """Public topics: everyone. Private topics: author, admins and accepted members."""
    if not topic["is_private"]:
        return True
    if user is None:
        return False
    return (
        user.role == ROLE_ADMIN
        or user.id == topic["author_id"]
        or is_accepted_member(topic["id"], user.id)
    )


def get_visible_or_404(topic_id: int, user: CurrentUser | None) -> dict:
    topic = get_or_404(topic_id)
    if not can_view(topic, user):
        # 404 instead of 403 so outsiders can't tell a private topic exists.
        raise NotFoundError("Topic not found")
    return topic


def ensure_not_locked(topic: dict) -> None:
    if topic["is_locked"]:
        raise AuthorizationError("Topic is locked", code="topic_locked")
