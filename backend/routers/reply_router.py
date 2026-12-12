from fastapi import APIRouter, Depends, Response, status

from backend.core.dependencies import CurrentUser, ROLE_ADMIN, get_optional_user, require_active_user
from backend.core.exceptions import AuthorizationError, NotFoundError
from backend.models.reply import Reply, ReplyCreate, ReplyUpdate, VoteCreate
from backend.services import reply_service, topic_service

router = APIRouter(tags=["replies"])


def _get_reply_or_404(reply_id: int) -> dict:
    reply = reply_service.get_by_id(reply_id)
    if reply is None:
        raise NotFoundError("Reply not found")
    return reply


def _get_visible_reply(
    reply_id: int,
    user: CurrentUser | None,
    *,
    require_unlocked: bool = False,
) -> dict:
    """Return a visible reply, optionally requiring its topic to be unlocked."""
    reply = _get_reply_or_404(reply_id)
    topic = topic_service.get_visible_or_404(reply["topic_id"], user)
    if require_unlocked and topic is not None:
        topic_service.ensure_not_locked(topic)
    return reply


def _ensure_reply_author(reply: dict, user: CurrentUser) -> None:
    if reply["author_id"] != user.id:
        raise AuthorizationError("You can only change your own replies", code="not_reply_author")


def _ensure_can_delete_reply(reply: dict, user: CurrentUser) -> None:
    if reply["author_id"] != user.id and user.role != ROLE_ADMIN:
        raise AuthorizationError("You can only delete your own replies", code="not_reply_author")



@router.get("/topics/{topic_id}/replies", response_model=list[Reply])
def list_replies(topic_id: int, user: CurrentUser | None = Depends(get_optional_user)):
    topic_service.get_visible_or_404(topic_id, user)
    return reply_service.get_by_topic(topic_id)


@router.post("/topics/{topic_id}/replies", response_model=Reply, status_code=status.HTTP_201_CREATED)
def create_reply(topic_id: int, data: ReplyCreate, user: CurrentUser = Depends(require_active_user)):
    topic = topic_service.get_visible_or_404(topic_id, user)
    topic_service.ensure_not_locked(topic)
    reply_id = reply_service.create(topic_id, user.id, data.content)
    return _get_reply_or_404(reply_id)


@router.get("/replies/{reply_id}", response_model=Reply)
def get_reply(reply_id: int, user: CurrentUser | None = Depends(get_optional_user)):
    return _get_visible_reply(reply_id, user)


@router.put("/replies/{reply_id}", response_model=Reply)
def update_reply(
    reply_id: int,
    data: ReplyUpdate,
    user: CurrentUser = Depends(require_active_user),
):
    reply = _get_visible_reply(reply_id, user, require_unlocked=True)
    if user.role == ROLE_ADMIN:
        raise AuthorizationError("Admins can delete replies but cannot edit them", code="admin_edit_forbidden")
    _ensure_reply_author(reply, user)
    reply_service.update(reply_id, data.content)
    return _get_reply_or_404(reply_id)


@router.delete("/replies/{reply_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reply(reply_id: int, user: CurrentUser = Depends(require_active_user)):
    _ensure_can_delete_reply(_get_visible_reply(reply_id, user, require_unlocked=True), user)
    reply_service.delete(reply_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/replies/{reply_id}/vote", response_model=Reply)
def vote_reply(reply_id: int, data: VoteCreate, user: CurrentUser = Depends(require_active_user)):
    reply = _get_visible_reply(reply_id, user, require_unlocked=True)
    if reply["author_id"] == user.id:
        raise AuthorizationError("You cannot vote on your own reply", code="own_reply_vote")
    reply_service.vote(reply_id, user.id, data.vote)
    return _get_reply_or_404(reply_id)


@router.delete("/replies/{reply_id}/vote", status_code=status.HTTP_204_NO_CONTENT)
def remove_vote(reply_id: int, user: CurrentUser = Depends(require_active_user)):
    _get_visible_reply(reply_id, user, require_unlocked=True)
    if not reply_service.remove_vote(reply_id, user.id):
        raise NotFoundError("You have not voted on this reply", code="vote_not_found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
