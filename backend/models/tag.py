from backend.models.topic import Topic
from backend.models.user import StrictModel
from typing import Literal 
from pydantic import BaseModel, field_validator  

TagStatus = Literal["pending", "approved"] 

MIN_TAG_LENGTH = 3 
MAX_TAG_LENGTH = 16 
MIN_TAGS_PER_TOPIC = 1
MAX_TAGS_PER_TOPIC = 8

def normalize_tag_name(name: str) -> str:
    name = name.strip().lower()
    if not MIN_TAG_LENGTH <= len(name) <= MAX_TAG_LENGTH:
        raise ValueError(f"Tag name must be between {MIN_TAG_LENGTH} and {MAX_TAG_LENGTH} characters")
    if any(ch.isspace() for ch in name):
        raise ValueError("Tag name cannot contain whitespace")
    return name


class TagCreate(StrictModel):
    #User request tag name to be created, admin create directly 
        name: str 
        _normalize = field_validator("name")(normalize_tag_name)

class TagUpdate(StrictModel):
    
        name: str | None = None 
        status: Literal["approved"] | None = None
        
        @field_validator("name")    
        @classmethod
        def _normalize(cls, v: str | None) -> str | None:
            return None if v is None else normalize_tag_name(v)
        
        def changes(self) -> dict:
            return {key: value for key, value in self.model_dump().items() if value is not None}
        
class TopicTagsUpdate(StrictModel):
    """Body for replacing all tags of a topic."""
    tags: list[str]

    @field_validator("tags")
    @classmethod
    def _normalize_and_count(cls, values: list[str]) -> list[str]:
        # 1. normalize every name, 2. remove duplicates but keep the order
        names = list(dict.fromkeys(normalize_tag_name(v) for v in values))
        # 3. count AFTER removing duplicates: ["sql", "SQL"] is one tag
        if not MIN_TAGS_PER_TOPIC <= len(names) <= MAX_TAGS_PER_TOPIC:
            raise ValueError(
                f"A topic must have between {MIN_TAGS_PER_TOPIC} and "
                f"{MAX_TAGS_PER_TOPIC} different tags"
            )
        # 4. return the cleaned list; this is what the router receives
        return names 


class TagResponse(BaseModel):
    id: int 
    name: str 
    status: TagStatus
    requested_by: int | None = None


def normalize_tag_filter(values: list[str]) -> list[str]:
    """Clean the ?tag= values of the topic filter: normalized, no duplicates, 1-8 of them."""
    names = list(dict.fromkeys(normalize_tag_name(v) for v in values))
    if not MIN_TAGS_PER_TOPIC <= len(names) <= MAX_TAGS_PER_TOPIC:
        raise ValueError(
            f"Filter by between {MIN_TAGS_PER_TOPIC} and {MAX_TAGS_PER_TOPIC} different tags"
        )
    return names


class TaggedTopic(Topic):
    """A topic in the tag filter results, with its tag names."""
    tags: list[str] = []
