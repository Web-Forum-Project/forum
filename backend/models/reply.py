from datetime import datetime 
from typing import Literal 

from pydantic import BaseModel, Field 

class ReplyCreate(BaseModel):
    content: str = Field(min_length=2, max_length=8192)
class ReplyUpdate(BaseModel):
    content: str = Field(min_length=2, max_length=8192)
class VoteCreate(BaseModel):
    vote: Literal[1, -1] 

class Reply(BaseModel):
    id: int
    content: str
    topic_id: int
    author_id: int 
    # reply_service joins users and selects this; declare it here or the
    # response model silently drops it and the UI falls back to "Member #id".
    author_username: str | None = None
    created_at: datetime
    upvote: int = 0 
    downvote: int = 0 



class ReplyListResponse(BaseModel):
    items: list[Reply]
    total: int
    page: int
    page_size: int


class TopVotedUser(BaseModel):
    user_id: int
    username: str
    upvotes: int
    downvotes: int
    ratio: float


class BestReplyRequest(BaseModel):
    reply_id: int = Field(gt=0)


class BestReplyResponse(BaseModel):
    topic_id: int
    best_reply_id: int | None = None
