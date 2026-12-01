
from backend.schemas.preferences import InvestmentPreferences
from pydantic import ValidationError


# Valid user preferences
preferences = InvestmentPreferences(
    budget_inr=5000000,
    preferred_cities=["Delhi"],
    preferred_localities=["Dwarka"],
    property_type="apartment",
    investment_horizon_years=5,
    risk_tolerance="medium"
)

print("VALID PREFERENCES")
print(preferences)

print("\nAs Dictionary:")
print(preferences.model_dump())


# Test invalid budget
try:
    invalid_preferences = InvestmentPreferences(
        budget_inr=-500000,
        preferred_cities=["Delhi"],
        property_type="apartment",
        investment_horizon_years=5
    )

except ValidationError as error:
    print("\nVALIDATION ERROR:")
    print(error)
