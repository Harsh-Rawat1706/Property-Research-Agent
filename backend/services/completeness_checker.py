
from backend.schemas.preferences import (
    PreferenceExtraction,
    InvestmentPreferences
)


def check_completeness(
    extracted: PreferenceExtraction
) -> dict:

    # 1. Define mandatory fields
    required_fields = {
        "budget_inr": "Your investment budget",
        "preferred_cities": "Your preferred city",
        "property_type": "Your preferred property type",
        "investment_horizon_years": "Your investment horizon"
    }

    # 2. Identify missing fields
    missing_fields = []

    for field, description in required_fields.items():

        value = getattr(extracted, field)

        if value is None or value == []:
            missing_fields.append(description)

    # 3. If information is incomplete
    if missing_fields:

        return {
            "is_complete": False,
            "missing_fields": missing_fields,
            "preferences": None
        }

    # 4. Convert extracted data into validated preferences
    preference_data = extracted.model_dump(
        exclude_none=True
    )

    preferences = InvestmentPreferences(
        **preference_data
    )

    return {
        "is_complete": True,
        "missing_fields": [],
        "preferences": preferences
    }
