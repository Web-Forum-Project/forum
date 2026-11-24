from datetime import datetime 
from typing import Literal 

from pydantic import BaseModel, Field 

class TopicCreate(BaseModel):
    title: str = Field(min_length=16, max_length=128)
    content: str = Field(min_length=32, max_length=8192)


class TopicUpdate(BaseModel):
    title: str | None = Field(default=None,min_length=16, max_length=128)
    content: str | None = Field(default=None,min_length=32, max_length=8192)
    state : Literal["public", "private"] = Field(default="public")


class Topic(BaseModel):
    id: int
    title : str
    content: str
    author_id : int
    replies_ids: list[int] = Field(default_factory=list)
    best_reply_id: int | None = None
    is_locked: bool = False
    # The author of the topic chooses the state. 
    # It can be either public or private
    state : Literal["public", "private"] = "public" 
    users_invited_ids: list[int] = Field(default_factory=list)


    
class TopicListResponse(BaseModel):
    items: list[Topic]
    total: int
    page: int
    page_size: int