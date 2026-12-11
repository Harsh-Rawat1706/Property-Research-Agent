from types import SimpleNamespace
from datetime import datetime, timezone

from backend.agents import post_research_nodes
from backend.schemas.evidence_quality import EvidenceQuality
from backend.schemas.price_validation import (
    LocalityPriceValidation,
    PriceValidationReport,
)
from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.research import (
    EvidenceItem,
    ResearchPlan,
    ResearchTask,
)
from backend.services.locality_ranker import rank_localities


def _price_result(locality: str, status: str) -> LocalityPriceValidation:
    return LocalityPriceValidation(
        locality_name=locality,
        city="Delhi",
        budget_inr=6_000_000,
        status=status,
        assessment="Test assessment",
    )


def _research_plan() -> ResearchPlan:
    tasks = []
    task_id = 1
    for locality in ("Dwarka", "Rohini"):
        for category in ("infrastructure", "connectivity"):
            tasks.append(
                ResearchTask(
                    task_id=f"TASK_{task_id}",
                    category=category,
                    locality=locality,
                    city="Delhi",
                    objective="Research locality",
                    search_query=f"{category} near {locality}",
                )
            )
            task_id += 1
    return ResearchPlan(
        investment_budget_inr=6_000_000,
        property_type="apartment",
        investment_horizon_years=5,
        tasks=tasks,
    )


def _evidence(evidence_id: str, task_id: str, category: str) -> EvidenceItem:
    return EvidenceItem(
        evidence_id=evidence_id,
        task_ids=[task_id],
        categories=[category],
        title="Research evidence",
        source_url="https://example.com/research",
        snippet="Research evidence from a source.",
        retrieved_at=datetime.now(timezone.utc),
    )


def _quality(evidence_id: str, score: int) -> EvidenceQuality:
    return EvidenceQuality(
        evidence_id=evidence_id,
        source_type="government",
        source_score=min(score, 40),
        freshness_score=min(max(score - 40, 0), 25),
        relevance_score=min(max(score - 65, 0), 10),
        completeness_score=min(max(score - 75, 0), 25),
        total_score=score,
        quality_level="high" if score >= 75 else "medium",
    )


def test_scoring_uses_budget_and_quality_reports() -> None:
    ranked = rank_localities(
        PriceValidationReport(
            city="Delhi",
            total_localities=1,
            results=[_price_result("Dwarka", "WITHIN_BUDGET")],
        ),
        _research_plan(),
        [
            _evidence("infra", "TASK_1", "infrastructure"),
            _evidence("connect", "TASK_2", "connectivity"),
        ],
        [_quality("infra", 80), _quality("connect", 60)],
    )

    result = ranked[0]
    assert result["component_scores"] == {
        "budget_compatibility": 40,
        "infrastructure": 16,
        "connectivity": 12,
        "evidence_quality": 14,
    }
    assert result["score"] == 82
    assert result["is_score_complete"] is True
    assert result["data_completeness"]["percentage"] == 100


def test_results_are_sorted_by_score_descending() -> None:
    ranked = rank_localities(
        PriceValidationReport(
            city="Delhi",
            total_localities=2,
            results=[
                _price_result("Rohini", "ABOVE_BUDGET"),
                _price_result("Dwarka", "WITHIN_BUDGET"),
            ],
        ),
        _research_plan(),
        [
            _evidence("infra-d", "TASK_1", "infrastructure"),
            _evidence("connect-d", "TASK_2", "connectivity"),
            _evidence("infra-r", "TASK_3", "infrastructure"),
            _evidence("connect-r", "TASK_4", "connectivity"),
        ],
        [
            _quality("infra-d", 80),
            _quality("connect-d", 80),
            _quality("infra-r", 80),
            _quality("connect-r", 80),
        ],
    )

    assert [item["locality_name"] for item in ranked] == ["Dwarka", "Rohini"]
    assert ranked[1]["component_scores"]["budget_compatibility"] == 0


def test_missing_evidence_and_insufficient_budget_data_are_flagged() -> None:
    ranked = rank_localities(
        PriceValidationReport(
            city="Delhi",
            total_localities=1,
            results=[_price_result("Dwarka", "INSUFFICIENT_DATA")],
        ),
        _research_plan(),
        [],
        [],
    )

    result = ranked[0]
    assert result["score"] == 0
    assert result["insufficient_evidence"] is True
    assert result["is_score_complete"] is False
    assert result["data_completeness"]["percentage"] == 0
    assert set(result["data_completeness"]["missing_components"]) == {
        "budget_compatibility",
        "infrastructure",
        "connectivity",
        "evidence_quality",
    }


def test_report_generation_returns_only_top_five_ranked_localities(
    monkeypatch,
) -> None:
    rankings = [
        {"locality_name": f"Locality {index}", "score": 100 - index}
        for index in range(7)
    ]
    captured = {}
    monkeypatch.setattr(
        post_research_nodes,
        "rank_localities",
        lambda **kwargs: rankings,
    )

    def fake_generate_report(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(executive_summary="Top localities.")

    monkeypatch.setattr(
        post_research_nodes,
        "generate_research_report",
        fake_generate_report,
    )
    preferences = InvestmentPreferences(
        budget_inr=6_000_000,
        preferred_cities=["Pune"],
        preferred_localities=[],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium",
    )

    result = post_research_nodes.report_generation_node({
        "preferences": preferences,
        "price_validation_report": object(),
        "research_plan": object(),
        "evidence_items": [],
        "quality_reports": [],
        "research_results": [],
    })

    assert result["locality_rankings"] == rankings[:5]
    assert captured["locality_rankings"] == rankings[:5]
