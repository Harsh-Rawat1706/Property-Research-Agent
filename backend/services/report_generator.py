
import json

from backend.config.llm import llm

from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.report import ResearchFinding, ResearchReport
from backend.schemas.price_validation import PriceValidationReport
from backend.schemas.research import EvidenceItem
from backend.schemas.evidence_quality import EvidenceQuality
from backend.services.report_validator import validate_and_enrich_report


structured_llm = llm.with_structured_output(
    ResearchReport,
    method="json_schema",
)

MAX_EVIDENCE_TEXT_LENGTH = 300
MAX_EVIDENCE_ITEMS = 20


def _fallback_report(
    locality: str,
    city: str,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    preferences: InvestmentPreferences | None,
    price_validation_report: PriceValidationReport | None,
    locality_rankings: list[dict] | None,
) -> ResearchReport:
    findings = []
    evidence_by_category = {
        "property_market": [],
        "infrastructure": [],
        "connectivity": [],
    }
    for evidence in evidence_items:
        for category in evidence.categories:
            if category in evidence_by_category:
                evidence_by_category[category].append(evidence)

    category_descriptions = {
        "property_market": "property market information",
        "infrastructure": "infrastructure information",
        "connectivity": "connectivity information",
    }
    for category, evidence_list in evidence_by_category.items():
        if not evidence_list:
            continue
        findings.append(
            ResearchFinding(
                category=category,
                finding=(
                    f"Search evidence was found for {category_descriptions[category]} "
                    f"in {locality}. The evidence should be independently verified."
                ),
                evidence_ids=[
                    evidence.evidence_id
                    for evidence in evidence_list[:3]
                ],
                confidence="low",
                infrastructure_status=(
                    "unknown"
                    if category == "infrastructure"
                    else None
                ),
                limitations=[
                    "Automated report synthesis was unavailable; "
                    "this is an evidence-summary fallback.",
                ],
            )
        )

    report = ResearchReport(
        locality=locality,
        city=city,
        executive_summary=(
            f"{locality}, {city} had {len(evidence_items)} research evidence "
            "items available, but automated structured report generation was "
            "unavailable. The sections below summarize evidence availability "
            "only and are not investment conclusions."
        ),
        findings=findings,
        overall_risks=[
            "Structured AI report synthesis failed, so specific findings "
            "could not be safely generated.",
            "Source evidence must be independently verified.",
        ],
        data_gaps=[
            f"No complete {category.replace('_', ' ')} analysis was generated."
            for category in evidence_by_category
            if not evidence_by_category[category]
        ] + (
            ["Automated report synthesis was unavailable."]
            if findings
            else []
        ),
        disclaimer=(
            "This report is research assistance, not certified valuation, "
            "legal, tax, or financial advice."
        ),
        investment_profile=(
            preferences.model_dump(mode="json")
            if preferences is not None
            else {}
        ),
        research_methodology=(
            "A source-grounded fallback report was generated because the "
            "structured AI report response could not be parsed. No findings "
            "beyond the supplied evidence links were inferred."
        ),
        locality_rankings=locality_rankings or [],
        property_listing_evidence=[
            evidence
            for result in (
                price_validation_report.results
                if price_validation_report is not None
                else []
            )
            for evidence in result.evidence
        ],
        budget_compatibility=(
            price_validation_report.results
            if price_validation_report is not None
            else []
        ),
        infrastructure_analysis=[
            finding
            for finding in findings
            if finding.category == "infrastructure"
        ],
        connectivity_analysis=[
            finding
            for finding in findings
            if finding.category == "connectivity"
        ],
        evidence_quality=quality_reports,
        recommendations=[
            "Independently verify listing availability, asking prices, "
            "project status, and source details before making decisions."
        ],
        sources=[
            {
                "evidence_id": item.evidence_id,
                "title": item.title,
                "source_name": item.source_name,
                "source_url": (
                    str(item.source_url)
                    if item.source_url is not None
                    else None
                ),
                "published_at": (
                    item.published_at.isoformat()
                    if item.published_at is not None
                    else None
                ),
            }
            for item in evidence_items
        ],
    )
    return report


def generate_research_report(
    locality: str,
    city: str,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    preferences: InvestmentPreferences | None = None,
    price_validation_report: PriceValidationReport | None = None,
    locality_rankings: list[dict] | None = None,
):
    if not evidence_items:
        missing_categories = [
            category.replace("_", " ")
            for category in (
                "property_market",
                "infrastructure",
                "connectivity",
            )
        ]
        return ResearchReport(
            locality=locality,
            city=city,
            executive_summary=(
                "No research evidence was available to support "
                "locality-specific findings."
            ),
            findings=[],
            overall_risks=[
                "No supporting research evidence was available."
            ],
            data_gaps=[
                f"No {category} research evidence was available."
                for category in missing_categories
            ],
            disclaimer=(
                "This report is research assistance, not certified "
                "valuation, legal, tax, or financial advice."
            ),
            investment_profile=(
                preferences.model_dump(mode="json")
                if preferences is not None
                else {}
            ),
            research_methodology=(
                "Research evidence was unavailable; no locality-specific "
                "claims or scores were generated."
            ),
            locality_rankings=locality_rankings or [],
            budget_compatibility=(
                price_validation_report.results
                if price_validation_report is not None
                else []
            ),
            evidence_quality=quality_reports,
            recommendations=[
                "Gather and verify source evidence before making investment decisions."
            ],
        )
        return validate_and_enrich_report(report)


    # Map evidence IDs to their quality assessments
    quality_map = {
        item.evidence_id: item
        for item in quality_reports
    }

    # Prepare evidence with quality information
    evidence_context = []

    for item in evidence_items[:MAX_EVIDENCE_ITEMS]:

        quality = quality_map.get(
            item.evidence_id
        )

        evidence_context.append({
            "evidence_id": item.evidence_id,
            "category": item.categories,
            "title": item.title[:200] if item.title else None,
            "source_name": item.source_name,
            "source_type": quality.source_type if quality else "unknown",
            "snippet": item.snippet[:MAX_EVIDENCE_TEXT_LENGTH],
            "quality_score": (
                quality.total_score
                if quality else None
            ),
            "quality_level": (
                quality.quality_level
                if quality else "unknown"
            ),
            "warnings": (
                quality.warnings[:2]
                if quality else ["Quality assessment unavailable."]
            )
        })

    system_prompt = """
    You are EstateIQ, an evidence-based Indian real estate
    research assistant.

    Generate a research report using ONLY the supplied evidence.

    STRICT RULES:

    1. Never invent property prices, market trends,
       infrastructure projects or connectivity facts.

    2. Every finding must reference one or more supplied
       evidence_ids.

    3. Use only evidence_ids that actually exist in the input.

    4. Do not treat search relevance as factual accuracy.

    5. Low-quality evidence must not independently support
       a strong conclusion.

    6. Do not assume proposed infrastructure is approved,
       under construction or operational.

    7. Distinguish infrastructure as proposed, approved,
       under construction, operational, or unknown. Use
       unknown unless the supplied evidence explicitly supports
       a more specific status.

    8. If information is insufficient, explicitly mention
       the data gap.

    9. Do not predict future property appreciation or
       guarantee investment returns.

    10. Do not provide legal, tax or certified valuation advice.

    11. Distinguish reported information from verified facts.

    Return a structured report matching the provided schema.
    """

    user_prompt = f"""
    Research locality: {locality}
    City: {city}

    Available evidence:

    {json.dumps(evidence_context, ensure_ascii=False, separators=(",", ":"))}

    Analyze the evidence and generate the research report.
    """

    try:
        report = structured_llm.invoke([
            ("system", system_prompt),
            ("human", user_prompt)
        ])
    except Exception:
        return validate_and_enrich_report(_fallback_report(
            locality=locality,
            city=city,
            evidence_items=evidence_items,
            quality_reports=quality_reports,
            preferences=preferences,
            price_validation_report=price_validation_report,
            locality_rankings=locality_rankings,
        ))

    # Validate that every cited evidence ID exists
    valid_ids = {
        item.evidence_id
        for item in evidence_items
    }
    evidence_map = {
        item.evidence_id: item
        for item in evidence_items
    }
    quality_map = {
        item.evidence_id: item
        for item in quality_reports
    }

    findings = []
    for finding in report.findings:

        invalid_ids = (
            set(finding.evidence_ids) - valid_ids
        )

        if invalid_ids:
            continue

        mismatched_ids = {
            evidence_id
            for evidence_id in finding.evidence_ids
            if finding.category not in evidence_map[evidence_id].categories
        }
        if mismatched_ids:
            continue

        cited_quality = [
            quality_map[evidence_id]
            for evidence_id in finding.evidence_ids
            if evidence_id in quality_map
        ]
        if finding.confidence == "high":
            if any(item.quality_level == "low" for item in cited_quality):
                finding = finding.model_copy(update={
                    "confidence": "low",
                    "limitations": list(dict.fromkeys(
                        finding.limitations
                        + ["Cited evidence includes low-quality sources."]
                    )),
                })
            elif len(cited_quality) != len(finding.evidence_ids):
                finding = finding.model_copy(update={
                    "confidence": "medium",
                    "limitations": list(dict.fromkeys(
                        finding.limitations
                        + ["Some cited evidence has no quality assessment."]
                    )),
                })

        if (
            finding.category == "infrastructure"
            and finding.infrastructure_status is None
        ):
            finding = finding.model_copy(update={
                "infrastructure_status": "unknown",
            })
        findings.append(finding)

    report_data = report.model_dump()
    report_data.update({
        "findings": findings,
        "investment_profile": (
            preferences.model_dump(mode="json")
            if preferences is not None
            else {}
        ),
        "research_methodology": (
            "Search results were aggregated by source URL, then assessed "
            "using transparent source, freshness, relevance, and content "
            "completeness heuristics. Scores indicate evidence quality, "
            "not factual certainty."
        ),
        "locality_rankings": locality_rankings or [],
        "property_listing_evidence": [
            evidence
            for result in (
                price_validation_report.results
                if price_validation_report is not None
                else []
            )
            for evidence in result.evidence
        ],
        "budget_compatibility": (
            price_validation_report.results
            if price_validation_report is not None
            else []
        ),
        "infrastructure_analysis": [
            finding
            for finding in findings
            if finding.category == "infrastructure"
        ],
        "connectivity_analysis": [
            finding
            for finding in findings
            if finding.category == "connectivity"
        ],
        "evidence_quality": quality_reports,
        "recommendations": [
            (
                "Independently verify listing availability, asking prices, "
                "project status, and source details before making decisions."
            )
        ] if evidence_items else [
            "Research evidence is insufficient for a locality-specific recommendation."
        ],
        "sources": [
            {
                "evidence_id": item.evidence_id,
                "title": item.title,
                "source_name": item.source_name,
                "source_url": (
                    str(item.source_url)
                    if item.source_url is not None
                    else None
                ),
                "published_at": (
                    item.published_at.isoformat()
                    if item.published_at is not None
                    else None
                ),
            }
            for item in evidence_items
        ],
    })
    category_gaps = [
        category
        for category in (
            "property_market",
            "infrastructure",
            "connectivity",
        )
        if not any(category in item.categories for item in evidence_items)
    ]
    report_data["data_gaps"] = list(dict.fromkeys(
        report_data["data_gaps"]
        + [
            f"No {category.replace('_', ' ')} research evidence was available."
            for category in category_gaps
        ]
    ))

    return validate_and_enrich_report(
        ResearchReport.model_validate(report_data)
    )
