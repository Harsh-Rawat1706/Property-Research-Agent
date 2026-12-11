
from backend.services.preference_extractor import (
    extract_preferences
)

from backend.services.report_generator import (
    generate_research_report
)

from backend.services.completeness_checker import (
    check_completeness
)

from backend.services.research_planner import (
    create_research_plan
)

from backend.services.research_executor import (
    execute_research_plan
)

from backend.services.research_aggregator import (
    aggregate_research
)

from backend.services.evidence_quality import (
    evaluate_evidence
)
from backend.services.locality_discovery import discover_localities
from backend.services.locality_ranker import rank_localities
from backend.services.price_validator import validate_locality_prices
from backend.schemas.locality import LocalityCandidate


def run_research_pipeline(user_query: str):

    print("\n========== ESTATEIQ PIPELINE ==========")

    # STEP 1: Extract user preferences
    print("\n[1/7] Extracting preferences...")

    extracted = extract_preferences(user_query)

    print("Preferences extracted successfully!")

    # STEP 2: Check completeness
    print("\n[2/7] Checking completeness...")

    validation = check_completeness(extracted)

    if not validation["is_complete"]:

        print("Required information is missing.")

        return {
            "status": "needs_clarification",
            "missing_fields": validation["missing_fields"],
            "preferences": extracted.model_dump()
        }

    preferences = validation["preferences"]

    print("Preferences validated successfully!")

    print("\n[3/8] Discovering localities...")
    if preferences.preferred_localities:
        candidates = [
            LocalityCandidate(
                locality_name=locality,
                city=city,
                reason="Locality explicitly provided by the user.",
            )
            for city in preferences.preferred_cities
            for locality in preferences.preferred_localities
        ]
    else:
        candidates = discover_localities(preferences).candidates

    if not candidates:
        return {
            "status": "no_localities_found",
            "preferences": preferences.model_dump(mode="json"),
            "locality_rankings": [],
            "missing_fields": [],
        }

    print("\n[4/8] Validating locality prices...")
    price_report = validate_locality_prices(
        preferences=preferences,
        candidates=candidates,
    )
    locality_names = list(dict.fromkeys(
        result.locality_name
        for result in price_report.results
    ))

    # Create a research task for every discovered locality, including
    # localities whose budget evidence is insufficient or above budget.
    print("\n[5/8] Creating research plan...")

    plan = create_research_plan(
        preferences,
        discovered_localities=locality_names,
        locality_candidates=candidates,
    )

    print("Total research tasks:", len(plan.tasks))

    # STEP 4: Execute research tasks
    print("\n[6/8] Executing research...")

    results = execute_research_plan(plan)

    # STEP 5: Aggregate research results
    print("\n[7/8] Aggregating evidence...")

    evidence_items = aggregate_research(results)

    print("Unique evidence items:", len(evidence_items))

    # STEP 6: Evaluate evidence quality
    print("\n[8/9] Evaluating evidence quality...")

    quality_reports = [
        evaluate_evidence(item)
        for item in evidence_items
    ]

    successful_tasks = sum(
        1 for item in results
        if item.status == "success"
    )

    failed_tasks = len(results) - successful_tasks

    rankings = rank_localities(
        price_validation_report=price_report,
        research_plan=plan,
        evidence_items=evidence_items,
        quality_reports=quality_reports,
    )

    print("\n[9/9] Generating research report...")
    report = generate_research_report(
        locality=price_report.results[0].locality_name,
        city=price_report.results[0].city,
        evidence_items=evidence_items,
        quality_reports=quality_reports,
        preferences=preferences,
        price_validation_report=price_report,
        locality_rankings=rankings,
        research_plan=plan,
    )

    print("Research report generated!")

    print("\n========== PIPELINE COMPLETED ==========")

    return {
        "status": (
            "research_failed"
            if successful_tasks == 0
            else "completed_with_warnings"
            if failed_tasks or not evidence_items
            else "completed"
        ),

        "preferences": preferences.model_dump(),

        "research_plan": plan.model_dump(),

        "price_validation_report": price_report.model_dump(mode="json"),

        "locality_rankings": rankings,

        "total_tasks": len(results),

        "successful_tasks": successful_tasks,

        "failed_tasks": failed_tasks,

        "evidence": [
            item.model_dump(mode="json")
            for item in evidence_items
        ],

        "quality_reports": [
            item.model_dump(mode="json")
            for item in quality_reports
        ],

        "research_report": report.model_dump(mode="json")
    }
