"""Topic lookups and access checks, shared by the topic and reply routers."""
from backend.core.dependencies import CurrentUser, ROLE_ADMIN
from backend.core.exceptions import AuthorizationError, NotFoundError, ConflictError
from backend.db.database import read_one, read_query, insert_query, update_query
from backend.models.topic import TopicUpdate
from backend.services import tag_service

# Topics are read together with their author's username so the UI can show a
# handle instead of a bare numeric id. LEFT JOIN keeps a topic readable even if
# its author row is somehow missing.
_TOPIC_COLUMNS = (
    "t.id, t.author_id, u.username AS author_username, t.title, t.content, "
    "t.is_locked, t.is_private, t.is_anonymous, t.best_reply_id, t.created_at"
)
_TOPIC_FROM = " FROM topics t LEFT JOIN users u ON u.id = t.author_id"


def _may_see_anonymous_author(topic: dict, viewer: CurrentUser | None) -> bool:
    """Authors and admins keep the real author id; everyone else does not."""
    if viewer is None:
        return False
    return viewer.role == ROLE_ADMIN or viewer.id == topic["author_id"]


def prepare_topic_response(topic: dict, viewer: CurrentUser | None = None) -> dict:
    """Copy a topic row, hiding the author of an anonymous topic.

    The input row is never mutated: can_view() and the ownership checks in
    topic_edit()/del_topic() must keep seeing the real author_id. The author
    and admins still receive it so they can manage the topic; the username is
    redacted alongside it so the identity cannot leak through a second field.
    """
    response = dict(topic)

    if response.get("is_anonymous") and not _may_see_anonymous_author(response, viewer):
        response["author_id"] = None
        response["author_username"] = None

    return response

def attach_topic_tags(topics: list[dict]) -> list[dict]:
    """Attach tag names to already-prepared topic payloads.

    One query for the whole list, so a feed of N topics does not become N
    extra requests to /topics/{id}/tags.
    """
    names = tag_service.get_tag_names_for_topics([topic["id"] for topic in topics])
    for topic in topics:
        topic["tags"] = names.get(topic["id"], [])
    return topics


def get_all_topics(user: CurrentUser | None = None) -> list[dict]:
    """Topics the caller may see; private ones are hidden unless can_view allows."""
    topics = read_query(f"SELECT {_TOPIC_COLUMNS}{_TOPIC_FROM}")
    visible = [prepare_topic_response(topic, user) for topic in topics if can_view(topic, user)]
    return attach_topic_tags(visible)
def get_by_id(topic_id: int) -> dict | None:
    return read_one(
        f"SELECT {_TOPIC_COLUMNS}{_TOPIC_FROM} WHERE t.id = ?",
        (topic_id,),
    )


def get_or_404(topic_id: int) -> dict:
    topic = get_by_id(topic_id)
    if topic is None:
        raise NotFoundError("Topic not found")
    return topic


def create_topic(topic_data, user: CurrentUser) -> dict:
    topic_id = insert_query(
        "INSERT INTO topics "
        "(author_id, title, content, is_private, is_anonymous) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            user.id,
            topic_data.title,
            topic_data.content,
            topic_data.is_private,
            topic_data.is_anonymous,
        ),
    )
    # The creator is the viewer, so an anonymous topic still returns author_id.
    return attach_topic_tags([prepare_topic_response(get_or_404(topic_id), user)])[0]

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
        return attach_topic_tags([prepare_topic_response(topic, user)])[0]

    set_clause = ", ".join(f"{key} = ?" for key in updates)

    update_query(
        f"UPDATE topics SET {set_clause} WHERE id = ?",
        (*updates.values(), topic_id),
    )

    return attach_topic_tags([prepare_topic_response(get_by_id(topic_id), user)])[0]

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
    get_or_404(topic_id)

    deleted = update_query(
        "DELETE FROM topic_members "
        "WHERE topic_id = ? AND user_id = ? AND status = 'invited'",
        (topic_id, user.id),
    )

    if deleted == 0:
        raise NotFoundError("Invitation not found")


def list_members(topic_id: int, user: CurrentUser | None) -> list[dict]:
    """Members and pending invites of a topic the caller may read."""
    get_visible_or_404(topic_id, user)
    return read_query(
        "SELECT tm.user_id, u.username, tm.status "
        "FROM topic_members tm "
        "JOIN users u ON u.id = tm.user_id "
        "WHERE tm.topic_id = ? "
        "ORDER BY tm.status, u.username",
        (topic_id,),
    )


def list_invitations(user: CurrentUser) -> list[dict]:
    """Pending invitations for the caller, newest topic first."""
    return read_query(
        "SELECT tm.topic_id, t.title "
        "FROM topic_members tm "
        "JOIN topics t ON t.id = tm.topic_id "
        "WHERE tm.user_id = ? AND tm.status = 'invited' "
        "ORDER BY t.created_at DESC, t.id DESC",
        (user.id,),
    )


def revoke_invitation(topic_id: int, invited_user_id: int, user: CurrentUser) -> None:
    """Withdraw a pending invitation; only the author or an admin may."""
    topic = get_or_404(topic_id)

    if topic["author_id"] != user.id and user.role != ROLE_ADMIN:
        raise AuthorizationError("You cannot revoke invitations", code="not_topic_author")

    deleted = update_query(
        "DELETE FROM topic_members "
        "WHERE topic_id = ? AND user_id = ? AND status = 'invited'",
        (topic_id, invited_user_id),
    )

    if deleted == 0:
        raise NotFoundError("Invitation not found", code="invitation_not_found")