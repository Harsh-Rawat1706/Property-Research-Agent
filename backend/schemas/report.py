
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.schemas.evidence_quality import EvidenceQuality
from backend.schemas.price_validation import (
    LocalityPriceValidation,
    PriceEvidence,
)


class ResearchFinding(BaseModel):

    category: Literal[
        "property_market",
        "infrastructure",
        "connectivity"
    ]

    finding: str

    evidence_ids: list[str] = Field(
        min_length=1
    )

    confidence: Literal[
        "high",
        "medium",
        "low"
    ]

    infrastructure_status: Literal[
        "proposed",
        "approved",
        "under_construction",
        "operational",
        "unknown",
    ] | None = None

    limitations: list[str] = Field(
        default_factory=list
    )


class ReportRisk(BaseModel):
    title: str
    category: Literal[
        "financial",
        "legal",
        "location",
        "market",
        "infrastructure",
        "data",
    ]
    severity: Literal["low", "medium", "high", "unknown"]
    evidence: str = ""
    potential_impact: str = ""
    verification_action: str = ""


class ScenarioAnalysis(BaseModel):
    name: Literal["optimistic", "base", "downside"]
    label: str
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class InfrastructureProject(BaseModel):
    name: str
    location: str = ""
    relevance: str = ""
    authority: str = ""
    status: Literal[
        "operational",
        "under_construction",
        "approved",
        "proposed",
        "announced",
        "unknown",
    ] = "unknown"
    source_url: str | None = None
    publication_date: str | None = None
    uncertainty: str = ""


class ResearchReport(BaseModel):

    locality: str

    city: str

    executive_summary: str

    findings: list[ResearchFinding]

    overall_risks: list[str]

    data_gaps: list[str]

    disclaimer: str

    investment_profile: dict[str, Any] = Field(default_factory=dict)

    research_methodology: str = ""

    locality_rankings: list[dict[str, Any]] = Field(default_factory=list)

    property_listing_evidence: list[PriceEvidence] = Field(
        default_factory=list
    )

    budget_compatibility: list[LocalityPriceValidation] = Field(
        default_factory=list
    )

    infrastructure_analysis: list[ResearchFinding] = Field(
        default_factory=list
    )

    connectivity_analysis: list[ResearchFinding] = Field(
        default_factory=list
    )

    evidence_quality: list[EvidenceQuality] = Field(default_factory=list)

    recommendations: list[str] = Field(default_factory=list)

    sources: list[dict[str, Any]] = Field(default_factory=list)

    report_id: str = ""
    generated_at: str = ""
    report_status: Literal[
        "final",
        "provisional",
        "insufficient_data",
    ] = "provisional"
    verdict: Literal[
        "PROMISING OPPORTUNITY",
        "CONDITIONAL OPPORTUNITY",
        "HIGH RISK",
        "INSUFFICIENT DATA",
    ] = "INSUFFICIENT DATA"
    verdict_reasons: list[str] = Field(default_factory=list)
    investment_recommendation: Literal[
        "INVEST",
        "CONDITIONAL_INVEST",
        "DO_NOT_INVEST",
        "INSUFFICIENT_DATA",
    ] = "INSUFFICIENT_DATA"
    investment_score_percent: int = Field(
        default=0,
        ge=0,
        le=100,
    )
    critical_missing_information: list[str] = Field(default_factory=list)
    risks: list[ReportRisk] = Field(default_factory=list)
    scenarios: list[ScenarioAnalysis] = Field(default_factory=list)
    due_diligence_checklist: list[str] = Field(default_factory=list)
