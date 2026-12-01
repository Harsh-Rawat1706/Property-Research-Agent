
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, field_serializer


class ResearchTask(BaseModel):
    task_id: str

    category: Literal[
        "property_market",
        "infrastructure",
        "connectivity"
    ]

    locality: str
    city: str

    objective: str
    search_query: str


class ResearchPlan(BaseModel):

    investment_budget_inr: int

    property_type: str

    investment_horizon_years: int

    tasks: list[ResearchTask] = Field(
        min_length=1
    )


class ResearchResult(BaseModel):

    task_id: str

    category: Literal[
        "property_market",
        "infrastructure",
        "connectivity"
    ]

    search_query: str

    status: Literal[
        "success",
        "failed"
    ]

    result: str | None = None

    error: str | None = None


class EvidenceItem(BaseModel):

    evidence_id: str

    task_ids: list[str]

    categories: list[
        Literal[
            "property_market",
            "infrastructure",
            "connectivity"
        ]
    ]

    title: str | None = None

    source_url: HttpUrl | None = None

    source_name: str | None = None

    snippet: str

    relevance_score: float | None = None

    retrieved_at: datetime

    published_at: datetime | None = None

    @field_serializer("source_url", when_used="always")
    def serialize_source_url(self, value: HttpUrl | None) -> str | None:
        return str(value) if value is not None else None
