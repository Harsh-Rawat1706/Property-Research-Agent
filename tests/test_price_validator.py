import json
import os

os.environ.setdefault("GROQ_API_KEY", "unit-test-key")

import pytest

from backend.schemas.locality import LocalityCandidate
from backend.schemas.price_validation import (
    PriceEvidence,
)
from backend.schemas.preferences import InvestmentPreferences
from backend.services import price_validator as price_service


LOCALITY = "Uttam Nagar"
CITY = "Delhi"
URL = "https://homes.example/delhi/uttam-nagar/listing-1"


def _preferences() -> InvestmentPreferences:
    return InvestmentPreferences(
        budget_inr=6_000_000,
        preferred_cities=[CITY],
        preferred_localities=[],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium",
    )


def _source(
    content: str,
    *,
    title: str = "2 BHK apartment for sale in Uttam Nagar, Delhi",
    url: str = URL,
) -> dict:
    return {
        "title": title,
        "url": url,
        "content": content,
    }


def _extract(
    source: dict,
    locality: str = LOCALITY,
    city: str = CITY,
) -> list[PriceEvidence]:
    return price_service.extract_price_evidence(
        locality,
        city,
        [source],
    )


def test_extracts_supported_indian_price_formats_without_llm(
    monkeypatch,
) -> None:
    cases = (
        ("₹60 lakh", 6_000_000),
        ("₹18 Lacs", 1_800_000),
        ("₹20,00,000", 2_000_000),
        ("₹1.22 Cr", 12_200_000),
        ("₹61.2 Lakhs", 6_120_000),
    )

    class UnexpectedLLM:
        def invoke(self, prompt):
            raise AssertionError(
                "Deterministic extraction should not call Groq."
            )

    monkeypatch.setattr(price_service, "structured_llm", UnexpectedLLM())

    for price_text, expected_inr in cases:
        source = _source(
            "2 BHK apartment for sale in Uttam Nagar, Delhi, "
            f"asking price {price_text}."
        )
        evidence = _extract(source)

        assert len(evidence) == 1
        assert evidence[0].price_text == price_text
        assert evidence[0].price_inr == expected_inr
        assert evidence[0].price_basis == "listing_price"
        assert evidence[0].bedrooms == 2
        assert evidence[0].property_type == "apartment"
        assert evidence[0].evidence_text == source["content"]
        assert evidence[0].source_url == URL
        assert evidence[0].source_title == source["title"]


def test_extracts_explicit_area_and_bhk_only() -> None:
    evidence = _extract(_source(
        "2 BHK apartment for sale in Uttam Nagar, Delhi, "
        "measuring 1,200 sqft, for ₹60 lakh."
    ))

    assert len(evidence) == 1
    assert evidence[0].bedrooms == 2
    assert evidence[0].area_sqft == 1200
    assert evidence[0].property_type == "apartment"


def test_price_per_sqft_is_not_extracted_as_total_listing_price() -> None:
    source = _source(
        "2 BHK apartment in Uttam Nagar, Delhi, "
        "average rate ₹5,000 per sqft."
    )

    evidence = _extract(source)

    assert len(evidence) == 1
    assert evidence[0].price_basis == "price_per_sqft"
    assert evidence[0].price_inr is None

    verified = price_service.validate_price_evidence(
        evidence,
        [source],
        LOCALITY,
        CITY,
    )
    result = price_service.classify_locality(
        LOCALITY,
        CITY,
        6_000_000,
        verified,
    )
    assert result.status == "INSUFFICIENT_DATA"


def test_average_values_and_price_ranges_do_not_become_listings() -> None:
    average_source = _source(
        "2 BHK apartment average price in Uttam Nagar, Delhi is ₹60 lakh."
    )
    range_source = _source(
        "2 BHK apartment for sale in Uttam Nagar, Delhi, "
        "price range ₹50 lakh to ₹60 lakh."
    )

    average = _extract(average_source)
    price_range = _extract(range_source)

    assert len(average) == 1
    assert average[0].price_basis == "average_price"
    assert price_range == []
    assert price_service.classify_locality(
        LOCALITY,
        CITY,
        6_000_000,
        average,
    ).status == "INSUFFICIENT_DATA"


def test_wrong_city_and_mixed_locality_page_are_not_cross_associated() -> None:
    mixed_source = _source(
        "2 BHK apartment for sale in Uttam Nagar, Delhi, ₹60 lakh.\n"
        "2 BHK apartment for sale in Patel Nagar, Delhi, ₹40 lakh.\n"
        "2 BHK apartment for sale in Greater Noida, ₹30 lakh."
    )

    uttam_evidence = _extract(mixed_source)
    assert len(uttam_evidence) == 1
    assert uttam_evidence[0].price_inr == 6_000_000
    assert "Uttam Nagar" in uttam_evidence[0].evidence_text

    noida_source = _source(
        "2 BHK apartment for sale in Greater Noida, ₹30 lakh.",
        title="2 BHK apartment for sale in Greater Noida",
    )
    assert _extract(noida_source) == []


def test_dwarka_and_dwarka_mor_are_distinct() -> None:
    source = _source(
        "2 BHK apartment for sale in Dwarka Mor, Delhi, ₹25 lakh.",
        title="NoBroker apartment search results",
    )

    assert _extract(source, locality="Dwarka") == []
    assert len(_extract(source, locality="Dwarka Mor")) == 1


def test_tilak_nagar_does_not_match_nangloi() -> None:
    source = _source(
        "2 BHK apartment for sale in Nangloi, Delhi, ₹35 lakh.",
        title="NoBroker homes in west Delhi",
    )

    assert _extract(source, locality="Tilak Nagar") == []
    assert len(_extract(source, locality="Nangloi")) == 1


def test_multi_listing_nobroker_page_keeps_prices_with_own_locality() -> None:
    source = _source(
        "2 BHK apartment for sale in Tilak Nagar, Delhi, ₹60 lakh.\n"
        "2 BHK apartment for sale in Nangloi, Delhi, ₹35 lakh.\n"
        "1 BHK flat for sale in Mahavir Nagar, Delhi, ₹40 lakh.",
        title="NoBroker flats in Delhi",
    )

    tilak = _extract(source, locality="Tilak Nagar")
    nangloi = _extract(source, locality="Nangloi")
    mahavir = _extract(source, locality="Mahavir Nagar")

    assert [(item.locality_name, item.price_inr) for item in tilak] == [
        ("Tilak Nagar", 6_000_000)
    ]
    assert [(item.locality_name, item.price_inr) for item in nangloi] == [
        ("Nangloi", 3_500_000)
    ]
    assert [(item.locality_name, item.price_inr) for item in mahavir] == [
        ("Mahavir Nagar", 4_000_000)
    ]


def test_listing_that_names_multiple_localities_is_rejected_as_ambiguous() -> None:
    source = _source(
        "2 BHK apartment for sale in Tilak Nagar and Nangloi, "
        "Delhi, asking price ₹55 lakh.",
        title="NoBroker apartment listing",
    )

    assert _extract(source, locality="Tilak Nagar") == []
    assert _extract(source, locality="Nangloi") == []


def test_exact_locality_listing_is_verified_before_within_budget() -> None:
    source = _source(
        "2 BHK apartment for sale in Dwarka, Delhi, asking price ₹55 lakh.",
        title="NoBroker apartments in Delhi",
    )
    extracted = _extract(source, locality="Dwarka")
    verified = price_service.validate_price_evidence(
        extracted,
        [source],
        "Dwarka",
        CITY,
    )
    result = price_service.classify_locality(
        "Dwarka",
        CITY,
        6_000_000,
        verified,
    )

    assert len(verified) == 1
    assert result.status == "WITHIN_BUDGET"


def test_price_without_explicit_locality_is_rejected_even_if_title_names_it() -> None:
    source = _source(
        "2 BHK apartment for sale in Delhi, asking price ₹55 lakh.",
        title="2 BHK apartment for sale in Dwarka, Delhi",
    )

    assert _extract(source, locality="Dwarka") == []


def test_gurgaon_noida_and_greater_noida_are_rejected_for_delhi() -> None:
    for other_city in ("Gurgaon", "Noida", "Greater Noida"):
        source = _source(
            f"2 BHK apartment for sale in {other_city}, ₹40 lakh.",
            title=f"2 BHK apartment for sale in {other_city}",
        )
        evidence = price_service.extract_price_evidence(
            other_city,
            CITY,
            [source],
        )
        assert evidence == []


def test_ambiguous_fallback_429_is_reported_in_validation(monkeypatch) -> None:
    candidate = LocalityCandidate(
        locality_name=LOCALITY,
        city=CITY,
        reason="Test candidate",
        evidence_urls=[URL],
    )
    ambiguous_source = _source(
        "2 BHK apartment for sale in Uttam Nagar, Delhi, price INR pending."
    )

    class GroqRateLimitError(RuntimeError):
        status_code = 429

    class RateLimitedLLM:
        def invoke(self, prompt):
            raise GroqRateLimitError("daily token limit reached")

    monkeypatch.setattr(
        price_service,
        "run_tavily_search",
        lambda query: json.dumps({"results": [ambiguous_source]}),
    )
    monkeypatch.setattr(
        price_service,
        "structured_llm",
        RateLimitedLLM(),
    )

    report = price_service.validate_locality_prices(
        _preferences(),
        [candidate],
    )

    result = report.results[0]
    assert result.status == "INSUFFICIENT_DATA"
    assert result.extraction_error is not None
    assert "rate limited" in result.extraction_error.lower()
    assert "extraction was incomplete" in result.assessment.lower()


def test_search_failure_is_recorded_separately(monkeypatch) -> None:
    candidate = LocalityCandidate(
        locality_name=LOCALITY,
        city=CITY,
        reason="Test candidate",
        evidence_urls=[],
    )

    def failed_search(query):
        raise RuntimeError("Tavily unavailable")

    monkeypatch.setattr(price_service, "run_tavily_search", failed_search)

    report = price_service.validate_locality_prices(
        _preferences(),
        [candidate],
    )

    result = report.results[0]
    assert result.status == "INSUFFICIENT_DATA"
    assert result.search_error == "Tavily unavailable"
    assert result.extraction_error is None


def test_incomplete_extraction_does_not_claim_all_listings_over_budget() -> None:
    listing = PriceEvidence(
        locality_name=LOCALITY,
        price_text="₹75 lakh",
        price_basis="listing_price",
        price_inr=7_500_000,
        property_type="apartment",
        bedrooms=2,
        source_title="2 BHK apartment for sale in Uttam Nagar, Delhi",
        source_url=URL,
        evidence_text=(
            "2 BHK apartment for sale in Uttam Nagar, Delhi, "
            "asking price ₹75 lakh."
        ),
    )

    result = price_service.classify_locality(
        LOCALITY,
        CITY,
        6_000_000,
        [listing],
        extraction_error="Groq fallback rate limited",
    )

    assert result.status == "INSUFFICIENT_DATA"
    assert result.extraction_error == "Groq fallback rate limited"


def test_invalid_listing_price_is_not_classified_within_budget() -> None:
    source = _source(
        "2 BHK apartment for sale in Uttam Nagar, Delhi, "
        "asking price ₹60 lakh."
    )
    fabricated = PriceEvidence(
        locality_name=LOCALITY,
        price_text="₹60 lakh",
        price_basis="listing_price",
        price_inr=5_000_000,
        property_type="apartment",
        bedrooms=2,
        source_title=source["title"],
        source_url=URL,
        evidence_text=source["content"],
    )

    verified = price_service.validate_price_evidence(
        [fabricated],
        [source],
        LOCALITY,
        CITY,
    )
    result = price_service.classify_locality(
        LOCALITY,
        CITY,
        6_000_000,
        verified,
    )

    assert verified == []
    assert result.status == "INSUFFICIENT_DATA"


def test_classifier_requires_locality_bhk_property_and_listing_context() -> None:
    incomplete = PriceEvidence(
        locality_name="Dwarka Mor",
        price_text="₹25 lakh",
        price_basis="listing_price",
        price_inr=2_500_000,
        property_type="apartment",
        bedrooms=2,
        source_title="NoBroker results",
        source_url=URL,
        evidence_text=(
            "2 BHK apartment for sale in Dwarka Mor, Delhi, "
            "asking price ₹25 lakh."
        ),
    )

    result = price_service.classify_locality(
        "Dwarka",
        CITY,
        6_000_000,
        [incomplete],
    )

    assert result.status == "INSUFFICIENT_DATA"


@pytest.mark.parametrize(
    ("property_type", "listing_text", "expected_area"),
    [
        (
            "apartment",
            "2 BHK apartment for sale in Uttam Nagar, Delhi, "
            "1,000 sqft, asking price ₹50 lakh.",
            "1,000 sqft",
        ),
        (
            "independent_house",
            "Independent house for sale in Uttam Nagar, Delhi, "
            "1,500 sqft, asking price ₹50 lakh.",
            "1,500 sqft",
        ),
        (
            "plot",
            "Residential plot for sale in Uttam Nagar, Delhi, "
            "100 sq yd, asking price ₹50 lakh.",
            "100 sq yd",
        ),
        (
            "commercial",
            "Commercial shop for sale in Uttam Nagar, Delhi, "
            "500 sqft, asking price ₹50 lakh.",
            "500 sqft",
        ),
    ],
)
def test_price_evidence_matches_selected_property_type_and_area(
    property_type: str,
    listing_text: str,
    expected_area: str,
) -> None:
    source = _source(listing_text, title="Property listing")
    evidence = price_service.extract_price_evidence(
        LOCALITY,
        CITY,
        [source],
        property_type,
    )
    verified = price_service.validate_price_evidence(
        evidence,
        [source],
        LOCALITY,
        CITY,
        property_type,
    )
    result = price_service.classify_locality(
        LOCALITY,
        CITY,
        6_000_000,
        verified,
        property_type=property_type,
    )

    assert len(verified) == 1
    assert verified[0].property_type == property_type
    assert verified[0].area_text == expected_area
    assert result.status == "WITHIN_BUDGET"


def test_apartment_listing_cannot_validate_independent_house_budget() -> None:
    apartment_source = _source(
        "2 BHK apartment for sale in Uttam Nagar, Delhi, "
        "asking price ₹50 lakh."
    )

    evidence = price_service.extract_price_evidence(
        LOCALITY,
        CITY,
        [apartment_source],
        "independent_house",
    )
    result = price_service.classify_locality(
        LOCALITY,
        CITY,
        6_000_000,
        evidence,
        property_type="independent_house",
    )

    assert evidence == []
    assert result.status == "INSUFFICIENT_DATA"
