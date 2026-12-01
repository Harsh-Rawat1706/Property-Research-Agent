from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class CreateResearchSessionRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        title = value.strip()
        if not title:
            raise ValueError("Title cannot be blank.")
        return title


class GenerateResearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=20_000)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        query = value.strip()
        if not query:
            raise ValueError("Query cannot be blank.")
        return query


class ResearchSessionResponse(BaseModel):
    session_id: UUID
    thread_id: str
    user_id: UUID
    title: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class ResearchSessionHistoryItem(BaseModel):
    session_id: UUID
    thread_id: str
    title: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class ResearchSessionListResponse(BaseModel):
    items: list[ResearchSessionHistoryItem]
    limit: int
    offset: int
    total: int
