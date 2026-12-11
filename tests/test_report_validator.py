from datetime import datetime, timezone

from datetime import datetime, timezone

from backend.schemas.report import ResearchReport
from backend.schemas.report import InfrastructureProject
from backend.schemas.price_validation import LocalityPriceValidation
from backend.schemas.research import EvidenceItem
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
    assert validated.scenarios == []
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
    evidence_specs = [
        (
            "market-1",
            "property_market",
            "Dwarka apartment listings",
            "Apartment sale listings are available in Dwarka.",
        ),
        (
            "market-2",
            "property_market",
            "Dwarka apartment market",
            "Apartment homes are listed for sale in Dwarka.",
        ),
        (
            "infra-1",
            "infrastructure",
            "Dwarka metro construction",
            "Metro line construction is under construction in Dwarka.",
        ),
        (
            "connectivity-1",
            "connectivity",
            "Dwarka metro service",
            "Metro trains connect Dwarka to central Delhi.",
        ),
        (
            "connectivity-2",
            "connectivity",
            "Dwarka transit",
            "Dwarka has metro connectivity to central Delhi.",
        ),
    ]
    evidence = [
        EvidenceItem(
            evidence_id=evidence_id,
            task_ids=[f"task-{index}"],
            categories=[category],
            title=title,
            source_url=f"https://example.com/source-{index}",
            snippet=snippet,
            retrieved_at=datetime.now(timezone.utc),
        )
        for index, (evidence_id, category, title, snippet)
        in enumerate(evidence_specs)
    ]
    report = ResearchReport(
        locality="Dwarka",
        city="Delhi",
        executive_summary="Complete property and locality evidence.",
        findings=[
            {
                "category": "property_market",
                "finding": "Apartment sale listings are available in Dwarka.",
                "evidence_ids": ["market-1", "market-2"],
                "confidence": "medium",
            },
            {
                "category": "infrastructure",
                "finding": "Metro line construction is under construction in Dwarka.",
                "evidence_ids": ["infra-1"],
                "confidence": "medium",
                "infrastructure_status": "under_construction",
            },
            {
                "category": "connectivity",
                "finding": "Metro trains connect Dwarka to central Delhi.",
                "evidence_ids": ["connectivity-1", "connectivity-2"],
                "confidence": "medium",
            },
        ],
        overall_risks=[],
        data_gaps=[],
        disclaimer="Research assistance only.",
        investment_profile={"property_type": "apartment"},
        sources=[
            {
                "evidence_id": item.evidence_id,
                "source_url": str(item.source_url),
                "information_used": item.snippet,
            }
            for item in evidence
        ],
        locality_rankings=[
            {
                "locality_name": "Dwarka",
                "score": 82,
                "is_score_complete": True,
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

    validated = validate_and_enrich_report(report, evidence)

    assert validated.investment_recommendation == "INVEST"
    assert 75 <= validated.investment_score_percent <= 100


def test_conflicting_infrastructure_statuses_are_labeled_unknown():
    evidence = [
        EvidenceItem(
            evidence_id="project-construction",
            task_ids=["task-1"],
            categories=["infrastructure"],
            title="Metro Line 5 construction update",
            source_url="https://example.com/construction",
            snippet="Metro Line 5 is under construction.",
            retrieved_at=datetime.now(timezone.utc),
        ),
        EvidenceItem(
            evidence_id="project-operational",
            task_ids=["task-2"],
            categories=["infrastructure"],
            title="Metro Line 5 operational report",
            source_url="https://example.com/operational",
            snippet="Metro Line 5 is operational.",
            retrieved_at=datetime.now(timezone.utc),
        ),
    ]
    report = ResearchReport(
        locality="Baner",
        city="Pune",
        executive_summary="Project status needs verification.",
        findings=[],
        overall_risks=[],
        data_gaps=[],
        disclaimer="Research assistance only.",
        infrastructure_projects=[
            InfrastructureProject(
                name="Metro Line 5",
                status="under_construction",
                evidence_ids=[
                    "project-construction",
                    "project-operational",
                ],
            )
        ],
    )

    validated = validate_and_enrich_report(report, evidence)

    assert len(validated.infrastructure_projects) == 1
    assert validated.infrastructure_projects[0].status == "unknown"
    assert validated.infrastructure_projects[0].status_conflict is True


def test_negated_infrastructure_status_and_uncited_metadata_are_rejected():
    evidence = EvidenceItem(
        evidence_id="project-status",
        task_ids=["task-1"],
        categories=["infrastructure"],
        title="Metro Line 6 status",
        source_url="https://example.com/metro",
        snippet="Metro Line 6 is not yet operational in Pune.",
        retrieved_at=datetime.now(timezone.utc),
    )
    report = ResearchReport(
        locality="Baner",
        city="Pune",
        executive_summary="Project status needs verification.",
        findings=[],
        overall_risks=[],
        data_gaps=[],
        disclaimer="Research assistance only.",
        infrastructure_projects=[
            InfrastructureProject(
                name="Metro Line 6",
                location="Baner",
                status="operational",
                source_url="https://example.com/unrelated",
                evidence_ids=["project-status"],
            )
        ],
    )

    validated = validate_and_enrich_report(report, [evidence])
    project = validated.infrastructure_projects[0]

    assert project.status == "unknown"
    assert project.location == ""
    assert project.source_url is None
