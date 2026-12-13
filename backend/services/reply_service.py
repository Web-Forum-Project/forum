from backend.db.database import insert_query, read_query, update_query, read_one

REPLY_COLUMNS = """
SELECT r.id, r.topic_id, r.author_id, u.username AS author_username,
       r.content, r.created_at,
       COALESCE(SUM(v.value = 1), 0)  AS upvote,
       COALESCE(SUM(v.value = -1), 0) AS downvote
FROM replies r
JOIN users u ON u.id = r.author_id
LEFT JOIN reply_votes v ON v.reply_id = r.id
"""
GROUP = " GROUP BY r.id, r.topic_id, r.author_id, u.username, r.content, r.created_at"


def create(topic_id: int, author_id: int, content: str) -> int:
    return insert_query(
        "INSERT INTO replies (topic_id, author_id, content) VALUES (?, ?, ?)",
        (topic_id, author_id, content),
    )


DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
TOP_USERS_LIMIT = 10


def _page(where: str, params: tuple, order: str, page: int, page_size: int, join: str = "") -> dict:
    """One page of replies plus the total, in the same shape as the other list endpoints."""
    count = read_one("SELECT COUNT(*) AS total FROM replies r" + join + where, params)
    items = read_query(
        REPLY_COLUMNS + join + where + GROUP + order + " LIMIT ? OFFSET ?",
        (*params, page_size, (page - 1) * page_size),
    )
    return {
        "items": items,
        "total": int(count["total"]) if count else 0,
        "page": page,
        "page_size": page_size,
    }


def get_by_topic(topic_id: int, page: int = 1, page_size: int = DEFAULT_PAGE_SIZE) -> dict:
    """Oldest first, so a discussion reads top to bottom."""
    return _page(" WHERE r.topic_id = ?", (topic_id,), " ORDER BY r.created_at, r.id",
                 page, page_size)


def get_by_id(reply_id: int) -> dict | None:
    return read_one(REPLY_COLUMNS + " WHERE r.id = ?" + GROUP, (reply_id,))


def get_by_author(author_id: int) -> list[dict]:
    """Newest first: the user's own reply history."""
    return read_query(
        REPLY_COLUMNS + " WHERE r.author_id = ?" + GROUP + " ORDER BY r.created_at DESC, r.id DESC",
        (author_id,),
    )


_TOPIC_JOIN = " JOIN topics t ON t.id = r.topic_id"

# A reply is visible when its topic is public, or the viewer is an admin, the
# topic author or an accepted member. Same rule as topic_service.can_view().
_VISIBLE_TO_VIEWER = """ AND (
    t.is_private = 0
    OR ? = 1
    OR t.author_id = ?
    OR EXISTS (SELECT 1 FROM topic_members tm
               WHERE tm.topic_id = t.id AND tm.user_id = ? AND tm.status = 'accepted')
)"""


def get_visible_by_author(
    author_id: int,
    viewer_id: int,
    viewer_is_admin: bool,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> dict:
    """Another user's replies, leaving out replies in private topics the viewer can't open."""
    params = (author_id, 1 if viewer_is_admin else 0, viewer_id, viewer_id)
    return _page(" WHERE r.author_id = ?" + _VISIBLE_TO_VIEWER, params,
                 " ORDER BY r.created_at DESC, r.id DESC", page, page_size, join=_TOPIC_JOIN)


def set_best_reply(topic_id: int, reply_id: int | None) -> None:
    """Mark one reply as the best answer of its topic, or clear it with None."""
    update_query("UPDATE topics SET best_reply_id = ? WHERE id = ?", (reply_id, topic_id))


def top_users_by_vote_ratio(limit: int = TOP_USERS_LIMIT) -> list[dict]:
    """Users ranked by likes / dislikes received on their replies.

    A user with no dislikes is divided by 1, so 5 likes and 0 dislikes ranks
    like 5 likes and 1 dislike instead of dividing by zero. Users whose
    replies got no votes at all are left out. Ties go to more likes.
    """
    return read_query(
        """SELECT u.id AS user_id, u.username,
                  SUM(v.value = 1)  AS upvotes,
                  SUM(v.value = -1) AS downvotes,
                  SUM(v.value = 1) / GREATEST(SUM(v.value = -1), 1) AS ratio
           FROM reply_votes v
           JOIN replies r ON r.id = v.reply_id
           JOIN users u ON u.id = r.author_id
           GROUP BY u.id, u.username
           ORDER BY ratio DESC, upvotes DESC, u.username
           LIMIT ?""",
        (limit,),
    )


def update(reply_id: int, content: str) -> bool:
    return update_query("UPDATE replies SET content = ? WHERE id = ?", (content, reply_id)) > 0


def delete(reply_id: int) -> bool:
    return update_query("DELETE FROM replies WHERE id = ?", (reply_id,)) > 0


def vote(reply_id: int, user_id: int, value: int) -> None:
    """value is 1 for upvote, -1 for downvote. Voting again switches the vote."""
    insert_query(
        """INSERT INTO reply_votes (user_id, reply_id, value) VALUES (?, ?, ?)
           ON DUPLICATE KEY UPDATE value = VALUES(value)""",
        (user_id, reply_id, value),
    )


def remove_vote(reply_id: int, user_id: int) -> bool:
    return update_query("DELETE FROM reply_votes WHERE user_id = ? AND reply_id = ?",
                        (user_id, reply_id)) > 0