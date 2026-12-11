
from typing import Literal

from pydantic import BaseModel, Field


class PriceEvidence(BaseModel):
    locality_name: str

    # Actual price information extracted from the source
    price_text: str

    # Classification of the price information
    price_basis: Literal[
        "listing_price",
        "average_price",
        "price_per_sqft",
        "unknown"
    ]

    # Parsed price in INR, if explicitly available
    price_inr: int | None = Field(
        default=None,
        gt=0
    )

    # Property details
    property_type: str | None = None
    bedrooms: int | None = Field(
        default=None,
        gt=0
    )

    area_sqft: float | None = Field(
        default=None,
        gt=0
    )
    area_text: str | None = None

    # Exact source information
    source_title: str
    source_url: str
    evidence_text: str


class LocalityPriceValidation(BaseModel):

    locality_name: str
    city: str

    budget_inr: int

    status: Literal[
        "WITHIN_BUDGET",
        "ABOVE_BUDGET",
        "INSUFFICIENT_DATA"
    ]

    evidence: list[PriceEvidence] = Field(
        default_factory=list
    )

    assessment: str

    extraction_error: str | None = None

    search_error: str | None = None


class PriceValidationReport(BaseModel):

    city: str

    total_localities: int

    results: list[LocalityPriceValidation] = Field(
        default_factory=list
    )
