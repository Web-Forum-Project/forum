from fastapi import APIRouter, Depends, Response, status, Query 

from backend.core.dependencies import (
    ROLE_ADMIN,
    CurrentUser,
    get_optional_user,
    require_active_user,
    require_admin,
)
from backend.core.exceptions import AuthorizationError, NotFoundError
from backend.models.tag import TagCreate, TagResponse, TagStatus, TagUpdate, TopicTagsUpdate
from backend.services import tag_service, topic_service


router = APIRouter(tags=["tags"])
admin_router = APIRouter(prefix="/admin/tags", tags=["admin"])


def _get_tag_or_404(tag_id: int) -> dict:
    tag = tag_service.get_by_id(tag_id)
    if tag is None:
        raise NotFoundError("Tag not found")
    return tag

@router.get("/tags",response_model=list[TagResponse],
            summary="List approved tags")

def list_approved_tags():
    return tag_service.list_tags(status="approved")

@router.post(
    "/tags/requests",
    response_model=TagResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Request a new tag; an admin must approve it",
    responses={409: {"description": "Tag already exists or was already requested"}},
)
def request_tag(payload: TagCreate, user: CurrentUser = Depends(require_active_user)):
    return tag_service.create_tag(payload.name, status="pending", requested_by=user.id)

@router.get(
    "/topics/{topic_id}/tags",
    response_model=list[TagResponse],
    summary="List a topic's tags",
)
def list_topic_tags(topic_id: int, user: CurrentUser | None = Depends(get_optional_user)):
    topic_service.get_visible_or_404(topic_id, user)
    return tag_service.get_topic_tags(topic_id)


@router.put(
    "/topics/{topic_id}/tags",
    response_model=list[TagResponse],
    summary="Replace a topic's tags (1-8 approved tags; author or admin)",
    responses={
        400: {"description": "Unknown or not approved tag"},
        403: {"description": "Not the author, or topic is locked"},
    },
)
def replace_topic_tags(
    topic_id: int,
    payload: TopicTagsUpdate,
    user: CurrentUser = Depends(require_active_user),
):
    topic = topic_service.get_visible_or_404(topic_id, user)
    if topic["author_id"] != user.id and user.role != ROLE_ADMIN:
        raise AuthorizationError("Only the author can change tags", code="not_topic_author")
    topic_service.ensure_not_locked(topic)

    tag_ids = tag_service.resolve_tag_names(payload.tags)
    tag_service.set_topic_tags(topic_id, tag_ids)
    return tag_service.get_topic_tags(topic_id)

@admin_router.get(
    "",
    response_model=list[TagResponse],
    summary="List all tags; filter with ?status=pending to review requests",
)
def admin_list_tags(
    tag_status: TagStatus | None = Query(default=None, alias="status"),
    _admin: CurrentUser = Depends(require_admin),
):
    return tag_service.list_tags(status=tag_status)


@admin_router.post(
    "",
    response_model=TagResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an approved tag",
    responses={409: {"description": "Tag already exists"}},
)
def admin_create_tag(payload: TagCreate, admin: CurrentUser = Depends(require_admin)):
    return tag_service.create_tag(payload.name, status="approved", requested_by=admin.id)


@admin_router.patch(
    "/{tag_id}",
    response_model=TagResponse,
    summary="Approve a requested tag and/or rename a tag",
    responses={404: {"description": "Tag not found"}, 409: {"description": "Name taken"}},
)
def admin_update_tag(
    tag_id: int, payload: TagUpdate, _admin: CurrentUser = Depends(require_admin)
):
    return tag_service.update_tag(tag_id, payload.changes())


@admin_router.delete(
    "/{tag_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a tag or reject a tag request",
    responses={404: {"description": "Tag not found"}, 409: {"description": "Tag in use"}},
)
def admin_delete_tag(tag_id: int, _admin: CurrentUser = Depends(require_admin)):
    tag_service.delete_tag(tag_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

