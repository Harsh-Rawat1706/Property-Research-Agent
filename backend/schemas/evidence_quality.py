
from pydantic import BaseModel, Field
from typing import Literal


class EvidenceQuality(BaseModel):

    evidence_id: str

    source_type: Literal[
        "government",
        "news",
        "commercial",
        "unknown"
    ]

    source_score: int = Field(ge=0, le=40)

    freshness_score: int = Field(ge=0, le=25)

    relevance_score: int = Field(default=0, ge=0, le=10)

    completeness_score: int = Field(ge=0, le=25)

    total_score: int = Field(ge=0, le=100)

    quality_level: Literal[
        "high",
        "medium",
        "low"
    ]

    warnings: list[str] = Field(
        default_factory=list
    )
