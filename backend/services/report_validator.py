from datetime import datetime, timezone
from urllib.parse import urlparse
from uuid import uuid4

from backend.schemas.report import ReportRisk, ScenarioAnalysis, ResearchReport


VALID_VERDICTS = {
    "PROMISING OPPORTUNITY",
    "CONDITIONAL OPPORTUNITY",
    "HIGH RISK",
    "INSUFFICIENT DATA",
}


def safe_source_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value if "://" in value else f"https://{value}")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return parsed.geturl()


def calculate_verdict(report: ResearchReport) -> tuple[str, str, list[str], list[str]]:
    budget_results = report.budget_compatibility or []
    within_budget = any(result.status == "WITHIN_BUDGET" for result in budget_results)
    insufficient_budget = bool(budget_results) and not within_budget
    evidence_count = len(report.sources)
    complete_rankings = [
        ranking
        for ranking in report.locality_rankings
        if ranking.get("is_score_complete")
    ]
    high_risk = any(
        risk.severity == "high"
        for risk in report.risks
    )

    missing = list(report.data_gaps)
    if insufficient_budget:
        missing.insert(0, "Locality-specific validated pricing evidence is insufficient.")
    if evidence_count == 0:
        missing.insert(0, "No research sources are available.")

    if evidence_count == 0 or (insufficient_budget and evidence_count < 3):
        reasons = [
            "The available evidence is not sufficient for a reliable investment assessment.",
            "Price or other critical due-diligence evidence remains incomplete.",
        ]
        return "INSUFFICIENT DATA", "insufficient_data", reasons, missing

    if within_budget and complete_rankings and evidence_count >= 5 and not high_risk:
        reasons = [
            "Validated budget-compatible evidence is available.",
            "The locality ranking has complete component coverage.",
            "The evidence register contains multiple supporting sources.",
        ]
        return "PROMISING OPPORTUNITY", "final", reasons, missing

    reasons = [
        "Some research indicators are available, but important due-diligence gaps remain.",
        "The opportunity requires additional evidence and locality-specific verification.",
    ]
    if insufficient_budget:
        reasons.append("Budget compatibility is not established by validated property evidence.")
    return "CONDITIONAL OPPORTUNITY", "provisional", reasons, missing


def calculate_investment_recommendation(
    report: ResearchReport,
) -> tuple[str, int]:
    budget_results = report.budget_compatibility or []
    within_budget = any(
        result.status == "WITHIN_BUDGET"
        for result in budget_results
    )
    insufficient_budget = bool(budget_results) and not within_budget
    evidence_count = len(report.sources)

    matching_ranking = next(
        (
            ranking
            for ranking in report.locality_rankings
            if str(ranking.get("locality_name", "")).casefold()
            == report.locality.casefold()
        ),
        None,
    )
    if matching_ranking is None:
        matching_ranking = (
            report.locality_rankings[0]
            if report.locality_rankings
            else None
        )

    ranking_score = (
        int(round(float(matching_ranking.get("score", 0))))
        if matching_ranking
        else 0
    )
    completeness = (
        int(
            (
                matching_ranking.get("data_completeness", {})
                or {}
            ).get("percentage", 0)
        )
        if matching_ranking
        else 0
    )

    high_risk = any(
        risk.severity == "high"
        for risk in report.risks
    )

    if evidence_count == 0 or (insufficient_budget and evidence_count < 3):
        return "INSUFFICIENT_DATA", min(ranking_score, 20)

    if high_risk or insufficient_budget or evidence_count < 5:
        score = int(round(ranking_score * 0.55))
        if within_budget:
            score = min(score + 10, 69)
        return "DO_NOT_INVEST", max(10, min(score, 49))

    if matching_ranking is None:
        score = 25
    else:
        score = int(round(
            ranking_score * 0.75
            + completeness * 0.25
        ))

    if within_budget and completeness >= 75 and score >= 75:
        return "INVEST", max(75, min(score, 100))

    return "CONDITIONAL_INVEST", max(25, min(score, 74))


def build_risks(report: ResearchReport) -> list[ReportRisk]:
    risks: list[ReportRisk] = []
    if not report.budget_compatibility or any(
        item.status == "INSUFFICIENT_DATA"
        for item in report.budget_compatibility
    ):
        risks.append(ReportRisk(
            title="Insufficient property-price evidence",
            category="financial",
            severity="high",
            evidence="Budget compatibility is not established by locality-specific listing evidence.",
            potential_impact="Asking prices may be unaffordable or materially different from the user's budget.",
            verification_action="Obtain recent comparable listings and, where possible, transaction-level evidence.",
        ))

    property_type = report.investment_profile.get("property_type")
    if property_type == "plot":
        risks.append(ReportRisk(
            title="Land title and land-use verification",
            category="legal",
            severity="unknown",
            evidence="No plot title or land-use verification is included in the research evidence.",
            potential_impact="Ownership, zoning, conversion, access, or encumbrance issues may affect use and resale.",
            verification_action="Verify Khasra/Khatauni, mutation, encumbrances, land use, authority approvals, access rights, and applicable RERA status.",
        ))

    if not report.evidence_quality:
        risks.append(ReportRisk(
            title="Evidence quality not established",
            category="data",
            severity="unknown",
            evidence="No evidence-quality assessments are available.",
            potential_impact="Source credibility and factual certainty cannot be relied upon.",
            verification_action="Use primary or official sources and independently confirm important claims.",
        ))

    if report.overall_risks:
        risks.append(ReportRisk(
            title="Additional research warnings",
            category="market",
            severity="medium",
            evidence="; ".join(report.overall_risks),
            potential_impact="Market, infrastructure, or source limitations may affect the opportunity.",
            verification_action="Resolve the listed warnings before making an investment decision.",
        ))
    return risks


def validate_and_enrich_report(report: ResearchReport) -> ResearchReport:
    report_data = report.model_dump(mode="json")

    report_data["report_id"] = report.report_id or str(uuid4())
    report_data["generated_at"] = report.generated_at or datetime.now(timezone.utc).isoformat()

    valid_sources = []
    for source in report.sources:
        url = safe_source_url(source.get("source_url") or source.get("url"))
        if url:
            source = dict(source)
            source["source_url"] = url
            source["url"] = url
            valid_sources.append(source)
    report_data["sources"] = valid_sources

    enriched = ResearchReport.model_validate(report_data)
    verdict, status, reasons, missing = calculate_verdict(enriched)
    risks = build_risks(enriched)

    report_data["verdict"] = verdict
    report_data["report_status"] = status
    report_data["verdict_reasons"] = reasons
    report_data["critical_missing_information"] = list(dict.fromkeys(missing))
    report_data["risks"] = [risk.model_dump(mode="json") for risk in risks]

    score_report = ResearchReport.model_validate(report_data)
    recommendation, investment_score = calculate_investment_recommendation(
        score_report
    )
    report_data["investment_recommendation"] = recommendation
    report_data["investment_score_percent"] = investment_score

    if not report_data["scenarios"]:
        report_data["scenarios"] = [
            ScenarioAnalysis(
                name="optimistic",
                label="Optimistic analytical scenario",
                assumptions=["Verified evidence remains positive and relevant due diligence is completed."],
                limitations=["Not a forecast or guaranteed outcome."],
            ).model_dump(mode="json"),
            ScenarioAnalysis(
                name="base",
                label="Base analytical scenario",
                assumptions=["Available evidence is stable but project and market details require confirmation."],
                limitations=["Actual outcomes may differ from the available evidence."],
            ).model_dump(mode="json"),
            ScenarioAnalysis(
                name="downside",
                label="Downside analytical scenario",
                assumptions=["Insufficient evidence, project delays, or adverse market conditions remain unresolved."],
                limitations=["Not a forecast; it identifies principal uncertainty."],
            ).model_dump(mode="json"),
        ]

    checklist = report_data["due_diligence_checklist"]
    checklist.extend([
        "Verify the locality and exact property boundaries.",
        "Confirm asking price and ownership documentation through independent sources.",
    ])
    if report.investment_profile.get("property_type") == "plot":
        checklist.extend([
            "Verify title, mutation, encumbrances, land-use classification and conversion permissions.",
            "Confirm development-authority approvals, access-road rights and applicable RERA status.",
        ])
    report_data["due_diligence_checklist"] = list(dict.fromkeys(checklist))

    return ResearchReport.model_validate(report_data)
