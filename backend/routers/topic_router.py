from fastapi import APIRouter, status, Depends

from backend.core.dependencies import CurrentUser, get_optional_user, require_active_user
from backend.models.topic import TopicCreate, TopicListResponse, TopicUpdate, Topic, TopicInviteRequest
from backend.services.topic_service import get_all_topics, create_topic, del_topic, topic_edit, \
    get_visible_or_404, prepare_topic_response, invite_member, accept_invitation, reject_invitation

router_topic = APIRouter(prefix="/topic", tags=["topic"])

@router_topic.get("",response_model=TopicListResponse, status_code=status.HTTP_200_OK)
def all_topics(user: CurrentUser | None = Depends(get_optional_user)):
    topics = get_all_topics(user)
    return {
        "items": topics,
        "total": len(topics),
        "page": 1, # temporary until backend pagination is implemented
        "page_size": len(topics)
    }


@router_topic.get("/{topic_id}", status_code=status.HTTP_200_OK, response_model=Topic)
def get_topic_by_id(topic_id: int, user: CurrentUser | None = Depends(get_optional_user)):
    topic = get_visible_or_404(topic_id, user)
    return prepare_topic_response(topic)
@router_topic.post("/create",response_model=Topic,status_code=status.HTTP_201_CREATED)
def topic_create(topic_data: TopicCreate, user: CurrentUser = Depends(require_active_user)):
    new_topic = create_topic(topic_data, user.id)
    return new_topic

@router_topic.patch("/edit/{topic_id}", status_code=status.HTTP_200_OK, response_model=Topic)
def edit_topic(topic_id: int, topic_data: TopicUpdate, user: CurrentUser=  Depends(require_active_user)):
    return topic_edit(topic_id, topic_data, user)


@router_topic.delete("/delete/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(topic_id: int, user: CurrentUser = Depends(require_active_user)):
    del_topic(topic_id, user)
    return None

#Invitations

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