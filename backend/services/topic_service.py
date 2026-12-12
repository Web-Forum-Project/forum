"""Topic queries, access checks, moderation and private-topic membership."""
from backend.core.dependencies import CurrentUser, ROLE_ADMIN
from backend.core.exceptions import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from backend.db.database import insert_query, read_one, read_query, update_query
from backend.models.topic import TopicUpdate
from backend.services import tag_service

_TOPIC_COLUMNS = (
    "t.id, t.author_id, u.username AS author_username, t.title, t.content, "
    "t.is_locked, t.is_private, t.is_anonymous, t.best_reply_id, t.created_at, "
    "COUNT(r.id) AS reply_count"
)
_TOPIC_FROM = (
    " FROM topics t "
    "LEFT JOIN users u ON u.id = t.author_id "
    "LEFT JOIN replies r ON r.topic_id = t.id"
)
_TOPIC_GROUP_BY = (
    " GROUP BY t.id, t.author_id, u.username, t.title, t.content, t.is_locked, "
    "t.is_private, t.is_anonymous, t.best_reply_id, t.created_at"
)


def _may_see_anonymous_author(topic: dict, viewer: CurrentUser | None) -> bool:
    """Authors and admins keep the real author id; everyone else does not."""
    if viewer is None:
        return False
    return viewer.role == ROLE_ADMIN or viewer.id == topic["author_id"]


def prepare_topic_response(topic: dict, viewer: CurrentUser | None = None) -> dict:
    """Copy a topic row, hiding the author of an anonymous topic when needed."""
    response = dict(topic)
    if response.get("is_anonymous") and not _may_see_anonymous_author(response, viewer):
        response["author_id"] = None
        response["author_username"] = None
    return response


def attach_topic_tags(topics: list[dict]) -> list[dict]:
    """Attach tag names with one query for the whole page/list."""
    names = tag_service.get_tag_names_for_topics([topic["id"] for topic in topics])
    for topic in topics:
        topic["tags"] = names.get(topic["id"], [])
    return topics


def _like_pattern(value: str) -> str:
    """Wrap a search term for LIKE, escaping the metacharacters in it.

    Without this, a query of "%" or "_" matches every topic instead of being
    treated as text. "!" is the escape character rather than a backslash: the
    MariaDB driver mis-parses ``ESCAPE '\\'`` and then miscounts placeholders.
    """
    escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


def _topic_filters(
    user: CurrentUser | None,
    q: str | None = None,
    tag: str | None = None,
    author_id: int | None = None,
) -> tuple[str, tuple]:
    conditions: list[str] = []
    params: list = []

    # Keep private topics out of both result rows and the total count.
    if user is None:
        conditions.append("t.is_private = FALSE")
    elif user.role != ROLE_ADMIN:
        conditions.append(
            "(t.is_private = FALSE OR t.author_id = ? OR EXISTS ("
            "SELECT 1 FROM topic_members tm "
            "WHERE tm.topic_id = t.id AND tm.user_id = ? AND tm.status = 'accepted'))"
        )
        params.extend((user.id, user.id))

    if q and q.strip():
        search = _like_pattern(q.strip())
        # ESCAPE keeps a search for "%" or "_" literal instead of matching everything.
        conditions.append("(t.title LIKE ? ESCAPE '!' OR t.content LIKE ? ESCAPE '!')")
        params.extend((search, search))

    if tag and tag.strip():
        conditions.append(
            "EXISTS (SELECT 1 FROM topic_tags tt "
            "JOIN tags tg ON tg.id = tt.tag_id "
            "WHERE tt.topic_id = t.id AND tg.status = 'approved' AND tg.name = ?)"
        )
        params.append(tag.strip())

    if author_id is not None:
        conditions.append("t.author_id = ?")
        params.append(author_id)

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    return where, tuple(params)


def _order_by(sort: str) -> str:
    if sort == "replies":
        return " ORDER BY reply_count DESC, t.created_at DESC, t.id DESC"
    return " ORDER BY t.created_at DESC, t.id DESC"


def _fetch_topics(
    user: CurrentUser | None,
    *,
    q: str | None = None,
    sort: str = "newest",
    tag: str | None = None,
    author_id: int | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[dict]:
    where, params = _topic_filters(user, q, tag, author_id)
    sql = f"SELECT {_TOPIC_COLUMNS}{_TOPIC_FROM}{where}{_TOPIC_GROUP_BY}{_order_by(sort)}"
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        params += (limit, offset)
    return read_query(sql, params)


def get_all_topics(
    user: CurrentUser | None = None,
    *,
    q: str | None = None,
    sort: str = "newest",
    tag: str | None = None,
) -> list[dict]:
    """Return every matching topic the viewer may see, in a stable sort order."""
    topics = _fetch_topics(user, q=q, sort=sort, tag=tag)
    visible = [prepare_topic_response(topic, user) for topic in topics]
    return attach_topic_tags(visible)


def get_topic_page(
    user: CurrentUser | None = None,
    *,
    q: str | None = None,
    sort: str = "newest",
    tag: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """Return one database-paginated page plus the total number of matches."""
    where, params = _topic_filters(user, q, tag)
    total_row = read_one(f"SELECT COUNT(*) AS total FROM topics t{where}", params)
    total = int(total_row["total"]) if total_row else 0
    rows = _fetch_topics(
        user,
        q=q,
        sort=sort,
        tag=tag,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    items = [prepare_topic_response(topic, user) for topic in rows]
    return {
        "items": attach_topic_tags(items),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_topics_by_author(author_id: int) -> list[dict]:
    """Return all topics created by one author, including their private topics."""
    # Treat this as the author's own view so anonymous-author fields are retained.
    author = CurrentUser(author_id, "", "user", False)
    topics = _fetch_topics(author, author_id=author_id, sort="newest")
    return attach_topic_tags([prepare_topic_response(topic, author) for topic in topics])


def get_top_topics(user: CurrentUser | None = None) -> dict[str, list[dict]]:
    """Return the ten most-replied-to and ten newest visible topics."""
    most_replied = _fetch_topics(user, sort="replies", limit=10)
    most_recent = _fetch_topics(user, sort="newest", limit=10)
    return {
        "most_replied": attach_topic_tags(
            [prepare_topic_response(topic, user) for topic in most_replied]
        ),
        "most_recent": attach_topic_tags(
            [prepare_topic_response(topic, user) for topic in most_recent]
        ),
    }


def get_by_id(topic_id: int) -> dict | None:
    return read_one(
        f"SELECT {_TOPIC_COLUMNS}{_TOPIC_FROM} WHERE t.id = ?{_TOPIC_GROUP_BY}",
        (topic_id,),
    )


def get_or_404(topic_id: int) -> dict:
    topic = get_by_id(topic_id)
    if topic is None:
        raise NotFoundError("Topic not found")
    return topic


def create_topic(topic_data, user: CurrentUser) -> dict:
    topic_id = insert_query(
        "INSERT INTO topics (author_id, title, content, is_private, is_anonymous) "
        "VALUES (?, ?, ?, ?, ?)",
        (user.id, topic_data.title, topic_data.content, topic_data.is_private, topic_data.is_anonymous),
    )
    return attach_topic_tags([prepare_topic_response(get_or_404(topic_id), user)])[0]


def _ensure_topic_manager(topic: dict, user: CurrentUser) -> None:
    if topic["author_id"] != user.id and user.role != ROLE_ADMIN:
        raise AuthorizationError("You cannot manage this topic")


def topic_edit(topic_id: int, topic_data: TopicUpdate, user: CurrentUser) -> dict:
    topic = get_or_404(topic_id)
    _ensure_topic_manager(topic, user)
    ensure_not_locked(topic)

    submitted = topic_data.model_dump(exclude_unset=True)
    updates: dict = {}
    for key in ("title", "content", "is_private", "is_anonymous"):
        value = submitted.get(key)
        if value is not None:
            updates[key] = value

    if "best_reply_id" in submitted:
        best_reply_id = submitted["best_reply_id"]
        if best_reply_id is not None:
            reply = read_one(
                "SELECT id FROM replies WHERE id = ? AND topic_id = ?",
                (best_reply_id, topic_id),
            )
            if reply is None:
                raise BadRequestError(
                    "The selected best reply must belong to this topic",
                    code="invalid_best_reply",
                )
        # Preserve an explicitly submitted None so it clears the selection.
        updates["best_reply_id"] = best_reply_id

    if not updates:
        return attach_topic_tags([prepare_topic_response(topic, user)])[0]

    set_clause = ", ".join(f"{key} = ?" for key in updates)
    update_query(
        f"UPDATE topics SET {set_clause} WHERE id = ?",
        (*updates.values(), topic_id),
    )
    updated = get_by_id(topic_id)
    if updated is None:
        raise NotFoundError("Topic not found")
    return attach_topic_tags([prepare_topic_response(updated, user)])[0]


def set_topic_lock(topic_id: int, is_locked: bool, user: CurrentUser) -> dict:
    """Lock or unlock a topic. This operation is reserved for administrators."""
    if user.is_blocked or user.role != ROLE_ADMIN:
        raise AuthorizationError("Admin privileges required", code="admin_required")
    get_or_404(topic_id)
    update_query("UPDATE topics SET is_locked = ? WHERE id = ?", (is_locked, topic_id))
    updated = get_by_id(topic_id)
    if updated is None:
        raise NotFoundError("Topic not found")
    return attach_topic_tags([prepare_topic_response(updated, user)])[0]


def del_topic(topic_id: int, user: CurrentUser) -> None:
    topic = get_or_404(topic_id)
    _ensure_topic_manager(topic, user)
    update_query("DELETE FROM topics WHERE id = ?", (topic_id,))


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
    return user.role == ROLE_ADMIN or user.id == topic["author_id"] or is_accepted_member(topic["id"], user.id)


def get_visible_or_404(topic_id: int, user: CurrentUser | None) -> dict:
    topic = get_or_404(topic_id)
    if not can_view(topic, user):
        raise NotFoundError("Topic not found")
    return topic


def ensure_not_locked(topic: dict) -> None:
    if topic["is_locked"]:
        raise AuthorizationError("Topic is locked", code="topic_locked")


def invite_member(topic_id: int, invited_user_id: int, user: CurrentUser) -> None:
    topic = get_or_404(topic_id)
    _ensure_topic_manager(topic, user)
    if not topic["is_private"]:
        raise AuthorizationError("You can only invite members to private topics")
    if invited_user_id == topic["author_id"]:
        raise ConflictError("The topic author is already a member")
    if read_one("SELECT id FROM users WHERE id = ?", (invited_user_id,)) is None:
        raise NotFoundError("User not found")
    existing = read_one(
        "SELECT status FROM topic_members WHERE topic_id = ? AND user_id = ?",
        (topic_id, invited_user_id),
    )
    if existing is not None:
        raise ConflictError("This user has already been invited or is a member")
    try:
        insert_query(
            "INSERT INTO topic_members (topic_id, user_id, status) VALUES (?, ?, 'invited')",
            (topic_id, invited_user_id),
        )
    except Exception as exc:
        # A concurrent invite can win between the existence check and INSERT.
        if exc.__class__.__name__ == "IntegrityError":
            raise ConflictError("This user has already been invited or is a member") from exc
        raise


def accept_invitation(topic_id: int, user: CurrentUser) -> None:
    topic = get_or_404(topic_id)
    if not topic["is_private"]:
        raise AuthorizationError("This topic is not private")
    updated = update_query(
        "UPDATE topic_members SET status = 'accepted' "
        "WHERE topic_id = ? AND user_id = ? AND status = 'invited'",
        (topic_id, user.id),
    )
    if updated == 0:
        raise NotFoundError("Invitation not found")


def reject_invitation(topic_id: int, user: CurrentUser) -> None:
    get_or_404(topic_id)
    deleted = update_query(
        "DELETE FROM topic_members WHERE topic_id = ? AND user_id = ? AND status = 'invited'",
        (topic_id, user.id),
    )
    if deleted == 0:
        raise NotFoundError("Invitation not found")


def list_members(topic_id: int, user: CurrentUser | None) -> list[dict]:
    get_visible_or_404(topic_id, user)
    return read_query(
        "SELECT tm.user_id, u.username, tm.status "
        "FROM topic_members tm JOIN users u ON u.id = tm.user_id "
        "WHERE tm.topic_id = ? ORDER BY tm.status, u.username",
        (topic_id,),
    )


def list_invitations(user: CurrentUser) -> list[dict]:
    return read_query(
        "SELECT tm.topic_id, t.title FROM topic_members tm "
        "JOIN topics t ON t.id = tm.topic_id "
        "WHERE tm.user_id = ? AND tm.status = 'invited' "
        "ORDER BY t.created_at DESC, t.id DESC",
        (user.id,),
    )


def revoke_invitation(topic_id: int, invited_user_id: int, user: CurrentUser) -> None:
    """Withdraw a pending invitation; only the topic author or an admin may."""
    topic = get_or_404(topic_id)
    _ensure_topic_manager(topic, user)
    deleted = update_query(
        "DELETE FROM topic_members "
        "WHERE topic_id = ? AND user_id = ? AND status = 'invited'",
        (topic_id, invited_user_id),
    )
    if deleted == 0:
        raise NotFoundError("Invitation not found", code="invitation_not_found")


def remove_member(topic_id: int, member_user_id: int, user: CurrentUser) -> None:
    """Remove an accepted member; the topic author/admin manages the roster."""
    topic = get_or_404(topic_id)
    _ensure_topic_manager(topic, user)
    if not topic["is_private"]:
        raise BadRequestError("Membership only applies to private topics")
    if member_user_id == topic["author_id"]:
        raise ConflictError("The topic author cannot be removed")
    deleted = update_query(
        "DELETE FROM topic_members "
        "WHERE topic_id = ? AND user_id = ? AND status = 'accepted'",
        (topic_id, member_user_id),
    )
    if deleted == 0:
        raise NotFoundError("Accepted member not found", code="member_not_found")


def leave_topic(topic_id: int, user: CurrentUser) -> None:
    """Allow an accepted member to leave a private topic voluntarily."""
    topic = get_or_404(topic_id)
    if not topic["is_private"]:
        raise BadRequestError("Membership only applies to private topics")
    if topic["author_id"] == user.id:
        raise ConflictError("The topic author cannot leave their own topic")
    deleted = update_query(
        "DELETE FROM topic_members "
        "WHERE topic_id = ? AND user_id = ? AND status = 'accepted'",
        (topic_id, user.id),
    )
    if deleted == 0:
        raise NotFoundError("Accepted membership not found", code="membership_not_found")
