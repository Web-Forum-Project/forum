from fastapi import APIRouter, Depends, Response, status

from backend.core.dependencies import (
    CurrentUser,
    get_current_user,
    get_optional_user,
    require_active_user,
)
from backend.models.topic import (
    Topic,
    TopicCreate,
    TopicInvitation,
    TopicInviteRequest,
    TopicListResponse,
    TopicMember,
    TopicUpdate,
)
from backend.services.topic_service import (
    accept_invitation,
    attach_topic_tags,
    create_topic,
    del_topic,
    get_all_topics,
    get_visible_or_404,
    invite_member,
    list_invitations,
    list_members,
    prepare_topic_response,
    reject_invitation,
    revoke_invitation,
    topic_edit,
)

router_topic = APIRouter(prefix="/topic", tags=["topic"])


@router_topic.get("", response_model=TopicListResponse, status_code=status.HTTP_200_OK)
def all_topics(user: CurrentUser | None = Depends(get_optional_user)):
    topics = get_all_topics(user)
    return {
        "items": topics,
        "total": len(topics),
        "page": 1,  # temporary until backend pagination is implemented
        "page_size": len(topics),
    }


# Declared BEFORE /{topic_id}: otherwise FastAPI matches "invitations" as a
# topic id, fails to parse it as an int, and answers 422.
@router_topic.get(
    "/invitations",
    response_model=list[TopicInvitation],
    summary="List the private-topic invitations waiting for the current user",
)
def my_invitations(user: CurrentUser = Depends(get_current_user)):
    return list_invitations(user)


@router_topic.get("/{topic_id}", status_code=status.HTTP_200_OK, response_model=Topic)
def get_topic_by_id(topic_id: int, user: CurrentUser | None = Depends(get_optional_user)):
    topic = get_visible_or_404(topic_id, user)
    return attach_topic_tags([prepare_topic_response(topic, user)])[0]


@router_topic.post("/create", response_model=Topic, status_code=status.HTTP_201_CREATED)
def topic_create(topic_data: TopicCreate, user: CurrentUser = Depends(require_active_user)):
    return create_topic(topic_data, user)


@router_topic.patch("/edit/{topic_id}", status_code=status.HTTP_200_OK, response_model=Topic)
def edit_topic(topic_id: int, topic_data: TopicUpdate, user: CurrentUser = Depends(require_active_user)):
    return topic_edit(topic_id, topic_data, user)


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
