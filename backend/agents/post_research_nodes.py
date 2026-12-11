from backend.agents.state import EstateIQState

from backend.services.research_aggregator import (
    aggregate_research
)

from backend.services.evidence_quality import (
    evaluate_evidence
)

from backend.services.report_generator import (
    generate_research_report
)
from backend.services.locality_ranker import rank_localities
from langchain_core.messages import AIMessage


# NODE 5: Aggregate evidence
def evidence_aggregation_node(state: EstateIQState):

    print("\n[Node] Aggregating research evidence...")

    results = state["research_results"]

    evidence_items = aggregate_research(results)

    print("Unique evidence items:", len(evidence_items))

    return {
        "evidence_items": evidence_items
    }


# NODE 6: Evaluate evidence quality
def evidence_quality_node(state: EstateIQState):

    print("\n[Node] Evaluating evidence quality...")

    evidence_items = state["evidence_items"]

    quality_reports = [
        evaluate_evidence(item)
        for item in evidence_items
    ]

    print("Evidence evaluated:", len(quality_reports))

    return {
        "quality_reports": quality_reports
    }


# NODE 7: Generate final report
def report_generation_node(state: EstateIQState):

    print("\n[Node] Generating EstateIQ report...")

    preferences = state["preferences"]

    city = preferences.preferred_cities[0]

    rankings = rank_localities(
        price_validation_report=state["price_validation_report"],
        research_plan=state["research_plan"],
        evidence_items=state["evidence_items"],
        quality_reports=state["quality_reports"],
    ) if state.get("price_validation_report") and state.get("research_plan") else []
    rankings = rankings[:5]
    locality = (
        preferences.preferred_localities[0]
        if preferences.preferred_localities
        else (
            rankings[0]["locality_name"]
            if rankings
            else state["research_plan"].tasks[0].locality
        )
    )

    report = generate_research_report(
        locality=locality,
        city=city,
        evidence_items=state["evidence_items"],
        quality_reports=state["quality_reports"],
        preferences=preferences,
        price_validation_report=state.get("price_validation_report"),
        locality_rankings=rankings,
        research_plan=state.get("research_plan"),
    )

    print("Research report generated successfully!")
    failed_tasks = any(
        result.status == "failed"
        for result in state.get("research_results", [])
    )
    incomplete_evidence = not state["evidence_items"]

    return {
        "report": report,
        "locality_rankings": rankings,
        "status": (
            "completed_with_warnings"
            if failed_tasks or incomplete_evidence
            else "completed"
        ),
        "messages": [
            AIMessage(content=report.executive_summary)
        ]
    }