
from pydantic import BaseModel, Field
from typing import Literal


class PreferenceExtraction(BaseModel):
    """Extract investment preferences from natural language."""

    budget_inr: int | None = Field(
        default=None,
        gt=0,
        description="Investment budget converted into INR"
    )

    preferred_cities: list[str] | None = None

    preferred_localities: list[str] | None = None

    property_type: Literal[
        "apartment",
        "independent_house",
        "plot",
        "commercial"
    ] | None = None

    investment_horizon_years: int | None = Field(
        default=None,
        gt=0,
        le=30
    )

    risk_tolerance: Literal[
        "low",
        "medium",
        "high"
    ] | None = None

class InvestmentPreferences(BaseModel):

    # Investment budget in Indian Rupees
    budget_inr: int = Field(
        gt=0,
        description="Maximum investment budget in INR"
    )

    # Cities where user wants to invest
    preferred_cities: list[str] = Field(
        min_length=1,
        description="List of preferred Indian cities"
    )

    # Optional locality preferences
    preferred_localities: list[str] = Field(
        default_factory=list,
        description="Preferred localities within selected cities"
    )

    # Type of property
    property_type: Literal[
        "apartment",
        "independent_house",
        "plot",
        "commercial"
    ]

    # Investment duration
    investment_horizon_years: int = Field(
        gt=0,
        le=30,
        description="Expected investment duration in years"
    )

    # Risk appetite
    risk_tolerance: Literal[
        "low",
        "medium",
        "high"
    ] = "medium"
