from backend.core.exceptions import BadRequestError, ConflictError, NotFoundError
from backend.db.database import get_connection, insert_query, read_one, read_query, update_query

_COLUMNS = "id, name, status, requested_by"

_UPDATABLE_COLUMNS = ("name", "status")

def _is_integrity_error(exc: BaseException) -> bool:
    """True for unique-constraint violations, without importing the driver."""
    return exc.__class__.__name__ == "IntegrityError"


def _placeholders(count: int) -> str:
    """'?, ?, ?' for an IN (...) clause. Only builds placeholders, never values."""
    return ", ".join("?" for _ in range(count))

def list_tags(status: str | None = None) -> list[dict]:
    if status is None:
        return read_query(f"SELECT {_COLUMNS} FROM tags ORDER BY name")
    return read_query(
        f"SELECT {_COLUMNS} FROM tags WHERE status = ? ORDER BY name", (status,)
    )


def get_by_id(tag_id: int) -> dict | None:
    return read_one(f"SELECT {_COLUMNS} FROM tags WHERE id = ?", (tag_id,))


def get_or_404(tag_id: int) -> dict:
    tag = get_by_id(tag_id)
    if tag is None:
        raise NotFoundError("Tag not found", code="tag_not_found")
    return tag


def get_by_name(name: str) -> dict | None:
    return read_one(f"SELECT {_COLUMNS} FROM tags WHERE name = ?", (name,)) 


def create_tag(name: str, status: str, requested_by: int | None) -> dict:
    """Admins call this with status='approved', users with status='pending'."""
    existing = get_by_name(name)
    if existing is not None:
        if existing["status"] == "pending":
            raise ConflictError("This tag has already been requested", code="tag_pending")
        raise ConflictError("Tag already exists", code="tag_exists")

    try:
        tag_id = insert_query(
            "INSERT INTO tags (name, status, requested_by) VALUES (?, ?, ?)",
            (name, status, requested_by),
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            raise ConflictError("Tag already exists", code="tag_exists") from exc
        raise

    return get_or_404(tag_id)

def update_tag(tag_id: int, changes: dict) -> dict:
    """Rename and/or approve a tag. `changes` holds only the sent fields."""
    get_or_404(tag_id)
    if not changes:
        raise BadRequestError("Nothing to update", code="empty_update")

    if "name" in changes:
        other = get_by_name(changes["name"])
        if other is not None and other["id"] != tag_id:
            raise ConflictError("Tag already exists", code="tag_exists")

    columns = [col for col in _UPDATABLE_COLUMNS if col in changes]
    set_clause = ", ".join(f"{col} = ?" for col in columns)
    params = tuple(changes[col] for col in columns) + (tag_id,)

    try:
        update_query(f"UPDATE tags SET {set_clause} WHERE id = ?", params)
    except Exception as exc:
        if _is_integrity_error(exc):
            raise ConflictError("Tag already exists", code="tag_exists") from exc
        raise

    return get_or_404(tag_id)

def count_topics_using(tag_id: int) -> int:
    row = read_one("SELECT COUNT(*) AS n FROM topic_tags WHERE tag_id = ?", (tag_id,))
    return int(row["n"]) if row else 0


def delete_tag(tag_id: int) -> None:
    """Delete a tag, or reject a pending request.

    A tag still used by topics is refused with 409: deleting it would cascade
    and could leave a topic with zero tags, breaking the 1-8 rule.
    """
    get_or_404(tag_id)
    in_use = count_topics_using(tag_id)
    if in_use:
        raise ConflictError(
            f"Tag is used by {in_use} topic(s); remove it from them first",
            code="tag_in_use",
        )
    update_query("DELETE FROM tags WHERE id = ?", (tag_id,))


def resolve_tag_names(names: list[str]) -> list[int]:
    """Turn validated tag names into ids. Every name must be an APPROVED tag.

    `names` is expected to come from TopicTagsUpdate (already normalized,
    de-duplicated and counted). Raises 400 listing every unusable name.
    """
    rows = read_query(
        f"SELECT id, name FROM tags WHERE status = 'approved' "
        f"AND name IN ({_placeholders(len(names))})",
        tuple(names),
    )
    ids_by_name = {row["name"]: row["id"] for row in rows}
    unknown = [name for name in names if name not in ids_by_name]
    if unknown:
        raise BadRequestError(
            f"Unknown or not approved tag(s): {', '.join(unknown)}",
            code="invalid_tags",
        )
    return [ids_by_name[name] for name in names]


def get_topic_tags(topic_id: int) -> list[dict]:
    return read_query(
        "SELECT t.id, t.name, t.status, t.requested_by "
        "FROM topic_tags tt JOIN tags t ON t.id = tt.tag_id "
        "WHERE tt.topic_id = ? ORDER BY t.name",
        (topic_id,),
    )


def get_tag_names_for_topics(topic_ids: list[int]) -> dict[int, list[str]]:
    """{topic_id: [tag names]} for many topics in ONE query.

    For the topic list endpoint: avoids running one query per topic.
    """
    result: dict[int, list[str]] = {topic_id: [] for topic_id in topic_ids}
    if not topic_ids:
        return result
    rows = read_query(
        "SELECT tt.topic_id, t.name FROM topic_tags tt JOIN tags t ON t.id = tt.tag_id "
        f"WHERE tt.topic_id IN ({_placeholders(len(topic_ids))}) ORDER BY t.name",
        tuple(topic_ids),
    )
    for row in rows:
        result[row["topic_id"]].append(row["name"])
    return result


def set_topic_tags(topic_id: int, tag_ids: list[int]) -> None:
    """Replace all tags of a topic in ONE transaction.

    get_connection() commits only if everything succeeds and rolls back
    otherwise, so the topic is never left half-updated with no tags.
    """
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM topic_tags WHERE topic_id = ?", (topic_id,))
        for tag_id in tag_ids:
            cur.execute(
                "INSERT INTO topic_tags (topic_id, tag_id) VALUES (?, ?)",
                (topic_id, tag_id),
            )


def get_topic_ids_with_all_tags(names: list[str]) -> set[int]:
    """Ids of topics that carry EVERY one of the given tag names."""
    if not names:
        return set()
    rows = read_query(
        "SELECT tt.topic_id FROM topic_tags tt JOIN tags t ON t.id = tt.tag_id "
        f"WHERE t.name IN ({_placeholders(len(names))}) "
        "GROUP BY tt.topic_id HAVING COUNT(DISTINCT t.id) = ?",
        (*names, len(names)),
    )
    return {row["topic_id"] for row in rows}
