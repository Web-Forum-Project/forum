from fastapi import APIRouter, Depends, Query, Response, status

from backend.core.dependencies import (
    CurrentUser,
    get_current_user,
    get_optional_user,
    require_active_user,
    require_admin,
)
from backend.models.topic import (
    Topic,
    TopicCreate,
    TopicHighlightsResponse,
    TopicInvitation,
    TopicInviteRequest,
    TopicListResponse,
    TopicLockUpdate,
    TopicMember,
    TopicSort,
    TopicUpdate,
)
from backend.services.topic_service import (
    accept_invitation,
    attach_topic_tags,
    create_topic,
    del_topic,
    get_topic_page,
    get_top_topics,
    get_visible_or_404,
    invite_member,
    leave_topic,
    list_invitations,
    list_members,
    prepare_topic_response,
    reject_invitation,
    remove_member,
    revoke_invitation,
    set_topic_lock,
    topic_edit,
)

router_topic = APIRouter(prefix="/topic", tags=["topic"])


@router_topic.get("", response_model=TopicListResponse, status_code=status.HTTP_200_OK)
def all_topics(
    q: str | None = Query(default=None, description="Search topic title and content"),
    sort: TopicSort = Query(default="newest"),
    tag: str | None = Query(default=None, min_length=1, max_length=16),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: CurrentUser | None = Depends(get_optional_user),
):
    return get_topic_page(user, q=q, sort=sort, tag=tag, page=page, page_size=page_size)


# Static one-segment paths must be registered before /{topic_id}.
@router_topic.get(
    "/invitations",
    response_model=list[TopicInvitation],
    summary="List the private-topic invitations waiting for the current user",
)
def my_invitations(user: CurrentUser = Depends(get_current_user)):
    return list_invitations(user)


@router_topic.get(
    "/top",
    response_model=TopicHighlightsResponse,
    summary="Get the ten most-replied-to and ten newest visible topics",
)
def topic_highlights(user: CurrentUser | None = Depends(get_optional_user)):
    return get_top_topics(user)


@router_topic.get("/{topic_id}", status_code=status.HTTP_200_OK, response_model=Topic)
def get_topic_by_id(topic_id: int, user: CurrentUser | None = Depends(get_optional_user)):
    topic = get_visible_or_404(topic_id, user)
    return attach_topic_tags([prepare_topic_response(topic, user)])[0]


@router_topic.post("/create", response_model=Topic, status_code=status.HTTP_201_CREATED)
def topic_create(topic_data: TopicCreate, user: CurrentUser = Depends(require_active_user)):
    return create_topic(topic_data, user)


@router_topic.patch("/edit/{topic_id}", status_code=status.HTTP_200_OK, response_model=Topic)
def edit_topic(
    topic_id: int,
    topic_data: TopicUpdate,
    user: CurrentUser = Depends(require_active_user),
):
    return topic_edit(topic_id, topic_data, user)


@router_topic.patch(
    "/{topic_id}/lock",
    response_model=Topic,
    summary="Lock or unlock a topic (admin only)",
)
def lock_topic(
    topic_id: int,
    data: TopicLockUpdate,
    user: CurrentUser = Depends(require_admin),
):
    return set_topic_lock(topic_id, data.is_locked, user)


@router_topic.delete("/delete/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(topic_id: int, user: CurrentUser = Depends(require_active_user)):
    del_topic(topic_id, user)
    return None


# Invitations and membership

@router_topic.get(
    "/{topic_id}/members",
    response_model=list[TopicMember],
    summary="List the invited and accepted members of a private topic",
)
def topic_member_list(topic_id: int, user: CurrentUser = Depends(get_current_user)):
    return list_members(topic_id, user)


@router_topic.post("/{topic_id}/invitations", status_code=status.HTTP_201_CREATED)
def invite_topic_member(
    topic_id: int,
    invitation: TopicInviteRequest,
    user: CurrentUser = Depends(require_active_user),
):
    invite_member(topic_id, invitation.user_id, user)
    return {"message": "Invitation sent"}


@router_topic.post("/{topic_id}/invitations/accept", status_code=status.HTTP_200_OK)
def accept_topic_invitation(
    topic_id: int,
    user: CurrentUser = Depends(require_active_user),
):
    accept_invitation(topic_id, user)
    return {"message": "Invitation accepted"}


@router_topic.post("/{topic_id}/invitations/reject", status_code=status.HTTP_200_OK)
def reject_topic_invitation(
    topic_id: int,
    user: CurrentUser = Depends(require_active_user),
):
    reject_invitation(topic_id, user)
    return {"message": "Invitation rejected"}


@router_topic.delete(
    "/{topic_id}/invitations/{invited_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Withdraw a pending invitation (author or admin)",
)
def revoke_topic_invitation(
    topic_id: int,
    invited_user_id: int,
    user: CurrentUser = Depends(require_active_user),
):
    revoke_invitation(topic_id, invited_user_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Declare /me before the integer path so it is not interpreted as a member id.
@router_topic.delete(
    "/{topic_id}/members/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave a private topic as the current accepted member",
)
def leave_private_topic(
    topic_id: int,
    user: CurrentUser = Depends(require_active_user),
):
    leave_topic(topic_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router_topic.delete(
    "/{topic_id}/members/{member_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove an accepted member (topic author or admin)",
)
def remove_topic_member(
    topic_id: int,
    member_user_id: int,
    user: CurrentUser = Depends(require_active_user),
):
    remove_member(topic_id, member_user_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
