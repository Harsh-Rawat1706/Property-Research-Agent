
from backend.schemas.preferences import PreferenceExtraction

from backend.services.completeness_checker import (
    check_completeness
)


# CASE 1: Incomplete preferences
incomplete = PreferenceExtraction(
    budget_inr=5000000,
    preferred_cities=["Delhi"]
)

result = check_completeness(incomplete)

print("CASE 1: INCOMPLETE")
print("Complete:", result["is_complete"])
print("Missing:", result["missing_fields"])


# CASE 2: Complete preferences
complete = PreferenceExtraction(
    budget_inr=5000000,
    preferred_cities=["Delhi"],
    preferred_localities=["Dwarka"],
    property_type="apartment",
    investment_horizon_years=5,
    risk_tolerance="medium"
)

result = check_completeness(complete)

print("\nCASE 2: COMPLETE")
print("Complete:", result["is_complete"])
print("Preferences:", result["preferences"])

if result["preferences"]:
    print(
        "As Dictionary:",
        result["preferences"].model_dump()
    )
