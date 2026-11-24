from fastapi import APIRouter, status

from backend.models.topic import TopicCreate, TopicListResponse, TopicUpdate


router_topic = APIRouter(prefix="/topic", tags=["topic"])

@router_topic.get("",response_model=TopicListResponse, status_code=status.HTTP_200_OK)
def all_topics():
    pass

@router_topic.get("/{topic_id}", status_code=status.HTTP_200_OK)
def get_topic_by_id(topic_id: int):
    pass

@router_topic.post("/create", status_code=status.HTTP_201_CREATED)
def create_topic(topic: TopicCreate):
    pass

@router_topic.patch("/edit/{topic_id}", status_code=status.HTTP_200_OK)
def edit_topic(topic_id: int):
    pass

@router_topic.delete("/delete/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(topic_id: int):
    pass