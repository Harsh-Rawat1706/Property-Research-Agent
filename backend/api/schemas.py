from typing import Any

from pydantic import BaseModel, Field

from backend.schemas.research_session import (
    ResearchSessionHistoryItem,
    ResearchSessionListResponse,
    ResearchSessionResponse,
)


class StartResearchRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=36)
    query: str = Field(min_length=1, max_length=20_000)


class ResumeClarificationRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=20_000)


class ResearchResponse(BaseModel):
    thread_id: str
    status: str
    message: str | None = None
    preferences: dict[str, Any] | None = None
    missing_fields: list[str] = Field(default_factory=list)
    locality_rankings: list[dict[str, Any]] | None = None
    report: dict[str, Any] | None = None
    errors: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    application: str
    database_status: str
    persistence_initialized: bool


class PreferencesResponse(BaseModel):
    user_id: str
    preferences: dict[str, Any]


class ResearchSessionDetailResponse(ResearchSessionResponse):
    research: ResearchResponse | None = None
