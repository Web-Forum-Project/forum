from fastapi import APIRouter, status, Depends

from backend.core.dependencies import CurrentUser, get_current_user, get_optional_user
from backend.models.topic import TopicCreate, TopicListResponse, TopicUpdate, Topic
from backend.services.topic_service import get_all_topics, get_or_404, create_topic, del_topic, topic_edit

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
def get_topic_by_id(topic_id: int):
    topic = get_or_404(topic_id)
    return topic
@router_topic.post("/create",response_model=Topic,status_code=status.HTTP_201_CREATED)
def topic_create(topic_data: TopicCreate, user: CurrentUser = Depends(get_current_user)):
    new_topic = create_topic(topic_data, user.id)
    return new_topic

@router_topic.patch("/edit/{topic_id}", status_code=status.HTTP_200_OK, response_model=Topic)
def edit_topic(topic_id: int, topic_data: TopicUpdate, user: CurrentUser=  Depends(get_current_user)):
    return topic_edit(topic_id, topic_data, user)


@router_topic.delete("/delete/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(topic_id: int, user: CurrentUser = Depends(get_current_user)):
    del_topic(topic_id, user)
    return None
