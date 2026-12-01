
from backend.schemas.preferences import InvestmentPreferences
from backend.services.locality_discovery import discover_localities
from backend.services.price_validator import validate_locality_prices


def main() -> None:
    preferences = InvestmentPreferences(
        budget_inr=6000000,
        preferred_cities=["Delhi"],
        preferred_localities=[],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium"
    )
    discovery_result = discover_localities(preferences)
    print("\nDiscovered localities:")
    for candidate in discovery_result.candidates:
        print(candidate.locality_name)

    price_report = validate_locality_prices(
        preferences=preferences,
        candidates=discovery_result.candidates
    )
    for result in price_report.results:
        if result.locality_name.lower() == "bamnoli":
            for evidence in result.evidence:
                print("\n========== RAW EVIDENCE ==========")
                print("Price:", evidence.price_text)
                print("Price INR:", evidence.price_inr)
                print("Evidence text:", evidence.evidence_text)
                print("Source title:", evidence.source_title)
                print("Source URL:", evidence.source_url)


if __name__ == "__main__":
    main()

