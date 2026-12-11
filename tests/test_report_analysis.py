from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.price_validation import (
    LocalityPriceValidation,
    PriceEvidence,
    PriceValidationReport,
)
from backend.services.report_analysis import (
    build_budget_assessments,
    filter_property_price_evidence,
)


def test_budget_analysis_uses_only_matching_property_type_listings():
    apartment = PriceEvidence(
        locality_name="Baner",
        price_text="₹75 lakh",
        price_basis="listing_price",
        price_inr=7_500_000,
        property_type="apartment",
        source_title="Apartment listing",
        source_url="https://example.com/apartment",
        evidence_text="Apartment in Baner for sale.",
    )
    house = PriceEvidence(
        locality_name="Baner",
        price_text="₹90 lakh",
        price_basis="listing_price",
        price_inr=9_000_000,
        property_type="independent_house",
        source_title="House listing",
        source_url="https://example.com/house",
        evidence_text="Independent house in Baner for sale.",
    )
    price_report = PriceValidationReport(
        city="Pune",
        total_localities=1,
        results=[
            LocalityPriceValidation(
                locality_name="Baner",
                city="Pune",
                budget_inr=8_000_000,
                status="WITHIN_BUDGET",
                assessment="Legacy mixed-property assessment.",
                evidence=[apartment, house],
            )
        ],
    )
    preferences = InvestmentPreferences(
        budget_inr=8_000_000,
        preferred_cities=["Pune"],
        preferred_localities=["Baner"],
        property_type="apartment",
        investment_horizon_years=5,
    )

    evidence = filter_property_price_evidence(price_report, preferences)
    assessments = build_budget_assessments(price_report, preferences)

    assert evidence == [apartment]
    assert len(assessments) == 1
    assert assessments[0].status == "WITHIN_BUDGET"
    assert assessments[0].source_urls == ["https://example.com/apartment"]
