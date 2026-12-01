from datetime import datetime 


from pydantic import BaseModel, Field 

class TopicCreate(BaseModel):
    title: str = Field(min_length=16, max_length=128)
    content: str = Field(min_length=32, max_length=8192)


class TopicUpdate(BaseModel):
    title: str | None = Field(default=None,min_length=16, max_length=128)
    content: str | None = Field(default=None,min_length=32, max_length=8192)
    is_private: bool = Field(default=False)


class Topic(BaseModel):
    id: int
    author_id: int
    title : str
    content: str
    is_locked: bool | None = None
    replies_ids: list[int] = Field(default_factory=list)
    best_reply_id: int | None = None
    is_private : bool | None = None
    created_at: datetime

class TopicListResponse(BaseModel):
    items: list[Topic]
    total: int
    page: int
    page_size: int