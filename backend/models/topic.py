
from datetime import datetime
from pydantic import BaseModel, Field


class TopicCreate(BaseModel):
    title: str = Field(min_length=16, max_length=128)
    content: str = Field(min_length=32, max_length=8192)
    is_private: bool = False
    is_anonymous: bool = False


class TopicUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=16, max_length=128)
    content: str | None = Field(default=None, min_length=32, max_length=8192)
    is_private: bool | None = None
    is_anonymous: bool | None = None


class Topic(BaseModel):
    id: int
    author_id: int | None = None
    title: str
    content: str
    is_locked: bool = False
    replies_ids: list[int] = Field(default_factory=list)
    best_reply_id: int | None = None
    is_private: bool = False
    is_anonymous: bool = False
    created_at: datetime


class TopicListResponse(BaseModel):
    items: list[Topic]
    total: int
    page: int
    page_size: int

class TopicInviteRequest(BaseModel):
    user_id: int = Field(gt=0)