from db.database import insert_query, read_query, update_query, read_one

REPLY_COLUMNS = """
SELECT r.id, r.topic_id, r.author_id, u.username AS author_username,
           r.content, r.created_at,
           COALESCE(SUM(v.value = 1), 0)  AS likes,
           COALESCE(SUM(v.value = -1), 0) AS dislikes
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


def get_by_topic(topic_id: int) -> list[dict]:
    return read_query(REPLY_COLUMNS + " WHERE r.topic_id = ?" + GROUP + " ORDER BY r.created_at",
                      (topic_id,))


def get_by_id(reply_id: int) -> dict | None:
    return read_one(REPLY_COLUMNS + " WHERE r.id = ?" + GROUP, (reply_id,))


def get_by_author(author_id: int) -> list[dict]:
    return read_query(REPLY_COLUMNS + " WHERE r.author_id = ?" + GROUP + " ORDER BY r.created_at DESC",
                      (author_id,))


def update(reply_id: int, content: str) -> bool:
    return update_query("UPDATE replies SET content = ? WHERE id = ?", (content, reply_id)) > 0


def delete(reply_id: int) -> bool:
    return update_query("DELETE FROM replies WHERE id = ?", (reply_id,)) > 0


def vote(reply_id: int, user_id: int, value: int) -> None:
    """value is 1 for like, -1 for dislike. Voting again switches the vote."""
    insert_query(
        """INSERT INTO reply_votes (user_id, reply_id, value) VALUES (?, ?, ?)
           ON DUPLICATE KEY UPDATE value = VALUES(value)""",
        (user_id, reply_id, value),
    )


def remove_vote(reply_id: int, user_id: int) -> bool:
    return update_query("DELETE FROM reply_votes WHERE user_id = ? AND reply_id = ?",
                        (user_id, reply_id)) > 0