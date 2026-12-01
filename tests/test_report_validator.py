from backend.schemas.report import ResearchReport
from backend.schemas.price_validation import LocalityPriceValidation
from backend.services.report_validator import validate_and_enrich_report


def test_insufficient_price_evidence_is_not_promising():
    report = ResearchReport(
        locality="Dwarka Sector 10",
        city="Delhi",
        executive_summary="No validated price evidence is available.",
        findings=[],
        overall_risks=["Insufficient market evidence."],
        data_gaps=["No property market evidence was available."],
        disclaimer="Research assistance only.",
        investment_profile={
            "budget_inr": 9_900_000,
            "preferred_cities": ["Delhi"],
            "preferred_localities": ["Dwarka Sector 10"],
            "property_type": "independent_house",
            "investment_horizon_years": 7,
            "risk_tolerance": "medium",
        },
        budget_compatibility=[
            LocalityPriceValidation(
                locality_name="Dwarka Sector 10",
                city="Delhi",
                budget_inr=9_900_000,
                status="INSUFFICIENT_DATA",
                assessment="Locality-specific evidence was insufficient.",
            )
        ],
    )

    validated = validate_and_enrich_report(report)

    assert validated.verdict == "INSUFFICIENT DATA"
    assert validated.report_status == "insufficient_data"
    assert validated.report_id
    assert validated.generated_at
    assert validated.investment_recommendation == "INSUFFICIENT_DATA"
    assert 0 <= validated.investment_score_percent <= 20
    assert validated.scenarios
    assert any(risk.category == "financial" for risk in validated.risks)


def test_plot_adds_land_due_diligence_risk():
    report = ResearchReport(
        locality="Bhaniwala",
        city="Dehradun",
        executive_summary="Limited plot evidence.",
        findings=[],
        overall_risks=[],
        data_gaps=["Title and land-use evidence missing."],
        disclaimer="Research assistance only.",
        investment_profile={"property_type": "plot"},
    )

    validated = validate_and_enrich_report(report)

    assert any(risk.category == "legal" for risk in validated.risks)
    assert any("title" in item.lower() for item in validated.due_diligence_checklist)


def test_complete_report_returns_invest_percentage():
    report = ResearchReport(
        locality="Dwarka",
        city="Delhi",
        executive_summary="Complete property and locality evidence.",
        findings=[],
        overall_risks=[],
        data_gaps=[],
        disclaimer="Research assistance only.",
        investment_profile={"property_type": "apartment"},
        sources=[
            {"source_url": f"https://example.com/source-{index}"}
            for index in range(5)
        ],
        locality_rankings=[
            {
                "locality_name": "Dwarka",
                "score": 82,
                "data_completeness": {
                    "percentage": 100,
                },
            }
        ],
        budget_compatibility=[
            LocalityPriceValidation(
                locality_name="Dwarka",
                city="Delhi",
                budget_inr=6_000_000,
                status="WITHIN_BUDGET",
                assessment="A suitable listing was identified.",
            )
        ],
    )

    validated = validate_and_enrich_report(report)

    assert validated.investment_recommendation == "INVEST"
    assert 75 <= validated.investment_score_percent <= 100
