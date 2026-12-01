
from backend.services.locality_discovery import discover_localities

from backend.schemas.preferences import InvestmentPreferences


def main():

    preferences = InvestmentPreferences(
        budget_inr=6000000,
        preferred_cities=["Delhi"],
        preferred_localities=[],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium"
    )

    result = discover_localities(preferences)

    print("\n========== LOCALITY DISCOVERY RESULT ==========")

    print("City:", result.city)

    print("Total candidates:", len(result.candidates))

    for candidate in result.candidates:

        print("\nLocality:", candidate.locality_name)

        print("City:", candidate.city)

        print("Reason:", candidate.reason)

        print("Evidence URLs:")

        for url in candidate.evidence_urls:

            print("-", url)

    print("\n========== TEST COMPLETED ==========")


if __name__ == "__main__":
    main()
