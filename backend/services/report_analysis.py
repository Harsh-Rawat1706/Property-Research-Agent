from urllib.parse import urlsplit

from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.price_validation import (
    LocalityPriceValidation,
    PriceEvidence,
    PriceValidationReport,
)
from backend.schemas.report import BudgetAssessment
from backend.services.price_validator import normalize_property_type


def _is_http_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _matches_listing(
    evidence: PriceEvidence,
    result: LocalityPriceValidation,
    property_type: str,
) -> bool:
    return (
        evidence.price_basis == "listing_price"
        and evidence.price_inr is not None
        and normalize_property_type(evidence.property_type) == property_type
        and evidence.locality_name.strip().casefold()
        == result.locality_name.strip().casefold()
        and bool(evidence.source_title.strip())
        and _is_http_url(evidence.source_url)
    )


def filter_property_price_evidence(
    report: PriceValidationReport | None,
    preferences: InvestmentPreferences | None,
) -> list[PriceEvidence]:
    if report is None or preferences is None:
        return []

    property_type = preferences.property_type
    return [
        evidence
        for result in report.results
        for evidence in result.evidence
        if evidence.price_basis == "listing_price"
        and evidence.price_inr is not None
        and normalize_property_type(evidence.property_type) == property_type
        and evidence.locality_name.strip().casefold()
        == result.locality_name.strip().casefold()
        and _is_http_url(evidence.source_url)
    ]


def build_budget_assessments(
    report: PriceValidationReport | None,
    preferences: InvestmentPreferences | None,
) -> list[BudgetAssessment]:
    if report is None or preferences is None:
        return []

    assessments = []
    property_type = preferences.property_type
    property_label = property_type.replace("_", " ")

    for result in report.results:
        listings = [
            evidence
            for evidence in result.evidence
            if _matches_listing(evidence, result, property_type)
        ]
        prices = [
            evidence.price_inr
            for evidence in listings
            if evidence.price_inr is not None
        ]

        if not prices:
            status = "INSUFFICIENT_DATA"
            explanation = (
                f"No comparable, source-linked {property_label} sale "
                "listing was verified for this locality. This does not "
                "mean the property is unaffordable."
            )
        elif any(price <= preferences.budget_inr for price in prices):
            status = "WITHIN_BUDGET"
            explanation = (
                f"At least one verified {property_label} asking price is "
                "within the stated budget. This does not guarantee that the "
                "listing is still available or that total purchase costs fit."
            )
        else:
            status = "ABOVE_BUDGET"
            explanation = (
                f"All {len(prices)} verified {property_label} asking prices "
                "found in this research are above the stated budget. This "
                "does not prove that no lower-priced property exists."
            )

        assessments.append(BudgetAssessment(
            locality_name=result.locality_name,
            city=result.city,
            property_type=property_type,
            budget_inr=preferences.budget_inr,
            status=status,
            explanation=explanation,
            comparable_listing_count=len(listings),
            source_urls=list(dict.fromkeys(
                evidence.source_url
                for evidence in listings
            )),
        ))

    return assessments
