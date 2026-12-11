
import json
import logging
from urllib.parse import urlsplit

from backend.config.llm import llm

from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.report import (
    BudgetAssessment,
    QuickSummary,
    ReportSource,
    ResearchFinding,
    ResearchReport,
)
from backend.schemas.price_validation import (
    LocalityPriceValidation,
    PriceEvidence,
    PriceValidationReport,
)
from backend.schemas.research import EvidenceItem, ResearchPlan
from backend.schemas.evidence_quality import EvidenceQuality
from backend.services.report_validator import validate_and_enrich_report
from backend.services.report_preparation import prepare_investor_brief
from backend.services.report_analysis import (
    build_budget_assessments,
    filter_property_price_evidence,
)


logger = logging.getLogger(__name__)
structured_llm = llm.with_structured_output(
    ResearchReport,
    method="json_schema",
)

MAX_EVIDENCE_TEXT_LENGTH = 300
MAX_EVIDENCE_ITEMS = 20


def _source_category(source_type: str | None) -> str:
    if source_type == "government":
        return "government_official"
    if source_type in {"news", "commercial"}:
        return "market_research"
    return "other"


def _build_sources(
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    property_evidence: list[PriceEvidence],
) -> list[ReportSource]:
    quality_by_id = {
        item.evidence_id: item
        for item in quality_reports
    }
    sources = []
    seen_urls = set()

    for item in evidence_items:
        if item.source_url is None:
            continue
        url = str(item.source_url)
        if url in seen_urls:
            continue
        quality = quality_by_id.get(item.evidence_id)
        sources.append(ReportSource(
            evidence_id=item.evidence_id,
            title=item.title or item.source_name or "Research source",
            source_name=item.source_name,
            source_url=url,
            published_at=(
                item.published_at.isoformat()
                if item.published_at is not None
                else None
            ),
            information_used=item.snippet,
            category=_source_category(
                quality.source_type if quality else None
            ),
        ))
        seen_urls.add(url)

    for item in property_evidence:
        try:
            parsed_url = urlsplit(item.source_url)
        except ValueError:
            continue
        if (
            parsed_url.scheme not in {"http", "https"}
            or not parsed_url.netloc
            or item.source_url in seen_urls
        ):
            continue
        sources.append(ReportSource(
            title=item.source_title or "Property listing",
            source_name=parsed_url.hostname,
            source_url=item.source_url,
            information_used=item.evidence_text,
            category="property_listing",
        ))
        seen_urls.add(item.source_url)

    return sources


def _build_budget_compatibility(
    price_report: PriceValidationReport | None,
    assessments: list[BudgetAssessment],
    property_evidence: list[PriceEvidence],
) -> list[LocalityPriceValidation]:
    if price_report is None:
        return []

    evidence_by_locality: dict[str, list[PriceEvidence]] = {}
    for evidence in property_evidence:
        evidence_by_locality.setdefault(
            evidence.locality_name.strip().casefold(),
            [],
        ).append(evidence)

    return [
        LocalityPriceValidation(
            locality_name=assessment.locality_name,
            city=assessment.city,
            budget_inr=assessment.budget_inr,
            status=assessment.status,
            assessment=assessment.explanation,
            evidence=evidence_by_locality.get(
                assessment.locality_name.strip().casefold(),
                [],
            ),
        )
        for assessment in assessments
    ]


def _fallback_report(
    locality: str,
    city: str,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    preferences: InvestmentPreferences | None,
    price_validation_report: PriceValidationReport | None,
    locality_rankings: list[dict] | None,
) -> ResearchReport:
    findings = [
        ResearchFinding(
            category=category,
            finding=(
                f"Source extract: {item.snippet[:240]} "
                "This passage is reported information, not an independent "
                "verification."
            ),
            evidence_ids=[item.evidence_id],
            confidence="low",
            infrastructure_status=(
                "unknown" if category == "infrastructure" else None
            ),
            limitations=[
                "Automated narrative synthesis was unavailable.",
                "Search snippets may be incomplete or outdated.",
            ],
        )
        for item in evidence_items[:MAX_EVIDENCE_ITEMS]
        for category in item.categories
    ]
    property_evidence = filter_property_price_evidence(
        price_validation_report,
        preferences,
    )
    budget_assessments = build_budget_assessments(
        price_validation_report,
        preferences,
    )
    categories = {
        category
        for item in evidence_items
        for category in item.categories
    }
    report = ResearchReport(
        locality=locality,
        city=city,
        executive_summary="Limited-evidence report.",
        findings=findings,
        overall_risks=[],
        data_gaps=[
            f"No {category.replace('_', ' ')} evidence was available."
            for category in (
                "property_market",
                "infrastructure",
                "connectivity",
            )
            if category not in categories
        ] + ["Automated narrative synthesis was unavailable."],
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
            "This is a limited-evidence source extract. It contains no "
            "automated investment conclusions."
        ),
        synthesis_status="limited_evidence",
        locality_rankings=locality_rankings or [],
        property_listing_evidence=property_evidence,
        budget_compatibility=_build_budget_compatibility(
            price_validation_report,
            budget_assessments,
            property_evidence,
        ),
        budget_assessments=budget_assessments,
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
        quick_summary=QuickSummary(
            unknown=[
                "The detailed evidence synthesis could not be completed.",
                *[
                    f"No {category.replace('_', ' ')} evidence was available."
                    for category in (
                        "property_market",
                        "infrastructure",
                        "connectivity",
                    )
                    if category not in categories
                ],
            ],
            next_steps=[
                "Retry research synthesis after the service is available.",
                "Verify listings and legal documents independently.",
            ],
        ),
        sources=_build_sources(
            evidence_items,
            quality_reports,
            property_evidence,
        ),
    )
    return validate_and_enrich_report(report, evidence_items)


def _attach_investor_brief(
    report: ResearchReport,
    locality: str,
    city: str,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    preferences: InvestmentPreferences | None,
    research_plan: ResearchPlan | None,
) -> ResearchReport:
    brief = prepare_investor_brief(
        report=report,
        locality=locality,
        city=city,
        evidence_items=evidence_items,
        quality_reports=quality_reports,
        preferences=preferences,
        research_plan=research_plan,
    )
    return report.model_copy(update={"investor_brief": brief})


def generate_research_report(
    locality: str,
    city: str,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    preferences: InvestmentPreferences | None = None,
    price_validation_report: PriceValidationReport | None = None,
    locality_rankings: list[dict] | None = None,
    research_plan: ResearchPlan | None = None,
) -> ResearchReport:
    property_evidence = filter_property_price_evidence(
        price_validation_report,
        preferences,
    )
    budget_assessments = build_budget_assessments(
        price_validation_report,
        preferences,
    )
    sources = _build_sources(
        evidence_items,
        quality_reports,
        property_evidence,
    )
    investment_profile = (
        preferences.model_dump(mode="json")
        if preferences is not None
        else {}
    )
    budget_compatibility = (
        _build_budget_compatibility(
            price_validation_report,
            budget_assessments,
            property_evidence,
        )
    )
    research_methodology = (
        "Search results were grouped by source and reviewed for locality, "
        "property type, date, and evidence coverage. Source material is "
        "reported information, not a guarantee of factual accuracy."
    )
    disclaimer = (
        "This report is research assistance, not certified valuation, legal, "
        "tax, or financial advice. Verify property details independently."
    )

    if not evidence_items:
        report = ResearchReport(
            locality=locality,
            city=city,
            executive_summary="Insufficient research evidence.",
            findings=[],
            overall_risks=[],
            data_gaps=[
                "No research evidence was available to support locality-specific findings.",
                "No source-backed connectivity or infrastructure assessment is available.",
            ],
            disclaimer=disclaimer,
            investment_profile=investment_profile,
            research_methodology=(
                "Research evidence was unavailable; no locality-specific "
                "claims were generated."
            ),
            locality_rankings=locality_rankings or [],
            property_listing_evidence=property_evidence,
            budget_compatibility=budget_compatibility,
            budget_assessments=budget_assessments,
            sources=sources,
            synthesis_status="limited_evidence",
            quick_summary=QuickSummary(
                unknown=[
                    "There is not enough source evidence to assess this opportunity."
                ],
                next_steps=[
                    "Retry the research or provide a different locality.",
                    "Verify listings, ownership, and approvals with qualified professionals.",
                ],
            ),
        )
        validated_report = validate_and_enrich_report(report, evidence_items)
        return _attach_investor_brief(
            validated_report,
            locality,
            city,
            evidence_items,
            quality_reports,
            preferences,
            research_plan,
        )

    quality_by_id = {
        item.evidence_id: item
        for item in quality_reports
    }
    evidence_context = [
        {
            "evidence_id": item.evidence_id,
            "categories": item.categories,
            "title": item.title[:200] if item.title else None,
            "source_name": item.source_name,
            "source_type": (
                quality_by_id[item.evidence_id].source_type
                if item.evidence_id in quality_by_id
                else "unknown"
            ),
            "published_at": (
                item.published_at.isoformat()
                if item.published_at is not None
                else None
            ),
            "snippet": item.snippet[:MAX_EVIDENCE_TEXT_LENGTH],
        }
        for item in evidence_items[:MAX_EVIDENCE_ITEMS]
    ]

    system_prompt = """
You are EstateIQ, a careful Indian property research assistant. Write for
ordinary investors in clear, simple English.

Use only the supplied evidence. Do not invent prices, properties, amenities,
distances, travel times, project names/statuses, legal clearance, rental
yields, historical trends, appreciation, or future returns. Asking prices
are not registered transaction prices. A search snippet is a reported claim,
not independent verification.

For every factual statement in findings, locality_overview, advantages,
disadvantages, investment_potential, infrastructure_projects, and risks,
include the exact supporting evidence_ids. Use only supplied IDs, and do not
cite a source unless its text supports the claim. If a fact is missing, leave
the claim out and record the gap. If sources disagree on a project status,
mark it unknown and describe the conflict.

Do not calculate financial values. The budget assessment is supplied
separately and should not be changed. Do not mix property categories.
Explain technical terms briefly. Never make a buy/sell recommendation or
promise investment returns. Return a structured report matching the schema.
"""
    user_prompt = f"""
Locality: {locality}
City: {city}
Investor preferences:
{json.dumps(investment_profile, ensure_ascii=False, separators=(",", ":"))}

Deterministic budget assessments:
{json.dumps(
    [item.model_dump(mode="json") for item in budget_assessments],
    ensure_ascii=False,
    separators=(",", ":"),
)}

Research evidence:
{json.dumps(evidence_context, ensure_ascii=False, separators=(",", ":"))}

Create an investor-friendly report. Include available findings, locality
overview, verified advantages and disadvantages, horizon-relevant investment
factors, infrastructure project status, risks, data gaps, and actionable
due-diligence steps. Use an empty list rather than filling a section with
unsupported content.
"""

    try:
        report = structured_llm.invoke([
            ("system", system_prompt),
            ("human", user_prompt),
        ])
        if isinstance(report, dict):
            report = ResearchReport.model_validate(report)
        if not isinstance(report, ResearchReport):
            raise TypeError("Structured report synthesis returned an invalid result.")

        report_data = report.model_dump(mode="json")
        categories = {
            category
            for item in evidence_items
            for category in item.categories
        }
        report_data.update({
            "investment_profile": investment_profile,
            "research_methodology": research_methodology,
            "locality_rankings": locality_rankings or [],
            "property_listing_evidence": property_evidence,
            "budget_compatibility": budget_compatibility,
            "budget_assessments": budget_assessments,
            "infrastructure_analysis": [
                finding
                for finding in report_data["findings"]
                if finding["category"] == "infrastructure"
            ],
            "connectivity_analysis": [
                finding
                for finding in report_data["findings"]
                if finding["category"] == "connectivity"
            ],
            "evidence_quality": quality_reports,
            "recommendations": [
                "Verify listing availability and asking prices directly with the seller.",
                "Have qualified local professionals review title and required approvals.",
                "Compare asking prices with recent registered transactions where available.",
            ],
            "sources": sources,
            "scenarios": [],
            "synthesis_status": "complete",
            "disclaimer": disclaimer,
        })
        category_gaps = [
            f"No {category.replace('_', ' ')} evidence was available."
            for category in (
                "property_market",
                "infrastructure",
                "connectivity",
            )
            if category not in categories
        ]
        report_data["data_gaps"] = list(dict.fromkeys(
            report_data.get("data_gaps", []) + category_gaps
        ))
        validated_report = validate_and_enrich_report(
            ResearchReport.model_validate(report_data),
            evidence_items,
        )
        return _attach_investor_brief(
            validated_report,
            locality,
            city,
            evidence_items,
            quality_reports,
            preferences,
            research_plan,
        )
    except Exception:
        logger.exception(
            "Report synthesis or validation failed; generating a limited-evidence report."
        )
        fallback_report = _fallback_report(
            locality=locality,
            city=city,
            evidence_items=evidence_items,
            quality_reports=quality_reports,
            preferences=preferences,
            price_validation_report=price_validation_report,
            locality_rankings=locality_rankings,
        )
        return _attach_investor_brief(
            fallback_report,
            locality,
            city,
            evidence_items,
            quality_reports,
            preferences,
            research_plan,
        )
