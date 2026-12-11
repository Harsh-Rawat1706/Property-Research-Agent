from datetime import datetime, timezone

from backend.schemas.evidence_quality import EvidenceQuality
from backend.schemas.report import EvidenceClaim, ResearchReport
from backend.schemas.research import EvidenceItem, ResearchPlan, ResearchTask
from backend.services import report_preparation


def _evidence(
    evidence_id: str,
    title: str,
    snippet: str,
    url: str,
    category: str = "property_market",
) -> EvidenceItem:
    return EvidenceItem(
        evidence_id=evidence_id,
        task_ids=["task-1"],
        categories=[category],
        title=title,
        source_url=url,
        source_name="Public source",
        snippet=snippet,
        retrieved_at=datetime.now(timezone.utc),
    )


def _quality(evidence_id: str, level: str = "high") -> EvidenceQuality:
    return EvidenceQuality(
        evidence_id=evidence_id,
        source_type="government",
        source_score=35,
        freshness_score=24,
        relevance_score=9,
        completeness_score=20,
        total_score=88,
        quality_level=level,
    )


def test_filter_requires_matching_locality_and_city_and_discards_low_quality():
    in_scope = _evidence(
        "dwarka",
        "Dwarka Sector 10 Delhi residential area",
        "Dwarka Sector 10 in Delhi has metro connectivity.",
        "https://example.com/dwarka",
        "connectivity",
    )
    wrong_city = _evidence(
        "expressway",
        "Dwarka Expressway Gurugram corridor",
        "Dwarka Expressway in Gurugram has new development.",
        "https://example.com/expressway",
    )
    low_quality = _evidence(
        "low",
        "Dwarka Sector 10 Delhi residential property",
        "Dwarka Sector 10 in Delhi has many apartments.",
        "https://example.com/low",
    )

    selected = report_preparation.filter_investor_evidence(
        locality="Dwarka Sector 10",
        city="New Delhi",
        evidence_items=[in_scope, wrong_city, low_quality],
        quality_reports=[
            _quality("dwarka"),
            _quality("expressway"),
            _quality("low", "low"),
        ],
    )

    assert selected == [in_scope]


def test_scoped_research_task_allows_city_omission_but_rejects_ncr_conflict():
    task_scoped = _evidence(
        "task-scoped",
        "Dwarka Sector 10 transport access",
        "Dwarka Sector 10 has metro connectivity and nearby public facilities.",
        "https://example.com/task-scoped",
        "connectivity",
    )
    conflicting_city = _evidence(
        "conflict",
        "Dwarka Sector 10 Gurugram property",
        "Dwarka Sector 10 in Gurugram has residential development.",
        "https://example.com/conflict",
    )
    plan = ResearchPlan(
        investment_budget_inr=6_000_000,
        property_type="apartment",
        investment_horizon_years=7,
        tasks=[
            ResearchTask(
                task_id="task-1",
                category="connectivity",
                locality="Dwarka Sector 10",
                city="New Delhi",
                objective="Research connectivity",
                search_query="Dwarka Sector 10 New Delhi metro connectivity",
            )
        ],
    )

    selected = report_preparation.filter_investor_evidence(
        locality="Dwarka Sector 10",
        city="New Delhi",
        evidence_items=[task_scoped, conflicting_city],
        quality_reports=[_quality("task-scoped"), _quality("conflict")],
        research_plan=plan,
    )

    assert selected == [task_scoped]


def test_brief_drops_claims_not_supported_by_scoped_evidence(monkeypatch):
    evidence = _evidence(
        "dwarka",
        "Dwarka Sector 10 Delhi connectivity",
        "Dwarka Sector 10 in Delhi has metro connectivity and a major road corridor.",
        "https://example.com/dwarka",
        "connectivity",
    )
    brief = report_preparation.InvestorBrief(
        overview=EvidenceClaim(
            text=(
                "Dwarka Sector 10 in Delhi has metro connectivity and a "
                "major road corridor."
            ),
            evidence_ids=["dwarka"],
        ),
        advantages=[
            EvidenceClaim(
                text="Guaranteed returns will double within one year.",
                evidence_ids=["dwarka"],
            )
        ],
    )

    class FakeBriefLLM:
        def invoke(self, messages):
            return brief

    monkeypatch.setattr(report_preparation, "brief_llm", FakeBriefLLM())
    report = ResearchReport(
        locality="Dwarka Sector 10",
        city="New Delhi",
        executive_summary="Summary",
        findings=[],
        overall_risks=[],
        data_gaps=[],
        disclaimer="Research assistance only.",
    )

    result = report_preparation.prepare_investor_brief(
        report=report,
        locality="Dwarka Sector 10",
        city="New Delhi",
        evidence_items=[evidence],
        quality_reports=[_quality("dwarka")],
    )

    assert result.overview is not None
    assert result.advantages == []
    assert [source.source_url for source in result.sources] == [
        "https://example.com/dwarka"
    ]


def test_brief_uses_supported_source_extract_when_model_claims_are_rejected(monkeypatch):
    evidence = _evidence(
        "dwarka",
        "Dwarka Sector 10 Delhi residential property",
        "Dwarka Sector 10 in Delhi has metro connectivity and nearby public facilities.",
        "https://example.com/dwarka",
        "connectivity",
    )

    class FakeBriefLLM:
        def invoke(self, messages):
            return report_preparation.InvestorBrief(
                overview=EvidenceClaim(
                    text="Guaranteed returns will double within one year.",
                    evidence_ids=["dwarka"],
                )
            )

    monkeypatch.setattr(report_preparation, "brief_llm", FakeBriefLLM())
    report = ResearchReport(
        locality="Dwarka Sector 10",
        city="New Delhi",
        executive_summary="Summary",
        findings=[],
        overall_risks=[],
        data_gaps=[],
        disclaimer="Research assistance only.",
    )

    result = report_preparation.prepare_investor_brief(
        report=report,
        locality="Dwarka Sector 10",
        city="New Delhi",
        evidence_items=[evidence],
        quality_reports=[_quality("dwarka")],
    )

    assert result.connectivity
    assert "metro connectivity" in result.connectivity[0].text
    assert result.sources
