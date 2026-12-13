from fastapi import APIRouter, Depends, Response, status, Query 

from backend.core.dependencies import (
    ROLE_ADMIN,
    CurrentUser,
    get_optional_user,
    require_active_user,
    require_admin,
)
from backend.core.exceptions import AuthorizationError, BadRequestError
from backend.models.tag import (
    TagCreate,
    TaggedTopic,
    TagResponse,
    TagStatus,
    TagUpdate,
    TopicTagsUpdate,
    normalize_tag_filter,
)
from backend.services import tag_service, topic_service


router = APIRouter(tags=["tags"])
admin_router = APIRouter(prefix="/admin/tags", tags=["admin"])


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
    "/topics/tagged",
    response_model=list[TaggedTopic],
    summary="Topics that have ALL the given tags, newest first (?tag=python&tag=sql)",
    responses={400: {"description": "Bad tag name, or not 1-8 tags"}},
)
def filter_topics_by_tags(
    tag: list[str] = Query(default=[]),
    user: CurrentUser | None = Depends(get_optional_user),
):
    try:
        names = normalize_tag_filter(tag)
    except ValueError as exc:
        raise BadRequestError(str(exc), code="invalid_tag_filter") from exc

    topic_ids = tag_service.get_topic_ids_with_all_tags(names)
    # get_all_topics() already hides private topics the caller can't open and
    # the author of anonymous topics, so the filter can't leak either.
    topics = [topic for topic in topic_service.get_all_topics(user) if topic["id"] in topic_ids]
    topics.sort(key=lambda topic: (topic["created_at"], topic["id"]), reverse=True)

    tag_names = tag_service.get_tag_names_for_topics([topic["id"] for topic in topics])
    return [{**topic, "tags": tag_names[topic["id"]]} for topic in topics]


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

