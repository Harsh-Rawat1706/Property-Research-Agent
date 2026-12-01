from collections import defaultdict
from statistics import mean
from typing import Any

from backend.schemas.evidence_quality import EvidenceQuality
from backend.schemas.price_validation import PriceValidationReport
from backend.schemas.research import EvidenceItem, ResearchPlan


_WEIGHTS = {
    "budget_compatibility": 40,
    "infrastructure": 20,
    "connectivity": 20,
    "evidence_quality": 20,
}


def _weighted_quality_score(
    reports: list[EvidenceQuality],
    weight: int,
) -> float | None:
    if not reports:
        return None

    return round(mean(report.total_score for report in reports) * weight / 100, 2)


def rank_localities(
    price_validation_report: PriceValidationReport,
    research_plan: ResearchPlan,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
) -> list[dict[str, Any]]:
    """Rank localities from price validation and quality-assessed research."""
    task_index = {
        task.task_id: (
            task.locality.casefold(),
            task.city.casefold(),
            task.category,
        )
        for task in research_plan.tasks
    }

    evidence_by_locality: dict[
        tuple[str, str], dict[str, dict[str, EvidenceQuality]]
    ] = defaultdict(lambda: defaultdict(dict))
    quality_by_id = {
        report.evidence_id: report
        for report in quality_reports
    }

    for evidence in evidence_items:
        quality = quality_by_id.get(evidence.evidence_id)
        if quality is None:
            continue

        for task_id in evidence.task_ids:
            task = task_index.get(task_id)
            if task is None:
                continue

            locality_key = (task[0], task[1])
            category = task[2]
            if category in evidence.categories:
                evidence_by_locality[locality_key][category][
                    evidence.evidence_id
                ] = quality

    ranked = []
    for price_result in price_validation_report.results:
        locality_key = (
            price_result.locality_name.casefold(),
            price_result.city.casefold(),
        )
        category_reports = evidence_by_locality[locality_key]
        infrastructure = _weighted_quality_score(
            list(category_reports["infrastructure"].values()),
            _WEIGHTS["infrastructure"],
        )
        connectivity = _weighted_quality_score(
            list(category_reports["connectivity"].values()),
            _WEIGHTS["connectivity"],
        )

        all_reports = {
            evidence_id: quality
            for reports in category_reports.values()
            for evidence_id, quality in reports.items()
        }
        evidence_quality = _weighted_quality_score(
            list(all_reports.values()),
            _WEIGHTS["evidence_quality"],
        )

        budget_score = (
            _WEIGHTS["budget_compatibility"]
            if price_result.status == "WITHIN_BUDGET"
            else 0
        )
        component_scores = {
            "budget_compatibility": budget_score,
            "infrastructure": infrastructure,
            "connectivity": connectivity,
            "evidence_quality": evidence_quality,
        }
        missing_components = [
            component
            for component, score in component_scores.items()
            if score is None
        ]
        if price_result.status == "INSUFFICIENT_DATA":
            missing_components.insert(0, "budget_compatibility")

        score = round(sum(value or 0 for value in component_scores.values()), 2)
        available_components = 4 - len(set(missing_components))
        completeness_percentage = round(available_components / 4 * 100)
        insufficient_evidence = (
            price_result.status == "INSUFFICIENT_DATA"
            or infrastructure is None
            or connectivity is None
            or evidence_quality is None
        )

        explanation_parts = [
            f"Budget compatibility: {price_result.status} "
            f"({budget_score}/{_WEIGHTS['budget_compatibility']})."
        ]
        if infrastructure is not None:
            explanation_parts.append(
                f"Infrastructure evidence quality contributes "
                f"{infrastructure}/{_WEIGHTS['infrastructure']}."
            )
        if connectivity is not None:
            explanation_parts.append(
                f"Connectivity evidence quality contributes "
                f"{connectivity}/{_WEIGHTS['connectivity']}."
            )
        if evidence_quality is not None:
            explanation_parts.append(
                f"Overall evidence quality contributes "
                f"{evidence_quality}/{_WEIGHTS['evidence_quality']}."
            )
        if missing_components:
            explanation_parts.append(
                "Score is provisional; missing data: "
                + ", ".join(sorted(set(missing_components)))
                + "."
            )

        ranked.append({
            "locality_name": price_result.locality_name,
            "city": price_result.city,
            "score": score,
            "score_out_of": 100,
            "component_scores": component_scores,
            "data_completeness": {
                "available_components": available_components,
                "total_components": 4,
                "percentage": completeness_percentage,
                "missing_components": sorted(set(missing_components)),
            },
            "is_score_complete": not missing_components,
            "insufficient_evidence": insufficient_evidence,
            "explanation": " ".join(explanation_parts),
        })

    return sorted(
        ranked,
        key=lambda item: (
            -item["score"],
            item["locality_name"].casefold(),
            item["city"].casefold(),
        ),
    )
