import re
from datetime import datetime, timezone
from urllib.parse import urlparse
from uuid import uuid4

from backend.schemas.report import (
    QuickSummary,
    ReportRisk,
    ResearchReport,
)
from backend.schemas.research import EvidenceItem


def safe_source_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value if "://" in value else f"https://{value}")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return parsed.geturl()


_CLAIM_STOP_WORDS = {
    "about", "after", "also", "and", "are", "area", "available",
    "based", "could", "from", "have", "into", "near", "nearby",
    "only", "other", "some", "than", "that", "their", "there",
    "these", "this", "those", "through", "under", "user", "very",
    "where", "which", "with", "would",
}

_STATUS_TERMS = {
    "operational": ("operational", "in operation", "opened", "in service"),
    "under_construction": (
        "under construction",
        "construction is underway",
        "construction has begun",
    ),
    "approved": ("approved", "approval granted"),
    "proposed": ("proposed", "proposal"),
    "announced": ("announced", "announcement"),
}


def _positive_status_match(text: str, terms: tuple[str, ...]) -> bool:
    for term in terms:
        for match in re.finditer(re.escape(term), text.casefold()):
            prefix = text.casefold()[max(0, match.start() - 32):match.start()]
            if not re.search(
                r"\b(?:not|never|no longer|yet to be|not yet|not currently|has not|have not|hasn't|haven't)\s+(?:been\s+)?(?:currently\s+|formally\s+)?$",
                prefix,
            ):
                return True
    return False


def _supported_infrastructure_statuses(
    cited: list[dict],
) -> set[str]:
    return {
        status
        for status, terms in _STATUS_TERMS.items()
        if any(
            _positive_status_match(item["text"], terms)
            for item in cited
        )
    }


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", text.casefold())
        if len(token) > 2 and token not in _CLAIM_STOP_WORDS
    }


def _evidence_map(
    report_data: dict,
    evidence_items: list[EvidenceItem] | None,
) -> dict[str, dict]:
    if evidence_items is not None:
        return {
            item.evidence_id: {
                "text": " ".join(
                    part for part in (item.title or "", item.snippet) if part
                ),
                "categories": item.categories,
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
        }

    return {
        source["evidence_id"]: {
            "text": source.get("information_used", ""),
            "categories": [],
            "source_url": source.get("source_url"),
            "published_at": source.get("published_at"),
        }
        for source in report_data.get("sources", [])
        if source.get("evidence_id")
    }


def _claim_is_supported(
    text: str,
    evidence_ids: list[str],
    evidence: dict[str, dict],
    category: str | None = None,
) -> bool:
    cited = [
        evidence[evidence_id]
        for evidence_id in evidence_ids
        if evidence_id in evidence
        and (
            category is None
            or category in evidence[evidence_id]["categories"]
        )
    ]
    if not cited:
        return False

    claim_tokens = _tokens(text)
    evidence_tokens = set().union(
        *(_tokens(item["text"]) for item in cited)
    )
    if not claim_tokens or len(claim_tokens & evidence_tokens) < min(
        2,
        len(claim_tokens),
    ):
        return False

    claim_numbers = set(re.findall(r"\d+(?:[,.]\d+)*%?", text))
    cited_text = " ".join(item["text"] for item in cited)
    evidence_numbers = set(
        re.findall(r"\d+(?:[,.]\d+)*%?", cited_text)
    )
    return claim_numbers.issubset(evidence_numbers)


def _usable_evidence_ids(
    evidence_ids: list[str],
    evidence: dict[str, dict],
    category: str | None = None,
) -> list[str]:
    return [
        evidence_id
        for evidence_id in evidence_ids
        if evidence_id in evidence
        and (
            category is None
            or category in evidence[evidence_id]["categories"]
        )
    ]


def _filter_claims(
    claims: list[dict],
    evidence: dict[str, dict],
) -> list[dict]:
    accepted = []
    for claim in claims:
        claim = dict(claim)
        claim["evidence_ids"] = _usable_evidence_ids(
            claim.get("evidence_ids", []),
            evidence,
        )
        if _claim_is_supported(
            claim.get("text", ""),
            claim.get("evidence_ids", []),
            evidence,
        ):
            accepted.append(claim)
    return accepted


def _used_evidence_ids(report_data: dict) -> set[str]:
    used = set()
    claim_groups = [
        report_data.get("findings", []),
        report_data.get("locality_overview", []),
        report_data.get("advantages", []),
        report_data.get("disadvantages", []),
        report_data.get("investment_potential", []),
        report_data.get("infrastructure_analysis", []),
        report_data.get("connectivity_analysis", []),
        report_data.get("risks", []),
    ]
    quick_summary = report_data.get("quick_summary") or {}
    claim_groups.extend([
        quick_summary.get("promising", []),
        quick_summary.get("needs_attention", []),
    ])
    claim_groups.append(report_data.get("infrastructure_projects", []))

    for group in claim_groups:
        for item in group:
            used.update(item.get("evidence_ids", []))
    return used


def _validate_infrastructure_projects(
    projects: list[dict],
    evidence: dict[str, dict],
) -> list[dict]:
    accepted = []
    for project in projects:
        project = dict(project)
        project["evidence_ids"] = _usable_evidence_ids(
            project.get("evidence_ids", []),
            evidence,
            category="infrastructure",
        )
        cited = [
            evidence[evidence_id]
            for evidence_id in project.get("evidence_ids", [])
            if evidence_id in evidence
            and "infrastructure" in evidence[evidence_id]["categories"]
        ]
        if not cited or not _claim_is_supported(
            project.get("name", ""),
            project.get("evidence_ids", []),
            evidence,
            category="infrastructure",
        ):
            continue

        supported_statuses = _supported_infrastructure_statuses(cited)
        claimed_status = project.get("status", "unknown")
        status_conflict = len(supported_statuses) > 1
        if status_conflict:
            project["status"] = "unknown"
            project["status_conflict"] = True
            project["uncertainty"] = (
                "Sources report conflicting project statuses."
            )
        elif claimed_status == "unknown" and supported_statuses:
            project["status"] = next(iter(supported_statuses))
            project["status_conflict"] = False
        elif claimed_status not in supported_statuses:
            project["status"] = "unknown"
            project["status_conflict"] = False
            project["uncertainty"] = (
                "The supplied evidence does not establish this status."
            )

        cited_urls = {
            item.get("source_url")
            for item in cited
            if item.get("source_url")
        }
        if project.get("source_url") not in cited_urls:
            project["source_url"] = None
        cited_dates = {
            item.get("published_at")
            for item in cited
            if item.get("published_at")
        }
        if project.get("publication_date") not in cited_dates:
            project["publication_date"] = None
        for field in ("location", "relevance", "authority"):
            if project.get(field) and not _claim_is_supported(
                project[field],
                project.get("evidence_ids", []),
                evidence,
                category="infrastructure",
            ):
                project[field] = ""
        accepted.append(project)
    return accepted


def calculate_verdict(report: ResearchReport) -> tuple[str, str, list[str], list[str]]:
    budget_results = report.budget_compatibility or []
    budget_statuses = [
        assessment.status
        for assessment in report.budget_assessments
    ] or [result.status for result in budget_results]
    within_budget = "WITHIN_BUDGET" in budget_statuses
    insufficient_budget = (
        not budget_statuses
        or all(status == "INSUFFICIENT_DATA" for status in budget_statuses)
    )
    evidence_count = len(report.sources)
    complete_rankings = [
        ranking
        for ranking in report.locality_rankings
        if ranking.get("is_score_complete")
    ]
    high_risk = any(
        risk.severity == "high" and bool(risk.evidence_ids)
        for risk in report.risks
    )

    missing = list(report.data_gaps)
    if insufficient_budget:
        missing.insert(0, "Locality-specific validated pricing evidence is insufficient.")
    if evidence_count == 0:
        missing.insert(0, "No research sources are available.")

    if (
        report.synthesis_status == "limited_evidence"
        or evidence_count == 0
        or insufficient_budget
    ):
        reasons = [
            (
                "The detailed report synthesis was unavailable; this report "
                "contains only a limited evidence summary."
                if report.synthesis_status == "limited_evidence"
                else "The available evidence is not sufficient for a reliable investment assessment."
            ),
            "Price or other critical due-diligence evidence remains incomplete.",
        ]
        return "INSUFFICIENT DATA", "insufficient_data", reasons, missing

    if high_risk:
        reasons = [
            "The supplied evidence supports at least one high-severity risk.",
            "Resolve the documented risk before making an investment decision.",
        ]
        return "HIGH RISK", "final", reasons, missing

    covered_categories = {
        finding.category
        for finding in report.findings
    }
    required_categories = {
        "property_market",
        "infrastructure",
        "connectivity",
    }
    if (
        within_budget
        and complete_rankings
        and required_categories.issubset(covered_categories)
    ):
        reasons = [
            "Validated budget-compatible evidence is available.",
            "The locality ranking has complete component coverage.",
            "Property, infrastructure, and connectivity findings are supported.",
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
    budget_statuses = [
        assessment.status
        for assessment in report.budget_assessments
    ] or [result.status for result in budget_results]
    within_budget = any(
        status == "WITHIN_BUDGET"
        for status in budget_statuses
    )
    insufficient_budget = (
        not budget_statuses
        or all(status == "INSUFFICIENT_DATA" for status in budget_statuses)
    )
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

    if report.verdict == "INSUFFICIENT DATA" or evidence_count == 0:
        return "INSUFFICIENT_DATA", min(ranking_score, 20)

    if report.verdict == "HIGH RISK" or high_risk:
        return "DO_NOT_INVEST", min(max(ranking_score, 10), 49)

    if insufficient_budget or evidence_count < 5:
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
        if report.verdict == "PROMISING OPPORTUNITY":
            return "INVEST", max(75, min(score, 100))

    return "CONDITIONAL_INVEST", max(25, min(score, 74))


def build_risks(report: ResearchReport) -> list[ReportRisk]:
    risks = list(report.risks)
    if not report.budget_assessments or any(
        item.status == "INSUFFICIENT_DATA"
        for item in report.budget_assessments
    ) or not report.budget_compatibility or any(
        item.status == "INSUFFICIENT_DATA" for item in report.budget_compatibility
    ):
        risks.append(ReportRisk(
            title="Insufficient property-price evidence",
            category="financial",
            severity="unknown",
            evidence="Comparable property-price evidence was not sufficient to assess affordability.",
            potential_impact="The available research cannot establish whether the selected property type fits the budget.",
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

    unique_risks = {}
    for risk in risks:
        unique_risks.setdefault(risk.title.casefold(), risk)
    return list(unique_risks.values())


def validate_and_enrich_report(
    report: ResearchReport,
    evidence_items: list[EvidenceItem] | None = None,
) -> ResearchReport:
    report_data = report.model_dump(mode="json")

    report_data["report_id"] = report.report_id or str(uuid4())
    report_data["generated_at"] = report.generated_at or datetime.now(timezone.utc).isoformat()

    valid_sources = []
    for source in report_data["sources"]:
        url = safe_source_url(source.get("source_url") or source.get("url"))
        if url:
            source = dict(source)
            source["source_url"] = url
            source["url"] = url
            valid_sources.append(source)
    report_data["sources"] = valid_sources

    evidence = _evidence_map(report_data, evidence_items)
    quality_by_id = {
        item.get("evidence_id"): item
        for item in report_data.get("evidence_quality", [])
    }
    findings = []
    for finding in report_data["findings"]:
        finding = dict(finding)
        finding["evidence_ids"] = _usable_evidence_ids(
            finding.get("evidence_ids", []),
            evidence,
            category=finding.get("category"),
        )
        if _claim_is_supported(
            finding.get("finding", ""),
            finding.get("evidence_ids", []),
            evidence,
            category=finding.get("category"),
        ):
            if finding.get("category") == "infrastructure":
                cited = [
                    evidence[evidence_id]
                    for evidence_id in finding.get("evidence_ids", [])
                    if evidence_id in evidence
                    and "infrastructure" in evidence[evidence_id]["categories"]
                ]
                statuses = _supported_infrastructure_statuses(cited)
                claimed_status = finding.get("infrastructure_status")
                if len(statuses) > 1 or claimed_status not in statuses:
                    finding["infrastructure_status"] = "unknown"
            if finding.get("confidence") == "high":
                cited_quality = [
                    quality_by_id[evidence_id]
                    for evidence_id in finding.get("evidence_ids", [])
                    if evidence_id in quality_by_id
                ]
                if any(
                    item.get("quality_level") == "low"
                    for item in cited_quality
                ):
                    finding["confidence"] = "low"
                    finding["limitations"] = list(dict.fromkeys(
                        finding.get("limitations", [])
                        + ["Cited evidence includes low-quality sources."]
                    ))
                elif len(cited_quality) != len(finding.get("evidence_ids", [])):
                    finding["confidence"] = "medium"
                    finding["limitations"] = list(dict.fromkeys(
                        finding.get("limitations", [])
                        + ["Some cited evidence has no quality assessment."]
                    ))
            findings.append(finding)
    report_data["findings"] = findings
    report_data["infrastructure_analysis"] = [
        finding
        for finding in findings
        if finding.get("category") == "infrastructure"
    ]
    report_data["connectivity_analysis"] = [
        finding
        for finding in findings
        if finding.get("category") == "connectivity"
    ]

    for field in (
        "locality_overview",
        "advantages",
        "disadvantages",
        "investment_potential",
    ):
        report_data[field] = _filter_claims(report_data[field], evidence)

    for field, category in (
        ("infrastructure_analysis", "infrastructure"),
        ("connectivity_analysis", "connectivity"),
    ):
        filtered = []
        for finding in report_data[field]:
            if _claim_is_supported(
                finding.get("finding", ""),
                finding.get("evidence_ids", []),
                evidence,
                category=category,
            ):
                filtered.append(finding)
        report_data[field] = filtered

    quick_summary = report_data.get("quick_summary")
    if quick_summary is not None:
        quick_summary["promising"] = _filter_claims(
            quick_summary.get("promising", []),
            evidence,
        )
        quick_summary["needs_attention"] = _filter_claims(
            quick_summary.get("needs_attention", []),
            evidence,
        )

    report_data["infrastructure_projects"] = (
        _validate_infrastructure_projects(
            report_data["infrastructure_projects"],
            evidence,
        )
    )

    valid_risks = []
    for risk in report_data["risks"]:
        risk = dict(risk)
        risk["evidence_ids"] = _usable_evidence_ids(
            risk.get("evidence_ids", []),
            evidence,
        )
        risk_text = " ".join(
            risk.get(field, "")
            for field in ("title", "evidence", "potential_impact")
        )
        if risk.get("evidence_ids") and _claim_is_supported(
            risk_text,
            risk["evidence_ids"],
            evidence,
        ):
            valid_risks.append(risk)
    report_data["risks"] = valid_risks

    used_ids = _used_evidence_ids(report_data)
    used_urls = {
        url
        for assessment in report_data["budget_assessments"]
        for url in assessment.get("source_urls", [])
    }
    used_urls.update(
        item.get("source_url", "")
        for item in report_data["property_listing_evidence"]
    )
    if evidence_items is not None:
        report_data["sources"] = [
            source
            for source in valid_sources
            if source.get("evidence_id") in used_ids
            or source.get("source_url") in used_urls
        ]

    if report_data.get("quick_summary") is None:
        report_data["quick_summary"] = QuickSummary(
            promising=[],
            needs_attention=[],
            unknown=report_data["data_gaps"],
            next_steps=[
                "Verify current listing availability and property documents.",
                "Consult qualified local legal and financial professionals.",
            ],
        ).model_dump(mode="json")

    report_data["overall_risks"] = [
        f"{risk['title']}: {risk['evidence']}"
        for risk in report_data["risks"]
        if risk.get("evidence")
    ]

    enriched = ResearchReport.model_validate(report_data)
    verdict, status, reasons, missing = calculate_verdict(enriched)
    risks = build_risks(enriched)

    report_data["verdict"] = verdict
    report_data["report_status"] = status
    report_data["verdict_reasons"] = reasons
    report_data["critical_missing_information"] = list(dict.fromkeys(missing))
    report_data["risks"] = [risk.model_dump(mode="json") for risk in risks]
    quick_summary = report_data["quick_summary"]
    summary_claims = [
        claim["text"]
        for claim in (
            quick_summary.get("promising", [])
            + quick_summary.get("needs_attention", [])
        )
    ]
    report_data["executive_summary"] = " ".join([
        (
            f"EstateIQ's evidence-based assessment for "
            f"{enriched.locality}, {enriched.city} is {verdict}."
        ),
        *(
            ["Automated narrative synthesis was unavailable."]
            if enriched.synthesis_status == "limited_evidence"
            else []
        ),
        *(
            ["No research evidence was available."]
            if not enriched.sources
            else []
        ),
        *summary_claims[:3],
        (
            "The available evidence is limited; verify the missing details "
            "before making a purchase decision."
            if verdict == "INSUFFICIENT DATA"
            else "Review the cited evidence and complete due diligence before acting."
        ),
    ])

    score_report = ResearchReport.model_validate(report_data)
    recommendation, investment_score = calculate_investment_recommendation(
        score_report
    )
    report_data["investment_recommendation"] = recommendation
    report_data["investment_score_percent"] = investment_score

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
    elif report.investment_profile.get("property_type") == "apartment":
        checklist.extend([
            "Check applicable RERA registration, occupancy certificates, and building approvals.",
            "Review maintenance dues and housing-society records.",
        ])
    elif report.investment_profile.get("property_type") == "independent_house":
        checklist.extend([
            "Verify land ownership, sanctioned building plans, and construction approvals.",
            "Confirm permitted land use and legal access to the property.",
        ])
    elif report.investment_profile.get("property_type") == "commercial":
        checklist.extend([
            "Verify permitted commercial use and relevant local approvals.",
            "Review lease, occupancy, and applicable RERA documentation.",
        ])
    report_data["due_diligence_checklist"] = list(dict.fromkeys(checklist))

    return ResearchReport.model_validate(report_data)
