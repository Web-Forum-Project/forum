"""Topic lookups and access checks, shared by the topic and reply routers."""
from backend.core.dependencies import CurrentUser, ROLE_ADMIN
from backend.core.exceptions import AuthorizationError, NotFoundError, ConflictError
from backend.db.database import read_one, read_query, insert_query, update_query
from backend.models.topic import TopicUpdate

def prepare_topic_response(topic: dict) -> dict:
    response = topic.copy()

    if response["is_anonymous"]:
        response["author_id"] = None

    return response

def get_all_topics(user: CurrentUser | None = None) -> list[dict]:
    """Topics the caller may see; private ones are hidden unless can_view allows."""
    topics = read_query(
        "SELECT id, author_id, title, content, is_locked, is_private, "
        "is_anonymous, best_reply_id, created_at "
        "FROM topics"
    )
    return [prepare_topic_response(topic) for topic in topics if can_view(topic, user)]
def get_by_id(topic_id: int) -> dict | None:
    return read_one(
        "SELECT id, author_id, title, content, is_locked, is_private, "
        "is_anonymous, best_reply_id, created_at "
        "FROM topics WHERE id = ?",
        (topic_id,),
    )


def get_or_404(topic_id: int) -> dict:
    topic = get_by_id(topic_id)
    if topic is None:
        raise NotFoundError("Topic not found")
    return topic


def create_topic(topic_data, user_id: int) -> dict:
    topic_id = insert_query(
        "INSERT INTO topics "
        "(author_id, title, content, is_private, is_anonymous) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            user_id,
            topic_data.title,
            topic_data.content,
            topic_data.is_private,
            topic_data.is_anonymous,
        ),
    )
    return prepare_topic_response(get_or_404(topic_id))

def topic_edit(topic_id: int, topic_data: TopicUpdate, user: CurrentUser):
    topic = get_or_404(topic_id)

    if not (topic["author_id"] == user.id or user.role == ROLE_ADMIN):
        raise AuthorizationError("You cannot edit this topic")

    ensure_not_locked(topic)

    allowed_fields = {"title", "content", "is_private", "is_anonymous"}

    updates = {
        key: value
        for key, value in topic_data.model_dump(exclude_unset=True).items()
        if key in allowed_fields and value is not None
    }

    if not updates:
        return prepare_topic_response(topic)

    set_clause = ", ".join(f"{key} = ?" for key in updates)

    update_query(
        f"UPDATE topics SET {set_clause} WHERE id = ?",
        (*updates.values(), topic_id),
    )

    return prepare_topic_response(get_by_id(topic_id))

def del_topic(topic_id: int, user: CurrentUser) -> None:
    topic = get_or_404(topic_id)

    # Only the author or an admin can delete the topic
    if not (topic["author_id"] == user.id or user.role == ROLE_ADMIN):
        raise AuthorizationError("You cannot delete this topic")

    update_query(
        "DELETE FROM topics WHERE id = ?",
        (topic_id,),
    )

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

def invite_member(topic_id: int, invited_user_id: int, user: CurrentUser) -> None:
    topic = get_or_404(topic_id)

    if topic["author_id"] != user.id and user.role != ROLE_ADMIN:
        raise AuthorizationError("You cannot invite members")

    if not topic["is_private"]:
        raise AuthorizationError("You can only invite members to private topics")

    if invited_user_id == topic["author_id"]:
        raise ConflictError("The topic author is already a member")

    invited_user = read_one(
        "SELECT id FROM users WHERE id = ?",
        (invited_user_id,),
    )

    if invited_user is None:
        raise NotFoundError("User not found")

    existing = read_one(
        "SELECT status FROM topic_members WHERE topic_id = ? AND user_id = ?",
        (topic_id, invited_user_id),
    )

    if existing is not None:
        raise ConflictError("This user has already been invited or is a member")

    insert_query(
        "INSERT INTO topic_members (topic_id, user_id, status) "
        "VALUES (?, ?, 'invited')",
        (topic_id, invited_user_id),
    )

def accept_invitation(topic_id: int, user: CurrentUser) -> None:
    topic = get_or_404(topic_id)

    if not topic["is_private"]:
        raise AuthorizationError("This topic is not private")

    updated = update_query(
        "UPDATE topic_members "
        "SET status = 'accepted' "
        "WHERE topic_id = ? AND user_id = ? AND status = 'invited'",
        (topic_id, user.id),
    )

    if updated == 0:
        raise NotFoundError("Invitation not found")

def reject_invitation(topic_id: int, user: CurrentUser) -> None:
    deleted = update_query(
        "DELETE FROM topic_members "
        "WHERE topic_id = ? AND user_id = ? AND status = 'invited'",
        (topic_id, user.id),
    )

    if deleted == 0:
        raise NotFoundError("Invitation not found")