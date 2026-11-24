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
    created_at: datetime
    upvote = int = 0 
    downvote = int = 0 

