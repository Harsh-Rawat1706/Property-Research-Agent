import json
from datetime import datetime, timezone

from backend.schemas.evidence_quality import EvidenceQuality
from backend.schemas.research import (
    EvidenceItem,
    ResearchPlan,
    ResearchTask,
    ResearchResult,
)
from backend.schemas.locality import LocalityCandidate
from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.report import ResearchFinding, ResearchReport
from backend.services import evidence_quality, report_generator
from backend.services.research_aggregator import aggregate_research
from backend.services import research_executor
from backend.services.research_planner import create_research_plan
from backend.tools import research_tools


def _plan() -> ResearchPlan:
    return ResearchPlan(
        investment_budget_inr=6_000_000,
        property_type="apartment",
        investment_horizon_years=7,
        tasks=[
            ResearchTask(
                task_id="task-1",
                category="infrastructure",
                locality="Dwarka",
                city="Delhi",
                objective="Research infrastructure",
                search_query="the planned query must be used",
            )
        ],
    )


def test_executor_passes_the_planned_search_query(monkeypatch) -> None:
    received = {}

    class FakeTool:
        def invoke(self, arguments):
            received.update(arguments)
            return '{"results": []}'

    monkeypatch.setitem(
        research_executor.TOOL_REGISTRY,
        "infrastructure",
        FakeTool(),
    )

    results = research_executor.execute_research_plan(_plan())

    assert results[0].status == "success"
    assert received["search_query"] == "the planned query must be used"


def test_research_plan_uses_verified_city_for_explicit_localities() -> None:
    preferences = InvestmentPreferences(
        budget_inr=6_000_000,
        preferred_cities=["Pune", "Mumbai"],
        preferred_localities=["Kothrud"],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium",
    )
    plan = create_research_plan(
        preferences,
        locality_candidates=[
            LocalityCandidate(
                locality_name="Kothrud",
                city="Pune",
                reason="Verified in Pune.",
            ),
        ],
    )

    assert {task.city for task in plan.tasks} == {"Pune"}


def test_aggregator_preserves_source_name_and_publication_date() -> None:
    result = ResearchResult(
        task_id="task-1",
        category="connectivity",
        search_query="Dwarka transit",
        status="success",
        result=json.dumps({
            "results": [{
                "title": "Metro service update",
                "url": "https://news.example/metro-update",
                "content": "Metro service information for Dwarka.",
                "published_date": "2026-10-01T10:00:00Z",
                "score": 0.8,
            }],
        }),
    )

    evidence = aggregate_research([result])[0]

    assert evidence.source_name == "news.example"
    assert evidence.published_at == datetime(
        2026, 10, 1, 10, tzinfo=timezone.utc
    )
    assert evidence.relevance_score == 0.8


def test_tavily_console_output_is_safe_on_cp1252_windows() -> None:
    safe = research_tools.console_safe_text(
        "Dwarka price is ₹60 lakh — available"
    )

    assert safe.isascii()
    assert "\\u20b9" in safe
    assert "\\u2014" in safe


def test_aggregator_handles_malformed_results_container() -> None:
    result = ResearchResult(
        task_id="task-1",
        category="connectivity",
        search_query="Dwarka transit",
        status="success",
        result=json.dumps({"results": {"unexpected": "shape"}}),
    )

    assert aggregate_research([result]) == []


def test_quality_score_uses_relevance_and_warns_when_unavailable() -> None:
    evidence = EvidenceItem(
        evidence_id="evidence-1",
        task_ids=["task-1"],
        categories=["infrastructure"],
        source_url="https://transport.gov.in/project",
        snippet="A project description. " * 15,
        relevance_score=0.9,
        retrieved_at=datetime.now(timezone.utc),
        published_at=datetime.now(timezone.utc),
    )

    report = evidence_quality.evaluate_evidence(evidence)
    assert report.relevance_score == 9
    assert report.total_score == (
        report.source_score
        + report.freshness_score
        + report.relevance_score
        + report.completeness_score
    )

    missing_relevance = evidence.model_copy(update={
        "evidence_id": "evidence-2",
        "relevance_score": None,
    })
    missing_report = evidence_quality.evaluate_evidence(missing_relevance)
    assert missing_report.relevance_score == 0
    assert "Search relevance score unavailable" in missing_report.warnings


def test_report_validation_downgrades_unsupported_confidence(monkeypatch) -> None:
    evidence = EvidenceItem(
        evidence_id="evidence-1",
        task_ids=["task-1"],
        categories=["infrastructure"],
        title="Project update",
        source_url="https://example.com/project",
        source_name="example.com",
        snippet="A proposed project described by a source.",
        retrieved_at=datetime.now(timezone.utc),
    )
    quality = EvidenceQuality(
        evidence_id="evidence-1",
        source_type="unknown",
        source_score=0,
        freshness_score=0,
        relevance_score=0,
        completeness_score=0,
        total_score=0,
        quality_level="low",
    )

    class StubLLM:
        def invoke(self, messages):
            return ResearchReport(
                locality="Dwarka",
                city="Delhi",
                executive_summary="A supported summary.",
                findings=[
                    ResearchFinding(
                        category="infrastructure",
                        finding="A project was proposed.",
                        evidence_ids=["evidence-1"],
                        confidence="high",
                    )
                ],
                overall_risks=[],
                data_gaps=[],
                disclaimer="Research assistance only.",
            )

    monkeypatch.setattr(report_generator, "structured_llm", StubLLM())
    report = report_generator.generate_research_report(
        locality="Dwarka",
        city="Delhi",
        evidence_items=[evidence],
        quality_reports=[quality],
    )

    assert report.findings[0].confidence == "low"
    assert report.findings[0].infrastructure_status == "unknown"
    assert report.sources[0].source_url == "https://example.com/project"


def test_report_without_evidence_does_not_call_llm(monkeypatch) -> None:
    class UnexpectedLLM:
        def invoke(self, messages):
            raise AssertionError("No-evidence reports must be deterministic.")

    monkeypatch.setattr(report_generator, "structured_llm", UnexpectedLLM())
    report = report_generator.generate_research_report(
        locality="Dwarka",
        city="Delhi",
        evidence_items=[],
        quality_reports=[],
    )

    assert report.findings == []
    assert "No research evidence" in report.executive_summary
